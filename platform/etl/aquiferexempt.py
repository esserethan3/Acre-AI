"""Whether a parcel lies inside an aquifer exemption EPA has approved under the Safe Drinking Water Act's underground
injection control program, read at render time from data/overlays/aquifer_exemptions.geojson
(build_aquifer_exemptions.py: EPA's aquifer exemption geodatabase, with the attributes of EPA's spreadsheet) through
landoverlay.

An exempted aquifer is, by definition, not an underground source of drinking water (40 CFR 144.3): EPA exempts an
aquifer, or a part of one, that does not and will not serve as a source of drinking water, so that it can be used for
oil or mineral extraction or for disposal. Inside a boundary the line names each exemption holding the centroid,
up to three, shallowest first where every depth is one below ground: EPA's id and the name its record gives, the activity and well class, the formation where
EPA names it, the depth to its top or its elevation, the approval date, and EPA's data quality where it rates the
location less precise. Outside every boundary, the nearest within a quarter mile of the centroid (the radius of the
circle EPA draws around a single disposal or enhanced recovery well), or within the parcel's reach where that is
larger, is named with its distance. An exemption covers the named formation inside the boundary, not the aquifers above
or below it, and the approval, not EPA's drawing, defines it. Nothing is stamped.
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

LAYER = "aquifer_exemptions"
NEAR_M = 402.336                  # a quarter mile: the radius of the circle EPA draws around one disposal or recovery well
SHOWN = 3
PRIMACY = "1982-04-23"            # Texas's Class II primacy, the date of the exemptions EPA granted with it
CLASS = {"I": "Class I", "II": "Class II", "IID": "Class II disposal", "IIR": "Class II enhanced recovery",
         "III": "Class III solution mining", "V": "Class V"}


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
    """How far from the centroid the line looks: a quarter mile, or half the diagonal of a square of the parcel's gross
    acreage when that is larger (msdmap's parcel reach, with a quarter mile in place of its half mile)."""
    try:
        a = float(gross_acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    return max(NEAR_M, math.sqrt(a * ACRE_M2) * math.sqrt(2) / 2) if a > 0 else NEAR_M


def _depth_key(p: dict) -> tuple:
    """Shallowest first: a depth below ground ascending, then an elevation descending, then none."""
    ft, ref = p.get("TOP_FT"), p.get("TOP_REF")
    if ft is None:
        return (2, 0.0, p.get("AE") or "")
    return (0, ft, p.get("AE") or "") if ref == "below ground" else (1, -ft, p.get("AE") or "")


def where(lat, lon, gross_acres=None) -> dict | None:
    """{"inside": [props, shallowest first], "near": [props + distance_m, nearest first], "reach_m"}: the boundaries
    holding the centroid, and those within a quarter mile of it or the parcel's reach where that is larger; None without
    the layer or coordinates."""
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
    inside.sort(key=_depth_key)
    near.sort(key=lambda x: (x["distance_m"], x.get("AE") or ""))
    return {"inside": inside, "near": near, "reach_m": round(reach)}


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def _activity(p: dict) -> str:
    a = (p.get("ACTIVITY") or "").strip()
    cls = CLASS.get(p.get("CLASS") or "", f"Class {p.get('CLASS')}" if p.get("CLASS") else "a well class EPA's record "
                    "does not give")
    if not a or a == "Class II activity":
        return f"oil and gas injection ({cls})"
    # EPA's words in lower case, its acronyms (EOR) kept
    a = " ".join(w if w.isupper() and len(w) > 1 else w.lower() for w in a.split())
    return f"{a} ({cls})"


def _top(p: dict) -> str:
    ft, ref = p.get("TOP_FT"), p.get("TOP_REF")
    if ft is None:
        return "its depth not in EPA's record"
    if ref == "below ground":
        return f"its top {ft:,.0f} ft below ground"
    if ref == "sea level":
        return f"its top at {abs(ft):,.0f} ft {'above' if ft >= 0 else 'below'} sea level"
    return f"its top given as {ft:,.0f} ft, in units EPA's record does not give"


def _approved(p: dict) -> str:
    d = p.get("APPROVED")
    if not d:
        return "on a date EPA's record does not give"
    return f"approved {d}" + (f" ({p['APPROVED_NOTE']})" if p.get("APPROVED_NOTE") else "")


def _quality(p: dict) -> str:
    q = p.get("QUALITY") or ""
    if q.startswith("Less precise"):
        return ", its location one EPA rates less precise, with some attributes missing"
    if q.startswith("Imprecise"):
        return ", its location one EPA rates imprecise"
    if q.startswith("County"):
        return ", EPA holding only its county"
    return ""


def describe_one(p: dict) -> str:
    """One exemption in words: EPA's id and name, the activity and class, the formation, its top, the approval and
    EPA's data quality."""
    name = f' ("{p["NAME"]}")' if p.get("NAME") else ""
    zone = f", exempting the {p['ZONE']}" if p.get("ZONE") else ""
    return f"AE {p.get('AE')}{name}, {_activity(p)}{zone}, {_top(p)}, {_approved(p)}{_quality(p)}"


def describe(w: dict) -> str | None:
    """The aquifer exemption line's text for a where() result, or None when no boundary holds the centroid or lies
    within reach."""
    m = meta()
    read = (f" (EPA's aquifer exemption data{', ' + m['release'] + ' release' if m.get('release') else ''}, read "
            f"{m.get('retrieved') or 'undated'})")
    tail = (" — an exempted aquifer is by definition not an underground source of drinking water under the Safe "
            "Drinking Water Act, so injection or mining may be authorized in it: an exemption covers the named formation "
            "inside the boundary, not the aquifers above or below it, and EPA drew the boundary for information, the "
            "approval defining the exempted aquifer and its depth")
    inside = w.get("inside") or []
    if inside:
        n = len(inside)
        shown = inside[:SHOWN]
        more = ""
        if n > SHOWN:
            rest = inside[SHOWN:]
            deep = [q["TOP_FT"] for q in rest if q.get("TOP_REF") == "below ground" and q.get("TOP_FT") is not None]
            more = (f"; and {n - SHOWN} more"
                    + ((f", its top {deep[0]:,.0f} ft below ground" if n - SHOWN == 1 else
                        f", the deepest with its top {max(deep):,.0f} ft below ground") if deep else ""))
        # an order by depth is claimed only where every depth is below ground: an elevation is not comparable
        # with one without the ground's own elevation
        order = (", shallowest first" if n > 1 and all(q.get("TOP_REF") == "below ground" and q.get("TOP_FT") is not None
                                                      for q in inside) else "")
        head = (f"the centroid lies inside the boundary EPA draws for an aquifer exemption: " if n == 1 else
                f"the centroid lies inside the boundaries EPA draws for {n} aquifer exemptions{order}: ")
        primacy = any(q.get("APPROVED") == PRIMACY for q in inside)
        return ("aquifer exemption: " + head + "; ".join(describe_one(q) for q in shown) + more + read + tail
                + ("; EPA granted the 1982-04-23 exemptions for every existing Class II well and hydrocarbon-producing "
                   "zone when Texas took over the Class II program" if primacy else ""))
    near = w.get("near") or []
    if not near:
        return None
    p, n = near[0], len(near)
    reach = w.get("reach_m") or round(NEAR_M)
    within = ("within a quarter mile of it, the radius of the circle EPA draws around a single disposal or enhanced "
              "recovery well" if reach <= round(NEAR_M) else
              f"within the parcel's reach ({_dist(reach)}), so the parcel may extend into one")
    count = "one lies" if n == 1 else f"{n} lie"
    return (f"aquifer exemption: no exemption boundary holds the centroid; {count} {within}: "
            f"{'the nearest, ' if n > 1 else ''}{describe_one(p)}, {_dist(p['distance_m'])} away" + read + tail)
