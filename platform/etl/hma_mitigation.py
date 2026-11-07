"""The flood work FEMA's Hazard Mitigation Assistance has funded in a county, read at render time from
data/water/hma_mitigation.json (build_hma_mitigation.py), for the flood plan line.

FEMA's mitigation grants (the Hazard Mitigation Grant Program after a disaster, Flood Mitigation Assistance,
Pre-Disaster Mitigation, BRIC and the programs before them) go to a city, county, district or state agency that applies
on owners' behalf. The clause counts what FEMA funded that names the county: buyouts, whose land stays open space for
good (44 CFR 80.19), elevations, floodproofing and flood control projects. A subapplication naming several counties
counts in each. It is the county's record of grants, never a finding about the parcel.
"""
from __future__ import annotations

import functools
import json
import os
import re

from flood_plan import money

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "hma_mitigation.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
LABELS = (("acquisition", "buyout", "buyouts"), ("elevation", "elevation", "elevations"),
          ("floodproofing", "floodproofing project", "floodproofing projects"),
          ("flood_control", "flood control project", "flood control projects"))


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, county key -> {activity: {funded, completed, building_locations, obligated, first_fy, last_fy}}); empty
    without the file."""
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    cols = d.get("columns") or []
    return d.get("meta") or {}, {county_key(names[f]): {a: dict(zip(cols, row)) for a, row in (v or {}).items()}
                                 for f, v in (d.get("counties") or {}).items() if f in names}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def county(name) -> dict:
    return _load()[1].get(county_key(name)) or {} if name else {}


def clause(county_name) -> str:
    """'FEMA's Hazard Mitigation Assistance (OpenFEMA's subapplications, as of …) has funded, naming Y County since FY…,
    N buyouts (B building locations, C completed), … and … — …', or '' where it funded none, without the store or a
    county."""
    m = meta()
    c = county(county_name) if m else {}
    if not any((c.get(k) or {}).get("funded") for k, _one, _many in LABELS):
        return ""
    cty = re.sub(r"\s+county$", "", str(county_name).strip(), flags=re.I)
    bits = []
    for key, one, many in LABELS:
        a = c.get(key) or {}
        n = int(a.get("funded") or 0)
        if not n:
            continue
        b, done = int(a.get("building_locations") or 0), int(a.get("completed") or 0)
        inner = [f"{b:,} building location{'s' if b != 1 else ''}"] if b and key in ("acquisition", "elevation") else []
        if key == "acquisition":
            inner.append(f"{done:,} completed" if done != n else ("completed" if n == 1 else "all completed"))
        bits.append(f"{n:,} {one if n == 1 else many}" + (f" ({', '.join(inner)})" if inner else ""))
    listed = ", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else bits[0]
    years = [a.get("first_fy") for a in c.values() if a.get("funded") and a.get("first_fy")]
    since = f" since FY{min(years)}" if years else ""
    fed = sum(float(a.get("obligated") or 0) for a in c.values() if a.get("funded"))
    dollars = f", {money(fed)} federal obligated" if fed else ""
    buyout = ("; a bought-out property's land stays open space for good (44 CFR 80.19)"
              if (c.get("acquisition") or {}).get("funded") else "")
    return (f"FEMA's Hazard Mitigation Assistance (OpenFEMA's subapplications, as of {m.get('source_as_of') or 'undated'}) "
            f"has funded, naming {cty} County{since}, {listed}{dollars} — grants a city, county or district applied for "
            f"across FEMA's mitigation programs, counted where they name the county (one naming several counts in each), "
            f"never a finding about the parcel{buyout}")
