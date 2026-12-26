"""USGS ShakeMap estimates of the shaking at the parcel — the `shaking` site line, beside the seismicity row in the oilfield
lens's disposal part, at render time.

    data/water/shakemaps.json.gz (build_shakemaps.py): every earthquake of magnitude 4 or more in and near Texas since
    2000 whose ShakeMap reaches Texas, each with ShakeMap's MMI grid (1/60 degree)

The line speaks where some event's ShakeMap estimates Modified Mercalli Intensity IV (light) or more at the centroid,
read off the grid by bilinear interpolation: the strongest — its intensity in Roman numerals with ShakeMap's own tenth,
the event's magnitude, date and place, and how far its epicentre lies from the centroid (GRS80, pointgrid) — then how
many events reached IV or more there, and how many V or more. An intensity's Roman numeral is ShakeMap's value rounded,
so IV runs from 3.5 to 4.5, and an interpolated value is taken to the billionth so that one on a bound is on it.

WHAT IT IS NOT. A model's estimate of the shaking at the centroid, from each event's magnitude, location, ground-motion
models and the stations that recorded it: not a measurement at the parcel, not a forecast of earthquakes to come, not a
judgment of damage to any building, and no attribution of any earthquake to injection or to anything else. Silent where
no ShakeMap estimates MMI IV at the centroid, or before the store is built.
"""
from __future__ import annotations

import functools
import math
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

PATH = os.path.join(ROOT, "data", "water", "shakemaps.json.gz")
SPEAK_FROM = 3.5                                                           # MMI IV, rounded from ShakeMap's tenth
ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X"}
NAME = {1: "not felt", 2: "weak", 3: "weak", 4: "light", 5: "moderate", 6: "strong", 7: "very strong", 8: "severe",
        9: "violent", 10: "extreme"}
IS_NOT = ("a model's estimate of the shaking at the centroid, not a measurement here, not a forecast, not a judgment of "
          "damage to any building, and no attribution of any earthquake to a cause")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """The store, its events kept packed and beside them the facts of each, without its grid's cells; {} without it."""
    if not os.path.exists(PATH):
        return {}
    facts: list = []
    d = packedrows.load(PATH, "events", each=lambda block: facts.extend(
        dict(e, grid={k: v for k, v in e["grid"].items() if k != "mmi10"}) for e in block))
    return {**d, "facts": facts} if d else d


@functools.lru_cache(maxsize=512)
def _grid_bytes(i: int) -> bytes:
    return bytes.fromhex(_load()["events"][i]["grid"]["mmi10"])


def reload() -> None:
    _load.cache_clear()
    _grid_bytes.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def mmi_at(g: dict, cells: bytes, lat: float, lon: float) -> float | None:
    """ShakeMap's MMI at a point, by bilinear interpolation between the four grid nodes around it; None off the grid.
    Written from the south-west node by its differences to the other three, so that four nodes of one value give that
    value exactly, and taken to the billionth: four nodes of 3.5 give MMI IV, never 3.499999999999999 and III."""
    fx, fy = (lon - g["x0"]) / g["dx"], (lat - g["y0"]) / g["dy"]
    nx, ny = g["nx"], g["ny"]
    eps = 1e-6                                                  # a point on the grid's edge, give or take the float
    if not (-eps <= fx <= nx - 1 + eps and -eps <= fy <= ny - 1 + eps):
        return None
    fx, fy = min(max(fx, 0.0), nx - 1.0), min(max(fy, 0.0), ny - 1.0)
    i, j = min(int(math.floor(fx)), nx - 2), min(int(math.floor(fy)), ny - 2)
    t, u = fx - i, fy - j
    v00, v10 = cells[j * nx + i], cells[j * nx + i + 1]
    v01, v11 = cells[(j + 1) * nx + i], cells[(j + 1) * nx + i + 1]
    return round((v00 + t * (v10 - v00) + u * (v01 - v00) + t * u * (v11 - v10 - v01 + v00)) / 10.0, 9)


def at(lat, lon) -> list[tuple[float, dict]]:
    """[(MMI at the point, event)] for every event whose grid covers it, the strongest first."""
    d = _load()
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    out = []
    for i, e in enumerate(d.get("facts") or []):
        g = e["grid"]
        if not (g["x0"] - 1e-6 <= lo <= g["x0"] + g["dx"] * (g["nx"] - 1) + 1e-6
                and g["y0"] - 1e-6 <= la <= g["y0"] + g["dy"] * (g["ny"] - 1) + 1e-6):
            continue
        v = mmi_at(g, _grid_bytes(i), la, lo)
        if v is not None:
            out.append((v, e))
    return sorted(out, key=lambda t: (-t[0], t[1]["time"]))


def roman(v: float) -> str:
    k = max(1, min(10, int(math.floor(v + 0.5))))
    return f"MMI {ROMAN[k]} ({NAME[k]}, {v:.1f})"


def _named(e: dict) -> str:
    """The event as ComCat places it: "the M5.4 of 2022-11-16 at Coalson Draw, Texas", "... 17 km NNE of Hermleigh, Texas"."""
    place = (e.get("place") or "").strip()
    place = re.sub(r"^\d{4}\s+", "", re.sub(r"\s+Earthquake$", "", place))
    where = (place if re.match(r"^\d+(\.\d+)? km [NSEW]{1,3} of ", place) else f"at {place}") if place else "unplaced"
    return f"the M{e['mag']:.1f} of {e['time'][:10]} {where}"


def clause(lat, lon) -> str | None:
    d = _load()
    if not d.get("events") or lat is None or lon is None:
        return None
    hits = at(lat, lon)
    if not hits or hits[0][0] < SPEAK_FROM:
        return None
    v, e = hits[0]
    km = pointgrid.distance_m(float(lat), float(lon), e["lat"], e["lon"]) / 1000.0
    n4 = sum(1 for x, _e in hits if x >= SPEAK_FROM)
    n5 = sum(1 for x, _e in hits if x >= 4.5)
    m = d["meta"]
    head = (f"shaking: of the {m['events']} earthquakes of M4 or more since {m['query']['starttime'][:4]} whose USGS "
            f"ShakeMap reaches Texas, the strongest shaking estimated at the centroid is {roman(v)}, from {_named(e)}, "
            f"its epicentre {km:,.1f} km away")
    tail = (f"; {n4} of them reached MMI IV or more here" + (f", {n5} V or more" if n5 else "")) if n4 > 1 else \
        "; the only one to reach MMI IV here"
    return f"{head}{tail} (USGS ShakeMap, read {m['retrieved']}) — {IS_NOT}"
