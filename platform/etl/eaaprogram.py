"""What governs groundwater inside the Edwards Aquifer Authority, read at render
time from data/water/eaa_program.json (read_eaa_program.py).

The Authority's eight counties have NO adopted desired future condition for the
Edwards (Balcones Fault Zone): GMA 10 declared it non-relevant for joint
planning because the Authority is exempt from that process by statute. No
adopted condition is not the same as no rules, and this is the rules.

Three facts, and each is a different kind of fact:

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

The clause never says how much a particular tract could obtain. Nothing in the
rules answers that: it depends on what rights are for sale.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "eaa_program.json")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, set]:
    if not os.path.exists(PATH):
        return {}, set()
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    keys = {_key(c) for c in (d.get("meta", {}).get("counties") or [])}
    return d, keys


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\s+county$", "", str(s or "").strip().lower()))


def covers(county) -> bool:
    return _key(county) in _load()[1]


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
              f"at {m['source_url']})")
