"""Measurements on the scene's true geometry: never on the drawing's vertical exaggeration.

Every function takes local-frame feet (x east, y north, z elevation) and returns feet. A path is a list of [x, y, z]
vertices joined by straight segments; a curve built by minimum curvature is sampled finely enough (every 5 degrees of
the build) that a chord differs from the arc by under a foot. Separation between two paths is the exact minimum over
every pair of segments (segment to segment, not vertex to vertex).

These are research and screening measurements. A minimum separation between two class B paths is indicative only:
the paths are constructions, and nothing here is anti-collision analysis or an engineering design.
"""

from __future__ import annotations

import math


def dist3(a, b) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def dist2(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def length(path) -> float:
    return sum(dist3(path[k - 1], path[k]) for k in range(1, len(path)))


def _clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def segment_distance(p1, q1, p2, q2) -> tuple[float, list[float], list[float]]:
    """The shortest distance between segments p1-q1 and p2-q2 in three dimensions, and the closest points on each
    (the standard closest-points construction, with the degenerate cases of a point or parallel segments)."""
    d1 = [q - p for p, q in zip(p1, q1)]
    d2 = [q - p for p, q in zip(p2, q2)]
    r = [a - b for a, b in zip(p1, p2)]
    a = sum(x * x for x in d1)
    e = sum(x * x for x in d2)
    f = sum(x * y for x, y in zip(d2, r))
    eps = 1e-12
    if a <= eps and e <= eps:
        return dist3(p1, p2), list(p1), list(p2)
    if a <= eps:
        s, t = 0.0, _clamp(f / e)
    else:
        c = sum(x * y for x, y in zip(d1, r))
        if e <= eps:
            t, s = 0.0, _clamp(-c / a)
        else:
            b = sum(x * y for x, y in zip(d1, d2))
            den = a * e - b * b
            s = _clamp((b * f - c * e) / den) if den > eps else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t, s = 0.0, _clamp(-c / a)
            elif t > 1.0:
                t, s = 1.0, _clamp((b - c) / a)
    c1 = [p + s * d for p, d in zip(p1, d1)]
    c2 = [p + t * d for p, d in zip(p2, d2)]
    return dist3(c1, c2), c1, c2


def min_separation(path_a, path_b) -> dict | None:
    """The minimum three-dimensional distance between two paths, with where it falls on each."""
    if len(path_a) < 2 or len(path_b) < 2:
        return None
    best = None
    for i in range(1, len(path_a)):
        for j in range(1, len(path_b)):
            d, ca, cb = segment_distance(path_a[i - 1], path_a[i], path_b[j - 1], path_b[j])
            if best is None or d < best[0]:
                best = (d, ca, cb)
    if best is None:
        return None
    d, ca, cb = best
    return {
        "distance_ft": d,
        "horizontal_ft": dist2(ca, cb),
        "vertical_ft": abs(ca[2] - cb[2]),
        "at_a": ca,
        "at_b": cb,
    }


def footage_inside(path, rings) -> dict:
    """How much of a path's plan-view length lies inside a polygon (its rings in the same frame), and how much of its
    three-dimensional length lies under it. The 2D length is what a landman means by footage under a tract."""
    from shapely.geometry import LineString, Polygon

    if len(path) < 2 or not rings:
        return {"plan_ft": 0.0, "along_hole_ft": 0.0}
    from shapely.geometry import Point

    poly = Polygon(rings[0], rings[1:]).buffer(0)
    plan = along = 0.0
    for k in range(1, len(path)):
        a, b = path[k - 1], path[k]
        L3 = dist3(a, b)
        L2 = math.hypot(b[0] - a[0], b[1] - a[1])
        if L2 <= 1e-9:  # a vertical stretch: no plan length; all of it under, or none
            if poly.contains(Point(a[0], a[1])):
                along += L3
            continue
        inside = LineString([(a[0], a[1]), (b[0], b[1])]).intersection(poly).length
        plan += inside
        along += L3 * inside / L2
    return {"plan_ft": plan, "along_hole_ft": along}


def boundary_distance(point, rings) -> float:
    """From a point to a polygon's boundary in plan view (zero on the boundary)."""
    from shapely.geometry import Point, Polygon

    return Polygon(rings[0], rings[1:]).exterior.distance(Point(point[0], point[1]))


def lateral_spacing(a: dict, b: dict) -> dict | None:
    """Two horizontals' spacing: heel to heel, toe to toe, and the perpendicular distance between their laterals at
    the middle of their overlap, in plan and in depth. None where either lacks a heel and a toe."""
    if not (a.get("heel") and a.get("toe") and b.get("heel") and b.get("toe")):
        return None
    ha, ta, hb, tb = ([w["x"], w["y"], w["z"]] for w in (a["heel"], a["toe"], b["heel"], b["toe"]))
    ux, uy = ta[0] - ha[0], ta[1] - ha[1]
    L = math.hypot(ux, uy)
    if L <= 0:
        return None
    ux, uy = ux / L, uy / L
    proj = lambda p: ((p[0] - ha[0]) * ux + (p[1] - ha[1]) * uy, -(p[0] - ha[0]) * uy + (p[1] - ha[1]) * ux)
    sb0, nb0 = proj(hb)
    sb1, nb1 = proj(tb)
    lo, hi = max(0.0, min(sb0, sb1)), min(L, max(sb0, sb1))
    out = {
        "heel_to_heel_ft": dist3(ha, hb),
        "toe_to_toe_ft": dist3(ta, tb),
        "vertical_ft": abs((ha[2] + ta[2]) / 2 - (hb[2] + tb[2]) / 2),
    }
    if hi > lo and abs(sb1 - sb0) > 1e-9:
        mid = (lo + hi) / 2.0
        f = (mid - sb0) / (sb1 - sb0)
        out["plan_spacing_ft"] = abs(nb0 + f * (nb1 - nb0))
        out["overlap_ft"] = hi - lo
        a_dir = math.degrees(math.atan2(ux, uy))
        bx, by = tb[0] - hb[0], tb[1] - hb[1]
        out["angle_between_deg"] = abs(((math.degrees(math.atan2(bx, by)) - a_dir + 90) % 180) - 90)
    else:
        out["overlap_ft"] = 0.0
    return out
