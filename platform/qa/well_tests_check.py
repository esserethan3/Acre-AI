"""A reader for the produced-water tests rows, apart from build_well_tests.py and welltests.py: RRC's Oil Well Status
(W-10) and Gas Well Status (G-10) files and its Full Wellbore file as held, and the positions RRC publishes, read live.

    python3 platform/qa/well_tests_check.py platform/etl/golden/oilfield_parcels.json OUT.json
    python3 platform/qa/well_tests_check.py --self-test

WHAT IT READS.
    W-10       data/water/raw/rrc_well_tests/wlf607.ebc.gz, held to the size its download note gives: each 110-byte
               EBCDIC record sliced where the Oil Well Status Report tape manual (OLA001, revised 1998-10-01) lays out
               the district (1-2), the lease (3-7) and well number (8-13), the effective date (21-28), the test date
               (51-58), the daily oil (59-64), water (65-68) and gas (69-75), the type of well if not producing
               (93-94) and the processed date (95-102), and nowhere else (not the other producing method's text)
    G-10       data/water/raw/rrc_well_tests/gse10.ebc, held the same way: each 130-byte record sliced where the Gas
               Well Status Report tape manual (GSA018, revised October 2009) lays out the record id (1-2), the RRC
               identification number (5-10), the test date (12-19), the daily gas (21-25), condensate (27-32) and
               water (34-38), the shut-in indicator (55) and the effective date (123-130), and nowhere else (not the
               operator's number)
    dbf900     data/water/raw/rrc_wellbore/dbf900.txt.gz: the segment code, the root's API number (segment 01,
               columns 3-10) and the oil or gas key of each completion (02) and well-ID (21) segment (columns 3-16),
               where the Well Bore tape manual (wba091) lays them out, and nothing else
    positions  RRC's GIS viewer, read live: layer 9's surface holes, the API number and NAD83 position only, by
               envelope around each parcel and then each API number's first feature by OBJECTID; RRC's bottom
               locations on the Texas Open Data Portal (uumf-5r4y), the first in API order, for a well layer 9 does
               not place

THE RULES IT READS BY. A test date is a calendar date from 1900 to the day its file was downloaded (a G-10's is written
MMDDCCYY); a W-10 test day of 00, a month with no day, is read as the month's first. A completion's test is its latest:
by test date, then effective date, then a W-10's processed date, and of two alike the later in the file. It counts
where it is dated in the 24 months to its file's own date (the date the Data Sets page lists, where that is not after
the download). A W-10 of type SH or SM (OLA001: shut-in, shut-in multi completion) was shut in; one of another type
OLA001 lists, or one reporting no oil, water or gas, neither; any other reported production. A G-10 whose shut-in
indicator is Y was shut in; one reporting gas, condensate or water, production; any other, neither. A W-10 joins its
API number by its district, lease and well number, the district numbered as wba091's table of converted values gives
it (6E as 07, 7B 08, 7C 09, 08 10, 8A 11, 09 13, 10 14), a G-10 by its RRC identification number; a key the file holds
under two API numbers is not read. A well sits at its surface hole on layer 9, else at its bottom location; a position
outside Texas's box is none. A completion is in a ring where it lies less than 5 or 10 mi from the centroid on the GRS80
ellipsoid; the ring's water is the producing completions', its median one completion's, and its share of the liquids
the water over the water and the oil and condensate, all of the test day.

The rows' phrases are written as the rows give them and held to the row text the golden file keeps (qa_common). No
operator, lease, well or field name is read or printed; the lease and well numbers and the gas well's number join a
test to its API number and are neither kept nor printed.
"""
from __future__ import annotations

