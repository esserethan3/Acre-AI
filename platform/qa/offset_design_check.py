"""A reader for the offset design rows, apart from build_oil_wells.py, oil_sources.py, build_oil_production.py,
build_oil_design.py, oilwells.py and oildesign.py: RRC's Full Wellbore file, its Production Data Query dump, its W-10
and G-10 files and FracFocus's registry as held, and the bottom spots RRC publishes, read live. Each offset's proppant
per foot and the design read's own figures are the stores', as held.

    python3 platform/qa/offset_design_check.py platform/etl/golden/oilfield_parcels.json OUT.json
    python3 platform/qa/offset_design_check.py --self-test

WHAT IT READS.
    dbf900     data/water/raw/rrc_wellbore/dbf900.txt.gz, held as the oil wells reader holds it, at the positions RRC's
               guide to the file (wba091) gives and nowhere else: the root's API number, total depth and plug flag
               (01, columns 3-10, 29-33 and 91); each completion's oil lease (its district and number, columns 4-5 and
               6-10) or gas well (its identification number and district, columns 4-9 and 17-18) (02), joined in
               memory to the dump and never kept or printed; each filing's file, W-2/G-1, completion and drilling
               completion dates (03, columns 11-18, 32-39, 40-47 and 48-55); each perforation's top and bottom (07,
               columns 6-10 and 11-15); each formation's name and depth (09, columns 6-37 and 38-42); the new
               location's WGS84 latitude and longitude (13, columns 133-142 and 143-152); and each plugging record's
               date plugged and the date its W-3 reached RRC (14, columns 11-18 and 3-10).
    daf318     each horizontal permit's API number, and spots, RRC's bottom locations on the Texas Open Data Portal
               (uumf-5r4y) read live, both as the oil wells reader reads them.
    PDQ        data/water/raw/rrc_pdq/PDQ_DSV.zip, held to the size and sha256 its note and the wells store's record
               give: OG_WELL_COMPLETION's oil or gas code, district, lease number and API county and unique numbers
               (never the well number); OG_LEASE_CYCLE's oil or gas code, district, lease number, month, filed flag
               and four volumes, nothing past them split out (no lease, operator or field name); and
               GP_DATE_RANGE_CYCLE's newest production month.
    FracFocus  data/water/raw/fracfocus/FracFocusCSV.zip, held to the size the wells store records: of the
               FracFocusRegistry files' rows, by column index, the disclosure id, the job's start and end dates, the
               API number, the true vertical depth and the total base water, and no other column (no operator, well
               name, supplier, trade name, purpose, ingredient or CAS number).
    tests      the W-10 and G-10 files at the positions their tape manuals give, as the produced-water tests reader
               reads them (well_tests_check), the G-10's daily gas kept beside its water: each completion's latest
               test in the 24 months to its file's own date.
    stores     each offset's proppant per foot (data/oil/wells/): its pounds come of FracFocus's ingredient rows,
               which no reader reads; and the design read (data/oil/design_read.json): its ranges, its window from a
               job to a first producing month and its months, and each play's curves, skill, medians by landing
               formation and water on test, which are its model's and its training set's.

THE RULES IT READS BY. A well bore sits at its new location, else at its first bottom spot, and is an offset's
candidate where it lies less than 3 mi from the parcel's point on the GRS80 ellipsoid and is horizontal by the oil wells
reader's rule. Its lateral is its current completion's gross perforated interval, the deepest bottom less the
shallowest top (the current completion: its latest filing with a perforation record, as that reader dates filings).
Its production is its own where a lease or gas well its completions name has it alone, the completion table's wells
for that lease and every bore whose filings name it together, or where every other was gone before the lease's first
month with production (marked plugged, its latest date plugged in an earlier month, no filing of its after it) and it
was not gone before the last: its first producing month is that lease's first month filed with any of the four volumes,
and its first twelve months the twelve calendar months from it, up to the dump's newest month, a month counted only
where its report is flagged filed; a bore with two such leases, or none, is no offset. Its output is its first twelve
months' oil and condensate and a sixth of its gas and casinghead gas, per 1,000 ft of lateral. Its FracFocus jobs are
the registry's disclosures for its API number (42, ten digits or more), oldest by end date (else start) first; its job
is the first that gives base water, and its water per foot that job's gallons over 42 and its lateral, to the
hundredth. An offset first produced from 2016 to the read's last first month, no more than one month before its job
ended or six after it (the read's window), inside the read's ranges of lateral, proppant and water per foot; its first
twelve months all filed and at least nine with production, else set aside; four offsets or more, else the row is
silent. The play is said by place (in the Permian box, west of 100.4 W and north of 30.6 N, by USGS's units: the
Delaware's or the Midland's shale units, the Province's other units for the shelf and platform, else other): a play
the store names by its field name is not read. A horizontal landed in the deepest of its play's targets whose top
lies at or above its job's true vertical depth (1,000 to 20,000 ft, and within a tenth of its total depth where that is
on file): its own filings' shallowest top for a target, with 100 ft of slack, else the median of the tops of at least
three bores within 3,000 m that filed one; above the targets where every top known lies deeper. A test is a well's
latest that reported production: an oil well's water over its oil (the form gives tenths of a barrel), a gas well's
over its gas a million cubic feet, where it reports water or condensate.

The row's phrases are written as the row gives them and held to the row text the golden file keeps (qa_common). No
operator, lease, well or field name is read or printed; the lease and gas well numbers join a bore to its production
in memory and are never kept or printed.
"""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import io
import json
import os
import re
import statistics
import sys
import tempfile
import time
import zipfile
from collections import Counter, defaultdict
from typing import Any, Callable, Iterable, Iterator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oil_wells_check as owc                                              # noqa: E402
import qa_common as qa                                                     # noqa: E402
import well_tests_check as wtc                                             # noqa: E402

ROOT = owc.ROOT
PDQ = os.path.join(ROOT, "data", "water", "raw", "rrc_pdq", "PDQ_DSV.zip")
FRACFOCUS = os.path.join(ROOT, "data", "water", "raw", "fracfocus", "FracFocusCSV.zip")
WELLS = os.path.join(ROOT, "data", "oil", "wells")
DESIGN = os.path.join(ROOT, "data", "oil", "design_read.json")
ROW = "offset_design"
RADIUS_M = 3 * qa.MILE
LANDING_M = 3000.0
FIRST_MIN = "2016-01"
MIN_OFFSETS = 4
MIN_PRODUCING = 9
LANDING_MIN_TOPS = 3
OWN_SLACK_FT = 100
DEPTH_AGREE = 0.10
MIN_LANDING_WELLS = 30
MIN_TESTS = 4
LC, WC, DR = "OG_LEASE_CYCLE_DATA_TABLE.dsv", "OG_WELL_COMPLETION_DATA_TABLE.dsv", "GP_DATE_RANGE_CYCLE_DATA_TABLE.dsv"
TAIL = ("a pattern in what offset wells did and what came of it, not an engineering design or a forecast: the landing "
        "formation is named from filed tops, not the bench within it, and the rock beyond depth and place is not in "
        "it, nor is the operator")

# ---------------------------------------------------------------- each play's targets, shallow to deep
ABOVE = "above the play's targets"
TARGETS: dict[str, tuple[tuple[str, str], ...]] = {
    "Permian (Midland)": (
        ("San Andres", r"^SAN ANDREA?S\b"), ("Clear Fork", r"^(?:CLEAR ?FORK|LEONARD)"),
        ("Spraberry", r"^(?:SPRAY?BERRY|JO MILL)"), ("Dean", r"^DEAN\b"), ("Wolfcamp", r"^WOLF ?CAMP"),
        ("below the Wolfcamp",
         r"^(?:STRAWN|ATOKA|BARNETT?\b|WOODFORD|MISSISSIPP|CISCO|CANYON|PENNSYLVANIAN|CLINE)")),
    "Permian (Delaware)": (
        ("Delaware Mountain Group",
         r"^(?:BELL CANYON|CHERRY CANYON|BRUSHY CANYON|DELAWARE|FORD[- /]+DELAWARE|LAMAR)"),
        ("Bone Spring", r"^(?:AVALON|(?:1ST|2ND|3RD|FIRST|SECOND|THIRD) BONE ?SPRINGS?|BONE ?SPRINGS?)"),
        ("Wolfcamp", r"^WOLF ?CAMP"),
        ("below the Wolfcamp", r"^(?:STRAWN|ATOKA|BARNETT?\b|WOODFORD|MISSISSIPP|PENNSYLVANIAN|MORROW)")),
    "Eagle Ford": (
        ("Austin Chalk", r"^(?:HAWKVILLE )?AUSTIN CH(?:ALK|K)\b"), ("Eagle Ford", r"^(?:BRISCOE RANCH )?EAGLE ?FORD"),
        ("below the Eagle Ford", r"^(?:BUDA|GEORGETOWN|EDWARDS|PEARSALL|GLEN ROSE)")),
    "Haynesville": (
        ("Cotton Valley", r"^COTTON VALLEY"), ("Haynesville or Bossier", r"^(?:HAYNESVILL?E?|BOSSIER)")),
    "Barnett": (("Barnett", r"^BARNETT?\b"), ("below the Barnett", r"^(?:VIOLA|ELLENBURGER)")),
}
TARGETS["Permian (shelf and platform)"] = TARGETS["Permian (Midland)"]
_RX = {p: tuple((c, re.compile(rx)) for c, rx in t) for p, t in TARGETS.items()}
_BASE = re.compile(r"^(?:BASE OF |BASE/|BASE |B\. ?|B/)")
_TOP = re.compile(r"^(?:TOP OF |TOP/|TOP |T\. ?|T/|T )")
_BENCH = re.compile(r"^(?:UPPER |UPR\.? |UP\. |U\. ?|U/|U |MIDDLE |MID\.? |M\. |LOWER |LWR\.? |LO\. |L\. ?|L/|L )")


