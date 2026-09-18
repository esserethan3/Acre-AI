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
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_enforcement.json")

TAIL = (". AN ENFORCEMENT ACTION IS THE STATE'S RESPONSE TO A VIOLATION, DATED — NOT A MEASUREMENT OF THE WATER "
        "AND NOT A STATEMENT ABOUT SUPPLY; informal notices are not counted here")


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
        lat = f.get("latest") or {}
        if lat:
            out += f"; the latest a {lat['means']} on {_d(lat['date'])}"
        if boil:
            out += f"; the last boil-water order {_d(boil['last'])}"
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
    return out + " — the state's responses, never measurements of the water"
