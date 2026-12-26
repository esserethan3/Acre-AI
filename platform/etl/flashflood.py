"""TWDB's Senate Bill 3 flash flood screening at the parcel's 1 km cell, read at render time from
data/water/flash_flood_risk.json (build_flash_flood_risk.py: the Flash Flood Hazard Analysis Grid and the provisional
Flash Flood Risk Areas for the 30 counties of the July 2025 disaster declaration).

The line gives the cell's Flash Flood Hazard Index and TWDB's class for it (low below 0.525, medium from 0.525, high from
0.55), whether the cell holds part of TWDB's provisional Flash Flood Risk Area and of which kinds (buildings at moderate
to high hazard, a park, a camp, campground or RV park, each in the 0.2 percent annual chance floodplain), and the
buildings and population TWDB counts in the cell's 500-year floodplain. It says what TWDB says the map is: a provisional
1 km screening of where outdoor warning sirens may be warranted, not for site-specific or parcel-level determinations,
whose absence is not absence of risk; a required siren is the city's or the county's to install (Water Code
§ 16.502(c)). Outside the grid it says nothing. Nothing is stamped and no score reads it.
"""
from __future__ import annotations

import functools
import math
import os

import packedrows
from pointgrid import Cells

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
STORE = os.path.join(ROOT, "data", "water", "flash_flood_risk.json")
MEDIUM, HIGH = 0.525, 0.55
KINDS = (("buildings", "with buildings at moderate to high hazard"), ("park", "over a park"),
         ("camp", "with a camp, campground or RV park"))


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """The store, its cells as arrays: the place of each, as a pointgrid.Cells, and its figures; {} without it."""
    if not os.path.exists(STORE):
        return {}
    import numpy as np
    keys: list = []
    rows: list = []

    def take(block) -> None:
        keys.extend(block)
        rows.append(np.array(list(block.values()), dtype=float))

    d = packedrows.load(STORE, "cells", each=take, kept=False)
    at = np.array([k.split(",") for k in keys] or np.zeros((0, 2))).astype(np.int64)
    d["cells"], d["figures"] = Cells(at[:, 0], at[:, 1]), np.concatenate(rows) if rows else []
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def klass(h: float) -> str:
    return "high" if h >= HIGH else "medium" if h >= MEDIUM else "low"


def cell(lat, lon) -> dict | None:
    """The 1 km cell holding the point: {"ffhi", "class", "buildings", "population", "pieces": {kind: n}}; None outside
    the grid or without the store."""
    d = _load()
    g = d.get("grid")
    if not g:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    i = math.floor((lon - g["x0"]) / g["step"])
    j = math.floor((lat - g["y0"]) / g["step"])
    held = d["cells"].box(i, i, j, j)
    if not held:
        return None
    ffhi, *counts = d["figures"][held[0]].tolist()
    buildings, population, *pieces = map(int, counts)
    return {"ffhi": ffhi, "class": klass(ffhi), "buildings": buildings, "population": population,
            "pieces": {k: n for (k, _), n in zip(KINDS, pieces)}}


def _n(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def describe(c: dict) -> str:
    cls = c["class"]
    band = ("TWDB's high class (0.55 and up)" if cls == "high" else
            "TWDB's medium class (0.525 to below 0.55)" if cls == "medium" else "TWDB's low class (below 0.525)")
    held = [f"{_n(c['pieces'][k], 'piece', 'pieces')} {words}" for k, words in KINDS if c["pieces"].get(k)]
    area = ("holds part of TWDB's provisional Flash Flood Risk Area, in the 0.2 percent (500-year) floodplain: "
            + ", ".join(held) if held else "holds no part of TWDB's provisional Flash Flood Risk Area")
    expo = (f"TWDB counts {_n(c['buildings'], 'building', 'buildings')} and an estimated "
            f"{_n(c['population'], 'person', 'people')} in the cell's 500-year floodplain" if c["buildings"] else
            "TWDB counts no building in the cell's 500-year floodplain")
    shown = math.floor(c["ffhi"] * 1000) / 1000          # cut, not rounded: 0.5249 must not read as 0.525
    return (f"flash flood risk: the parcel's 1 km cell scores {shown:.3f} on TWDB's Flash Flood Hazard Index, {band}, "
            f"and {area}; {expo} (TWDB's Senate Bill 3 provisional Flash Flood Risk Area map, read "
            f"{(meta().get('read_at') or 'undated')[:10]}) — a provisional 1 km screening of where outdoor warning "
            f"sirens may be warranted in the 30 counties of the July 2025 disaster declaration, which TWDB says is not "
            f"for site-specific or parcel-level determinations and whose absence is not absence of risk; a required "
            f"siren is the city's or the county's to install (Water Code §16.502(c)), not the landowner's")
