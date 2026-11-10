#!/usr/bin/env python3
"""
build_salinity_trends — chloride and dissolved solids over time at TWDB's groundwater-database wells, and where the
latest sample is a clear rise over the first:

    python3 platform/bulk/build_salinity_trends.py

    data/water/salinity_trends.json   per well sampled for chloride or dissolved solids on two or more dates at least
                                      three years apart: its first and latest results, the highest and its date, how
                                      many sample dates, and whether the latest is a rise

WHAT IS READ. The GWDB tables build_gwdb.py writes from TWDB's own download (data/gwdb/quality.parquet and wells.parquet,
git-ignored; on a runner, restored from the gwdb job's cache): chloride as USGS parameter 00940 (total) or 00941
(dissolved), dissolved solids as 70301 (sum of constituents) or 70300 (residue at 180 °C), in mg/L. On a date with two
rows for one parameter the later row is kept.

A RISE. The latest result at least half again the first and at least 100 mg/L above it, so a well moving between 10 and
20 mg/L is never called rising. A result flagged less-than is a reporting limit, never a value a rise is called from or
to. Two dates three or more years apart at least.

WHAT IT IS NOT. A cause. Salinity rises where oilfield brine reaches an aquifer, and also where pumping draws in saltier
water from below or beside, where a well's casing fails, or where the first sample came from another depth. A rise is a
reason to read the well's record, not a finding about any operator, well or site.

STOPS THE BUILD. The GWDB tables missing; fewer than MIN_WELLS wells with a series.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio                                                       # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GWDB = os.path.join(ROOT, "data", "gwdb")
OUT = os.path.join(ROOT, "data", "water", "salinity_trends.json")
VERSION = "salinity-trends-1"
CODES = {"00940": "chloride", "00941": "chloride", "70301": "tds", "70300": "tds"}
MIN_YEARS = 3.0
RISE_RATIO = 1.5
RISE_MGL = 100.0
MIN_WELLS = 10_000


def _years(a: str, b: str) -> float:
    da, db = _dt.date.fromisoformat(a[:10]), _dt.date.fromisoformat(b[:10])
    return (db - da).days / 365.25


def build(log=print) -> dict:
    import pyarrow.parquet as pq
    qp, wp = os.path.join(GWDB, "quality.parquet"), os.path.join(GWDB, "wells.parquet")
    if not (os.path.exists(qp) and os.path.exists(wp)):
        raise SystemExit(f"{GWDB}: the GWDB tables are not here (python3 platform/bulk/build_gwdb.py)")
    # The four codes are kept as the table is read, before its rows become Python objects: 0.22 million of its 2.9
    # million, which cut the build's peak memory from 2.1 GB to 0.7 GB, now that the weekly gwdb job runs it on GitHub's
    # runner (2026-11-09). The filter lists every code the table holds that the loop's own test keeps (the code with its
    # spaces trimmed), so the store is byte for byte the same.
    held = pq.read_table(qp, columns=["code"]).column("code").unique().to_pylist()
    keep = sorted(c for c in held if c is not None and str(c).strip() in CODES)
    q = pq.read_table(qp, columns=["well", "date", "code", "unit", "flag", "value", "sample_no"],
                      filters=[("code", "in", keep)]).to_pylist() if keep else []
    w = {r["well"]: r for r in pq.read_table(wp, columns=["well", "lat", "lon", "county", "aquifer", "well_depth_ft",
                                                          "well_type"]).to_pylist()}
    series = defaultdict(dict)                  # (well, param) -> {date: (sample_no, value, less_than)}
    rows = 0
    for r in q:
        p = CODES.get(str(r["code"] or "").strip())
        if not p or r["value"] is None or not str(r["unit"] or "").lower().startswith("mg/l") or not r["date"]:
            continue
        rows += 1
        d = str(r["date"])[:10]
        key = (r["well"], p)
        prev = series[key].get(d)
        rec = (str(r.get("sample_no") or ""), float(r["value"]), "<" in str(r["flag"] or ""))
        if prev is None or rec[0] >= prev[0]:
            series[key][d] = rec
    wells, counts = {}, defaultdict(int)
    for (well, p), byd in series.items():
        if len(byd) < 2:
            continue
        dates = sorted(byd)
        if _years(dates[0], dates[-1]) < MIN_YEARS:
            continue
        info = w.get(well)
        if not info or info.get("lat") is None or info.get("lon") is None:
            counts["no_position"] += 1
            continue
        (_s0, v0, lt0), (_s1, v1, lt1) = byd[dates[0]], byd[dates[-1]]
        hi_d = max(dates, key=lambda d: (not byd[d][2], byd[d][1]))
        rising = (not lt0 and not lt1 and v1 >= RISE_RATIO * v0 and v1 - v0 >= RISE_MGL)
        rec = wells.setdefault(well, {"lat": round(float(info["lat"]), 6), "lon": round(float(info["lon"]), 6),
                                      "county": info.get("county"), "aquifer": info.get("aquifer"),
                                      "depth_ft": info.get("well_depth_ft")})
        if str(info.get("well_type") or "").strip().lower() == "spring":   # a spring has a state well number too
            rec["spring"] = True
        rec[p] = [dates[0], v0, int(lt0), dates[-1], v1, int(lt1), len(dates), byd[hi_d][1], hi_d, int(rising)]
        counts[p + "_wells"] += 1
        counts[p + "_rising"] += int(rising)
    if len(wells) < MIN_WELLS:
        raise SystemExit(f"{len(wells):,} wells with a series, fewer than {MIN_WELLS:,}: the GWDB tables are not whole")
    gm = {}
    if os.path.exists(os.path.join(GWDB, "gwdb.meta.json")):
        gm = json.load(open(os.path.join(GWDB, "gwdb.meta.json"), encoding="utf-8"))
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(),
            "source": "Texas Water Development Board, Groundwater Database (the GWDB tables build_gwdb.py writes)",
            "gwdb": {k: gm.get(k) for k in ("retrieved", "zip_sha256", "source_url") if gm.get(k)},
            "parameters": {"chloride": "USGS 00940 (total) or 00941 (dissolved), mg/L",
                           "tds": "USGS 70301 (sum of constituents) or 70300 (residue at 180 C), mg/L"},
            "layout": "per well and parameter: [first date, first mg/L, first less-than (1|0), latest date, latest mg/L, "
                      "latest less-than, sample dates, highest mg/L, its date, rising (1|0)]",
            "rule": f"two or more dates at least {MIN_YEARS:g} years apart; rising = latest >= {RISE_RATIO} x first and latest "
                    f"- first >= {RISE_MGL:.0f} mg/L, neither a less-than result",
            "is_not": "a cause: a rise can come from oilfield brine, from pumping that draws in saltier water, from a failed "
                      "casing or from a first sample taken at another depth",
            "rows_read": rows, "counts": dict(sorted(counts.items()))}
    storeio.write_json(OUT, {"meta": meta, "wells": wells}, separators=(",", ":"))
    log(json.dumps(meta["counts"]))
    return meta


if __name__ == "__main__":
    build()
