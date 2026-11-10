"""The General Land Office's fee schedule for a right-of-way across state land in the parcel's region — the
`state_easement_rates` site line, at render time.

    data/market/glo_easement_rates.json (build_glo_easement_rates.py): what the GLO's easement application prints for a
    state fiscal year — an oil or gas pipeline's rate a rod by size, term and region, a power line's by capacity and
    region, the damages a rod on a new easement and the least a contract may cost — and each county's region, read off
    the application's regions map

The line speaks wherever the parcel's county is known: its region (Region 2, the bays and nineteen coastal counties, or
Region 3, the rest of the state; Region 1 is the Gulf), then what the schedule charges there — a pipeline up to 13 inches
and over 13 inches, for a 10-year term and a 20-year one, with the damages; a power line by capacity for a 10-year term,
with the damages; and the least a pipeline or power line contract may cost. A rod is 16.5 ft, and the charges are per
line, per crossing. The fiscal year is the state's, September 1 to August 31, and the line names it: the base rates may
rise each September 1, so a schedule for a year already past is said as that year's.

WHAT IT IS NOT. What the state charges to cross its own land: not what a private easement fetches, not an appraisal, and
not the charge on land the Permanent School Fund acquired or inside a city or its ETJ, where the rates are negotiated.
Silent where the parcel's county is not known, or before the store is built.
"""
from __future__ import annotations

import datetime as _dt
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PATH = os.path.join(ROOT, "data", "market", "glo_easement_rates.json")
IS_NOT = ("what the state charges to cross its own land: not what a private easement fetches, not an appraisal, and not "
          "the charge on land the Permanent School Fund acquired or inside a city or its ETJ, where the rates are "
          "negotiated")
CAPACITY_WORDS = (("under_69kv", "under 69 kV"), ("69_137kv", "at 69–137 kV"), ("138kv", "at 138 kV"),
                  ("over_138kv", "above 138 kV"))


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """The store, or {} without it."""
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def region(county: str | None) -> str | None:
    """"2" or "3" for a county the store knows, by its name as the roster spells it ("Harris", or "Harris County")."""
    if not county:
        return None
    name = county.strip()
    if name.lower().endswith(" county"):
        name = name[:-len(" county")].strip()
    return (_load().get("county_region") or {}).get(name)


def _usd(x: int) -> str:
    return f"${x:,}"


def _month(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{d:%B} {d.year}"


def clause(county: str | None) -> str | None:
    d = _load()
    reg = region(county)
    if not county or reg is None or not d.get("pipelines") or not d.get("power_lines"):
        return None
    m = d["meta"]
    name = county.strip()
    if name.lower().endswith(" county"):
        name = name[:-len(" county")].strip()
    n2 = sum(1 for r in d["county_region"].values() if r == "2")
    where = (f"Region 2, the bays and the {n2} coastal counties, {name} among them" if reg == "2"
             else f"Region 3, all of Texas but the Gulf and Region 2's bays and {n2} coastal counties")
    p, w = d["pipelines"], d["power_lines"]
    t10, t20 = p["terms"]["10"], p["terms"]["20"]
    small, big = t10["up_to_13"], t10["over_13"]
    pipe = (f"an oil or gas pipeline up to 13 inches, {_usd(small['region'][reg])} a rod for a 10-year term or "
            f"{_usd(t20['up_to_13']['region'][reg])} for 20 years, and over 13 inches {_usd(big['region'][reg])} or "
            f"{_usd(t20['over_13']['region'][reg])}, with damages of {_usd(small['damages'])} a rod "
            f"({_usd(big['damages'])} over 13 inches) on a new easement, and at least "
            f"{_usd(p['minimum_consideration']['10'])} for a 10-year contract")
    caps = w["capacities"]
    rates = [f"{_usd(caps[k]['region'][reg])} {words}" for k, words in CAPACITY_WORDS]
    dmg = sorted(caps[k]["damages"] for k, _w in CAPACITY_WORDS)
    rates[0] = rates[0].replace(" ", " a rod ", 1)
    power = (f"a power line, {rates[0]} for a 10-year term, {', '.join(rates[1:-1])} and {rates[-1]}, with damages of "
             f"{_usd(dmg[0])} to {_usd(dmg[-1])} a rod on a new easement, and at least "
             f"{_usd(w['minimum_consideration']['10'])}")
    start, end = m["fiscal_year_runs"]
    return (f"The General Land Office's schedule for a right-of-way across state land in {where}, as its easement "
            f"application prints it for fiscal year {m['fiscal_year']} ({_month(start)} to {_month(end)}): {pipe}; "
            f"{power}. A rod is 16.5 ft, the charges are per line, per crossing, and the base rates may rise each "
            f"September 1 with the CPI-U — {IS_NOT}")
