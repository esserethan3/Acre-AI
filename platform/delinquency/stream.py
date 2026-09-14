#!/usr/bin/env python3
"""
stream — the large-county path: fold 5.2 million rows into per-parcel
aggregates without ever holding them all.

Dallas's weekly file is 5,247,132 rows over 2.8 GB. Materialising those as
record objects is several gigabytes of process memory, in a container that
shares one cgroup with every other pass, so the county that most needs this
layer is the one that cannot have it. The whole aggregation is associative —
sums, minima, maxima, counts, ORs — so it folds: read a chunk, match it, add
it into an accumulator keyed by parcel, discard the chunk.

The accumulator holds only MATCHED parcels (26,106 for Dallas, not 959,695
accounts), so its size is bounded by the county's parcel count and not by the
file's length. The detailed per-taxing-unit records are written out as they
stream, so a site page can still load one parcel's twenty rows on demand.

The same zip is never extracted: 2.8 GB of flat file against a container with
four gigabytes free is a disk failure, so the member is read through
zipfile.open as a stream.
"""
from __future__ import annotations
import io, json, os, re, zipfile
from dataclasses import asdict
from decimal import Decimal

import adapters as A
import match as M
import schema as S

CHUNK = 50_000


def iter_lines(path: str, *, member: str | None = None, encoding: str = "latin-1",
               member_pattern: str | None = None):
    """Lines from a text file, or from one member of a zip, never extracted."""
    if path.lower().endswith(".zip") or zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        name = zip_member(z, member=member, pattern=member_pattern)
        with z.open(name) as fh:
            for line in io.TextIOWrapper(fh, encoding=encoding, newline=""):
                yield line.rstrip("\r\n")
    else:
        with open(path, encoding=encoding, errors="replace") as fh:
            for line in fh:
                yield line.rstrip("\r\n")


def _largest_member(z: zipfile.ZipFile) -> str:
    return max(z.infolist(), key=lambda i: i.file_size).filename


def zip_member(z: zipfile.ZipFile, *, member: str | None = None, pattern: str | None = None) -> str:
    """The member a run reads: the one the config names, else the ONE whose
    name matches the config's pattern, else the largest.

    A county whose member names carry the run date (Denton's AR090826.DAT, next
    week AR091526.DAT) cannot name a member; it names a pattern. A pattern
    that matches nothing, or two things, is an error and not a fallback: the
    largest member of the wrong archive (the full roll's MR beside the
    delinquent AR) parses cleanly and publishes paid accounts as delinquent.
    """
    names = [i.filename for i in z.infolist()]
    if member:
        if member not in names:
            raise ValueError(f"the archive has no member {member!r}; it holds {names}")
        return member
    if pattern:
        hits = [n for n in names if re.search(pattern, n)]
        if len(hits) != 1:
            raise ValueError(f"{len(hits)} member(s) match {pattern!r} where exactly one must; the archive holds {names}")
        return hits[0]
    return _largest_member(z)


def rows_of(path: str, cfg: dict, counters: dict, *, member: str | None = None, member_pattern: str | None = None):
    """Row dicts from a source, one at a time, whatever shape it is.

    The fold was written for fixed-width because the counties that needed it
    were fixed-width. Midland's delinquent-attorney export is 493,384 CSV rows
    and 247 MB inside a zip: `csv.DictReader` over the whole file materialises
    a list of half a million 57-key dicts before the first record is made, and
    the container does not have the memory for it. The fold already solves
    that; it simply could not be pointed at a delimited file.

    So the row SOURCE is chosen by the county's adapter and the fold stays the
    same. Every county gets the identical matching, QA and refusal to publish
    whichever shape its file arrives in.
    """
    kind = cfg.get("adapter", "fixed_width")
    enc = cfg.get("encoding", "latin-1")
    if kind == "fixed_width":
        yield from _rows(iter_lines(path, member=member, encoding=enc, member_pattern=member_pattern), cfg, counters)
    elif kind == "csv":
        import csv
        rd = csv.DictReader(iter_lines(path, member=member, encoding=enc, member_pattern=member_pattern),
                            delimiter=cfg.get("delimiter", ","))
        for n, row in enumerate(rd):
            counters["lines"] += 1
            row["__line__"] = str(n)
            yield row
    elif kind == "excel":
        yield from _excel_rows(path, cfg, counters)
    else:
        raise ValueError(f"the streaming path has no row source for adapter {kind!r}; "
                         f"run this county without `stream: true`")


