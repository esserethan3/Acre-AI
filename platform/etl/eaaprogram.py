"""What governs groundwater inside the Edwards Aquifer Authority, read at render
time from data/water/eaa_program.json (read_eaa_program.py).

The Authority's eight counties have NO adopted desired future condition for the
Edwards (Balcones Fault Zone): GMA 10 declared it non-relevant for joint
planning because the Authority is exempt from that process by statute. No
adopted condition is not the same as no rules, and this is the rules.

Four facts, and each is a different kind of fact:

  THE CAP is a closed pool, not a ceiling. 572,000 acre-feet a year under initial
  regular permits, which the rule fixes in BOTH directions -- "shall not exceed,
  nor be less than". A new user does not apply for an allocation here; they
  acquire rights that already exist. That is the single difference from a Chapter
  36 district most likely to be missed by someone reading across the state.

  CRITICAL PERIOD is about RELIABILITY, not permission. A permit holder's
  authorised volume is cut by a stated percentage while a stage is in force --
  to 44 percent at Stage V in both pools. A permitted acre-foot in this aquifer
  is not an acre-foot in a drought, and a supply sized on the permit volume alone
  is oversized.

  AND THE TRIGGER RULE IS ASYMMETRIC. A stage tightens when ANY one trigger's
  10-day average falls below it, and loosens only when ALL of them are back
  above. Restrictions arrive faster than they leave.

  AND THE POOL IS ALREADY ISSUED. The Authority's own published Permit Holders
  List accounts for 571,299.5 of the 572,000 acre-feet (read 2026-11-07) -- 700.5 apart --
  so "acquire existing rights" is not a theoretical route but the only one. That
  register also carries the split that decides the question on a tract with a
  history of irrigation: BASE irrigation groundwater must pass with the
  ownership of the historically irrigated land, while unrestricted may be moved
  to other land with the Authority's approval, and the county shares run from 48
  percent base in Uvalde to 1 percent in Comal. Aggregates only -- no holder is
  named anywhere in this project.

The clause never says how much a particular tract could obtain. Nothing in the
rules answers that: it depends on what rights are for sale.
"""
from __future__ import annotations

import functools

import eaawithdrawals
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "eaa_program.json")
PERMITS = os.path.join(ROOT, "data", "water", "eaa_permits.json")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, set]:
    if not os.path.exists(PATH):
        return {}, set()
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    keys = {_key(c) for c in (d.get("meta", {}).get("counties") or [])}
    return d, keys


