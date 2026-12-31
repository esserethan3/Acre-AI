#!/usr/bin/env python3
"""
tx_geom — stdlib-only GeoJSON thinning: simplify, cap, round, drop slivers.

Extracted from build_tx_map so the arithmetic can be tested on its own. There is
no shapely and no GDAL here on purpose. The engine is stdlib + PyYAML, and the
machine this actually runs on is a Windows box on Python 3.14, where fiona and
geopandas have no wheels at all — that wall is documented in
platform/docs/texas-map.md. Douglas-Peucker is forty lines; a GDAL dependency is
an afternoon of someone else's build errors.

Tolerances are given in METRES and converted to degrees at 111,320 m/deg. The
longitude axis is left unscaled, so at Texas latitudes an east-west tolerance is
really about cos(31 deg) = 0.86 of the number you asked for. That is a rounding
error against a 300 m simplification and not worth a projection to fix.
"""

from __future__ import annotations

M_PER_DEG = 111_320.0

# Attribute names that are plumbing, not data. Dropped from every popup: they
# cost bytes in a file the browser has to parse and tell a buyer nothing.
JUNK_FIELD = {
    "objectid", "object_id", "fid", "oid", "globalid", "global_id", "uniqueid",
    "shape", "shape_length", "shape__length", "shape_area", "shape__area",
    "st_area(shape)", "st_length(shape)", "se_anno_cad_data", "created_user",
    "created_date", "last_edited_user", "last_edited_date", "editor", "edit_date",
}


def _dp(pts: list, tol: float) -> list:
    """Douglas-Peucker, iterative. Recursion would blow the stack on a coastal
    ring with 40,000 vertices, and Texas has those.

    Closed rings are handled by the den == 0 branch rather than by special-casing
    them: when the first and last point coincide the segment has no direction, so
    "distance to the segment" degenerates to "distance to the start point". That
    picks the vertex furthest from the start, splits there, and the two halves
    are ordinary open segments. It falls out correctly instead of needing a
    separate code path.
    """
    n = len(pts)
    if n < 3:
        return list(pts)
    keep = [False] * n
    keep[0] = keep[n - 1] = True
    stack = [(0, n - 1)]
    tol2 = tol * tol
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        ax, ay = pts[i][0], pts[i][1]
        bx, by = pts[j][0], pts[j][1]
        dx, dy = bx - ax, by - ay
        den = dx * dx + dy * dy
        best, idx = -1.0, -1
        for k in range(i + 1, j):
            px, py = pts[k][0], pts[k][1]
            if den == 0.0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = ((px - ax) * dx + (py - ay) * dy) / den
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                cx, cy = ax + t * dx, ay + t * dy
                d = (px - cx) ** 2 + (py - cy) ** 2
            if d > best:
                best, idx = d, k
        if best > tol2:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [p for p, k in zip(pts, keep) if k]


def ring_area_m2(ring: list, lat: float) -> float:
    """Shoelace in degrees, scaled to square metres. Only used to decide whether
    a ring is too small to draw, so the cos(lat) approximation is plenty."""
    n = len(ring)
    if n < 3:
        return 0.0
    a = 0.0
    for i in range(n - 1):
        a += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    import math
    return abs(a) * 0.5 * (M_PER_DEG ** 2) * math.cos(math.radians(lat))


def _clean_ring(ring: list, tol_deg: float, min_area_m2: float, lat: float):
    """Simplify one ring, re-close it, and return None if what is left is not a
    polygon any more. A ring that simplifies to three points is a triangle of
    noise; drawing it is worse than dropping it because it reads as a real tract."""
    if len(ring) < 4:
        return None
    out = _dp(ring, tol_deg)
    if out[0] != out[-1]:
        out.append(out[0])
    if len(out) < 4:
        return None
    if min_area_m2 > 0 and ring_area_m2(out, lat) < min_area_m2:
        return None
    return out


def _round_pt(p, nd: int):
    return [round(p[0], nd), round(p[1], nd)]


def _signed(ring: list) -> float:
    """Twice what a ring encloses, in square degrees: over zero where it runs against the clock."""
    x, y = ring[0][0], ring[0][1]
    return sum((a[0] - x) * (b[1] - y) - (b[0] - x) * (a[1] - y) for a, b in zip(ring, ring[1:] + ring[:1]))


def _in_ring(x: float, y: float, ring: list) -> bool:
    odd = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            odd = not odd
    return odd


