"""RRC-mapped injection and disposal well points near a parcel, looked up
at render time from data/water/disposal_wells.json (build_disposal.py):
the nearest point of either kind, how many lie within a mile and two,
and the nearest commercial disposal point.

A mapped point is a well the Commission lists under an injection or
disposal permit, at the coordinates it maps, with its API number and
nothing else; nearness is nearness, not a finding about the parcel's
groundwater. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "disposal_wells.json")
MILE_M = 1609.344
RADIUS_M = 5 * MILE_M
EARTH_M = 6_371_008.8
CELL = 0.1                      # degrees; the bucket grid over the points


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, wells, {cell: [index]}) or ({}, [], {}) without the file."""
    if not os.path.exists(PATH):
        return {}, [], {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    wells = d.get("wells") or []
    grid: dict = {}
    for i, w in enumerate(wells):
        grid.setdefault((int(math.floor(w["lat"] / CELL)), int(math.floor(w["lon"] / CELL))), []).append(i)
    return d.get("meta") or {}, wells, grid


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _haversine_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def api_text(api: str) -> str:
    """'35720148' → '42-357-20148' (Texas state code, county code, unique number)."""
    s = str(api or "").strip()
    return f"42-{s[:3]}-{s[3:]}" if len(s) == 8 and s.isdigit() else s


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"nearest": {well, m}, "within_1mi": n, "within_2mi": n, "commercial": {well, m} or None,
    "searched_m": radius} — or None without the file or coordinates. An
    empty search inside the radius returns the counts at zero."""
    m, wells, grid = _load()
    if not wells:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    span = int(math.ceil(radius_m / (111_320.0 * CELL))) + 1
    r0, c0 = int(math.floor(la / CELL)), int(math.floor(lo / CELL))
    best, best_m, com, com_m, n1, n2 = None, radius_m, None, radius_m, 0, 0
    for r in range(r0 - span, r0 + span + 1):
        for c in range(c0 - span, c0 + span + 1):
            for i in grid.get((r, c), ()):
                w = wells[i]
                d = _haversine_m(la, lo, w["lat"], w["lon"])
                if d >= radius_m:
                    continue
                if d < MILE_M:
                    n1 += 1
                if d < 2 * MILE_M:
                    n2 += 1
                if d < best_m:
                    best, best_m = w, d
                if w.get("kind") == "commercial" and d < com_m:
                    com, com_m = w, d
    return {"nearest": {"well": best, "m": round(best_m, 1)} if best else None, "within_1mi": n1, "within_2mi": n2,
            "commercial": {"well": com, "m": round(com_m, 1)} if com else None, "searched_m": radius_m}