def _excel_rows(path: str, cfg: dict, counters: dict):
    """A workbook read one row at a time, every cell forced to text.

    read_only mode is what makes this streaming at all: openpyxl otherwise
    builds the whole sheet in memory, which is the thing being avoided.
    """
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[cfg["sheet"]] if cfg.get("sheet") else wb[wb.sheetnames[0]]
        it = ws.iter_rows(values_only=True)
        header = [str(c) if c is not None else "" for c in next(it, [])]
        for _ in range(int(cfg.get("skip_rows", 0))):
            next(it, None)
        for n, r in enumerate(it):
            if not any(c is not None for c in r):
                continue
            counters["lines"] += 1
            row = dict(zip(header, ["" if c is None else str(c) for c in r]))
            row["__line__"] = str(n)
            yield row
    finally:
        wb.close()


def _rows(lines, cfg: dict, counters: dict):
    """Fixed-width rows as dicts, one at a time.

    ONE LINE MAY YIELD SEVERAL ROWS where the county packs repeating
    taxing-unit blocks into a single account record (see
    `adapters.fixed_width_dicts`), so lines and rows are counted HERE and
    separately. Letting the caller count what it consumes made Cameron report
    2,048,869 "source records" for a file of 336,882 lines — a QA figure meant
    to say how big the county's file is, quietly restating how many records we
    made out of it.
    """
    width = cfg.get("record_length")
    for n, line in enumerate(lines):
        if not line.strip():
            continue
        counters["lines"] += 1
        if width and len(line) != int(width):
            counters["bad_length"] += 1                  # a wrong-length line is a reject, reported as one
            continue
        yield from A.fixed_width_dicts(line, cfg, n)


