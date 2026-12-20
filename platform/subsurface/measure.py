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


PLACE_IS_NOT = ("research measurements: the depth below the scene's ground, whose elevation is the median of the filed "
                "elevations (no terrain model is held); the unit and its thickness from the interpolated tops of the "
                "wells nearby, never a log pick; the tract from the survey drawing, which says nothing of ownership")


def place(sc: dict, x, y, z, tracts: list | None = None, well: dict | None = None) -> dict:
    """Where a point lies (brief section 11): its elevation and depth below the scene's ground (and below its well's
    filed ground where it was picked on a well), inside or outside the property and the distance in plan to its
    edge, the survey drawing's tract by number, and the unit it falls in against the interpolated tops, with that
    unit's thickness there."""
    from shapely.geometry import Point, Polygon

    from . import formations as F, screen as SCR

    def num(v, what):
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{what} is a number of feet") from None
        if not math.isfinite(f) or abs(f) > 200000:
            raise ValueError(f"{what} lies within 200,000 ft of the scene's origin")
        return f

    px, py, pz = num(x, "the point's easting"), num(y, "the point's northing"), num(z, "the point's elevation")
    ground = sc.get("ground_ft")
    out: dict = {"point": {"x": round(px, 1), "y": round(py, 1), "elevation_ft": round(pz, 1)},
                 "below_scene_ground_ft": None if ground is None else round(ground - pz, 1),
                 "ground_basis": sc.get("ground_basis")}
    sz = ((well or {}).get("surface") or {}).get("z")
    if well and sz is not None:
        out["well"] = {"api": well["api"], "its_ground_ft": sz, "below_its_ground_ft": round(sz - pz, 1)}
    pt = Point(px, py)
    prop = next((b for b in sc.get("boundaries") or [] if b.get("kind") == "survey" and b.get("rings")), None)
    out["property"] = None
    if prop:
        poly = Polygon(prop["rings"][0], prop["rings"][1:]).buffer(0)
        out["property"] = {"inside": bool(poly.covers(pt)), "edge_ft": round(boundary_distance((px, py), prop["rings"]),
                                                                               1)}
    out["tract"] = next((SCR.tract_label(t) for t in tracts or []
                         if t.get("ring") and Polygon(t["ring"]).buffer(0).covers(pt)), None)
    surfaces = (sc.get("formations") or {}).get("surfaces") or {}
    b = F.bench_at(pz, px, py, surfaces) if surfaces else {"unit": None, "why": "no formation surfaces are held here"}
    if b.get("unit") and b.get("next_top_subsea_ft") is not None:
        b["thickness_ft"] = round(b["top_subsea_ft"] - b["next_top_subsea_ft"], 1)
        b["thickness_basis"] = ("between the interpolated tops here (an isopach of the tops filed nearby), not a "
                                "measured thickness")
    out["unit"] = b
    out["is_not"] = PLACE_IS_NOT
    return out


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