def play_at(lat: float, lon: float) -> str:
    """The play by place alone: the store's rule reads a field name first, which no reader reads."""
    if lon > -95.2 and lat > 31.0:
        return "Haynesville"
    if 27.5 <= lat <= 30.2 and -100.6 <= lon <= -96.0:
        return "Eagle Ford"
    if lon < -100.4 and lat > 30.6:
        return qa.permian_play(lat, lon)
    return "other"


def target_of(name: str, play: str) -> str | None:
    """The target a filed formation name tops: its remarks dropped, the name in its brackets where it has them, a base
    never a top, a leading top or bench word dropped."""
    b = re.sub(r"\s*-\s.*$", "", " ".join(str(name).upper().split()))
    m = re.search(r"\(([^()]*)\)", b)
    if m and m.group(1).strip():
        b = m.group(1).strip()
    if _BASE.match(b):
        return None
    b = _BENCH.sub("", _TOP.sub("", b, count=1), count=1)
    return next((c for c, rx in _RX.get(play, ()) if rx.search(b)), None)


# ---------------------------------------------------------------- the files as held

def held_zip(path: str, source: str) -> dict[str, Any]:
    """The production dump to its note and the wells store's record (size, listing date and sha256)."""
    return owc.held(path, source)


def held_fracfocus(path: str = FRACFOCUS, meta_path: str = owc.STORE_META) -> dict[str, Any]:
    """FracFocus's download to the size the wells store records of it; it has no note of its own."""
    with open(meta_path, encoding="utf-8") as fh:
        rec = json.load(fh).get("fracfocus") or {}
    size = os.path.getsize(path)
    if size != rec.get("bytes"):
        raise SystemExit(f"{path}: {size:,} bytes, the wells store's record {rec.get('bytes')}")
    return {"bytes": size}


# ---------------------------------------------------------------- the Full Wellbore file

def month_of(b: bytes) -> str | None:
    """A date field (CCYYMMDD) as its month, 1900 to 2035."""
    t = b.decode("ascii", "replace").strip()
    if len(t) != 8 or not t.isdigit() or t == "00000000":
        return None
    y, m = int(t[:4]), int(t[4:6])
    return f"{y:04d}-{m:02d}" if 1900 <= y <= 2035 and 1 <= m <= 12 else None


def entity(r: bytes) -> tuple[str, int, int] | None:
    """A completion segment's oil lease (O, district, lease) or gas well (G, district, identification number)."""
    code = r[2:3]
    if code == b"O" and r[3:5].isdigit() and r[5:10].isdigit():
        return ("O", int(r[3:5]), int(r[5:10]))
    if code == b"G" and r[3:9].isdigit() and r[16:18].isdigit():
        return ("G", int(r[16:18]), int(r[3:9]))
    return None


def _bore(api: str, td: bytes, plug: bytes, loc: tuple[float, float] | None, recs: list[bytes],
          latest: dt.date) -> dict[str, Any]:
    """One well bore from its records: its completions' entities and its filings in file order, each with its date
    (as the oil wells reader dates it), its perforations' tops and bottoms and its formations' depths."""
    filings: list[dict[str, Any]] = []
    keys: list[tuple[str, int, int]] = []
    f: dict[str, Any] | None = None
    for r in recs:
        t = r[:2]
        if t == b"02":
            f = None
            k = entity(r)
            if k and k not in keys:
                keys.append(k)
        elif t == b"03":
            f = {"date": owc.day(r[31:39], latest) or owc.day(r[39:47], latest) or owc.day(r[10:18], latest),
                 "perfs": [], "tops": [], "forms": []}
            filings.append(f)
        elif t == b"07" and f is not None:
            f["perfs"].append(owc._int(r[10:15]))
            f["tops"].append(owc._int(r[5:10]))
        elif t == b"09" and f is not None:
            f["forms"].append((" ".join(r[5:37].decode("latin-1").split()), owc._int(r[37:42])))
    return {"api": api, "td": owc._int(td), "plugged": plug == b"Y", "loc": loc, "filings": filings, "keys": keys}


def _records(path: str) -> Iterator[bytes]:
    with gzip.open(path, "rb") as fh:
        head = fh.read(300)
    if head[:2] != b"01" or b"\n" not in head:
        raise SystemExit(f"{path}: not ASCII records a line, a well bore root (01) first, as the file was held")
    with gzip.open(path, "rb") as fh:
        yield from fh


def scan_near(path: str, boxes: list[tuple[float, float, float, float]], wanted: set[str],
              latest: dt.date) -> dict[str, dict[str, Any]]:
    """The well bores whose new location lies in one of `boxes`, and those with none whose API number is `wanted`."""
    out: dict[str, dict[str, Any]] = {}
    cur: list[Any] | None = None

    def done(c: list[Any] | None) -> None:
        if c is None or c[0] is None:
            return
        api, td, plug, loc, recs = c
        if loc is not None:
            if not any(s <= loc[0] <= n and w <= loc[1] <= e for s, w, n, e in boxes):
                return
        elif api not in wanted:
            return
        out[api] = _bore(api, td, plug, loc, recs, latest)

    for raw in _records(path):
        t = raw[:2]
        if t == b"01":
            done(cur)
            a = raw[2:10].decode("ascii", "replace")
            cur = [a if a.isdigit() and int(a[3:]) else None, raw[28:33], raw[90:91], None, []]
        elif cur is None:
            continue
        elif t == b"13":
            la, lo = owc.signed(raw[132:142]), owc.signed(raw[142:152])
            if la and lo:
                cur[3] = (la, -abs(lo))
        elif t in (b"02", b"03", b"07", b"09"):
            cur[4].append(raw)
    done(cur)
    return out


def scan_links(path: str, keys: set[tuple[str, int, int]],
               apis: set[str]) -> tuple[dict[tuple[str, int, int], set[str]], dict[str, list[Any]]]:
    """({entity: the API numbers whose filings name it}, {API: [marked plugged, its latest month plugged, its latest
    month filed]}) for the entities in `keys`, and the bores that name one of them or whose API number is in `apis`."""
    links: dict[tuple[str, int, int], set[str]] = defaultdict(set)
    facts: dict[str, list[Any]] = {}
    cur: list[Any] | None = None

    def done(c: list[Any] | None) -> None:
        if c is None or c[0] is None:
            return
        api, plug, named, plugged_m, filed_m = c
        mine = [k for k in named if k in keys]
        for k in mine:
            links[k].add(api)
        if mine or api in apis:
            facts[api] = [plug, plugged_m, filed_m]

    for raw in _records(path):
        t = raw[:2]
        if t == b"01":
            done(cur)
            a = raw[2:10].decode("ascii", "replace")
            cur = [a if a.isdigit() and int(a[3:]) else None, raw[90:91] == b"Y", [], None, None]
        elif cur is None:
            continue
        elif t == b"02":
            k = entity(raw)
            if k:
                cur[2].append(k)
        elif t == b"14":
            m = month_of(raw[10:18]) or month_of(raw[2:10])
            if m and (cur[3] is None or m > cur[3]):
                cur[3] = m
        elif t == b"03":
            for m in (month_of(raw[31:39]), month_of(raw[39:47]), month_of(raw[47:55])):
                if m and (cur[4] is None or m > cur[4]):
                    cur[4] = m
    done(cur)
    return links, facts


def gone_from(fact: list[Any] | None) -> str | None:
    """The first month a bore's own records say it could not produce in: the month after its latest month plugged,
    where it is marked plugged and no filing of its comes after that month."""
    if not fact:
        return None
    plugged, plug, filed = fact
    if not (plugged and plug) or (filed and filed > plug):
        return None
    y, m = int(plug[:4]), int(plug[5:7])
    return f"{y + (m == 12):04d}-{m % 12 + 1:02d}"


def gone_before(fact: list[Any] | None, month: str) -> bool:
    g = gone_from(fact)
    return g is not None and g <= month


# ---------------------------------------------------------------- the Production Data Query dump

