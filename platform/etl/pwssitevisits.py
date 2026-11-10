"""How the state FOUND a public water system's plant on inspection, read at
render time from data/water/pws_site_visits.json: each sanitary survey's grade
for the source, treatment, storage, pumps, distribution system, management,
compliance, data verification, security and finances, on EPA's seven-code
scale, and the history of significant deficiencies behind the latest one.

THE INSPECTION RECORD IS NOT THE WATER. A significant deficiency in the
distribution system is the inspector's finding about the plant on the day of
the visit. It is not a contaminant level, not a supply figure and not a
statement about capacity, and the clause ends by saying so. An absent survey is
an absent record, not a clean one; a category the state did not grade is left
out rather than read as satisfactory.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_site_visits.json")

WORDS = {"source_water": "the source", "treatment": "treatment", "finished_water_storage": "finished-water storage",
         "pumps": "pumps", "distribution": "the distribution system", "management_ops": "management/operations",
         "compliance": "compliance", "data_verification": "data verification", "security": "security",
         "financial": "finances", "other": "other"}
TAIL = (". A GRADE IS THE INSPECTOR'S FINDING ABOUT THE PLANT ON THE DAY OF THE VISIT, NOT A MEASUREMENT OF THE "
        "WATER AND NOT A STATEMENT ABOUT SUPPLY")
CYCLE_YEARS = 3


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def system(pwsid) -> dict | None:
    return (_load().get("systems") or {}).get(str(pwsid or "").strip().upper())


def county(name) -> dict | None:
    return (_load().get("by_county") or {}).get(str(name or "").strip())


def _d(iso) -> str:
    try:
        x = dt.date.fromisoformat(str(iso)[:10])
        return f"{x.day} {x.strftime('%B %Y')}"
    except ValueError:
        return str(iso)


def _list(keys) -> str:
    w = [str(WORDS.get(k, k)) for k in keys]
    if len(w) <= 1:
        return "".join(w)
    return ", ".join(w[:-1]) + " and " + w[-1]


def clause(pwsid) -> str:
    """What the surveys found at this system, latest first, then the history."""
    rec = system(pwsid)
    if not rec:
        return ""
    ls = rec.get("latest_survey")
    out = "; sanitary surveys (SDWIS site visits): "
    if not ls:
        n = rec.get("visits") or 0
        out += (f"no sanitary survey on record, only {n} other visit{'s' if n != 1 else ''}, the last on "
                f"{_d(rec['last_visit'])}")
    else:
        n = int(rec.get("sanitary_surveys") or 0)
        out += f"{n} on record, the latest on {_d(ls['date'])} "
        sig, minor, sd = ls.get("significant") or [], ls.get("minor") or [], ls.get("sanitary_defect") or []
        clean = sum(1 for v in (ls.get("grades") or {}).values() if v == "N")
        bits = []
        if sd:
            bits.append(f"recorded a SANITARY DEFECT in {_list(sd)}")
        if sig:
            bits.append(f"found a SIGNIFICANT DEFICIENCY in {_list(sig)}")
        if minor:
            bits.append(f"{'found ' if not bits else ''}minor deficiencies in {_list(minor)}")
        recs = [k for k, v in (ls.get("grades") or {}).items() if v == "R"]
        if recs:
            bits.append(f"{'made ' if not bits else ''}recommendations for {_list(recs)}")
        if bits:
            out += ", ".join(bits)
            if clean:
                out += f", and none in the other {clean} categor{'y' if clean == 1 else 'ies'} graded"
        elif clean:
            out += f"found no deficiency in any of the {clean} categor{'y' if clean == 1 else 'ies'} graded"
        else:
            out += "graded nothing — every category not evaluated, not applicable or left blank"
        nx = int(ls.get("not_evaluated") or 0)
        if nx and (bits or clean):
            out += f" ({nx} not evaluated)"
        k = int(rec.get("surveys_with_a_significant_deficiency") or 0)
        if k:
            last = rec.get("last_significant") or {}
            if last.get("date") and last["date"] != ls["date"]:
                out += (f"; the last significant deficiency before that was in {_list(last.get('categories') or [])}, "
                        f"at the survey of {_d(last['date'])}")
            out += f" — {k} of the {n} surveys recorded one"
        else:
            out += "; no survey on record has recorded a significant deficiency"
        y = ls.get("years_before_retrieval")
        if y is not None and y > CYCLE_YEARS and rec.get("type") == "CWS":
            out += (f"; {y:.0f} years since that survey, against the three-year cycle EPA's rules set for a "
                    f"community system (40 CFR 142.16(b)(3) surface water, 142.16(o)(2) ground water; five years "
                    f"where the state finds the record allows it)")
    ca = rec.get("coliform_assessments")
    if ca:
        c = int(ca.get("count") or 0)
        out += (f"; {c} Revised Total Coliform Rule assessment{'s' if c != 1 else ''}, the last a "
                f"{ca.get('last_level')} on {_d(ca.get('last'))} — an assessment is triggered by coliform-positive "
                f"samples and is a search for the cause, not a survey")
    return out + TAIL


def county_clause(name) -> str:
    """The county's inspection record in one breath, for a parcel outside every mapped system."""
    rec = county(name)
    if not rec or not rec.get("active_systems_with_a_survey"):
        return ""
    n = rec["active_systems_with_a_survey"]
    out = (f"; sanitary surveys are on record for {n:,} active system{'s' if n != 1 else ''} in the county: "
           f"{rec.get('active_systems_whose_latest_survey_found_a_significant_deficiency', 0):,} whose latest survey "
           f"found a significant deficiency, {rec.get('active_systems_with_a_significant_deficiency_in_some_survey', 0):,} "
           f"with one in some survey, {rec.get('active_systems_whose_latest_survey_is_over_five_years_old', 0):,} whose "
           f"latest survey is more than five years old")
    return out + " — grades about the plants on the day of the visit, never about the water"
