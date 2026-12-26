"""Whether a parcel lies inside, or near, the boundary EPA draws for a Superfund site on the National Priorities List
(NPL), read at render time from data/overlays/npl_sites.geojson (build_npl_sites.py: EPA's National NPL Superfund Site
Boundaries layer, Texas sites) through landoverlay.

The environment line names the nearest listed Superfund site from TCEQ's points. This line says whether the centroid
lies inside the site's own boundary as EPA draws it: in the layer's words, "the footprint of a whole site, defined for
purposes of this effort as the sum of all of the Operable Units (OUs) and the current understanding of the full Extent
of Contamination", updated "as site investigation and remediation progress". Inside a boundary it names the site, its
EPA id, its NPL status in EPA's words, whether it is a federal facility, the kind of boundary EPA drew, its acreage and
the date EPA last changed it. Outside every boundary it names the nearest within 1 km of the centroid (the environment
screen's count radius, envscreen.RADII["count_within_m"]) or within the parcel's reach where that is larger. A site
deleted from the final NPL is one where, in the National Contingency Plan's words, "no further response is
appropriate" (40 CFR 300.425(e)), and it stays eligible for further remedial action should future conditions warrant
it. Nothing is stamped.
"""
from __future__ import annotations

import functools
import math
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402
from coastalbarrier import ACRE_M2, M_PER_DEG, edge_m  # noqa: E402  (the same plane distance)

LAYER = "npl_sites"
NEAR_M = 1000.0                   # envscreen.RADII["count_within_m"], the environment screen's count radius
DELETED = "Deleted from the Final NPL"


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
    """1 km, or half the diagonal of a square of the parcel's gross acreage when that is larger."""
    try:
        a = float(gross_acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    return max(NEAR_M, math.sqrt(a * ACRE_M2) * math.sqrt(2) / 2) if a > 0 else NEAR_M


def where(lat, lon, gross_acres=None) -> dict | None:
    """{"inside": [props], "near": [props + distance_m, nearest first], "reach_m"}; None without the layer or
    coordinates."""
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
        if landoverlay._in_geom(lon, lat, g):
            inside.append(p)
            continue
        d = edge_m(lat, lon, g)
        if d <= reach:
            near.append(dict(p, distance_m=round(d, 1)))
    inside.sort(key=lambda x: x.get("EPA_ID") or "")
    near.sort(key=lambda x: (x["distance_m"], x.get("EPA_ID") or ""))
    return {"inside": inside, "near": near, "reach_m": round(reach)}


def _lc(s: str) -> str:
    """EPA's words in lower case, its acronyms (NPL, OU) kept."""
    return re.sub(r"[A-Za-z]+", lambda m: m.group(0) if m.group(0).isupper() and len(m.group(0)) > 1 else m.group(0).lower(),
                  s or "")


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def describe_one(p: dict) -> str:
    """One site in words: its name and EPA id, NPL status, whether a federal facility, the boundary's kind, acreage and
    last change."""
    name = p.get("NAME") or "a site EPA's layer gives no name"
    kind = _lc(p.get("FEATURE") or "")
    acres = p.get("ACRES")
    bits = [f"the {name} Superfund site ({p.get('EPA_ID')}), {_lc(p.get('STATUS') or 'an NPL status the layer does not give')}"]
    if p.get("FEDERAL"):
        bits.append("a federal facility")
    if kind or isinstance(acres, (int, float)):
        bits.append(f"its {kind or 'boundary'}" + (f" covering {acres:,.1f} acres" if isinstance(acres, (int, float)) else ""))
    if p.get("CHANGED"):
        bits.append(f"last changed by EPA {p['CHANGED']}")
    return ", ".join(bits)


def describe(w: dict) -> str | None:
    """The superfund site line's text for a where() result, or None when no boundary holds the centroid or lies within
    reach."""
    m = meta()
    read = f" (EPA's NPL Superfund site boundaries, read {m.get('retrieved') or 'undated'})"
    tail = (" — EPA's boundary is the site's footprint, the sum of its operable units and EPA's current understanding of "
            "the full extent of contamination, updated as investigation and remediation progress; it is not a "
            "measurement on this parcel")
    inside = w.get("inside") or []
    named = inside or (w.get("near") or [])[:1]            # the sites the line names
    deleted = ("; a site deleted from the final NPL is one where, in the National Contingency Plan's words, \"no further "
               "response is appropriate\" (40 CFR 300.425(e)), and it stays eligible for further remedial action should "
               "future conditions warrant it") if any(q.get("STATUS") == DELETED for q in named) else ""
    if inside:
        return ("superfund site: the centroid lies inside the boundary EPA draws for " + "; and for ".join(describe_one(p) for p in inside)
                + read + tail + deleted)
    near = w.get("near") or []
    if not near:
        return None
    p, n = near[0], len(near)
    reach = w.get("reach_m") or round(NEAR_M)
    within = ("within the 1 km the environment screen counts sites within" if reach <= round(NEAR_M) else
              f"within the parcel's reach ({_dist(reach)}), so the parcel may extend into one")
    count = "one lies" if n == 1 else f"{n} lie"
    return (f"superfund site: no NPL site boundary holds the centroid; {count} {within}: "
            f"{'the nearest, ' if n > 1 else ''}{describe_one(p)}, {_dist(p['distance_m'])} away" + read + tail + deleted)
