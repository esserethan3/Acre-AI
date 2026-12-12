"""What a groundwater district's own office says was pumped in its district, where it answered a records request —
from a printed report, a chart it made or a summary sheet the District typed itself,
data/water/district_reply_production.yaml, read by a person page by page, bar by bar or cell by cell, or from its own
readings, data/water/district_reply_production/<slug>_readings.json (import_district_production_readings.py), yearly
sums under a floor of three — read at render time from parcel.gcd on the groundwater line.

The rules say how much a tract MAY produce, the register (permitregisters.py) how much the district has permitted, its
published report (districtproduction.py) what it states was pumped, and this what its office sent when asked: the
latest year's total and its aquifers or permit classes, what its permits total where the same sheet says, and the run
of years the report covers; and, where a district's yearly report estimates its exempt wells' use and the share of it
that drilled oil and gas wells, those estimates, said apart from what its permit holders reported.

ONLY WHAT THE REPORT PRINTS. Each figure is the report's own, as printed. A total the report prints is said as printed
and never replaced by a sum of its parts, which may differ from it by a rounding, and nothing is summed into a whole
the report does not print: a chart that prints each aquifer's bar and no total is said bar by bar, as printed, and a
bar fewer than three permits made is held back and named as held back, with no figure. The store keeps no column
that, beside the district's register, could give one permit's volume back, so nothing said here can either.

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


# the year's total, as each kind of report names it: (what the office sent, the total's words, how the clause ends)
_ENDS = (" — what the District's permittees reported, district-wide, not this parcel's water and not water available "
         "to a buyer, and exempt wells are outside it")
_REPORTS = {
    "total_non_exempt_pumped_af": ("its own report of the water its permitted wells used",
                                   "acre-feet pumped from non-exempt wells in {y}", _ENDS),
    "total_reported_production_af": ("its own summary of the water used against what it has permitted",
                                     "acre-feet of reported production in {y}", _ENDS),
    "total_used_af": ("its own sheet of the acre-feet used in the District each year", "acre-feet used in {y}",
                      " — the sheet's own total of its {uses} use, district-wide, not this parcel's water and not water "
                      "available to a buyer"),
    "total_used_reported_af": ("its own yearly water-use reports", "acre-feet used in {y}",
                               " — what the District's permit holders reported, district-wide, not this parcel's water and "
                               "not water available to a buyer"),
    "total_billed_af": ("its own billing sheets for its metered production wells", "acre-feet billed in {y}",
                        " — what the District billed the owners of its metered production wells for, district-wide, not "
                        "this parcel's water and not water available to a buyer"),
}


def _small(v) -> str:
    """'2.6' for a figure under ten, which a whole number would round away; '403' otherwise."""
    return f"{v:,.1f}" if v < 10 else _af(v)


def _aquifers(used: dict) -> str:
    """'632 from the Carrizo-Wilcox, 3,725 from the Leona Gravel and 2,884 from the Trinity', in the report's order."""
    bits = [f"{_af(v)} from the {aq}" for aq, v in used.items()]
    return bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " and " + bits[-1]


def _classes(by_class: dict) -> str:
    """'1,167 under Class A, 2,566 under Class B and 24,279 under Class C', in the sheet's order."""
    bits = [f"{_af(v)} under {c}" for c, v in by_class.items()]
    return bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " and " + bits[-1]


def _words(xs: list) -> str:
    xs = [str(x) for x in xs]
    return "" if not xs else xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _chart_clause(d: dict) -> str:
    """A chart that prints each aquifer's bar and no total: the latest year's bars as printed, to the tenth the chart
    gives, never summed into a whole, and the bars the store holds back named as held back."""
    bars = {y: v["used_af"] for y, v in (d.get("years") or {}).items() if v.get("used_af")}
    if not bars:
        return ""
    last = max(bars)
    said = [f"{v:,.1f} from the {aq}" for aq, v in bars[last].items()]
    said[0] = said[0].replace(" from the ", " acre-feet from the ", 1)
    out = (f"the District's office sent, in answer to a records request on {d.get('received')}, its own chart of "
           f"{last}'s reported production by aquifer: {_words(said)}, as the chart prints them, with no total")
    held = [f"its {aq} bar, {why}," for aq, why in (d.get("held_back") or {}).items()]
    if held:
        out += f", and {_words(held)} not said"
    return out + (" — what was reported to the District, district-wide, not this parcel's water and not water "
                  "available to a buyer")


