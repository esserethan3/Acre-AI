"""RRC's monthly production by reporting entity, statewide: each oil lease's and each gas well's oil, gas, condensate
and casinghead gas, month by month since January 1993, with the operator number that reported it and whether a report
was filed for the month.

    python3 platform/bulk/build_oil_production.py               # from the held dump, data/water/raw/rrc_pdq/PDQ_DSV.zip
    python3 platform/bulk/build_oil_production.py --reclose     # also move settled months into the closed history

WHAT AN ENTITY IS. Texas reports production by reporting entity, not by well. An oil lease may hold many wells and
reports them together; a gas well reports alone under RRC's identification number. The key is RRC's own, as its
production dump files it: "O-10-012345" (oil, the dump's district number, lease number) or "G-09-123456" (gas, the
dump's district number, identification number). The dump numbers RRC's districts its own way, 10 for RRC's District 08
and 09 for 7C; meta.json's `districts` maps each from the dump's own district table. A lease's production is the lease's. It is never split among its wells, and a total over wells
counts each entity once (oilproduction.py does the counting).

WHAT A MONTH IS. RRC's lease cycle table holds a row for every month of an entity's reporting cycle, with a flag saying
whether that month's report was filed. A month filed with nothing produced is 0. A month whose report was not filed is
not a zero: its volumes are null and its flag is N. A month with no row at all is outside the cycle, its flag "-". A
month's volumes are as RRC holds them, an adjustment's negative figure included.

WHAT IS KEPT. Ethan, 2026-11-10: RRC's lease and operator numbers are kept, names never. Each entity keeps its key, the
operator (P-5) number that reported each month (written as the months it changed), its wells' API numbers and the
county most of them are in. A well is put on every entity its own filings name: the dump's completion table links a
well to the entity it reports on now, and RRC's Full Wellbore file (build_protection_depths.py holds it) names, in each
well bore's completion segments, every lease or gas identification number it has reported on, a lease it has since
left among them. No lease, operator, field or well name is read: the table's four name columns sit at its
end and each line is split short of them. Field numbers and well numbers are not kept.

ONE BORE'S OWN, BY ITS NEIGHBOURS' PLUGGING (2026-11-12). An entity with several well bores on file whose others were
all plugged before its first month on file with production, by their own records (each marked plugged, its latest date
plugged before that month, and no filing of its after that date, which a re-entry would make), has months on file that
are the one remaining bore's alone, where that bore is not itself plugged by the same records before the entity's
last month on file with production. The index names that bore as the entity's `sole_producer`, beside the month
(`first_produced`); its `wells` stay every bore on file. The wells store reads the same rule from the same function
(sole_producer), so both say the same of a bore. `--sole-producers` marks them from the store as held and the Full
Wellbore file, without the dump, by the months the store holds, which are the dump's while revisions.json holds none.

ONE BORE'S OWN FROM A MONTH (2026-11-12). An entity whose other bores were plugged later, by the same records, has its
months from the month after the last of those pluggings as the one bore left's alone. The index names it under
`sole_from`, {"api", "from"}, from the function the wells store reads it by (sole_window). Neither rule names a bore
that is itself plugged, by the same records, before the entity's last month filed with production: the entity filed
production after its one bore left was gone, so its file does not hold every bore that produced for it.

CLOSED AND RECENT. RRC revises: a late report fills a month that read not filed, and a correction replaces a figure.
So the months up to `closed_through` are kept as a closed history, one file a county (closed/<county code>.json.gz,
by the county most of the entity's wells are in; 000 for an entity with no well on file), and the months after it in
one recent window (recent.json.gz). An entity stays in the county its closed history is filed under until --reclose
files it afresh, so a well added to a lease in another county never moves its history out of the file it is in. A build rewrites the recent window from the dump; it rewrites the closed history
only on its first run or with --reclose, which moves `closed_through` to December two years before the latest month.
Every other build compares the dump's closed months with the closed history and appends each difference to
revisions.json, the figure that was and the figure that is, with the dump's own date: a corrected month is recorded,
never overwritten in silence. --reclose applies the logged revisions when it rewrites the history.

The dump is RRC's Production Data Query download (oil_sources.LINKS, fetched by build_oil_wells.py --fetch under the
network rule); nothing here goes to the network.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from typing import Any, Iterator

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import storeio                                                              # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PDQ = os.path.join(ROOT, "data", "water", "raw", "rrc_pdq", "PDQ_DSV.zip")
WELLBORE = os.path.join(ROOT, "data", "water", "raw", "rrc_wellbore", "dbf900.txt.gz")
OUT = os.path.join(ROOT, "data", "oil", "production")
VERSION = "oil-production-1"
LC = "OG_LEASE_CYCLE_DATA_TABLE.dsv"
WC = "OG_WELL_COMPLETION_DATA_TABLE.dsv"
GD = "GP_DISTRICT_DATA_TABLE.dsv"
STREAMS = (("oil", "LEASE_OIL_PROD_VOL", "bbl"), ("gas", "LEASE_GAS_PROD_VOL", "mcf"),
           ("cnd", "LEASE_COND_PROD_VOL", "bbl"), ("csg", "LEASE_CSGD_PROD_VOL", "mcf"))
NAMES = ("DISTRICT_NAME", "LEASE_NAME", "OPERATOR_NAME", "FIELD_NAME")       # never split out of a line
NO_WELL = "000"


def key_of(code: str, dist: str, lease: str) -> str | None:
    """RRC's entity key, six-digit for both oil leases and gas identification numbers (oil_sources.lease_key's form)."""
    lease, dist, code = lease.strip(), dist.strip(), code.strip()
    return f"{code}-{dist}-{int(lease):06d}" if lease.isdigit() and code in ("O", "G") and dist else None


def month_index(ym: str) -> int:
    """'202608' -> months since year 0, so two months subtract."""
    return int(ym[:4]) * 12 + int(ym[4:6]) - 1


def month_str(i: int) -> str:
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def _members(z: zipfile.ZipFile, member: str) -> Iterator[Any]:
    raw: Any
    with z.open(member) as raw:
        fh = io.TextIOWrapper(io.BufferedReader(raw, 1 << 22), encoding="latin-1", newline="")
        yield fh.readline().rstrip("\r\n").split("}")
        yield from fh


def wells_by_entity(z: zipfile.ZipFile) -> dict[str, set[str]]:
    """{entity key: the API numbers (county code + unique number, eight digits) the completion table puts on it}."""
    out: dict[str, set[str]] = defaultdict(set)
    it = _members(z, WC)
    ix = {h: i for i, h in enumerate(next(it))}
    for line in it:
        f = line.rstrip("\r\n").split("}")
        k = key_of(f[ix["OIL_GAS_CODE"]], f[ix["DISTRICT_NO"]], f[ix["LEASE_NO"]])
        cc, un = f[ix["API_COUNTY_CODE"]].strip(), f[ix["API_UNIQUE_NO"]].strip()
        if k and cc.isdigit() and un.isdigit() and int(un):
            out[k].add(f"{int(cc):03d}{int(un):05d}")
    return out


def _month_of(s: str) -> str | None:
    """A Full Wellbore date field (YYYYMMDD) as its month, by oil_sources._date's rule for what is a date."""
    s = s.strip()
    if len(s) != 8 or not s.isdigit() or s == "00000000" or not (1900 <= int(s[:4]) <= 2035 and 1 <= int(s[4:6]) <= 12):
        return None
    return f"{s[:4]}-{s[4:6]}"


