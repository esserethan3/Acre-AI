"""NOAA Atlas 14 design-storm depths at a parcel's centroid, looked up at
render time from data/water/designstorm.npz (build_designstorm.py): the
24-hour rainfall for the 2-, 10-, 25-, 100- and 500-year return periods at
the 30-arc-second grid cell the point falls in.

A precipitation-frequency estimate is a depth for a grid cell about 800 m
across, not a drainage design and not a flood finding; the site line says
so. Nothing here is stamped.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "designstorm.npz")
META = os.path.join(ROOT, "data", "water", "designstorm.meta.json")
NODATA = -1


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {ari: int16 array}) or ({}, {}) without the store."""
    if not (os.path.exists(PATH) and os.path.exists(META)):
        return {}, {}
    import numpy as np
    with open(META, encoding="utf-8") as fh:
        meta = json.load(fh)
    with np.load(PATH) as z:
        grids = {int(k[1:]): z[k] for k in z.files if k.startswith("y")}
    return meta, grids


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def depths(lat, lon) -> dict | None:
    """{"2yr": 5.1, ..., "duration": "24-hour", "meta": {...}} in inches for the
    cell containing the point (a missing cell's period is absent); None
    outside the grid, on a wholly missing cell, or without the store."""
    m, grids = _load()
    if not grids:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    h = m.get("header") or {}
    try:
        ncols, nrows, x0, y0, cs = int(h["ncols"]), int(h["nrows"]), float(h["xllcorner"]), float(h["yllcorner"]), float(h["cellsize"])
    except (KeyError, TypeError, ValueError):
        return None
    c = int(math.floor((lo - x0) / cs))
    r = int(math.floor((y0 + nrows * cs - la) / cs))
    if not (0 <= c < ncols and 0 <= r < nrows):
        return None
    out: dict = {}
    for ari, g in sorted(grids.items()):
        if r < g.shape[0] and c < g.shape[1]:
            v = int(g[r, c])
            if v != NODATA and v >= 0:
                out[f"{ari}yr"] = round(v / 100.0, 2)
    if not out:
        return None
    out["duration"] = m.get("duration") or "24-hour"
    out["meta"] = m
    return out