Key = tuple[str, int, int]


def pdq_key(code: str, dist: str, lease: str) -> Key | None:
    code, dist, lease = code.strip(), dist.strip(), lease.strip()
    if code not in ("O", "G") or not dist.isdigit() or not lease.isdigit():
        return None
    return (code, int(dist), int(lease))


def _lines(z: zipfile.ZipFile, name: str) -> Iterator[bytes]:
    with z.open(name) as raw:
        yield from io.BufferedReader(raw, 1 << 20)          # type: ignore[arg-type]


def _header(it: Iterator[bytes], want: tuple[str, ...], what: str) -> list[int]:
    hdr = next(it).decode("latin-1").rstrip("\r\n").split("}")
    missing = [h for h in want if h not in hdr]
    if missing:
        raise SystemExit(f"{what}: no column {missing} in the dump as held")
    return [hdr.index(h) for h in want]


def newest_month(z: zipfile.ZipFile) -> str:
    """GP_DATE_RANGE_CYCLE's newest production month, YYYY-MM."""
    it = _lines(z, DR)
    (i,) = _header(it, ("NEWEST_PROD_CYCLE_YEAR_MONTH",), DR)
    v = next(it).decode("latin-1").rstrip("\r\n").split("}")[i].strip()
    if not (len(v) == 6 and v.isdigit()):
        raise SystemExit(f"{DR}: the newest production month reads {v!r}")
    return f"{v[:4]}-{v[4:]}"


def wells_on(z: zipfile.ZipFile, keys: set[Key]) -> dict[Key, set[str]]:
    """{entity: the API numbers OG_WELL_COMPLETION puts on it} for the entities in `keys`."""
    it = _lines(z, WC)
    ix = _header(it, ("OIL_GAS_CODE", "DISTRICT_NO", "LEASE_NO", "API_COUNTY_CODE", "API_UNIQUE_NO"), WC)
    cut = max(ix) + 1
    out: dict[Key, set[str]] = defaultdict(set)
    for line in it:
        f = line.decode("latin-1").split("}", cut)
        if len(f) <= max(ix):
            continue
        k = pdq_key(f[ix[0]], f[ix[1]], f[ix[2]])
        if k in keys:
            cc, un = f[ix[3]].strip(), f[ix[4]].strip()
            if cc.isdigit() and un.isdigit():
                out[k].add(f"{int(cc):03d}{int(un):05d}")
    return out


def _vol(s: str) -> int:
    s = s.strip()
    return int(s) if s and s.lstrip("-").isdigit() else 0


def lease_months(z: zipfile.ZipFile, keys: set[Key], newest: str,
                 counts: Counter) -> dict[Key, list[tuple[str, bool, int, int, int, int]]]:
    """{entity: [(month YYYY-MM, filed, oil, gas, condensate, casinghead)]} from OG_LEASE_CYCLE, for the entities in
    `keys`, a month after the dump's newest left out. A line is matched on its key first (the code, the district and
    the six-digit lease number as the table writes them), and only a matched line is split to its volumes."""
    it = _lines(z, LC)
    want = ("OIL_GAS_CODE", "DISTRICT_NO", "LEASE_NO", "CYCLE_YEAR_MONTH", "PROD_REPORT_FILED_FLAG",
            "LEASE_OIL_PROD_VOL", "LEASE_GAS_PROD_VOL", "LEASE_COND_PROD_VOL", "LEASE_CSGD_PROD_VOL")
    ix = _header(it, want, LC)
    if ix[:3] != [0, 1, 2]:
        raise SystemExit(f"{LC}: the key is not its first three columns")
    cut = max(ix) + 1
    pre = {f"{c}}}{d:02d}}}{n:06d}}}".encode("ascii"): (c, d, n) for c, d, n in keys if d < 100 and n < 10 ** 6}
    out: dict[Key, list[tuple[str, bool, int, int, int, int]]] = defaultdict(list)
    newest_ym = newest.replace("-", "")
    for line in it:
        counts["lease_cycle_rows"] += 1
        if line[1:2] == b"}" and line[4:5] == b"}" and line[11:12] == b"}":
            k = pre.get(line[:12])
            if k is None:
                continue
        else:
            counts["lease_cycle_rows_not_fixed_width"] += 1
            f0 = line.decode("latin-1").split("}", 3)
            k2 = pdq_key(f0[0], f0[1], f0[2]) if len(f0) > 3 else None
            if k2 not in keys:
                continue
            k = k2
        f = line.decode("latin-1").split("}", cut)
        ym = f[ix[3]].strip()
        if not (len(ym) == 6 and ym.isdigit()) or ym > newest_ym:
            continue
        out[k].append((f"{ym[:4]}-{ym[4:]}", f[ix[4]].strip() == "Y", _vol(f[ix[5]]), _vol(f[ix[6]]),
                       _vol(f[ix[7]]), _vol(f[ix[8]])))
    return out


def _age(first: str, month: str) -> int:
    return (int(month[:4]) - int(first[:4])) * 12 + int(month[5:7]) - int(first[5:7])


def figures(rows: list[tuple[str, bool, int, int, int, int]]) -> dict[str, Any] | None:
    """A lease's first and last months filed with production, its first twelve months' four volumes (filed months
    alone) and [months filed, months with production] among them; None for a lease that never filed production."""
    made = [r[0] for r in rows if r[1] and any(r[2:])]
    if not made:
        return None
    first, last = min(made), max(made)
    m12, filed, producing = [0, 0, 0, 0], 0, 0
    for month, ok, o, g, c, h in rows:
        if not ok or not 0 <= _age(first, month) < 12:
            continue
        filed += 1
        if o or g or c or h:
            producing += 1
            m12 = [m12[0] + o, m12[1] + g, m12[2] + c, m12[3] + h]
    return {"first": first, "last": last, "m12": m12, "y12": (filed, producing)}


def sole_producer(wells: Iterable[str], first: str, last: str, facts: dict[str, list[Any]]) -> str | None:
    """Of a lease's several bores, the one not gone before its first month with production, where only one is and it
    is not gone before the last either."""
    live = [a for a in sorted(wells) if not gone_before(facts.get(a), first)]
    return live[0] if len(live) == 1 and not gone_before(facts.get(live[0]), last) else None


def production_of(b: dict[str, Any], leases: dict[Key, dict[str, Any] | None], wells: dict[Key, set[str]],
                  facts: dict[str, list[Any]]) -> dict[str, Any] | None:
    """The bore's own production where exactly one lease its completions name is its own; None otherwise (no lease
    that filed production, none its own, or two of its own summed, which no first twelve months reads)."""
    own = []
    for k in b["keys"]:
        L = leases.get(k)
        if not L:
            continue
        on = wells.get(k) or set()
        if len(on) <= 1 or sole_producer(on, L["first"], L["last"], facts) == b["api"]:
            own.append(L)
    return own[0] if len(own) == 1 else None


# ---------------------------------------------------------------- FracFocus's registry

def _mdy(s: str) -> str | None:
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
    return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def _f(s: str) -> float | None:
    try:
        v = float((s or "").strip())
    except ValueError:
        return None
    return v if v == v else None


def frac_jobs(path: str, apis: set[str], counts: Counter) -> dict[str, list[dict[str, Any]]]:
    """{API (8 digits): [job, ...]} for the registry's Texas disclosures of the API numbers in `apis`, each job's dates,
    true vertical depth and base water as its first row gives them, oldest by end date (else start) first."""
    z = zipfile.ZipFile(path)
    jobs: dict[str, dict[str, Any]] = {}
    for name in sorted(n for n in z.namelist() if n.lower().startswith("fracfocusregistry")):
        with z.open(name) as raw:
            rd = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace"))
            hdr = [h.lstrip("﻿") for h in next(rd)]
            ix = [hdr.index(h) for h in ("DisclosureId", "JobStartDate", "JobEndDate", "APINumber", "TVD",
                                         "TotalBaseWaterVolume")]
            top = max(ix)
            for row in rd:
                counts["registry_rows"] += 1
                if len(row) <= top:
                    continue
                api = re.sub(r"\D", "", row[ix[3]])
                if not api.startswith("42") or len(api) < 10 or api[2:10] not in apis:
                    continue
                did = row[ix[0]]
                if did not in jobs:
                    jobs[did] = {"api": api[2:10], "start": _mdy(row[ix[1]]), "end": _mdy(row[ix[2]]),
                                 "tvd": _f(row[ix[4]]), "water_gal": _f(row[ix[5]])}
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for j in jobs.values():
        out[j["api"]].append(j)
    for v in out.values():
        v.sort(key=lambda j: j.get("end") or j.get("start") or "")
    counts["registry_disclosures_read"] = len(jobs)
    return out