def _readings_clause(d: dict, county=None) -> str:
    """The latest full year's sum of the District's readings, and the run of full years: a part year is not said.
    Where the store splits a year (import_district_production_readings.py's second version), the parcel's county's
    share and the oil and gas class's, each only where the store states its sum. A store whose rows are a permit's
    yearly figure (a_row_is permit) is said as production figures by permit, not as meter readings."""
    m = d.get("meta") or {}
    full = {int(y): v for y, v in (d.get("years") or {}).items() if v.get("af") is not None and not v.get("partial")}
    if not full:
        return ""
    last = max(full)
    reported = str(m.get("date_is", "")).startswith("the date the reading was reported")
    permits = m.get("a_row_is") == "permit"
    if permits:
        out = (f"the District's own production figures by permit, sent in answer to a records request on "
               f"{m.get('received')}, add to {_af(full[last]['af'])} acre-feet produced in {last} under "
               f"{full[last]['permits_above_zero']:,} permits with a figure above zero")
    else:
        out = (f"the District's own meter readings, sent in answer to a records request on {m.get('received')}, add to "
               f"{_af(full[last]['af'])} acre-feet {'reported' if reported else 'pumped'} in {last} from "
               f"{full[last]['wells_above_zero']} wells read above zero")
    who = "permits" if permits else "wells"
    here = ((full[last].get("by_county") or {}).get(str(county)) or {}) if county else {}
    if here.get("af") is not None:
        out += f", {_af(here['af'])} of it in {county} County from {here['above_zero']:,} {who}"
    og = (full[last].get("by_use") or {}).get("oil_and_gas") or {}
    if og.get("af") is not None:
        out += (f", and {_small(og['af'])} of it from the {og['above_zero']:,} {who} whose use the District gives as "
                f"supplying oil and gas production")
    elif og.get("above_zero"):
        out += (f"; the {who} whose use the District gives as supplying oil and gas production are too few to state "
                f"apart that year")
    if len(full) >= 3:
        lo, hi = min(full, key=lambda y: full[y]["af"]), max(full, key=lambda y: full[y]["af"])
        out += (f"; over {min(full)}–{last} a year's {'figures' if permits else 'readings'} ran from "
                f"{_af(full[lo]['af'])} ({lo}) to {_af(full[hi]['af'])} ({hi}) acre-feet")
    if reported:
        out += ", each summed by the year it was reported, which is not always the year it was pumped"
    if permits:
        return out + " — the permits in the District's file, district-wide, and not this parcel's water"
    return out + " — the wells in the District's file, not every permit, and not this parcel's water"


def clause(gcd, county=None) -> str:
    """'' where no report or readings are held for the parcel's district. county, the parcel's, picks its county's
    share of a year where a readings store states one."""
    e = entry(gcd)
    if not e:
        r = readings(gcd)
        return _readings_clause(r, county) if r else ""
    d = e[1]
    ys = d.get("years") or {}
    key = next((k for k in _REPORTS if any(v.get(k) is not None for v in ys.values())), None)
    if key is None:
        return _chart_clause(d) if d.get("prints_no_total") else ""
    sent, said, end = _REPORTS[key]
    totals = {y: v[key] for y, v in ys.items() if v.get(key) is not None}
    last = max(totals)
    out = (f"the District's office sent, in answer to a records request on {d.get('received')}, {sent}: "
           f"{_af(totals[last])} {said.format(y=last)}")
    if ys[last].get("draft"):
        out += " by the District's draft report"
    if isinstance(ys[last].get("permitted_af"), (int, float)):
        out += f", against {_af(ys[last]['permitted_af'])} acre-feet permitted"
    used = ys[last].get("used_af") or {}
    if used:
        out += f", by aquifer {_aquifers(used)}, as the report prints them"
    by_class = ys[last].get("by_class_af") or {}
    if by_class:
        out += f", by permit class {_classes(by_class)}, as the summary prints them"
    permitted, counts = d.get("permitted_af") or {}, d.get("permits_by_class") or {}
    if permitted.get("total") is not None and counts:
        n = sum(v for k, v in counts.items() if k != "note")
        out += (f", against {_af(permitted['total'])} acre-feet permitted as of {permitted.get('as_of')}, in the {n} "
                f"permits it counts by class")
    if len(totals) >= 3:
        lo, hi = min(totals, key=lambda y: totals[y]), max(totals, key=lambda y: totals[y])
        out += (f"; over {min(totals)}–{last} the total ran from {_af(totals[lo])} ({lo}) to {_af(totals[hi])} ({hi}) "
                f"acre-feet a year")
    uses = _words([u.lower() for u in d.get("uses_as_printed") or []])
    if "{uses}" in end and not uses:
        return ""                       # a sheet's total is said with the uses it adds, or not at all
    out += end.replace("{uses}", uses)
    ex = ys[last].get("exempt_af")
    if isinstance(ex, (int, float)):    # the District's own estimate for wells it does not permit, said apart from the rest
        og = ys[last].get("oil_gas_af")
        out += (f"; beside it the District estimates its exempt wells used {_af(ex)} acre-feet in {last}"
                + (f", about {_small(og)} of it to drill oil and gas wells" if isinstance(og, (int, float)) else ""))
    return out
