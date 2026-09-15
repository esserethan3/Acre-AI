"""The nearest active USGS stream gauge to a parcel, looked up at render
time from data/water/gauges.json (build_gauges.py), with the gauge's own
flow record: the median, lowest and highest annual mean discharge over its
complete water years.

Why render time. 804 points against a centroid is a millisecond of
arithmetic; stamping "nearest gauge" on twelve million parcels would cost a
rewrite of every county file for a fact the site page can compute when
asked. The gauge is context about the river that runs past it — never the
parcel's water, and the line says so.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "gauges.json")
RADIUS_M = 40_000.0        # the farthest gauge worth naming; beyond it the line says none
EARTH_M = 6_371_008.8


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "gauges": []}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    for g in d.get("gauges", []):
        g["_lat"], g["_lon"] = math.radians(g["lat"]), math.radians(g["lon"])
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _haversine_m(lat1, lon1, lat2, lon2) -> float:
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def nearest(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"gauge": {...}, "m": metres} for the nearest gauge within the radius, else None;
    the gauge dict is the file's entry (no, name, lat, lon, huc, flow?)."""
    try:
        la, lo = math.radians(float(lat)), math.radians(float(lon))
    except (TypeError, ValueError):
        return None
    best, best_m = None, radius_m
    for g in _load().get("gauges", []):
        # a cheap box first: a degree of latitude is ~111 km, so anything a
        # radius away in latitude alone is out before the trigonometry
        if abs(g["_lat"] - la) * EARTH_M > best_m:
            continue
        d = _haversine_m(la, lo, g["_lat"], g["_lon"])
        if d < best_m:
            best, best_m = g, d
    if best is None:
        return None
    return {"gauge": {k: v for k, v in best.items() if not k.startswith("_")}, "m": round(best_m, 1)}
