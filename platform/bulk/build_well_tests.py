#!/usr/bin/env python3
"""The Railroad Commission's oil and gas well tests — each completion's latest Form W-10 or G-10 of the 24 months to the
files' own dates, with the water it reported on its test day, at its well — → data/water/well_tests.json.gz.

    python3 platform/bulk/build_well_tests.py [--fetch] [--w10 PATH] [--g10 PATH] [--wellbore PATH]

SOURCES. Two of RRC's data sets (Data Sets Available for Download, EBCDIC, "Monthly", "Available by the 27th"), each "test
information, including reports filed late, for the most recent 26 month reporting period":
  - "Oil Well Status (26 Month W-10)", the Form W-10 tests laid out in the Oil Well Status Report tape manual (OLA001,
    revised 1998-10-01, sha256 5cb30a2b…): fixed 110-byte records, no separators. The file of 2026-10-24 holds thirteen
    months of them (effective 2025-10-01 to 2026-10-21), whatever the data set's name says. Read: the district (1-2), the
    lease number (3-7) and the well number (8-13), for the join only; the test date (51-58); the daily oil (59-64, barrels
    to one decimal); the daily water (65-68, "the barrels of water produced by the well", whole barrels, so 9,999 at
    most); the daily gas (69-75); the type-well flag (93-94), "type of well if not producing"; and the effective and
    processed dates (21-28, 95-102), which order two tests of one date.
  - "Gas Well Status (26 Month G-10)", the Form G-10 tests laid out in the Gas Well Status Report tape manual (GSA018,
    revised October 2009, sha256 f70913c8…): fixed 130-byte records. Read: the record id (1-2, "GT"); the RRC
    identification number (5-10), "unique within the state", for the join only; the test date (12-19, MMDDCCYY); the gas
    (21-25), condensate (27-32, barrels to one decimal) and water (34-38) of the test; the shut-in indicator (55); and the
    effective date (123-130).
Both forms report the water in barrels a day (Form W-10's and Form G-10's own columns, "BBL/DAY"). A G-10's rate "is the
actual production during the final 24 hours" of a test of 72 hours at least (the form's instructions); a W-10's is a
day's test "under normal operating conditions, at a stabilized rate".

NEITHER FILE CARRIES AN API NUMBER. A W-10 is keyed by district, lease and well number, a G-10 by the gas well's RRC
identification number. Both keys sit in the Full Wellbore file (build_protection_depths.py, data/water/raw/rrc_wellbore/,
read as that builder reads it) under each well's API number, in its completion segment (WBCOMPL, 02) and its well-ID
segment (WBWELLID, 21): "O", the district (numbered 1 to 14 there: 6E as 07, 7B 08, 7C 09, 08 10, 8A 11, 09 13 and 10
14, as every W-10 of 2026-10-24 bears out), the lease and the well number at 3-16, or "G" and the RRC identification
number at 3-9. A key the file holds under two API numbers is not read, and its tests are counted.

WHAT IS KEPT, per completion (one oil well on one lease, or one gas well), its latest test dated in the 24 months to its
file's own date: the API number; the well's position (its surface hole, from layer 9 of the RRC GIS viewer or the casing
store, else its bottom spot in data/water/rrc_wellbores.json.gz, as protection depths are placed); oil or gas; the test
date; whether it reported production (oil, condensate, gas or water above zero, on a well neither flagged shut-in nor of
a non-producing type), was shut in, or neither; the water; the oil or condensate; and the gas, in MCF a day (an oil
well's casinghead gas, a gas well's own; kept since 2026-11-10). A date that is no calendar date, or falls before 1900
or after the file's date, is not read and is counted (a W-10 test date of day 00, a month with no day, is read as the
month's first), as is a record that does not read as its manual lays it out; more than 1 percent of either file so is
refused.

NOT READ. W-10: the "other producing method" (31-50), free text, and the gas lift gas, shut-in date and pressures. G-10:
the operator's number (105-110), the pressures, gravities and ratio. The lease and well numbers and the RRC
identification number join a test to its API number and are not kept. No person's or company's name is in either
file's read positions, and none is kept.

WHAT IT IS NOT. A test-day rate is one day's production as the operator reported it: not an annual volume, not the
well's rate since, and not water anyone sells or has to spare. Not every producing well files: "a producing well that is
the only well on an oil lease is exempt from annual testing" (Form W-10's instructions), and a gas well whose
deliverability and production stay at or under 100 MCF a day (250 in fields without special field rules) "is exempt
from further G-10 testing" (Form G-10's).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import gzip
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_protection_depths as bpd                                      # noqa: E402  (GoAnywhere client, layer 9, records)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "well_tests.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "rrc_well_tests")
WELLBORE = os.path.join(bpd.RAW, bpd.FILE)
VERSION = "well-tests-2"                     # 2: the test day's gas kept
SCALE = 10 ** 8          # degrees × 10^8, as the casing, wellbore and protection depth stores (round 9, step 80)
SOURCE_PAGE = bpd.SOURCE_PAGE
WINDOW_MONTHS = 24
EARLIEST = "1900-01-01"
UNREADABLE_LIMIT = 0.01
STALE_DAYS = 62          # a file the page lists as older than this at download is not this month's: RRC posts monthly
FILES = {
    "w10": {"set": "Oil Well Status (26 Month W-10)", "name": "wlf607.ebc.gz", "rec": 110,
            "link": "https://mft.rrc.texas.gov/link/af355cae-e78b-4337-aba8-7ce57073dba3",
            "manual": {"name": "Oil Well Status Report (Form W-10) Magnetic Tape User's Guide (OLA001)",
                       "revised": "1998-10-01", "url": "https://www.rrc.texas.gov/media/htcn0kpc/ola001k.pdf",
                       "sha256": "5cb30a2ba0e59bb268eae364cccbfd57157f4060efbeb427601f7500129fd5f3"}},
    "g10": {"set": "Gas Well Status (26 Month G-10)", "name": "gse10.ebc", "rec": 130,
            "link": "https://mft.rrc.texas.gov/link/1363c373-fe71-4044-aa23-3c90cd162ff9",
            "manual": {"name": "Gas Well Status Report (Form G-10) Magnetic Tape User's Guide (GSA018)",
                       "revised": "2009-10", "url": "https://www.rrc.texas.gov/media/frhd4zs4/gsa018k.pdf",
                       "sha256": "f70913c82f733e0495d95c1b49b758ae61ef53bd1fe36b6f89af29d7c3de95dd"}},
}
FORMS = {"w10": "https://www.rrc.texas.gov/media/1zjb4wcj/w-10ins.pdf",
         "g10": "https://www.rrc.texas.gov/media/t5lkfqlv/g-10ins.pdf"}
# The W-10's districts as the Full Wellbore file numbers them (every W-10 key of 2026-10-24 joins under this numbering).
DISTRICT = {"01": 1, "02": 2, "03": 3, "04": 4, "05": 5, "06": 6, "6E": 7, "7B": 8, "7C": 9, "08": 10, "8A": 11, "09": 13,
            "10": 14}
# OLA001's "type of well if not producing" codes; a W-10 bearing one is not counted as producing.
NOT_PRODUCING = {"AI", "GI", "WI", "ST", "CO", "DI", "AB", "TA", "SH", "LP", "GS", "WS", "GT", "OB", "OS", "LU", "DW", "PP",
                 "SM", "BM"}
SHUT_IN = {"SH", "SM"}
W10_WATER_MAX = 9999     # PIC 9(4): a W-10 at 9,999 barrels made at least that
KINDS = {0: "oil well (Form W-10)", 1: "gas well (Form G-10)"}
STATES = {0: "reported production on its test day", 1: "shut in", 2: "neither: no production reported, and not shut in"}
PLACED = {1: "surface hole (layer 9 of the RRC GIS viewer, or the casing store's)",
          0: "bottom spot (rrc_wellbores.json.gz), a vertical well's"}


def _iso(s: str, latest: str, counts: Counter, what: str) -> str | None:
    """CCYYMMDD as YYYY-MM-DD; None for zeros or blanks, and for a date that is no calendar date or falls before 1900
    or after `latest` (each counted)."""
    if not s.strip("0 "):
        return None
    if not s.isdigit():
        counts[f"{what}_not_a_date"] += 1
        return None
    if s[6:8] == "00" and s[4:6] != "00":         # a month with no day: read as the month's first, the earlier reading
        counts[f"{what}_day_00_read_as_the_1st"] += 1
        s = s[:6] + "01"
    try:
        d = _dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        counts[f"{what}_not_a_date"] += 1
        return None
    if not EARLIEST <= d <= latest:
        counts[f"{what}_out_of_range"] += 1
        return None
    return d


def _num(s: str) -> int | None:
    return int(s) if s.isdigit() else None


def _fixed(path: str, rec: int, what: str):
    """The file's records, `rec` bytes each with no separators, as text (EBCDIC, cp037)."""
    with bpd._open(path) as fh:
        raw = fh.read()
    if not raw or len(raw) % rec:
        raise SystemExit(f"{path}: {len(raw):,} bytes are not whole {rec}-byte records, as {what} lays the file out; "
                         "nothing is written")
    text = raw.decode("cp037")
    for i in range(0, len(text), rec):
        yield text[i:i + rec]


