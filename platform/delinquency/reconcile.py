#!/usr/bin/env python3
"""
reconcile — checking a county's own control totals against the bytes this
parser reads.

WHY THIS IS NOT JUST ANOTHER QA CHECK. Every other check in validate.py asks
whether the numbers look plausible. This one asks whether they are the numbers
the county published, and it is the only check that can answer that, because
the county shipped the answer key: Taylor's export includes coll_tot.txt with
a bill count and four money sums per entity and tax year; Williamson's export
carries a record-type-3 line with per-entity levy totals and a record-type-4
line with the record count.

So the reconciler re-reads the DATA file at the same byte offsets the parser
uses, aggregates it the way the county's totals are aggregated, and compares.
A single mismatched offset — one column read one byte left — moves every sum
and the comparison fails loudly. That makes this a LAYOUT PROOF, not a
plausibility heuristic, and it is the strongest evidence available that a
fixed-width config is right.

IT DELIBERATELY RECONCILES THE FILE, NOT THE RUN. The parser excludes personal
property, minerals and mobile homes by design, so the run's totals cannot equal
the county's — the county totals everything it bills. Comparing the FILE
against the FILE's own control record keeps the two questions apart: "did we
read the bytes correctly" (here) and "what did we keep" (the QA counts).

Reconcilers are NAMED, like the delinquency rules, and for the same reason: a
county declares `reconcile: {kind: ...}` and the code for that kind is read
against that vendor's published totals layout. There is no generic
"sum some columns and hope" path.
"""
from __future__ import annotations
import io
import re
import zipfile
from decimal import Decimal, InvalidOperation

# A money cell as the vendor writes it. The vendor's mid-field minus —
# Williamson writes -1 as "000000-001" — is read as the negative it is rather
# than rejected, because here we are proving offsets, not producing records.
_INT = re.compile(r"^0*(-?\d+)$")


def _num(raw) -> Decimal:
    s = str(raw or "").strip()
    if not s:
        return Decimal(0)
    m = _INT.match(s)
    if m:
        return Decimal(m.group(1))
    m = re.match(r"^0*(-\d+)$", s)
    if m:
        return Decimal(m.group(1))
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal(0)


def _lines(path: str, member: str | None, encoding: str):
    if path.lower().endswith(".zip") or zipfile.is_zipfile(path):
        z = zipfile.ZipFile(path)
        name = member or max(z.infolist(), key=lambda i: i.file_size).filename
        with z.open(name) as fh:
            for line in io.TextIOWrapper(fh, encoding=encoding, newline=""):
                yield line.rstrip("\r\n")
    else:
        with open(path, encoding=encoding, errors="replace") as fh:
            for line in fh:
                yield line.rstrip("\r\n")


def _cols(cfg: dict) -> dict:
    return cfg.get("columns") or {}


def _spec(cfg: dict, field: str):
    """The byte range behind one of OUR field names.

    A config names its columns in the county's own words (`entity_cd`) and maps
    our vocabulary onto them (`taxing_unit: entity_cd`), so a reconciler that
    looked up "taxing_unit" in `columns` found nothing and reported itself
    unavailable — silently skipping the strongest check in the file on a county
    that had one.
    """
    col = (cfg.get("fields") or {}).get(field, field)
    if isinstance(col, (list, tuple)):
        return None
    return _cols(cfg).get(col)


def _cut(line: str, spec) -> str:
    return line[spec[0]:spec[0] + spec[1]].strip()


def _money_specs(cfg: dict, field: str) -> list:
    """The byte ranges behind one money field, as the county's field map
    declares them — the same columns the parser adds up."""
    col = (cfg.get("fields") or {}).get(field)
    if col is None:
        return []
    names = list(col) if isinstance(col, (list, tuple)) else [col]
    return [_cols(cfg)[n] for n in names if n in _cols(cfg)]


def _result(kind: str, **kw) -> dict:
    out = {"kind": kind, "available": True, "ok": False, "keys": 0, "mismatched": 0,
           "control_total": None, "data_total": None, "detail": [], "note": None}
    out.update(kw)
    return out


# --------------------------------------------------------- True Automation