def wellbore_links(path: str, log=print, plugs: dict | None = None) -> dict[str, set[str]]:
    """{entity key: API numbers} from RRC's Full Wellbore file (build_protection_depths.py holds it): each well bore's
    completion segments (02) name the oil lease or gas well it reports on, as oil_sources.wellbores reads them, so a well
    is linked to every entity its own filings name, a lease it has since left among them. The completion table links a
    well only to the entity it is on now. Where `plugs` is given, the same pass fills it with each bore's plugging facts
    for gone_before: {API: [marked plugged (its root segment's plug flag), the month of its latest date plugged (each
    plugging record's date plugged, else the date its W-3 reached RRC), the month of its latest filing (each completion
    filing's dates its W-2 or G-1 reached RRC's district office, it was completed and drilling was completed; the date
    RRC built the record, WB-FILE-DATE, is RRC's and not the bore's)]}."""
    from build_protection_depths import records                             # noqa: PLC0415 — the file's own reader
    out: dict[str, set[str]] = defaultdict(set)
    api = None
    fact: list | None = None
    counts: Counter = Counter()
    for r in records(path, counts):
        t = r[:2]
        if t == "01":
            a = r[2:10]
            api = a if a.isdigit() and int(a[3:]) else None
            fact = None
            if plugs is not None and api:
                got: list = plugs.setdefault(api, [False, None, None])
                got[0] = got[0] or r[90:91] == "Y"
                fact = got
        elif fact is not None and t == "14":
            m = _month_of(r[10:18]) or _month_of(r[2:10])
            if m and (fact[1] is None or m > fact[1]):
                fact[1] = m
        elif fact is not None and t == "03":
            for m in (_month_of(r[31:39]), _month_of(r[39:47]), _month_of(r[47:55])):
                if m and (fact[2] is None or m > fact[2]):
                    fact[2] = m
        if t == "02" and api:
            code = r[2]
            if code == "O":
                k = key_of("O", r[3:5], r[5:10])
            elif code == "G":
                k = key_of("G", r[16:18], r[3:9])
            else:
                k = None
            if k:
                out[k].add(api)
    log(f"  the Full Wellbore file: {sum(len(v) for v in out.values()):,} well-entity links on {len(out):,} entities")
    return out