import calendar
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import statistics
import sys
import urllib.parse
from collections import Counter
from typing import Any, Callable, Iterable, Iterator

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qc                                                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
W10 = os.path.join(ROOT, "data", "water", "raw", "rrc_well_tests", "wlf607.ebc.gz")
G10 = os.path.join(ROOT, "data", "water", "raw", "rrc_well_tests", "gse10.ebc")
WELLBORE = os.path.join(ROOT, "data", "water", "raw", "rrc_wellbore", "dbf900.txt.gz")
VIEWER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{}/query"
MONTHS, RINGS_MI = 24, (5.0, 10.0)
TEXAS = (25.5, 36.8, -106.9, -93.3)                 # south, north, west, east: a position outside is a mapping error
# wba091's table of converted district values (the 14(b)(2) segment's, as the completion and well-ID segments number
# them): the W-10's district as the Full Wellbore file writes it.
DISTRICT = {"01": 1, "02": 2, "03": 3, "04": 4, "05": 5, "06": 6, "6E": 7, "7B": 8, "7C": 9, "08": 10, "8A": 11,
            "09": 13, "10": 14}
# OLA001's types of well if not producing (TYPE WELL, W10-TYPE-WELL-FLAG), every one it lists
NOT_PRODUCING = frozenset("AI GI WI ST CO DI AB TA SH LP GS WS GT OB OS LU DW PP SM BM".split())
SHUT_IN = frozenset({"SH", "SM"})
W10_WATER_MAX = 9999                                # PIC 9(4)
OIL, GAS = 0, 1
PRODUCING, SHUT, NEITHER = 0, 1, 2


# ---------------------------------------------------------------- the files' dates
def file_dates(path: str) -> tuple[str, str]:
    """(the file's own date, the day it was downloaded) from its download note, the file held to the size it gives."""
    note = json.load(open(path + ".json", encoding="utf-8"))
    if int(note.get("bytes") or -1) != os.path.getsize(path):
        raise SystemExit(f"{path}: {os.path.getsize(path):,} bytes, not the {note.get('bytes')} its note records")
    got = str(note.get("downloaded") or "")[:10]
    listed = str(note.get("listed_modified") or "")[:10]
    return (listed if listed and listed <= got else got), got


def months_before(asof: str, months: int) -> str:
    """The date `months` before asof (YYYY-MM-DD), the day held where the month has it, else its last."""
    y, m, d = int(asof[:4]), int(asof[5:7]), int(asof[8:10])
    y2, m2 = divmod(y * 12 + (m - 1) - months, 12)
    return f"{y2:04d}-{m2 + 1:02d}-{min(d, calendar.monthrange(y2, m2 + 1)[1]):02d}"


def day(s: str, latest: str, counts: Counter, what: str) -> str | None:
    """CCYYMMDD as YYYY-MM-DD where it is a calendar date from 1900 to `latest`; day 00 read as the month's first."""
    if not s.strip("0 "):
        return None
    if not s.isdigit():
        counts[f"{what}_not_a_date"] += 1
        return None
    if s[6:8] == "00" and s[4:6] != "00":
        counts[f"{what}_day_00_read_as_the_first"] += 1
        s = s[:6] + "01"
    try:
        d = dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts[f"{what}_not_a_date"] += 1
        return None
    if not "1900-01-01" <= d <= latest:
        counts[f"{what}_out_of_range"] += 1
        return None
    return d


def _digits(s: str) -> int | None:
    return int(s) if s.isdigit() else None


# ---------------------------------------------------------------- the two test files
def records(raw: bytes, size: int, what: str) -> Iterator[str]:
    """The file's fixed records as text (EBCDIC), `size` bytes each with no separator."""
    if not raw or len(raw) % size:
        raise SystemExit(f"{what}: {len(raw):,} bytes are not whole {size}-byte records")
    text = raw.decode("cp037")
    for i in range(0, len(text), size):
        yield text[i:i + size]


def w10(recs: Iterable[str], got: str, counts: Counter) -> Iterator[tuple[tuple, tuple, dict]]:
    """(key, rank, test) for each W-10 record that reads as OLA001 lays it out."""
    for r in recs:
        counts["w10_records"] += 1
        dist, lease, well = r[0:2], r[2:7], r[7:13].strip()
        oil, water, gas = _digits(r[58:64]), _digits(r[64:68]), _digits(r[68:75])
        if dist not in DISTRICT or not lease.isdigit() or not well or oil is None or water is None or gas is None:
            counts["w10_records_not_as_ola001"] += 1
            continue
        test = day(r[50:58], got, counts, "w10_test")
        if test is None:
            counts["w10_records_with_no_test_date"] += 1
            continue
        kind = r[92:94]
        state = (SHUT if kind in SHUT_IN else NEITHER if kind in NOT_PRODUCING or not (oil or water or gas)
                 else PRODUCING)
        yield (("O", DISTRICT[dist], int(lease), well), (test, r[20:28], r[94:102]),
               {"kind": OIL, "test": test, "state": state, "water": water, "liquid": oil})