def true_automation_collections(path: str, cfg: dict, rc: dict) -> dict:
    """Taylor's (and its vendor siblings') coll_tot.txt.

    The published totals layout is entity_id(12) entity_cd(5) entity_tax_yr(5)
    bill_count(12) base_mno(16) base_ins(16) mno_due(16) ins_due(16) = 98
    bytes, one line per entity and tax year. The data member is grouped the
    same way and the five figures compared.
    """
    enc = cfg.get("encoding", "latin-1")
    group = {n: _spec(cfg, n) for n in ("taxing_unit", "tax_year")}
    missing = [n for n, v in group.items() if v is None]
    if missing:
        return _result("true_automation_collections", available=False,
                       note=f"the config maps no {missing} column to group by")
    levy = _money_specs(cfg, "original_levy")
    due = _money_specs(cfg, "base_tax")
    if len(levy) != 2 or len(due) != 2:
        return _result("true_automation_collections", available=False,
                       note="this reconciler needs original_levy and base_tax each mapped to "
                            "the vendor's two components (M&O and I&S)")

    data: dict = {}
    width = cfg.get("record_length")
    for line in _lines(path, rc.get("data_member") or cfg.get("zip_member"), enc):
        if not line.strip() or (width and len(line) != int(width)):
            continue
        key = (_cut(line, group["taxing_unit"]), _cut(line, group["tax_year"]).lstrip("0"))
        row = data.setdefault(key, [0, Decimal(0), Decimal(0), Decimal(0), Decimal(0)])
        row[0] += 1
        for i, spec in enumerate(levy):
            row[1 + i] += _num(_cut(line, spec))
        for i, spec in enumerate(due):
            row[3 + i] += _num(_cut(line, spec))

    control: dict = {}
    for line in _lines(path, rc.get("totals_member"), enc):
        if len(line) < 98:
            continue
        key = (line[12:17].strip(), line[17:22].strip().lstrip("0"))
        control[key] = [int(_num(line[22:34])), _num(line[34:50]), _num(line[50:66]),
                        _num(line[66:82]), _num(line[82:98])]
    return _compare("true_automation_collections", control, data,
                    ("bill_count", "base_mno", "base_ins", "mno_due", "ins_due"))


def true_automation_fixed_export(path: str, cfg: dict, rc: dict) -> dict:
    """Williamson's in-file record types 3 and 4.

    Type 3 is 'TOTALS' followed by repeating 50-byte blocks of entity(5),
    total M&O(15), total I&S(15), total M&O+I&S(15). The published layout does
    not say whether those are levied or still due; reconciling against both
    answers it, and against this file it is the LEVY — which is why the config
    maps the vendor's base columns to original_levy. Type 4 carries the count
    of type-2 records, checked separately.
    """
    enc = cfg.get("encoding", "latin-1")
    unit = _spec(cfg, "taxing_unit")
    if unit is None:
        return _result("true_automation_fixed_export", available=False,
                       note="the config maps no 'taxing_unit' column to group by")
    levy = _money_specs(cfg, "original_levy")
    if len(levy) != 2:
        return _result("true_automation_fixed_export", available=False,
                       note="this reconciler needs original_levy mapped to the vendor's "
                            "Tax M&O and Tax I&S columns")
    rt = cfg.get("record_type")                 # {"at": 887, "data": "2"}
    width = int(cfg.get("record_length") or 0)
    data: dict = {}
    control: dict = {}
    stated_count = None
    seen = 0
    for line in _lines(path, rc.get("data_member") or cfg.get("zip_member"), enc):
        if line.startswith("TOTALS"):
            body = line[7:]
            for i in range(0, len(body) - 49, 50):
                ent = body[i:i + 5].strip()
                # The layout puts the record-type byte at position 768; the
                # file writes it straight after the last entity block instead,
                # as a lone "3" with no figures behind it. An entity block has
                # figures. A block without them is the end of the list, whatever
                # its first character says.
                if not ent or not body[i + 5:i + 50].strip():
                    break
                control[(ent,)] = [_num(body[i + 5:i + 20]), _num(body[i + 20:i + 35])]
            continue
        # THE COUNT LINE PUTS ITS MARKER SOMEWHERE ELSE. The published layout
        # gives each record type its own position for the type byte — 768 for
        # the header and the totals, 888 for a data row, and 21 for the
        # record-count line, whose whole record is only 21 bytes of content.
        # Looking for the '4' where the '2' lives finds nothing and skips the
        # count check silently.
        cat = int(rt.get("count_at", 20)) if rt else 20
        # A COUNT LINE IS KNOWN BY ITS SHAPE, NOT BY ONE BYTE. Index 20 of a
        # DATA row sits inside Property ID, so testing that byte first read
        # every account whose sixth character is a "4" — 10,447 of
        # Williamson's 105,532 rows — as a count line and dropped it from the
        # sums, which then fell short of the county's totals on 81 of 130
        # entities. The count line is "<detail type>(10) <count>(10) 4" with
        # digits and nothing else in its first twenty characters; a data row
        # has an entity code there.
        head = line[:cat]
        is_count = (rt is not None and len(line) > cat and line[cat] == "4"
                    and head[:10].strip().isdigit() and head[10:].strip().isdigit()
                    and not line[cat + 1:].strip())
        if is_count:
            # "<record type of detail>(10) <count>(10) 4" — the count of rows
            # of that detail type.
            if head[:10].strip() == str(rt.get("data", "2")):
                stated_count = int(_num(head[10:]))
            continue
        if width and len(line) != width:
            continue
        if rt and line[int(rt["at"])] != str(rt.get("data", "2")):
            continue
        seen += 1
        row = data.setdefault((_cut(line, unit),), [Decimal(0), Decimal(0)])
        for i, spec in enumerate(levy):
            row[i] += _num(_cut(line, spec))
    out = _compare("true_automation_fixed_export", control, data, ("total_mno", "total_ins"))
    if stated_count is not None:
        out["stated_record_count"] = stated_count
        out["read_record_count"] = seen
        if stated_count != seen:
            out["ok"] = False
            out["detail"].append({"key": "record count", "field": "type-2 rows",
                                  "control": stated_count, "data": seen})
            out["mismatched"] += 1
    return out


