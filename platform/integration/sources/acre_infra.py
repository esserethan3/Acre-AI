"""Infrastructure near a tract's point, measured from the statewide layers the portal holds.

The layers are the portal's own copies under data/facilities (TxDOT roads, traffic counts and interchanges, rail,
airports, freight terminals, wind and solar projects, dams, restricted bridges), each with the date it was
retrieved, and the service territories in data/overlays read at the point. Distances are straight lines from the
tract's point (the centroid of its outline as the inventory draws it, since the outline itself is not held here),
never along a road, and never a statement of access, capacity or service. What is not held is said: transmission
lines, substations and pipelines are measured per parcel into the statewide parcel index, which is not here.
Names are of roads, railroads, airports and projects; dams are named only where their owners are public.
"""
from __future__ import annotations

import json
import math
import os
import sys

from .. import provenance as P

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FACILITIES = os.path.join(ROOT, "data", "facilities")
SOURCE = "acre.facilities"
MI_PER_DEG = 69.05
NEAREST = (("highways", "state or US highway", 3.0), ("rail", "rail line", 3.0),
           ("interchanges", "highway interchange", 3.0), ("airports", "public airport", 3.0),
           ("freight_terminals", "freight terminal", 6.0), ("aadt", "traffic count station", 1.5))
WITHIN = (("wind_turbines", "wind turbines", 5.0), ("solar_projects", "solar projects", 10.0),
          ("dams", "dams", 5.0), ("bridges", "restricted bridges", 10.0))
TERRITORIES = ("electric_territories", "ccn_water", "ccn_sewer", "pws_areas")
NOT_HELD = ("transmission lines and substations (HIFLD) and pipelines (the Railroad Commission's) are measured "
            "per parcel into the statewide parcel index, which is not on this machine")
NOTE = ("straight-line distances from the tract's point, not along a road; a feature's presence says nothing of "
        "access, capacity or service")

_ov = None
_meta: dict = {}


def _layers():
    global _ov
    if _ov is None:
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        import landoverlay
        _ov = landoverlay.Overlays(FACILITIES)
    return _ov


def _retrieved(layer: str) -> str | None:
    if layer not in _meta:
        try:
            with open(os.path.join(FACILITIES, f"{layer}.meta.json"), encoding="utf-8") as fh:
                m = json.load(fh)
            _meta[layer] = m.get("retrieved") or m.get("store_retrieved")
        except (OSError, ValueError):
            _meta[layer] = None
    return _meta[layer]


def _xy(lat0: float, lon0: float, lat: float, lon: float) -> tuple[float, float]:
    return (lon - lon0) * MI_PER_DEG * math.cos(math.radians(lat0)), (lat - lat0) * MI_PER_DEG


def seg_distance(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """Miles from p to the segment a-b, all in the plane about the point."""
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def distance_mi(lat: float, lon: float, geom: dict) -> float | None:
    """The straight-line miles from a point to a geometry (a point, a line, or several of either)."""
    kind, c = geom.get("type"), geom.get("coordinates")
    if not c:
        return None
    if kind == "Point":
        x, y = _xy(lat, lon, c[1], c[0])
        return math.hypot(x, y)
    if kind == "MultiPoint":
        return min(math.hypot(*_xy(lat, lon, q[1], q[0])) for q in c)
    lines = [c] if kind == "LineString" else c if kind == "MultiLineString" else []
    best = None
    for line in lines:
        pts = [_xy(lat, lon, q[1], q[0]) for q in line]
        for a, b in zip(pts, pts[1:] or pts):
            d = seg_distance((0.0, 0.0), a, b)
            best = d if best is None or d < best else best
    return best


def _name(layer: str, p: dict) -> str:
    g = p.get
    if layer == "highways":
        return str(g("HWY") or g("NAME") or "a highway")
    if layer == "rail":
        return " · ".join(str(x) for x in (g("OWNER"), g("SUBDIV")) if x) or "a rail line"
    if layer == "interchanges":
        return str(g("REF") or g("NAME") or "an interchange")
    if layer == "airports":
        return f"{g('NAME')} ({g('FAA')})" if g("FAA") else str(g("NAME") or "an airport")
    if layer == "aadt":
        try:
            return f"{g('ROAD')}: {int(float(str(g('AADT')))):,} vehicles a day ({g('YEAR')})"
        except ValueError:
            return str(g("ROAD") or "a count station")
    return str(g("NAME") or g("KIND") or layer.replace("_", " "))


def _candidates(layer: str, lat: float, lon: float, deg: float) -> list[dict]:
    return _layers().near(lat, lon, layer, deg, deg / max(math.cos(math.radians(lat)), 0.2))


def near(lat: float, lon: float, overlays: dict | None = None) -> dict:
    """The nearest of each kind, the counts within a radius, the territories at the point, and what is not held."""
    try:
        have = set(_layers().layer_names())
    except Exception as exc:                                        # noqa: BLE001
        return {"availability": P.Availability("unavailable", SOURCE, f"the layers are not readable: {exc}").to_dict()}
    nearest, within, missing = [], [], []
    for layer, what, deg in NEAREST:
        if layer not in have:
            missing.append(layer)
            continue
        best = None
        for box in (deg / 6.0, deg):                # a small box first; the nearest inside its circle is the nearest
            for f in _candidates(layer, lat, lon, box):
                d = distance_mi(lat, lon, f.get("geometry") or {})
                if d is not None and (best is None or d < best[0]):
                    best = (d, f.get("properties") or {})
            if best and best[0] <= box * MI_PER_DEG:
                break
        nearest.append({"what": what, "layer": layer, "name": _name(layer, best[1]) if best else None,
                        "distance_mi": round(best[0], 2) if best else None,
                        "within_mi": None if best else round(deg * MI_PER_DEG), "retrieved": _retrieved(layer),
                        "basis": "measured"})
    for layer, what, radius in WITHIN:
        if layer not in have:
            missing.append(layer)
            continue
        deg = radius / MI_PER_DEG
        props = [f.get("properties") or {} for f in _candidates(layer, lat, lon, deg)
                 if (distance_mi(lat, lon, f.get("geometry") or {}) or 1e9) <= radius]
        row = {"what": what, "layer": layer, "radius_mi": radius, "count": len(props),
               "retrieved": _retrieved(layer), "basis": "measured"}
        if layer == "solar_projects":
            row["mw_ac"] = round(sum(float(p.get("MW_AC") or 0) for p in props), 1)
        if layer == "dams":
            row["high_hazard"] = sum(1 for p in props if str(p.get("HAZARD") or "").lower().startswith("high"))
        within.append(row)
    layers = (overlays or {}).get("layers") or {}
    territories = [{"what": layers[k]["what"], "names": layers[k]["names"]} for k in TERRITORIES if k in layers]
    status = "incomplete"                                           # transmission, substations, pipelines: not held
    return {"point": {"lat": lat, "lon": lon}, "nearest": nearest, "within": within, "territories": territories,
            "not_held": NOT_HELD, "note": NOTE, "missing_layers": missing,
            "availability": P.Availability(status, SOURCE, NOT_HELD + (("; layers not on this machine: "
                                                                        + ", ".join(missing)) if missing else ""))
            .to_dict()}
