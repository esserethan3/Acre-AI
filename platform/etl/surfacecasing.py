"""A bound on how deep usable-quality water reaches near a tract, read from oil and gas wells' surface casing — the
`usable_water_bound` site line, read at render time.

    casing   data/water/surface_casing.json.gz (build_surface_casing.py): the surface-casing shoe of every well completed
             since 2014 whose casing record shows one, placed at its surface hole (layer 9 of the RRC GIS viewer for a
             horizontal or directional well, the bottom spot for a vertical one)

Statewide Rule 13 has surface casing reach the protection depth the Groundwater Advisory Unit names for a well and stop
within 200 ft below it unless the district director approves deeper (16 TAC §3.13(b)(1)(B)(i)). Read well by well, a shoe
puts that protection depth between shoe − 200 ft and the shoe where the well stands. The line reports the wells within
2 mi: how many and when completed, their median shoe and spread, the nearest, the median well's reading, the shallowest
shoe where it sits more than 200 ft above the median, and a note when the shoes spread wider than the rule's 200 ft.

WHAT IT IS NOT. A bound read from casing records, not a Groundwater Advisory Unit determination. The district director can
approve more surface casing than specified for well control by field or area, and less only well by well (§3.13(b)(1)(H)),
so a shoe's no-deeper-than edge holds more widely than its shoe − 200 ft edge. The protection depth can take in brackish or
salt zones tied to usable-quality water (§3.13(a)(2)(C)), so it is not the base of usable-quality water either. A shoe
answers to the determination in force when its well was drilled, and RRC's Permian Basin Disposal Well Review says a
determination can deepen after that ("if the BUQW determination has deepened since the time of drilling for an offset
well in the AOR, the modern, deeper BUQW depth is the assumed protection depth"). Depths are as the operator reported
them. No operator or lease is read.
"""
from __future__ import annotations

import functools
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "surface_casing.json.gz")
RADIUS_MI = 2.0
RULE_FT = 200


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {column: numpy array}); ({}, {}) without the store."""
    if not os.path.exists(PATH):
        return {}, {}
    import numpy as np
    # lat and lon are degrees x position_scale: 10^8 since round 9, step 80 (beyond int32), 10^5 before
    width = {"api": np.int32, "lat": np.int64, "lon": np.int64, "shoe": np.int32, "year": np.int16, "surface_point": np.int8}
    d = packedrows.load(PATH, *width, numbers=True)
    cols = {k: packedrows.whole(d.get(k, []), t) for k, t in width.items()}
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)
    cols["lat_deg"] = cols["lat"] / s                                     # float64: float32 would lose the eighth decimal
    cols["lon_deg"] = cols["lon"] / s
    return d.get("meta") or {}, cols


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def within(lat, lon, radius_m: float):
    """(indices, metres) of the wells inside the radius, nearest first; None without the store or a point."""
    m, c = _load()
    if not m:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    import numpy as np
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN          # a box that always reaches the ring (round 7, step 62)
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    box = np.nonzero((np.abs(c["lat_deg"] - la) <= dlat) & (np.abs(c["lon_deg"] - lo) <= dlon))[0]
    if not len(box):
        return box, np.asarray([], dtype=float)
    dist = pointgrid.distances_m(la, lo, c["lat_deg"][box], c["lon_deg"][box])   # along the GRS80 ellipsoid
    keep = dist < radius_m
    idx, dist = box[keep], dist[keep]
    order = np.argsort(dist, kind="stable")
    return idx[order], dist[order]


def summary(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{n, median, shallowest, deepest, p10, p90, years, nearest: {mi, shoe, year}} for the wells within the radius; None
    without the store, {'n': 0} with none near."""
    hit = within(lat, lon, radius_mi * MILE_M)
    if hit is None:
        return None
    idx, dist = hit
    if not len(idx):
        return {"n": 0}
    import numpy as np
    _m, c = _load()
    shoes, years = c["shoe"][idx], c["year"][idx]
    return {"n": int(len(idx)), "median": int(round(float(np.median(shoes)))), "shallowest": int(shoes.min()),
            "deepest": int(shoes.max()),
            "p10": int(round(float(np.percentile(shoes, 10)))), "p90": int(round(float(np.percentile(shoes, 90)))),
            "years": (int(years.min()), int(years.max())),
            "nearest": {"mi": float(dist[0]) / MILE_M, "shoe": int(shoes[0]), "year": int(years[0])}}


def _ft(v: int) -> str:
    return f"{v:,} ft"


def _span(a: int, b: int) -> str:
    return _ft(a) if a == b else f"{a:,}–{b:,} ft"


def _bracket(shoe: int) -> str:
    edge = max(0, shoe - RULE_FT)
    return f"about {_span(edge, shoe)}" if edge else f"the surface to about {_ft(shoe)}"


def clause(lat, lon) -> str | None:
    if lat is None or lon is None:
        return None
    s = summary(lat, lon)
    if not s or not s["n"]:
        return None
    n, med, low, deep = s["n"], s["median"], s["shallowest"], s["deepest"]
    y0, y1 = s["years"]
    nb = s["nearest"]
    when = f"in {y0}" if y0 == y1 else f"{y0}–{y1}"
    if n == 1:
        shoes = f"at {_ft(med)}, {nb['mi']:.1f} mi away"
        reading = f"{_bracket(med)} where that well stands"
    else:
        spread = (f"{_span(s['p10'], s['p90'])} for the middle 80%, {_span(low, deep)} in all" if n >= 10
                  else f"{_span(low, deep)} in all")
        shoes = f"at a median {_ft(med)} ({spread}), the nearest {nb['mi']:.1f} mi away at {_ft(nb['shoe'])}"
        reading = f"{_bracket(med)} for the median well"
        if low < med - RULE_FT:
            reading += f" and no deeper than {_ft(low)} where the shallowest stands"
        wide = (s["p90"] - s["p10"]) if n >= 10 else (deep - low)
        if wide > RULE_FT:
            reading += (f"; {'the middle 80% spans' if n >= 10 else 'the shoes span'} more than the rule's 200 ft, so "
                        "these wells did not all case to one depth by the plain rule")
    m0 = meta()
    return (f"usable-water bound from surface casing: {n:,} well{'s' if n != 1 else ''} completed {when} within "
            f"{RADIUS_MI:g} mi of the centroid set surface casing {shoes}; Statewide Rule 13 has surface casing reach the "
            "protection depth the Railroad Commission's Groundwater Advisory Unit names for a well and stop within 200 ft "
            "below it without the district director's approval, so a shoe puts that depth between shoe − 200 ft and the "
            f"shoe: {reading} (16 TAC §3.13(b)(1)(B)(i); RRC Wellbore Casing on the Texas Open Data Portal with surface "
            f"points from the RRC GIS viewer, read {m0.get('retrieved') or 'undated'}) — a bound from Statewide Rule 13, not "
            "a Groundwater Advisory Unit determination: more casing for well control can be approved by field or area but "
            "less only well by well (§3.13(b)(1)(H)), so the no-deeper-than edge holds more widely than the other; the "
            "protection depth can take in brackish or salt zones tied to usable-quality water (§3.13(a)(2)(C)); a shoe answers "
            "to the determination in force when its well was drilled, which RRC's Permian disposal review notes can deepen "
            "later; and depths are as reported, from the kelly bushing or the ground")
