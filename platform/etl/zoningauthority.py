"""What the zoning read can and cannot tell you, and how old it is.

The zoning pass stamps the city's own district code on a parcel and the line
prints it. Two things were missing and both change what a reader should do:

  HOW OLD THE LAYER IS. The overlay carried only a RETRIEVAL date. Read against
  each city's own ArcGIS service (editingInfo, 2026-09-21), 38 of the 46 layers
  publish when the city last edited them — and they are not all recent. League
  City's zoning layer has not been edited since 2017-02-20, nine and a half
  years before it was retrieved. A reader seeing "retrieved 2026-09-02" would
  have no way to know that.

  A LAYER EDIT DATE IS NOT AN EFFECTIVE DATE, and this module never lets the two
  be confused. A city can amend its ordinance without republishing the layer,
  and republish the layer without amending anything. The date the ordinance took
  effect is in the ordinance, which is not held here.

  WHAT THE CODE DOES NOT SAY. A district code is a pointer into a use table, not
  the table. Permitted and conditional uses, density, height, lot coverage,
  setbacks, parking and every pending rezoning case live in the ordinance text
  and the city's case docket. Neither is held. The line names them as the things
  to read rather than leaving a code to look like an answer.

WHAT IT ADDS. The city's own district vocabulary, extracted from the held
overlay: 1,921 codes across 46 cities. A developer whose tract is zoned LI in
Austin can see the other three industrial districts in that city — IP, MI and
W/LO — which is the shape of a rezoning question. It is a list of codes, not a
statement that any of them is obtainable.

CURRENT PERMISSIONS ARE NOT A FUTURE LAND USE PLAN, and the guard below keeps
them apart. A comprehensive plan's future-land-use map looks like zoning, is
published beside it, and grants nothing: it is what a city says it would LIKE
the ground to become. Publishing one as zoning would tell a buyer they may build
something no ordinance permits.

  HOW THE GUARD WORKS, and what was tried and rejected. It reads the service's
  own layer name and URL for future-land-use vocabulary. A second test was
  measured and thrown away: scoring a layer by whether its codes look like
  category phrases rather than short codes. On the 46 held layers that test
  flags Hutto (every code written "Agriculture (AG)"), Pflugerville, Leander
  (whose codes are PUD names) and San Antonio (overlay suffixes like "AE-1 S")
  — four genuine zoning layers out of 46. A guard that refuses real zoning is
  worse than the risk it addresses, so only the name test is kept.
"""
from __future__ import annotations

import datetime as _dt
import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "overlays", "zoning.meta.json")

# A layer not touched in this long is worth naming. Three years is not a rule
# about ordinances -- cities amend on their own timetable -- it is the point at
# which "the city has not republished since" is worth a reader's attention.
STALE_YEARS = 3.0

FUTURE_LAND_USE = re.compile(
    r"future[\s_-]*land[\s_-]*use|\bflum\b|\bfluc?m?\b(?![a-z])|comprehensive[\s_-]*plan|"
    r"\bcomp[\s_-]*plan\b|land[\s_-]*use[\s_-]*plan|preferred[\s_-]*scenario", re.I)

NOT_IN_THIS_LAYER = (
    "a district code is a pointer into a use table, not the table: the permitted and conditional uses, "
    "density, height, lot coverage, setbacks and parking are in the ordinance, and any pending rezoning "
    "case is on the city's docket — neither is held here"
)

DATE_CAVEAT = (
    "this is when the CITY LAST EDITED THE LAYER, not when the ordinance took effect and not when it was "
    "last amended — a city can amend without republishing and republish without amending; the effective "
    "date is in the ordinance"
)


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"cities": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def cities() -> dict:
    return _load().get("cities") or {}


def _d(s):
    try:
        return _dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def reads_as_future_land_use(*fields) -> str | None:
    """A reason to refuse, or None. Name and URL only -- see the module note on
    the code-shape test that was measured and thrown away."""
    for f in fields:
        if f and FUTURE_LAND_USE.search(str(f)):
            return (f"the layer identifies itself as a future-land-use or comprehensive-plan product "
                    f"({str(f)[:120]}) — that is what a city would LIKE the ground to become and it grants "
                    f"nothing; it is not adopted zoning and is not published as zoning")
    return None


