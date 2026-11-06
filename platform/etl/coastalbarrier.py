"""Where a parcel stands to the John H. Chafee Coastal Barrier Resources System, read at render time from
data/overlays/cbrs.geojson (build_cbrs.py: USFWS's CBRS prohibition-date polygons for Texas) through landoverlay.

Inside a unit the line names it, its type and its dates, says what that type prohibits in FWS's own words, and gives
the centroid's distance to the unit's mapped boundary: within 20 feet of it FWS says its data are not to be used for an
in/out determination. Outside every unit, the nearest unit within the parcel's reach (1 km, or half the diagonal of a
square of the parcel's gross acreage when that is larger) is named with its distance, since a parcel can reach into a
unit its centroid misses. The official CBRS maps control and FWS makes the official determination. Nothing is stamped.
"""
from __future__ import annotations

import functools
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402

LAYER = "cbrs"
BUFFER_M = 6.096            # 20 feet: FWS's CBRS Buffer Zone
NEAR_M = 1000.0
ACRE_M2 = 4046.8564224
M_PER_DEG = 111_320.0


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def meta() -> dict:
    return _ov().meta(LAYER) if has_layer() else {}


def _rings(geom: dict):
    t, c = geom.get("type"), geom.get("coordinates") or []
    for poly in ([c] if t == "Polygon" else c if t == "MultiPolygon" else []):
        yield from poly


def edge_m(lat: float, lon: float, geom: dict) -> float:
    """Metres from the point to the nearest edge of a polygon, on a plane about the point (longitude scaled by the cosine
    of the latitude): at the scale of a parcel and a 20-foot buffer the plane is exact enough."""
    kx, ky = M_PER_DEG * math.cos(math.radians(lat)), M_PER_DEG
    best = math.inf
    for ring in _rings(geom):
        for a, b in zip(ring, ring[1:]):
            ax, ay = (a[0] - lon) * kx, (a[1] - lat) * ky
            dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
            ll = dx * dx + dy * dy
            t = 0.0 if ll == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / ll))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def reach_m(gross_acres=None) -> float:
    """How far from the centroid a parcel may reach: 1 km, or half the diagonal of a square of its gross acreage."""
    try:
        a = float(gross_acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    return max(NEAR_M, math.sqrt(a * ACRE_M2) * math.sqrt(2) / 2) if a > 0 else NEAR_M


def where(lat, lon, gross_acres=None) -> dict | None:
    """{"inside": [unit props + edge_m, nearest edge first], "nearest": unit props + distance_m or None, "reach_m"};
    None without the layer or coordinates."""
    if not has_layer():
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    reach = reach_m(gross_acres)
    dlat = (reach + 50) / M_PER_DEG
    dlon = (reach + 50) / (M_PER_DEG * max(0.2, math.cos(math.radians(lat))))
    inside, outside = [], []
    for f in _ov().near(lat, lon, LAYER, dlat, dlon):
        g, p = f["geometry"], dict(f.get("properties") or {})
        d = edge_m(lat, lon, g)
        if landoverlay._in_geom(lon, lat, g):
            inside.append(dict(p, edge_m=round(d, 1)))
        elif d <= reach:
            outside.append(dict(p, distance_m=round(d, 1)))
    inside.sort(key=lambda x: x["edge_m"])
    return {"inside": inside, "nearest": min(outside, key=lambda x: x["distance_m"]) if outside else None,
            "reach_m": round(reach)}


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def _what(p: dict) -> str:
    """What the unit's type prohibits, in FWS's words, with the area's dates."""
    fi = p.get("FI_DATE") or "an undated day"
    cover = (f"federal flood insurance covers only a structure built (or permitted and under construction) before {fi}, "
             f"the area's flood insurance prohibition date, and a policy cannot be renewed once the structure is "
             f"substantially improved or damaged")
    if p.get("TYPE") == "System Unit":
        su = p.get("SU_DATE")
        return (f"a System Unit, where most new federal expenditures and financial assistance, including federal flood "
                f"insurance, are prohibited: {cover}; the other prohibitions (FWS names dredging and disaster assistance) "
                f"took effect {su or 'on a date the data do not give'}")
    return (f"an Otherwise Protected Area, where the only federal spending prohibition is the one on federal flood "
            f"insurance: {cover}")


def describe(w: dict) -> str | None:
    """The coastal barrier line's text for a where() result, or None when no unit is inside or within reach."""
    m = meta()
    tail = (f" (USFWS CBRS prohibition-date polygons, read {m.get('retrieved') or 'undated'}) — the official CBRS maps "
            f"control and FWS makes the official determination; not a flood zone")
    if w.get("inside"):
        bits = []
        for p in w["inside"]:
            e = p.get("edge_m")
            n = w.get("nearest")
            across = (f", a boundary it shares with unit {n.get('UNIT')} {n.get('NAME') or ''}".rstrip() + f" ({n.get('TYPE')})"
                      if n and n.get("distance_m", BUFFER_M) < BUFFER_M and n.get("UNIT") != p.get("UNIT") else "")
            edge = (f"the centroid is {_dist(e)} from the unit's mapped boundary{across}, inside FWS's 20-foot buffer zone, "
                    f"where its data are not to be used for an in/out determination" if e is not None and e < BUFFER_M else
                    f"the centroid is {_dist(e)} inside the unit's mapped boundary" if e is not None else "")
            bits.append(f"{p.get('UNIT')} {p.get('NAME') or ''}".strip() + f", {_what(p)}" + (f"; {edge}" if edge else ""))
        return "coastal barrier: the centroid lies inside CBRS unit " + "; and inside unit ".join(bits) + tail
    n = w.get("nearest")
    if not n:
        return None
    return (f"coastal barrier: no CBRS unit holds the centroid; the nearest, {n.get('UNIT')} {n.get('NAME') or ''}".rstrip()
            + f", is {_dist(n['distance_m'])} away, within the parcel's reach ({_dist(w.get('reach_m') or NEAR_M)}), so the "
            f"parcel may extend into it: {_what(n)}" + tail)
