"""RRC-mapped injection and disposal well points near a parcel, looked up
at render time from data/water/disposal_wells.json (build_disposal.py):
the nearest point of either kind, how many wells lie within a mile and
two, and the nearest commercial disposal point.

Wells are counted by API number. The Commission maps nearly every
commercial disposal facility on both of its layers, at the same spot
(1,891 of 1,892 on 2026-10-30), and maps 417 wells at more than one spot
(a median 305 m apart), so counting points counted those wells twice;
the golden-parcel re-read of 2026-10-30 found it (Orla's 46 points
within 2 mi are 32 wells). A well on both layers is named as the
commercial facility it is.

A mapped point is a well the Commission lists under an injection or
disposal permit, at the coordinates it maps, with its API number and
nothing else; nearness is nearness, not a finding about the parcel's
groundwater. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "disposal_wells.json")
MILE_M = 1609.344
RADIUS_M = 5 * MILE_M


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, the wells as Points, their grid) or ({}, [], {}) without the file."""
    if not os.path.exists(PATH):
        return {}, [], {}
    d = packedrows.load(PATH, "wells", at=("lat", "lon"))
    wells = pointgrid.Points.of(d.get("wells") or [])
    return d.get("meta") or {}, wells, pointgrid.grid(wells)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def api_text(api: str) -> str:
    """'35720148' → '42-357-20148' (Texas state code, county code, unique number)."""
    s = str(api or "").strip()
    return f"42-{s[:3]}-{s[3:]}" if len(s) == 8 and s.isdigit() else s


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"nearest": {well, m}, "within_1mi": n, "within_2mi": n, "commercial": {well, m} or None,
    "searched_m": radius} — or None without the file or coordinates. The
    counts are wells, by API number: a well mapped on both layers, or at two
    spots, is one. A well's nearest spot sets its distance: it counts within a
    mile, or two, when any of its spots does, and the nearest well is measured
    to its nearest spot. An empty search inside the radius returns the counts at
    zero."""
    m, wells, grid = _load()
    if not wells:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    best, best_m, com, com_m, n1, n2 = None, radius_m, None, radius_m, set(), set()
    for w, d in pointgrid.rows_within(wells, grid, la, lo, radius_m):
        key = w.get("api") or (w["lat"], w["lon"])
        if d < MILE_M:
            n1.add(key)
        if d < 2 * MILE_M:
            n2.add(key)
        # The same well on both layers at the same spot is the commercial facility it is.
        if d < best_m or (best is not None and d == best_m and w.get("kind") == "commercial"
                          and w.get("api") == best.get("api")):
            best, best_m = w, d
        if w.get("kind") == "commercial" and d < com_m:
            com, com_m = w, d
    return {"nearest": {"well": best, "m": round(best_m, 1)} if best else None, "within_1mi": len(n1), "within_2mi": len(n2),
            "commercial": {"well": com, "m": round(com_m, 1)} if com else None, "searched_m": radius_m}