def _compare(kind: str, control: dict, data: dict, fields) -> dict:
    out = _result(kind)
    if not control:
        out["available"] = False
        out["note"] = "the source carried no control-total record"
        return out
    detail = []
    for key in sorted(set(control) | set(data)):
        c, d = control.get(key), data.get(key)
        if c is None:
            detail.append({"key": "/".join(key), "field": "(whole group)",
                           "control": None, "data": "present"})
            continue
        if d is None:
            detail.append({"key": "/".join(key), "field": "(whole group)",
                           "control": "present", "data": None})
            continue
        for i, f in enumerate(fields):
            if c[i] != d[i]:
                detail.append({"key": "/".join(key), "field": f,
                               "control": str(c[i]), "data": str(d[i])})
    out["keys"] = len(control)
    out["mismatched"] = len({x["key"] for x in detail})
    out["detail"] = detail[:20]
    out["control_total"] = str(sum((c[-1] for c in control.values()), Decimal(0)))
    out["data_total"] = str(sum((d[-1] for d in data.values()), Decimal(0)))
    out["ok"] = not detail
    return out


# ------------------------------------------------------- levy arithmetic

def levy_equals_value_times_rate(path: str, cfg: dict, rc: dict) -> dict:
    """The county's own arithmetic, where it publishes the inputs.

    The `export_dlqatty` family ships no totals file, but it ships the three
    numbers that make each other: a taxable value, a rate, and the tax. So the
    reconciliation available here is internal — recompute the levy the county
    published from the value and rate it published beside it, on every row
    where it carried the value forward.

    THE SCOPE IS DECLARED, NOT DISCOVERED. Old rows in these files carry a
    taxable value of zero with a real tax — the value was not carried forward
    when the account aged — and a check that counted those as failures would
    be measuring the county's retention policy, not our parsing. So rows with
    no taxable value are reported separately and are not failures. A
    `tolerance` of one or two cents absorbs the rounding the county's own
    system applies; `min_agreement` is the share of checkable rows that must
    agree, and it is a declaration about the file, not a dial to turn down
    when a county misbehaves.
    """
    from decimal import ROUND_HALF_UP
    import io as _io
    tol = Decimal(str(rc.get("tolerance", "0.02")))
    need = float(rc.get("min_agreement", 0.95))
    value_c, rate_c, tax_c = rc.get("value"), rc.get("rate"), rc.get("tax")
    if not (value_c and rate_c and tax_c):
        return _result("levy_equals_value_times_rate", available=False,
                       note="needs `value`, `rate` and `tax` column names")
    prefixes = tuple(cfg.get("account_prefix_filter") or ())
    acct_c = (cfg.get("fields") or {}).get("account", "account")
    agree = disagree = novalue = 0
    worst = []
    for row in _delimited(path, cfg, rc):
        if prefixes and not str(row.get(acct_c) or "").strip().upper().startswith(prefixes):
            continue
        v, r_, t = _num(row.get(value_c)), _num(row.get(rate_c)), _num(row.get(tax_c))
        if v == 0:
            novalue += 1
            continue
        expect = (v * r_).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(expect - t) <= tol:
            agree += 1
        else:
            disagree += 1
            if len(worst) < 10:
                worst.append({"key": str(row.get(acct_c)), "field": tax_c,
                              "control": str(expect), "data": str(t)})
    checked = agree + disagree
    out = _result("levy_equals_value_times_rate", keys=checked, mismatched=disagree, detail=worst)
    out["rows_without_a_taxable_value"] = novalue
    out["agreement"] = round(agree / checked, 4) if checked else 0.0
    if not checked:
        out["available"] = False
        out["note"] = "no row carried a taxable value to check against"
        return out
    out["ok"] = out["agreement"] >= need
    out["note"] = (f"{agree:,} of {checked:,} rows recompute to the published tax "
                   f"(needed {need:.0%}); {novalue:,} rows carry no taxable value and were not checked")
    return out