class Accumulator:
    """Per-parcel running totals. The fold's only state."""

    def __init__(self):
        self.parcels: dict = {}

    def add(self, rec) -> None:
        """Fold one attached record in — but ONLY if it establishes something.

        A record the source does not place in REACHES_PARCEL says nothing a
        parcel may claim: UNKNOWN (the source cannot characterise it), PAID,
        NO_DELINQUENCY_FOUND, or CURRENT_BALANCE — money owed on a year the
        county has NOT called delinquent. Keeping merely-billed rows made
        Dallas's parcel file 690,295 entries and 612 MB, of which
        664,000 were "no delinquency found" — a fact that belongs to the
        COUNTY (this source covers Dallas) and not to each parcel separately.
        Worse, the detail file reached 5.1 GB and filled the disk. Absence of
        a delinquent record is carried by the county's registry status, and
        a parcel is written here only when there is debt or a deferral to
        describe.
        """
        if not rec.reaches_parcel():
            return
        p = self.parcels.setdefault(rec.parcel_id, {
            "statuses": [], "years": set(), "units": set(), "unit_types": set(),
            "base": None, "pi": None, "fees": None, "total": None,
            "deferred": False, "suit": False, "foreclosure": False, "sale": False,
            "records": 0, "match": [], "conf": [], "suit_evidence": []})
        p["records"] += 1
        p["statuses"].append(rec.delinquent_status)
        p["match"].append(rec.match_confidence)
        p["conf"].append(rec.source_confidence)
        p["deferred"] = p["deferred"] or bool(rec.deferred_status)
        p["suit"] = p["suit"] or bool(rec.tax_suit_status)
        p["suit_evidence"].append(rec.tax_suit_evidence)
        p["foreclosure"] = p["foreclosure"] or bool(rec.foreclosure_status)
        p["sale"] = p["sale"] or bool(rec.tax_sale_status)
        if not rec.is_delinquent():
            return
        if rec.tax_year is not None:
            p["years"].add(rec.tax_year)
        if rec.taxing_unit_name:
            p["units"].add(rec.taxing_unit_name.upper())
        if rec.taxing_unit_type and rec.taxing_unit_type != "unknown":
            p["unit_types"].add(rec.taxing_unit_type)
        p["base"] = _add(p["base"], rec.base_tax_due)
        p["pi"] = _add(p["pi"], _add(rec.penalty_due, rec.interest_due))
        p["fees"] = _add(p["fees"], _add(rec.attorney_fee_due, rec.other_fee_due))
        p["total"] = _add(p["total"], rec.total_due)

    def summaries(self, county: str, county_fips: str, source: dict) -> dict:
        out = {}
        for apn, p in self.parcels.items():
            years = sorted(p["years"])
            d = S.ParcelDelinquency(
                parcel_id=apn, county=county, county_fips=county_fips,
                status=S.worst_status(p["statuses"]),
                tax_delinquent=bool(years) or any(
                    s in (S.STATUS_DELINQUENT, S.STATUS_SUIT, S.STATUS_FORECLOSURE, S.STATUS_SALE) for s in p["statuses"]),
                delinquent_year_count=len(years),
                oldest_delinquent_year=years[0] if years else None,
                newest_delinquent_year=years[-1] if years else None,
                delinquent_taxing_unit_count=len(p["units"]),
                taxing_unit_types=sorted(p["unit_types"]),
                total_base_tax_due=p["base"], total_penalty_interest=p["pi"],
                total_fees=p["fees"], total_amount_due=p["total"],
                has_deferred_tax=p["deferred"], has_tax_suit=p["suit"],
                tax_suit_evidence=S._strongest(p["suit_evidence"], S.SUIT_ORDER),
                has_foreclosure=p["foreclosure"], has_tax_sale=p["sale"],
                record_count=p["records"],
                match_confidence=_weakest(p["match"], S.MATCH_LEVELS),
                confidence=_weakest(p["conf"], S.CONFIDENCES),
                source_name=source.get("source_name"), source_url=source.get("source_url"),
                source_date=source.get("source_date"), retrieved_at=source.get("retrieved_at"),
                parser=source.get("parser"))
            out[apn] = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in asdict(d).items()}
        return out


# What a persisted detail row keeps. NOT the whole record:
#   - owner name, mailing address, situs and legal description are MATCHER
#     INPUT ONLY. They have done their job by the time a row is written, and
#     persisting them would put owner identity in a file the site page loads.
#     schema.redact() removes them; this is the single place that decides.
#   - county, source_url, source_date, retrieved_at, parser and confidence are
#     constant for the whole run and live in _meta. Repeating them on 1.38
#     million lines cost 834 MB in the first Dallas run.
_DROP = ("county", "county_fips", "source_name", "source_url", "source_file", "source_date",
         "retrieved_at", "parser", "source_confidence", "raw_record_reference")


def detail(rec) -> dict:
    """One persisted detail row: redacted, de-duplicated of run constants,
    and keeping raw_record_reference's line number so a disputed figure can
    still be traced back to the byte range it came from."""
    d = S.redact(rec)
    ref = d.get("raw_record_reference")
    for k in _DROP:
        d.pop(k, None)
    d = {k: v for k, v in d.items() if v is not None and v != []}
    if ref:
        d["line"] = str(ref).rsplit("#", 1)[-1]
    return d


def _add(a, b):
    if a is None:
        return b
    return a if b is None else a + b


def _weakest(values, order):
    rank = -1
    for v in values:
        if v in order:
            rank = max(rank, order.index(v))
    return order[rank] if rank >= 0 else order[-1]


