"""Whether a parcel lies in a sole source aquifer area EPA has designated, read at render time from
data/overlays/sole_source_aquifers.geojson (build_sole_source_aquifers.py: EPA's national layer, the Texas designations
of the Edwards) through landoverlay.

Inside an area the line names the designation, the mapped zone and the Federal Register notice, and says what the
designation does in EPA's words: a project there that receives federal financial assistance is subject to EPA review,
and the funding can be denied; a project funded entirely by state, local or private money is not reviewed. In the San
Antonio designation 40 CFR part 149 subpart B adds that a loan to a developer from a lender whose own federal assistance
is not tied to the project is not federal financial assistance. When the area's mapped edge lies within the parcel's
reach (1 km, or half the diagonal of a square of its gross acreage, as on the coastal barrier line), the line says part
of the parcel may lie outside it. Outside every area, the nearest within the parcel's reach is named. Not TCEQ's Edwards
rules (the groundwater line gives those), not a permit, and nothing about the water under the parcel. Nothing is stamped.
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
from coastalbarrier import M_PER_DEG, edge_m, reach_m  # noqa: E402  (the same plane distance and parcel reach)

LAYER = "sole_source_aquifers"


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def meta() -> dict:
    return _ov().meta(LAYER) if has_layer() else {}


def where(lat, lon, gross_acres=None) -> dict | None:
    """{"inside": [area props + edge_m], "nearest": area props + distance_m or None, "reach_m"}; None without the layer
    or coordinates."""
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
    for f in _ov().near(lat, lon, LAYER, dlat, dlon, whole=False):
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


def _area(p: dict) -> str:
    """'the recharge zone of EPA's Edwards Aquifer I (San Antonio Area) sole source aquifer, designated in 1975
    (40 FR 58344)'."""
    zone = p.get("ZONE")
    m = re.fullmatch(r"(\d+ FR \d+) \((\d{4})\)", str(p.get("FR") or ""))
    when = f", designated in {m.group(2)} ({m.group(1)})" if m else (f" ({p.get('FR')})" if p.get("FR") else "")
    return (f"the {zone.lower()} of " if zone else "") + f"EPA's {p.get('AQUIFER')} sole source aquifer{when}"


def _review(p: dict) -> str:
    """What the designation does, in EPA's words, with the San Antonio subpart's reading of federal assistance."""
    out = ("a project in the area that receives federal financial assistance (through a grant, contract, loan guarantee "
           "or otherwise) is subject to EPA review under Safe Drinking Water Act section 1424(e), and if EPA finds it may "
           "contaminate the aquifer and the project is not changed, the federal funding can be denied; a project funded "
           "entirely by state, local or private money is not reviewed")
    if "San Antonio" in str(p.get("AQUIFER") or ""):
        out += (", and under 40 CFR 149.101 a loan to a developer from a lender whose own federal assistance is not tied "
                "to the project is not federal financial assistance")
    return out + ("; EPA names among the projects it has reviewed housing subdivisions not served by public water, sewer "
                  "and storm drainage, financed through HUD or USDA Rural Development")


def describe(w: dict) -> str | None:
    """The sole source aquifer line's text for a where() result, or None when no area is inside or within reach."""
    m = meta()
    tail = (f" (EPA's national sole source aquifer layer, read {m.get('retrieved') or 'undated'}; EPA gives its positional "
            f"accuracy as unknown) — a federal review area, not TCEQ's Edwards rules (the groundwater line gives those), "
            f"not a permit and nothing about the water under the parcel")
    if w.get("inside"):
        p = w["inside"][0]
        e = p.get("edge_m")
        edge = (f"; the area's mapped edge is {_dist(e)} from the centroid, within the parcel's reach "
                f"({_dist(w.get('reach_m') or 1000)}), so part of the parcel may lie outside it"
                if e is not None and e <= (w.get("reach_m") or 1000) else "")
        return f"sole source aquifer: the centroid lies in {_area(p)}{edge}: {_review(p)}" + tail
    n = w.get("nearest")
    if not n:
        return None
    return (f"sole source aquifer: no EPA sole source aquifer area holds the centroid; the nearest, {_area(n)}, is "
            f"{_dist(n['distance_m'])} away, within the parcel's reach ({_dist(w.get('reach_m') or 1000)}), so the parcel "
            f"may extend into it: {_review(n)}" + tail)
