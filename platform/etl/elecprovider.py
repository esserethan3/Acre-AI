"""Who delivers electricity to a parcel, what the source states about them, and
the four things it does not state.

Read at render time from data/overlays/electric_territories.geojson — HIFLD's
Electric Retail Service Territories, built on EIA-861 (141 Texas features,
retrieved 2026-09-02). The grid pass already stamps the utility's NAME and TYPE
on every parcel it reaches, and the power line printed them.

THE DEFECT THIS FIXES. EIA-861 writes "not available" where it has no value, and
that string was passed straight through as though it were a fact. A parcel
served by the City of Lampasas read

    utility: City Of Lampasas (not available)

which is the source's null dressed as a utility type. Measured on the held
county files: 60 of the 141 territories carry TYPE "not available", and in Llano
and Burnet alone 4,263 parcels rendered it. A null is now a null: the read says
the layer does not state the type and names what would.

WHAT THE LAYER ACTUALLY STATES, counted 2026-09-21:

    TYPE stated        81 of 141   cooperative 57, municipal 17,
                                   investor owned 6, political subdivision 1
    TYPE not stated    60 of 141
    REGULATED stated   34 of 141   the rest are "NOT AVAILABLE"

REGULATED was never rendered at all. It is now, where the layer states it, and
reported as unstated where it does not.

THE NAME LOOKUP, and why it is not a name join. The parcel carries the utility's
NAME stamped from a territory feature; recovering REGULATED means finding that
feature again. That is retrieving a sibling attribute of the SAME record, not
matching two sources by name — and it is only safe because all 141 NAMEs are
distinct, which the suite asserts. If a duplicate name ever appears, the lookup
refuses rather than picking one.

THE FOUR THINGS NO MAP CARRIES. A territory says who delivers. It does not say
whether they can deliver what a project needs, at what cost, or when. Each stays
None with the study that carries it named, and none is ever computed from
distance to a line:

    available_capacity_mw   the interconnection or load study for this point
    interconnection_cost    the transmission provider's facilities study
    will_serve              a will-serve or service-availability letter
    energy_price            a retail contract or the utility's filed tariff

PROXIMITY IS NOT INTERCONNECTION. The nearest transmission line and substation
are already measured by the grid pass and are carried here unchanged, with the
statement the power line has always made: proximity is not hosting capacity. A
line crossing a tract is not a point of interconnection and is not permission to
connect to it.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "overlays", "electric_territories.geojson")
META = os.path.join(ROOT, "data", "overlays", "electric_territories.meta.json")

# What EIA-861 writes where it has no value. These are nulls, not values.
NULL_STRINGS = {"not available", "not applicable", "none", "n/a", "na", "unknown", ""}

READS = {
    "UTILITY_MAPPED": "a retail service territory covers this parcel",
    "NO_TERRITORY_MAPPED": "no territory in the layer covers this parcel",
    "UNKNOWN": "the grid pass has not run on this parcel",
}

# Each unknown, and the document that carries it. None of these is ever
# computed, and none is ever inferred from how close a line is.
STUDIES = {
    "available_capacity_mw":
        "how much load the network can take at this point — the transmission provider's or ERCOT's "
        "interconnection or large-load study for this specific point of interconnection",
    "interconnection_cost":
        "what connecting would cost — the transmission provider's facilities study and cost estimate",
    "will_serve":
        "whether the utility commits to serve this site at the load asked — a will-serve or "
        "service-availability letter naming the parcel and the load",
    "energy_price":
        "what the energy costs — a retail contract where the area is open to competition, or the "
        "utility's filed tariff where it is not",
}

PROXIMITY_CAVEAT = (
    "a line's distance is a distance: it is not hosting capacity, not a point of interconnection, and "
    "not permission to connect — a circuit crossing a tract may be fully subscribed, at the wrong "
    "voltage, or unavailable for a tap"
)

TERRITORY_CAVEAT = (
    "a service territory says who delivers, not what they will deliver: it is not a rate, not a "
    "capacity and not a commitment to serve"
)


def _null(v) -> str | None:
    """The layer's own null strings become None. 'not available' is not a type."""
    s = str(v or "").strip()
    return None if s.lower() in NULL_STRINGS else s


@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    if not os.path.exists(PATH):
        return {}, {}, False
    with open(PATH, encoding="utf-8") as fh:
        feats = (json.load(fh) or {}).get("features") or []
    by: dict = {}
    dupes = False
    for f in feats:
        p = f.get("properties") or {}
        n = str(p.get("NAME") or "").strip()
        if not n:
            continue
        if n in by:
            dupes = True                     # a repeated name makes the lookup unsafe
            by[n] = None
            continue
        by[n] = {"name": n, "type": _null(p.get("TYPE")), "regulated": _null(p.get("REGULATED")),
                 "holding_co": _null(p.get("HOLDING_CO")), "customers": p.get("CUSTOMERS")}
    meta = {}
    if os.path.exists(META):
        with open(META, encoding="utf-8") as fh:
            meta = json.load(fh) or {}
    return by, meta, dupes


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[1]