def fold(path: str, cfg: dict, *, county: str, county_fips: str, source: dict,
         keys: M.ParcelKeys, crosswalk: dict | None = None, member: str | None = None,
         records_out=None, progress=None, member_pattern: str | None = None) -> tuple:
    """Stream the file into (accumulator, report, qa_counters).

    `records_out` is an open text file the attached detail rows are written to
    as JSON lines — restricted output, never the parcel file.
    """
    acc = Accumulator()
    report = {"records": 0, "attached": 0, "unmatched": 0, "ambiguous": 0,
              "by_method": {}, "by_confidence": {}, "parcels_in_county": keys.parcel_count}
    counters = {"lines": 0, "bad_length": 0, "rejects": 0, "excluded": 0, "reject_reasons": {},
                "years": {}, "sum_base": Decimal(0), "sum_total": Decimal(0),
                "delinquent": 0, "deferred": 0, "unknown": 0, "paid": 0, "current_balance": 0}
    chunk = []
    seen = 0
    for row in rows_of(path, cfg, counters, member=member, member_pattern=member_pattern):
        chunk.append(row)
        seen += 1
        if len(chunk) >= CHUNK:
            _flush(chunk, cfg, county, county_fips, source, keys, crosswalk, acc, report, counters, records_out)
            chunk = []
            if progress:
                progress(seen)
    if chunk:
        _flush(chunk, cfg, county, county_fips, source, keys, crosswalk, acc, report, counters, records_out)
    report["match_rate"] = round(report["attached"] / report["records"], 4) if report["records"] else 0.0
    return acc, report, counters


def _flush(chunk, cfg, county, county_fips, source, keys, crosswalk, acc, report, counters, records_out) -> None:
    recs, rejects, excluded = A.rows_to_records(chunk, cfg, county=county, county_fips=county_fips, source=source)
    counters["rejects"] += len(rejects)
    counters["excluded"] = counters.get("excluded", 0) + len(excluded)
    recs, not_real = M.split_by_master(recs, crosswalk, county)
    counters["excluded"] += len(not_real)
    counters["excluded_not_real_by_master"] = counters.get("excluded_not_real_by_master", 0) + len(not_real)
    for r in rejects:
        k = str(r.get("reason", "")).split("(")[0].strip()
        counters["reject_reasons"][k] = counters["reject_reasons"].get(k, 0) + 1
    rep = M.match_records(recs, keys, crosswalk=crosswalk if crosswalk is not None else M.Crosswalk(),
                          attach_below_high=bool(cfg.get("attach_below_high")),
                          crosswalk_only=bool(cfg.get("crosswalk_only")))
    report["records"] += rep["records"]
    report["attached"] += rep["attached"]
    report["unmatched"] += rep["unmatched"]
    report["ambiguous"] += rep["ambiguous"]
    for k, v in rep["by_method"].items():
        report["by_method"][k] = report["by_method"].get(k, 0) + v
    for k, v in rep["by_confidence"].items():
        report["by_confidence"][k] = report["by_confidence"].get(k, 0) + v
    for r in recs:
        if r.tax_year is not None:
            counters["years"][r.tax_year] = counters["years"].get(r.tax_year, 0) + 1
        if r.delinquent_status == S.STATUS_DEFERRED:
            counters["deferred"] += 1
        elif r.delinquent_status == S.STATUS_PAID:
            counters["paid"] += 1
        elif r.delinquent_status == S.STATUS_CURRENT_BALANCE:
            # COUNTED SEPARATELY ON PURPOSE. These are the rows a careless
            # pipeline would call delinquent; putting them in their own column
            # of the QA report is how a reviewer can see, at a glance, how much
            # money was deliberately NOT claimed.
            counters["current_balance"] += 1
        elif r.is_delinquent():
            counters["delinquent"] += 1
            if r.base_tax_due is not None:
                counters["sum_base"] += r.base_tax_due
            if r.total_due is not None:
                counters["sum_total"] += r.total_due
        else:
            counters["unknown"] += 1
        if r.parcel_id and r.reaches_parcel():
            acc.add(r)
            if records_out is not None:
                records_out.write(json.dumps(detail(r), sort_keys=True) + "\n")