def g10(recs: Iterable[str], got: str, counts: Counter) -> Iterator[tuple[tuple, tuple, dict]]:
    """(key, rank, test) for each G-10 record that reads as GSA018 lays it out (dates MMDDCCYY)."""
    for r in recs:
        counts["g10_records"] += 1
        rid, gas, cond, water = r[4:10], _digits(r[20:25]), _digits(r[26:32]), _digits(r[33:38])
        if r[0:2] != "GT" or not rid.isdigit() or gas is None or cond is None or water is None:
            counts["g10_records_not_as_gsa018"] += 1
            continue
        t, e = r[11:19], r[122:130]
        test = day(t[4:8] + t[0:4], got, counts, "g10_test")
        if test is None:
            counts["g10_records_with_no_test_date"] += 1
            continue
        state = SHUT if r[54] == "Y" else PRODUCING if (gas or cond or water) else NEITHER
        yield ("G", int(rid)), (test, e[4:8] + e[0:4], ""), {"kind": GAS, "test": test, "state": state,
                                                           "water": water, "liquid": cond}


def latest(tests: Iterable[tuple[tuple, tuple, dict]], since: str, counts: Counter, what: str) -> dict[tuple, dict]:
    """{key: its latest test}, where that is dated on or after `since`."""
    best: dict[tuple, tuple[tuple, dict]] = {}
    for k, rank, t in tests:
        if k not in best or rank >= best[k][0]:
            best[k] = (rank, t)
    out = {k: t for k, (_r, t) in best.items() if t["test"] >= since}
    counts[f"{what}_completions"] = len(best)
    counts[f"{what}_latest_before_the_window"] = len(best) - len(out)
    return out


# ---------------------------------------------------------------- the Full Wellbore file
def keymap(lines: Iterable[bytes], counts: Counter) -> dict[tuple, str | None]:
    """{key: API number}: each oil key (district, lease, well number) and gas RRC identification number of a
    completion (02) or well-ID (21) segment, under its root's API number; None for a key under two."""
    out: dict[tuple, str | None] = {}
    cur: str | None = None
    first = True
    for raw in lines:
        seg = raw[:2]
        if first:
            if seg != b"01":
                raise SystemExit("the Full Wellbore file does not open with a root segment (01), as wba091 lays it out")
            first = False
        if seg == b"01":
            api = raw[2:10].decode("ascii", "replace")
            cur = api if api.isdigit() else None
        elif seg in (b"02", b"21") and cur is not None:
            k = raw[2:16].decode("ascii", "replace")
            if k[:1] == "O" and k[1:3].isdigit() and k[3:8].isdigit() and k[8:14].strip():
                key: tuple = ("O", int(k[1:3]), int(k[3:8]), k[8:14].strip())
            elif k[:1] == "G" and k[1:7].isdigit():
                key = ("G", int(k[1:7]))
            else:
                continue
            if out.setdefault(key, cur) not in (cur, None):
                out[key] = None
    counts["wellbore_keys"] = len(out)
    counts["wellbore_keys_under_two_api_numbers"] = sum(1 for v in out.values() if v is None)
    return out


# ---------------------------------------------------------------- positions
def _api8(v: Any) -> str | None:
    d = "".join(ch for ch in str(v or "") if ch.isdigit())
    return d[-8:] if len(d) >= 8 else None


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def _in_texas(la: float | None, lo: float | None) -> bool:
    return bool(la and lo and TEXAS[0] <= la <= TEXAS[1] and TEXAS[2] <= lo <= TEXAS[3])


