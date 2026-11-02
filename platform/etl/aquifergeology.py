"""The aquifer geology under a location: what formations lie at what depths,
what the rock is, and what the water in it was measured or interpreted to be.

Read at render time from data/water/bracs_geology.json (build_bracs_gis.py),
which holds TWDB's BRACS GIS point release of 2026-10-28: 86,724 Texas wells,
106,959 stratigraphic picks, 456,126 lithologic picks, 49,101 TDS figures
calculated from geophysical logs and 4,173 laboratory analyses.

THREE KINDS OF EVIDENCE, NEVER MIXED. A parcel report that shows a salinity
number is useless unless the reader can tell what kind of number it is:

  measured      a laboratory analysis of a water sample, with the agency that
                ran it and TWDB's own reliability note
  interpreted   a TDS derived from a geophysical log by a named method
                (SP Method, Rwa Method, Mean Ro Method, Estepp Method …) — an
                interpretation of a physical measurement, not a sample
  picked        a formation top or a lithology, read from a log by a
                hydrogeologist; a depth, not a water quality at all

No modelled surface is in this store and none is reported here.

WHAT THIS IS NOT. Every number here belongs to a well at a stated distance from
this parcel's centroid, not to the parcel. Formation depths vary across a lease;
salinity varies with depth and place. A pick five miles away says what was found
five miles away, and the line says so, with the distance.

SPATIAL RESOLUTION IS THE DISTANCE, AND IT IS ALWAYS PUBLISHED. There is no
interpolation here, no surface, no kriging: the nearest evidence is reported
with how far away it is, so a reader can judge it. That is the honest resolution
of point evidence.

A BOTTOM CAN BE MISSING. TWDB records a formation whose base was not picked with
a bottom of zero, and the builder turns that into None: 24,692 of the
stratigraphic picks have a top and no bottom. "Edwards from 320 ft, base not
picked" is what the record says, and it is what this reports.
"""
from __future__ import annotations

import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pointgrid import MILE_M, grid, within  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "bracs_geology.json")

# Five miles, the same radius the BRACS salinity line uses. Formation depth is
# regional and travels further than a yield does, but past five miles the
# nearest pick stops being evidence about this tract and becomes trivia.
RADIUS_M = 5 * MILE_M

NOT_UNDER_THIS_PARCEL = (
    "every depth and every analysis here belongs to the well named, at the distance given, not to "
    "this parcel: formation depths vary across a lease and salinity varies with depth and place"
)

