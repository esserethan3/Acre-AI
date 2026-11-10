"""A county's State Water Plan projections, looked up at render time: the
2022 plan's demand, supply and need by water-use type from
data/water/water_plan.json (build_water_plan.py), and each cycle's data
summary workbook roll-up — population, demand, existing supply, need,
recommended strategy supply by type, the largest strategies, the projects
serving the county's groups and their capital cost, the sources sited in
the county — from data/water/swp_<cycle>.json (build_swp_workbook.py).

Planning projections for water user groups, summed by county — never a
permit, a supply available to a parcel, or a finding about it. The site
line says so. Nothing is stamped.

The planning area (2026-09-29). The 2027 store also carries every water
user group by the planning database's own id (build_swp_workbook.entities)
and data/overlays/wug_2027.geojson carries the utility and
collective-reporting boundaries TWDB drew for the plan, joined to those
ids (build_wug_areas.py). planning_area_at looks a centroid up in that
layer: the group whose boundary holds it and how far inside the boundary
it lies, the county's County-Other group when no utility boundary holds
it (the layer partitions the state — the overlay's meta records the
sample that showed it), and every boundary within the parcel's own extent
about the centroid, said as the centroid-and-radius approximation it is.
A planning boundary is where the plan counts demand — not the CCN, not the
reported service area, not a supply entitlement, not connection capacity.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import landoverlay  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_plan.json")
TYPE_WORDS = {"MUNICIPAL": "municipal", "IRRIGATION": "irrigation", "MANUFACTURING": "manufacturing", "MINING": "mining",
              "STEAM ELECTRIC POWER": "steam-electric power", "LIVESTOCK": "livestock", "COUNTY-OTHER": "county-other"}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


WUG_LAYER = "wug_2027"
M_PER_DEG_LAT = 111_320.0
SQM_PER_ACRE = 4_046.8564


def reload() -> None:
    _load.cache_clear()
    _cycle_store.cache_clear()
    _ov.cache_clear()
    _county_other_index.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _key(name) -> str:
    return " ".join(w.capitalize() for w in str(name or "").strip().lower().replace(" county", "").split())


def county(name) -> dict | None:
    if not name:
        return None
    return (_load().get("counties") or {}).get(_key(name))


@functools.lru_cache(maxsize=4)
def _cycle_store(cycle: str) -> dict:
    p = os.path.join(ROOT, "data", "water", f"swp_{cycle}.json")
    if not os.path.exists(p):
        return {"meta": {}, "counties": {}}
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def cycle_meta(cycle: str) -> dict:
    return _cycle_store(cycle).get("meta") or {}


def cycle(name, cycle: str = "2027") -> dict | None:
    """The workbook roll-up for a county in one plan cycle, or None."""
    if not name:
        return None
    return (_cycle_store(cycle).get("counties") or {}).get(_key(name))


def leading_strategy_types(c: dict, decade: int, n: int = 2) -> list[tuple[str, float]]:
    """[(strategy type, af)] for the largest recommended strategy types in a decade."""
    pairs = [(t, v.get(str(decade), 0.0)) for t, v in (c.get("strategy_by_type") or {}).items() if v.get(str(decade), 0.0) > 0]
    pairs.sort(key=lambda p: (-p[1], p[0]))
    return pairs[:n]


def type_word(t: str) -> str:
    return TYPE_WORDS.get(str(t or "").upper(), str(t or "").lower())


def leading_need_types(c: dict, decade: int, n: int = 2) -> list[tuple[str, float]]:
    """[(type word, af)] for the largest need types in a decade, positive only."""
    need = c.get("need") or {}
    pairs = [(type_word(t), v.get(str(decade), 0.0)) for t, v in need.items() if t != "TOTAL" and v.get(str(decade), 0.0) > 0]
    pairs.sort(key=lambda p: (-p[1], p[0]))
    return pairs[:n]


# ------------------------------------------------------------ planning area --

@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays(os.path.join(ROOT, "data", "overlays"))


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, WUG_LAYER + ".geojson"))


def layer_meta() -> dict:
    return _ov().meta(WUG_LAYER) if has_layer() else {}


def wug(rwp_id, cycle: str = "2027") -> dict | None:
    """One water user group by the planning database's id, or None."""
    if rwp_id is None:
        return None
    return (_cycle_store(cycle).get("wugs") or {}).get(str(rwp_id))


