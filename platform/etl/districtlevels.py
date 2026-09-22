"""The nearest observation well in a district's own water-level network, and
how its water table has moved — from data/water/district_water_levels.json
(build_district_water_levels.py), read at render time from a centroid.

Two districts publish their networks through public services: High Plains
UWCD (1,309 wells, winter readings 2016–2026) and South Plains UWCD (139
wells, 2014–2025). Where a parcel sits within 10 km of one of their wells the
line says which well, how far, what it read first and last, and the county ×
aquifer median over the District's own wells — so a parcel on the Ogallala
in Hale County can be told the water table there fell N feet over the
District's span, at a named public well, measured, not modelled.

A reading is one measured depth on one winter day; a change at a well is not
a change at the parcel; and nothing here is a yield, a pumping figure or a
permit.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_water_levels.json")
RADIUS_KM = 10.0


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
    """The nearest well with at least two readings within the radius."""
    d = _load()
    if not d or lat is None or lon is None:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    best = None
    for w in d.get("wells") or []:
        if w.get("lat") is None or w.get("lon") is None or abs(w["lat"] - lat) > 0.12 or abs(w["lon"] - lon) > 0.12:
            continue
        s = [x for x in w.get("series") or [] if x.get("depth_to_water_ft") is not None]
        if len(s) < 2:
            continue
        km = _km(lat, lon, w["lat"], w["lon"])
        if km <= radius_km and (best is None or km < best[0]):
            best = (km, w, s)
    if not best:
        return None
    km, w, s = best
    return {"km": round(km, 2), "well": w, "first": s[0], "last": s[-1], "readings": len(s)}


def rollup(district: str, county, aquifer) -> dict | None:
    def _k(x):
        return "".join(ch for ch in str(x or "").lower() if ch.isalpha())
    for r in _load().get("rollup") or []:
        if r["district"] == district and _k(r.get("county")) == _k(county) and _k(r["aquifer"]) == _k(str(aquifer or "").split(" (")[0]):
            return r
    return None


def clause(lat, lon) -> str:
    n = nearest(lat, lon)
    if not n:
        return ""
    w, f, l = n["well"], n["first"], n["last"]
    dist = w["district"]
    short = ("High Plains UWCD" if dist.startswith("High Plains") else "South Plains UWCD" if dist.startswith("South Plains")
             else "Middle Pecos GCD" if dist.startswith("Middle Pecos") else "Panhandle GCD" if dist.startswith("Panhandle")
             else "Mid-East Texas GCD" if dist.startswith("Mid-East") else "Hickory UWCD" if dist.startswith("Hickory")
             else "Headwaters GCD" if dist.startswith("Headwaters") else dist)
    change = l["depth_to_water_ft"] - f["depth_to_water_ft"]
    mi = n["km"] * 0.621371
    aq = (w.get("aquifer") or "").split(" (")[0]
    monthly = str(w.get("series_kind") or "").startswith("median of the District's monthly")  # Headwaters: a year row is the median of the sheet's monthly static levels
    telemetry = bool(f.get("readings")) and w.get("series_kind") != "field readings" and not monthly  # Middle Pecos: a year row is the median of near-daily telemetry
    field = bool(f.get("readings")) and w.get("series_kind") == "field readings"    # Mid-East Texas: dated field readings by driller, TWDB or the District
    if monthly:
        def _mo(x):
            n = x.get("readings") or 1
            return f"{x['depth_to_water_ft']:.1f} ft in {x['year']} ({'the median of ' + str(n) + ' monthly readings' if n > 1 else 'one reading, ' + str(x.get('first') or x['year'])}{', ' + x['method'] if x.get('source') else ''})"
        read = f"read depth to water {_mo(f)} and {_mo(l)}"
        span = "between those two years"
    elif telemetry:
        read = (f"a median depth to water of {f['depth_to_water_ft']:.1f} ft across {f['readings']} telemetered readings in {f['year']} "
                f"and {l['depth_to_water_ft']:.1f} ft across {l['readings']} in {l['year']}")
        span = f"between those two years' medians"
    elif field:
        read = (f"read depth to water {f['depth_to_water_ft']:.1f} ft in {f['year']} ({f.get('method') or 'method not stated'}) "
                f"and {l['depth_to_water_ft']:.1f} ft in {l['year']} ({l.get('method') or 'method not stated'})")
        span = f"over {sum(x.get('readings') or 1 for x in n['well']['series'])} dated readings"
    else:
        read = f"read depth to water {f['depth_to_water_ft']:.1f} ft in {f['year']} and {l['depth_to_water_ft']:.1f} ft in {l['year']}"
        span = f"over {n['readings']} {'winter ' if dist.startswith(('High Plains', 'South Plains')) else 'yearly '}readings"
    out = (f"; {short}'s own {'monthly-read monitor' if monthly else 'telemetered monitor' if telemetry else 'measured' if field else 'observation'} well {w.get('state_well_number') or '(unnumbered)'}"
           f"{' (' + aq + ')' if aq else ''}, {mi:.1f} mi away, {read} — the water table there "
           f"{'fell' if change > 0.5 else 'rose' if change < -0.5 else 'held'} {abs(change):.1f} ft {span}")
    if l.get("saturated_thickness_ft") is not None and f.get("saturated_thickness_ft") is not None:
        out += (f", saturated thickness {f['saturated_thickness_ft']:.0f} → {l['saturated_thickness_ft']:.0f} ft by the District's base-of-aquifer depth"
                f"{' of ' + format(w['base_of_aquifer_depth_ft'], '.0f') + ' ft' if w.get('base_of_aquifer_depth_ft') else ''}")
    if l.get("method") and not telemetry and not field and not monthly:
        out += f" ({l['method'].lower()}"
        if l.get("water_use"):
            out += f", a well the District files as {l['water_use'].lower()}"
        out += ")"
    r = rollup(dist, w.get("county"), aq) if w.get("county") else None
    if r and r["wells"] >= 3:
        out += (f"; across the District's {r['wells']} {(r['aquifer'] + ' ') if r['aquifer'] else 'monitor '}wells in {r['county']} County the median change {r['span']} "
                f"is {'+' if r['median_change_in_depth_to_water_ft'] > 0 else ''}{r['median_change_in_depth_to_water_ft']:.1f} ft of depth to water "
                f"({r['wells_deeper']} deeper, {r['wells_shallower']} shallower)")
    out += (f" (district network read {meta().get('retrieved')}). "
            + ("A year's median is the middle of that well's monthly static levels as the District's sheet prints them (depth from the sheet's surface elevation), not a measurement on a named day — " if monthly
               else "A year's median is the middle of that well's telemetered readings, not a measurement on a named day — " if telemetry
               else "A reading is one measured depth on one day at that well, most of them filed by the driller at completion — " if field
               else "A reading is one measured depth on one day at that well — ")
            + "not the water table under this parcel, not a yield and not a pumping figure")
    return out