def viewer_box(lat: float, lon: float, miles: float) -> set[str]:
    """The API numbers layer 9 maps in the box around a point."""
    s, w, n, e = qc.box(lat, lon, miles)
    out: set[str] = set()
    off = 0
    while True:
        q = {"where": "1=1", "geometry": f"{w},{s},{e},{n}", "geometryType": "esriGeometryEnvelope", "inSR": "4326",
             "spatialRel": "esriSpatialRelIntersects", "outFields": "OBJECTID,API", "returnGeometry": "false",
             "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000, "f": "json"}
        d = qc.get_json(VIEWER.format(9) + "?" + urllib.parse.urlencode(q))
        if "error" in d:
            raise SystemExit(f"layer 9: {d['error']}")
        feats = d.get("features") or []
        out |= {a for a in (_api8((f.get("attributes") or {}).get("API")) for f in feats) if a}
        if not feats or not d.get("exceededTransferLimit"):
            return out
        off += len(feats)


def viewer_points(apis: list[str]) -> dict[str, tuple[float, float]]:
    """{API: (lat, lon)}: each API number's first feature on layer 9 by OBJECTID inside Texas's box, a hundred to a
    query."""
    out: dict[str, tuple[float, float]] = {}
    for i in range(0, len(apis), 100):
        part = apis[i:i + 100]
        q = {"where": "API IN (" + ",".join(f"'{a}'" for a in part) + ")",
             "outFields": "OBJECTID,API,GIS_LAT83,GIS_LONG83", "returnGeometry": "false", "orderByFields": "OBJECTID",
             "f": "json"}
        d = qc.get_json(VIEWER.format(9) + "?" + urllib.parse.urlencode(q))
        if "error" in d or d.get("exceededTransferLimit"):
            raise SystemExit(f"layer 9: {d.get('error') or 'more features than one answer holds'}")
        for f in d.get("features") or []:
            a = f.get("attributes") or {}
            api, la, lo = _api8(a.get("API")), _num(a.get("GIS_LAT83")), _num(a.get("GIS_LONG83"))
            if api in part and la is not None and lo is not None and _in_texas(la, lo):
                out.setdefault(api, (la, lo))
    return out


def spot_box(lat: float, lon: float, miles: float) -> set[str]:
    s, w, n, e = qc.box(lat, lon, miles)
    rows = qc.soda("uumf-5r4y", {"$select": "api", "$where": f"gis_lat83 between {s:.6f} and {n:.6f} and gis_long83 "
                                 f"between {w:.6f} and {e:.6f}"})
    return {a for a in (_api8(r.get("api")) for r in rows) if a}


def spot_points(apis: list[str]) -> dict[str, tuple[float, float]]:
    """{API: (lat, lon)}: each API number's first bottom location in API order inside Texas's box, a hundred to a
    query."""
    out: dict[str, tuple[float, float]] = {}
    for i in range(0, len(apis), 100):
        inlist = ",".join(f"'{k}'" for k in apis[i:i + 100])
        for r in qc.soda("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83", "$where": f"api in ({inlist})",
                                       "$order": "api,:id"}):
            k, la, lo = _api8(r.get("api")), _num(r.get("gis_lat83")), _num(r.get("gis_long83"))
            if k and k not in out and la is not None and lo is not None and _in_texas(la, lo):
                out[k] = (la, lo)
    return out


# ---------------------------------------------------------------- the rings and the row's phrases
def ring(tests: list[dict]) -> dict[str, Any]:
    """One ring's figures from its completions' tests."""
    prod = [t for t in tests if t["state"] == PRODUCING]
    water = [t["water"] for t in prod]
    g: dict[str, Any] = {
        "completions": len(tests), "producing": len(prod), "shut_in": sum(1 for t in tests if t["state"] == SHUT),
        "oil": sum(1 for t in prod if t["kind"] == OIL), "gas": sum(1 for t in prod if t["kind"] == GAS),
        "water": sum(water), "water_oil": sum(t["water"] for t in prod if t["kind"] == OIL),
        "water_gas": sum(t["water"] for t in prod if t["kind"] == GAS),
        "liquid_tenths": sum(t["liquid"] for t in prod),
        "median": statistics.median(water) if water else None, "largest": max(water) if water else None,
        "at_ceiling": sum(1 for t in prod if t["kind"] == OIL and t["water"] >= W10_WATER_MAX),
        "tests": [min(t["test"] for t in tests), max(t["test"] for t in tests)] if tests else None}
    tot = g["water"] + g["liquid_tenths"] / 10
    g["water_share"] = g["water"] / tot if tot else None
    return g


