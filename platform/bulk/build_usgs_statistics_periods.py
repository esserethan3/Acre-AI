"""USGS's statistics period for each Texas gauge and spring → data/water/usgs_statistics_periods.json.

What. The legacy statistics service computes a site's statistics over USGS's statistics period, not always its whole
record: at a regulated river it starts once the dam closed (water year 1965 at the Canadian near Canadian, below Lake
Meredith; 1992 at the South Sulphur below Cooper Lake; 1960 on the Red at Arthur City). The Water Data Statistics API that
replaces the service (round 6, step 52) computes over a site's whole approved record and publishes no period. So the
period each site's statistics used is kept here, as the service published it, for the builders that move: build_gauges.py
counts a gauge's annual means from the period's first water year.

Source: data/water/flow_stats.json as built on 2026-09-16 from the statistics service (build_flow_stats.py): per site the
first and last water year of its day-of-year statistics, the series they were computed on and the years typically behind
a day. Built once, while the service still answers; rebuilt only from a flow_stats.json the service built.

    python3 platform/bulk/build_usgs_statistics_periods.py

A period is USGS's choice of the years its statistics stand on — not a finding about regulation here, and not water
available to any parcel.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FLOW_STATS = os.path.join(ROOT, "data", "water", "flow_stats.json")
OUT = os.path.join(ROOT, "data", "water", "usgs_statistics_periods.json")
VERSION = "usgs-statistics-periods-1"


def build(src: str = FLOW_STATS, out_path: str = OUT) -> dict:
    with open(src, encoding="utf-8") as fh:
        fs = json.load(fh)
    if "waterservices.usgs.gov" not in str((fs.get("meta") or {}).get("source_url") or ""):
        raise SystemExit(f"{src} was not built from the statistics service; its periods are not USGS's statistics periods")
    sites = {no: {"from_wy": s["from"], "to_wy": s["to"], "series": s.get("series_kept"), "years_typical": s.get("years_typical"), "kind": s.get("kind")}
             for no, s in sorted((fs.get("sites") or {}).items()) if s.get("from")}
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "read_from": os.path.relpath(src, ROOT), "service_read": (fs.get("meta") or {}).get("built"),
            "source": "USGS statistics service (waterservices.usgs.gov/nwis/stat, statReportType=daily), as build_flow_stats.py read it: each site's first and last water year of day-of-year statistics",
            "sites": len(sites), "why": "the Water Data Statistics API publishes no statistics period and computes over the whole approved record; the service's period starts after regulation at regulated rivers",
            "is_not": "USGS's choice of the years its statistics stand on — not a finding about regulation at any parcel, and not water available to one"}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "sites": sites}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


if __name__ == "__main__":
    m = build()
    print(f"→ {OUT}: {m['sites']} sites' statistics periods, as the statistics service gave them on {m['service_read']}")
    sys.exit(0)
