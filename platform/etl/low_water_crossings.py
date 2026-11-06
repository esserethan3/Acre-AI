"""The low water crossings the 2023 regional flood plans map near a parcel, read at render time from
data/water/low_water_crossings.json (build_low_water_crossings.py, from TWDB's State Flood Plan viewer) and
location.lat, location.lon.

Each is a point of a planning group's existing-condition flood exposure that the group marked a low water crossing: a
roadway stream crossing, a roadway segment or other, the annual chance of the flood the plans put it in (1 or 0.2
percent, or unknown), and the flood risk types the group recorded. The line counts those within 3 miles of the centroid
and names the nearest; with none inside 3 miles it names the nearest within 10. A planning group's inventory of the
crossings its existing-condition flood hazard reaches: not a closure record or a road's flood history, and a road to
the parcel it misses is not shown to stay dry.
"""
from __future__ import annotations

import functools
import json
import os

import pointgrid

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "low_water_crossings.json")
COUNT_M = 3 * pointgrid.MILE_M
NEAREST_M = 10 * pointgrid.MILE_M


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, crossings as dicts, their grid); empty without the file."""
    if not os.path.exists(PATH):
        return {}, [], {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    cols = d.get("columns") or []
    pts = [dict(zip(cols, r)) for r in d.get("crossings") or []]
    pts = [p for p in pts if p.get("lat") is not None and p.get("lon") is not None]
    return d.get("meta") or {}, pts, pointgrid.grid(pts)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def near(lat, lon, radius_m: float = COUNT_M) -> list[dict]:
    """The crossings inside the radius, nearest first, each with its distance as m."""
    _, pts, g = _load()
    return [dict(pts[i], m=d) for i, d in pointgrid.within(pts, g, lat, lon, radius_m)]


def _mi(m: float) -> str:
    return f"{m:,.0f} m" if m < 160 else f"{m / pointgrid.MILE_M:,.1f} mi"


def _risks(rs) -> str:
    rs = [str(x) for x in rs or []]
    if not rs:
        return ""
    return " (" + (rs[0] if len(rs) == 1 else ", ".join(rs[:-1]) + " and " + rs[-1]) + " flooding)"


def kind(c: dict) -> str:
    """'a roadway stream crossing ("LWC - FM 117") in the plans' 1 percent annual chance flood (riverine flooding)'."""
    desc = f" (“{c['description']}”)" if c.get("description") else ""
    pct = c.get("annual_chance_pct")
    flood = (f" in the plans' {pct:g} percent annual chance flood" if pct is not None
             else ", its flood chance recorded as unknown")
    noun = {"roadway stream crossing": "a roadway stream crossing", "roadway segment": "a roadway segment",
            "other": "a crossing the group typed other"}.get(str(c.get("type") or ""), "a crossing")
    return f"{noun}{desc}{flood}{_risks(c.get('risks'))}"


def clause(lat, lon) -> str:
    """'low water crossings the 2023 regional flood plans map (TWDB's State Flood Plan viewer, read …): 3 within 3 mi,
    the nearest 0.8 mi away, …', or '' without the store or a position."""
    m = meta()
    if not m or lat is None or lon is None:
        return ""
    hits = near(lat, lon, COUNT_M)
    if hits:
        first = hits[0]
        more = [h["m"] for h in hits[1:3]]
        tail = (f"; the next {' and '.join(_mi(x) for x in more)} away" if more else "")
        body = (f"{len(hits)} within 3 mi of the centroid, the nearest {_mi(first['m'])} away, {kind(first)}{tail}")
    else:
        far = near(lat, lon, NEAREST_M)
        body = (f"none within 3 mi of the centroid; the nearest {_mi(far[0]['m'])} away, {kind(far[0])}" if far
                else "none within 10 mi of the centroid")
    return (f"low water crossings the 2023 regional flood plans map (TWDB's State Flood Plan viewer, read "
            f"{m.get('retrieved') or 'undated'}): {body} — a planning group's inventory of the crossings its "
            "existing-condition flood hazard reaches, not a closure record, and a road it misses is not shown to stay dry")
