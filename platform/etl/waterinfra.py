"""Four water layers that were acquired, parsed, counted in the coverage matrix
and read by nobody, looked up here at render time by county.

The gap inventory (platform/docs/water-gaps.md) found them by measuring which
stores any render module actually opens. Every one was credited as coverage
while reaching no reader at all:

    gam_county_properties.json   578 modelled records, 252 counties
    water_districts.json         2,765 districts, 179 counties
    puc_water_utilities.json     879 rate-regulated utilities, 131 counties
    desal_plants.json            59 plants, 43 counties

WHAT EACH ONE IS, AND WHAT IT IS NOT:

  MODELLED AQUIFER PROPERTIES are model INPUTS. Hydraulic conductivity is what
  TWDB's calibrated model was told the rock does, at a cell hundreds of metres
  across, so the model would reproduce measured levels. It is not a measurement
  under any parcel, not a well's yield, not a specific capacity and not a
  permitted volume. It says which ORDER OF MAGNITUDE of well performance the
  region is in, and the clause says so in those words.

  A DISTRICT IS AN AUTHORITY, NOT A CONNECTION. A county with 115 municipal
  utility districts is a county where somebody may already have built water
  infrastructure. Whether one of them serves a particular tract, and whether it
  has capacity, is a question for that district — a boundary is not a service
  commitment and this never says otherwise.

  RATE REGULATION IS ABOUT WHO SETS THE PRICE. The PUC rate-regulates
  investor-owned utilities; municipal and district systems set their own rates.
  It tells a buyer which body to ask about a tariff, nothing about capacity.

  A DESALINATION PLANT IS A REGIONAL FACILITY. It is somebody else's plant
  treating somebody else's water under somebody else's contract. It is evidence
  that brackish supply is being developed in the region, never a supply
  available to a parcel.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WATER = os.path.join(ROOT, "data", "water")

GAM = os.path.join(WATER, "gam_county_properties.json")
DISTRICTS = os.path.join(WATER, "water_districts.json")
PUC = os.path.join(WATER, "puc_water_utilities.json")
DESAL = os.path.join(WATER, "desal_plants.json")

# A district type's name in running text is the name TCEQ's own Water Districts Viewer gives its code, as the store
# records it (meta.type_codes[code].tceq_name), in lower case with "&" as "and". A type the viewer does not draw has
# no name, and the clause gives its code instead of a guess: until 2026-11-07 a hand list here guessed NYD to be a
# navigation district, though its one member is Caldwell County MUD 8, and RD a reclamation district, where TCEQ's
# viewer says Regional District. TCEQ names OTH "Other", said "other district" so the count reads as districts.
def type_name(group) -> str | None:
    """The running-text name of a type group (a code, or MMD/MD, TCEQ's renderer's group), or None."""
    codes = ((_districts().get("meta") or {}).get("type_codes") or {})
    names = {e.get("tceq_name") for c, e in codes.items()
             if (e.get("render_group") or c) == group and e.get("tceq_name")}
    if len(names) != 1:
        return None
    name = " ".join(names.pop().replace("&", "and").split()).lower()
    return "other district" if name == "other" else name


def _plural(name: str, n: int) -> str:
    if n == 1:
        return name
    return name[:-1] + "ies" if name.endswith("y") and name[-2:-1] not in "aeiou" else name + "s"


def type_phrase(group, n: int) -> str:
    """'3 river authorities', '16 municipal utility districts', or '1 district TCEQ codes NYD' for a type TCEQ's
    viewer does not draw."""
    name = type_name(group)
    return f"{n:,} {_plural(name, n)}" if name else f"{n:,} {_plural('district', n)} TCEQ codes {group}"
# Conductivity bands, in feet per day, as orders of magnitude rather than
# thresholds anybody must meet. A well's actual yield depends on thickness,
# completion and the water that is there; this says what kind of rock it is.
# What a source writes where it has no value. None of these is a measurement.
NO_DATA = {"", "no data", "none", "n/a", "na", "not stated", "unknown", "-", "--"}

K_BANDS = ((1.0, "very low — the kind of rock a domestic well struggles in"),
           (10.0, "low"), (50.0, "moderate"),
           (200.0, "high — the kind of rock that supports an irrigation or municipal well"),
           (float("inf"), "very high"))


def _loader(path):
    @functools.lru_cache(maxsize=1)
    def load() -> dict:
        if not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8") as fh:
            return json.load(fh) or {}
    return load


_gam, _districts, _puc, _desal = _loader(GAM), _loader(DISTRICTS), _loader(PUC), _loader(DESAL)


def reload() -> None:
    for f in (_gam, _districts, _puc, _desal):
        f.cache_clear()


def _county(name) -> str:
    return str(name or "").replace(" County", "").strip()


def _band(k: float) -> str:
    for edge, label in K_BANDS:
        if k < edge:
            return label
    return K_BANDS[-1][1]


def _num(v) -> str:
    f = float(v)
    return f"{f:,.0f}" if abs(f) >= 100 or f == int(f) else f"{f:,.2f}".rstrip("0").rstrip(".")


# --------------------------------------------------------------- modelled rock
def modelled_properties(county) -> list:
    """Every model that covers the county, with its layer statistics."""
    c = _county(county)
    if not c:
        return []
    out = []
    for code, m in (_gam().get("models") or {}).items():
        rec = (m.get("counties") or {}).get(c)
        if rec:
            out.append({"model": m.get("model"), "code": code, **rec})
    return out


def modelled_clause(county) -> str:
    """What the calibrated models were told the rock does. MODEL INPUT."""
    mods = modelled_properties(county)
    if not mods:
        why = (_gam().get("meta") or {}).get("why_those_counties_are_empty") or ""
        empty = (_gam().get("meta") or {}).get("texas_counties_without_modelled_flow_properties") or []
        if _county(county) in empty:
            return (f" No calibrated model publishes flow properties for {_county(county)} County — "
                    f"TWDB releases a grid for the models covering it but no properties archive, so there is "
                    f"nothing modelled to quote, which is an absence of a published file rather than a finding "
                    f"about the rock.")
        return ""
    best = None
    for m in mods:
        for layer, d in (m.get("layers") or {}).items():
            k = (d.get("horizontal_hydraulic_conductivity_ft_per_day") or {}).get("median")
            if k is None:
                continue
            if best is None or k > best["k"]:
                best = {"k": float(k), "model": m["model"], "layer": layer,
                        "cells": d.get("active_cells"), "n": (d.get("horizontal_hydraulic_conductivity_ft_per_day") or {}).get("n"),
                        "thick": ((d.get("cell_thickness_ft") or {}).get("median"))}
    if best is None:
        return ""
    s = (f" The most transmissive layer any calibrated model gives this county is layer {best['layer']} of the "
         f"{best['model']}, at a median horizontal hydraulic conductivity of {_num(best['k'])} ft/day "
         f"({_band(best['k'])})")
    if best.get("thick"):
        s += f" over a median modelled thickness of {_num(best['thick'])} ft"
    if best.get("n"):
        s += f", across {best['n']:,} model cells"
    s += (". That is a MODEL INPUT — the value TWDB's model was given so it would reproduce measured water levels "
          "over cells hundreds of metres across. It is not a measurement under this parcel, not a well's yield, "
          "not a specific capacity and not a permitted volume; it says which order of magnitude of well "
          "performance the region is in, and a well here still has to be drilled and tested.")
    return s


# ------------------------------------------------------------------- districts
def districts(county) -> dict | None:
    c = _county(county)
    return ((_districts().get("by_county") or {}).get(c)) if c else None


def districts_clause(county) -> str:
    """Who already holds water-infrastructure authority here."""
    d = districts(county)
    if not d or not d.get("districts"):
        return ""
    total, active = int(d["districts"]), int(d.get("active") or 0)
    kinds = d.get("by_type") or {}
    top = sorted(kinds.items(), key=lambda kv: -kv[1])[:3]
    named = "; ".join(type_phrase(t, n) for t, n in top)
    s = (f" {_county(county)} County holds {total:,} state-registered water district{'s' if total != 1 else ''}, "
         f"{active:,} of them active")
    if named:
        s += f" — {named}"
    s += (". A district is an AUTHORITY, not a connection: its existence means somebody may already have built "
          "water or wastewater infrastructure in the county, and whether one of them serves this tract, and "
          "whether it has capacity to, is a question for that district. A boundary is not a service commitment.")
    return s


# -------------------------------------------------------- rate-regulated price
def puc_utilities(county) -> list:
    c = _county(county)
    if not c:
        return []
    return [u for u in (_puc().get("utilities") or {}).values()
            if c == _county(u.get("primary_county")) or c in [_county(x) for x in (u.get("counties") or [])]]


def puc_clause(county) -> str:
    """Who sets the tariff, which is a different question from who can serve."""
    us = puc_utilities(county)
    if not us:
        return ""
    n = len(us)
    s = (f" {n:,} investor-owned water or sewer utilit{'ies' if n != 1 else 'y'} operating in this county "
         f"{'are' if n != 1 else 'is'} RATE-REGULATED by the Public Utility Commission of Texas")
    if n <= 3:
        s += " (" + "; ".join(sorted({str(u.get("utility_name") or "").title() for u in us})) + ")"
    s += (". That governs who sets and approves the tariff, not who can serve a tract or at what volume — "
          "a municipal or district system in the same county sets its own rates and does not appear here.")
    return s


# ----------------------------------------------------------- alternative supply
def _km(a_lat, a_lon, b_lat, b_lon) -> float:
    return pointgrid.distance_m(a_lat, a_lon, b_lat, b_lon) / 1000.0     # along the GRS80 ellipsoid (round 7, step 62)


def desal_plants(county, lat=None, lon=None, within_km: float = 80.0) -> list:
    """Plants in the county, and — where a point is given — plants near it.

    The county list is the defensible one: TWDB publishes the plant's county.
    The distance is a convenience for a reader and is straight-line.
    """
    c = _county(county)
    out = []
    for p in (_desal().get("plants") or []):
        in_county = c and _county(p.get("county")) == c
        d = None
        if lat is not None and lon is not None and p.get("lat") is not None and p.get("lon") is not None:
            d = _km(float(lat), float(lon), float(p["lat"]), float(p["lon"]))
        if in_county or (d is not None and d <= within_km):
            out.append({**p, "in_county": bool(in_county), "km": d})
    out.sort(key=lambda p: (not p["in_county"], p["km"] if p["km"] is not None else 1e9))
    return out


def desal_clause(county, lat=None, lon=None) -> str:
    """Brackish supply being developed in the region — somebody else's plant."""
    ps = desal_plants(county, lat, lon)
    if not ps:
        return ""
    p = ps[0]
    where = "in this county" if p["in_county"] else (f"{p['km']:.0f} km away" if p.get("km") is not None else "nearby")
    s = f" The nearest desalination plant is {p.get('plant')} ({where})"
    bits = []
    if p.get("status"):
        bits.append(str(p["status"]).lower())
    if p.get("water_source"):
        bits.append(f"treating {str(p['water_source']).lower()}")
    if p.get("process"):
        bits.append(str(p["process"]).lower())
    if bits:
        s += ", " + ", ".join(bits)
    if p.get("production_mgd_as_published") is not None:
        s += f", rated {_num(p['production_mgd_as_published'])} MGD as published"
        if p.get("production_af_yr_converted"):
            s += f" ({int(p['production_af_yr_converted']):,} acre-ft/yr)"
    # raw_water_tds is a RECORD, not a number: TWDB publishes some as a single
    # figure and some as a range, and the store keeps both the text as published
    # and the parsed form. Printing the record would put a dict on the page, and
    # printing only 'value' would turn a published range into a point.
    tds = p.get("raw_water_tds") or {}
    if isinstance(tds, dict):
        if tds.get("low") is not None and tds.get("high") is not None:
            s += f"; its raw water is published at {_num(tds['low'])}–{_num(tds['high'])} mg/L TDS"
        elif tds.get("value") is not None:
            s += f"; its raw water is published at {_num(tds['value'])} mg/L TDS"
        elif str(tds.get("as_published") or "").strip().lower() not in NO_DATA:
            # "No Data" is TWDB's way of saying it did not record one, and
            # printing it as though it were a reading would put a phrase where a
            # number belongs.
            s += f"; its raw water is published as {tds['as_published']} TDS"
    elif tds:
        s += f"; its raw water is published at {tds} TDS"
    if len(ps) > 1:
        s += f". {len(ps) - 1} more within reach"
    s += (". A plant is a REGIONAL FACILITY — somebody else's, treating somebody else's water under somebody "
          "else's contract. It is evidence that brackish supply is being developed in this region, and it is "
          "never a supply available to this parcel.")
    return s
