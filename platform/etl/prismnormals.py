"""PRISM's 1991–2020 precipitation normal at the 4 km cell a centroid falls in —
the year and the twelve months — read at render time from
data/water/prism_normals.json (build_prism_normals.py).

WHAT IT ADDS. The rainfall line already carries a 1981–2010 annual normal from
TWDB's NRCS/PRISM shapefile, in one-inch bands from a 2014 file. This is the
current normal period, the grid rather than bands, and the months beside the
year: a parcel can be told what share of its rain falls in the warm season, and
which months are wettest and driest, which is what irrigation demand and pond
or tank sizing actually turn on. Both periods are reported side by side and
neither is corrected to the other; a 30-year normal that moved is information.

WHAT A NORMAL IS NOT. A 30-year mean at a 4 km cell. Not a measurement at the
parcel, not a forecast, not this year, and not recharge: precipitation minus
evapotranspiration is not groundwater recharge without a validated method, and
nothing here subtracts anything.

Nothing is stamped from here.
"""
from __future__ import annotations

import base64
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "prism_normals.json")

MM_PER_IN = 25.4
NODATA = -32768
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December"]
WARM = ("m05", "m06", "m07", "m08", "m09", "m10")                   # May–October


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    """(meta, {layer: memoryview of int16 little-endian})."""
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    layers = {k: memoryview(base64.b64decode(v)).cast("h") for k, v in (d.get("layers") or {}).items()}
    return d.get("meta") or {}, layers


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _cell(lat, lon):
    m = meta()
    w = m.get("window") or {}
    cell = m.get("cell_deg")
    if not w or not cell:
        return None
    try:
        lat = float(lat)
        lon = float(lon)
    except (TypeError, ValueError):
        return None
    c = int((lon - w["west"]) // cell)
    r = int((w["north"] - lat) // cell)
    if r < 0 or c < 0 or r >= w["rows"] or c >= w["cols"]:
        return None
    return r * w["cols"] + c


def at(lat, lon) -> dict | None:
    """{'annual_mm', 'annual_in', 'months_mm': [12], 'warm_share', 'wettest', 'driest'}
    for the cell the point falls in, or None outside the window, off the grid,
    or where the store is absent."""
    _, layers = _load()
    if not layers:
        return None
    i = _cell(lat, lon)
    if i is None:
        return None
    try:
        a = layers["annual"][i]
        ms = [layers[f"m{k:02d}"][i] for k in range(1, 13)]
    except (KeyError, IndexError):
        return None
    if a == NODATA or any(v == NODATA for v in ms):
        return None
    annual_mm = a / 10.0
    months_mm = [v / 10.0 for v in ms]
    warm = sum(months_mm[4:10])
    order = sorted(range(12), key=lambda k: months_mm[k])
    return {"annual_mm": round(annual_mm, 1), "annual_in": round(annual_mm / MM_PER_IN, 1),
            "months_mm": [round(v, 1) for v in months_mm],
            "warm_share": round(warm / annual_mm, 3) if annual_mm > 0 else None,
            "wettest": order[-1], "driest": order[0]}


def clause(lat, lon, band_in=None) -> str:
    """Appended to the rainfall line. `band_in` is the 1981–2010 band figure
    the line already reports, so the two periods sit side by side."""
    v = at(lat, lon)
    if v is None:
        return ""
    m = meta()
    months = v["months_mm"]
    w3 = sorted(range(12), key=lambda k: -months[k])[:3]
    w3.sort()
    def mi(k):                                                          # month in inches, one decimal
        return f"{months[k] / MM_PER_IN:.1f}"
    moved = ""
    if band_in is not None:
        try:
            d = v["annual_in"] - float(band_in)
            if abs(d) >= 1.0:
                moved = (f" — {abs(d):.0f} in {'more' if d > 0 else 'less'} than the 1981–2010 band the line opens with, "
                         "and neither figure is corrected to the other")
        except (TypeError, ValueError):
            moved = ""
    return (f"; PRISM's 1991–2020 normal at this centroid's 4 km cell is {v['annual_in']:.1f} in a year{moved}; "
            f"{v['warm_share'] * 100:.0f}% of it falls May–October, the wettest months are "
            f"{', '.join(MONTH_NAMES[k] for k in w3)} ({', '.join(mi(k) for k in w3)} in) and the driest is "
            f"{MONTH_NAMES[v['driest']]} ({mi(v['driest'])} in) (PRISM Climate Group, Oregon State University, "
            f"{m.get('period', '1991-2020')} normals, published {m.get('published') or 'undated'}, read "
            f"{m.get('retrieved') or 'undated'}) — a 30-year mean over a 4 km cell, not a measurement at the parcel, "
            "not a forecast and not recharge")
