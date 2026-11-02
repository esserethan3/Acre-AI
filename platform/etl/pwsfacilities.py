"""What a public water system OPERATES, read at render time from
data/pws/facilities.json (build_pws_facilities.py, EPA SDWIS via Envirofacts).

The service-area line already says where a utility reports serving. This says
what it has: how many wells are active, how many plants and how much storage,
whether the sources are permanent or emergency — and whether the system produces
any water at all or simply buys it from someone else.

THE ONE SENTENCE THIS MODULE WILL NOT WRITE is the one a reader most wants:
"the system has adequate capacity". SDWIS carries no design flow. Six wells is
six wells; whether it is six hundred gallons a minute or six thousand is in
TCEQ's Drinking Water Viewer, which is reCAPTCHA-gated with no bulk export and
is recorded as a blocker rather than worked around. So the clause gives the
inventory and refuses the capacity sentence; the site line around it already
names the system's own capacity statement as the record to request, once.

AND THE PURCHASER CASE IS THE USEFUL ONE. Nine hundred and forty-four active
Texas systems operate no source of their own; every drop arrives through a
connection from another system. For a tract inside one of those, the question
"could this utility serve a new load" is not that utility's question at all, and
SDWIS names the seller it should be put to.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "pws", "facilities.json")

# Read out of the store's own decode table at render time where possible; these
# are the handful the sentence names in words rather than codes.
PLURAL = {"wells_active": ("well", "wells"), "intakes_active": ("surface-water intake", "surface-water intakes"),
          "springs_active": ("spring", "springs"), "treatment_plants_active": ("treatment plant", "treatment plants"),
          "storage_active": ("storage facility", "storage facilities")}
ORDER = ("wells_active", "intakes_active", "springs_active", "treatment_plants_active", "storage_active")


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


def _county_key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\s+county$", "", str(s or "").strip().lower()))


def _counted(rec) -> str:
    bits = []
    for k in ORDER:
        n = rec.get(k) or 0
        if n:
            one, many = PLURAL[k]
            bits.append(f"{n} {one if n == 1 else many}")
    return ", ".join(bits)


def clause(pwsid) -> str:
    """One system's inventory, or '' where SDWIS holds no facility for it."""
    rec = system(pwsid)
    if not rec:
        return ""
    water = rec.get("source_water_types") or {}
    avail = rec.get("source_availability") or {}
    codes = (meta().get("codes") or {})
    wt = ", ".join(f"{v} {(codes.get('WATER_TYPE_CODE') or {}).get(k, k).lower()}"
                   for k, v in sorted(water.items()))
    counted = _counted(rec)

    if rec.get("buys_only"):
        sellers = rec.get("sellers") or []
        who = (f" from {', '.join(sellers)}" if len(sellers) <= 2 and sellers
               else f" from {len(sellers)} other systems" if sellers else "")
        out = (f"; SDWIS records NO source of its own for this system — its water arrives through "
               f"{rec.get('purchase_connections_active', 0)} purchase connection"
               f"{'' if rec.get('purchase_connections_active') == 1 else 's'}{who}, so whether a new "
               f"load here could be served is the SELLER's question and not this utility's")
        if counted:
            out += f" (it operates {counted} of its own)"
        return out + _not_capacity() + treatment_clause(pwsid)

    if not counted and not rec.get("own_source_facilities_active"):
        return ""
    out = f"; SDWIS inventories {counted}" if counted else "; SDWIS inventories no named facility"
    # The water-type split is only worth a clause when there is more than one
    # type. A system whose sources are all wells has "107 groundwater sources"
    # sitting next to "107 wells" in the same sentence, counting the same
    # facilities twice and telling the reader nothing the first half did not.
    if len(water) > 1:
        out += f"; its sources are recorded as {wt}"
    emergency = {k: v for k, v in avail.items() if k != "P"}
    if emergency and avail.get("P"):
        words = ", ".join(f"{v} {(codes.get('AVAILABILITY_CODE') or {}).get(k, k).lower()}"
                          for k, v in sorted(emergency.items()))
        out += (f" — of which {avail['P']} permanent and {words}, which matters because an emergency "
                f"source is not a source a new customer may be served from")
    elif avail.get("P") and not emergency:
        out += " (all permanent)"
    if rec.get("buys_water"):
        sellers = rec.get("sellers") or []
        out += (f"; it also buys, through {rec.get('purchase_connections_active')} connection"
                f"{'' if rec.get('purchase_connections_active') == 1 else 's'}"
                + (f" from {', '.join(sellers)}" if len(sellers) <= 2 and sellers else ""))
    if rec.get("facilities_inactive"):
        out += (f"; {rec['facilities_inactive']} further facilit"
                f"{'y is' if rec['facilities_inactive'] == 1 else 'ies are'} recorded inactive")
    return out + _not_capacity() + treatment_clause(pwsid)


