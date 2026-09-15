"""The nearest monitored reservoir to a parcel, looked up at render time from
data/water/reservoirs.json (build_reservoirs.py, TWDB Water Data for Texas),
with its condition on the day TWDB reported: conservation storage, capacity
and the share full, and what the reservoir is for.

A reservoir's condition is the reservoir's; it is never water available to
a parcel near it, and the site line says so.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "reservoirs.json")
RADIUS_M = 40_000.0
EARTH_M = 6_371_008.8


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "reservoirs": []}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    for r in d.get("reservoirs", []):
        r["_lat"], r["_lon"] = math.radians(r["lat"]), math.radians(r["lon"])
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
    """{"reservoir": {...}, "m": metres} for the nearest gauge point within the radius, else None."""
    try:
        la, lo = math.radians(float(lat)), math.radians(float(lon))
    except (TypeError, ValueError):
        return None
    best, best_m = None, radius_m
    for r in _load().get("reservoirs", []):
        if abs(r["_lat"] - la) * EARTH_M > best_m:
            continue
        d = _haversine_m(la, lo, r["_lat"], r["_lon"])
        if d < best_m:
            best, best_m = r, d
    if best is None:
        return None
    return {"reservoir": {k: v for k, v in best.items() if not k.startswith("_")}, "m": round(best_m, 1)}
