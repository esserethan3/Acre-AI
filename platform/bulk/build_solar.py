#!/usr/bin/env python3
"""
build_solar — Texas's utility-scale solar projects from the U.S. Large-Scale
Solar Photovoltaic Database (USGS / LBNL), pulled once:

    python3 platform/bulk/build_solar.py

    data/facilities/solar_projects.geojson   187 projects (2026 release) as
                                             points at the array centroid: name,
                                             year, MW ac and dc, acres, battery

Public domain (USGS). A project nearby is an interconnection that exists and a
neighbour's lease — context for the solar engine, not a site's own resource.
"""
from __future__ import annotations
import json, os, ssl, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

USPVDB = ("https://eersc.usgs.gov/api/uspvdb/v1/projects?p_state=eq.TX&limit=10000"
          "&select=case_id,eia_id,p_name,p_year,p_cap_ac,p_cap_dc,p_area,p_battery,p_axis,xlong,ylat")
_CA = "/root/.ccr/ca-bundle.crt"


def main() -> None:
    print("U.S. Large-Scale Solar Photovoltaic Database, Texas → data/facilities/solar_projects.geojson")
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    with urllib.request.urlopen(urllib.request.Request(USPVDB, headers={"User-Agent": "Mozilla/5.0"}),
                                timeout=300, context=ctx) as r:
        rows = json.loads(r.read())
    if not isinstance(rows, list) or not rows:
        raise SystemExit(f"USPVDB: no rows — {str(rows)[:120]}")
    feats = []
    for p in rows:
        x, y = p.get("xlong"), p.get("ylat")
        if x is None or y is None:
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(x, 6), round(y, 6)]},
                      "properties": {"KIND": "solar", "NAME": (p.get("p_name") or "").strip() or None, "YEAR": p.get("p_year"),
                                     "MW_AC": p.get("p_cap_ac"), "MW_DC": p.get("p_cap_dc"),
                                     "ACRES": round(p["p_area"] / 4046.86, 1) if p.get("p_area") else None,
                                     "BATTERY": p.get("p_battery"), "AXIS": p.get("p_axis"), "EIA_ID": p.get("eia_id"),
                                     "CASE_ID": p.get("case_id")}})
    _write(os.path.join(FACILITIES, "solar_projects.geojson"), feats, {
        "source": "U.S. Large-Scale Solar Photovoltaic Database (USGS, LBNL) — public domain", "api": USPVDB.split("?")[0],
        "state": "TX", "fields": {"NAME": "project name", "YEAR": "first operating year", "MW_AC": "capacity, ac",
                                  "ACRES": "array footprint", "BATTERY": "co-located storage"},
        "note": "the array's centroid; a project nearby is an interconnection that exists, not this site's resource"})


if __name__ == "__main__":
    main()
