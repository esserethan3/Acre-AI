#!/usr/bin/env python3
"""
build_wind — every wind turbine in Texas from the U.S. Wind Turbine Database
(USGS / LBNL / AWEA), pulled once:

    python3 platform/bulk/build_wind.py

    data/facilities/wind_turbines.geojson   19,464 turbines (2026 release) as
                                            points: project name, year, project
                                            MW and turbine count, turbine kW,
                                            hub height

Public domain (USGS). A turbine is a fact about the neighbourhood — a lease
income precedent, a view, an interconnection that exists — not a lease offer.
"""
from __future__ import annotations
import json, os, ssl, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

USWTDB = ("https://eersc.usgs.gov/api/uswtdb/v1/turbines?t_state=eq.TX&limit=200000"
          "&select=case_id,p_name,p_year,p_cap,p_tnum,t_cap,t_hh,t_rd,xlong,ylat")
_CA = "/root/.ccr/ca-bundle.crt"


def pull() -> list:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    with urllib.request.urlopen(urllib.request.Request(USWTDB, headers={"User-Agent": "Mozilla/5.0"}),
                                timeout=300, context=ctx) as r:
        rows = json.loads(r.read())
    if not isinstance(rows, list) or not rows:
        raise SystemExit(f"USWTDB: no rows — {str(rows)[:120]}")
    return rows


def main() -> None:
    print("U.S. Wind Turbine Database, Texas → data/facilities/wind_turbines.geojson")
    feats = []
    for t in pull():
        x, y = t.get("xlong"), t.get("ylat")
        if x is None or y is None:
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(x, 6), round(y, 6)]},
                      "properties": {"KIND": "turbine", "NAME": (t.get("p_name") or "").strip() or None,
                                     "YEAR": t.get("p_year"), "PROJECT_MW": t.get("p_cap"), "PROJECT_TURBINES": t.get("p_tnum"),
                                     "TURBINE_KW": t.get("t_cap"), "HUB_M": t.get("t_hh"), "ROTOR_M": t.get("t_rd"),
                                     "CASE_ID": t.get("case_id")}})
    _write(os.path.join(FACILITIES, "wind_turbines.geojson"), feats, {
        "source": "U.S. Wind Turbine Database (USGS, LBNL, AWEA) — public domain", "api": USWTDB.split("?")[0],
        "state": "TX", "fields": {"NAME": "project name", "YEAR": "project's first operating year",
                                  "PROJECT_MW": "project capacity", "PROJECT_TURBINES": "turbines in the project",
                                  "TURBINE_KW": "this turbine", "HUB_M": "hub height, m"},
        "note": "a turbine is a fact about the neighbourhood, not a lease offer"})
    projects = {f["properties"]["NAME"] for f in feats if f["properties"]["NAME"]}
    print(f"  {len(projects):,} projects")


if __name__ == "__main__":
    main()