def job_of(jobs: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((j for j in jobs if j.get("water_gal")), None)


# ---------------------------------------------------------------- the tests

def g10(recs: Iterable[str], got: str, counts: Counter) -> Iterator[tuple[tuple, tuple, dict]]:
    """(key, rank, test) for each G-10 record, as the produced-water tests reader reads it (GSA018's layout, dates
    MMDDCCYY), the daily gas kept beside the condensate and water."""
    for r in recs:
        counts["g10_records"] += 1
        rid, gas, cond, water = r[4:10], wtc._digits(r[20:25]), wtc._digits(r[26:32]), wtc._digits(r[33:38])
        if r[0:2] != "GT" or not rid.isdigit() or gas is None or cond is None or water is None:
            counts["g10_records_not_as_gsa018"] += 1
            continue
        t, e = r[11:19], r[122:130]
        test = wtc.day(t[4:8] + t[0:4], got, counts, "g10_test")
        if test is None:
            continue
        state = wtc.SHUT if r[54] == "Y" else wtc.PRODUCING if (gas or cond or water) else wtc.NEITHER
        yield ("G", int(rid)), (test, e[4:8] + e[0:4], ""), {"kind": wtc.GAS, "test": test, "state": state,
                                                           "water": water, "liquid": cond, "gas": gas}


def tests_of(counts: Counter) -> dict[str, dict[str, Any]]:
    """{API: its latest test} of every completion's latest in the 24 months to its file's own date, the W-10's oil
    and the G-10's condensate in tenths of a barrel, the G-10's gas in MCF a day."""
    kept: dict[tuple, dict] = {}
    for what, path, size, parse in (("w10", wtc.W10, 110, wtc.w10), ("g10", wtc.G10, 130, g10)):
        own, got = wtc.file_dates(path)
        since = wtc.months_before(own, wtc.MONTHS)
        with (gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")) as fh:
            raw = fh.read()
        kept.update(wtc.latest(parse(wtc.records(raw, size, what), got, counts), since, counts, what))
    with gzip.open(wtc.WELLBORE, "rb") as fh:
        km = wtc.keymap(fh, counts)
    out: dict[str, dict[str, Any]] = {}
    for k, t in kept.items():
        api = km.get(k)
        if api is not None and (api not in out or t["test"] > out[api]["test"]):
            out[api] = t
    return out


def ratio(t: dict[str, Any] | None) -> tuple[str, float] | None:
    """('oil', water a barrel of oil) or ('gas', water a million cubic feet) on a test that reported production."""
    if not t or t["state"] != wtc.PRODUCING:
        return None
    water, liquid = t.get("water"), t.get("liquid")
    if t["kind"] == wtc.GAS:
        gas = t.get("gas")
        if water is not None and gas and (water or liquid):
            return "gas", round(water / gas * 1000, 1)
        return None
    oil = None if liquid is None else round(liquid / 10, 1)
    if water is not None and oil:
        return "oil", round(water / oil, 2)
    return None


def gas_alone(t: dict[str, Any] | None) -> bool:
    return bool(t and t["kind"] == wtc.GAS and t["state"] == wtc.PRODUCING and t.get("gas") and not t.get("water")
                and not t.get("liquid"))
# ---------------------------------------------------------------- the stores' figures the reader does not re-read

def store_proppant(apis: Iterable[str], root: str = WELLS) -> dict[str, float]:
    """{API: proppant per foot} as the wells store holds it, from the county files the API numbers name."""
    want = set(apis)
    out: dict[str, float] = {}
    for cc in sorted({a[:3] for a in want}):
        p = os.path.join(root, f"{cc}.json.gz")
        if not os.path.exists(p):
            continue
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            for w in json.load(fh).get("wells") or []:
                if w.get("api") in want and w.get("proppant_lb_per_ft") is not None:
                    out[w["api"]] = float(w["proppant_lb_per_ft"])
    return out


def read_design(path: str = DESIGN) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------- the offsets

def lateral(b: dict[str, Any]) -> int | None:
    c = owc.current(b)
    if not c:
        return None
    tops, bots = [t for t in c["tops"] if t], [x for x in c["perfs"] if x]
    return max(bots) - min(tops) if tops and bots else None


def target_tops(b: dict[str, Any], play: str) -> dict[str, int]:
    """{target: the shallowest top a bore's filings give it}."""
    out: dict[str, int] = {}
    for f in b["filings"]:
        for nm, dp in f["forms"]:
            if nm and dp:
                c = target_of(nm, play)
                if c and (c not in out or dp < out[c]):
                    out[c] = dp
    return out


def landing_of(o: dict[str, Any], play: str, nearby: list[dict[str, Any]]) -> str | None:
    tvd, td = o["tvd"], o["bore"]["td"]
    if play not in _RX or not (tvd and 1000 < tvd < 20000) or (td and abs(tvd / td - 1) > DEPTH_AGREE):
        return None
    own = target_tops(o["bore"], play)
    pooled: dict[str, list[int]] = {}
    for x in nearby:
        for c, d in target_tops(x, play).items():
            if c not in own:
                pooled.setdefault(c, []).append(d)
    med = {c: statistics.median(v) for c, v in pooled.items() if len(v) >= LANDING_MIN_TOPS}
    cand = [(d, c) for c, d in own.items() if d <= tvd + OWN_SLACK_FT] + [(d, c) for c, d in med.items() if d <= tvd]
    if cand:
        return max(cand)[1]
    return ABOVE if (own or med) else None


def offsets(lat: float, lon: float, ctx: dict[str, Any], counts: Counter) -> tuple[list[dict[str, Any]], int]:
    """([offset, ...] nearest first, how many more its first-year rule set aside)."""
    cfg = (ctx["design"].get("meta") or {}).get("config") or {}
    (l0, l1) = (cfg.get("lateral_min", 3000.0), cfg.get("lateral_max", 20000.0))
    (p0, p1), (f0, f1) = tuple(cfg.get("prop_ft_bounds", (100, 6000))), tuple(cfg.get("fluid_ft_bounds", (3, 200)))
    w0, w1 = tuple(cfg.get("frac_to_first_months", (-1, 6)))
    first_max = ((ctx["design"].get("meta") or {}).get("first_months") or [None, None])[1]
    out, aside = [], 0
    for d, b in ctx["near"](lat, lon, RADIUS_M):
        if not owc.horizontal_by(b, ctx["permits"], ctx["spots"]):
            continue
        L = lateral(b)
        prod = production_of(b, ctx["leases"], ctx["wells"], ctx["facts"])
        if not L or not prod or prod["first"] < FIRST_MIN or (first_max and prod["first"] > first_max):
            continue
        job = job_of(ctx["jobs"].get(b["api"]) or [])
        pft = ctx["proppant"].get(b["api"])
        if not job or pft is None:
            continue
        fft = round(job["water_gal"] / 42 / L, 2)
        if not (l0 <= L <= l1 and p0 <= pft <= p1 and f0 <= fft <= f1):
            continue
        end = job.get("end") or ""
        if len(end) < 7:
            continue
        gap = _age(end[:7], prod["first"])
        if not (w0 <= gap <= w1):
            continue
        o, g, c, h = prod["m12"]
        boe = o + c + (g + h) / 6.0
        if boe <= 0:
            continue
        rec = {"api": b["api"], "m": d, "bore": b, "lateral": L, "proppant": pft, "water": fft, "tvd": job.get("tvd"),
               "first": prod["first"], "out": boe / L * 1000, "test": ctx["tests"].get(b["api"])}
        if not (prod["y12"][0] == 12 and prod["y12"][1] >= MIN_PRODUCING):
            aside += 1
            counts["set_aside_by_the_first_year_test"] += 1
            continue
        out.append(rec)
    return out, aside


# ---------------------------------------------------------------- the row's phrases

def _the(c: str) -> str:
    return c if c.startswith(("below ", "above ")) else "the " + c


def _wells_in(c: str) -> str:
    return f"wells {c}" if c.startswith(("below ", "above ")) else f"{c} wells"


def landed(lands: list[str | None]) -> str:
    c = Counter(x for x in lands if x)
    named = ", ".join(f"{_the(k)} {n}" for k, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])))
    gap = len(lands) - sum(c.values())
    return (named or "none named") + (f" ({gap} not named)" if gap and named else "")


def _rng(vals: list[float], unit: str) -> str:
    v = sorted(vals)
    return f"median {statistics.median(v):,.0f} {unit} ({v[0]:,.0f} {unit}–{v[-1]:,.0f} {unit})"


def _pct(v: float) -> str:
    return "0%" if round(v * 100) == 0 else f"{v:+.0%}"


