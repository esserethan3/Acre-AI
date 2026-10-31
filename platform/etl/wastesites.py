"""RRC's commercial waste disposal sites around a tract, by permit type — the `commercial_waste_sites` site line, at render
time.

    waste sites   data/water/rrc_waste_sites.json (build_rrc_waste_sites.py): every site on the Railroad Commission's GIS
                  layer "Commercial Waste Disposal Sites", by RRC's permit type for it, with its county, its RRC district
                  office and its position

The nearest site, at whatever distance, and the counts within 5 and 10 mi of the centroid, by type (round 6, step 55).

WHAT A SITE IS, here: a site RRC maps as a commercial waste disposal site, under the permit type RRC gives it: on
2026-10-31, "RECLAMATION_PLANT" or "STATIONARY TREATMENT FACILITY". Each is worded as that type and nothing more.

WHAT IT IS NOT. A permit type is all the map says of a site: not what it takes, treats or holds, its capacity, whether it is
operating, or anything about produced water in particular. So no site is called a recycling site, a buyer or an outlet,
and nearness is not a finding about the parcel. The operator and facility names on the layer are never read. Nothing is
stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "rrc_waste_sites.json")
RINGS_MI = (5, 10)
# RRC's permit types, as words: (one, many). A type not listed here is quoted as RRC writes it.
TYPES = {"RECLAMATION_PLANT": ("reclamation plant", "reclamation plants"),
         "STATIONARY TREATMENT FACILITY": ("stationary treatment facility", "stationary treatment facilities")}


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, list]:
    """(meta, [site]); ({}, []) without the store."""
    if not os.path.exists(PATH):
        return {}, []
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh) or {}
    return d.get("meta") or {}, [s for s in d.get("sites") or [] if s.get("lat") is not None and s.get("lon") is not None]


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def type_words(kind: str, n: int = 1) -> str:
    one, many = TYPES.get(kind, (f"'{kind}'", f"'{kind}' sites"))
    return one if n == 1 else many


def nearby(lat, lon) -> dict | None:
    """{"nearest": {"site", "m"}, "within": {5: [(site, m)], 10: [(site, m)]}, "sites": n} — or None without the store or a
    point. The nearest is the nearest of every site the map holds, however far."""
    m, sites = _load()
    if not m or not sites or lat is None or lon is None:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    hits = sorted(((s, pointgrid.haversine_m(la, lo, s["lat"], s["lon"])) for s in sites), key=lambda t: t[1])
    return {"nearest": {"site": hits[0][0], "m": hits[0][1]},
            "within": {r: [(s, d) for s, d in hits if d < r * MILE_M] for r in RINGS_MI}, "sites": len(sites)}


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _county(name) -> str:
    return " ".join(w.capitalize() for w in str(name or "").split())


def _by_type(pairs) -> str:
    """'4 reclamation plants, 2 stationary treatment facilities', in RRC's types, the most first."""
    n: dict = {}
    for s, _d in pairs:
        n[s["type"]] = n.get(s["type"], 0) + 1
    return ", ".join(f"{k:,} {type_words(t, k)}" for t, k in sorted(n.items(), key=lambda kv: (-kv[1], kv[0])))


def clause(lat, lon, county=None) -> str | None:
    """The site line's sentence, or None without the store or a point."""
    hit = nearby(lat, lon)
    if hit is None:
        return None
    m = meta()
    cty = str(county).strip() if county and str(county).strip() else None
    where = f" in {cty} County" if cty else ""
    s, d = hit["nearest"]["site"], hit["nearest"]["m"]
    listed_in = _county(s.get("county"))
    own = f", in {listed_in} County" if listed_in and (not cty or listed_in.upper() != cty.upper()) else ""
    w5, w10 = hit["within"][5], hit["within"][10]
    counts = ("none within 10 mi" if not w10
              else f"none within 5 mi, {len(w10):,} within 10 mi ({_by_type(w10)})" if not w5
              else f"{len(w5):,} within 5 mi and {len(w10):,} within 10 mi ({_by_type(w10)})")
    total = hit["sites"]
    whole = f"the map holds {total:,} such sites statewide ({_by_type((x, 0) for x in _load()[1])})"
    return (f"commercial waste sites: the nearest site on the Railroad Commission's map of commercial waste disposal sites "
            f"lies {_dist(d)} from the centroid{where}, a {type_words(s['type'])} by RRC's permit type{own}; {counts}; "
            f"{whole} (RRC public viewer, Commercial Waste Disposal Sites, read {m.get('retrieved') or 'undated'}) — the map "
            "gives each site's permit type and position only: not what it takes, treats or holds, its capacity, or whether "
            "it is operating, and nearness is not a finding about the parcel")
