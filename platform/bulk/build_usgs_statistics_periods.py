"""USGS's statistics period for each Texas gauge and spring → data/water/usgs_statistics_periods.json.

What. The legacy statistics service computes a site's statistics over USGS's statistics period, not always its whole
record: at a regulated river it starts once the dam closed (water year 1965 at the Canadian near Canadian, below Lake
Meredith; 1992 at the South Sulphur below Cooper Lake; 1960 on the Red at Arthur City). The Water Data Statistics API that
replaces the service (round 6, step 52) computes over a site's whole approved record and publishes no period. So the
period each site's statistics used is kept here, as the service published it, for the builders that move: build_gauges.py
counts a gauge's annual means from the period's first water year.

Source: data/water/flow_stats.json as built on 2026-09-16 from the statistics service (build_flow_stats.py): per site the
first and last water year of its day-of-year statistics, the series they were computed on and the years typically behind
a day. Built once, while the service still answers; rebuilt only from a flow_stats.json the service built. Round 7, step
63 added the gauges the flow statistics lacked (five gauges new to the flow set in round 6) from gauge_conditions.json.gz
as built on 2026-10-31, the last build on the service's tables: each table's first and last year and its series.

    python3 platform/bulk/build_usgs_statistics_periods.py [--flow-stats PATH] [--conditions PATH]

Since step 63 neither live store is built on the service, so both are given as the copies that were: --flow-stats
platform/etl/frozen/flow_stats.json, and --conditions the conditions store at bcd729b9 (git show
bcd729b9:data/water/gauge_conditions.json.gz). Each is refused unless the service built it.

A period is USGS's choice of the years its statistics stand on — not a finding about regulation here, and not water
available to any parcel.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FLOW_STATS = os.path.join(ROOT, "data", "water", "flow_stats.json")
OUT = os.path.join(ROOT, "data", "water", "usgs_statistics_periods.json")
VERSION = "usgs-statistics-periods-1"


def build(src: str = FLOW_STATS, out_path: str = OUT, conditions: str | None = None) -> dict:
    with open(src, encoding="utf-8") as fh:
        fs = json.load(fh)
    if "waterservices.usgs.gov" not in str((fs.get("meta") or {}).get("source_url") or ""):
        raise SystemExit(f"{src} was not built from the statistics service; its periods are not USGS's statistics periods")
    sites = {no: {"from_wy": s["from"], "to_wy": s["to"], "series": s.get("series_kept"), "years_typical": s.get("years_typical"), "kind": s.get("kind")}
             for no, s in sorted((fs.get("sites") or {}).items()) if s.get("from")}
    added, gm = [], {}
    if conditions:
        with gzip.open(conditions, "rt", encoding="utf-8") as fh:
            gc = json.load(fh)
        gm = gc.get("meta") or {}
        if not str(gm.get("percentiles") or "").startswith("read from the statistics service"):
            raise SystemExit(f"{conditions}: its percentiles were not read from the statistics service; its periods are not USGS's statistics periods")
        for g in gc.get("sites") or []:
            ps = g.get("percentile_series") or {}
            if g["no"] not in sites and ps.get("begin"):
                sites[g["no"]] = {"from_wy": ps["begin"], "to_wy": ps.get("end"), "series": ps.get("series_kept"), "years_typical": None, "kind": "stream"}
                added.append(g["no"])
        sites = dict(sorted(sites.items()))
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "read_from": os.path.relpath(src, ROOT), "service_read": (fs.get("meta") or {}).get("built"),
            "source": "USGS statistics service (waterservices.usgs.gov/nwis/stat, statReportType=daily), as build_flow_stats.py read it: each site's first and last water year of day-of-year statistics",
            "sites": len(sites),
            **({"added_from_conditions": {"read_from": f"data/water/gauge_conditions.json.gz as built {gm.get('built')}",
                                         "service_read": gm.get("percentiles_read"), "sites": added,
                                         "what": "each table's first and last water year and its series, for the gauges flow_stats.json lacked"}} if conditions else {}),
            "why": "the Water Data Statistics API publishes no statistics period and computes over the whole approved record; the service's period starts after regulation at regulated rivers",
            "is_not": "USGS's choice of the years its statistics stand on — not a finding about regulation at any parcel, and not water available to one"}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "sites": sites}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--flow-stats", default=FLOW_STATS, help="a flow_stats.json the statistics service built")
    ap.add_argument("--conditions", help="a gauge_conditions.json.gz whose percentiles the service gave, for the gauges the flow statistics lack")
    a = ap.parse_args()
    m = build(a.flow_stats, OUT, a.conditions)
    print(f"→ {OUT}: {m['sites']} sites' statistics periods, as the statistics service gave them on {m['service_read']}"
          + (f" and, for {len(m['added_from_conditions']['sites'])} more, {m['added_from_conditions']['service_read']}" if a.conditions else ""))
    sys.exit(0)