def gone_before(fact, month: str) -> bool:
    """Whether a well bore's own records say it could not have produced in `month` or after: marked plugged, its latest
    date plugged before that month, and no filing of its after that date (a re-entry would file one)."""
    if not fact:
        return False
    plugged, plug, filed = fact
    return bool(plugged and plug and plug < month and not (filed and filed > plug))


def gone_from(fact) -> str | None:
    """The first month a well bore's own records say it could not produce in, by gone_before's rule: the month after its
    latest date plugged, where it is marked plugged and no filing of its comes after that date. None otherwise.
    gone_before(fact, month) is gone_from(fact) <= month."""
    if not fact:
        return None
    plugged, plug, filed = fact
    if not (plugged and plug) or (filed and filed > plug):
        return None
    y, m = int(plug[:4]), int(plug[5:7])
    return f"{y + (m == 12):04d}-{m % 12 + 1:02d}"


def sole_window(wells, plugs: dict) -> tuple[str, str, str | None] | None:
    """Of an entity's several well bores on file, the one left once every other is gone by its own records: (API, the
    first month it is left alone, its own first month gone, or None where its records do not say it is). None where two
    or more bores are never gone, or the last two go in one month. A bore that came on after the others' plugging and
    was itself plugged moves the month on; one that came on and was not plugged leaves none."""
    if len(wells) < 2:
        return None
    g = sorted(((gone_from(plugs.get(a)), a) for a in wells), key=lambda x: (x[0] is None, x[0] or ""))
    (m2, _a2), (m1, a1) = g[-2], g[-1]
    if m2 is None or m1 == m2:
        return None
    return a1, m2, m1


def sole_producer(wells, span: tuple[str | None, str | None], plugs: dict) -> str | None:
    """Of an entity's several well bores on file, the one not gone_before its first month on file with production
    (span: its first and last, produced_span), where exactly one is and it is not gone_before the last either: by the
    bores' own records the entity's months on file are that bore's alone. None otherwise (an entity that filed
    production after its one bore left was gone has a producer its file does not hold), and for an entity with one
    bore on file, which is that bore's already."""
    first, last = span
    if not first or not last or len(wells) < 2:
        return None
    live = [a for a in wells if not gone_before(plugs.get(a), first)]
    return live[0] if len(live) == 1 and not gone_before(plugs.get(live[0]), last) else None


def produced_span(*series) -> tuple[str | None, str | None]:
    """An entity's first and last months filed with production, from its stored months (closed history and recent
    window): a month flagged filed with any of the four volumes not zero, as oil_sources.leases takes a lease's first
    and last months."""
    ms = [m for rec in series if rec for m, v in _expand(rec).items()
          if v[0] == "Y" and any(x not in (None, 0) for x in v[1:])]
    return (month_str(min(ms)), month_str(max(ms))) if ms else (None, None)


