"""Groundwater contamination cases near a parcel (Texas Groundwater
Protection Committee cases as TCEQ maps them), looked up at render time
from data/water/gw_contamination.json (build_gw_contamination.py): the
nearest active case (agency, site, what was found, status, date) and the
counts of active and inactive cases within a mile and within the radius.

A case is an agency file about a site on a date; nearness to one is not a
measurement under the parcel, and an inactive case is closed or no longer
reported, not shown clean. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "gw_contamination.json")
from pointgrid import MILE_M, grid, within  # noqa: E402

RADIUS_M = 2 * MILE_M


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    pts = list(d.get("cases") or [])
    return d.get("meta") or {}, pts, grid(pts)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def within_radius(lat, lon, radius_m: float = RADIUS_M) -> list | None:
    """Every case within the radius as (case, metres), nearest first; None without the store or a usable point.
    nearby() answers the line beside it; the oilfield line (oilfieldquality.py) asks the same file which cases the
    Railroad Commission reported, from this one index."""
    _m, pts, g = _load()
    if not pts or lat is None or lon is None:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    return [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m)]


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    m, pts, g = _load()
    if not pts or lat is None or lon is None:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    near = [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m)]
    act = [(p, d) for p, d in near if p.get("active")]
    ina = [(p, d) for p, d in near if not p.get("active")]
    return {"nearest_active": {"case": act[0][0], "m": round(act[0][1], 1)} if act else None,
            "nearest_inactive": {"case": ina[0][0], "m": round(ina[0][1], 1)} if ina else None,
            "active_1mi": sum(1 for _p, d in act if d < MILE_M), "inactive_1mi": sum(1 for _p, d in ina if d < MILE_M),
            "active": len(act), "inactive": len(ina), "searched_m": radius_m}
