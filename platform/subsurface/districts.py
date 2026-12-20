"""Groundwater conservation districts round a scene (brief section 19): which district the property lies in, and each
district's boundary within a radius, drawn on the ground in the scene's own frame (so the county and basin overviews,
drawn in the same frame, sit over them). From TCEQ's layer of the districts, data/overlays/gcd.geojson, read from its
map service on 2026-11-06 by the water work (gcd.meta.json says the layer's newest boundary change).

A boundary as TCEQ's layer draws it: not a survey, and districts change by election and statute. Which rules apply to
a well is the district's to say; what a district's rules say about oilfield water is the water work's
(platform/etl/districtoilfield.py), read in the integration's Water tab, not here. A place no district's polygon covers
is said to be outside every district on the layer, never "unregulated": the Commission's and TCEQ's rules still apply.
"""

from __future__ import annotations

import functools
import json
import math
import os
import threading

from . import geodesy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PATH = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
META = os.path.join(ROOT, "data", "overlays", "gcd.meta.json")
MI_FT = 5280.0
RADIUS_MI = 20.0
MAX_MI = 60.0
DRAW_TOLERANCE_FT = 50.0   # the lines are thinned this far for drawing only; distances use the layer as held
BEARINGS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
KEEP = {"SHORTNAM": "name", "DIST_NUM": "number", "EST_DATE": "established", "BNDTYPE": "boundary_type",
        "SQMILES": "square_miles", "CNTIESNUM": "counties", "GCD_HOME_1": "home_page"}
IS_NOT = ("TCEQ's drawing of each district's boundary, not a survey; which rules apply to a well is the district's to "
          "say, and a place outside every district on the layer is still under the Commission's and TCEQ's rules")


_LOCK = threading.Lock()
_HELD: list = []


def _load() -> list:
    """[(properties kept, geometry)] for every district on the layer, read once a process under a lock (the portal
    warms it at start, so no request waits); [] where the layer is not held."""
    if not _HELD:
        with _LOCK:
            if not _HELD:
                _HELD.append(_read())
    return _HELD[0]


def _read() -> list:
    from shapely.geometry import shape

    try:
        with open(PATH, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return []
    out = []
    for f in d.get("features") or []:
        p = f.get("properties") or {}
        g = shape(f["geometry"])
        if g.is_empty:
            continue
        if not g.is_valid:
            g = g.buffer(0)
        out.append(({v: p.get(k) for k, v in KEEP.items()}, g))
    return out


@functools.lru_cache(maxsize=1)
def meta() -> dict:
    try:
        with open(META, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def bearing(x: float, y: float) -> str:
    ang = (math.degrees(math.atan2(x, y)) + 360.0) % 360.0
    return BEARINGS[int((ang + 22.5) // 45) % 8]


def _pieces(g) -> list:
    """The line strings in a geometry, however nested."""
    if g.is_empty:
        return []
    if g.geom_type in ("LineString", "LinearRing"):
        return [g]
    out = []
    for part in getattr(g, "geoms", []):
        out.extend(_pieces(part))
    return out


def districts_in(features: list, frame: geodesy.Frame, within_mi: float, prop_rings: list | None = None,
                 tol_ft: float = DRAW_TOLERANCE_FT) -> list:
    """The districts whose polygons reach the square of within_mi round the frame's origin: each with whether it holds
    the origin, the share of the property's polygon it holds, the nearest point of its boundary from the origin (feet
    and a compass point), and its boundary inside the square as lines in the frame's feet."""
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely.ops import nearest_points

    half = within_mi * MI_FT
    lon_a, lat_a = frame.to_geo(-half, -half)
    lon_b, lat_b = frame.to_geo(half, half)
    square = box(lon_a, lat_a, lon_b, lat_b)
    centre = Point(frame.lon0, frame.lat0)
    prop = None
    if prop_rings:
        polys = [Polygon([frame.to_geo(x, y) for x, y in r]) for r in prop_rings if len(r) >= 3]
        polys = [p if p.is_valid else p.buffer(0) for p in polys]
        if polys:
            prop = polys[0]
            for p in polys[1:]:
                prop = prop.union(p)
    out = []
    for p, g in features:
        if not g.intersects(square):
            continue
        near = nearest_points(g.boundary, centre)[0]
        ex, ey = frame.to_local(near.x, near.y)
        lines = []
        for ls in _pieces(g.boundary.intersection(square)):
            pts = [frame.to_local(x, y) for x, y in ls.coords]
            if len(pts) < 2:
                continue
            thin = LineString(pts).simplify(tol_ft)
            lines.append([[round(x), round(y)] for x, y in thin.coords])
        share = None
        if prop is not None and prop.area > 0:
            share = round(prop.intersection(g).area / prop.area, 4)
        out.append({**p, "holds_centre": bool(g.contains(centre)), "property_share": share,
                    "edge_ft": round(math.hypot(ex, ey)), "edge_bearing": bearing(ex, ey), "lines": lines})
    out.sort(key=lambda r: (not r["holds_centre"], r["edge_ft"]))
    return out


def at_point(lat: float, lon: float) -> list[str]:
    """The districts whose polygons hold a point on TCEQ's layer, by name; [] outside them all or without the layer."""
    from shapely.geometry import Point

    p = Point(lon, lat)
    return [props["name"] for props, g in _load() if g.contains(p)]


def for_scene(sc: dict, within_mi: float = RADIUS_MI) -> dict:
    """The districts round a scene, the one or ones the property lies in first, with the layer's vintage."""
    fr = sc["frame"]
    frame = geodesy.Frame(float(fr["lat0"]), float(fr["lon0"]))
    feats = _load()
    m = meta()
    if not feats:
        return {"held": False, "why": "TCEQ's district layer is not held on this machine", "districts": [],
                "is_not": IS_NOT}
    rings = [b["rings"] for b in sc.get("boundaries") or [] if b.get("kind") == "survey"]
    rings = rings[0] if rings else None
    ds = districts_in(feats, frame, within_mi, rings)
    holding = [d["name"] for d in ds if d["holds_centre"]]
    on_prop = [{"name": d["name"], "share": d["property_share"]} for d in ds if d["property_share"]]
    return {"held": True, "within_mi": within_mi, "lies_in": holding, "property": on_prop,
            "outside_every_district": not holding, "districts": ds,
            "source": (m.get("source") or "TCEQ, Groundwater Conservation Districts") + ", as read "
            + str(m.get("retrieved") or (m.get("read_at") or "")[:10]),
            "vintage": m.get("vintage"), "is_not": IS_NOT}
