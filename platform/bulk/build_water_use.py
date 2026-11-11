#!/usr/bin/env python3
"""TWDB's historical water use estimates by county and category, with the
adopted regional-plan demand projections beside them
→ data/water/water_use.json.

What. TWDB's planning-data dashboard publishes one workbook
(HistoricalUseAndProjections.xlsx, sheet "wateruse") with a row per year,
planning region, county and use category: the Water Use Survey estimate
of water used (source "WUS", 2000 onward, annual) and the demand the
adopted regional water plans project (source "2026_RWP_Adopted", decades
2030–2080). Counties split across planning regions appear once per
region; this builder sums the splits to county totals per year and
category (municipal, manufacturing, mining, steam-electric, irrigation,
livestock) and keeps history and projections apart, in acre-feet per
year as TWDB publishes them.

What it is not. A water use estimate is TWDB's figure for what a
category used in the county that year — survey responses and TWDB's
estimates for non-respondents together, not a permit, not a supply, not
this parcel's; a projection is planning demand, not a forecast of
availability. The site line (wateruse.py) says so.

Source (read 2026-09-16):
  https://www.twdb.texas.gov/waterplanning/data/dashboard/Sources/HistoricalUseAndProjections.xlsx   (README: data last updated 2026-09-01)
  https://www.twdb.texas.gov/waterplanning/data/dashboard/index.asp
  https://www.twdb.texas.gov/waterplanning/waterusesurvey/index.asp

Usage:
  python3 platform/bulk/build_water_use.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402

VERSION = "water-use-1"
UA = "Mozilla/5.0 (ACRE AI; water use)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "water_use.json")
RAW_PATH = os.path.join(ROOT, "data", "water", "raw", "twdb_dashboard", "HistoricalUseAndProjections.xlsx")
URL = "https://www.twdb.texas.gov/waterplanning/data/dashboard/Sources/HistoricalUseAndProjections.xlsx"
CATEGORIES = ("Municipal", "Manufacturing", "Mining", "Steam-Electric", "Irrigation", "Livestock")
HISTORY_SOURCE = "WUS"


def fetch(raw_path: str = RAW_PATH, do_download: bool = True) -> str:
    if do_download:
        try:
            data = netrule.get(URL, "TWDB's water-use workbook", headers={"User-Agent": UA}, timeout=300)
            if not data.startswith(b"PK"):
                raise ValueError("not a workbook")
            os.makedirs(os.path.dirname(raw_path), exist_ok=True)
            with open(raw_path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(raw_path + ".part", raw_path)
        except (OSError, ValueError, RuntimeError) as exc:     # RuntimeError: the network rule's refusal, or its last retry
            # Never the copy on disk instead: it would be rebuilt under today's date (round 5, step 42).
            raise SystemExit(f"TWDB's workbook did not download ({exc}); the store on disk is kept. "
                             "Build from the copy on disk with --no-download.")
    return raw_path


def _updated(wb) -> str | None:
    if "README" not in wb.sheetnames:
        return None
    for row in wb["README"].iter_rows(values_only=True):
        for v in row:
            m = re.search(r"last updated on:\s*([A-Za-z]+ \d{1,2}, \d{4})", str(v or ""))
            if m:
                try:
                    return _dt.datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
                except ValueError:
                    return m.group(1)
    return None


COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


def _key(name) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


_CANON: dict[str, str] = {}


def canonical(name) -> str | None:
    """The county's spelling in data/boundaries/tx_counties.geojson ('DeWitt', 'El Paso'); the workbook's out-of-state rows
    ('County Name - Oklahoma') and anything not a Texas county → None."""
    if not _CANON and os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                _CANON[_key(f["properties"]["name"])] = f["properties"]["name"]
    k = _key(name)
    if not k:
        return None
    if _CANON:
        return _CANON.get(k)
    return str(name).strip().title() if not str(name).lower().startswith("county name") else None


def aggregate(rows) -> tuple[dict, dict]:
    """{county: {"history": {year: {cat: af}}, "projections": {year: {cat: af}}, "regions": [..]}} from (yr, region, county, category, demand, source) rows,
    plus counts of rows read and dropped."""
    out: dict[str, dict] = {}
    n = {"read": 0, "dropped": 0, "sources": {}}
    for yr, region, county, cat, demand, source in rows:
        n["read"] += 1
        try:
            year = int(float(yr)); af = float(demand)
        except (TypeError, ValueError):
            n["dropped"] += 1
            continue
        cty = canonical(county)
        cat = str(cat or "").strip()
        src = str(source or "").strip()
        if not cty or cat not in CATEGORIES:
            n["dropped"] += 1
            continue
        n["sources"][src] = n["sources"].get(src, 0) + 1
        e = out.setdefault(cty, {"history": {}, "projections": {}, "regions": set()})
        bucket = e["history"] if src == HISTORY_SOURCE else e["projections"]
        y = bucket.setdefault(str(year), {})
        y[cat] = round(y.get(cat, 0.0) + af)
        if region:
            e["regions"].add(str(region).strip())
    for e in out.values():
        e["regions"] = sorted(e["regions"])
        for bucket in (e["history"], e["projections"]):
            for y in bucket.values():
                y["total"] = sum(v for k, v in y.items() if k != "total")
    return dict(sorted(out.items())), n


def build(out_path: str = OUT_PATH, raw_path: str = RAW_PATH, do_download: bool = True) -> dict:
    import openpyxl
    fetch(raw_path, do_download)
    wb = openpyxl.load_workbook(raw_path, read_only=True)
    ws = wb["wateruse"]
    rows = ws.iter_rows(values_only=True)
    hdr = [str(h or "").strip() for h in next(rows)]
    want = ["Yr", "RegionLetter", "CountyName", "Category", "Demands", "Data Source"]
    idx = [hdr.index(w) for w in want]
    counties, n = aggregate(tuple(r[i] for i in idx) for r in rows if r and r[0] is not None)
    hist_years = sorted({y for c in counties.values() for y in c["history"]})
    proj_years = sorted({y for c in counties.values() for y in c["projections"]})
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "source_url": URL, "twdb_updated": _updated(wb), "counties": len(counties),
            "history_years": [hist_years[0], hist_years[-1]] if hist_years else None, "projection_years": proj_years, "categories": list(CATEGORIES),
            "rows": n, "units": "acre-feet per year",
            "sources": {"WUS": "TWDB Water Use Survey estimates (survey responses and TWDB's estimates for non-respondents), historical",
                        "2026_RWP_Adopted": "demand projections adopted in the 2026 regional water plans"},
            "note": ("county totals per year and category, region splits summed; history (WUS) and projections (2026_RWP_Adopted) kept apart. An estimate is what a "
                     "category used in the county that year as TWDB estimates it; a projection is planning demand. Never a permit, a supply, or this parcel's use. "
                     "Read at render time by the water_use line through wateruse.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "counties": counties}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['counties']} counties, history {m['history_years']}, projections {m['projection_years']}, rows {m['rows']}, TWDB updated {m['twdb_updated']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
