"""What a groundwater district's own office says was pumped in its district, where it answered a records request —
from a printed report, data/water/district_reply_production.yaml, read by a person page by page, or from its own
readings, data/water/district_reply_production/<slug>_readings.json (import_district_production_readings.py), yearly sums
under a floor of three — read at render time from parcel.gcd on the groundwater line.

The rules say how much a tract MAY produce, the register (permitregisters.py) how much the district has permitted, its
published report (districtproduction.py) what it states was pumped, and this what its office sent when asked: the
latest year's total and its aquifers, and the run of years the report covers.

ONLY WHAT THE REPORT PRINTS. Each figure is the report's own, as printed. A total the report prints is said as printed
and never replaced by a sum of its parts, which may differ from it by a rounding, and nothing is summed into a whole
the report does not print. The store keeps no column that, beside the district's register, could give one permit's
volume back, so nothing said here can either.

WHAT IT IS NOT. A district-wide figure for a past year: not this parcel's water, not water available to a buyer, not a
sustainable yield and not a permit. A non-exempt total leaves out exempt wells.
"""
from __future__ import annotations

import functools
import json
import os

import yaml

import gcdnames

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_reply_production.yaml")
DIR = os.path.join(ROOT, "data", "water", "district_reply_production")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@functools.lru_cache(maxsize=1)
def _readings_stores() -> dict:
    """{the district's name as the store gives it: the store}, every readings store held."""
    out: dict = {}
    if not os.path.isdir(DIR):
        return out
    for f in sorted(os.listdir(DIR)):
        if f.endswith(".json"):
            with open(os.path.join(DIR, f), encoding="utf-8") as fh:
                d = json.load(fh)
            name = ((d or {}).get("meta") or {}).get("district")
            if name:
                out[name] = d
    return out


def reload() -> None:
    _load.cache_clear()
    _readings_stores.cache_clear()


def readings(gcd) -> dict | None:
    """The readings store for a parcel's district spelling, or None."""
    if not gcd or str(gcd).upper() == "NONE":
        return None
    for name, d in _readings_stores().items():
        if gcdnames.match(name, [str(gcd)]):
            return d
    return None


def entry(gcd) -> tuple[str, dict] | None:
    """(the store's district name, its reading) for a parcel's district spelling (the GCD layer's short name), or None."""
    if not gcd or str(gcd).upper() == "NONE":
        return None
    for name, d in (_load().get("districts") or {}).items():
        if gcdnames.match(name, [str(gcd)]):
            return name, d
    return None


def _af(v) -> str:
    return f"{v:,.0f}"


def _aquifers(used: dict) -> str:
    """'632 from the Carrizo-Wilcox, 3,725 from the Leona Gravel and 2,884 from the Trinity', in the report's order."""
    bits = [f"{_af(v)} from the {aq}" for aq, v in used.items()]
    return bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " and " + bits[-1]


def _readings_clause(d: dict) -> str:
    """The latest full year's sum of the District's readings, and the run of full years: a part year is not said."""
    m = d.get("meta") or {}
    full = {int(y): v for y, v in (d.get("years") or {}).items() if v.get("af") is not None and not v.get("partial")}
    if not full:
        return ""
    last = max(full)
    reported = str(m.get("date_is", "")).startswith("the date the reading was reported")
    out = (f"the District's own meter readings, sent in answer to a records request on {m.get('received')}, add to "
           f"{_af(full[last]['af'])} acre-feet {'reported' if reported else 'pumped'} in {last} from "
           f"{full[last]['wells_above_zero']} wells read above zero")
    if len(full) >= 3:
        lo, hi = min(full, key=lambda y: full[y]["af"]), max(full, key=lambda y: full[y]["af"])
        out += (f"; over {min(full)}–{last} a year's readings ran from {_af(full[lo]['af'])} ({lo}) to "
                f"{_af(full[hi]['af'])} ({hi}) acre-feet")
    if reported:
        out += ", each summed by the year it was reported, which is not always the year it was pumped"
    return out + " — the wells in the District's file, not every permit, and not this parcel's water"


def clause(gcd) -> str:
    """'' where no report or readings are held for the parcel's district."""
    e = entry(gcd)
    if not e:
        r = readings(gcd)
        return _readings_clause(r) if r else ""
    d = e[1]
    ys = d.get("years") or {}
    totals = {y: v["total_non_exempt_pumped_af"] for y, v in ys.items() if v.get("total_non_exempt_pumped_af") is not None}
    if not totals:
        return ""
    last = max(totals)
    out = (f"the District's office sent, in answer to a records request on {d.get('received')}, its own report of the "
           f"water its permitted wells used: {_af(totals[last])} acre-feet pumped from non-exempt wells in {last}")
    used = ys[last].get("used_af") or {}
    if used:
        out += f", by aquifer {_aquifers(used)}, as the report prints them"
    if len(totals) >= 3:
        lo, hi = min(totals, key=lambda y: totals[y]), max(totals, key=lambda y: totals[y])
        out += (f"; over {min(totals)}–{last} the total ran from {_af(totals[lo])} ({lo}) to {_af(totals[hi])} ({hi}) "
                f"acre-feet a year")
    return out + (" — what the District's permittees reported, district-wide, not this parcel's water and not water "
                  "available to a buyer, and exempt wells are outside it")
