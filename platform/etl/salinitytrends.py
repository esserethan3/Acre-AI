"""Chloride and dissolved solids over time in the water wells near a parcel — the `salinity_trend` site line, read at
render time from data/water/salinity_trends.json (build_salinity_trends.py, over TWDB's groundwater database).

The line reports the wells within 3 mi of the centroid sampled for chloride or dissolved solids on two or more dates at
least three years apart: how many, how many of them rising (the latest result at least half again the first and 100
mg/L above it), and the nearest rising well with its state well number, aquifer, depth and both results with their
dates. Where none is rising it says so, with the count.

WHAT IT IS NOT. A cause, or a finding about any site: a rise can come from oilfield brine, from pumping that draws in
saltier water, from a failed casing or from a first sample taken at another depth. It is a reason to read the well's
record. And it is the wells TWDB sampled, which are not the parcel's.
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
PATH = os.path.join(ROOT, "data", "water", "salinity_trends.json")
MILE_M = 1609.344
RADIUS_MI = 3.0
LABEL = {"chloride": "chloride", "tds": "dissolved solids"}


@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    """(meta, {well: record}, the wells in the order filed)."""
    if not os.path.exists(PATH):
        return {}, {}, []
    d = packedrows.load(PATH, "wells", at=("lat", "lon"))
    wells = d.get("wells") or {}
    return d.get("meta") or {}, wells, list(wells)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def near(lat, lon, radius_m: float = RADIUS_MI * MILE_M):
    """[(metres, well number, record), ...] nearest first; None without the store or a point."""
    m, wells, names = _load()
    if not m:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    box = packedrows.close(wells, la, lo, dlat, dlon)
    if not box:
        return []
    d = pointgrid.distances_m(la, lo, wells.at["lat"][box], wells.at["lon"][box])
    out = sorted((di, names[i]) for di, i in zip(d.tolist(), box) if di < radius_m)
    return [(di, k, wells[k]) for di, k in out]


def _rising(v: dict) -> list:
    return [p for p in ("chloride", "tds") if v.get(p) and v[p][9]]


def clause(lat, lon) -> str | None:
    """The salinity_trend line, or None without the store, a point or a sampled well within 3 mi."""
    ws = near(lat, lon)
    if not ws:
        return None
    rising = [(d, k, v) for d, k, v in ws if _rising(v)]
    n, r = len(ws), len(rising)
    sp = sum(1 for _d, _k, v in ws if v.get("spring"))
    which = (("rising" if r else "not rising") if n == 1 else f"{r:,} of them rising" if r else "none of them rising")
    what = (("spring" if sp else "well") if n == 1 else
            "wells and springs" + (" (one of them a spring)" if sp == 1 else f" ({sp:,} of them springs)") if sp else "wells")
    head = (f"salinity over time in water wells and springs within {RADIUS_MI:g} mi (TWDB groundwater database): {n:,} "
            f"{what} sampled for chloride or dissolved solids on dates at least three years apart, "
            f"{which} (rising: the latest result at least half again the first and 100 mg/L above it)")
    if not rising:
        return head + " — what TWDB's samples show over time, not a cause or a finding about any site"
    d, k, v = rising[0]
    bits = []
    for p in _rising(v):
        a = v[p]
        bits.append(f"{LABEL[p]} {a[1]:,.0f} mg/L on {a[0]} to {a[4]:,.0f} on {a[3]} ({a[6]} sample dates)")
    where = ", ".join(x for x in (v.get("aquifer") and f"{v['aquifer']}",
                                  v.get("depth_ft") and f"{v['depth_ft']:,.0f} ft deep") if x)
    return (head + f" — the nearest rising: state well {k}" + (", a spring," if v.get("spring") else "") +
            f" at {d / MILE_M:.1f} mi" + (f" ({where})" if where else "") +
            ": " + "; ".join(bits) + " — what TWDB's samples show over time, not a cause: a rise can come from brine reaching "
            "the aquifer, from pumping that draws in saltier water, from a failed well casing or from a sample taken at "
            "another depth")
