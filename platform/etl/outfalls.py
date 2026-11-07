"""TCEQ-mapped wastewater outfalls near a parcel, looked up at render time
from data/water/outfalls.json (build_outfalls.py): the nearest permitted
outfall (permit, permittee, status, discharge type, receiving segment) and
how many lie within a mile and within the search radius.

An outfall is where a permit lets a discharge enter a water body; the
point carries no permitted flow, no reported discharge and no plant
capacity, and nearness says nothing about a sewer connection for the
parcel. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "outfalls.json")
from pointgrid import MILE_M, grid, within  # noqa: E402

RADIUS_M = 5 * MILE_M


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    pts = list(d.get("outfalls") or [])
    return d.get("meta") or {}, pts, grid(pts)


def reload() -> None:
    _load.cache_clear()
    permit_keys.cache_clear()


@functools.lru_cache(maxsize=1)
def permit_keys() -> frozenset:
    """The TCEQ permit numbers the mapped outfalls carry, as integers (10027-005 → 10027005), the key the water
    quality permits list (wqpermits.py) shares, which writes the same permit WQ0010027005."""
    out = set()
    for p in _load()[1]:
        d = re.sub(r"\D", "", str(p.get("permit") or ""))
        if d:
            out.add(int(d))
    return frozenset(out)


def meta() -> dict:
    return _load()[0]


def dtype_name(code: str) -> str:
    names = (meta().get("dtype_names") or {})
    c = str(code or "").strip()
    return names.get(c.upper()) or (f"discharge type code {c}" if c else "discharge type not coded")


def within_radius(lat, lon, radius_m: float = RADIUS_M) -> list:
    """Every mapped outfall within the radius as (point, metres), nearest first.

    nearby() answers "what is closest"; the capacity read needs the whole set,
    because the plant that could take a development's flow is rarely the nearest
    point — it is the biggest one in reach. One grid serves both rather than a
    second copy of the index.
    """
    _m, pts, g = _load()
    if not pts or lat is None or lon is None:
        return []
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return []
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
    return {"nearest": {"outfall": near[0][0], "m": round(near[0][1], 1)} if near else None,
            "within_1mi": sum(1 for _p, d in near if d < MILE_M), "within": len(near),
            "permits": len({p["permit"] for p, _ in near if p.get("permit")}), "searched_m": radius_m}