def w10_tests(path: str, latest: str, counts: Counter):
    """({(district, lease, well no): (rank, test)}, ...) — each W-10 record's kept fields, keyed for the join."""
    n = bad = 0
    for r in _fixed(path, 110, "OLA001"):
        n += 1
        dist, lease, well = r[0:2], r[2:7], r[7:13].strip()
        oil, water, gas = _num(r[58:64]), _num(r[64:68]), _num(r[68:75])
        if dist not in DISTRICT or not lease.isdigit() or not well or None in (oil, water, gas):
            bad += 1
            continue
        test = _iso(r[50:58], latest, counts, "w10_test_date")
        if test is None:
            counts["w10_tests_with_no_readable_date"] += 1
            continue
        tw = r[92:94]
        state = 1 if tw in SHUT_IN else 2 if tw in NOT_PRODUCING or not (oil or water or gas) else 0
        rank = (test, r[20:28], r[94:102])
        yield ("O", DISTRICT[dist], int(lease), well), rank, {"kind": 0, "test": test, "state": state, "water": water,
                                                             "liquid": oil, "gas": gas}
    counts["w10_records"] = n
    counts["w10_records_not_as_ola001"] = bad
    if bad > UNREADABLE_LIMIT * n:
        raise SystemExit(f"{path}: {bad:,} of {n:,} records do not read as OLA001 lays out a W-10 (a district it lists, "
                         "the lease number in digits, a well number, and the oil, water and gas in digits); nothing is "
                         "written")


