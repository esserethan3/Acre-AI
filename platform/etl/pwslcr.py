"""What a public water system's TAPS showed, read at render time from
data/water/pws_lcr.json: the 90th percentile of lead (and, where the state
reports it, copper) across the customer homes sampled in each round of
lead-and-copper monitoring, as SDWIS carries it.

THE ONE TAP-WATER CHEMISTRY FIGURE EPA HOLDS PER SYSTEM, and the clause spends
most of its words on what it is not. It is a statistic over the plumbing of the
homes that were sampled and the corrosivity of the water reaching them. It is
not a measurement at any tap, not a measurement of the source water, and a new
service line to a new building is not the plumbing that was sampled.

A RECORDED ZERO IS READ AS A NONDETECT. No Texas row carries a less-than sign,
and 6,820 lead rows carry exactly 0: SDWIS's entry for a round whose
90th-percentile sample was below the reporting level. The clause says
"recorded as 0" and says what that means; it never says lead was measured at
nothing. A signed value, should one ever arrive, is presented as a bound.

COPPER IS AN EXCEPTION RECORD. Every copper row Texas carries is at or above the
action level, which the store measures on each build; so the absence of a
copper row is the absence of an exceedance record, and the clause says that
rather than "no copper".
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "pws_lcr.json")

TAIL = (". THAT IS A DISTRIBUTION STATISTIC ACROSS THE PLUMBING OF THE HOMES SAMPLED, NOT A MEASUREMENT "
        "AT THIS PROPERTY — a new service line to a new building is not the plumbing that was sampled")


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


def _mgl(v) -> str:
    s = f"{float(v):.4f}".rstrip("0").rstrip(".")
    return s or "0"


def _month(iso) -> str:
    try:
        return dt.date.fromisoformat(str(iso)[:10]).strftime("%B %Y")
    except ValueError:
        return str(iso)


def _levels() -> tuple[float, float, float]:
    al = meta().get("action_levels_mg_l") or {}
    return (float(al.get("lead", 0.015)), float(al.get("copper", 1.3)),
            float(al.get("lead_from_2027_11_01", 0.010)))


def _copper_is_exception_only() -> bool:
    c = meta().get("counts") or {}
    return bool(c.get("copper_rows")) and c.get("copper_rows_at_or_above_action_level") == c.get("copper_rows")


def clause(pwsid) -> str:
    """What this system's lead-and-copper rounds showed, and what that is not."""
    rec = system(pwsid)
    if not rec:
        return ""
    lead_al, cu_al, al27 = _levels()
    n = int(rec.get("lead_rounds") or 0)
    out = "; lead and copper at the tap (SDWIS): "
    if n:
        lat = rec["latest_lead"]
        out += (f"{n} sampling round{'s' if n != 1 else ''} on record since {rec['first_period_end'][:4]}, "
                f"the latest (period ending {_month(lat['period_end'])}) ")
        if lat.get("recorded_as_zero"):
            out += ("RECORDED AS 0 — SDWIS's entry for a round whose 90th-percentile sample was below the "
                    "reporting level, not a measured zero")
        elif lat.get("sign"):
            out += (f"reported as {lat['sign']}{_mgl(lat['mg_l'])} mg/L lead at the 90th-percentile tap — a "
                    f"bound, not an exact figure")
        else:
            out += (f"put the 90th-percentile tap at {_mgl(lat['mg_l'])} mg/L lead against the "
                    f"{_mgl(lead_al)} mg/L action level")
            if float(lat["mg_l"]) >= lead_al:
                out += ", AT OR ABOVE IT"
        k = int(rec.get("lead_rounds_at_or_above_action_level") or 0)
        if k:
            out += (f"; {k} round{'s' if k != 1 else ''} reached the action level, the last ending "
                    f"{_month(rec['lead_last_at_or_above_action_level_period_end'])}")
        else:
            out += "; no round reached the action level"
        more = int(rec.get("lead_rounds_above_2027_action_level") or 0) - k
        if more > 0:
            out += (f", and {more} more sat between {_mgl(al27)} and {_mgl(lead_al)} mg/L — above the "
                    f"level the 2024 rule brings in from November 2027")
    else:
        out += "no completed lead round on record"
    cu = rec.get("latest_copper")
    if cu:
        out += (f"; copper: a 90th-percentile of {_mgl(cu['mg_l'])} mg/L, over the {_mgl(cu_al)} mg/L action "
                f"level, in the round ending {_month(cu['period_end'])}")
        if int(rec.get("copper_rows") or 0) > 1:
            out += f" ({rec['copper_rows']} such rounds)"
    elif _copper_is_exception_only():
        out += ("; no copper exceedance row — every copper row Texas carries in SDWIS is at or above the "
                "action level, so this is the absence of an exceedance record, not a measured copper level")
    else:
        out += "; no copper row"
    if rec.get("open_period_ends"):
        out += f"; a sampling period ending {_month(rec['open_period_ends'][-1])} is still open"
    return out + TAIL


def county_clause(name) -> str:
    """The county's tap record in one breath, for a parcel outside every mapped system."""
    rec = county(name)
    if not rec or not rec.get("systems_with_a_lead_record"):
        return ""
    n = rec["systems_with_a_lead_record"]
    out = (f"; SDWIS holds lead-and-copper tap rounds for {n:,} system{'s' if n != 1 else ''} in the county: "
           f"{rec.get('systems_whose_latest_lead_is_recorded_zero', 0):,} with the latest round recorded 0 "
           f"(a nondetect, not a measured zero), "
           f"{rec.get('systems_whose_latest_lead_is_at_or_above_action_level', 0):,} with the latest round at or "
           f"above the lead action level, {rec.get('systems_ever_at_or_above_action_level', 0):,} that reached it "
           f"in some round, {rec.get('systems_with_a_copper_exceedance_row', 0):,} with a copper exceedance row")
    multi = (meta().get("counts") or {}).get("systems_recorded_in_more_than_one_county")
    if multi:
        out += (f" — a system recorded in more than one county is counted in each "
               f"({multi:,} {'is' if multi == 1 else 'are'})")
    return out + " — none of which is a measurement at any property"
