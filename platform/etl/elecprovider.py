"""Who delivers electricity to a parcel, how sure the papers are of it, and the
four things that none of them states.

THE PAPERS. data/facilities/electric_areas.json says who works in each county
and town of Texas, made by platform/bulk/build_electric.py --areas from what a
program may read: the five wires companies' own tariffs, the words of the
cooperatives and city utilities on where they serve, the Public Utility
Commission's two directories, and HIFLD's map of retail territories (built on
EIA-861, retrieved 2026-09-02).

WHAT THEY CANNOT SAY. Up to six utilities work in a county, and which of them
holds a tract is on the Commission's own map of the certified areas, which its
server gives to people and not to programs. The federal map does not settle it:
it draws every cooperative and company over whole counties, and a town's own
utility over the Census Bureau's urban area of 2010 of that name (44 of 66) or
over the town's limits (the other 22). So who() settles on one name only where a
county has one utility in all. In a town, or in the built-up area round it, the
town's own utility or the company whose tariff lists the town is the likely one.
Until 2026-12-31 the stamp's first two names stood in for all that: downtown San
Antonio was told as two cooperatives' and no tract as AEP Texas's or SWEPCO's.

THE STAMP (parcel.electric_utility, the designations pass) holds the map's names
at the parcel's centre, two at most, joined by " / ". who() reads it for whether
anybody has looked, and for a name that no paper here knows.

A NULL IS A NULL. EIA-861 writes "not available" where it has no value, and that
string once read as a type: "City Of Lampasas (not available)". The type comes
from the State's directories now, and where neither holds a utility it stays
unstated.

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
import re
import sys
from typing import NamedTuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.append(ROOT)
import landoverlay                                                         # noqa: E402

LAYER = "electric_territories"
PATH = os.path.join(ROOT, "data", "overlays", LAYER + ".geojson")
META = os.path.join(ROOT, "data", "overlays", LAYER + ".meta.json")
AREAS = os.path.join(ROOT, "data", "facilities", "electric_areas.json")

WIRES = re.compile(r"Oncor|CenterPoint|Texas-New Mexico|\bAEP Texas", re.I)      # a stamp that no paper here spells so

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


# ---------------------------------------------------------------- the map's own record of each utility --

@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    if not os.path.exists(PATH):
        return {}, {}, False
    with open(PATH, encoding="utf-8") as fh:
        rows = [f.get("properties") or {} for f in (json.load(fh) or {}).get("features") or []]
    meta = {}
    if os.path.exists(META):
        with open(META, encoding="utf-8") as fh:
            meta = json.load(fh) or {}
    by: dict = {}
    dupes = False
    for p in rows + list((meta.get("off_the_map") or {}).values()):
        n = str(p.get("NAME") or "").strip()
        if not n:
            continue
        if n in by:
            dupes = True                     # a repeated name makes the lookup unsafe
            by[n] = None
            continue
        by[n] = {"name": n, "type": _null(p.get("TYPE")), "regulated": _null(p.get("REGULATED")),
                 "holding_co": _null(p.get("HOLDING_CO")), "customers": p.get("CUSTOMERS")}
    return by, meta, dupes


def reload() -> None:
    for held in (_load, _areas, _lines, _who):
        held.cache_clear()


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


# ------------------------------------------------------------------------------ who works where --

class Who(NamedTuple):
    """Who delivers electricity at a place, as far as the papers say. `names` are written as the map and the rules on
    grids and load zones know them; spelled() gives what people call them."""
    names: tuple[str, ...]        # every utility that may, the likeliest first
    likely: tuple[str, ...]       # those that the papers point to: the only one on file, or the town's
    holder: str | None            # the one they settle on
    how: str                      # alone, town, beside (a town), several; stamp: the record's own; none; "": not looked
    county: str | None = None
    town: str | None = None
    around: tuple[str, ...] = ()  # every utility on file for the county

    @property
    def where(self) -> str:
        """What the likely ones are on file for: 'for Dallas', 'for Howard County', or the place itself."""
        return f"for {self.town}" if self.town else f"for {self.county} County" if self.how == "alone" else "here"


@functools.lru_cache(maxsize=1)
def _areas() -> dict:
    """AREAS with its counties and towns keyed plainly, and {a town's own utility: the town}."""
    try:
        with open(AREAS, encoding="utf-8") as fh:
            d = json.load(fh)
    except OSError:
        d = {}
    for key in ("counties", "towns"):
        d[key] = {_plain(name): (name, tuple(held)) for name, held in (d.get(key) or {}).items()}
    d["town_of"] = {held[0]: town for town, held in d["towns"].values() if town in (d.get("own") or {})}
    return d


@functools.lru_cache(maxsize=1)
def _lines() -> list[tuple[str, list[float], dict]]:
    """The areas that the federal map draws over one town each: whose, its box, its shape. The cooperatives and the
    companies, drawn over whole counties, have the longest lines on it and are never asked for."""
    return [(f["properties"]["NAME"], f["bbox"], f["geometry"]) for f in landoverlay.Overlays()._features(LAYER)
            if drawn(f["properties"]["NAME"])]


def _round(lon: float, lat: float) -> tuple[str, ...]:
    """The towns' utilities whose areas on the map hold a point."""
    return tuple(name for name, box, shape in _lines()
                 if landoverlay._bbox_ok(lon, lat, box) and landoverlay._in_geom(lon, lat, shape))


def _plain(name: str) -> str:
    return name.replace(" ", "").lower()


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


class OnFile(NamedTuple):
    """The utilities on file for a county and a town in it."""
    likely: tuple[str, ...]       # what the town points to: its own utility, the companies whose tariff names it
    names: tuple[str, ...]        # every one that works in the county or the town, those first
    town: str | None              # the first of the towns asked for that the record knows, or the one beside the place
    beside: bool                  # whether the place lies in no town on file, but in the built-up area round that one
    county: tuple[str, ...]       # every one that works in the county


def drawn(name: str) -> bool:
    """Whether the federal map draws a utility over one town, and not over whole counties."""
    return name in (_areas().get("lines") or {})


def town_of(name: str) -> str | None:
    """The town whose own utility it is."""
    return _areas()["town_of"].get(name)


def own_towns(county: str) -> list[str]:
    """The towns of a county that have a utility of their own."""
    return [t for t, counties in (_areas().get("own") or {}).items() if _plain(county) in map(_plain, counties)]


def on_file(county: str, cities: str = "", near: tuple[str, ...] = ()) -> OnFile:
    """Who works in a county, and in the first of `cities` ('Dallas | Cockrell Hill') that the papers name. `near` are
    the towns' utilities that the federal map draws over the place: a town's built-up area reaches past its limits."""
    d = _areas(); there = d["counties"].get(_plain(county), (None, ()))[1]
    town, held = next((d["towns"][k] for k in map(_plain, cities.split("|")) if k in d["towns"]), (None, near))
    # in the parts of a town that its utility's area on the map leaves out, that utility is asked last, not first
    likely = near[:1] if near and near[0] in held else tuple(n for n in held if not drawn(n) or n in there)
    return OnFile(likely, tuple(dict.fromkeys((*likely, *there, *held, *near))),
                  town or town_of("".join(near[:1])), town is None and bool(near), there)


def state_map() -> str | None:
    """The address of the State's own map of the certified areas, which a person can open."""
    return _areas().get("state_map")


def read_on() -> str | None:
    """The day the newest of the papers was read."""
    return max((p["read"] for p in (_areas().get("papers") or {}).values()), default=None)


@functools.lru_cache(maxsize=16384)
def _who(stamp: str, county: str, cities: str, lon: float | None, lat: float | None) -> Who:
    names = tuple(n for n in (x.strip() for x in stamp.split("/")) if _null(n))
    where, there = _areas()["counties"].get(_plain(county), (None, ()))
    if not stamp:
        return Who((), (), None, "")
    if not where or not all(map(territory, names)):
        one = tuple(n for n in names if drawn(n)) or names       # a town's own is stamped only where the map draws it
        one = one if len(one) == 1 else ()
        return Who(names, one, one[0] if one else None, "stamp" if names else "none", where, around=there)
    here = tuple(filter(drawn, names)) if lon is None or lat is None else _round(lon, lat)
    f = on_file(county, cities, here)
    if len(f.names) == 1:
        return Who(f.names, f.names, f.names[0], "alone", where, around=there)
    how = "several" if not f.likely else "beside" if f.beside else "town"
    return Who(f.names, f.likely, None, how, where, f.town if f.likely else None, there)


def who(rec: dict) -> Who:
    """Who may deliver electricity to a record's parcel, and whether the papers settle on one."""
    return _who(str(rec.get("parcel.electric_utility") or ""), str(rec.get("parcel.county") or ""),
                str(rec.get("parcel.in_city") or ""), _num(rec.get("location.lon")), _num(rec.get("location.lat")))


def spelled(name: str) -> str:
    """What people call a utility: CPS Energy for 'City Of San Antonio'. A name that no paper knows stays as it is."""
    return ((_areas().get("utilities") or {}).get(name) or {}).get("said") or name


def _all(items, word: str) -> str:
    out = list(dict.fromkeys(items))
    return f"{', '.join(out[:-1])} {word} {out[-1]}" if len(out) > 1 else "".join(out)


def said(names, word: str = "or") -> str:
    """'A, B or C', each as people call it and none twice (the two halves of AEP Texas are one company)."""
    return _all(map(spelled, names), word)


def kind(name: str) -> str | None:
    """cooperative, municipal or investor owned, by the State's directories and the tariffs, else by the map."""
    return ((_areas().get("utilities") or {}).get(name) or {}).get("type") or (territory(name) or {}).get("type")


def shopped(name: str) -> bool:
    """Whether its customers choose who sells to them: the wires company delivers there, a retail provider sells."""
    row = (_areas().get("utilities") or {}).get(name)
    return bool(row.get("choice")) if row else bool(WIRES.search(name))


def named(rec: dict) -> str | None:
    """Whom to ask about service: the holder, the utilities that the tract's town points to, or all that may serve it,
    'A, B or C'. None where nobody has looked and where none is on file."""
    w = who(rec)
    return said(w.likely or w.names) or None


# ------------------------------------------------------------------------------ what is said of it --

def read(util, stamped=None) -> dict:
    """One utility's read. `stamped` is the type on the record, which may be the
    source's null string; the State's directory wins, then the layer's own record."""
    name = _null(util)
    if util is None and stamped is None:
        state = "UNKNOWN"
    elif not name:
        state = "NO_TERRITORY_MAPPED"
    else:
        state = "UTILITY_MAPPED"
    t = territory(name) if name else None
    typ = (kind(name) if name else None) or _null(stamped)
    return {
        "read": state,
        "why": READS[state],
        "utility": name,
        "utility_type": typ,
        "type_stated": typ is not None,
        "type_unstated_because": (None if typ is not None else
                                  "EIA-861 carries 'not available' for this territory's ownership type, and "
                                  "neither of the PUC's directories (cooperatives, municipal utilities) holds the "
                                  "name; the utility itself would state it"),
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


STATE_MAP = "the Public Utility Commission's map of certified areas"


def _typed(name: str) -> str:
    """'CPS Energy (municipal)': the type where some paper states it and the name does not."""
    said, k = spelled(name), kind(name)
    if not k or k in said.lower():
        return said
    return f"{said[:-1]}, {k})" if said.endswith(")") else f"{said} ({k})"


def service(rec: dict) -> str | None:
    """Who serves the meter: the utility where the papers settle on one, else those that may and who can say which. None
    where nobody has looked."""
    w = who(rec); every = [_typed(n) for n in dict.fromkeys(w.names)]
    if not w.how:
        return None
    if w.how == "none":
        return "no retail electric territory mapped here — HIFLD's layer omits AEP Texas and SWEPCO"
    if w.how == "stamp":                     # the record's own words, as the pass stamped them
        k = kind(w.names[0]) or _null(rec.get("parcel.electric_utility_type"))
        return " / ".join(w.names) + (f" ({k})" if k else "")
    if w.how == "alone":
        return f"{every[0]}, the only electric utility on file across {w.county} County"
    asks = f"{STATE_MAP} says which one holds the tract"
    if w.how == "several":
        return (f"one of {len(set(map(spelled, w.names)))} on file here in {w.county} County, {_all(every, 'or')}; "
                f"{asks}")
    likely = [_typed(n) for n in w.likely]; rest = list(dict.fromkeys(t for t in every if t not in likely))
    too = f"{_all(rest, 'and')} {'work' if len(rest) > 1 else 'works'} in {w.county} County too; " if rest else ""
    return f"probably {_all(likely, 'or')}, for a place {'in' if w.how == 'town' else 'beside'} {w.town}; {too}{asks}"


def overview(rec: dict) -> dict:
    """What the portal's overview of a tract holds: whom to ask, every name as the maps write it, who serves the meter,
    and the address of the State's own map where more than one utility may."""
    names = list(who(rec).names)
    return {"electric_utility": named(rec), "electric_utilities": names, "electric_service": service(rec),
            "electric_map": state_map() if len(names) > 1 else None}


def brief(rec: dict) -> str | None:
    """Who serves it and where the request goes, as one of the tract's facts, with the papers it is told from."""
    w = who(rec)
    if not w.names:
        return None
    if w.how == "alone":
        return (f"{_typed(w.names[0])} is the only electric utility on file across {w.county} County — the "
                "interconnection request goes there (PUC directories and the utilities' tariffs)")
    if w.holder:
        k = kind(w.holder) or _null(rec.get("parcel.electric_utility_type")) or "utility"
        return f"served by {spelled(w.holder)} ({k}) — the interconnection request goes there (HIFLD territories)"
    here = f"are on file here in {w.county} County" if w.county else "may serve it"
    first = (f"{len(set(map(spelled, w.names)))} electric utilities {here}: {said(w.names, 'and')}" if not w.likely else
             f"probably served by {said(w.likely)}, for a place {'in' if w.how == 'town' else 'beside'} {w.town}")
    return f"{first} — the interconnection request goes to the one that {STATE_MAP} shows here (PUC)"


def clause(rec: dict) -> str:
    """What follows the power line: what the map states about the utility, where there is one, and the four things that
    no paper here does. An unstated type is said to be, which is the correction this module began with."""
    w = who(rec)
    if w.how in ("", "none"):
        return ""                            # the power line already says this in its own words
    s = ""
    if len(w.names) == 1:
        r = read(w.names[0], rec.get("parcel.electric_utility_type"))
        s = ("" if r["type_stated"] else
             "the layer does not state whether it is a cooperative, a municipal or an investor-owned utility; ")
        s += (f"the layer states it is {str(r['regulated']).lower()}" if r["regulated_stated"] else
              "the layer does not state whether it is rate-regulated")
        if r.get("holding_co") and r["holding_co"] != r["utility"]:
            s += f"; parent {r['holding_co']}"
        if r.get("retail_customers"):
            s += f"; {int(r['retail_customers']):,} retail customers reported to EIA-861"
        s += ". "
    unknowns = "; ".join(f"{k.replace('_', ' ')} — {v}" for k, v in STUDIES.items())
    return (f"{s[:1].upper()}{s[1:]}A{TERRITORY_CAVEAT[1:]}. NOT ANSWERED HERE, and not computed from distance: "
            f"{unknowns}. A{PROXIMITY_CAVEAT[1:]}.")
