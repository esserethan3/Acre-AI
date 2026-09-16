"""A bucket grid over a list of points for the render-time "nearest within a
radius" lookups the water layers share (PWS sources, outfalls, groundwater
contamination cases). Each layer module keeps its own file, meaning and
site line; this only finds the points.
"""
from __future__ import annotations

import math

EARTH_M = 6_371_008.8
MILE_M = 1609.344
CELL = 0.1                      # degrees


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def grid(points: list) -> dict:
    """{(row, col): [index]} over points carrying lat and lon."""
    g: dict = {}
    for i, p in enumerate(points):
        try:
            g.setdefault((int(math.floor(p["lat"] / CELL)), int(math.floor(p["lon"] / CELL))), []).append(i)
        except (KeyError, TypeError, ValueError):
            continue
    return g


def within(points: list, g: dict, lat, lon, radius_m: float) -> list:
    """[(index, metres)] for every point inside the radius, nearest first;
    [] for bad coordinates."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    if not (math.isfinite(la) and math.isfinite(lo)):
        return []
    span = int(math.ceil(radius_m / (111_320.0 * CELL))) + 1
    r0, c0 = int(math.floor(la / CELL)), int(math.floor(lo / CELL))
    out = []
    for r in range(r0 - span, r0 + span + 1):
        for c in range(c0 - span, c0 + span + 1):
            for i in g.get((r, c), ()):
                p = points[i]
                d = haversine_m(la, lo, p["lat"], p["lon"])
                if d < radius_m:
                    out.append((i, d))
    out.sort(key=lambda t: t[1])
    return out
