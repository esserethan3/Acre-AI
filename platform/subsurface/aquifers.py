"""Aquifer tops under a scene (brief section 19), interpolated from TWDB's BRACS stratigraphic picks at the wells round
the property, the way the formation tops are (formations.surface: inverse distance inside the picks' hull, each pick
left out in turn to cross-validate, a pick far from what its neighbours say set aside and listed).

A BRACS pick is a hydrogeologist's reading of a geophysical log at one well, as a depth below land surface (TWDB's
BRACS release of 2026-10-28, read through platform/etl/aquifergeology.py). Each is turned to an elevation with that
well's own land surface elevation. Round Section 70 the picks are the tops of the Upper and Lower Dockum and of the
Permian redbeds (Dewey Lake or Rustler), whose top is the Dockum's base; the Ogallala's top is the land surface and
is not drawn. The wells are miles apart, so each surface is said with its cross-validated error and the distance to
the nearest pick.

Not a TWDB surface, a groundwater availability model, the base of usable-quality water (the Groundwater Advisory
Unit's letters set that, shown beside it), or a finding of water quality, yield or availability. A BRACS well's
owner and remarks are not held; a well is named here by its BRACS number only.
"""

from __future__ import annotations

import functools
import math
import os
import sys

from . import formations as F, geodesy

HERE = os.path.dirname(os.path.abspath(__file__))
ETL = os.path.join(os.path.dirname(HERE), "etl")
RADIUS_MI = 15.0
BOX_MI = 4.0
GRID_FT = 500.0
MI_FT = 5280.0
M_PER_MI = 1609.344
COLORS = ["#7fd3ff", "#3fa9f5", "#1f6fd1", "#6a5acd", "#2bb3a0", "#9ad0ec"]
SAID = {
    "Upper Dockum Group": "the Upper Dockum's top: the Ogallala's base where the Ogallala is present",
    "Lower Dockum Group": "the Lower Dockum's top",
    "Permian - Dewey Lake or Rustler": "the Permian redbeds' top (Dewey Lake or Rustler): the Dockum's base",
}
IS_NOT = ("interpolated between TWDB BRACS picks at wells miles apart, with each surface's cross-validated error: not "
          "a TWDB surface, a groundwater availability model, the base of usable-quality water (the Groundwater "
          "Advisory Unit's letters set that) or a finding of water quality, yield or availability")
SOURCE = ("TWDB, Brackish Resources Aquifer Characterization System (BRACS), stratigraphic picks, release of "
          "2026-10-28, as held in data/water/bracs_geology.json")


def _ag():
    if ETL not in sys.path:
        sys.path.append(ETL)
    import aquifergeology as AG

    return AG


def picks_from(hits: list, frame: geodesy.Frame) -> tuple[list, list]:
    """BRACS hits (aquifergeology.nearby's rows) as formation picks in the scene's frame, and the wells they come
    from, by number only. A top at the land surface is not a surface under it and is left out; so is a well with no
    land surface elevation, since its depth cannot be placed."""
    picks, wells = [], []
    for h in hits:
        w = h.get("well") or {}
        elev = w.get("elev_ft")
        if elev is None or w.get("lat") is None or w.get("lon") is None:
            continue
        x, y = frame.to_local(float(w["lon"]), float(w["lat"]))
        own = []
        for p in h.get("strat") or []:
            top = p.get("top_ft")
            if not p.get("unit") or top is None or top <= 0:
                continue
            picks.append(F.Pick(api=f"BRACS {w.get('id')}", unit=p["unit"], filed_name_key="", depth_ft=float(top),
                                subsea_ft=float(elev) - float(top), x=x, y=y, elevation_point="land surface"))
            own.append({"unit": p["unit"], "top_ft": top, "elevation_ft": round(float(elev) - float(top), 1)})
        if own:
            wells.append({"bracs": w.get("id"), "x": round(x, 1), "y": round(y, 1), "land_surface_ft": elev,
                          "distance_mi": round(math.hypot(x, y) / MI_FT, 2), "picks": own})
    wells.sort(key=lambda r: r["distance_mi"])
    return picks, wells


def surfaces_from(picks: list, bounds: tuple[float, float, float, float], grid_ft: float = GRID_FT) -> dict:
    """Each unit with enough picks as a surface over bounds, shallowest first, with what it is."""
    units: dict[str, list] = {}
    for p in picks:
        units.setdefault(p.unit, []).append(p)
    out = {}
    order = sorted(units, key=lambda u: sum(p.depth_ft for p in units[u]) / len(units[u]))
    for k, u in enumerate(order):
        if len(units[u]) < F.MIN_PICKS:
            continue
        s = F.surface(u, picks, grid_ft, bounds)
        if not s:
            continue
        s["color"] = COLORS[k % len(COLORS)]
        s["said"] = SAID.get(u, f"the top of the {u}, as BRACS names it")
        out[u] = s
    return out


@functools.lru_cache(maxsize=8)
def _for_place(lat0: float, lon0: float, radius_mi: float) -> dict:
    AG = _ag()
    frame = geodesy.Frame(lat0, lon0)
    hits = AG.nearby(lat0, lon0, radius_mi * M_PER_MI)
    if hits is None:
        return {"held": False, "why": "the BRACS geology store is not held on this machine", "surfaces": {},
                "wells": [], "is_not": IS_NOT}
    picks, wells = picks_from(hits, frame)
    half = BOX_MI * MI_FT
    surfaces = surfaces_from(picks, (-half, -half, half, half))
    return {"held": True, "radius_mi": radius_mi, "surfaces": surfaces, "wells": wells,
            "picks": len(picks), "source": SOURCE, "is_not": IS_NOT}


def at(s: dict, x: float, y: float) -> float | None:
    return F.surface_at(s, x, y)


def for_scene(sc: dict, radius_mi: float = RADIUS_MI) -> dict:
    """The aquifer surfaces round a scene, with the depth of each below the scene's ground at its origin and over the
    property's square, the nearest pick to the origin, and the protection depths' median beside them when given."""
    fr = sc["frame"]
    d = _for_place(round(float(fr["lat0"]), 6), round(float(fr["lon0"]), 6), float(radius_mi))
    ground = sc.get("ground_ft")
    rows = []
    for u, s in d["surfaces"].items():
        z0 = at(s, 0.0, 0.0)
        g = s["grid"]
        zs = [z for row in g["z"] for z in row if z is not None]
        rows.append({"unit": u, "said": s["said"], "picks": s["picks"], "set_aside": len(s["set_aside"]),
                     "cross_validation_mae_ft": (s.get("cross_validation") or {}).get("mae_ft"),
                     "at_origin_elevation_ft": None if z0 is None else round(z0, 1),
                     "at_origin_below_ground_ft": None if z0 is None or ground is None else round(ground - z0, 1),
                     "elevation_range_ft": [round(min(zs), 1), round(max(zs), 1)] if zs else None})
    return {**d, "summary": rows, "ground_ft": ground,
            "nearest_mi": d["wells"][0]["distance_mi"] if d.get("wells") else None}