KIND = {
    "measured": "measured in a laboratory from a water sample",
    "interpreted": "interpreted from a geophysical log by the stated method, not a sample",
}


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, wells, index, by_well) or ({}, [], {}, {}) with no store."""
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    # The store writes wells columnar under a declared field order; rebuild the
    # dicts here so every reader downstream sees names, not positions.
    fields = d.get("well_fields")
    rows = d.get("wells", [])
    if fields:
        wells = [dict(zip(fields, r)) for r in rows]
    else:                                   # an older store, still a list of dicts
        wells = list(rows)
    wells = [w for w in wells if w.get("lat") is not None and w.get("lon") is not None]
    idx = grid(wells)
    tables = d.get("tables", {})
    by: dict[int, dict] = {}

    def add(key, rows, namer):
        for r in rows:
            by.setdefault(r[0], {}).setdefault(key, []).append(namer(r))

    add("strat", d.get("strat", []),
        lambda r: {"unit": _name(tables.get("formation"), r[1]), "top_ft": r[2], "bot_ft": r[3],
                   "source": _name(tables.get("source"), r[4]), "study": _name(tables.get("study"), r[5])})
    add("litho", d.get("litho", []),
        lambda r: {"unit": _name(tables.get("lithology"), r[1]), "top_ft": r[2], "bot_ft": r[3],
                   "source": _name(tables.get("source"), r[4]), "study": _name(tables.get("study"), r[5])})
    add("calc_tds", d.get("calc_tds", []),
        lambda r: {"formation": _name(tables.get("formation"), r[1]), "depth_ft": r[2],
                   "method": _name(tables.get("tds_method"), r[3]), "tds": r[4]})
    for rec in d.get("measured", []):
        by.setdefault(rec["id"], {}).setdefault("measured", []).append(rec)
    return d.get("meta", {}), wells, idx, by


def _name(table, i):
    if table is None or i is None:
        return None
    try:
        return table[i]
    except (IndexError, TypeError):
        return None


def meta() -> dict:
    return _load()[0]


def held() -> bool:
    return bool(_load()[1])


def nearby(lat, lon, radius_m: float = RADIUS_M) -> list | None:
    """Wells with geology within the radius, nearest first, each with what it
    carries. None means the store is not held — which is not the same as a
    search that found nothing, and the line keeps them apart."""
    _m, wells, idx, by = _load()
    if not wells:
        return None
    out = []
    for i, dist in within(wells, idx, lat, lon, radius_m):
        w = wells[i]
        rec = by.get(w["id"])
        if not rec:
            continue                      # a BRACS well with no geology picked
        out.append({"well": w, "m": dist, **rec})
    return out


def deepest_pick(hits: list) -> dict | None:
    """The nearest well that has a stratigraphic column, and its picks in depth
    order. A column is what a reader wants: what is under here, in order."""
    for h in hits:
        if h.get("strat"):
            col = sorted(h["strat"], key=lambda p: (p["top_ft"] is None, p["top_ft"] or 0.0))
            return {"m": h["m"], "well": h["well"], "picks": col}
    return None


def nearest_salinity(hits: list) -> dict | None:
    """The nearest salinity figure, measured for preference and interpreted only
    when no measurement is nearer — and it always says which it is."""
    best_meas = best_calc = None
    for h in hits:
        for rec in h.get("measured", []) or []:
            if rec.get("tds") is not None and best_meas is None:
                best_meas = {"kind": "measured", "m": h["m"], "well": h["well"], "tds": rec["tds"],
                             "date": rec.get("date"), "agency": rec.get("agency"),
                             "reliability": rec.get("reliability"),
                             "screen_top_ft": rec.get("screen_top_ft"),
                             "screen_bot_ft": rec.get("screen_bot_ft"),
                             "aquifer_code": rec.get("aquifer_code")}
        for rec in h.get("calc_tds", []) or []:
            if rec.get("tds") is not None and best_calc is None:
                best_calc = {"kind": "interpreted", "m": h["m"], "well": h["well"], "tds": rec["tds"],
                             "method": rec.get("method"), "depth_ft": rec.get("depth_ft"),
                             "formation": rec.get("formation")}
        if best_meas and best_calc:
            break
    if best_meas and best_calc:
        return best_meas if best_meas["m"] <= best_calc["m"] else best_calc
    return best_meas or best_calc


def _ft(v) -> str:
    return f"{v:,.0f} ft" if v is not None else "?"


def interval(p: dict) -> str:
    """A pick's depth interval, saying when the base was never picked rather
    than printing a zero that would read as the land surface."""
    if p["top_ft"] is None and p["bot_ft"] is None:
        return "depth not picked"
    if p["bot_ft"] is None:
        return f"from {_ft(p['top_ft'])}, base not picked"
    return f"{_ft(p['top_ft'])}–{_ft(p['bot_ft'])}"


def clause(rec: dict, county: str | None = None, limit: int = 4) -> str | None:
    """The aquifer-geology sentence for a parcel, or None when nothing is held.

    `county` only names the place the search ran; the evidence is found by
    coordinates, never by county, so a well just over the line still counts.
    """
    lat, lon = rec.get("location.lat"), rec.get("location.lon")
    if lat is None or lon is None:
        return None
    hits = nearby(lat, lon)
    if hits is None:
        return None
    m = meta()
    rel = (m.get("release") or {}).get("BRACS_well_locations") or "undated"
    src = f"TWDB BRACS GIS point release {rel}, read {m.get('retrieved') or 'undated'}"
    miles = RADIUS_M / MILE_M
    cty = str(county).strip() if county and str(county).strip().lower() not in ("", "none", "unknown") else None
    where = f"the centroid{' in ' + cty + ' County' if cty else ''}"
    if not hits:
        return (f"aquifer geology: no BRACS well with a formation, lithology or salinity record within "
                f"{miles:,.0f} mi of {where} ({src}) — BRACS logs the mapped brackish aquifers, so "
                f"no record here is not a finding about the rock or the water")
    bits = []
    col = deepest_pick(hits)
    if col:
        shown = "; ".join(f"{p['unit'] or 'unnamed unit'} {interval(p)}" for p in col["picks"][:limit])
        more = f" and {len(col['picks']) - limit} more" if len(col["picks"]) > limit else ""
        bits.append(f"nearest logged column {col['m'] / MILE_M:,.1f} mi: {shown}{more}")
    sal = nearest_salinity(hits)
    if sal:
        where = f"{sal['m'] / MILE_M:,.1f} mi"
        if sal["kind"] == "measured":
            when = f" sampled {sal['date']}" if sal.get("date") else ""
            who = f" by {sal['agency']}" if sal.get("agency") else ""
            screen = ""
            if sal.get("screen_top_ft") is not None or sal.get("screen_bot_ft") is not None:
                screen = f", screened {_ft(sal.get('screen_top_ft'))}–{_ft(sal.get('screen_bot_ft'))}"
            bits.append(f"nearest MEASURED TDS {sal['tds']:,.0f} mg/L at {where}{screen}{when}{who} "
                        f"— {KIND['measured']}")
        else:
            at = f" at {_ft(sal.get('depth_ft'))}" if sal.get("depth_ft") is not None else ""
            fm = f" in the {sal['formation']}" if sal.get("formation") else ""
            bits.append(f"nearest INTERPRETED TDS {sal['tds']:,.0f} mg/L{at}{fm} at {where} "
                        f"by the {sal.get('method') or 'unstated'} — {KIND['interpreted']}")
    n_litho = sum(len(h.get("litho") or []) for h in hits)
    if n_litho:
        bits.append(f"{n_litho:,} lithologic interval(s) logged within {miles:,.0f} mi")
    return (f"aquifer geology: " + " · ".join(bits) + f" ({src}) — {NOT_UNDER_THIS_PARCEL}")
