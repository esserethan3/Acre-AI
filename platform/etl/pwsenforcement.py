"""What the state DID about a public water system's violations, read at render
time from data/water/pws_enforcement.json: the formal actions SDWIS records
(formal notices of violation, administrative orders with and without a
penalty, boil-water orders, hook-up or extension bans, court actions) and the
outcomes recorded afterwards (compliance achieved, a variance or waiver,
unresolved), in EPA's own action vocabulary.

AN ENFORCEMENT ACTION IS THE STATE'S RESPONSE, DATED. A boil-water order says
the state ordered one on a day; it is not a measurement of the water and not a
statement about supply. The informal notices and reminders are not in the
store, so "no formal action" is the absence of formal action, not of
correspondence, and the clause says which.

WHAT AN ACTION WAS FOR comes from SDWIS's own association table, carried on
each formal action as `over`: the violations it was recorded against, how many
of them health-based, and the contaminants. The clause says "over an arsenic
MCL violation" only when the record links them, "over monitoring, reporting or
other violations" when it links only those, and "with no violation linked to
it in the record" when the association is absent — never an action over
nothing.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_enforcement.json")

TAIL = (". AN ENFORCEMENT ACTION IS THE STATE'S RESPONSE TO A VIOLATION, DATED — NOT A MEASUREMENT OF THE WATER "
        "AND NOT A STATEMENT ABOUT SUPPLY; informal notices are not counted here, and what an action was over is "
        "SDWIS's own association of action to violation, not an inference from dates")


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


def _n(n, word) -> str:
    return f"{n:,} {word}{'s' if n != 1 else ''}"


# EPA's violation categories, in words; the contaminant names stay exactly as
# EPA's reference member spells them (a treatment-technique violation's
# "contaminant" is the rule it was under, e.g. "Revised Total Coliform Rule").
CATEGORY = {"MCL": "over a maximum contaminant level", "MRDL": "over a disinfectant residual level",
            "TT": "treatment technique", "MR": "monitoring/reporting", "MON": "monitoring", "RPT": "reporting",
            "Other": "other"}


def _cats(cats: dict) -> str:
    return ", ".join(f"{n:,} {CATEGORY.get(k, k)}" for k, n in cats.items())


def _over(o) -> str:
    """What one action was recorded against, from its `over` summary; "" for a store without one."""
    if not isinstance(o, dict):
        return ""
    v, hb = int(o.get("violations") or 0), int(o.get("health_based") or 0)
    if not v:
        return ", with no violation linked to it in the record"
    out = f", over {_n(v, 'violation')}"
    cats = o.get("categories") or {}
    if cats:
        out += f" ({_cats(cats)})"
    if hb:
        out += f", {hb:,} of them HEALTH-BASED"
        names = [c for c in (o.get("contaminants") or []) if c]
        if names:
            out += f": {', '.join(names)}"
    else:
        out += ", none of them health-based"
    return out


def clause(pwsid) -> str:
    """The formal record against this system, latest action first, then the outcomes."""
    rec = system(pwsid)
    if not rec:
        return ""
    f = rec.get("formal")
    o = rec.get("outcomes") or {}
    out = "; enforcement (SDWIS): "
    if f:
        out += f"{_n(f['count'], 'formal action')} on record {f['first'][:4]}–{f['last'][:4]}"
        bits = []
        nov, op, onp, boil, ban, court = (f.get("notices_of_violation"), f.get("orders_with_penalty"),
                                          f.get("orders_without_penalty"), f.get("boil_water_orders"),
                                          f.get("hookup_or_extension_bans"), f.get("court_actions"))
        if nov:
            bits.append(f"{_n(nov['count'], 'formal notice')} of violation")
        if op or onp:
            n = (op or {}).get("count", 0) + (onp or {}).get("count", 0)
            bits.append(f"{_n(n, 'administrative order')}" + (f" ({op['count']:,} with a penalty)" if op else ""))
        if boil:
            bits.append(f"{_n(boil['count'], 'boil-water order')}")
        if ban:
            bits.append(f"{_n(ban['count'], 'HOOK-UP OR EXTENSION BAN')}")
        if court:
            bits.append(f"{_n(court['count'], 'court action')}")
        if bits:
            out += " — " + ", ".join(bits)
        if f.get("over_health_based") is not None:
            ohb, unl = int(f.get("over_health_based") or 0), int(f.get("unlinked") or 0)
            if ohb:
                out += f"; {ohb:,} of them recorded against a HEALTH-BASED violation"
                names = [c for c in (f.get("health_based_contaminants") or []) if c]
                if names:
                    out += f" ({', '.join(names)})"
                if unl:
                    out += f" and {unl:,} with no violation linked in the record"
            elif unl >= int(f.get("count") or 0):
                out += "; none of them linked to a violation in the record"
            else:
                out += "; none of them recorded against a health-based violation"
                if unl:
                    out += f", {unl:,} with no violation linked in the record"
        lat = f.get("latest") or {}
        if lat:
            out += f"; the latest a {lat['means']} on {_d(lat['date'])}" + _over(lat.get("over"))
        if boil:
            out += f"; the last boil-water order {_d(boil['last'])}" + _over(boil.get("last_over"))
        if ban:
            out += f"; THE LAST HOOK-UP OR EXTENSION BAN {_d(ban['last'])} — a ban is the one action here that speaks to new connections"
        if f.get("federal"):
            out += f"; {_n(f['federal'], 'federal action')} among them"
    else:
        out += "no formal action on record"
    ach = o.get("compliance_achieved")
    if ach:
        out += f"; the state recorded compliance achieved {_n(ach['count'], 'time')}, the last {_d(ach['last'])}"
    var = o.get("variance_or_waiver")
    if var:
        out += f"; a variance or waiver on record: {var['last_means']}, {_d(var['last'])}"
    unr = o.get("unresolved")
    if unr:
        out += f"; recorded UNRESOLVED {_n(unr['count'], 'time')}, the last {_d(unr['last'])}"
    return out + TAIL


def county_clause(name) -> str:
    """The county's formal enforcement record in one breath."""
    rec = county(name)
    if not rec or not rec.get("active_systems_with_a_formal_action"):
        return ""
    since = meta().get("since_recent") or 2020
    n = rec["active_systems_with_a_formal_action"]
    out = (f"; SDWIS records a formal enforcement action against {n:,} active system{'s' if n != 1 else ''} in the county, "
           f"{rec.get('active_systems_with_a_formal_action_since_recent', 0):,} since {since} — "
           f"{rec.get('active_systems_with_an_order_since_recent', 0):,} under an administrative order and "
           f"{rec.get('active_systems_with_a_boil_water_order_since_recent', 0):,} under a boil-water order in that time")
    if "active_systems_with_a_formal_action_over_health_based_since_recent" in rec:
        out += (f", {rec['active_systems_with_a_formal_action_over_health_based_since_recent']:,} of them with an action "
                f"recorded against a health-based violation")
    return out + " — the state's responses, never measurements of the water"