def g10_tests(path: str, latest: str, counts: Counter):
    """The same for each G-10 record, keyed by the gas well's RRC identification number."""
    n = bad = 0
    for r in _fixed(path, 130, "GSA018"):
        n += 1
        rid, gas, cond, water = r[4:10], _num(r[20:25]), _num(r[26:32]), _num(r[33:38])
        if r[0:2] != "GT" or not rid.isdigit() or None in (gas, cond, water):
            bad += 1
            continue
        t = r[11:19]
        test = _iso(t[4:8] + t[0:4], latest, counts, "g10_test_date")       # MMDDCCYY
        if test is None:
            counts["g10_tests_with_no_readable_date"] += 1
            continue
        e = r[122:130]
        state = 1 if r[54] == "Y" else 0 if (gas or cond or water) else 2
        yield ("G", int(rid)), (test, e[4:8] + e[0:4], ""), {"kind": 1, "test": test, "state": state, "water": water,
                                                             "liquid": cond, "gas": gas}
    counts["g10_records"] = n
    counts["g10_records_not_as_gsa018"] = bad
    if bad > UNREADABLE_LIMIT * n:
        raise SystemExit(f"{path}: {bad:,} of {n:,} records do not read as GSA018 lays out a G-10 (record id GT, the RRC "
                         "identification number, gas, condensate and water in digits); nothing is written")


def keys(path: str, counts: Counter) -> dict:
    """{key: api8}: every oil key (district, lease, well number) and gas RRC identification number the Full Wellbore
    file holds in its completion (02) and well-ID (21) segments, under its root's API number; a key under two API
    numbers maps to None."""
    out: dict = {}
    wc: Counter = Counter()
    cur = None
    for rec in bpd.records(path, wc):
        rid = rec[:2]
        if rid == "01":
            api = rec[2:10]
            cur = api if api.isdigit() else None
        elif rid in ("02", "21") and cur is not None:
            if rec[2] == "O" and rec[3:5].isdigit() and rec[5:10].isdigit() and rec[10:16].strip():
                k = ("O", int(rec[3:5]), int(rec[5:10]), rec[10:16].strip())
            elif rec[2] == "G" and rec[3:9].isdigit():
                k = ("G", int(rec[3:9]))
            else:
                continue
            if out.setdefault(k, cur) not in (cur, None):
                out[k] = None
    counts["wellbore_oil_keys"] = sum(1 for k in out if k[0] == "O")
    counts["wellbore_gas_ids"] = sum(1 for k in out if k[0] == "G")
    counts["wellbore_keys_under_two_apis"] = sum(1 for v in out.values() if v is None)
    return out


