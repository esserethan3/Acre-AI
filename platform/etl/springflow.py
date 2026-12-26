"""The nearest spring with a USGS daily discharge record, read at render time
from data/water/spring_flow.json.gz (build_spring_flow.py): its period, the
latest day, the last complete water year against the record's median year,
the record low (and the days of no flow) and the record high.

A gauged spring's discharge is USGS's measurement at the gauging point —
regional evidence of the aquifer's condition. Never water at a parcel, a
yield, a recharge estimate or an entitlement; the clause says so each time.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "spring_flow.json.gz")
RADIUS_MI = 30.0
MI = 1609.344


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "sites": []}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    for s in d.get("sites", []):
        s["_lat"], s["_lon"] = math.radians(s["lat"]), math.radians(s["lon"])
        for k in ("water_years", "months", "daily"):   # the record behind the facts: 19 MB held, and none of it is said
            s.pop(k, None)
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def site(no) -> dict | None:
    n = str(no or "").strip()
    return next((s for s in _load().get("sites", []) if s["no"] == n), None) if n else None


def nearest(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{"site": {...}, "m": metres} for the nearest gauged spring within the radius, or None."""
    try:
        la, lo = math.radians(float(lat)), math.radians(float(lon))
    except (TypeError, ValueError):
        return None
    best, best_m = None, radius_mi * MI
    for s in _load().get("sites", []):
        d = pointgrid.distance_rad_m(la, lo, s["_lat"], s["_lon"])
        if d < best_m:
            best, best_m = s, d
    return {"site": best, "m": best_m} if best else None


def _cfs(v) -> str:
    v = float(v)
    if v == 0:
        return "no flow"
    if v >= 100:
        return f"{v:,.0f} cfs"
    return (f"{v:,.2f} cfs" if v < 1 else f"{v:,.1f} cfs").replace(".00 cfs", " cfs").replace(".0 cfs", " cfs")


def _pct(n, d) -> str:
    return f"{100.0 * n / d:.1f}%".replace(".0%", "%") if d else "0%"


def clause(lat, lon, registered_no=None) -> str:
    """'; the nearest spring with a USGS daily discharge record is …' or '' when none lies within RADIUS_MI.
    With registered_no equal to the gauged site's number the clause says 'this spring's own … record'."""
    hit = nearest(lat, lon)
    if hit is None:
        return ""
    s, m = hit["site"], hit["m"]
    se = s["series"]
    m_ = meta()
    county = f", {s['county']} County" if s.get("county") else ""
    if str(registered_no or "") == s["no"]:
        head = "this spring's own USGS daily discharge record"
    else:
        head = f"the nearest spring with a USGS daily discharge record is {s['name']} (site {s['no']}{county}), {m / MI:,.1f} mi away"
    latest = se.get("latest") or {}
    bits = [f"{se['days']:,} daily means {se['from']} to {se['to']} ({_pct(se['approved_days'], se['days'])} approved"
            + (f", {se['estimated_days']:,} of them estimated by USGS" if se.get("estimated_days") else "") + ")"]
    if latest:
        bits.append(f"the latest {_cfs(latest['cfs'])} on {latest['date']} ({latest['status']}{', estimated' if latest.get('estimated') else ''})")
    lwy, med = se.get("last_complete_water_year"), se.get("median_of_complete_water_year_means_cfs")
    if lwy and med is not None and se.get("complete_water_year_span"):
        a, b = se["complete_water_year_span"]
        bits.append(f"water year {lwy['wy']} averaged {_cfs(lwy['mean_cfs'])} against a median of {_cfs(med)} over {se['complete_water_years']} complete water years ({a}–{b})")
    lo, hi = se.get("min") or {}, se.get("max") or {}
    if lo:
        z = se.get("zero_days") or 0
        zy = se.get("zero_years") or []
        zero = ""
        if z:
            zero = f" ({z:,} day{'s' if z != 1 else ''} of no flow, " + (f"all in {zy[0]}" if len(zy) == 1 else f"across {len(zy)} years {zy[0]}–{zy[-1]}") + ")"
        bits.append(f"the record low is {_cfs(lo['cfs'])} on {lo['date']}{zero}" + (f" and the record high {_cfs(hi['cfs'])} on {hi['date']}" if hi else ""))
    # a second gauging point of the same springs within a mile whose record runs later (Las Moras: the SP site's series ended
    # in 2014, the ST site below the pool continues it) is named, never merged
    later = [o for o in _load().get("sites", []) if o["no"] != s["no"] and pointgrid.distance_rad_m(s["_lat"], s["_lon"], o["_lat"], o["_lon"]) < MI
             and (o["series"].get("to") or "") > (se.get("to") or "")]
    for o in sorted(later, key=lambda o: o["series"]["to"], reverse=True)[:1]:
        ol = o["series"].get("latest") or {}
        bits.append(f"a second gauging point of the same springs, {o['name']} (site {o['no']}), carries the record on to {o['series']['to']}"
                    + (f" (latest {_cfs(ol['cfs'])}, {ol['status']})" if ol else "") + " — a different point, not merged with this one")
    return (f"; {head}: " + "; ".join(bits)
            + " — a gauged spring's discharge is regional evidence of the aquifer's condition, not water at this parcel, not a yield, not a recharge estimate and not an entitlement"
            + f" (USGS daily values, read {m_.get('retrieved') or 'undated'})")