def curve(var: str, c: dict[str, Any], unit: str) -> str | None:
    """How output answers one design variable inside the range the play's wells used, as the read holds it."""
    q = c.get("observed_p10_p50_p90") or []
    ir = c.get("inside_range")
    if len(q) != 3 or not ir:
        return None
    pct, (lo, hi) = ir["change"], ir["band"]
    step = (f"output per foot {_pct(pct)} across it, {_pct(lo)} to {_pct(hi)} over {ir['resamples']} refits on "
            "resampled blocks")
    rng = f"the {q[0]:,.0f}–{q[2]:,.0f} {unit} its wells used"
    if abs(pct) < 0.03 or round(lo * 100) <= 0 <= round(hi * 100):
        return f"no clear change in output with {var} across {rng} ({step})"
    if c.get("still_rising_at_p90"):
        return f"output still rises with {var} at the top of {rng} ({step})"
    at = c.get("reaches_90pct_of_gain_inside_range_at")
    if at:
        return f"output gains little from {var} beyond about {at:,} {unit}, inside {rng} ({step})"
    return f"output changes with {var} across {rng} ({step})"


AGES = ("in their first two years on production", "after that")
KINDS = {"oil": ("oil wells", "bbl of water a barrel of oil", "{:,.1f}"),
         "gas": ("gas wells", "bbl of water a million cubic feet of gas", "{:,.0f}")}


def lead_of(lands: list[str | None]) -> str | None:
    """The formation more than half of the offsets landed in."""
    c = Counter(x for x in lands if x and x != ABOVE)
    if not c:
        return None
    k, n = max(c.items(), key=lambda kv: (kv[1], kv[0]))
    return k if 2 * n > len(lands) else None


def on_test(o: dict[str, Any]) -> tuple[str, float] | None:
    t, first = o.get("test"), o["first"]
    if not t or t["state"] != wtc.PRODUCING or len(t["test"]) < 7:
        return None
    if (int(t["test"][:4]) - int(first[:4])) * 12 + int(t["test"][5:7]) - int(first[5:7]) < 0:
        return None
    return ratio(t)


def water_phrase(offs: list[dict[str, Any]], play: str, pr: dict[str, Any], lead: str | None) -> str | None:
    got = [x for x in (on_test(o) for o in offs) if x]
    wt = pr.get("water_on_test") or {}
    by = ((wt.get("by_landing") or {}).get(lead) or {}) if lead else {}
    bits = []
    for kind, (wells, unit, fmt) in KINDS.items():
        mine = [r for k, r in got if k == kind]
        if len(mine) < MIN_TESTS:
            continue
        none = sum(1 for r in mine if r == 0)
        s = (f"{len(mine)} of them tested as {wells}" + (f" ({none} reporting no water)" if none else "")
             + f", a median {fmt.format(statistics.median(mine))} {unit}")
        bands, who = ((by[kind], f"the {play} play's {_wells_in(lead)}") if lead and by.get(kind)
                      else ((wt.get("all") or {}).get(kind), f"the {play} play's {wells}"))
        said = [f"{fmt.format(v['median'])} {label} ({v['n']:,} wells)" for label in AGES
                for v in [(bands or {}).get(label)] if v]
        if said:
            s += f" ({who}: " + ", ".join(said) + ")"
        bits.append(s)
    alone = sum(1 for o in offs if gas_alone(o.get("test")))
    if alone >= MIN_TESTS:
        bits.append(f"{alone} of them tested as gas wells reporting their gas alone, no condensate or water, which "
                    "gives no ratio")
    return ("water on the offsets' latest tests: " + "; ".join(bits)) if bits else None


def phrases(offs: list[dict[str, Any]], aside: int, lands: list[str | None],
            design: dict[str, Any]) -> tuple[list[str], list[str], str | None]:
    """(the row's phrases, the clauses that must be absent, the row as the reader writes it whole)."""
    if len(offs) < MIN_OFFSETS:
        return [], [], None
    meta = design.get("meta") or {}
    cfg = meta.get("config") or {}
    w1 = (cfg.get("frac_to_first_months") or [-1, 6])[1]
    fy = meta.get("first_year") or {}
    year = ("" if not fy else f", all twelve filed and at least {fy.get('min_producing_months', MIN_PRODUCING)} of "
            "them with production" + ("" if not aside else f"; {aside} more set aside by that test"))
    n = len(offs)
    head = [f"offset completions (the {n} horizontals within 3 mi on their own lease with a FracFocus design in the "
            f"model's ranges, first producing within {w1} months of that job, and twelve months of production since "
            f"{FIRST_MIN[:4]}{year}): ",
            f"lateral {_rng([o['lateral'] for o in offs], 'ft')}, ",
            f"proppant {_rng([o['proppant'] for o in offs], 'lb/ft')}, ",
            f"base water {_rng([o['water'] for o in offs], 'bbl/ft')}; ",
            f"first 12 months {_rng([o['out'] for o in offs], 'BOE')} per 1,000 ft of lateral; ",
            f"where they landed, by the formation tops filed for each well and around it: {landed(lands)}"]
    parts, absent = ["".join(head)], []
    got = head[:-1] + [head[-1] + " — "]
    if n >= 8:
        k = int(n / 4 + 0.5)
        ranked = sorted(zip(offs, lands), key=lambda t: (-t[0]["out"], t[0]["m"], t[0]["api"]))
        top, rest = ranked[:k], ranked[k:]
        q = (f"the best quarter by that output ({len(top)} wells; {landed([x for _o, x in top])}) used a median "
             f"{statistics.median(o['proppant'] for o, _x in top):,.0f} lb/ft of proppant and "
             f"{statistics.median(o['water'] for o, _x in top):,.0f} bbl/ft of water, the rest "
             f"{statistics.median(o['proppant'] for o, _x in rest):,.0f} and "
             f"{statistics.median(o['water'] for o, _x in rest):,.0f}")
        parts.append(q)
        got.append(q)
    else:
        absent.append("the best quarter by that output")
    play = play_at(offs[0]["lat"], offs[0]["lon"])
    pr = (design.get("plays") or {}).get(play) or {}
    cv = design.get("cv") or {}
    lead = lead_of(lands)
    by = (pr.get("by_landing") or {}).get(lead) if lead else None
    src = by or pr
    if design.get("design_adds_skill") and src.get("prop_ft"):
        cs = [c for c in (curve("proppant", src["prop_ft"], "lb/ft"), curve("water", src.get("fluid_ft") or {},
                                                                           "bbl/ft")) if c]
        fr = [f["r2_context_design"] for f in design.get("folds") or [] if f.get("r2_context_design") is not None]
        skill = (f"the statewide model explains {cv['r2_context_design'][0]:.0%} of the variation in output per foot "
                 f"with design and {cv['r2_context'][0]:.0%} without it, on wells it was not fit to "
                 f"({cfg.get('block_m', 25000.0) / 1000:g} km blocks, {cfg.get('folds')} folds"
                 + (f", {min(fr):.0%} to {max(fr):.0%} with design from fold to fold" if fr else "")
                 + ")") if cv.get("r2_context_design") else ""
        who = (f"the {play} play's {by['n']:,} {_wells_in(lead)}" if by and lead
               else f"the {play} play's {pr.get('n', 0):,} such wells")
        if cs:
            m = f"across {who}, " + "; ".join(cs) + (f" — {skill}" if skill else "")
            parts.append(m)
            got.append(m)
    elif design and not design.get("design_adds_skill"):
        m = ("the statewide model finds no output that design explains beyond place, depth, vintage and the "
             "formation a well landed in, so no response to design is said")
        parts.append(m)
        got.append(m)
    pl = pr.get("landing") or {}
    mine = [k for k in dict.fromkeys(x for x in lands if x) if (pl.get(k) or {}).get("n", 0) >= MIN_LANDING_WELLS]
    if mine:
        m = (f"the {play} play's wells by where they landed, first 12 months per 1,000 ft of lateral: "
             + ", ".join(f"{_the(k)} median {pl[k]['median_boe_per_kft']:,} BOE ({pl[k]['n']:,} wells)" for k in mine))
        parts.append(m)
        got.append(m)
    water = water_phrase(offs, play, pr, lead)
    if water:
        parts.append(water)
        got.append(water)
    else:
        absent.append("water on the offsets' latest tests")
    tail = " — " + TAIL + ("; a water ratio is one test day's, each well's latest" if water else "")
    got.append(tail)
    return got, absent, " — ".join(parts) + tail


def held_to(name: str, line: str | None, got: list[str], absent: list[str], whole: str | None) -> dict[str, Any]:
    r = qa.compare(name, ROW, line, got, silent=not got)
    there = [a for a in absent if line and a in line]
    bad = [f"(the row says it, the source does not) {a}" for a in there]
    if got and r.get("agrees") and whole is not None and line != whole:
        bad.append("(the row as a whole, every phrase in it but not as the reader writes it)")
    if got and bad:
        r["agrees"] = False
        r["not_found"] = r.get("not_found", []) + bad
    return r


