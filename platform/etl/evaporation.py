"""TWDB's one-degree evaporation quadrangle containing a parcel, looked up
at render time from data/water/evaporation.json (build_evaporation.py):
the quad's mean annual gross lake-surface evaporation, precipitation and
net evaporation, and the latest complete year.

A quad mean is a one-degree average for lake surfaces, never a
measurement at a parcel or of a pond on it. The site line says so.
Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "evaporation.json")


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, [(quad record, bbox)]) or ({}, []) without the file."""
    if not os.path.exists(PATH):
        return {}, []
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    quads = []
    for q in d.get("quads") or []:
        rings = (q.get("geometry") or {}).get("coordinates") or []
        if not rings or len(rings[0]) < 4:
            continue
        xs = [p[0] for p in rings[0]]
        ys = [p[1] for p in rings[0]]
        quads.append((q, (min(xs), min(ys), max(xs), max(ys))))
    return d.get("meta") or {}, quads


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _inside(x: float, y: float, ring) -> bool:
    """Even-odd ray casting over one ring."""
    hit = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                hit = not hit
    return hit


def quad_at(lat, lon) -> dict | None:
    """The quad record (without geometry) containing the point, or None."""
    _, quads = _load()
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    for q, (x0, y0, x1, y1) in quads:
        if x0 <= lo <= x1 and y0 <= la <= y1 and _inside(lo, la, q["geometry"]["coordinates"][0]):
            return {k: v for k, v in q.items() if k != "geometry"}
    return None