def first_produced(*series) -> str | None:
    """An entity's first month filed with production (produced_span)."""
    return produced_span(*series)[0]


def sole_from(wells, span: tuple[str | None, str | None], plugs: dict) -> dict | None:
    """The index's sole_from for an entity with no sole producer: the bore left and the month it is left alone from
    (sole_window), where that month falls after the entity's first month filed with production and not after its last,
    and the bore left is not gone itself by that last month (sole_producer's reason)."""
    first, last = span
    win = sole_window(wells, plugs) if first and last else None
    if not win or not first or not last or not (first < win[1] <= last) or (win[2] and win[2] <= last):
        return None
    return {"api": win[0], "from": win[1]}


SOLE_RULE = ("an entity with several well bores on file names a sole_producer where every other bore was plugged "
             "before its first month on file with production (first_produced) by its own records: marked plugged, its "
             "latest date plugged before that month, and no filing of its after that date; and where that bore was not "
             "itself plugged, by the same records, before the entity's last month on file with production, which "
             "would leave a producer its file does not hold. Its months on file are that bore's alone; its wells stay "
             "every bore on file")
SOLE_FROM_RULE = ("an entity with several well bores on file and no sole_producer names sole_from {api, from} where, "
                  "by the same records, one bore is left once every other is plugged: from the month after the last "
                  "of their dates plugged, which falls after the entity's first month filed with production and not "
                  "after its last, and where that bore was not itself plugged before that last month. Its months from "
                  "then are that bore's alone")


def districts(z: zipfile.ZipFile) -> dict[str, str]:
    """{the dump's district number: RRC's district}, from the dump's own district table ("10" is District 08, "07"
    District 6E); its office columns are not read."""
    out: dict[str, str] = {}
    it = _members(z, GD)
    ix = {h: i for i, h in enumerate(next(it))}
    for line in it:
        f = line.rstrip("\r\n").split("}")
        if len(f) > max(ix["DISTRICT_NO"], ix["DISTRICT_NAME"]) and f[ix["DISTRICT_NO"]].strip():
            out[f[ix["DISTRICT_NO"]].strip()] = f[ix["DISTRICT_NAME"]].strip()
    return out


def home_county(apis: set[str]) -> str:
    """The county code most of an entity's wells carry, the lowest on a tie; 000 with no well on file."""
    if not apis:
        return NO_WELL
    n = Counter(a[:3] for a in apis)
    top = max(n.values())
    return min(c for c, v in n.items() if v == top)


def _int(s: str) -> int | None:
    s = s.strip()
    return int(s) if s and s.lstrip("-").isdigit() else None


def split_rows(z: zipfile.ZipFile, home: dict[str, str], tmp: str, log=print) -> tuple[dict, str | None]:
    """One pass over the lease cycle table: each row's key, month, flag, four volumes and operator number to the
    bucket file of its entity's county (the table is not grouped by entity). Returns the pass's counts and the latest
    month any entity reported production in, the wells store's latest month by the same rule. The table also carries
    the reporting cycle's coming months, not filed or filed at nothing: the build drops each row past that month and
    counts them."""
    it = _members(z, LC)
    hdr = next(it)
    ix = {h: i for i, h in enumerate(hdr)}
    first_name = min(ix[n] for n in NAMES)
    need = [ix["OIL_GAS_CODE"], ix["DISTRICT_NO"], ix["LEASE_NO"], ix["CYCLE_YEAR_MONTH"], ix["OPERATOR_NO"],
            ix["PROD_REPORT_FILED_FLAG"]] + [ix[c] for _s, c, _u in STREAMS]
    if max(need) >= first_name:
        raise SystemExit("REFUSING: a column this reads sits among the name columns; the table's layout moved")
    cut = first_name                                             # split short of the names: they are never read
    io_, idist, ilease, iym, iop, ifl = need[:6]
    ivol = need[6:]
    writers: dict[str, Any] = {}
    counts: Counter = Counter()
    latest = None
    for line in it:
        f = line.split("}", cut)
        counts["rows"] += 1
        k = key_of(f[io_], f[idist], f[ilease])
        ym = f[iym].strip()
        if k is None or len(ym) != 6 or not ym.isdigit():
            counts["rows_without_a_key_or_month"] += 1
            continue
        flag = f[ifl].strip() or "?"
        vols = [f[i].strip() for i in ivol]
        if (latest is None or ym > latest) and any(v not in ("", "0") for v in vols):
            latest = ym
        cc = home.get(k, NO_WELL)
        w = writers.get(cc)
        if w is None:
            w = writers[cc] = gzip.open(os.path.join(tmp, f"{cc}.tsv.gz"), "wt", compresslevel=1, encoding="ascii")
        w.write("\t".join([k, ym, flag, *vols, f[iop].strip()]) + "\n")
        counts[f"flag_{flag}"] += 1
    for w in writers.values():
        w.close()
    log(f"  lease cycle table: {counts['rows']:,} rows into {len(writers)} county buckets, latest month with production {latest}")
    return dict(counts), latest


