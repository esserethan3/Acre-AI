"""The nearest well in a district's own groundwater-quality monitoring
network, and what the District's last sample there found — from
data/water/district_water_quality.json (build_district_water_quality.py),
read at render time from a centroid on the USGS groundwater line.

Panhandle GCD samples 305 wells on a two-year cycle for nitrate, fluoride,
chloride, iron, sulfate and total dissolved solids and publishes the rounds
on its Public Map service. Where a parcel sits within 10 km of one, the line
names the well by state well number, its aquifer and distance, the latest
round's six values, the District's own quality word for the current round,
and the county × aquifer median over the District's wells.

The layer states no unit; mg/L is implied and the line says so. A printed 0
may be a non-detect and is shown as printed. One sample per well per round —
not the water under this parcel, not a drinking-water finding (no standard
is applied here), never a supply.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_water_quality.json")
RADIUS_KM = 10.0
ORDER = (("tds_mg_l", "TDS"), ("chloride_mg_l", "chloride"), ("sulfate_mg_l", "sulfate"), ("nitrate_mg_l", "nitrate"), ("fluoride_mg_l", "fluoride"), ("iron_mg_l", "iron"))


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _km(lat1, lon1, lat2, lon2) -> float:
    p = math.pi / 180.0
    a = 0.5 - math.cos((lat2 - lat1) * p) / 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2
    return 12742.0 * math.asin(math.sqrt(a))


def nearest(lat, lon, radius_km: float = RADIUS_KM) -> dict | None:
    """The nearest well with at least one sampled round within the radius."""
    d = _load()
    if not d or lat is None or lon is None:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    best = None
    for w in d.get("wells") or []:
        if w.get("lat") is None or w.get("lon") is None or abs(w["lat"] - lat) > 0.12 or abs(w["lon"] - lon) > 0.12 or not w.get("rounds"):
            continue
        km = _km(lat, lon, w["lat"], w["lon"])
        if km <= radius_km and (best is None or km < best[0]):
            best = (km, w)
    if not best:
        return None
    km, w = best
    latest = sorted(w["rounds"])[-1]
    return {"km": round(km, 2), "well": w, "round": latest, "values": w["rounds"][latest], "rounds": len(w["rounds"])}


def rollup(district: str, scope: str, name: str) -> dict | None:
    for r in _load().get("rollups") or []:
        if r["district"] == district and r["scope"] == scope and r["name"] == name:
            return r
    return None


def _v(x: float) -> str:
    return f"{x:,.0f}" if x >= 10 else f"{x:g}"


def clause(lat, lon) -> str:
    n = nearest(lat, lon)
    if not n:
        return ""
    w, vals = n["well"], n["values"]
    dist = w["district"]
    short = "Panhandle GCD" if dist.startswith("Panhandle") else dist
    mi = n["km"] * 0.621371
    found = ", ".join(f"{name} {_v(vals[k])}" for k, name in ORDER if vals.get(k) is not None)
    out = (f"; {short}'s own water-quality monitoring well {w.get('state_well_number') or '(unnumbered)'}"
           f"{' (' + w['aquifer'] + ')' if w.get('aquifer') else ''}, {mi:.1f} mi away, sampled by the District in its {n['round'].replace('-', '–')} round: "
           f"{found} mg/L (the unit the layer implies and does not state; a printed 0 may be a non-detect)")
    g = w.get("gwqi_2025_2026")
    if g:
        out += f"; the District's own quality word for that well in 2025–2026 is '{g}'"
    r = rollup(dist, "county", w.get("county")) if w.get("county") else None
    if r and r["wells_sampled_2025_2026"] >= 3 and r.get("median_tds_mg_l_2025_2026") is not None:
        out += (f"; across the {r['wells_sampled_2025_2026']} of the District's {r['wells']} {r['name']} County wells sampled in 2025–2026 the median TDS is "
                f"{r['median_tds_mg_l_2025_2026']:,.0f} mg/L, {r['wells_tds_over_1000_2025_2026']} above 1,000")
        if r.get("median_nitrate_mg_l_2025_2026") is not None:
            out += f", median nitrate {r['median_nitrate_mg_l_2025_2026']:g} mg/L, {r['wells_nitrate_over_10_2025_2026']} above 10"
    out += (f" (district network read {meta().get('retrieved')}). One sample per well per two-year round at the District's well — "
            "not the water under this parcel, not a drinking-water finding, and never a supply")
    return out
