"""Whether a parcel lies in one of TCEQ's municipal setting designations (MSDs), read at render time from
data/overlays/msd.geojson (build_msd.py: TCEQ's MSD map, each boundary with the status TCEQ's certificate list gives it)
through landoverlay.

A certified MSD certifies that designated groundwater at a property is not used as potable water and is prohibited from
future use as potable water, because it is contaminated in excess of the applicable potable-water protective
concentration level; a city ordinance, or a restrictive covenant the city enforces and filed in the property records,
makes the prohibition. Inside a boundary the line names the MSD, its status and certification date and the boundary's
acreage, and gives the centroid's depth inside it. An application under review is named as no designation yet, and a
denied or withdrawn one as none: TCEQ's map draws all of them. Outside every boundary, the nearest within half a mile
of the centroid, or within the parcel's reach where that is larger, is named with its distance: TCEQ's MSD page asks
an applicant about the potable wells within half a mile of the MSD boundary that might require assessment. The
certificate and the ordinance define the designated groundwater, not TCEQ's approximate boundary, and an MSD removes
the drinking-water use of that groundwater only. Nothing is stamped.
"""
from __future__ import annotations

import functools
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402
from coastalbarrier import ACRE_M2, M_PER_DEG, edge_m  # noqa: E402  (the same plane distance)

LAYER = "msd"
NEAR_M = 804.672                  # half a mile: the distance TCEQ's MSD page asks about potable wells within


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def meta() -> dict:
    return _ov().meta(LAYER) if has_layer() else {}


def reach_m(gross_acres=None) -> float:
    """How far from the centroid the line looks: half a mile, or half the diagonal of a square of the parcel's gross
    acreage when that is larger (coastalbarrier's parcel reach, with half a mile in place of its 1 km floor)."""
    try:
        a = float(gross_acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    return max(NEAR_M, math.sqrt(a * ACRE_M2) * math.sqrt(2) / 2) if a > 0 else NEAR_M


def where(lat, lon, gross_acres=None) -> dict | None:
    """{"inside": [props + edge_m, deepest first], "near": [props + distance_m, nearest first], "reach_m"}: the
    boundaries holding the centroid, and those within half a mile of it or the parcel's reach where that is larger;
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
    inside, near = [], []
    for f in _ov().near(lat, lon, LAYER, dlat, dlon, whole=False):
        g, p = f["geometry"], dict(f.get("properties") or {})
        d = edge_m(lat, lon, g)
        if landoverlay._in_geom(lon, lat, g):
            inside.append(dict(p, edge_m=round(d, 1)))
        elif d <= reach:
            near.append(dict(p, distance_m=round(d, 1)))
    inside.sort(key=lambda x: -x["edge_m"])
    near.sort(key=lambda x: x["distance_m"])
    return {"inside": inside, "near": near, "reach_m": round(reach)}


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def status(p: dict) -> str:
    """The certificate list's status for an application, in words: only a certified one is a designation."""
    s = p.get("STATUS")
    if s == "Certified":
        return f"certified by TCEQ {p['CERTIFIED']}" if p.get("CERTIFIED") else \
            "certified by TCEQ on a date its certificate list does not give"
    if s == "Under Review":
        return "an application TCEQ's certificate list gives as under review, not yet a designation"
    if s == "Denied":
        return "an application TCEQ's certificate list gives as denied, so no designation"
    if s == "Withdrawn":
        return "an application TCEQ's certificate list gives as withdrawn, so no designation"
    return "an application on TCEQ's map that its certificate list does not carry yet, so no designation it records"


def _acres(p: dict) -> str:
    a = p.get("ACRES")
    return f"{a:,.1f} acres" if isinstance(a, (int, float)) else "an area the map does not give"


def describe(w: dict) -> str | None:
    """The municipal setting line's text for a where() result, or None when no boundary holds the centroid or lies
    within reach."""
    m = meta()
    tail = (f" (TCEQ's municipal setting designations map and certificate list, read {m.get('retrieved') or 'undated'})"
            " — a certified MSD certifies that designated groundwater at the property is not used as potable water and "
            "is prohibited from future use as potable water, because it is contaminated in excess of the applicable "
            "potable-water protective concentration level, by a city ordinance or a restrictive covenant the city "
            "enforces, filed in the property records; it removes the drinking-water use of that groundwater only, not "
            "any other exposure pathway, and the certificate and the ordinance, not TCEQ's approximate boundary, define "
            "the designated groundwater")
    if w.get("inside"):
        bits = [f"MSD {p.get('MSD')}, {status(p)}, whose approximate boundary covers {_acres(p)}, the centroid "
                f"{_dist(p['edge_m'])} inside it" for p in w["inside"]]
        return "municipal setting designation: the centroid lies inside " + "; and inside ".join(bits) + tail
    near = w.get("near") or []
    if not near:
        return None
    p, n = near[0], len(near)
    reach = w.get("reach_m") or round(NEAR_M)
    within = ("within half a mile of it, the distance within which TCEQ's MSD page asks an applicant about potable "
              "wells that might require assessment" if reach <= round(NEAR_M) else
              f"within the parcel's reach ({_dist(reach)}), so the parcel may extend into one")
    cert = sum(1 for q in near if q.get("STATUS") == "Certified")
    count = ("one lies" if n == 1 else f"{n} lie, all certified," if cert == n else
             f"{n} lie, none of them certified," if not cert else f"{n} lie, {cert} of them certified,")
    return (f"municipal setting designation: no MSD boundary holds the centroid; {count} {within}: "
            f"{'the nearest, ' if n > 1 else ''}MSD {p.get('MSD')}, {status(p)}, covering {_acres(p)}, "
            f"{_dist(p['distance_m'])} away" + tail)