def _series(rows: list[tuple], m0: int, m1: int, counts: Counter) -> dict:
    """An entity's months m0..m1 as flags, one array per stream with a figure anywhere, and operator change points."""
    n = m1 - m0 + 1
    flags = ["-"] * n
    arr: dict[str, list[int | None]] = {s: [None] * n for s, _c, _u in STREAMS}
    ops: list[list] = []
    last_op = None
    for (m, flag, vols, op) in rows:
        if m < m0 or m > m1:
            continue
        i = m - m0
        if flags[i] != "-":
            counts["duplicate_months"] += 1                         # a second row for the month: the first is kept
            continue
        flags[i] = flag
        figures = [_int(v) for v in vols]
        if flag == "N" and not any(figures):
            pass                                                    # not filed is not zero: the figures stay null
        else:
            if flag == "N":
                counts["not_filed_months_with_a_figure"] += 1
            for (s, _c, _u), v in zip(STREAMS, figures):
                arr[s][i] = v if v is not None else 0
                if v is not None and v < 0:
                    counts["negative_figures"] += 1
        if op and op != last_op:
            ops.append([month_str(m), op])
            last_op = op
    out: dict[str, Any] = {"s": month_str(m0), "f": "".join(flags)}
    for s, _c, _u in STREAMS:
        if any(v for v in arr[s] if v):
            out[s] = arr[s]
    if ops:
        out["op"] = ops
    return out


def _bucket(path: str, last: int, counts: Counter) -> dict[str, list[tuple]]:
    by: dict[str, list[tuple]] = defaultdict(list)
    with gzip.open(path, "rt", encoding="ascii") as fh:
        for line in fh:
            p = line.rstrip("\n").split("\t")
            m = month_index(p[1])
            if m > last:
                counts["rows_past_the_latest_month"] += 1         # the cycle's coming months, not reports
                continue
            by[p[0]].append((m, p[2], p[3:7], p[7]))
    for rows in by.values():
        rows.sort(key=lambda r: r[0])
    return by


def _expand(rec: dict) -> dict[int, tuple]:
    """{month index: (flag, oil, gas, cnd, csg)} for a stored series."""
    m0 = month_index(rec["s"].replace("-", ""))
    out = {}
    for i, fl in enumerate(rec["f"]):
        if fl != "-":
            out[m0 + i] = (fl,) + tuple((rec.get(s) or [None] * len(rec["f"]))[i] for s, _c, _u in STREAMS)
    return out