def dates(city: str | None) -> dict | None:
    """Layer currency for one city, with the effective-date caveat attached."""
    c = cities().get(str(city or "").strip())
    if not c:
        return None
    got, edited = _d(c.get("retrieved")), _d(c.get("layer_last_edited"))
    years = round((got - edited).days / 365.25, 1) if (got and edited) else None
    return {
        "city": city,
        "retrieved": c.get("retrieved"),
        "layer_last_edited": c.get("layer_last_edited"),
        "layer_schema_last_edited": c.get("layer_schema_last_edited"),
        "service_layer_name": c.get("service_layer_name"),
        "edit_date_unavailable": c.get("layer_last_edited") is None,
        "edit_date_error": c.get("layer_dates_error"),
        "years_stale_at_retrieval": years,
        "stale": bool(years is not None and years >= STALE_YEARS),
        "is_effective_date": False,
        "date_caveat": DATE_CAVEAT,
        "refused_as_future_land_use": reads_as_future_land_use(
            c.get("service_layer_name"), c.get("source_url")),
    }


def districts(city: str | None) -> list:
    c = cities().get(str(city or "").strip()) or {}
    return list(c.get("district_table") or [])


def siblings(city: str | None, cls: str | None, code: str | None = None) -> list:
    """The city's other districts in the same folded class — the shape of a
    rezoning question. A list of codes the city uses, never a claim that any of
    them could be obtained for this tract."""
    if not cls:
        return []
    k = str(code or "").strip()
    return [d for d in districts(city) if d.get("class") == cls and str(d.get("code")) != k]


def clause(rec: dict) -> str:
    """The currency-and-limits sentence for the zoning line."""
    city = rec.get("parcel.zoning_city") or rec.get("parcel.in_city")
    d = dates(city)
    bits = []
    if d:
        if d["refused_as_future_land_use"]:
            return f"THIS LAYER IS NOT ZONING: {d['refused_as_future_land_use']}"
        if d["layer_last_edited"]:
            s = f"the city last edited this layer {d['layer_last_edited']}"
            if d["years_stale_at_retrieval"] is not None and d["stale"]:
                s += f" — {d['years_stale_at_retrieval']:g} years before it was read on {d['retrieved']}"
            elif d["retrieved"]:
                s += f", read {d['retrieved']}"
            bits.append(s)
        elif d["retrieved"]:
            bits.append(f"read {d['retrieved']}; the service publishes no edit date"
                        + (f" ({d['edit_date_error']})" if d["edit_date_error"] else ""))
    sib = siblings(city, rec.get("parcel.zoning_class"), rec.get("parcel.zoning_code"))
    if sib:
        shown = [s["code"] for s in sib[:6]]
        bits.append(f"{city} carries {len(sib)} other {rec.get('parcel.zoning_class')} district"
                    f"{'s' if len(sib) != 1 else ''} ({', '.join(shown)}"
                    f"{f' and {len(sib) - len(shown)} more' if len(sib) > len(shown) else ''}) — "
                    "the shape of a rezoning question, not a claim that one is obtainable")
    if not bits:
        return ""
    return "; ".join(bits) + f". {DATE_CAVEAT}. And {NOT_IN_THIS_LAYER}."


def coverage() -> dict:
    """What the zoning estate covers, counted."""
    c = cities()
    edited = [v for v in c.values() if v.get("layer_last_edited")]
    stale = [k for k in c if (dates(k) or {}).get("stale")]
    return {
        "cities_with_a_layer": len(c),
        "with_a_layer_edit_date": len(edited),
        "without_an_edit_date": len(c) - len(edited),
        "stale_at_retrieval": sorted(stale),
        "stale_years_threshold": STALE_YEARS,
        "district_codes": sum(len(v.get("district_table") or []) for v in c.values()),
        "refused_as_future_land_use": sorted(
            k for k, v in c.items()
            if reads_as_future_land_use(v.get("service_layer_name"), v.get("source_url"))),
    }
