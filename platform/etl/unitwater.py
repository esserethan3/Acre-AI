"""USGS's estimate of the water and proppant that developing the rest of an assessment unit would take — the `unit_water`
site line, read at render time from data/water/usgs_water_proppant.json (build_usgs_water_proppant.py) and the unit
outlines it names (data/overlays/eagleford_aus.geojson, data/overlays/haynesville_aus.geojson).

The line speaks where the centroid lies inside a unit USGS has assessed for water and proppant: the Eagle Ford Group's four
oil and gas units (its 2019 assessment) and the Haynesville Sabine Uplift gas unit of East Texas and Louisiana (2024). It
gives the unit's mean water for hydraulic fracturing, in gallons and acre-feet, with the F95 to F5 range; the water for
drilling and cement; the proppant; and the formation water that would come up with the oil and gas. Then the inputs USGS
used per well, and, for scale, the water USGS tabulates as withdrawn and as produced with oil and gas in the unit's map
area, and the wells drilled in it in the last year it counted.

WHAT IT IS NOT. An estimate for the parcel, or a forecast: it is for developing all of the unit's undiscovered, technically
recoverable oil and gas, at a rate and over years USGS does not forecast, and it is not a demand anyone has filed. Silent
outside every assessed unit — USGS has assessed no Permian unit for water and proppant — or before the store is built.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "usgs_water_proppant.json")
GAL_PER_ACRE_FOOT = 325_851.4
IS_NOT = ("an estimate for developing all of the unit's undiscovered, technically recoverable oil and gas, at a rate and "
          "over years USGS does not forecast: not this parcel's water, nor a demand anyone has filed")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, list]:
    """(the store's meta, [(prepared outline, its geometry, code, unit)]) — empty without the store or an outline."""
    if not os.path.exists(PATH):
        return {}, []
    from shapely.geometry import shape
    from shapely.prepared import prep
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh) or {}
    out = []
    layers: dict = {}
    for code, u in sorted((d.get("units") or {}).items()):
        rel = u.get("overlay")
        p = os.path.join(ROOT, "data", rel) if rel else None
        if not p or not os.path.exists(p):
            continue
        if rel not in layers:
            with open(p, encoding="utf-8") as fh:
                layers[rel] = {f["properties"].get("au_code"): f for f in json.load(fh).get("features") or []}
        f = layers[rel].get(code)
        if f is None:
            continue
        g = shape(f["geometry"])
        out.append((prep(g), g, code, u))
    return d.get("meta") or {}, out


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def units_at(lat, lon) -> list[tuple[str, dict]]:
    """[(code, unit)] for the assessed units whose outline holds the point."""
    if lat is None or lon is None:
        return []
    from shapely.geometry import Point
    pt = Point(float(lon), float(lat))
    return [(code, u) for pg, _g, code, u in _load()[1] if pg.contains(pt)]


def _gal(mgal: float) -> str:
    """Million gallons said in billions from a thousand million up."""
    if mgal >= 100_000:
        return f"{mgal / 1000:,.0f} billion"
    if mgal >= 1000:
        return f"{mgal / 1000:,.1f} billion"
    return f"{mgal:,.0f} million"


def _af(mgal: float) -> str:
    af = mgal * 1e6 / GAL_PER_ACRE_FOOT
    if af >= 1e6:
        return f"{af / 1e6:.2f} million acre-feet"
    return f"{round(af, -3):,.0f} acre-feet"


def _tons(kton: float) -> str:
    return f"{kton / 1000:,.1f} million tons" if kton >= 1000 else f"{kton:,.0f} thousand tons"


def _num(v: float) -> str:
    return f"{v:g}"


def describe(u: dict) -> str:
    """One unit's estimate, as the line gives it."""
    fr, dr, pr, fw = u["water_frac_mgal"], u["water_drilling_mgal"], u["proppant_kton"], u["formation_water_mgal"]
    head = (f"the {u['name']} unit (USGS's {u['water_assessment']} water and proppant assessment, on its "
            f"{u['petroleum_assessment']} assessment of the unit's undiscovered oil and gas; {u['document']})")
    share = u.get("texas_share")
    if share is not None and share < 0.995:
        head += f"; {share:.0%} of the unit's area lies in Texas, and the estimate is for the whole unit"
    inp = u.get("inputs") or {}
    if "frac_water_per_well_mgal" in inp:
        per_well = f"a mean {_num(inp['frac_water_per_well_mgal']['mean'])} million gallons of fracturing water a well"
    else:
        tr = inp["treatments_per_well"]["mean"]
        per_well = (f"a mean {_num(inp['frac_water_per_treatment_mgal']['mean'])} million gallons of fracturing water a "
                    + ("treatment, about one treatment a well" if tr < 1.05 else f"treatment, {_num(tr)} treatments a well"))
    ratio = inp.get("produced_water_ratio", {}).get("mean")
    r_unit = inp.get("produced_water_ratio_unit") or ""
    water_ratio = (f"{_num(ratio)} bbl of water for each bbl of oil" if r_unit.startswith("bbl")
                   else f"{_num(ratio)} gal of water for each mcf of gas")
    text = (f"{head}: {_gal(fr[3])} gallons of water for hydraulic fracturing, about {_af(fr[3])} (the mean; a 95 "
            f"percent chance of at least {_gal(fr[0])} and a 5 percent chance of at least {_gal(fr[2])}), "
            f"{_gal(dr[3])} for drilling and cement, {_tons(pr[3])} of "
            f"proppant and {_gal(fw[3])} gallons of formation water brought up with the oil and gas — at {per_well}, "
            f"{_num(inp['proppant_lb_per_gal']['mean'])} lb of proppant to the gallon and {water_ratio} over a well's life")
    b = u.get("budget") or {}
    if b.get("groundwater_withdrawal_mgal") is not None:
        text += (f"; for scale, {_gal(b['groundwater_withdrawal_mgal'])} gallons of groundwater and "
                 f"{_gal(b['surface_water_withdrawal_mgal'])} of surface water were withdrawn in the unit's map area in "
                 f"{b.get('withdrawal_year')}, and {_gal(b['produced_water_mgal_per_year'])} gallons a year came up there "
                 f"with oil and gas from every formation ({b.get('produced_water_years')})")
    w = u.get("wells_drilled") or {}
    if w:
        last = max(w)
        text += f"; {w[last]:,} wells were drilled in the unit in {last}"
    return text


def clause(lat, lon) -> str | None:
    hits = units_at(lat, lon)
    if not hits:
        return None
    parts = [describe(u) for _c, u in hits]
    return ("USGS's estimate of what developing the rest of the assessment unit here would take — "
            + "; and in ".join(parts) + " — " + IS_NOT)
