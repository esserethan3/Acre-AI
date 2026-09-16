"""The nearest USGS-listed spring to a parcel, looked up at render time from
data/water/springs.json (build_springs.py). A registered point at its
recorded coordinates — never a statement that it flows, or about water
under the parcel; the site line says so.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "springs.json")
RADIUS_M = 10_000.0
EARTH_M = 6_371_008.8


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "springs": []}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    for s in d.get("springs", []):
        s["_lat"], s["_lon"] = math.radians(s["lat"]), math.radians(s["lon"])
    return d


CODES_PATH = os.path.join(ROOT, "data", "water", "usgs_aquifer_codes.json")


@functools.lru_cache(maxsize=1)
def _codes() -> dict:
    """USGS local aquifer code → name (build_usgs_aquifer_codes.py), empty without the store."""
    if not os.path.exists(CODES_PATH):
        return {}
    with open(CODES_PATH, encoding="utf-8") as fh:
        return json.load(fh).get("names") or {}


def reload() -> None:
    _load.cache_clear()
    _codes.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _haversine_m(lat1, lon1, lat2, lon2) -> float:
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def nearest(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"spring": {...}, "m": metres, "within": count within the radius} or None."""
    try:
        la, lo = math.radians(float(lat)), math.radians(float(lon))
    except (TypeError, ValueError):
        return None
    best, best_m, within = None, radius_m, 0
    for s in _load().get("springs", []):
        if abs(s["_lat"] - la) * EARTH_M > radius_m:
            continue
        d = _haversine_m(la, lo, s["_lat"], s["_lon"])
        if d < radius_m:
            within += 1
        if d < best_m:
            best, best_m = s, d
    if best is None:
        return None
    sp = {k: v for k, v in best.items() if not k.startswith("_")}
    if not sp.get("aquifer") and sp.get("aquifer_cd") and _codes().get(sp["aquifer_cd"]):
        sp["aquifer"] = _codes()[sp["aquifer_cd"]]                 # named at render time from the USGS code table
    return {"spring": sp, "m": round(best_m, 1), "within": within}
