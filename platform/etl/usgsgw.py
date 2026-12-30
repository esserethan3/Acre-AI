"""USGS-measured groundwater levels near a point, looked up at render time
from data/water/usgs_gwlevels.json (build_usgs_gwlevels.py): the nearest
USGS groundwater site with depth-to-water readings, its record and how
many such sites lie within the radius.

A reading is a field measurement on a date at a well the USGS keeps: not
today's water level, not this parcel's, not a yield or a supply. Sites the
GWDB also holds are said to be the same hole, so the two stores are never
two witnesses.
"""
from __future__ import annotations

import functools
import os
from collections.abc import Mapping

import packedrows
import pointgrid

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "usgs_gwlevels.json")
RADIUS_M = 2 * pointgrid.MILE_M


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, Mapping]:
    if not os.path.exists(PATH):
        return {"meta": {}, "sites": []}, {}
    d = packedrows.load(PATH, "sites", at=("lat", "lon"))
    d["sites"] = pointgrid.Points.of(d.get("sites") or [])
    return d, pointgrid.grid(d["sites"])


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def nearest(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"site": {...}, "m": metres, "within": sites within the radius} or None; None also without a store."""
    d, g = _load()
    sites = d.get("sites") or []
    if not sites:
        return None
    try:
        hits = pointgrid.within(sites, g, float(lat), float(lon), radius_m)
    except (TypeError, ValueError):
        return None
    if not hits:
        return {"site": None, "m": None, "within": 0}
    i, m = min(hits, key=lambda h: h[1])
    return {"site": sites[i], "m": m, "within": len(hits)}


def _dist(m: float) -> str:
    return f"{m / pointgrid.MILE_M:.1f} mi" if m >= 400 else f"{m:,.0f} m"


def _ft(v) -> str:
    return f"{float(v):,.0f} ft" if float(v) >= 100 else f"{float(v):,.1f} ft"


def line(lat, lon, cited=None) -> str | None:
    """The usgs_groundwater line for a point, or None without a store or coordinates; `cited` is the state well number the GWDB evidence line names, if any."""
    hit = nearest(lat, lon)
    if hit is None:
        return None
    m = meta()
    src = f" (USGS Water Data API, readings through {m.get('latest_reading') or '—'}, read {m.get('built') or '—'})"
    if not hit["site"]:
        return ("USGS groundwater: no USGS-measured groundwater site within 2 mi of the centroid — the USGS network "
                "is sparse and this is not evidence about the water here"
                + src)
    s = hit["site"]
    if s.get("swn") and cited and s["swn"] == str(cited).strip().zfill(7):
        same = f", the well the groundwater evidence line cites (state well {s['swn']})"
    elif s.get("in_gwdb"):
        same = ", the same hole the GWDB store holds as state well " + s["swn"]
    else:
        same = f", state well {s['swn']} by its name, not in the GWDB wells table" if s.get("swn") else ""
    med = s.get("medians") or {}
    years = sorted(med)
    hist = ""
    if len(years) >= 2:
        y0, y1 = years[0], years[-1]
        d = float(med[y1]) - float(med[y0])
        way = "deeper" if d > 0.5 else "shallower" if d < -0.5 else "about the same"
        hist = f"; annual medians {y0}–{y1} ({len(years)} years with readings): {_ft(med[y0])} then {_ft(med[y1])}, {way}"
        if len(years) >= 5:
            hi, lo = max(years, key=lambda y: float(med[y])), min(years, key=lambda y: float(med[y]))
            hist += f"; deepest annual median {_ft(med[hi])} ({hi}), shallowest {_ft(med[lo])} ({lo})"
    aq = f", USGS aquifer code {s['aquifer_code']}" if s.get("aquifer_code") else ""
    dep = f", constructed depth {float(s['depth_ft']):,.0f} ft" if s.get("depth_ft") else ""
    yr0, yr1 = s["first"][:4], s["last"][:4]
    if s["n"] == 1:     # one reading is the latest, in its one year
        reads = f"has 1 depth-to-water reading, {_ft(s['latest_ft'])} below land surface on {s['latest_date']}"
    else:
        reads = (f"has {s['n']:,} depth-to-water readings " + (f"in {yr0}" if yr0 == yr1 else f"{yr0}–{yr1}")
                 + f", latest {_ft(s['latest_ft'])} below land surface on {s['latest_date']}")
    return (f"USGS groundwater: the nearest USGS-measured site {_dist(hit['m'])} away ({s['id']}{same}{aq}{dep}) {reads}"
            f"{hist}; "
            f"{hit['within']} such site{'s' if hit['within'] != 1 else ''} within 2 mi of the centroid{src} — field "
            "readings at a USGS well, not this parcel's water, "
            "not today's level, not a yield or a supply")