def landings(lat: float, lon: float, offs: list[dict[str, Any]],
             near: Callable[[float, float, float], list[tuple[float, dict[str, Any]]]]) -> list[str | None]:
    """Each offset's landing formation, from its own tops and those of the bores within 3,000 m of it."""
    pool = [(b, p) for _d, b in near(lat, lon, RADIUS_M + LANDING_M)
            if any(f["forms"] for f in b["filings"]) for p in [b["at"]]]
    out = []
    for o in offs:
        nb = [b for b, p in pool if b["api"] != o["api"] and qa.hav(o["lat"], o["lon"], p[0], p[1]) < LANDING_M]
        out.append(landing_of(o, play_at(o["lat"], o["lon"]), nb))
    return out


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    t0 = time.time()
    counts: Counter = Counter()
    wb, hz, pq = owc.held(owc.WELLBORE, "wellbore"), owc.held(owc.DAF318, "daf318"), owc.held(PDQ, "pdq")
    ff = held_fracfocus()
    latest = dt.date.fromisoformat(str(wb["downloaded"])[:10])
    print(f"as held: dbf900.txt.gz {wb['bytes']:,} bytes; daf318 {hz['bytes']:,}; PDQ_DSV.zip {pq['bytes']:,}, its "
          f"sha256 its note's; FracFocusCSV.zip {ff['bytes']:,}, the wells store's record")
    design = read_design()
    ps = qa.parcels(golden)
    reach = (RADIUS_M + LANDING_M) / qa.MILE
    pts = {n: (p["record"]["location.lat"], p["record"]["location.lon"]) for n, p in ps.items()}
    boxes = {n: qa.box(la, lo, reach) for n, (la, lo) in pts.items()}
    wanted = set().union(*(owc.spotted_in(b) for b in boxes.values()))
    permits = owc.horizontal_permits(owc.DAF318)
    bores = scan_near(owc.WELLBORE, list(boxes.values()), wanted, latest)
    spots = owc.spots_of(sorted(bores))
    for b in bores.values():
        b["at"] = b["loc"] or spots.get(b["api"])
    placed = [b for b in bores.values() if b["at"]]

    def near(la: float, lo: float, radius: float) -> list[tuple[float, dict[str, Any]]]:
        got = [(qa.hav(la, lo, b["at"][0], b["at"][1]), b) for b in placed]
        return sorted(((d, b) for d, b in got if d < radius), key=lambda t: (t[0], t[1]["api"]))

    cands = {b["api"]: b for la, lo in pts.values() for _d, b in near(la, lo, RADIUS_M)
             if owc.horizontal_by(b, permits, spots)}
    keys = {k for b in cands.values() for k in b["keys"]}
    print(f"{len(bores):,} well bores read near the parcels, {len(cands):,} horizontals within 3 mi naming "
          f"{len(keys):,} leases and gas wells; {time.time() - t0:.0f} s")
    z = zipfile.ZipFile(PDQ)
    newest = newest_month(z)
    on = wells_on(z, keys)
    links, facts = scan_links(owc.WELLBORE, keys, set().union(*on.values()) if on else set())
    wells = {k: (on.get(k) or set()) | (links.get(k) or set()) for k in keys}
    months = lease_months(z, keys, newest, counts)
    leases = {k: figures(months.get(k) or []) for k in keys}
    print(f"the dump to {newest}: {counts['lease_cycle_rows']:,} lease months read, {len(months):,} of the leases "
          f"with months; {time.time() - t0:.0f} s")
    jobs = frac_jobs(FRACFOCUS, set(cands), counts)
    tests = tests_of(counts)
    prop = store_proppant(cands)
    print(f"{counts['registry_rows']:,} registry rows, {sum(len(v) for v in jobs.values()):,} jobs of the "
          f"horizontals; {len(tests):,} API numbers' latest tests; {len(prop):,} proppant figures from the store; "
          f"{time.time() - t0:.0f} s")
    ctx = {"design": design, "near": near, "permits": permits, "spots": spots, "leases": leases, "wells": wells,
           "facts": facts, "jobs": jobs, "proppant": prop, "tests": tests}
    results = []
    for name, p in ps.items():
        la, lo = pts[name]
        offs, aside = offsets(la, lo, ctx, counts)
        for o in offs:
            o["lat"], o["lon"] = o["bore"]["at"]
        lands = landings(la, lo, offs, near)
        got, absent, whole = phrases(offs, aside, lands, design)
        print(f"  {name}: {len(offs)} offsets, {aside} set aside; landed {landed(lands) if offs else '-'}")
        r = held_to(name, p["lines"].get(ROW), got, absent, whole)
        each = [{"api": o["api"], "lateral_ft": o["lateral"], "proppant_lb_ft": o["proppant"],
                 "water_bbl_ft": o["water"], "boe_per_kft": round(o["out"]), "first": o["first"], "landed": x}
                for o, x in zip(offs, lands)]
        results.append({**r, "read": {"offsets": len(offs), "set_aside": aside, "each": each, "whole": whole}})
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on files written here

_P = (31.9, -102.3)


def _at(km_east: float, km_north: float) -> tuple[float, float]:
    return _P[0] + km_north / 110.9, _P[1] + km_east / (111.32 * 0.8486)


def _wb(dirpath: str) -> str:
    """A Full Wellbore file of six bores, each test said beside it, gzipped as RRC's download is."""
    rec, deg = owc._rec, owc._deg

    def root(api: str, td: int, plug: str = "N") -> bytes:
        return rec("01", {3: api, 29: f"{td:05d}", 91: plug})

    def new_at(p: tuple[float, float]) -> bytes:
        return rec("13", {12: "SURVEY WORDS NOT READ", 133: deg(p[0]), 143: deg(p[1])})

    def oil(dist: int, lease: int) -> bytes:
        return rec("02", {3: "O", 4: f"{dist:02d}", 6: f"{lease:05d}", 11: "WELLNO"})

    def gas(dist: int, rid: int) -> bytes:
        return rec("02", {3: "G", 4: f"{rid:06d}", 17: f"{dist:02d}"})

    def filing(w2: str, compl: str = "00000000", filed: str = "00000000", drl: str = "00000000") -> bytes:
        return rec("03", {11: filed, 32: w2, 40: compl, 48: drl})

    def perf(top: int, bottom: int) -> bytes:
        return rec("07", {3: "001", 6: f"{top:05d}", 11: f"{bottom:05d}"})

    def form(nm: str, dp: int) -> bytes:
        return rec("09", {6: nm.ljust(32), 38: f"{dp:05d}"})

    def plug(plugged: str, w3: str = "00000000") -> bytes:
        return rec("14", {3: w3, 11: plugged})

    lines = [
        # 1: on a lease of its own; an older filing's perforations are not its current completion's
        root("32900001", 8600), oil(8, 11111), filing("20180101"), perf(7000, 7100), filing("20200101"),
        perf(8000, 9000), perf(9000, 18000), perf(0, 0), form("TOP OF SPRABERRY", 7000), form("WOLFCAMP - H2S", 8500),
        new_at(_at(0.5, 0)),
        # 2: on a gas well of its own, no new location (the self-test's spots place it)
        root("32900002", 8800), gas(8, 222222), filing("20210101"), perf(8200, 16200), form("DEAN", 8400),
        # 3: on a lease beside 4, which was plugged before the lease first produced and filed nothing since
        root("32900003", 8700), oil(8, 33333), filing("20190601"), perf(8100, 15100), new_at(_at(1, 1)),
        root("32900004", 7000, "Y"), oil(8, 33333), filing("20100101"), plug("20150101"), new_at(_at(1.2, 1)),
        # 5: far outside the box
        root("32900005", 9000), oil(8, 55555), filing("20200101"), perf(9000, 19000), new_at((33.5, -101.0)),
        # 6: plugged, then a filing after its plugging: not gone
        root("32900006", 9100, "Y"), oil(8, 66666), plug("00000000", "20160315"), filing("20170101"),
        new_at(_at(2, 0))]
    path = os.path.join(dirpath, "dbf900.txt.gz")
    with gzip.open(path, "wb") as fh:
        fh.write(b"".join(x + b"\r\n" for x in lines))
    return path