def type_in_county(name, wug_type: str, cycle: str = "2027") -> dict | None:
    """One kind of water user group in a county ("Mining", "Manufacturing" ...): the part of every group of that type
    the workbook places in the county — its county splits, summed by decade — as {"groups": [names], "demand",
    "existing_supply", "need"}; None where the workbook has no group of that type there. A group that spans counties
    is counted only for its split in this one."""
    k = _key(name)
    if not k:
        return None
    out = {"groups": [], "demand": {}, "existing_supply": {}, "need": {}}
    for w in (_cycle_store(cycle).get("wugs") or {}).values():
        if str(w.get("type") or "").lower() != str(wug_type).lower():
            continue
        splits = [sp for sp in (w.get("splits") or []) if _key(sp.get("county")) == k]
        if not splits:
            continue
        out["groups"].append(w.get("name"))
        for sp in splits:
            for f in ("demand", "existing_supply", "need"):
                for d, v in (sp.get(f) or {}).items():
                    out[f][d] = out[f].get(d, 0.0) + float(v or 0.0)
    return out if out["groups"] else None


def project(project_id, cycle: str = "2027") -> dict | None:
    if project_id is None:
        return None
    return (_cycle_store(cycle).get("projects") or {}).get(str(project_id))


@functools.lru_cache(maxsize=4)
def _county_other_index(cycle: str) -> dict:
    """{county key: County-Other group} — the group the plan counts a
    county's unserved municipal demand under, found by its own name
    ("County-Other, Comal"), never by position."""
    out = {}
    for w in (_cycle_store(cycle).get("wugs") or {}).values():
        if (w.get("subtype") or "") == "County-Other" and w.get("counties"):
            nm = str(w.get("name") or "")
            cty = nm.split(",", 1)[1].strip() if "," in nm else (w["counties"][0] if len(w["counties"]) == 1 else None)
            if cty:
                out.setdefault(_key(cty), w)
    return out


def county_other(county, cycle: str = "2027") -> dict | None:
    if not county:
        return None
    return _county_other_index(cycle).get(_key(county))


def parcel_radius_m(acres) -> float | None:
    """The radius of a circle of the parcel's area — an approximation of how
    far its outline reaches from the centroid, used to name the boundaries
    that extent could touch. Not the outline."""
    try:
        a = float(acres)
    except (TypeError, ValueError):
        return None
    return math.sqrt(a * SQM_PER_ACRE / math.pi) if a > 0 else None


def _local(lat0: float, lon0: float):
    """A transform to metres about the point: x east, y north."""
    kx, ky = pointgrid.local_m_per_deg(lat0)          # GRS80's radii of curvature at the point (round 7, step 62)
    def fn(coords):
        coords = coords.copy()
        coords[:, 0] = (coords[:, 0] - lon0) * kx
        coords[:, 1] = (coords[:, 1] - lat0) * ky
        return coords
    return fn


def _boundary_m(feature: dict, lat: float, lon: float) -> float | None:
    """Metres from the point to the feature's boundary, in a local metric
    frame; None when shapely is unavailable."""
    try:
        import shapely
        from shapely.geometry import shape, Point
    except ImportError:
        return None
    g = shapely.transform(shape(feature["geometry"]), _local(lat, lon))
    return float(g.boundary.distance(Point(0.0, 0.0)))


def _props(f: dict) -> dict:
    p = f.get("properties") or {}
    return {"id": p.get("RWP_ID"), "entity_id": p.get("ENTITY_ID"), "name": p.get("NAME"), "subtype": p.get("SUBTYPE"), "region": p.get("REGION")}


def planning_area_at(lat, lon, county=None, acres=None, cycle: str = "2027") -> dict | None:
    """The 2027 plan's planning area(s) at a centroid, or None when the
    boundary layer is not on disk.

    {"inside": [{id, entity_id, name, subtype, region, inside_m}],  the boundary/ies holding the point
     "county_other": group or None,        when nothing holds it and the county is named
     "near": [{..., "boundary_m"}],        boundaries within the parcel's radius, not holding the point
     "radius_m": float or None, "basis": "centroid", "layer": {retrieved, features, tolerance_m}}
    """
    if lat is None or lon is None or not has_layer():
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    ov = _ov()
    feats = ov._layer(WUG_LAYER).get("features", [])
    hit_props = ov.hits(lat, lon, WUG_LAYER)
    hit_ids = {p.get("ENTITY_ID") for p in hit_props}
    inside = []
    for f in feats if hit_ids else ():
        if (f.get("properties") or {}).get("ENTITY_ID") in hit_ids:
            d: dict = dict(_props(f), inside_m=_boundary_m(f, lat, lon))
            d["group"] = wug(d["id"], cycle)
            inside.append(d)
            if len(inside) == len(hit_ids):
                break
    inside.sort(key=lambda d: (d["name"] or "", d["entity_id"] or ""))
    r = parcel_radius_m(acres)
    near = []
    if r:
        dlat = r / pointgrid.M_PER_DEG_LAT_MIN
        dlon = r / (M_PER_DEG_LAT * max(math.cos(math.radians(lat)), 0.2))
        for f in ov.near(lat, lon, WUG_LAYER, dlat, dlon):
            eid = (f.get("properties") or {}).get("ENTITY_ID")
            if eid in hit_ids:
                continue
            bm = _boundary_m(f, lat, lon)
            if bm is not None and bm <= r:
                d: dict = dict(_props(f), boundary_m=bm)
                d["group"] = wug(d["id"], cycle)
                near.append(d)
        near.sort(key=lambda d: (d["boundary_m"], d["name"] or ""))
    m = layer_meta()
    return {"cycle": cycle, "basis": "centroid", "inside": inside,
            "county_other": county_other(county, cycle) if not inside else None,
            "county_named": bool(county), "near": near, "radius_m": r,
            "layer": {"retrieved": m.get("retrieved"), "features": m.get("features"),
                      "tolerance_m": (m.get("simplification") or {}).get("tolerance_m_approx"),
                      "matched": (m.get("join") or {}).get("matched"), "served": m.get("served")}}


