#!/usr/bin/env python3
"""US Drought Monitor, by Texas county, the latest weeks → data/water/drought.json.

What. The Drought Monitor (NDMC, USDA, NOAA) publishes one map a week; its
county statistics service gives, for every Texas county in one call, the
share of the county's area in each category on that map — D0 abnormally
dry through D4 exceptional drought — in two forms: cumulative (the share
at D1 or worse, D2 or worse, …; statisticsType=1) and categorical (the
share in exactly D1, exactly D2, …; statisticsType=2). This builder keeps
the latest map and the twelve weekly maps before it, per county FIPS, so
the site line can say this week's category and whether it deepened or
eased over the quarter.

What it is not. A county-scale weekly map is not a measurement at any
parcel and says nothing about a well, a right or a reservoir; the line
presents it as the county's drought status on the map's date.

Source (read 2026-09-15):
  https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent?aoi=TX&startdate=M/D/YYYY&enddate=M/D/YYYY&statisticsType=1|2

Usage:
  python3 platform/bulk/build_drought.py [--no-download] [--weeks N]
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402

VERSION = "drought-1"
UA = "Mozilla/5.0 (ACRE AI; drought status)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "drought.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "usdm")
API = ("https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent"
       "?aoi=TX&startdate={start}&enddate={end}&statisticsType={kind}")
WEEKS = 13                    # the latest map and the twelve before it
LEVELS = ("D0", "D1", "D2", "D3", "D4")
NAMES = {"D0": "abnormally dry", "D1": "moderate drought", "D2": "severe drought", "D3": "extreme drought", "D4": "exceptional drought"}


def _get(url: str) -> str:
    """The body under the network rule (netrule.get): a refused connection is tried again, a 403 never."""
    return netrule.get(url, "the Drought Monitor's county statistics", headers={"User-Agent": UA},
                       timeout=120).decode("utf-8", "replace")


def _us(d: _dt.date) -> str:
    return f"{d.month}/{d.day}/{d.year}"


def fetch(kind: int, start: _dt.date, end: _dt.date, raw_dir: str, do_download: bool) -> str:
    path = os.path.join(raw_dir, f"tx_{kind}_{start.isoformat()}_{end.isoformat()}.csv")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    if not do_download:
        return ""
    text = _get(API.format(start=_us(start), end=_us(end), kind=kind))
    os.makedirs(raw_dir, exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)
    return text


def parse(text: str) -> list[dict]:
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        try:
            rows.append({"fips": r["FIPS"], "county": r["County"].replace(" County", "").strip(), "map": r["MapDate"],
                         "valid_start": r["ValidStart"], "valid_end": r["ValidEnd"],
                         **{k: float(r[k]) for k in ("None",) + LEVELS}})
        except (KeyError, ValueError):
            continue
    return rows


def worst_level(cum: dict) -> str | None:
    """The deepest category covering at least half the county, from the
    cumulative shares; None when D0 covers less than half."""
    for lv in reversed(LEVELS):
        if cum.get(lv, 0.0) >= 50.0:
            return lv
    return None


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True, weeks: int = WEEKS, today: _dt.date | None = None) -> dict:
    today = today or _dt.date.today()
    start = today - _dt.timedelta(days=7 * weeks + 6)
    cum = parse(fetch(1, start, today, raw_dir, do_download))
    cat = parse(fetch(2, start, today, raw_dir, do_download))
    by: dict[str, dict] = {}
    for r in cum:
        e = by.setdefault(r["fips"], {"county": r["county"], "weeks": {}})
        e["weeks"].setdefault(r["map"], {"valid_start": r["valid_start"], "valid_end": r["valid_end"]})["cumulative"] = {k: r[k] for k in LEVELS}
    for r in cat:
        e = by.setdefault(r["fips"], {"county": r["county"], "weeks": {}})
        e["weeks"].setdefault(r["map"], {"valid_start": r["valid_start"], "valid_end": r["valid_end"]})["categorical"] = {k: r[k] for k in ("None",) + LEVELS}
    maps = sorted({m for e in by.values() for m in e["weeks"]})
    for e in by.values():
        ordered = sorted(e["weeks"])
        e["latest"] = ordered[-1] if ordered else None
        e["worst_latest"] = worst_level(e["weeks"][ordered[-1]].get("cumulative", {})) if ordered else None
        e["worst_earliest"] = worst_level(e["weeks"][ordered[0]].get("cumulative", {})) if ordered else None
        e["weeks"] = {m: e["weeks"][m] for m in ordered}
    doc = {"meta": {"version": VERSION, "retrieved": today.isoformat(), "source": API.replace("{start}", "M/D/YYYY").replace("{end}", "M/D/YYYY").replace("{kind}", "1|2"),
                    "counties": len(by), "maps": maps, "latest_map": maps[-1] if maps else None,
                    "levels": NAMES, "rule": "worst_* is the deepest category covering at least half the county's area on that week's map"},
           "counties": by}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return doc["meta"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--weeks", type=int, default=WEEKS)
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, weeks=a.weeks)
    print(f"{m['counties']} counties, {len(m['maps'])} weekly maps, latest {m['latest_map']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