# Objectives a utility installs because something is in the water, as against the
# ones every system runs whatever its source. Kept in step with the builder's own
# RAW_WATER_OBJECTIVES; a test asserts the two lists agree.
RAW_WATER_OBJECTIVES = ("F", "M", "S", "I", "O", "R", "T")


def treatment_clause(pwsid) -> str:
    """What this utility treats its OWN water for.

    A system running iron removal and softening is saying something real about
    the sources it draws. It is saying nothing whatever about the water under a
    particular tract, which is the reading a buyer would otherwise take, so the
    clause names the utility as the subject and says what it is not.
    """
    rec = system(pwsid)
    if not rec:
        return ""
    objs = rec.get("treatment_objectives") or {}
    if not objs:
        return ""
    words = (meta().get("codes") or {}).get("TREATMENT_OBJECTIVE_CODE") or {}
    raw = [words.get(o, o).lower() for o in sorted(objs) if o in RAW_WATER_OBJECTIVES]
    other = [words.get(o, o).lower() for o in sorted(objs) if o not in RAW_WATER_OBJECTIVES]
    if not raw:
        return (f"; it treats for {', '.join(other)} and for nothing else SDWIS records — no iron, "
                f"manganese, hardness, inorganics, organics, radionuclides or taste-and-odour step is "
                f"on its record, which is a statement about this utility's own sources and not about "
                f"the water under this tract")
    return (f"; the utility treats its own water for {', '.join(raw)}"
            + (f" (and for {', '.join(other)})" if other else "")
            + " — a utility does not install those steps for nothing, so this is real evidence about "
              "THE SOURCES THIS SYSTEM DRAWS. It is not a measurement of the water under this tract, "
              "and a well here would have to be sampled to say anything about that")


def _not_capacity() -> str:
    # The site line already names the system's own capacity statement as the
    # record to request, two clauses further on. Repeating it here put the same
    # sentence in the line twice.
    return (" — an inventory, never a capacity: SDWIS carries no design flow, so nothing here says what "
            "the system could deliver")


def county_clause(county) -> str:
    """What SDWIS records county-wide, for a tract inside no mapped service area.

    A tract outside every boundary is exactly the one whose reader needs to know
    how many utilities operate in the county and how many of them produce
    nothing of their own.
    """
    d = _load()
    if not d:
        return ""
    k = _county_key(county)
    hit = next((c for c in d.get("by_county", {}) if _county_key(c) == k), None)
    if not hit:
        return ""
    c = d["by_county"][hit]
    if not c.get("systems"):
        return ""
    out = (f"; county-wide SDWIS records {c['systems']:,} active public water system"
           f"{'' if c['systems'] == 1 else 's'} here, {c['systems_producing_their_own_water']:,} of them "
           f"producing their own water and {c['systems_that_only_buy']:,} producing none")
    if c.get("wells_active") or c.get("intakes_active"):
        bits = []
        if c.get("wells_active"):
            bits.append(f"{c['wells_active']:,} active well{'' if c['wells_active'] == 1 else 's'}")
        if c.get("intakes_active"):
            bits.append(f"{c['intakes_active']:,} surface-water intake"
                        f"{'' if c['intakes_active'] == 1 else 's'}")
        out += f", operating {' and '.join(bits)} between them"
    tail = " — a count of systems and facilities, not of water: none of these figures is a capacity"
    # The counting RULE and what it actually costs are different claims. The
    # builder MEASURES how many active systems SDWIS gives more than one county,
    # and while that is zero, saying "the totals do not sum" would be describing
    # a risk as though it were this data.
    multi = (meta().get("counts") or {}).get("active_systems_serving_more_than_one_county")
    if multi:
        tail += (f", and {multi:,} active systems are recorded in more than one county and counted in "
                 f"each, so these totals overlap")
    elif multi == 0:
        tail += ", and no active system here is recorded in more than one county, so none is double-counted"
    return out + tail
