"""TCEQ surface water quality monitoring stations near a parcel, looked up
at render time from data/water/swqm_stations.json (build_swqm_stations.py):
the nearest station with its id, water body, type and status, and the
count within the search radius.

A station is where samples are taken; no results are carried, so nothing
here says the water is clean or impaired, and nothing about water under
the parcel. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "swqm_stations.json")
from pointgrid import MILE_M, grid, within  # noqa: E402

RADIUS_M = 5 * MILE_M


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    pts = list(d.get("stations") or [])
    return d.get("meta") or {}, pts, grid(pts)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"nearest": {"station", "m"} or None, "within": n, "active_within": n, "searched_m"} or None without the file or coordinates."""
    m, pts, g = _load()
    if not pts or lat is None or lon is None:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    near = [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m)]
    return {"nearest": {"station": near[0][0], "m": round(near[0][1], 1)} if near else None, "within": len(near),
            "active_within": sum(1 for p, _ in near if p.get("active")), "searched_m": radius_m}