def _write(path: str, obj: Any) -> None:
    """A store through a .part file, gzipped with no name or time in its header (build_oil_wells.write_gz's form), so
    the same content writes the same bytes and git stores nothing new for a county whose history did not change."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with open(tmp, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as gz:
        gz.write(json.dumps(obj, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    os.replace(tmp, path)


def _read(path: str) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _note(path: str) -> dict:
    p = path + ".json"
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def build(pdq: str = PDQ, out: str = OUT, reclose: bool = False, log=print, wellbore: str | None = WELLBORE) -> dict:
    z = zipfile.ZipFile(pdq)
    note = _note(pdq)
    meta_path = os.path.join(out, "meta.json")
    old = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else None
    log("  completions: the wells on each entity")
    wells = wells_by_entity(z)
    links = {"completion_table": sum(len(v) for v in wells.values()), "added_by_the_wellbore_file": 0}
    plugs: dict = {}
    if wellbore and os.path.exists(wellbore):
        for k, apis in wellbore_links(wellbore, log, plugs=plugs).items():
            new = apis - wells.get(k, set())
            if new:
                wells[k] |= new
                links["added_by_the_wellbore_file"] += len(new)
    elif wellbore:
        raise SystemExit(f"REFUSING: {wellbore} is not held; build_protection_depths.py --fetch downloads it (or pass --no-wellbore)")
    home = {k: home_county(v) for k, v in wells.items()}
    first_build = old is None
    index_path = os.path.join(out, "index.json.gz")
    moved = 0
    if not first_build and not reclose and os.path.exists(index_path):
        filed_under = {k: v["cc"] for k, v in _read(index_path)["entities"].items()}
        moved = sum(1 for k, c in filed_under.items() if home.get(k, NO_WELL) != c)
        home.update(filed_under)                      # its closed history stays where it is filed until --reclose
    tmp = tempfile.mkdtemp(prefix="oilprod-")
    try:
        got_counts, latest = split_rows(z, home, tmp, log)
        counts = Counter(got_counts)
        if moved:
            counts["entities_kept_in_the_county_their_history_is_filed_under"] = moved
        buckets = sorted(f[:-7] for f in os.listdir(tmp) if f.endswith(".tsv.gz"))
        if latest is None:
            raise SystemExit("REFUSING: the lease cycle table held no month")
        if first_build or reclose:
            closed_through = month_index(f"{int(latest[:4]) - 2:04d}12")
        else:
            closed_through = month_index(old["closed_through"].replace("-", ""))
        revisions = (json.load(open(os.path.join(out, "revisions.json"), encoding="utf-8"))
                     if os.path.exists(os.path.join(out, "revisions.json")) else {"refreshes": []})
        changes: list[list] = []
        recent: dict[str, dict] = {}
        index: dict[str, dict] = {}
        lo_recent = closed_through + 1
        hi = month_index(latest)
        written: set[str] = set()
        for cc in buckets:
            by = _bucket(os.path.join(tmp, f"{cc}.tsv.gz"), hi, counts)
            closed: dict[str, dict] = {}
            for k, rows in by.items():
                ms = [r[0] for r in rows]
                old_ms = [m for m in ms if m <= closed_through]       # each part runs from its first row to its last
                new_ms = [m for m in ms if m > closed_through]
                if old_ms:
                    closed[k] = _series(rows, old_ms[0], old_ms[-1], counts)
                if new_ms:
                    recent[k] = _series(rows, new_ms[0], new_ms[-1], counts)
                filed = sum(1 for r in rows if r[1] == "Y")
                index[k] = {"cc": cc, "first": month_str(ms[0]), "last": month_str(ms[-1]), "filed": filed,
                            "not_filed": sum(1 for r in rows if r[1] == "N")}
                if wells.get(k):
                    index[k]["wells"] = sorted(wells[k])
                    span = produced_span(closed.get(k), recent.get(k))
                    one = sole_producer(index[k]["wells"], span, plugs)
                    if one:
                        index[k]["sole_producer"], index[k]["first_produced"] = one, span[0]
                    else:
                        late = sole_from(index[k]["wells"], span, plugs)
                        if late:
                            index[k]["sole_from"] = late
            path = os.path.join(out, "closed", f"{cc}.json.gz")
            if first_build or reclose or not os.path.exists(path):
                if closed:
                    _write(path, {"county_code": cc, "closed_through": month_str(closed_through), "entities": closed})
                    written.add(f"{cc}.json.gz")
            else:
                held = _read(path)["entities"]
                for k in sorted(set(held) | set(closed)):
                    a, b = _expand(held.get(k) or {"s": "0000-01", "f": ""}), _expand(closed.get(k) or {"s": "0000-01", "f": ""})
                    for m in sorted(set(a) | set(b)):
                        if a.get(m) != b.get(m):
                            changes.append([k, month_str(m), list(a.get(m) or ["-"]), list(b.get(m) or ["-"])])
        cdir = os.path.join(out, "closed")
        if (first_build or reclose) and os.path.isdir(cdir):
            for f in sorted(os.listdir(cdir)):        # a county no entity's history is filed under any more
                if f.endswith(".json.gz") and f not in written:
                    os.remove(os.path.join(cdir, f))
                    counts["closed_files_removed"] += 1
        _write(os.path.join(out, "recent.json.gz"), {"from": month_str(lo_recent), "to": month_str(hi), "entities": recent})
        _write(index_path, {"entities": index})
        if not first_build and not reclose:
            revisions["refreshes"].append({"dump_listed": note.get("listed_modified"), "built": _dt.date.today().isoformat(),
                                           "closed_through": month_str(closed_through), "changed_months": len(changes),
                                           "changes": changes})
        elif reclose:
            revisions["refreshes"].append({"dump_listed": note.get("listed_modified"), "built": _dt.date.today().isoformat(),
                                           "reclosed_through": month_str(closed_through),
                                           "what": "the closed history rewritten from this dump, the revisions above it applied"})
        storeio.write_json(os.path.join(out, "revisions.json"), revisions, indent=1)
        listed = (note.get("listed_modified") or "")[:10] or None
        got = (note.get("downloaded") or note.get("retrieved") or "")[:10] or None
        meta = {
            "version": VERSION, "built": _dt.date.today().isoformat(), "retrieved": got, "published": listed,
            "source": "RRC Production Data Query dump (PDQ_DSV.zip), its lease cycle and well completion tables",
            "source_link": note.get("link"), "source_bytes": note.get("bytes"),
            "latest_month": month_str(hi), "closed_through": month_str(closed_through),
            "recent_from": month_str(lo_recent), "entities": len(index),
            "oil_leases": sum(1 for k in index if k.startswith("O-")), "gas_wells": sum(1 for k in index if k.startswith("G-")),
            "entities_with_wells": sum(1 for v in index.values() if v.get("wells")),
            "entities_with_a_sole_producer": sum(1 for v in index.values() if v.get("sole_producer")),
            "sole_producer": SOLE_RULE,
            "entities_with_a_sole_producer_from_a_month": sum(1 for v in index.values() if v.get("sole_from")),
            "sole_from": SOLE_FROM_RULE,
            "well_links": links,
            "wells_from": ("the dump's completion table, which links a well to the entity it reports on now, and RRC's "
                           "Full Wellbore file, whose completion segments name every entity a well bore's own filings "
                           "name, a lease it has since left among them"),
            "counties": len(buckets), "counts": dict(sorted(counts.items())),
            "streams": {s: {"column": c, "unit": u} for s, c, u in STREAMS},
            "districts": dict(sorted(districts(z).items())),
            "the_key": ("oil or gas, the dump's district number and RRC's six-digit lease or gas identification number, "
                        "as the dump files them: O-10-012345 is an oil lease in RRC's District 08, by `districts`"),
            "kept": ("RRC's entity key (oil lease number or gas well identification number, with its district), the "
                     "operator (P-5) number that reported each month, the wells' API numbers, the filed flag and the four "
                     "volumes as RRC holds them (Ethan, 2026-11-10: lease and operator numbers kept, names never)"),
            "not_kept": "lease, operator, field and well names; field numbers; well numbers",
            "a_month": ("f holds a month's state from s on: Y filed, N not filed, - outside the reporting cycle. A month "
                        "not filed has null volumes, never 0; a month filed with nothing produced is 0"),
            "an_entity": ("an oil lease, which may hold many wells and reports them together, or a gas well, which "
                          "reports alone; a lease's production is the lease's and is never split among its wells"),
            "is_not": ("what operators reported to RRC, as RRC holds it on the dump's date: not a sale, a revenue "
                       "statement, an allocation to wells, a reserve or a forecast"),
        }
        storeio.write_json(meta_path, meta, indent=1, sort_keys=True)
        log(f"  {len(index):,} entities ({meta['oil_leases']:,} oil leases, {meta['gas_wells']:,} gas wells), latest month "
            f"{meta['latest_month']}, closed through {meta['closed_through']}; "
            f"{'first build' if first_build else ('reclosed' if reclose else f'{len(changes):,} closed months changed')}")
        return meta
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def mark_sole_producers(out: str = OUT, wellbore: str = WELLBORE, log=print) -> dict:
    """The index's sole producers, marked from the store as held and the Full Wellbore file without the dump: each
    entity's first month on file with production from its held months, and the bores' plugging facts, by build()'s
    rule and functions. Only the index, and meta's count and rule, change. Refused while revisions.json holds a
    changed month, as the held months are then not all the dump's."""
    if not os.path.exists(wellbore):
        raise SystemExit(f"REFUSING: {wellbore} is not held; build_protection_depths.py --fetch downloads it")
    rv = os.path.join(out, "revisions.json")
    held = (json.load(open(rv, encoding="utf-8")).get("refreshes") or []) if os.path.exists(rv) else []
    if any(r.get("changed_months") for r in held):
        raise SystemExit("REFUSING: revisions.json holds changed months; build afresh (--reclose) to mark them")
    index_path, meta_path = os.path.join(out, "index.json.gz"), os.path.join(out, "meta.json")
    index = _read(index_path)["entities"]
    plugs: dict = {}
    wellbore_links(wellbore, log, plugs=plugs)
    series: dict[str, list] = defaultdict(list)
    cdir = os.path.join(out, "closed")
    for f in sorted(os.listdir(cdir)):
        if f.endswith(".json.gz"):
            for k, rec in _read(os.path.join(cdir, f))["entities"].items():
                series[k].append(rec)
    for k, rec in _read(os.path.join(out, "recent.json.gz"))["entities"].items():
        series[k].append(rec)
    n = n_from = 0
    for k, v in index.items():
        v.pop("sole_producer", None)
        v.pop("first_produced", None)
        v.pop("sole_from", None)
        if v.get("wells"):
            span = produced_span(*series.get(k, []))
            one = sole_producer(v["wells"], span, plugs)
            if one:
                v["sole_producer"], v["first_produced"] = one, span[0]
                n += 1
            else:
                late = sole_from(v["wells"], span, plugs)
                if late:
                    v["sole_from"] = late
                    n_from += 1
    _write(index_path, {"entities": index})
    meta = json.load(open(meta_path, encoding="utf-8"))
    meta["entities_with_a_sole_producer"] = n
    meta["sole_producer"] = SOLE_RULE
    meta["entities_with_a_sole_producer_from_a_month"] = n_from
    meta["sole_from"] = SOLE_FROM_RULE
    storeio.write_json(meta_path, meta, indent=1, sort_keys=True)
    log(f"  {n:,} entities name a sole producer, and {n_from:,} one bore's own from a month")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="RRC's monthly production by reporting entity, statewide")
    ap.add_argument("--pdq", default=PDQ)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--wellbore", default=WELLBORE, help="RRC's Full Wellbore file, for the leases a well has left")
    ap.add_argument("--no-wellbore", action="store_true", help="link wells by the completion table alone")
    ap.add_argument("--reclose", action="store_true",
                    help="move closed_through to December two years before the latest month and rewrite the closed history")
    ap.add_argument("--sole-producers", action="store_true",
                    help="mark each entity's sole producer in the held index, from the held months and the Full "
                         "Wellbore file")
    a = ap.parse_args(argv)
    if not a.no_wellbore and os.path.exists(a.wellbore):
        from build_protection_depths import whole                           # noqa: PLC0415 — the file's own reader
        whole(a.wellbore)
    if a.sole_producers:
        mark_sole_producers(a.out, a.wellbore)
        return 0
    if not os.path.exists(a.pdq):
        raise SystemExit(f"REFUSING: {a.pdq} is not held; build_oil_wells.py --fetch downloads it under the network rule")
    build(a.pdq, a.out, a.reclose, wellbore=None if a.no_wellbore else a.wellbore)
    return 0


if __name__ == "__main__":
    sys.exit(main())