def _delimited(path: str, cfg: dict, rc: dict):
    """Rows of the county's delimited or workbook source, for reconciling."""
    import csv as _csv
    kind = cfg.get("adapter", "csv")
    member = rc.get("data_member") or cfg.get("zip_member")
    if kind == "excel":
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            ws = wb[cfg["sheet"]] if cfg.get("sheet") else wb[wb.sheetnames[0]]
            it = ws.iter_rows(values_only=True)
            header = [str(c) if c is not None else "" for c in next(it, [])]
            for r in it:
                if any(c is not None for c in r):
                    yield dict(zip(header, ["" if c is None else str(c) for c in r]))
        finally:
            wb.close()
        return
    yield from _csv.DictReader(_lines(path, member, cfg.get("encoding", "latin-1")),
                               delimiter=cfg.get("delimiter", ","))


# --------------------------------------------------------------- ACT (TRW)

_ACT_ROW = re.compile(r"^\s*(\d{4})\s+(\d{4})\s+([\d,]+)\s+(-?[\d,]*\.\d{2})\s+(-?[\d,]*\.\d{2})\s*$")
_ACT_FINAL = re.compile(r"^\s*Final Totals\s+([\d,]+)\s+(-?[\d,]*\.\d{2})\s+(-?[\d,]*\.\d{2})")


def _printed(raw: str) -> Decimal:
    """A figure as a report prints it: thousands commas, a bare '.99'."""
    s = str(raw or "").replace(",", "").strip()
    if not s:
        return Decimal(0)
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal(0)


def _member(path: str, wanted: str | None, pattern: str) -> str | None:
    """The zip member a config names, or the one whose name matches the
    vendor's own pattern; None when neither is there."""
    if not (path.lower().endswith(".zip") or zipfile.is_zipfile(path)):
        return None
    names = [i.filename for i in zipfile.ZipFile(path).infolist()]
    if wanted:
        return wanted if wanted in names else None
    hits = [n for n in names if re.search(pattern, n, re.I)]
    return hits[0] if len(hits) == 1 else None


def _money_cut(line: str, spec, places) -> Decimal:
    raw = _cut(line, spec)
    if places:
        v = _num(raw)
        return v.scaleb(-int(places))
    return _num(raw)