def _n(k: int, one: str, many: str) -> str:
    return f"{k:,} {one if k == 1 else many}"


def _med(v: float) -> str:
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"


def ring_phrase(r: float, g: dict, first: bool) -> str:
    """The ring as the row says it: its producing completions' water, the first ring saying what the figure is."""
    shut = ""
    if g["shut_in"]:
        shut = ("; " + (_n(g["shut_in"], "more completion was", "more completions were") if g["producing"]
                        else _n(g["shut_in"], "completion was", "completions were")) + " reported shut in")
    if not g["producing"]:
        return f"within {r:g} mi, no completion reported production on its latest test{shut}"
    if g["oil"] and g["gas"]:
        who = _n(g["producing"], "completion", "completions")
    elif g["oil"]:
        who = _n(g["producing"], "oil well", "oil wells")
    else:
        who = _n(g["producing"], "gas well", "gas wells")
    if not g["water"]:
        their = "its" if g["producing"] == 1 else "their"
        return f"within {r:g} mi, {who} reported production and no water on {their} latest test{shut}"
    what = " barrels of water a day between them on their latest tests" if first else ""
    split = ""
    if g["oil"] and g["gas"]:
        ow = f"{g['water_oil']:,}" if g["water_oil"] else "none"
        gw = f"{g['water_gas']:,}" if g["water_gas"] else "none"
        split = f" ({_n(g['oil'], 'oil well', 'oil wells')}, {ow}; {_n(g['gas'], 'gas well', 'gas wells')}, {gw})"
    big = f" and the largest {g['largest']:,}" if g["producing"] > 1 else ""
    ceil = (f" ({_n(g['at_ceiling'], 'test', 'tests')} at 9,999, the most a W-10 records, so at least that)"
            if g["at_ceiling"] else "")
    share = (f", {round(100 * g['water_share']):d} percent of the liquids they made" if g["water_share"] is not None
             else "")
    return (f"within {r:g} mi, {who} reported {g['water']:,}{what}{split}, a median of {_med(g['median'])} a well"
            f"{big}{ceil}{share}{shut}")


def phrases(near: list[tuple[float, dict]], asof: str, got: str) -> tuple[list[str], dict]:
    """The row's phrases for the completions near a centroid [(metres, test)], and the rings' figures; no phrase where
    none lies within the outer ring."""
    rings = {r: ring([t for m, t in near if m < r * qc.MILE]) for r in RINGS_MI}
    if not rings[max(RINGS_MI)]["completions"]:
        return [], rings
    out = [f"its W-10 and G-10 files of {asof}, read {got}"]
    out += [ring_phrase(r, rings[r], i == 0) for i, r in enumerate(RINGS_MI)]
    a, b = rings[max(RINGS_MI)]["tests"]
    out.append(f"the tests dated {a[:7]} to {b[:7]}")
    return out, rings