def _af(v) -> str:
    return f"{float(v or 0):,.0f}"


def describe_group(w: dict, decades: tuple = ("2030", "2080"), cycle: str = "2027") -> str:
    """One group's plan figures as a clause: population and demand at the
    first and last decade, existing supply and its largest sources, need or
    its absence, unmet need, the recommended strategies and the projects.
    The plan's figures in acre-feet a year, never a measurement."""
    if not w:
        return ""
    d0, d1 = decades
    pop, dem, sup, need, unmet = w.get("population") or {}, w.get("demand") or {}, w.get("existing_supply") or {}, w.get("need") or {}, w.get("unmet_need") or {}
    parts = []
    if any(pop.values()):
        parts.append(f"projected population {_af(pop.get(d0))} in {d0} and {_af(pop.get(d1))} in {d1}")
    parts.append(f"demand {_af(dem.get(d0))} acre-ft/yr in {d0} and {_af(dem.get(d1))} in {d1}")
    srcs = [s for s in (w.get("supplies") or []) if any(s.get("supply", {}).values())][:2]
    src_txt = ("; ".join(f"{s.get('source') or s.get('type') or 'unnamed source'}"
                         + (f" bought from {s['seller']}" if s.get("seller") and s["seller"].lower() != "self-supplied" else "")
                         + f" {_af(s['supply'].get(d0))}" for s in srcs))
    parts.append(f"existing supply {_af(sup.get(d0))} in {d0}" + (f" ({src_txt})" if src_txt else ""))
    if any(v > 0 for v in need.values()):
        parts.append(f"identified need {_af(need.get(d0))} in {d0} and {_af(need.get(d1))} in {d1}"
                     + (f", of which {_af(unmet.get(d1))} unmet in {d1} after the recommended strategies" if any(v > 0 for v in unmet.values()) else ""))
    else:
        parts.append("no identified need in any decade")
    rec = [st for st in (w.get("strategies") or []) if (st.get("recommendation") or "").lower() == "recommended" and any(st.get("supply", {}).values())]
    if rec:
        tot = {d: sum(st["supply"].get(d, 0.0) for st in rec) for d in (d0, d1)}
        lead = sorted(rec, key=lambda st: -st["supply"].get(d1, 0.0))[:2]
        parts.append(f"recommended strategies would supply {_af(tot[d0])} in {d0} and {_af(tot[d1])} in {d1}, led by "
                     + "; ".join(f"{st['name']} ({st.get('type') or 'type unstated'}, {_af(st['supply'].get(d1))} in {d1})" for st in lead))
    pj = [project(pid, cycle) for pid in (w.get("projects") or [])]
    pj = [p for p in pj if p and (p.get("recommendation") or "").lower() == "recommended"]
    if pj:
        big = sorted(pj, key=lambda p: -float(p.get("capital_cost") or 0))[:2]
        parts.append(f"{len(pj)} recommended project{'s serve' if len(pj) != 1 else ' serves'} the group, capital cost ${sum(float(p.get('capital_cost') or 0) for p in pj):,.0f} in the plan's estimate, largest "
                     + "; ".join(f"{p['name']} (${float(p.get('capital_cost') or 0):,.0f}, online {p.get('online') or 'undated'}, sponsor {', '.join(p.get('sponsors') or []) or 'unstated'})" for p in big))
    if w.get("major_provider"):
        parts.append("selected by its planning region as a major water provider")
    return "; ".join(parts)