def _pdq(dirpath: str) -> str:
    """A production dump of two months' tables and the date range, in the dump's layout (a "}" between fields)."""
    lc_head = ("OIL_GAS_CODE}DISTRICT_NO}LEASE_NO}CYCLE_YEAR}CYCLE_MONTH}CYCLE_YEAR_MONTH}LEASE_NO_DISTRICT_NO}"
               "OPERATOR_NO}FIELD_NO}FIELD_TYPE}GAS_WELL_NO}PROD_REPORT_FILED_FLAG}LEASE_OIL_PROD_VOL}LEASE_OIL_ALLOW}"
               "LEASE_OIL_ENDING_BAL}LEASE_GAS_PROD_VOL}LEASE_GAS_ALLOW}LEASE_GAS_LIFT_INJ_VOL}LEASE_COND_PROD_VOL}"
               "LEASE_COND_LIMIT}LEASE_COND_ENDING_BAL}LEASE_CSGD_PROD_VOL}LEASE_CSGD_LIMIT}LEASE_CSGD_GAS_LIFT}"
               "LEASE_OIL_TOT_DISP}LEASE_GAS_TOT_DISP}LEASE_COND_TOT_DISP}LEASE_CSGD_TOT_DISP}DISTRICT_NAME}LEASE_NAME}"
               "OPERATOR_NAME}FIELD_NAME")

    def lc(code: str, dist: str, lease: str, ym: str, flag: str, oil: int, gas: int, cond: int = 0,
           csg: int = 0) -> str:
        f = [code, dist, lease, ym[:4], ym[4:], ym, "", "", "", "", "", flag, str(oil), "", "", str(gas), "", "",
             str(cond), "", "", str(csg), "", "", "", "", "", "", "08", "NAME NOT READ", "NAME NOT READ", "NOT READ"]
        return "}".join(f)

    rows = [lc_head]
    for i in range(14):                                  # lease 11111: production from 2020-02, a month unfiled
        y, m = 2020 + (1 + i) // 12, (1 + i) % 12 + 1
        rows.append(lc("O", "08", "011111", f"{y}{m:02d}", "N" if i == 3 else "Y", 1000 + i, 600))
    rows.append(lc("O", "08", "011111", "202001", "N", 5000, 0))     # a figure in a month not filed: not its first
    rows.append(lc("O", "08", "011111", "202609", "Y", 7777, 0))     # after the dump's newest month: left out
    rows.append(lc("G", "08", "222222", "202102", "Y", 0, 9000, 30))  # the gas well, one month
    rows.append("O}8}33333}2019}07}201907}}}}}}Y}2500}}}0}}}0}}}0}}}}}}}08}N}N}N")  # not of fixed width: read whole
    wc = ["OIL_GAS_CODE}DISTRICT_NO}LEASE_NO}WELL_NO}API_COUNTY_CODE}API_UNIQUE_NO}ONSHORE_ASSC_CNTY}DISTRICT_NAME",
          "O}08}011111}WELLNO}329}00001}}08", "O}08}033333}WELLNO}329}00003}}08", "O}08}033333}WELLNO}329}00004}}08",
          "G}08}222222}WELLNO}329}00002}}08"]
    dr = ["OLDEST_PROD_CYCLE_YEAR_MONTH}NEWEST_PROD_CYCLE_YEAR_MONTH}NEWEST_SCHED_CYCLE_YEAR_MONTH",
          "199301}202608}202611"]
    path = os.path.join(dirpath, "PDQ_DSV.zip")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(LC, "\n".join(rows) + "\n")
        z.writestr(WC, "\n".join(wc) + "\n")
        z.writestr(DR, "\n".join(dr) + "\n")
    return path


def _registry(dirpath: str) -> str:
    head = ("DisclosureId,JobStartDate,JobEndDate,APINumber,StateName,CountyName,OperatorName,WellName,Latitude,"
            "Longitude,Projection,TVD,TotalBaseWaterVolume,TotalBaseNonWaterVolume,FFVersion,FederalWell,IndianWell,"
            "PurposeId,TradeName,Supplier,Purpose,IngredientsId,CASNumber,IngredientName")
    rows = [head,
            'd2,1/5/2020 12:00:00 AM,1/20/2020 12:00:00 AM,42329000010000,Texas,X,"NOT, READ",NOT READ,0,0,NAD27,'
            '8450,18900000,0,3,False,False,p,NOT READ,NOT READ,NOT READ,i,14808-60-7,NOT READ',
            'd2,1/6/2020 12:00:00 AM,1/21/2020 12:00:00 AM,42329000010000,Texas,X,N,N,0,0,NAD27,1,1,0,3,False,False,'
            'p,N,N,N,i,7732-18-5,N',
            'd1,12/1/2019 12:00:00 AM,12/9/2019 12:00:00 AM,42329000010000,Texas,X,N,N,0,0,NAD27,8450,,0,3,False,'
            'False,p,N,N,N,i,x,N',
            'd3,1/1/2021 12:00:00 AM,1/9/2021 12:00:00 AM,30015000010000,New Mexico,X,N,N,0,0,NAD27,8000,100,0,3,'
            'False,False,p,N,N,N,i,x,N']
    path = os.path.join(dirpath, "FracFocusCSV.zip")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("FracFocusRegistry_1.csv", "\n".join(rows) + "\n")
        z.writestr("DisclosureList_1.csv", "not read\n")
    return path


def _offset(api: str, out: float, m: float, landed_tops: list[tuple[str, int]], tvd: float = 8450,
            test: dict[str, Any] | None = None) -> dict[str, Any]:
    bore = {"api": api, "td": 8600, "filings": [{"date": (2020, 1, 1), "perfs": [18000], "tops": [8000],
                                                  "forms": landed_tops}], "keys": []}
    return {"api": api, "m": m, "bore": bore, "lateral": 10000, "proppant": 2000.0 + out / 100, "water": 50.0,
            "tvd": tvd, "first": "2020-02", "out": out, "test": test, "lat": _P[0], "lon": _P[1]}


def _design() -> dict[str, Any]:
    curve_ = {"observed_p10_p50_p90": [1600, 2100, 2700], "still_rising_at_p90": True,
              "inside_range": {"change": 0.07, "band": [0.02, 0.12], "resamples": 50}}
    flat = {"observed_p10_p50_p90": [40, 50, 62], "inside_range": {"change": 0.01, "band": [-0.02, 0.04],
                                                                   "resamples": 50}}
    return {"design_adds_skill": True, "cv": {"r2_context_design": [0.53, 0.03], "r2_context": [0.51, 0.03]},
            "folds": [{"r2_context_design": 0.5}, {"r2_context_design": 0.57}],
            "meta": {"config": {"folds": 5, "block_m": 25000.0, "frac_to_first_months": [-1, 6]},
                     "first_year": {"min_producing_months": 9}},
            "plays": {"Permian (Midland)": {
                "n": 5000, "landing": {"Wolfcamp": {"n": 3326, "median_boe_per_kft": 20959},
                                       "Dean": {"n": 12, "median_boe_per_kft": 1}},
                "by_landing": {"Wolfcamp": {"n": 3326, "prop_ft": curve_, "fluid_ft": flat}},
                "water_on_test": {"by_landing": {"Wolfcamp": {"oil": {
                    "in their first two years on production": {"median": 1.7, "n": 628},
                    "after that": {"median": 1.9, "n": 2451}}}}}}}}