@functools.lru_cache(maxsize=1)
def _register() -> dict:
    """The Authority's published permit register, in aggregate.

    Built by read_eaa_permits.py from the Permit Holders List's own CSV export,
    with the holder names, permit numbers and entity numbers dropped at the row.
    """
    if not os.path.exists(PERMITS):
        return {}
    with open(PERMITS, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()
    _register.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\s+county$", "", str(s or "").strip().lower()))


def covers(county) -> bool:
    return _key(county) in _load()[1]


def register_clause(county) -> str:
    """How much of the closed pool is already issued, and how it is held.

    Three facts, each doing different work. The pool is issued to within a few
    hundred acre-feet, so "acquire existing rights" is not a theoretical route
    but the only one. The county's own share says how much of it sits here.
    And the base/unrestricted split says whether the irrigation water on a tract
    with a history of irrigation is water that stays with the land -- base
    irrigation groundwater must pass with the historically irrigated land -- or
    water that may have been sold off it years ago.

    It never says that a particular tract holds a permit. The register's place of
    use is not read into this project at all.
    """
    d = _register()
    # Gated on the Authority's own eight counties as well as on the register,
    # because the "no permit listed here" sentence below says the Authority's
    # plan reaches this county -- which is true of Caldwell and false of Travis.
    if not d or not covers(county):
        return ""
    k = _key(county)
    hit = next((c for c in d.get("by_county", {}) if _key(c) == k), None)
    cap = d.get("against_the_statutory_cap") or {}
    t = d["totals"]
    head = (f"Of that pool, the Authority's own published Permit Holders List accounts for "
            f"{t['authorized_acre_feet_per_year']:,.0f} acre-feet a year across "
            f"{t['permits']:,} permits")
    if cap:
        head += (f", within {cap['difference_acre_feet_per_year']:,.0f} acre-feet of the "
                 f"{cap['cap_acre_feet_per_year']:,} the rule fixes — it is issued, not waiting")
    if hit is None:
        return (f" · {head}. The register lists NO permit in this county, which is an observation "
                f"about the register and not a statement that no Edwards water is used here: the "
                f"Authority's plan reaches this county, and a tract here would be buying rights "
                f"that sit elsewhere in the pool"
                # And what the Authority's own report says was pumped here, if it
                # breaks this county out at all (eaawithdrawals.py).
                + eaawithdrawals.clause(county))
    c = d["by_county"][hit]
    uses = ", ".join(f"{u.lower()} {v['authorized_acre_feet_per_year']:,.0f}"
                     for u, v in c["by_use"].items())
    out = (f" · {head}, of which this county holds {c['authorized_acre_feet_per_year']:,.0f} "
           f"acre-feet across {c['permits']:,} permits ({uses})")
    if c["base_irrigation_acre_feet_per_year"] > 0:
        share = c["base_irrigation_acre_feet_per_year"] / c["authorized_acre_feet_per_year"]
        out += (f". {c['base_irrigation_acre_feet_per_year']:,.0f} acre-feet of the county's total "
                f"({share:.0%}) is BASE irrigation groundwater, which rule 711.10(25) requires to "
                f"pass with the ownership of the historically irrigated land; the rest is "
                f"unrestricted and § 711.95(a) lets it be moved to other land with the Authority's "
                f"approval. On a tract with a history of irrigation that is the question to ask "
                f"first — whether the severable share went with a previous sale")
    # Issued is not pumped: the Authority's Hydrologic Data Report, by county
    # and class, beside the register's authorised volume (eaawithdrawals.py).
    out += eaawithdrawals.clause(county, authorised_af=c["authorized_acre_feet_per_year"])
    return out + ". Aggregates only; no holder is named in this project"


def clause(county, gcd=None) -> str:
    """The Authority's cap and critical period for one of its counties, or ''.

    Rendered for a county the Authority's own approved plan names. `gcd` is
    accepted and ignored on purpose: a parcel stamped with a different district
    may still sit over the Edwards inside the Authority, and a parcel stamped
    with the Authority may be over another aquifer entirely -- which the clause
    says rather than assumes.
    """
    d, _ = _load()
    if not d or not covers(county):
        return ""
    m, cap, cp = d["meta"], d["cap"], d["critical_period"]
    pools = []
    for pool, rows in cp["pools"].items():
        cuts = [r for r in rows if r["withdrawal_reduction"]]
        if not cuts:
            continue
        first, last = cuts[0], cuts[-1]
        well = cp["index_wells"].get(pool, "the index well")
        pools.append(f"the {pool.title()} runs from Stage {first['stage']} at "
                     f"{first['withdrawal_reduction']} to Stage {last['stage']} at "
                     f"{last['withdrawal_reduction']}, triggered on {well} at "
                     f"{last['index_well_ft_msl_below'].lstrip('<')} ft mean sea level or springflow "
                     f"below"
                     # the stored value keeps the source's "<" because the cell is a
                     # threshold; the sentence already says "below", so it goes here
                     + (f" {last['comal_springs_cfs_below'].lstrip('<')} cfs at Comal Springs"
                        if last["comal_springs_cfs_below"] else " its stated level"))
    return (f" — and this county sits inside the {m['authority']}, where there is NO adopted desired "
            f"future condition for the Edwards (Balcones Fault Zone) at all, because GMA 10 declared it "
            f"non-relevant for joint planning and the Authority is exempt from that process by statute. "
            f"What governs instead: a statutory pool of {cap['acre_feet_per_year']:,} acre-feet a year "
            f"under initial regular permits from {cap['from']}, which {cap['rule'].split(' ', 2)[1]} fixes "
            f"in BOTH directions — so new production is obtained by ACQUIRING existing permitted "
            f"rights, not by applying for a per-acre allocation, and this project states no volume a tract "
            f"here could obtain. And a reliability term that a permit volume alone hides: in critical "
            f"period, an authorised volume is CUT while the stage is in force — "
            + "; ".join(pools)
            + f". The stage tightens when ANY one trigger's 10-day average falls below it and loosens only "
              f"when ALL are back above, so restrictions arrive faster than they leave. A permitted "
              f"acre-foot here is not an acre-foot in a drought (Authority rules, read from the document "
              f"at {m['source_url']})"
            + register_clause(county))