def _a_place_in(ring: list) -> tuple:
    """The middle of the widest stretch of a ring, about halfway up: no corner of it, which can lie on another ring."""
    ys = sorted({p[1] for p in ring})
    y = (ys[len(ys) // 2 - 1] + ys[len(ys) // 2]) / 2
    xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                for a, b in zip(ring, ring[1:] + ring[:1]) if (a[1] > y) != (b[1] > y))
    west, east = max(zip(xs[::2], xs[1::2]), key=lambda s: s[1] - s[0])
    return (west + east) / 2, y


def with_holes(polys: list) -> list:
    """The polygons of one shape, each hole in the polygon round it.

    An ArcGIS server that is asked for GeoJSON can write every ring of a shape of several pieces as a polygon of its
    own, the holes too: 653 of them in 95 of TxDOT's towns. As a polygon of its own a hole is read as land. Its
    direction still tells it: in Esri's shapes the rings round land run one way and the rings round holes the other.
    So a ring that runs against the shape's largest one, which is always round land, and that lies on land, is a hole
    in the smallest polygon round it. One that lies on none is land that was drawn the other way round, and stays."""
    sizes = [_signed(p[0]) if p and len(p[0]) > 3 else 0.0 for p in polys]
    way = max(sizes, key=abs, default=0.0)
    out = {k: list(p) for k, p in enumerate(polys)}
    for k, size in enumerate(sizes):
        if size * way >= 0 or len(polys[k]) > 1:
            continue
        x, y = _a_place_in(polys[k][0])
        land = [j for j, other in enumerate(sizes) if other * way > 0 and abs(other) > abs(size)
                and _in_ring(x, y, polys[j][0]) and not any(_in_ring(x, y, hole) for hole in polys[j][1:])]
        if land:
            out[min(land, key=lambda j: abs(sizes[j]))].append(out.pop(k)[0])
    return list(out.values())


def simplify_geometry(geom: dict | None, tol_m: float, nd: int = 5,
                      min_area_m2: float = 0.0) -> dict | None:
    """Simplify + round a GeoJSON geometry. Returns None when nothing survives.

    Z values are dropped. StratMap parcels are MultiPolygon Z and that third
    ordinate is dead weight in a browser -- it is carried through every fetch and
    every parse to be ignored by the renderer.
    """
    if not geom:
        return None
    t = geom.get("type")
    c = geom.get("coordinates")
    if not t or c is None:
        return None
    tol_deg = tol_m / M_PER_DEG

    if t == "Point":
        return {"type": "Point", "coordinates": _round_pt(c, nd)}
    if t == "MultiPoint":
        pts = [_round_pt(p, nd) for p in c]
        return {"type": "MultiPoint", "coordinates": pts} if pts else None

    lat = _first_lat(geom) or 31.0

    if t in ("LineString", "MultiLineString"):
        lines = [c] if t == "LineString" else c
        out = []
        for ln in lines:
            s = _dp(ln, tol_deg) if tol_deg > 0 else list(ln)
            if len(s) >= 2:
                out.append([_round_pt(p, nd) for p in s])
        if not out:
            return None
        return ({"type": "LineString", "coordinates": out[0]} if len(out) == 1
                else {"type": "MultiLineString", "coordinates": out})

    if t in ("Polygon", "MultiPolygon"):
        polys = [c] if t == "Polygon" else with_holes(c)
        out = []
        for poly in polys:
            rings = []
            for i, ring in enumerate(poly):
                r = _clean_ring(ring, tol_deg, min_area_m2 if i == 0 else 0.0, lat)
                if r is None:
                    if i == 0:      # outer ring gone -> the whole polygon goes
                        rings = []
                        break
                    continue        # a dropped hole is survivable
                rings.append([_round_pt(p, nd) for p in r])
            if rings:
                out.append(rings)
        if not out:
            return None
        return ({"type": "Polygon", "coordinates": out[0]} if len(out) == 1
                else {"type": "MultiPolygon", "coordinates": out})
    return None


def _first_lat(geom: dict):
    c = geom.get("coordinates")
    while isinstance(c, list) and c:
        if isinstance(c[0], (int, float)):
            return c[1] if len(c) > 1 else None
        c = c[0]
    return None


def bbox(geom: dict | None):
    """[minlon, minlat, maxlon, maxlat], or None."""
    if not geom:
        return None
    xs, ys = [], []

    def walk(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            xs.append(c[0])
            ys.append(c[1])
        elif isinstance(c, list):
            for x in c:
                walk(x)

    walk(geom.get("coordinates"))
    if not xs:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def count_points(geom: dict | None) -> int:
    if not geom:
        return 0
    n = 0

    def walk(c):
        nonlocal n
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            n += 1
        elif isinstance(c, list):
            for x in c:
                walk(x)

    walk(geom.get("coordinates"))
    return n


def bbox_area(bb) -> float:
    return 0.0 if not bb else (bb[2] - bb[0]) * (bb[3] - bb[1])


def _blank(v) -> bool:
    """Empty by any reasonable reading. CAD exports are full of fields that are
    technically present and carry nothing -- a single space, a tab, the string
    'None' where an export wrote a Python repr. Testing against a tuple of exact
    values misses all of those, and each one becomes a popup row that takes up a
    line to say nothing."""
    if v is None:
        return True
    if isinstance(v, str):
        return v.strip() in ("", "None", "null", "NULL", "<Null>")
    return False


def thin_props(props: dict | None, priority: list, limit: int) -> dict:
    """Keep the fields worth showing, in a stable order.

    Priority names first (matched case-insensitively, since STRATMAP ships
    OWNER_NAME and the GLO services ship Lease_Status), then whatever else is
    non-empty until the limit. Nulls and blanks are dropped rather than carried:
    a popup row reading "LESSEE: None" is worse than no row.
    """
    if not props:
        return {}
    low = {str(k).lower(): k for k in props}
    out, used = {}, set()
    for want in priority:
        k = low.get(want.lower())
        if k and k not in used:
            v = props.get(k)
            if not _blank(v):
                out[k] = v
                used.add(k)
    for k, v in props.items():
        if len(out) >= limit:
            break
        if k in used or str(k).lower() in JUNK_FIELD:
            continue
        if _blank(v):
            continue
        out[k] = v
    return out
