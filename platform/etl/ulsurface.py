"""University Lands' published surface rates, beside the nearest of its sections — the `ul_surface` site line, at render
time.

    rates     data/oil/university_lands_surface.json (build_university_lands.py): what University Lands' Rate and Damage
              Schedule charges an operator on its land, each figure with its section, and the day the schedule took effect
    sections  data/overlays/university_lands.geojson, found as the ul_water line finds them (ulwater.near)

The line speaks where a University Lands section holds the centroid or lies within 25 mi of it, as the ul_water line
does: which section, how far, then what the schedule charges for a new well location by measured depth, a new pipeline
easement by pipe size (for University Lands' own oil and gas lessees and for others), a road easement, caliche and a frac
pit. A rod is 16.5 ft.

WHAT IT IS NOT. University Lands' charges for its own land: not a market rate, not what an operator would pay for this
parcel's surface, and not what any other owner charges or is paid. Silent beyond 25 mi of every section, or before the
stores are built.
"""
from __future__ import annotations

import functools
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ulwater                                                             # noqa: E402

PATH = os.path.join(ROOT, "data", "oil", "university_lands_surface.json")
IS_NOT = "University Lands' charges for its own land: not a market rate, and not what any other owner charges or is paid"
IS_NOT_NEAR = ("University Lands' charges for its own land: not a market rate, not what an operator would pay for this "
               "parcel's surface, and not what any other owner charges or is paid")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """The surface store, or {} without it."""
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()
    ulwater.reload()


def meta() -> dict:
    return _load().get("meta") or {}


def _ft(n: int) -> str:
    return f"{n:,} ft"


def _usd(x: float) -> str:
    """$68, $16,000 and $0.50: whole dollars without cents, the rest to the cent."""
    return f"${x:,.0f}" if float(x).is_integer() else f"${x:,.2f}"


def charges(rates: dict, effective: str | None = None) -> str:
    """What the schedule charges on the surface, as the line gives it."""
    u = _usd
    lo = rates["locations"]
    t1, t2, t3, t4 = lo["tiers"]
    pl, po = rates["pipelines"]["ul_lessee"], rates["pipelines"]["other"]
    a, b, c, d = pl["sizes"]
    other = ", ".join(u(x["min_usd_per_rod"]) for x in po["sizes"][:-1]) + f" and {u(po['sizes'][-1]['min_usd_per_rod'])}"
    term = (f"on a term of {pl['max_term_years']} years at most" if pl["max_term_years"] == po["max_term_years"]
            else f"on terms of {pl['max_term_years']} and {po['max_term_years']} years at most")
    rd, ca, fp = rates["roads"], rates["caliche"], rates["frac_pits"]
    fw, pw = fp["fresh_water"], fp["produced_water"]
    return (f"University Lands' Rate and Damage Schedule, effective {ulwater._date(effective or rates['effective'])}, "
            f"charges {u(t1['usd'])} for a new well location below {_ft(t1['md_ft_under'])} of measured depth, "
            f"{u(t2['usd'])} to {_ft(t2['md_ft_to'])}, {u(t3['usd'])} to {_ft(t3['md_ft_to'])} and {u(t4['usd'])} deeper, "
            f"the horizontal section counted in the depth, and {u(lo['each_added_wellbore_usd'])} for each more wellbore "
            f"on the pad; for a new pipeline easement, at least {u(a['min_usd_per_rod'])} a rod (16.5 ft) below "
            f"{a['under_in']} inches, {u(b['min_usd_per_rod'])} below {b['under_in']}, {u(c['min_usd_per_rod'])} below "
            f"{c['under_in']} and {u(d['min_usd_per_rod'])} at {d['from_in']} or more for its own oil and gas lessees, and "
            f"{other} for others, {term}; at least {u(rd['easement_min_usd_per_rod'])} a rod for a road easement "
            f"{rd['max_width_ft']} ft wide at most; at least {u(ca['on_ul_min_usd_per_yd3'])} a cubic yard for caliche "
            f"used on its land and {u(ca['off_ul_min_usd_per_yd3'])} off it; and, on a {fp['contract_years']}-year "
            f"contract, a negotiated {u(fw['usd_per_sqft'])} a square foot for a fresh-water frac pit, at least "
            f"{u(fw['min_usd'])}, and {u(pw['usd_per_sqft'])} for a produced-water one, at least {u(pw['min_usd'])}")


def clause(lat, lon) -> str | None:
    d = _load()
    if not d.get("rates"):
        return None
    w = ulwater.near(lat, lon)
    if w is None:
        return None
    if w["inside"]:
        where = f"The centroid lies in University Lands' {ulwater._name(w['inside'])}"
        tail = IS_NOT
    else:
        p = w["nearest"]
        where = (f"University Lands' nearest section, {ulwater._name(p)}, lies {ulwater._dist(p['distance_m'])} from the "
                 f"centroid")
        tail = IS_NOT_NEAR
    return f"{where}; {charges(d['rates'], d.get('meta', {}).get('published'))} — {tail}"