def act_trw_summary(path: str, cfg: dict, rc: dict) -> dict:
    """ACT's TRW bulk product ships its own summary beside the data member —
    tcs404p.<COUNTY>.<date> or 'UNPAID ACCOUNTS SUMMARY.txt': for every
    jurisdiction (JR) and tax year, the COUNT of unpaid receivable rows, their
    LEVY and their LEVY DUE, and a Final Totals line over the whole file.

    The data member is grouped the same way over ALL rows read — before any
    delinquency rule and before any property-type exclusion, because the
    summary counts the file, not our reading of it — and the three figures
    are compared to the cent per group. The Final Totals are compared as
    well, so a summary that itself does not add up is reported.
    """
    enc = cfg.get("encoding", "latin-1")
    group = {n: _spec(cfg, n) for n in ("taxing_unit", "tax_year")}
    levy, due = _spec(cfg, "original_levy"), _spec(cfg, "base_tax")
    missing = [n for n, v in {**group, "original_levy": levy, "base_tax": due}.items() if v is None]
    if missing:
        return _result("act_trw_summary", available=False, note=f"the config maps no {missing} column")
    summary = _member(path, rc.get("totals_member"), r"tcs404p|UNPAID ACCOUNTS SUMMARY")
    data_member = _member(path, rc.get("data_member"), r"flat404|UNPAID ACCOUNTS\.txt$")
    if not summary or not data_member:
        return _result("act_trw_summary", available=False,
                       note="the zip carries no TRW summary member (tcs404p / UNPAID ACCOUNTS SUMMARY) beside the data")
    places = cfg.get("implied_decimals")
    control: dict = {}
    final = None
    for line in _lines(path, summary, enc):
        m = _ACT_ROW.match(line)
        if m:
            control[(m.group(1), m.group(2).lstrip("0"))] = [int(m.group(3).replace(",", "")), _printed(m.group(4)), _printed(m.group(5))]
            continue
        m = _ACT_FINAL.match(line)
        if m:
            final = [int(m.group(1).replace(",", "")), _printed(m.group(2)), _printed(m.group(3))]
    data: dict = {}
    width = cfg.get("record_length")
    rows = 0
    for line in _lines(path, data_member, enc):
        if not line.strip() or (width and len(line) != int(width)):
            continue
        rows += 1
        key = (_cut(line, group["taxing_unit"]), _cut(line, group["tax_year"]).lstrip("0"))
        row = data.setdefault(key, [0, Decimal(0), Decimal(0)])
        row[0] += 1
        row[1] += _money_cut(line, levy, places)
        row[2] += _money_cut(line, due, places)
    out = _compare("act_trw_summary", control, data, ("count", "levy", "levy_due"))
    if final:
        got = [rows, sum((d[1] for d in data.values()), Decimal(0)), sum((d[2] for d in data.values()), Decimal(0))]
        out["final_totals"] = {"control": [final[0], str(final[1]), str(final[2])], "data": [got[0], str(got[1]), str(got[2])]}
        if got != final:
            out["ok"] = False
            out["note"] = (f"the file's Final Totals ({final[0]:,} rows, levy {final[1]:,.2f}, due {final[2]:,.2f}) differ from the data "
                           f"read ({got[0]:,} rows, levy {got[1]:,.2f}, due {got[2]:,.2f})")
        elif out["ok"]:
            out["note"] = (f"every one of {out['keys']:,} jurisdiction-and-year groups agrees on count, levy and levy due, and the "
                           f"Final Totals do too: {final[0]:,} rows, levy due {final[2]:,.2f}")
    return out


# ------------------------------------------------------------- Tarrant Stats

def tarrant_stats(path: str, cfg: dict, rc: dict) -> dict:
    """Tarrant's TaxRoll zip ships Stats.txt: the master and receivable record
    counts and the Total Amount Due over the whole receivable file. Rec.DAT is
    counted and its Amount Due column summed over ALL rows — every roll code,
    before the real-property exclusion — and both compared exactly."""
    enc = cfg.get("encoding", "latin-1")
    due = _spec(cfg, "base_tax")
    if due is None:
        return _result("tarrant_stats", available=False, note="the config maps no base_tax column")
    stats = _member(path, rc.get("stats_member"), r"^Stats\.txt$")
    data_member = _member(path, rc.get("data_member"), r"^Rec\.DAT$")
    if not stats or not data_member:
        return _result("tarrant_stats", available=False, note="the zip carries no Stats.txt beside Rec.DAT")
    control: dict = {}
    for line in _lines(path, stats, enc):
        m = re.match(r"^Total Receivable Records\s*:\s*([\d,]+)", line)
        if m:
            control.setdefault(("receivable",), [0, Decimal(0)])[0] = int(m.group(1).replace(",", ""))
        m = re.match(r"^Total Amount Due\s*:\s*\$?\s*(-?[\d,]*\.\d{2})", line)
        if m:
            control.setdefault(("receivable",), [0, Decimal(0)])[1] = _printed(m.group(1))
    width = cfg.get("record_length")
    n, total = 0, Decimal(0)
    for line in _lines(path, data_member, enc):
        if not line.strip() or (width and len(line) != int(width)):
            continue
        n += 1
        total += _num(_cut(line, due))
    out = _compare("tarrant_stats", control, {("receivable",): [n, total]}, ("records", "amount_due"))
    if out["ok"]:
        out["note"] = f"Stats.txt and Rec.DAT agree: {n:,} receivable records, amount due {total:,.2f}"
    elif control and control[("receivable",)][0] == n:
        # THE COUNT RECONCILES AND THE MONEY DOES NOT. Every receivable row is
        # read and the offsets are right (13,812,647 of 13,812,647 on the
        # 2026-09-03 roll); the Amount Due summed over every row exceeds the
        # Stats total by a few thousand dollars, and Stats.txt does not say
        # which receivables its Total Amount Due includes — no receivable
        # type, sequence type, unit, year, status code or flag accounts for
        # the difference on its own. That is NOT a reconciliation, and ok
        # stays False; it is also not a wrong offset, so the finding is a
        # warning with the exact figures rather than a refusal to publish.
        diff = total - control[("receivable",)][1]
        out["partial"] = True
        out["note"] = (f"the receivable record count reconciles exactly ({n:,}); the amount due summed over every row "
                       f"({total:,.2f}) differs from Stats.txt's Total Amount Due ({control[('receivable',)][1]:,.2f}) by "
                       f"{diff:,.2f} ({abs(diff) / control[('receivable',)][1]:.4%}), and Stats.txt does not state which "
                       f"receivables its total includes — NOT reconciled; the count proves the offsets")
    return out


