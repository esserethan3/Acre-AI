"""NOAA's storm surge risk maps around the parcel, read at render time from data/water/storm_surge.json.gz
(build_storm_surge.py: the National Hurricane Center's SLOSH MOMs, version 4, high tide, summed into cells of 7.5
arc-seconds). For the area within the parcel's reach of the centroid (1 km at least), in each hurricane category: the
share NHC maps as flooded ground, and as flooded more than 3, 6 and 9 ft deep (the depths NHC's Potential Storm Surge
Flooding Map steps at); and the share inside a levee system NHC marks and does not assess. Where nothing is flooded
within the reach, the nearest flooded ground within 10 km.

It reads cells, never a pixel: NHC gives the maps for awareness of the hazard at a city or community level, the scale
of the flooding and not its exact place, not for a parcel or grid cell assessment. A MOM is the near worst case for its
category, not one storm and not a likelihood, and the maps are not the evacuation zones. Nothing is stamped and no score
reads it.
"""
from __future__ import annotations

import base64
import functools
import gzip
import json
import math
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402
from coastalbarrier import reach_m                                         # noqa: E402  (the same parcel reach)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "storm_surge.json.gz")
SEARCH_M = 10_000.0                        # the nearest flooded ground is looked for this far when none is within reach
CATEGORIES = (1, 2, 3, 4, 5)
BANDS = (0, 3, 6, 9)                       # flooded, and flooded more than 3, 6 and 9 ft deep: four planes a category


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "tiles": {}}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=64)
def _tile(key: str) -> bytes | None:
    t = (_load().get("tiles") or {}).get(key)
    return zlib.decompress(base64.b64decode(t)) if t else None


def reload() -> None:
    _load.cache_clear()
    _tile.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _cell(row: int, col: int) -> tuple | None:
    """The cell's planes (flooded, over 3, 6 and 9 ft for each category in turn, then leveed), or None outside the
    window or in a tile not stored."""
    m = meta()
    nx, ny = m["grid"]
    if not (0 <= row < ny and 0 <= col < nx):
        return None
    t, size = m["tile"], m["tile"] * m["tile"]
    b = _tile(f"{row // t}_{col // t}")
    if b is None:
        return None
    i = (row % t) * t + (col % t)
    return tuple(b[p * size + i] for p in range(len(m["planes"])))


def _cells(lat: float, lon: float, radius_m: float):
    """(metres from the centroid, planes or None) for every cell whose centre lies within radius_m."""
    m = meta()
    w, n, cell = m["window"]["west"], m["window"]["north"], m["cell_arcsec"] / 3600.0
    mx, my = pointgrid.local_m_per_deg(lat)
    r0, r1 = math.floor((n - lat - radius_m / my) / cell), math.floor((n - lat + radius_m / my) / cell)
    c0, c1 = math.floor((lon - radius_m / mx - w) / cell), math.floor((lon + radius_m / mx - w) / cell)
    for row in range(r0, r1 + 1):
        dy = (n - (row + 0.5) * cell - lat) * my
        for col in range(c0, c1 + 1):
            d = math.hypot((w + (col + 0.5) * cell - lon) * mx, dy)
            if d <= radius_m:
                yield d, _cell(row, col)


def around(lat, lon, gross_acres=None) -> dict | None:
    """{"reach_m", "cells", "share": {k: [flooded, over 3 ft, over 6 ft, over 9 ft] as 0..1}, "leveed": 0..1,
    "nearest": None or {"m", "category"}} for the cells within the parcel's reach; None without the store or a position,
    or outside the window."""
    m = meta()
    if not m or lat is None or lon is None:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    win = m["window"]
    if not (math.isfinite(lat) and math.isfinite(lon) and win["south"] <= lat < win["north"] and win["west"] <= lon < win["east"]):
        return None
    reach = reach_m(gross_acres)
    steps, nb = m["share_steps"], len(BANDS)
    n, tot, leveed = 0, [0] * (len(CATEGORIES) * nb), 0
    for _d, v in _cells(lat, lon, reach):
        n += 1
        if v is None:
            continue
        for i in range(len(tot)):
            tot[i] += v[i]
        leveed += v[-1]
    if not n:
        return None
    out = {"reach_m": reach, "cells": n,
           "share": {k: [tot[j * nb + b] / (steps * n) for b in range(nb)] for j, k in enumerate(CATEGORIES)},
           "leveed": leveed / (steps * n), "nearest": None}
    if not any(tot):
        best = None
        for d, v in _cells(lat, lon, SEARCH_M):
            if v is not None and (best is None or d < best[0]):
                wet = [k for j, k in enumerate(CATEGORIES) if v[j * nb]]
                if wet:
                    best = (d, wet[0])
        if best:
            out["nearest"] = {"m": best[0], "category": best[1]}
    return out


def _dist(m: float) -> str:
    return f"{m / 1000:,.1f} km" if m >= 1000 else f"{m:,.0f} m"


def _pct(x: float) -> str:
    """A share as said: 0%, under 1%, a whole percent, over 99% short of all, 100%."""
    if x <= 0:
        return "0%"
    if x < 0.005:
        return "under 1%"
    if 0.995 <= x < 1:
        return "over 99%"
    return f"{x * 100:.0f}%"


def clause(lat, lon, gross_acres=None) -> str:
    """'NOAA's storm surge risk maps (…), the share of the area within 1.0 km of the centroid that NHC maps as flooded
    ground, and as flooded more than 3, 6 and 9 ft deep: Category 1, 59%, 31%, 4%, 0%; …', or '' without the store,
    outside the window, or with no flooded ground within 10 km."""
    h = around(lat, lon, gross_acres)
    if h is None:
        return ""
    m = meta()
    where = f"within {_dist(h['reach_m'])} of the centroid"
    wet = [k for k in CATEGORIES if h["share"][k][0] > 0]
    lev = h["leveed"]
    if wet:
        body = (f"the share of the area {where} that NHC maps as flooded ground, and as flooded more than 3, 6 and 9 ft "
                "deep: " + "; ".join(f"Category {k}, " + ", ".join(_pct(x) for x in h["share"][k])
                                     for k in CATEGORIES))
    elif lev:
        body = f"NHC maps no flooded ground {where} through Category 5 outside its levee areas"
    elif h["nearest"] is not None:
        body = (f"NHC maps no flooded ground {where} through Category 5; the nearest it maps is "
                f"{_dist(h['nearest']['m'])} away, from Category {h['nearest']['category']}")
    else:
        return ""
    if lev:
        body += (f"; {_pct(lev)} of the area lies inside a levee system NHC marks and does not assess, for which it refers "
                 "you to local officials")
    return (f"NOAA's storm surge risk maps (National Hurricane Center, version 4, processed {m.get('processed') or 'undated'}; "
            f"read {m.get('retrieved') or 'undated'}), " + body
            + " — each the near worst case for its category at high tide, the highest water of thousands of modeled storms, "
            "not one storm and not a likelihood; NHC gives the maps for awareness at a community level, the scale of the "
            "flooding rather than its exact place, not as a parcel's assessment, and they are not the evacuation zones")