def _self_checks(ok: Callable[..., None]) -> None:
    ok(target_of("TOP OF WOLFCAMP", "Permian (Midland)") == "Wolfcamp"
       and target_of("T. CLEARFORK", "Permian (Midland)") == "Clear Fork"
       and target_of("LOWER SPRABERRY", "Permian (Midland)") == "Spraberry"
       and target_of("WOLFCAMP - H2S", "Permian (Midland)") == "Wolfcamp"
       and target_of("3RD BONE SPRING SAND", "Permian (Delaware)") == "Bone Spring"
       and target_of("GIDDINGS (AUSTIN CHALK-3)", "Eagle Ford") == "Austin Chalk"
       and target_of("BASE DEAN", "Permian (Midland)") is None and target_of("WOLFCAMP", "other") is None,
       "a filed name tops a target: remarks dropped, a bracket read, a top or bench word dropped, a base never a top")
    ok(play_at(31.9, -102.3) == "Permian (Midland)" and play_at(31.8, -103.9) == "Permian (Delaware)"
       and play_at(32.3, -102.5) == "Permian (shelf and platform)" and play_at(36.0, -101.5) == "other"
       and play_at(28.4, -98.5) == "Eagle Ford" and play_at(32.2, -94.2) == "Haynesville"
       and play_at(32.9, -97.3) == "other", "the play by place: the Permian's two basins and the shelf and platform "
       "by USGS's units, the Panhandle outside them, the Eagle Ford, the Haynesville, and a Barnett well, whose play "
       "only a field name gives, read as none")
    with tempfile.TemporaryDirectory() as d:
        wb = _wb(d)
        latest = dt.date(2026, 11, 8)
        box = qa.box(_P[0], _P[1], 5)
        bores = scan_near(wb, [box], {"32900002"}, latest)
        ok(sorted(bores) == ["32900001", "32900002", "32900003", "32900004", "32900006"],
           "the bores whose new location is in the box, and one with none whose API number is wanted", sorted(bores))
        b1 = bores["32900001"]
        ok(b1["keys"] == [("O", 8, 11111)] and bores["32900002"]["keys"] == [("G", 8, 222222)]
           and lateral(b1) == 10000 and (owc.current(b1) or {}).get("perfs") == [9000, 18000, 0],
           "a completion's lease or gas well, and the lateral from the current filing's shallowest top to its deepest "
           "bottom (an older filing's and a blank perforation's left out)", (b1["keys"], lateral(b1)))
        links, facts = scan_links(wb, {("O", 8, 33333), ("O", 8, 66666)}, {"32900001"})
        ok(links == {("O", 8, 33333): {"32900003", "32900004"}, ("O", 8, 66666): {"32900006"}}
           and facts["32900004"] == [True, "2015-01", "2010-01"] and facts["32900006"] == [True, "2016-03", "2017-01"]
           and "32900001" in facts and "32900005" not in facts,
           "each lease's bores by their own filings, and each one's plugging facts: the date plugged, else the W-3's",
           (dict(links), facts))
        ok(gone_from(facts["32900004"]) == "2015-02" and gone_from(facts["32900006"]) is None
           and sole_producer({"32900003", "32900004"}, "2019-07", "2026-08", facts) == "32900003"
           and sole_producer({"32900003", "32900006"}, "2019-07", "2026-08", facts) is None,
           "a bore gone the month after its plugging unless it filed since; a lease's sole producer where only one "
           "bore was not gone before its first month")
        z = zipfile.ZipFile(_pdq(d))
        newest = newest_month(z)
        keys = {("O", 8, 11111), ("G", 8, 222222), ("O", 8, 33333)}
        on = wells_on(z, keys)
        c: Counter = Counter()
        months = lease_months(z, keys, newest, c)
        L1 = figures(months[("O", 8, 11111)])
        ok(newest == "2026-08" and on[("O", 8, 33333)] == {"32900003", "32900004"} and L1 is not None
           and L1["first"] == "2020-02" and L1["y12"] == (11, 11)
           and L1["m12"][0] == sum(1000 + i for i in range(12) if i != 3) and L1["last"] == "2021-03"
           and c["lease_cycle_rows_not_fixed_width"] == 1
           and (figures(months[("O", 8, 33333)]) or {}).get("first") == "2019-07",
           "the dump: its newest month, a lease's wells, its first month filed with production (a figure in a month "
           "not filed is neither summed nor its first), its first twelve months' filed sums, a line of another width "
           "read whole, a month after the newest left out", L1)
        ok(production_of(bores["32900003"], {("O", 8, 33333): figures(months[("O", 8, 33333)])},
                         {("O", 8, 33333): {"32900003", "32900004"}}, facts) is not None
           and production_of(bores["32900003"], {("O", 8, 33333): figures(months[("O", 8, 33333)])},
                             {("O", 8, 33333): {"32900003", "32900006"}}, facts) is None,
           "a lease of two is the bore's own where the other was gone before its first month, and not where it was not")
        c2: Counter = Counter()
        jobs = frac_jobs(_registry(d), {"32900001"}, c2)
        js = jobs["32900001"]
        ok([j["end"] for j in js] == ["2019-12-09", "2020-01-20"] and js[1]["water_gal"] == 18900000
           and js[1]["tvd"] == 8450 and job_of(js) is js[1] and "30015000" not in jobs,
           "FracFocus: each disclosure's first row, oldest by end date first, a Texas API number alone; the job, the "
           "first that gives base water", js)
    w10 = {"kind": wtc.OIL, "state": wtc.PRODUCING, "water": 50, "liquid": 250, "test": "2025-06-01"}
    g10_ = {"kind": wtc.GAS, "state": wtc.PRODUCING, "water": 10, "liquid": 0, "gas": 500, "test": "2025-06-01"}
    dry = {"kind": wtc.GAS, "state": wtc.PRODUCING, "water": 0, "liquid": 0, "gas": 300, "test": "2025-06-01"}
    ok(ratio(w10) == ("oil", 2.0) and ratio(g10_) == ("gas", 20.0) and ratio(dry) is None and gas_alone(dry)
       and ratio({**w10, "state": wtc.SHUT}) is None,
       "a test's water: an oil well's over its oil in tenths, a gas well's a million cubic feet; gas alone gives none")
    nb = [{"api": f"9{i}", "filings": [{"forms": [("DEAN", d)]}]} for i, d in enumerate((8300, 8350, 8400))]
    o = _offset("1", 20000, 100, [("TOP OF SPRABERRY", 7000), ("WOLFCAMP", 8500)])
    o_mid = _offset("5", 20000, 100, [("TOP OF SPRABERRY", 7000), ("WOLFCAMP", 8600)])
    o_slack = _offset("2", 20000, 100, [("WOLFCAMP", 8540)])
    o_deep = _offset("3", 20000, 100, [("WOLFCAMP", 9900)])
    o_far = _offset("4", 20000, 100, [("WOLFCAMP", 8500)], tvd=12000)
    ok(landing_of(o, "Permian (Midland)", nb) == "Wolfcamp" and landing_of(o_mid, "Permian (Midland)", nb) == "Dean"
       and landing_of(o_mid, "Permian (Midland)", []) == "Spraberry" and landing_of(o_slack, "Permian (Midland)", []) ==
       "Wolfcamp" and landing_of(o_slack, "Permian (Midland)", nb) == "Wolfcamp"
       and landing_of({**o_deep, "tvd": 8450}, "Permian (Midland)", nb) == "Dean"
       and landing_of(o_deep, "Permian (Midland)", []) == ABOVE and landing_of(o_far, "Permian (Midland)", nb) is None,
       "landing: its own top with 100 ft of slack, the neighbours' median from three, the deepest that lies above "
       "its depth, above the targets, and no depth where the job's and the filed depth disagree")
    tests_ = {"in": {"kind": wtc.OIL, "state": wtc.PRODUCING, "water": 85, "liquid": 500, "test": "2024-05-01"}}
    offs = [_offset(f"{i:08d}", 30000 - 1000 * i, 100 + i, [("WOLFCAMP", 8000)], test=tests_["in"]) for i in range(8)]
    lands: list[str | None] = ["Wolfcamp"] * 8
    got, absent, whole = phrases(offs, 1, lands, _design())
    ok(got[0].startswith("offset completions (the 8 horizontals within 3 mi on their own lease") and
       "at least 9 of them with production; 1 more set aside by that test): " in got[0]
       and "lateral median 10,000 ft (10,000 ft–10,000 ft), " in got
       and "the best quarter by that output (2 wells; the Wolfcamp 2)" in (whole or "")
       and "across the Permian (Midland) play's 3,326 Wolfcamp wells, output still rises with proppant at the top of "
           "the 1,600–2,700 lb/ft its wells used (output per foot +7% across it, +2% to +12% over 50 refits on "
           "resampled blocks); no clear change in output with water" in (whole or "")
       and "the statewide model explains 53% of the variation in output per foot with design and 51% without it, on "
           "wells it was not fit to (25 km blocks, 5 folds, 50% to 57% with design from fold to fold)" in (whole or "")
       and "the Wolfcamp median 20,959 BOE (3,326 wells)" in (whole or "") and "Dean median" not in (whole or "")
       and "8 of them tested as oil wells, a median 1.7 bbl of water a barrel of oil (the Permian (Midland) play's "
           "Wolfcamp wells: 1.7 in their first two years on production (628 wells), 1.9 after that (2,451 wells))"
           in (whole or "") and (whole or "").endswith("each well's latest") and not absent,
       "the row's clauses: the count and the set aside, the ranges, the best quarter, the curves and the skill as the "
       "read holds them, a play's formation medians from 30 wells, the water beside the formation's", whole)
    r_ok = held_to("p", whole, got, absent, whole)
    r_bad = held_to("p", (whole or "").replace("10,000 ft", "10,001 ft", 1), got, absent, whole)
    r_more = held_to("p", (whole or "") + " — and more", got, absent, whole)
    few_got, few_abs, few_whole = phrases(offs[:5], 0, lands[:5], _design())
    r_few = held_to("p", (few_whole or "") + " — the best quarter by that output", few_got, few_abs, few_whole)
    r_silent = held_to("p", None, *phrases(offs[:3], 0, lands[:3], _design()))
    r_spoke = held_to("p", "offset completions (the 3", *phrases(offs[:3], 0, lands[:3], _design()))
    ok(r_ok["agrees"] and not r_bad["agrees"] and not r_more["agrees"] and not r_few["agrees"]
       and "the best quarter by that output" in few_abs and r_silent["agrees"] and not r_spoke["agrees"],
       "held to the row: the row as written agrees; a figure changed, a clause more, a best quarter under eight "
       "offsets, or a row that speaks where fewer than four offsets are read, each differs")
    ctx_offs = [_offset("32900001", 1, 1, [])]
    ok(len(ctx_offs) == 1 and _age("2020-01", "2020-07") == 6 and _age("2020-03", "2020-02") == -1,
       "months between a job's end and a first month, counted by calendar month")


def self_test(quiet: bool = False) -> int:
    """The files' fields, the rules and the row's phrases on records written here; 0 where all hold, a check that
    raises counting as one that fails."""
    fails: list[str] = []
    n = [0]

    def ok(cond: bool, what: str, got: object = None) -> None:
        n[0] += 1
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    try:
        _self_checks(ok)
    except Exception as e:                                                 # noqa: BLE001
        fails.append(f"a check raised {type(e).__name__}: {e}")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's {n[0]} checks "
              + ("passed" if not fails else "failed: " + "; ".join(fails)))
    return len(fails)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
