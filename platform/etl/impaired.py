"""The nearest impaired water body to a parcel (TCEQ Integrated Report
303(d) segments), looked up at render time from data/water/impaired.json
(build_impaired.py) with a spatial tree over the simplified geometries.

Nearness to a listed segment is nearness, nothing more: not a finding
about the parcel's water, its well or its runoff. The site line says so.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "impaired.json")
RADIUS_M = 10_000.0
M_PER_DEG_LAT = 111_320.0


@functools.lru_cache(maxsize=1)
def _load():
    """(segments, shapely geometries, STRtree) or ([], [], None) without the file."""
    if not os.path.exists(PATH):
        return {"meta": {}}, [], None, []
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    from shapely.geometry import shape
    from shapely.strtree import STRtree
    geoms = []
    segs = []
    for s in d.get("segments", []):
        try:
            g = shape(s["geometry"])
        except (KeyError, ValueError, TypeError):
            continue
        if g.is_empty:
            continue
        geoms.append(g)
        segs.append(s)
    return d, segs, (STRtree(geoms) if geoms else None), geoms


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return (_load()[0].get("meta") or {})


def nearest(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"segment": {...without geometry}, "m": metres (0 inside a reservoir)} or None."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    d, segs, tree, geoms = _load()
    if tree is None:
        return None
    from shapely.geometry import Point, box
    # degrees per metre shrink with latitude for longitude; the box is generous
    dlat = radius_m / M_PER_DEG_LAT
    dlon = radius_m / (M_PER_DEG_LAT * max(math.cos(math.radians(la)), 0.2))
    pt = Point(lo, la)
    best, best_m = None, radius_m
    for i in tree.query(box(lo - dlon, la - dlat, lo + dlon, la + dlat)):
        g = geoms[i]
        if g.contains(pt):
            best, best_m = segs[i], 0.0
            break
        dd = g.distance(pt)                       # degrees; convert with the local scale
        near = g.interpolate(g.project(pt)) if g.geom_type in ("LineString", "MultiLineString") else g.exterior.interpolate(g.exterior.project(pt)) if g.geom_type == "Polygon" else None
        if near is not None:
            m = _haversine_m(la, lo, near.y, near.x)
        else:
            m = dd * M_PER_DEG_LAT
        if m < best_m:
            best, best_m = segs[i], m
    if best is None:
        return None
    return {"segment": {k: v for k, v in best.items() if k != "geometry"}, "m": round(best_m, 1)}


def _haversine_m(lat1, lon1, lat2, lon2) -> float:
    r = 6_371_008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
