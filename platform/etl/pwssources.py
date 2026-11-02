"""TCEQ-mapped public water system sources near a parcel, looked up at
render time from data/water/pws_sources.json (build_pws_sources.py): the
nearest source (a well with its system, aquifer, depth and status, or a
surface intake with its water body), how many sources and systems lie
within a mile and within the search radius.

A mapped source is where a system draws water; nothing here is a yield, a
capacity to serve, or a statement about water under the parcel. The site
line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_sources.json")
from pointgrid import MILE_M, grid, within  # noqa: E402

RADIUS_M = 5 * MILE_M


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    pts = list(d.get("wells") or []) + list(d.get("intakes") or [])
    return d.get("meta") or {}, pts, grid(pts)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"nearest": {"source", "m"} or None, "within_1mi": n, "systems_1mi": n, "within": n, "systems": n, "searched_m"}
    or None without the file or coordinates."""
    m, pts, g = _load()
    if not pts:
        return None
    hits = within(pts, g, lat, lon, radius_m)
    if lat is None or lon is None:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    near = [(pts[i], d) for i, d in hits]
    one = [p for p, d in near if d < MILE_M]
    return {"nearest": {"source": near[0][0], "m": round(near[0][1], 1)} if near else None,
            "within_1mi": len(one), "systems_1mi": len({p["pws_id"] for p in one}),
            "within": len(near), "systems": len({p["pws_id"] for p, _ in near}), "searched_m": radius_m}
