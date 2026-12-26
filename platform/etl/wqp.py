"""Water Quality Portal station records near a point, looked up at render
time from data/water/wqp_stations.json (build_wqp_stations.py): the
nearest station with results on record, what has been sampled there (by
characteristic type), over which years, and when the last result was
submitted.

A record of sampling — not a result, not a standard, not the water's
condition today, never a parcel's water. The clause says so and names
the portal, where the results themselves stay by station id.
"""
from __future__ import annotations

import functools
import os

import packedrows
import pointgrid

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "wqp_stations.json")
RADIUS_M = 3 * pointgrid.MILE_M
TYPE_WORDS = {"Physical": "physical", "Inorganics, Major, Non-metals": "major ions and non-metals", "Inorganics, Major, Metals": "major metals", "Inorganics, Minor, Metals": "trace metals",
              "Inorganics, Minor, Non-metals": "minor non-metals", "Nutrient": "nutrients", "Microbiological": "bacteria", "Organics, Pesticide": "pesticides", "Organics, PCBs": "PCBs",
              "Organics, Other": "other organics", "Radiochemical": "radiochemicals", "Biological": "biological", "Biological, Fish": "fish", "Sediment": "sediment", "Toxicity": "toxicity",
              "Information": "field notes", "Stable Isotopes": "stable isotopes", "Population/Community": "communities", "Not Assigned": "unassigned", "unstated": "unstated"}
ORG_WORDS = {"TCEQMAIN": "TCEQ SWQM", "USGS-TX": "USGS Texas Water Science Center", "TXSTRMTM_WQX": "Texas Stream Team", "NALMS": "NALMS", "NARS": "EPA National Aquatic Resource Surveys"}


@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    """(the store, its stations with a place and a result, their grid)."""
    if not os.path.exists(PATH):
        return {"meta": {}, "stations": []}, [], {}
    d = packedrows.load(PATH, "stations", at=("lat", "lon", "results"))
    st = d.get("stations")
    pts = pointgrid.Points.of(st, keep=st.at["results"] > 0 if st else None)
    return d, pts, pointgrid.grid(pts)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def nearest(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"station": {...}, "m": metres, "within": stations within the radius} or None; None without a store."""
    d, pts, g = _load()
    if not d.get("stations"):
        return None
    try:
        hits = pointgrid.within(pts, g, float(lat), float(lon), radius_m)
    except (TypeError, ValueError):
        return None
    if not hits:
        return {"station": None, "m": None, "within": 0}
    i, m = hits[0]
    return {"station": pts[i], "m": m, "within": len(hits)}


def _dist(m: float) -> str:
    return f"{m / pointgrid.MILE_M:.1f} mi" if m >= 400 else f"{m:,.0f} m"


def clause(lat, lon, results=None) -> str:
    """'; the Water Quality Portal holds 67,483 results 1973–2024 for the nearest station with results, 0.8 mi away (…): physical 41,808 …; 6 such stations within 3 mi' plus, where `results` is given, what those samples found; '' without a store."""
    hit = nearest(lat, lon)
    if hit is None:
        return ""
    m = meta()
    src = f" (Water Quality Portal summaries read {m.get('built') or '—'})"
    if not hit["station"]:
        return f"; the Water Quality Portal lists no station with results within 3 mi{src} — no record of sampling near here, which says nothing about the water"
    s = hit["station"]
    kinds = list((s.get("types") or {}).items())[:4]
    kind_txt = ", ".join(f"{TYPE_WORDS.get(k, k.lower())} {v['results']:,}" + (f" (to {v['last_year']})" if v.get("last_year") and v["last_year"] != s.get("last_year") else "") for k, v in kinds)
    more = len(s.get("types") or {}) - len(kinds)
    typ = (s.get("type") or "station").lower().replace("lake, reservoir, impoundment", "lake or reservoir")
    yrs = f"{s['first_year']}–{s['last_year']}" if s.get("first_year") and s.get("last_year") else "years unstated"
    found = results(s["id"]) if results else ""                 # what those samples found, where the results store has it
    return (f"; the Water Quality Portal holds {s['results']:,} results {yrs} for the nearest station with results, {_dist(hit['m'])} away ({s['id']}, {s.get('name') or 'unnamed'}, a {typ} station of {ORG_WORDS.get(s.get('org'), s.get('org'))}): "
            f"{kind_txt}{f' and {more} more types' if more > 0 else ''}; last result submitted {s.get('last_submitted') or 'date unstated'}; {hit['within']} such station{'s' if hit['within'] != 1 else ''} within 3 mi{src}"
            + found + " — what has been sampled there and when"
            + (" and what the screened characteristics found" if found else ", not a result, not a standard and not the water's condition")
            + "; the rest of the results stay at the portal by station id")
