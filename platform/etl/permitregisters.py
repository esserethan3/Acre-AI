"""What a groundwater district has already permitted, from its own permit register where it sent one in answer to a
records request — data/water/district_permit_registers/<slug>.json (import_district_permit_register.py), read at
render time from parcel.gcd on the groundwater line.

The rules say how much a tract MAY produce, the district's own report how much was pumped (districtproduction.py),
and this how much the district has already permitted: the register's count of permits with a volume and what they
allow in acre-feet a year, by aquifer and by use where the store states those sums.

ONLY WHAT THE STORE STATES. The importer keeps counts, sums and a size distribution and states no sum over fewer than
three permits, nor one that with the others gives a permit's volume back. Every figure here is one the store states,
so nothing said here gives a permit back either; a group the store holds back is said to be held back, never
estimated. A label the store did not keep as the district spelled it is not named.

WHAT IT IS NOT. A district-wide figure in the register as the office sent it, on the date it was received: not this
parcel's water, not what was pumped, not water available to a buyer, and a permit's volume is what it allows, not what
it uses. No holder is named, here or in the store.
"""
from __future__ import annotations

import functools
import json
import os

import gcdnames

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIR = os.path.join(ROOT, "data", "water", "district_permit_registers")
NOT_NAMED = ("unstated", "(not spelled here)")
# What a list's rows are, where they are not permits: Plum Creek CD's list is of permitted wells, a row a well
# (groundwater-permits.md, "Two more registers"), and the store counts its rows with a volume as it counts permits.
ROWS_ARE = {"Plum Creek Conservation District": ("permitted wells", "wells")}


@functools.lru_cache(maxsize=1)
def _stores() -> dict:
    """{the district's name as the store gives it: the store}, every register and producer-sheet store held."""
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
    _stores.cache_clear()


def store(gcd) -> dict | None:
    """The store for a parcel's district spelling (the GCD layer's short name), or None."""
    if not gcd or str(gcd).upper() == "NONE":
        return None
    for name, d in _stores().items():
        if gcdnames.match(name, [str(gcd)]):
            return d
    return None


def _af(v) -> str:
    return f"{v:,.0f}"


# A class the importer names with an underscore, as the line says it.
_SAID = {"oil_and_gas": "oil and gas"}


def _groups(groups: dict | None, apart: dict | None, word: str, unit: str = "permits", limit: int = 4) -> str:
    """The groups of one split that state a sum and carry a name, largest first, and what the store holds back."""
    if not groups:
        return ""
    named = sorted(((k, g) for k, g in groups.items() if k not in NOT_NAMED and g.get("permitted_af_per_year") is not None),
                   key=lambda kg: -kg[1]["permitted_af_per_year"])
    if not named:
        return ""
    words = ", ".join(f"{_SAID.get(k, k)} {_af(g['permitted_af_per_year'])} ({g['permits']:,} {unit})"
                      for k, g in named[:limit])
    more = len(named) - limit if len(named) > limit else 0
    out = f"by {word}, {words}" + (f" and {more} more" if more else "")
    if apart and apart.get("permits"):
        out += f", with {apart['permits']:,} {unit} in {apart['groups']} smaller groups held back together"
    return out


def _register(d: dict) -> str:
    m, t, st = d["meta"], d.get("totals") or {}, d.get("sheet_total")
    n = t.get("permits") or 0
    if not n:
        return ""
    rows, unit = ROWS_ARE.get(m.get("district"), ("permits", "permits"))
    lead = (f"the District's own permit register, sent in answer to a records request on {m.get('received')}, lists "
            f"{n:,} {rows} with a volume")
    if t.get("permitted_af_per_year") is not None:
        lead += f" allowing {_af(t['permitted_af_per_year'])} acre-feet a year"
    elif st and st.get("carried") and st.get("permitted_af_per_year") is not None:
        lead += (f", which the sheet's own total puts at {_af(st['permitted_af_per_year'])} acre-feet a year over "
                 f"{st.get('adds')}")
    else:
        lead += f" and states no total ({t.get('why_no_sum') or 'none is carried'})"
    apart = d.get("sums_not_stated_apart") or {}
    parts = [p for p in (_groups(d.get("by_aquifer"), apart.get("by_aquifer"), "aquifer", unit),
                         _groups(d.get("by_use"), apart.get("by_use"), "use", unit)) if p]
    out = lead + ("; " + "; ".join(parts) if parts else "")
    return out + " — what the permits allow, not what was pumped and not this parcel's water; aggregates only, no holder named"


def _producer_sheets(d: dict) -> str:
    m, ys = d["meta"], d.get("years") or {}
    if not ys:
        return ""
    last = max(ys)
    y, pr = ys[last], (ys[last].get("printed") or {})
    if pr.get("permitted_af_per_year") is None:
        return ""
    out = (f"the District's own producer sheets, sent in answer to a records request on {m.get('received')}, print for "
           f"{last} {_af(pr['permitted_af_per_year'])} acre-feet a year permitted")
    if pr.get("pumped_af") is not None:
        out += f" and {_af(pr['pumped_af'])} acre-feet pumped by the sheet's own total, which adds {y.get('printed_pumped_total_adds')}"
    return out + " — a permitted volume is not a pumped one, and neither is this parcel's water; aggregates only, no producer named"


def clause(gcd) -> str:
    """'' where no register is held for the parcel's district."""
    d = store(gcd)
    if not d:
        return ""
    if str((d.get("meta") or {}).get("version", "")).startswith("district-producer-sheets"):
        return _producer_sheets(d)
    return _register(d)
