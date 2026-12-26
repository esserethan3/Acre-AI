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
import os
import sys
from collections.abc import Mapping

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows  # noqa: E402
from pointgrid import MILE_M, Points, grid, rows_within  # noqa: E402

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
    # The store writes wells columnar under a declared field order; they come back as dicts here so every reader
    # downstream sees names, not positions.
    six = {"columns": 6}
    d = packedrows.load(PATH, {"wells": {"at": ("lat", "lon"), "fields": "well_fields"},
                               "strat": six, "litho": six, "calc_tds": six})
    wells = Points.of(d.get("wells"))
    return d.get("meta", {}), wells, grid(wells), _Carried(d)


# What each table's record holds: the name of a place, and the list of names its number stands for (None for a figure).
_PICK = (("unit", "formation"), ("top_ft", None), ("bot_ft", None), ("source", "source"), ("study", "study"))
RECORDS = {"strat": _PICK, "litho": (("unit", "lithology"),) + _PICK[1:],
           "calc_tds": (("formation", "formation"), ("depth_ft", None), ("method", "tds_method"), ("tds", None))}


class _Carried(Mapping):
    """{a well's id: {"strat", "litho", "calc_tds", "measured": its records, in the order filed}}, a key only where it
    has any. The first three tables are 612,186 rows of numbers: they are kept as arrays in the order of the wells,
    and a well's records are made when they are asked for."""

    def __init__(self, d: dict):
        import numpy as np
        names = d.get("tables") or {}
        self._tables: dict = {}
        for key, places in RECORDS.items():
            cols = d.get(key) or []
            if not len(cols) or not len(cols[0]):
                continue
            order = np.argsort(cols[0], kind="stable")
            ids, first = np.unique(packedrows.whole(cols[0][order], np.int64), return_index=True)
            kept = [(place, names.get(table) or [] if table else None,
                     np.where(np.isnan(c), -1, c).astype(np.int32)[order] if table else c[order])
                    for (place, table), c in zip(places, cols[1:])]
            self._tables[key] = (ids, np.append(first, len(order)).astype(np.int32), kept)
        self._measured: dict[int, list] = {}
        for rec in d.get("measured") or []:
            self._measured.setdefault(rec["id"], []).append(rec)

    def __getitem__(self, i) -> dict:
        import numpy as np
        out = {}
        for key, (ids, first, kept) in self._tables.items():
            j = int(np.searchsorted(ids, i))
            if j == len(ids) or ids[j] != i:
                continue
            a, z = first[j], first[j + 1]
            cols = [[names[n] if 0 <= n < len(names) else None for n in c[a:z].tolist()] if names is not None
                    else [None if x != x else x for x in c[a:z].tolist()] for _place, names, c in kept]
            places = [place for place, _names, _c in kept]
            out[key] = [dict(zip(places, r)) for r in zip(*cols)]
        if i in self._measured:
            out["measured"] = self._measured[i]
        if not out:
            raise KeyError(i)
        return out

    def _ids(self) -> set:
        return set(self._measured).union(*(ids.tolist() for ids, _first, _kept in self._tables.values()))

    def __iter__(self):
        return iter(sorted(self._ids()))

    def __len__(self) -> int:
        return len(self._ids())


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
    for w, dist in rows_within(wells, idx, lat, lon, radius_m):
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
