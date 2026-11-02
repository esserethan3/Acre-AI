"""What a groundwater district charges for the water it permits, read at render
time from data/water/district_fee_schedules.json.

WHY THIS IS SEPARATE FROM THE RULES. A district's rulebook usually says only
that a production fee EXISTS and that the board sets it: 39 of the 71 districts
with a readable rulebook provide for a fee and name no figure. The figure lives
in a separately adopted fee schedule or board order, which is a different
document with a different adoption date and its own replacement cycle. Reading
the two as one store would leave a reader unable to tell a standing rule from a
rate that changes every fiscal year.

WHAT THE CLAUSE SAYS, AND WHAT IT REFUSES TO SAY:

  It prints the figures AS THE SCHEDULE PRINTS THEM and does not convert between
  units. Barton Springs charges per 1,000 gallons for most permit classes and
  $1 per acre-foot for agricultural wells, and its own schedule notes that an
  acre-foot is 325,851 gallons. Converting one into the other here would publish
  a figure the district did not write.

  It groups by WHAT THE FEE IS CHARGED ON — production or export — because those
  are different charges and a buyer moving water off the land pays both.

  It names the effective date the document states, and the date the document
  stops where it states a period. A schedule read after its own end date may
  have been replaced, and the clause says so rather than implying currency.

  IT IS NOT A BILL. The schedule states a rate. What a particular well owes
  depends on the permit, the exemption and the volume actually produced, none of
  which is here.

  A CEILING IS NOT A RATE. Figures behind "shall not exceed" are marked in the
  store and never counted here.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcdnames                                                             # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_fee_schedules.json")

# What the fee is charged on, in the order a reader cares about.
_ORDER = ("PRODUCTION_OR_WITHDRAWAL", "EXPORT_OR_TRANSPORT", "BOTH_APPEAR", "UNSTATED_HERE")
_SAYS = {"PRODUCTION_OR_WITHDRAWAL": "on production",
         "EXPORT_OR_TRANSPORT": "on water taken out of the district",
         "BOTH_APPEAR": "on production and on export, which the passage does not separate",
         "UNSTATED_HERE": "on a basis the passage does not state"}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def record_for(district):
    """This district's fee-schedule record, matched on the district NAME exactly
    as the fee store spells it, after removing punctuation and case — under the
    name given or the other name TWDB's GCD layer gives the same district
    (gcdnames.py: a parcel carries the layer's short name, "McMullen GCD", and
    the store the district's own, "McMullen Groundwater Conservation District").

    NEVER a partial or fuzzy match. Two districts whose names merely resemble
    each other are two districts, and attaching one's published rate to the
    other would put a price on the wrong water.
    """
    ds = _load().get("districts") or {}
    if not _norm(district):
        return None
    k = gcdnames.match(district, ds)
    return ds.get(k) if k else None


# A schedule writes its unit however it likes -- "per 1,000 gallons", "Per
# thousand gallons", "/1000 gallons" -- and the split has to be blind to that.
# Splitting on a lowercase " per " left "$0.015 Per thousand gallons" whole,
# so one district's three rates in one unit printed as three separate units.
_SPLIT = re.compile(r"\s*(?:per|/)\s*", re.I)


def _unit(fig: str) -> str:
    """The unit half of a printed figure, lowercased, e.g. "1,000 gallons"."""
    parts = _SPLIT.split(fig, maxsplit=1)
    return " ".join(parts[1].split()).lower() if len(parts) > 1 else ""


def _amount(fig: str) -> str:
    return _SPLIT.split(fig, maxsplit=1)[0].strip()


def _sort_key(a: str):
    try:
        return float(a.replace("$", "").replace(",", ""))
    except ValueError:
        return 0.0


def _when(doc: dict) -> str:
    """", effective 2024-09-01 until 2025-08-31" from the dates the document states, or that it states none."""
    for d in (doc.get("stated_dates") or []):
        if d.get("word") in ("effective", "adopted", "approved"):
            return f", {d['word']} {d['date']}" + (f" until {d['until']}" if d.get("until") else "")
    return " with no effective date printed on it"


def export_rates(district) -> dict | None:
    """What the published schedule charges on water taken OUT of the district — or, where none is stated on export
    alone, on production and export together, which the passage does not separate — as the schedule prints the
    figures: {"district", "basis", "figures", "when"}, or None. Ceilings and penalties are never counted, as in clause().
    Water sold off a tract for use elsewhere pays this one, which is why the oilfield supply line asks for it apart."""
    ds = _load().get("districts") or {}
    name = gcdnames.match(district, ds) if _norm(district) else None
    rec = ds.get(name) if name else None
    if not rec or rec.get("finding") != "SCHEDULE_STATES_RATES":
        return None
    doc = (rec.get("documents") or [{}])[0]
    rates = [r for r in (doc.get("rates") or []) if not r.get("is_a_ceiling") and not r.get("is_a_penalty")]
    for basis in ("EXPORT_OR_TRANSPORT", "BOTH_APPEAR"):
        figs = sorted({r["figure"] for r in rates if r.get("basis") == basis}, key=lambda f: _sort_key(_amount(f)))
        if figs:
            return {"district": name, "basis": basis, "figures": figs, "when": _when(doc)}
    return None


def clause(district) -> str:
    """One sentence on what this district's published schedule charges, or ""."""
    rec = record_for(district)
    if not rec or rec.get("finding") != "SCHEDULE_STATES_RATES":
        return ""
    doc = (rec.get("documents") or [{}])[0]
    rates = [r for r in (doc.get("rates") or [])
             if not r.get("is_a_ceiling") and not r.get("is_a_penalty")]
    if not rates:
        return ""

    # group by basis, then by the unit the figure is printed in, because two
    # figures in different units are not a range.
    groups: dict = {}
    for r in rates:
        groups.setdefault(r.get("basis") or "UNSTATED_HERE", {}).setdefault(
            _unit(r["figure"]), set()).add(_amount(r["figure"]))
    # THE SAME PRINTED FIGURE UNDER TWO BASES IS ONE FIGURE. A schedule often
    # states a rate twice -- once in its table and again in a note -- and the
    # second occurrence may sit among words that name no basis. Listing it under
    # both "on production" and "on a basis the passage does not state" would
    # read as two different charges. Where a basis is stated somewhere, that is
    # the one kept.
    stated = {(u, a) for b, by in groups.items() if b != "UNSTATED_HERE"
              for u, amounts in by.items() for a in amounts}
    if "UNSTATED_HERE" in groups:
        for u in list(groups["UNSTATED_HERE"]):
            groups["UNSTATED_HERE"][u] -= {a for (uu, a) in stated if uu == u}
            if not groups["UNSTATED_HERE"][u]:
                del groups["UNSTATED_HERE"][u]
        if not groups["UNSTATED_HERE"]:
            del groups["UNSTATED_HERE"]
    parts = []
    for basis in _ORDER:
        by_unit = groups.get(basis)
        if not by_unit:
            continue
        said = []
        for unit, amounts in by_unit.items():
            xs = sorted(amounts, key=_sort_key)
            said.append(f"{', '.join(xs)} per {unit}" if unit else ", ".join(xs))
        parts.append(f"{'; '.join(said)} {_SAYS[basis]}")
    if not parts:
        return ""

    when = _when(doc)
    pens = [r for r in (doc.get("rates") or []) if r.get("is_a_penalty") and not r.get("is_a_ceiling")]
    extra = ""
    if pens:
        pf = sorted({r["figure"] for r in pens})[:3]
        extra = (f". Separately, {', '.join(pf)} is charged on water produced beyond what the permit "
                 "authorises or on a late filing — a penalty, not the price of permitted water")
    return (f"district fee schedule{when}: " + "; ".join(parts) + extra +
            " — the figures as the schedule prints them, not converted between units. "
            "A rate is not a bill: what a well owes depends on its permit, its exemption and "
            "the volume actually produced")
