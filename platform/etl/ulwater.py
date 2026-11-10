"""University Lands' published charges for water on its land, beside the nearest of its sections — the `ul_water` site
line of the oilfield lens's supply part, at render time.

    rates     data/water/university_lands_water.json (build_university_lands.py): the water charges of University Lands'
              Rate and Damage Schedule, each with its section and its words, and the day the schedule took effect
    sections  data/overlays/university_lands.geojson: University Lands' sections, each with its block, section and county

The line speaks where a University Lands section holds the centroid or lies within 25 mi of it: which section, how far,
how many of its sections lie within 25 mi, and what the schedule charges — a fee a barrel for water produced from its
land for oil and gas well development, with what that comes to an acre-foot and per 1,000 gallons; its minimums for
water piped onto or off its land; and its charge for a disposal well on a University lease. Distances are to the nearest
point of a section's outline, found on a plane about the centroid and measured on the GRS80 ellipsoid (pointgrid).
The 25 mi is a reach chosen here, not a market area: University Lands' land lies in blocks across West Texas, and the
reach keeps the line to parcels among or beside them.

WHAT IT IS NOT. University Lands' charges for its own land: not a market price, not what water from a parcel near it
would fetch, and not what any other owner charges. Silent beyond 25 mi of every section, or before the stores are built.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import landoverlay                                                         # noqa: E402
import pointgrid                                                           # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

PATH = os.path.join(ROOT, "data", "water", "university_lands_water.json")
LAYER = "university_lands"
REACH_MI = 25
GAL_PER_ACRE_FOOT = 325_851.4
GAL_PER_BBL = 42
M_PER_DEG = 111_320.0
IS_NOT = "University Lands' charges for its own land: not a market price, and not what any other owner charges"
IS_NOT_NEAR = ("University Lands' charges for its own land: not a market price, not what water from this parcel would "
               "fetch, and not what any other owner charges")


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """The rates store, or {} without it."""
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()
    _ov.cache_clear()


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def meta() -> dict:
    return _load().get("meta") or {}


def _rings(geom: dict):
    if geom["type"] == "Polygon":
        yield from geom["coordinates"]
    elif geom["type"] == "MultiPolygon":
        for poly in geom["coordinates"]:
            yield from poly


def _nearest_point(lat: float, lon: float, geom: dict) -> tuple[float, float]:
    """(lat, lon) of the point on the outline nearest the point, found on a plane about it."""
    kx, ky = M_PER_DEG * math.cos(math.radians(lat)), M_PER_DEG
    best, at = math.inf, (lat, lon)
    for ring in _rings(geom):
        for a, b in zip(ring, ring[1:]):
            ax, ay = (a[0] - lon) * kx, (a[1] - lat) * ky
            dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
            ll = dx * dx + dy * dy
            t = 0.0 if ll == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / ll))
            d = math.hypot(ax + t * dx, ay + t * dy)
            if d < best:
                best, at = d, (a[1] + t * (b[1] - a[1]), a[0] + t * (b[0] - a[0]))
    return at


def near(lat, lon) -> dict | None:
    """{"inside": section props or None, "nearest": section props + distance_m, "within": sections within 25 mi (a section
    drawn in parts counted once)} — or None without the layer, a point, or a section within 25 mi."""
    if not has_layer() or lat is None or lon is None:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    reach = REACH_MI * MILE_M
    dlat = (reach + 500) / M_PER_DEG
    dlon = (reach + 500) / (M_PER_DEG * max(0.2, math.cos(math.radians(la))))
    inside, hits = None, {}
    for f in _ov().near(la, lo, LAYER, dlat, dlon):
        g, p = f["geometry"], dict(f.get("properties") or {})
        key = (p.get("BLOCK"), p.get("SECTION"), p.get("COUNTY"))
        if landoverlay._in_geom(lo, la, g):
            d = 0.0
            inside = inside or p
        else:
            plat, plon = _nearest_point(la, lo, g)
            d = pointgrid.distance_m(la, lo, plat, plon)
        if d <= reach and (key not in hits or d < hits[key]["distance_m"]):
            hits[key] = dict(p, distance_m=d)
    if not hits:
        return None
    nearest = min(hits.values(), key=lambda h: (h["distance_m"], str(h.get("BLOCK")), str(h.get("SECTION"))))
    return {"inside": inside, "nearest": nearest, "within": len(hits)}


def _name(p: dict) -> str:
    parts = [f"Block {p['BLOCK']}" if p.get("BLOCK") else None, f"Section {p['SECTION']}" if p.get("SECTION") else None]
    s = ", ".join(x for x in parts if x) or "a section"
    return s + (f", in {p['COUNTY']} County" if p.get("COUNTY") else "")


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _usd(x: float) -> str:
    return f"${x:,.2f}" if x < 100 else f"${x:,.0f}"


def _date(iso: str) -> str:
    import datetime as _dt
    d = _dt.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def charges(rates: dict, effective: str | None = None) -> str:
    """What the schedule charges for water, as the line gives it."""
    s = rates["water_for_oil_gas"]["usd_per_bbl"]
    pi, dp = rates["pipeline_import_export"], rates["disposal"]
    per_af = s * GAL_PER_ACRE_FOOT / GAL_PER_BBL
    per_kgal = s * 1000 / GAL_PER_BBL
    ul, other = dp["usd_per_bbl_ul_water"], dp["usd_per_bbl_other_water"]
    injected = (f"{_usd(ul)} a barrel injected" if ul == other
                else f"{_usd(ul)} a barrel of water from University leases and {_usd(other)} of other water injected")
    return (f"University Lands' Rate and Damage Schedule, effective {_date(effective or rates['effective'])}, charges "
            f"{_usd(s)} a barrel for water produced from its land for oil or gas well development — drilling and "
            f"completions, construction and road maintenance — about {_usd(round(per_af))} an acre-foot, or "
            f"{_usd(per_kgal)} per 1,000 gallons; for water from an aquifer piped onto or off its land, a negotiated fee of "
            f"at least {_usd(pi['fresh_min_usd'])}, and for produced, blended or recycled water piped off it, at least "
            f"{_usd(pi['produced_min_usd_per_bbl'])} a barrel, on a pipeline term of {pi['max_term_years']} years at most; "
            f"and for a disposal well on a University lease, a negotiated charge of at least {_usd(dp['prepaid_min_usd'])} "
            f"prepaid for a {dp['term_years']}-year term plus {injected}, or {_usd(dp['or_usd_per_month'])} a month if that "
            f"is more")


def clause(lat, lon) -> str | None:
    d = _load()
    if not d.get("rates"):
        return None
    w = near(lat, lon)
    if w is None:
        return None
    n = w["within"]
    if w["inside"]:
        p = w["inside"]
        more = n - 1
        where = (f"The centroid lies in University Lands' {_name(p)}, land of the Permanent University Fund"
                 + (f", with {more} more of its sections within {REACH_MI} mi" if more else ""))
        tail = IS_NOT
    else:
        p = w["nearest"]
        where = (f"University Lands' nearest section, {_name(p)}, lies {_dist(p['distance_m'])} from the centroid"
                 + (f", one of {n} within {REACH_MI} mi" if n > 1 else f", the only one within {REACH_MI} mi"))
        tail = IS_NOT_NEAR
    return f"{where}; {charges(d['rates'], d.get('meta', {}).get('published'))} — {tail}"
