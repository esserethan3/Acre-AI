"""What a groundwater district's own office says was pumped in its district, where it answered a records request with
a printed report — data/water/district_reply_production.yaml, read by a person page by page, read at render time from
parcel.gcd on the groundwater line.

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
import os

import yaml

import gcdnames

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_reply_production.yaml")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def reload() -> None:
    _load.cache_clear()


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


def clause(gcd) -> str:
    """'' where no report is held for the parcel's district."""
    e = entry(gcd)
    if not e:
        return ""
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