# ------------------------------------------------------ Collin AS summary

def collin_as_summary(path: str, cfg: dict, rc: dict) -> dict:
    """The Tarrant/Collin/Denton AR family's AS member: one line per tax year
    with the county's own Count and AmountDue, and an ALL line. The AR member
    is grouped by tax year over ALL rows — every property type, before the
    real-property filter — and compared exactly, the ALL line included."""
    enc = cfg.get("encoding", "latin-1")
    year, due = _spec(cfg, "tax_year"), _spec(cfg, "base_tax")
    if year is None or due is None:
        return _result("collin_as_summary", available=False, note="the config maps no tax_year or base_tax column")
    summary = _member(path, rc.get("totals_member"), r"^AS\d*\.DAT$")
    data_member = _member(path, rc.get("data_member"), r"^AR\d*\.DAT$")
    if not summary or not data_member:
        return _result("collin_as_summary", available=False, note="the zip carries no AS summary member beside AR")
    control: dict = {}
    final = None
    for line in _lines(path, summary, enc):
        parts = [x.strip() for x in line.split("\t")]
        if len(parts) < 3 or parts[0].lower() == "year":
            continue
        if parts[0].upper() == "ALL":
            final = [int(parts[1].replace(",", "")), _printed(parts[2])]
            continue
        if parts[0].isdigit():
            control[(parts[0],)] = [int(parts[1].replace(",", "")), _printed(parts[2])]
    width = cfg.get("record_length")
    data: dict = {}
    n, total = 0, Decimal(0)
    for line in _lines(path, data_member, enc):
        if not line.strip() or (width and len(line) != int(width)):
            continue
        n += 1
        v = _num(_cut(line, due))
        total += v
        row = data.setdefault((_cut(line, year).lstrip("0"),), [0, Decimal(0)])
        row[0] += 1
        row[1] += v
    out = _compare("collin_as_summary", control, data, ("count", "amount_due"))
    if final:
        out["final_totals"] = {"control": [final[0], str(final[1])], "data": [n, str(total)]}
        if [n, total] != final:
            out["ok"] = False
            out["note"] = f"the AS member's ALL line ({final[0]:,} rows, {final[1]:,.2f}) differs from the AR rows read ({n:,}, {total:,.2f})"
        elif out["ok"]:
            out["note"] = f"every one of {out['keys']} tax years agrees on count and amount due, and the ALL line does too: {n:,} rows, {total:,.2f}"
    return out


RECONCILERS = {
    "levy_equals_value_times_rate": levy_equals_value_times_rate,
    "true_automation_collections": true_automation_collections,
    "true_automation_fixed_export": true_automation_fixed_export,
    "act_trw_summary": act_trw_summary,
    "tarrant_stats": tarrant_stats,
    "collin_as_summary": collin_as_summary,
}


def check(path: str, cfg: dict) -> dict | None:
    """Run the county's declared reconciler, or None when it declares none.

    A config naming a reconciler this module does not implement RAISES rather
    than returning "not available" — a typo that silently skipped the strongest
    check in the file would be the quietest possible way to lose it.
    """
    rc = cfg.get("reconcile") or {}
    if not rc:
        return None
    kind = rc.get("kind")
    if kind not in RECONCILERS:
        raise ValueError(f"reconcile.kind {kind!r} is not one of {sorted(RECONCILERS)}")
    return RECONCILERS[kind](path, cfg, rc)
