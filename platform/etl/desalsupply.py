"""The desalination plant TWDB tracks nearest a tract, without its name — the `desal_plant` site line of the oilfield
lens's supply part, at render time.

    plants   data/water/desal_supply.json (build_desal_supply.py): every public water supply desalination plant on TWDB's
             Desalination Plants map service, by county, the water it treats, its status and process, its raw water's
             TDS as published, and TWDB's PlantProduction figure, at the layer's own Latitude and Longitude

The nearest plant, however far, with its source water and its figure (round 6, step 55).

THE FIGURE. TWDB's PlantProduction, in million gallons per day as TWDB's facts page states it. TWDB's prose calls the same
figures both desalination capacity and design capacity, so the line gives it as TWDB publishes it and says so, and never
calls it production, spare capacity or water anyone can have.

WHAT IT IS NOT. A plant serves its own system, under its own permits: not water available to the
parcel, a supply the parcel can draw on, or a buyer. The plant's name is never read (desal_plants.json keeps the names, for
the water-system line). Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "desal_supply.json")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, list]:
    """(meta, [plant]); ({}, []) without the store."""
    if not os.path.exists(PATH):
        return {}, []
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh) or {}
    return d.get("meta") or {}, [p for p in d.get("plants") or [] if p.get("lat") is not None and p.get("lon") is not None]


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def nearest(lat, lon) -> dict | None:
    """{"plant", "m"} for the nearest plant the store holds — or None without the store or a point."""
    m, plants = _load()
    if not m or not plants or lat is None or lon is None:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    p, d = min(((p, pointgrid.haversine_m(la, lo, p["lat"], p["lon"])) for p in plants), key=lambda t: t[1])
    return {"plant": p, "m": d}


def _num(x: float) -> str:
    return f"{x:,.0f}" if x == int(x) else f"{x:,.2f}".rstrip("0").rstrip(".")


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _process(s) -> str:
    """TWDB's ProcessTypes, as words: 'Reverse Osmosis; Other' → 'reverse osmosis and another process'."""
    parts = [x.strip().lower() for x in str(s or "").split(";") if x.strip()]
    return " and ".join("another process" if x == "other" else x for x in parts)


def _tds(t) -> str:
    if not isinstance(t, dict):
        return ""
    if t.get("low") is not None and t.get("high") is not None:
        return f", its raw water published at {_num(t['low'])}–{_num(t['high'])} mg/L TDS"
    if t.get("value") is not None:
        return f", its raw water published at {_num(t['value'])} mg/L TDS"
    return ""


def clause(lat, lon, county=None) -> str | None:
    """The site line's sentence, or None without the store or a point."""
    hit = nearest(lat, lon)
    if hit is None:
        return None
    m = meta()
    p, d = hit["plant"], hit["m"]
    cty = str(county).strip() if county and str(county).strip() else None
    where = f" in {cty} County" if cty else ""
    pc = p.get("county")
    own = f", in {pc} County" if pc and (not cty or pc.upper() != cty.upper()) else ""
    status = (p.get("status") or "").lower()
    src, proc = (p.get("water_source") or "").lower(), _process(p.get("process"))
    treat = (f"treating {src}" + (f" by {proc}" if proc else "") if src
             else f"by {proc} (TWDB gives no source water)" if proc else "TWDB gives no source water")
    what = ": " + ", ".join(x for x in (status, treat) if x) + _tds(p.get("raw_water_tds"))
    if p.get("mgd_as_published") is not None:
        # The figure as TWDB writes it: a small plant's 0.0235 is not rounded to 0.02 beside its acre-feet.
        fig = (f"; rated {p.get('mgd_text') or _num(p['mgd_as_published'])} MGD"
               + (f" (about {p['af_yr_converted']:,} acre-feet a year)" if p.get("af_yr_converted") else "")
               + " as TWDB publishes the figure, which it calls both the plant's production and its design capacity")
    else:
        fig = "; TWDB publishes no figure for it"
    return (f"desalination plant: the nearest public water supply desalination plant TWDB tracks lies {_dist(d)} from the "
            f"centroid{where}{own}{what}{fig} (TWDB desalination plants, read {m.get('retrieved') or 'undated'}) — the "
            "plant serves its own system, under its own permits: not water available to the parcel, spare capacity "
            "or a buyer")