def _since(asof: str, months: int) -> str:
    y, m = divmod(int(asof[:4]) * 12 + int(asof[5:7]) - 1 - months, 12)
    d = min(int(asof[8:]), [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31,
                            30, 31][m])
    return f"{y:04d}-{m + 1:02d}-{d:02d}"


def _file_meta(path: str, which: str) -> tuple[dict, str, str]:
    """(the file's record for meta, the date it was downloaded, the file's own date)."""
    side = bpd._sidecar(path)
    got = ((side.get("downloaded") or "")[:10]
           or _dt.datetime.fromtimestamp(os.path.getmtime(path), _dt.timezone.utc).date().isoformat())
    listed = str(side.get("listed_modified") or "")[:10]
    own = listed if listed and listed <= got else got
    if listed and (_dt.date.fromisoformat(got) - _dt.date.fromisoformat(listed)).days > STALE_DAYS:
        raise SystemExit(f"{path}: RRC's page listed this {FILES[which]['set']} file as of {listed}, more than "
                         f"{STALE_DAYS} days before it was downloaded ({got}): the month's file may sit under another "
                         "name on the page; nothing is written")
    rec = {"set": FILES[which]["set"], "name": os.path.basename(path), "bytes": os.path.getsize(path),
           "sha256": bpd._sha(path), **({k: side[k] for k in ("link", "listed_modified", "downloaded") if side.get(k)}),
           "manual": FILES[which]["manual"], "form_instructions": FORMS[which]}
    return rec, got, own


def build(w10: str, g10: str, wellbore: str = WELLBORE, surface_holes: tuple[dict, dict] | None = None) -> dict:
    """The store from the two test files and the Full Wellbore file; surface_holes is (points, what was read) from
    build_protection_depths.layer9(), read here when not given."""
    counts: Counter = Counter()
    files, windows = {}, {}
    latest: dict = {}
    for which, path, reader in (("w10", w10, w10_tests), ("g10", g10, g10_tests)):
        rec, got, own = _file_meta(path, which)
        since = _since(own, WINDOW_MONTHS)
        files[which], windows[which] = rec, {"from": since, "to": own}
        seen: dict = {}
        for k, rank, t in reader(path, got, counts):
            if k not in seen or rank >= seen[k][0]:
                if k in seen and rank == seen[k][0] and seen[k][1] != t:
                    counts[f"{which}_completions_with_two_differing_tests_of_one_rank"] += 1
                seen[k] = (rank, t)
        counts[f"{which}_completions"] = len(seen)
        for k, (rank, t) in seen.items():
            if t["test"] < since:
                counts[f"{which}_latest_test_before_the_window"] += 1
                continue
            latest[k] = t
    wf = os.path.basename(wellbore)
    wside = bpd._sidecar(wellbore)
    km = keys(wellbore, counts)
    holes, l9 = surface_holes if surface_holes is not None else bpd.layer9()
    surface, bottom = bpd.positions(holes)
    rows = []
    for k, t in latest.items():
        api = km.get(k, "")
        if not api:
            counts["unjoined_key_not_in_the_wellbore_file" if k not in km else "unjoined_key_under_two_apis"] += 1
            continue
        if api in surface:
            (la, lo), how = surface[api], 1
        elif api in bottom:
            (la, lo), how = bottom[api], 0
        else:
            counts["unplaced_no_position"] += 1
            continue
        counts[f"placed_at_{['bottom_spot', 'surface_hole'][how]}"] += 1
        rows.append((int(api), round(la * SCALE), round(lo * SCALE), how, t))
    rows.sort(key=lambda r: (r[0], r[4]["kind"], r[4]["test"]))
    cols: dict = {k: [] for k in ("api", "lat", "lon", "placed", "kind", "test", "state", "water", "liquid", "gas")}
    for api, la, lo, how, t in rows:
        for k, v in (("api", api), ("lat", la), ("lon", lo), ("placed", how), ("kind", t["kind"]),
                     ("test", int(t["test"].replace("-", ""))), ("state", t["state"]), ("water", t["water"]),
                     ("liquid", t["liquid"]), ("gas", t["gas"])):
            cols[k].append(v)
    counts["kept"] = len(cols["api"])
    counts["w10_water_at_its_largest_value"] = sum(1 for kd, w in zip(cols["kind"], cols["water"])
                                                   if kd == 0 and w == W10_WATER_MAX)
    tests = sorted(cols["test"])
    asof = min(w["to"] for w in windows.values())
    listed = [str(f.get("listed_modified") or "")[:10] for f in files.values()]
    meta = {
        "version": VERSION,
        "source": "Railroad Commission of Texas: the Oil Well Status (W-10) and Gas Well Status (G-10) files, each "
                  "completion's latest test, joined to its API number through the Full Wellbore file",
        "source_page": SOURCE_PAGE,
        "files": files,
        "wellbore": {"name": wf, "bytes": os.path.getsize(wellbore), "sha256": bpd._sha(wellbore),
                     **({k: wside[k] for k in ("link", "listed_modified", "downloaded") if wside.get(k)})},
        "retrieved": max(f.get("downloaded", "")[:10] for f in files.values()) or _dt.date.today().isoformat(),
        "built": _dt.date.today().isoformat(),
        **({"published": min(listed)} if all(listed) and min(listed) == asof else {}),
        "as_of": asof,
        "window": {**{w: v for w, v in windows.items()},
                   "rule": f"each completion's latest test, dated in the {WINDOW_MONTHS} months to its file's own date"},
        "test_dates": [_dash(tests[0]), _dash(tests[-1])] if tests else None,
        "counts": dict(counts),
        "surface_holes": l9,
        "position_scale": SCALE,
        "kinds": KINDS, "states": STATES, "placed_codes": PLACED,
        "water_largest": {"oil": W10_WATER_MAX, "why": "a W-10's daily water is four digits (PIC 9(4)), so 9,999 "
                          "barrels reads as at least that"},
        "districts": DISTRICT,
        "layout": ("columns, one row per completion: api (8-digit), lat and lon (NAD83 degrees × position_scale), "
                   "placed (1 surface hole, 0 a vertical well's bottom spot), kind (0 oil well, W-10; 1 gas well, G-10), "
                   "test (its date, YYYYMMDD), state (0 reported production, 1 shut in, 2 neither), water (barrels a "
                   "day on the test day), liquid (oil, or a gas well's condensate, tenths of a barrel a day), gas (MCF a "
                   "day on the test day: an oil well's casinghead gas, a gas well's own)"),
        "not_read": ("W-10: the other producing method (free text), the gas lift gas, the shut-in date and the pressures; "
                     "G-10: the operator's number, the pressures, the gravities and the ratio. The lease and well "
                     "numbers and the gas well's RRC identification number join a test to its API number and are not "
                     "kept"),
        "is_not": ("a test-day rate is one day's production as the operator reported it: not an annual volume, not the "
                   "well's rate since, not water anyone sells or has to spare; an oil lease's only producing well and a "
                   "gas well at or under 100 MCF a day may file no test"),
    }
    return {"meta": meta, **cols}


