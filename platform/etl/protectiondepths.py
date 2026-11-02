"""The Railroad Commission's usable-quality water protection depths near a tract, well by well — read at render time and
said first on the `usable_water_bound` site line, ahead of the bound from surface casing.

    depths   data/water/protection_depths.json.gz (build_protection_depths.py): each well's WBFRESH intervals from RRC's
             Full Wellbore file — the top and bottom of each interval where usable-quality water must be protected, the
             date of the letter that set it, and whether field rules apply — placed at the well's surface hole, else
             its bottom spot

The line reports the wells within 2 mi that carry an interval: how many, the depth to which usable-quality water must be
protected at them (each well's deepest bottom; the median and range across the wells), the letters' dates, and the
nearest well's. Where the store is not built, or no such well lies within 2 mi, it says nothing and the casing bound
stands alone.

WHAT IT IS NOT. A protection depth is what the letter of its date found for that well: not today's determination (RRC's
Permian Basin Disposal Well Review says a determination can deepen after a well is drilled), not the base of fresh water,
and not a measurement of the aquifer. No operator or lease is read.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "protection_depths.json.gz")
MILE_M = 1609.344
RADIUS_MI = 2.0


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, [(lat, lon, api, intervals)]); ({}, []) without the store."""
    if not os.path.exists(PATH):
        return {}, []
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh) or {}
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)        # the store's own unit: 10^5 unless it says
    rows = [(la / s, lo / s, int(a), iv) for a, la, lo, iv in zip(d.get("api") or [], d.get("lat") or [], d.get("lon") or [],
                                                                      d.get("intervals") or []) if iv]
    return d.get("meta") or {}, rows


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _hav(la1, lo1, la2, lo2) -> float:
    return pointgrid.distance_m(la1, lo1, la2, lo2)        # along the GRS80 ellipsoid (round 7, step 62)


def summary(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{n, median, shallowest, deepest, letters: [first, last] or None, field_rules: n, nearest: {api, mi, base}} for the wells
    within the radius carrying an interval; None without the store or a point, or with no such well."""
    m, rows = _load()
    if not m or lat is None or lon is None:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    r = radius_mi * MILE_M
    dlat = r / pointgrid.M_PER_DEG_LAT_MIN
    dlon = r / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    near = []
    for wla, wlo, api, iv in rows:
        if abs(wla - la) <= dlat and abs(wlo - lo) <= dlon:
            d = _hav(la, lo, wla, wlo)
            if d < r:
                near.append((d, api, iv))
    if not near:
        return None
    near.sort()
    bases = [max(b for _t, b, _d, _f in iv) for _d0, _a, iv in near]
    dates = sorted(dt for _d0, _a, iv in near for _t, _b, dt, _f in iv if dt)
    d0, a0, iv0 = near[0]
    return {"n": len(near), "median": statistics.median(bases), "shallowest": min(bases), "deepest": max(bases),
            "letters": [dates[0][:4], dates[-1][:4]] if dates else None,
            "field_rules": sum(1 for _d0, _a, iv in near if any(f for _t, _b, _dt, f in iv)),
            "nearest": {"api": a0, "mi": d0 / MILE_M, "base": max(b for _t, b, _d, _f in iv0)}}


def _ft(v) -> str:
    return f"{int(round(v)):,} ft"


def _api(a: int) -> str:
    s = f"{a:08d}"
    return f"42-{s[:3]}-{s[3:]}"


def clause(lat, lon) -> str | None:
    s = summary(lat, lon)
    if not s:
        return None
    n, nb, m0 = s["n"], s["nearest"], meta()
    if n == 1:
        depth = f"to {_ft(nb['base'])} there"
    else:
        depth = (f"to a median {_ft(s['median'])} ({_ft(s['shallowest'])[:-3]}–{_ft(s['deepest'])} across the wells), the "
                 f"nearest, API {_api(nb['api'])} at {nb['mi']:.1f} mi, to {_ft(nb['base'])}")
    lt = s["letters"]
    when = ("" if not lt else f", by letters dated {lt[0]}" if lt[0] == lt[1] else f", by letters dated {lt[0]}–{lt[1]}")
    rules = (f"; field rules apply at {s['field_rules']:,} of them" if n > 1 and s["field_rules"] else
             "; field rules apply there" if s["field_rules"] else "")
    return (f"usable-water protection on file: {n:,} well{'s' if n != 1 else ''} within {RADIUS_MI:g} mi of the centroid "
            f"carr{'y' if n != 1 else 'ies'} the Railroad Commission's protection depths (the Full Wellbore file's WBFRESH "
            f"segment, read {m0.get('retrieved') or 'undated'}): usable-quality water to be protected {depth}{when}{rules} — "
            "what each letter found for its well: not today's determination, which can deepen, and not the base of fresh water")