def names_are_unique() -> bool:
    return not _load()[2]


def territory(name) -> dict | None:
    """The layer's own record for a utility NAME, or None. Refuses when a name
    is not unique in the layer -- see the module note."""
    n = str(name or "").strip()
    if not n:
        return None
    return (_load()[0] or {}).get(n) or None


def coverage() -> dict:
    by = _load()[0] or {}
    rows = [v for v in by.values() if v]
    return {
        "territories": len(by),
        "type_stated": sum(1 for v in rows if v["type"]),
        "type_not_stated": sum(1 for v in rows if not v["type"]),
        "regulated_stated": sum(1 for v in rows if v["regulated"]),
        "names_unique": names_are_unique(),
        "retrieved": meta().get("retrieved"),
        "source": meta().get("source"),
    }


def read(util, kind=None) -> dict:
    """One parcel's electric provider read. `kind` is the stamped type, which may
    be the source's null string; the layer's own record wins where it is held."""
    name = _null(util)
    if util is None and kind is None:
        state = "UNKNOWN"
    elif not name:
        state = "NO_TERRITORY_MAPPED"
    else:
        state = "UTILITY_MAPPED"
    t = territory(name) if name else None
    typ = (t or {}).get("type") or _null(kind)
    return {
        "read": state,
        "why": READS[state],
        "utility": name,
        "utility_type": typ,
        "type_stated": typ is not None,
        "type_unstated_because": (None if typ is not None else
                                  "EIA-861 carries 'not available' for this territory's ownership type; "
                                  "the PUC's own registry of electric utilities, or EIA-861's ownership "
                                  "field under that utility's EIA id, would state it"),
        "regulated": (t or {}).get("regulated"),
        "regulated_stated": bool((t or {}).get("regulated")),
        "holding_co": (t or {}).get("holding_co"),
        "retail_customers": (t or {}).get("customers"),
        # never answered here, each with the study that answers it
        "available_capacity_mw": None,
        "interconnection_cost": None,
        "will_serve": None,
        "energy_price": None,
        "unknown_because": dict(STUDIES),
        "territory_caveat": TERRITORY_CAVEAT,
        "source": f"{meta().get('source') or 'HIFLD Electric Retail Service Territories (EIA-861)'}, "
                  f"read {meta().get('retrieved') or 'undated'}",
    }


def _mi(m):
    try:
        return float(m) / 1609.344
    except (TypeError, ValueError):
        return None


def clause(rec: dict, terse: bool = False) -> str:
    """The provider-and-limits sentence for the power line.

    terse drops the utility's name, which the power line prints first; what it
    never drops is the statement that the type is unstated, because that is the
    correction this module exists for."""
    r = read(rec.get("parcel.electric_utility"), rec.get("parcel.electric_utility_type"))
    if r["read"] == "UNKNOWN":
        return ""
    bits = []
    if r["read"] == "NO_TERRITORY_MAPPED":
        if terse:
            return ""                       # the power line already says this in its own words
        bits.append("no retail territory in the layer covers this parcel")
    else:
        s = "" if terse else r["utility"]
        if not r["type_stated"]:
            s += ("the layer does not state whether it is a cooperative, a municipal or an "
                  "investor-owned utility" if terse else
                  " — the layer does not state whether it is a cooperative, a municipal or an "
                  "investor-owned utility")
        elif not terse:
            s += f", {r['utility_type']}"
        sep = "; " if s else ""
        if r["regulated_stated"]:
            s += f"{sep}the layer states it is {str(r['regulated']).lower()}"
        else:
            s += f"{sep}the layer does not state whether it is rate-regulated"
        if r.get("holding_co") and r["holding_co"] != r["utility"]:
            s += f"; parent {r['holding_co']}"
        if r.get("retail_customers"):
            s += f"; {int(r['retail_customers']):,} retail customers reported to EIA-861"
        bits.append(s)
    unknowns = "; ".join(f"{k.replace('_', ' ')} — {v}" for k, v in STUDIES.items())
    head = "" if terse else "who delivers: "
    return (head + " · ".join(bits) + f". {TERRITORY_CAVEAT}. "
            f"NOT ANSWERED HERE, and not computed from distance: {unknowns}. {PROXIMITY_CAVEAT}.")