def _dash(d: int) -> str:
    s = f"{d:08d}"
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def fetch(dest: str = RAW, opener=None) -> tuple[str, str]:
    """This month's W-10 and G-10 files through their links, by the Full Wellbore's client
    (build_protection_depths.fetch): (w10 path, g10 path)."""
    w10, g10 = (bpd.fetch(dest, opener=opener, name=FILES[w]["name"], link=FILES[w]["link"], what=f"RRC {FILES[w]['set']}")
                for w in ("w10", "g10"))
    return w10, g10


def _newest(stem: str) -> str | None:
    return max((f for f in glob.glob(os.path.join(RAW, stem + "*")) if not f.endswith((".json", ".part"))),
               key=os.path.getmtime, default=None)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true", help="download this month's W-10 and G-10 files through RRC's public "
                                                         "links first")
    ap.add_argument("--w10", help="the W-10 file (default: the newest wlf607* under data/water/raw/rrc_well_tests/)")
    ap.add_argument("--g10", help="the G-10 file (default: the newest gse10* there)")
    ap.add_argument("--wellbore", default=WELLBORE, help="the Full Wellbore file (default: build_protection_depths.py's "
                                                         "download)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    if a.fetch:
        a.w10, a.g10 = fetch()
    w10, g10 = a.w10 or _newest("wlf607"), a.g10 or _newest("gse10")
    for what, p in (("W-10 (Oil Well Status)", w10), ("G-10 (Gas Well Status)", g10), ("Full Wellbore", a.wellbore)):
        if not p or not os.path.exists(p):
            print(f"no {what} file: download it from {SOURCE_PAGE} (the Full Wellbore by build_protection_depths.py "
                  "--fetch) and place it under data/water/raw/")
            return 1
    if not (w10 and g10):
        return 1
    doc = build(w10, g10, a.wellbore)
    tmp = a.out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, a.out)
    c = doc["meta"]["counts"]
    print(f"{c['w10_records']:,} W-10 and {c['g10_records']:,} G-10 records; {c['kept']:,} completions kept, tests "
          f"{doc['meta']['test_dates']} → {os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