# ---------------------------------------------------------------- the whole read
def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tests_by_api(counts: Counter) -> tuple[dict[str, list[dict]], dict[str, Any]]:
    """{API number: its completions' latest tests} from the two files joined through the Full Wellbore file, and what
    was read."""
    read: dict[str, Any] = {}
    kept: dict[tuple, dict] = {}
    for what, path, size, parse in (("w10", W10, 110, w10), ("g10", G10, 130, g10)):
        own, got = file_dates(path)
        since = months_before(own, MONTHS)
        with (gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")) as fh:
            raw = fh.read()
        kept.update(latest(parse(records(raw, size, what), got, counts), since, counts, what))
        bad = counts[f"{what}_records_not_as_{'ola001' if what == 'w10' else 'gsa018'}"]
        if bad > 0.01 * counts[f"{what}_records"]:
            raise SystemExit(f"{what}: {bad:,} of {counts[f'{what}_records']:,} records do not read as its manual "
                             "lays them out")
        read[what] = {"file": os.path.basename(path), "bytes": os.path.getsize(path), "sha256": _sha(path),
                      "own_date": own, "downloaded": got, "window_from": since}
    with gzip.open(WELLBORE, "rb") as fh:
        km = keymap(fh, counts)
    by_api: dict[str, list[dict]] = {}
    for k, t in kept.items():
        api = km.get(k)
        if api is None:
            counts["not_joined_" + ("key_under_two_api_numbers" if k in km else "key_not_in_the_wellbore_file")] += 1
            continue
        by_api.setdefault(api, []).append(t)
    counts["joined"] = sum(len(v) for v in by_api.values())
    read["wellbore"] = {"file": os.path.basename(WELLBORE), "bytes": os.path.getsize(WELLBORE)}
    read["as_of"] = min(read["w10"]["own_date"], read["g10"]["own_date"])
    read["read"] = max(read["w10"]["downloaded"], read["g10"]["downloaded"])
    return by_api, read


def near(lat: float, lon: float, by_api: dict[str, list[dict]], counts: Counter) -> list[tuple[float, dict]]:
    """[(metres, test)] for the completions placed within the outer ring of a point."""
    reach = max(RINGS_MI)
    cand = sorted(a for a in viewer_box(lat, lon, reach) | spot_box(lat, lon, reach) if a in by_api)
    l9 = viewer_points(cand)
    sp = spot_points([a for a in cand if a not in l9])
    out = []
    for a in cand:
        pt = l9.get(a) or sp.get(a)
        if pt is None:
            counts["candidates_with_no_position"] += 1
            continue
        m = qc.hav(lat, lon, pt[0], pt[1])
        if m < reach * qc.MILE:
            counts["placed_at_a_surface_hole" if a in l9 else "placed_at_a_bottom_location"] += len(by_api[a])
            out += [(m, t) for t in by_api[a]]
    return out


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "--self-test":
        return self_test()
    if len(argv) != 3:
        raise SystemExit((__doc__ or "").split("\n\n")[1])
    golden, out_path = argv[1], argv[2]
    counts: Counter = Counter()
    by_api, read = tests_by_api(counts)
    print(f"the W-10 file of {read['w10']['own_date']} ({counts['w10_records']:,} records, sha256 "
          f"{read['w10']['sha256'][:16]}...) and the G-10 file of {read['g10']['own_date']} "
          f"({counts['g10_records']:,}, "
          f"sha256 {read['g10']['sha256'][:16]}...), downloaded {read['read']}: {counts['w10_completions']:,} oil and "
          f"{counts['g10_completions']:,} gas completions with a test, {counts['joined']:,} joined to an API number "
          f"with their latest test dated from {read['w10']['window_from']}")
    print("  " + ", ".join(f"{k} {v:,}" for k, v in sorted(counts.items())))
    results = []
    for name, g in qc.parcels(golden).items():
        la, lo = float(g["record"]["location.lat"]), float(g["record"]["location.lon"])
        pc: Counter = Counter()
        found = near(la, lo, by_api, pc)
        ph, rings = phrases(found, read["as_of"], read["read"])
        line = (g.get("lines") or {}).get("produced_water_tests")
        results.append(qc.compare(name, "produced_water_tests", line, ph, silent=not ph))
        r10 = rings[max(RINGS_MI)]
        print(f"  {name}: {r10['completions']:,} completions within {max(RINGS_MI):g} mi "
              f"({pc['placed_at_a_surface_hole']:,} at a surface hole, {pc['placed_at_a_bottom_location']:,} at a "
              f"bottom location; {pc['candidates_with_no_position']:,} candidates unplaced)")
    return qc.report(results, out_path)


# ---------------------------------------------------------------- the self-test: no request made
def _w10rec(dist: str, lease: str, well: str, eff: str, test: str, oil: int, water: int, gas: int, kind: str,
            processed: str) -> bytes:
    r = (dist + lease + well.ljust(6) + " " + "202610" + eff + "S" + "P" + " " * 20 + test + f"{oil:06d}"
         + f"{water:04d}" + f"{gas:07d}" + "0" * 5 + "0" * 6 + "000000" + kind + processed + " " * 8)
    assert len(r) == 110, len(r)
    return r.encode("cp037")


def _g10rec(rid: str, test: str, gas: int, cond: int, water: int, shut: str, eff: str) -> bytes:
    r = ("GT" + "08" + rid + " " + test + " " + f"{gas:05d}" + " " + f"{cond:06d}" + " " + f"{water:05d}" + " "
         + "0" * 6 + " " + "0" * 7 + " " + shut + " " + "0" * 4 + " " + "0" * 3 + " " + "0" * 5 + " " + "0" * 5 + " "
         + "0" * 5 + " " + "0" * 5 + " " + " " + " " + " " + " " + "0" * 8 + " " + " " + " " + "OOOOOO" + "  "
         + " " * 8 + "  " + eff)
    assert len(r) == 130, len(r)
    return r.encode("cp037")


def self_test(quiet: bool = False) -> int:
    """The parsers, the latest-test and join rules and the row's phrases on records written here; 0 where all hold, a
    check that raises counting as one that fails."""
    fails: list[str] = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    try:
        _self_checks(ok)
    except Exception as e:                                                 # noqa: BLE001
        fails.append(f"a check raised {type(e).__name__}: {e}")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


def _self_checks(ok: Callable[..., None]) -> None:
    c: Counter = Counter()
    wraw = b"".join([
        _w10rec("08", "12345", "1H", "20260101", "20251231", 1000, 500, 900, "00", "20260105"),   # an earlier test
        _w10rec("08", "12345", "1H", "20260301", "20260215", 800, 600, 700, "00", "20260305"),    # its latest
        _w10rec("08", "12345", "1H", "20260201", "20260215", 9, 9, 9, "00", "20260205"),           # same day, earlier
        _w10rec("7C", "00042", "2", "20260401", "20260300", 50, 9999, 10, "00", "20260405"),      # day 00, at 9,999
        _w10rec("8A", "00007", "3", "20260401", "20260310", 0, 0, 0, "SH", "20260405"),           # shut in
        _w10rec("8A", "00008", "4", "20260401", "20260310", 0, 0, 0, "00", "20260405"),           # nothing: neither
        _w10rec("8A", "00009", "5", "20260401", "20260310", 30, 0, 5, "PP", "20260405"),          # partial plug
        _w10rec("8A", "00010", "6", "20260401", "20260310", 30, 20, 5, "PR", "20260405"),         # PR, not listed
        _w10rec("8A", "00011", "7", "20260401", "20240110", 30, 20, 5, "00", "20260405"),         # before the window
        _w10rec("8A", "00012", "8", "20260401", "20271310", 30, 20, 5, "00", "20260405"),         # no calendar date
        _w10rec("XX", "00013", "9", "20260401", "20260310", 30, 20, 5, "00", "20260405"),         # no such district
    ])
    since = months_before("2026-10-24", MONTHS)
    ok(since == "2024-10-24" and months_before("2026-03-31", 1) == "2026-02-28", "the window's first day, held or the "
       "month's last")
    t_w = latest(w10(records(wraw, 110, "w10"), "2026-11-08", c), since, c, "w10")
    k1 = ("O", 10, 12345, "1H")
    ok(t_w[k1]["test"] == "2026-02-15" and t_w[k1]["water"] == 600 and t_w[k1]["liquid"] == 800,
       "a W-10's latest test: by test date, then effective date; district 08 as 10")
    k2 = ("O", 9, 42, "2")
    ok(t_w[k2]["test"] == "2026-03-01" and t_w[k2]["water"] == 9999 and c["w10_test_day_00_read_as_the_first"] == 1,
       "a test day of 00 read as the month's first; district 7C as 09")
    ok([t_w[("O", 11, n, str(n - 4))]["state"] for n in (7, 8, 9, 10)] == [SHUT, NEITHER, NEITHER, PRODUCING],
       "SH shut in; no production, or a listed type (PP), neither; PR, which OLA001 does not list, producing")
    ok(("O", 11, 11, "7") not in t_w and c["w10_latest_before_the_window"] == 1 and ("O", 11, 12, "8") not in t_w
       and c["w10_test_not_a_date"] == 1 and c["w10_records_not_as_ola001"] == 1,
       "a test before the window, a date that is none and a district OLA001 does not list are not read")
    graw = b"".join([
        _g10rec("123456", "06302026", 500, 25, 1200, " ", "07012026"),
        _g10rec("123456", "06302026", 400, 20, 1100, " ", "06012026"),       # the same test day, an earlier effective
        _g10rec("654321", "08312025", 0, 0, 0, "Y", "09012025"),
        _g10rec("111111", "08312025", 0, 0, 0, " ", "09012025"),
    ])
    t_g = latest(g10(records(graw, 130, "g10"), "2026-11-08", c), since, c, "g10")
    ok(t_g[("G", 123456)]["water"] == 1200 and t_g[("G", 123456)]["test"] == "2026-06-30"
       and t_g[("G", 654321)]["state"] == SHUT and t_g[("G", 111111)]["state"] == NEITHER,
       "a G-10's dates read MMDDCCYY, the latest by effective date; Y shut in; no gas, condensate or water, neither")
    wb = b"\n".join([b"0142301234" + b" " * 10, b"02O1012345" + b"1H    " + b" " * 5, b"21O1012345" + b"1H    ",
                     b"0142305678", b"02G123456", b"0142309999", b"02O0900042" + b"2     ",
                     b"0142300001", b"02O0900042" + b"2     "]) + b"\n"
    km = keymap(io.BytesIO(wb), c)
    ok(km[k1] == "42301234" and km[("G", 123456)] == "42305678" and km[k2] is None,
       "the Full Wellbore file's keys under each root's API number; a key under two is not read")
    t1, t2 = t_w[k1], t_g[("G", 123456)]
    pr = t_w[("O", 11, 10, "6")]
    sh = t_w[("O", 11, 7, "3")]
    ph, rings = phrases([(1000.0, t1), (2000.0, t2), (3000.0, sh), (9000.0, pr), (9000.0, t_w[k2])],
                        "2026-10-24", "2026-11-08")
    ok(ph[1] == "within 5 mi, 2 completions reported 1,800 barrels of water a day between them on their latest tests "
       "(1 oil well, 600; 1 gas well, 1,200), a median of 900 a well and the largest 1,200, 96 percent of the liquids "
       "they made; 1 more completion was reported shut in", "the first ring as the row says it", ph[1])
    ok(ph[2] == "within 10 mi, 4 completions reported 11,819 (3 oil wells, 10,619; 1 gas well, 1,200), a median of "
       "900 a well and the largest 9,999 (1 test at 9,999, the most a W-10 records, so at least that), 99 percent of "
       "the liquids they made; 1 more completion was reported shut in", "the second ring, a test at 9,999 among them",
       ph[2])
    ok(rings[5.0]["liquid_tenths"] == 825 and rings[10.0]["at_ceiling"] == 1 and rings[10.0]["completions"] == 5,
       "the oil and condensate in tenths of a barrel (OLA001's 9(5)V9(1), GSA018's 9(05)V9)")
    ok(ph[0] == "its W-10 and G-10 files of 2026-10-24, read 2026-11-08" and ph[3] == "the tests dated 2026-02 to "
       "2026-06", "the files' dates and the span of the tests within 10 mi")
    two = phrases([(100.0, dict(t1, water=10)), (200.0, dict(t1, water=11))], "d", "r")[0][1]
    ok(", a median of 10.5 a well and the largest 11," in two
       and two.startswith("within 5 mi, 2 oil wells reported 21 "),
       "a median of two is their mean, to the tenth")
    none = phrases([(100.0, sh), (10000.0, dict(t1, water=0))], "d", "r")[0]
    ok(none[1] == "within 5 mi, no completion reported production on its latest test; 1 completion was reported shut in"
       and none[2] == "within 10 mi, 1 oil well reported production and no water on its latest test; 1 more completion "
       "was reported shut in", "a ring with none producing, and one whose producing reported no water", none)
    ok(phrases([(20000.0, t1)], "d", "r")[0] == [], "silent where no completion lies within 10 mi")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
