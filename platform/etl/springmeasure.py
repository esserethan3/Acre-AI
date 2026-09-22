"""USGS's field discharge measurements at a spring, read at render time from
data/water/usgs_spring_measurements.json.gz (build_usgs_spring_measurements.py)
and rendered on the springs line after the registered spring: how many times
USGS measured the spring, over what span, the latest reading with USGS's own
rating and procedure, the median, the readings of no flow, the low and high.

A field measurement is a discharge USGS measured on one visit — a reading,
never a continuous record (the gauged springs' daily means are springflow.py),
never a yield, never water at a parcel and nothing about the aquifer under
one; the clause says so each time. Where the registered spring has no
reading, the nearest spring USGS has measured within RADIUS_MI is named as
context, and where none lies within it the clause is empty.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "usgs_spring_measurements.json.gz")
RADIUS_MI = 10.0
EARTH_M = 6_371_000.0
MI = 1609.344
RATINGS = {"E": "excellent", "G": "good", "F": "fair", "P": "poor", "U": None, "X": None}
PROCEDURES = {"Mid-section": "by the mid-section method", "Flume": "by flume", "Weir": "by weir", "Volumetric": "volumetric", "Mixed": "by mixed methods",
              "Acoustic Doppler Current Profiler": "by acoustic Doppler current profiler", "Unspecified": None, "Estimated": "estimated", "Observed Zero Flow": "no flow observed"}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "sites": []}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    for s in d.get("sites", []):
        s["_lat"], s["_lon"] = math.radians(s["lat"]), math.radians(s["lon"])
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def record(no) -> dict | None:
    n = str(no or "").strip()
    return next((s for s in _load().get("sites", []) if s["no"] == n), None) if n else None


def _haversine_m(la1, lo1, la2, lo2) -> float:
    dlat, dlon = la2 - la1, lo2 - lo1
    a = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def nearest(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{"site": {...}, "m": metres, "within": measured springs inside the radius} for the nearest spring with a reading in its
    statistics (a site whose only published values are flagged is skipped), or None."""
    try:
        la, lo = math.radians(float(lat)), math.radians(float(lon))
    except (TypeError, ValueError):
        return None
    best, best_m, within = None, radius_mi * MI, 0
    for s in _load().get("sites", []):
        if not s["summary"].get("in_statistics"):
            continue                                       # a site whose only published values are flagged is no context
        d = _haversine_m(la, lo, s["_lat"], s["_lon"])
        if d < radius_mi * MI:
            within += 1
        if d < best_m:
            best, best_m = s, d
    return {"site": best, "m": best_m, "within": within} if best else None


def _cfs(v) -> str:
    v = float(v)
    if v == 0:
        return "no flow"
    if v >= 100:
        return f"{v:,.0f} cfs"
    return (f"{v:,.2f} cfs" if v < 1 else f"{v:,.1f} cfs").replace(".00 cfs", " cfs").replace(".0 cfs", " cfs")


def _n(n: int, word: str) -> str:
    return f"{n:,} {word}{'s' if n != 1 else ''}"


def _reading(r: dict) -> str:
    how = []
    rated = RATINGS.get(r.get("rated") or "U")
    if rated:
        how.append(f"rated {rated} by USGS")
    proc = r.get("procedure")
    if proc:
        worded = PROCEDURES.get(proc, f"by {proc}")
        if worded:
            how.append(worded)
    if r.get("approval") == "P":
        how.append("provisional")
    return f"{_cfs(r['cfs'])} on {r['date']}" + (f" ({', '.join(how)})" if how else "")


def describe(s: dict) -> str:
    """The measured record at one site: count and span, the latest reading, the median, no-flow readings, low and high."""
    su = s["summary"]
    n = su["n"]
    if not su.get("in_statistics"):
        named = "; ".join(f"{x['cfs']:,.0f} cfs on {x['date']}" for x in su["flagged"])
        return f"{'one published value' if n == 1 else _n(n, 'published value')} only, {named} — outside any spring's range, kept as USGS prints it and not read as a discharge"
    if n == 1:
        return f"one field measurement, {_reading(su['latest'])}" + (" — a single visit" if su["latest"]["cfs"] != 0 else " — a single visit that found no flow")
    bits = [f"{_n(n, 'field measurement')} {su['from']} to {su['to']} ({_n(su['years'], 'year')})", f"the latest {_reading(su['latest'])}"]
    if su.get("median_cfs") is not None:
        bits.append(f"the median reading {_cfs(su['median_cfs'])}")
    z = su.get("zero_observations") or 0
    if z:
        zs = su.get("zero_span") or [None, None]
        bits.append(f"{_n(z, 'reading')} of no flow" + (f" ({zs[0]} to {zs[1]})" if zs[0] and zs[0] != zs[1] else (f" ({zs[0]})" if zs[0] else "")))
    lo, hi = su.get("min"), su.get("max")
    if lo and hi and lo["cfs"] != 0:
        bits.append(f"the lowest {_cfs(lo['cfs'])} ({lo['date']}) and the highest {_cfs(hi['cfs'])} ({hi['date']})")
    elif hi:
        bits.append(f"the highest {_cfs(hi['cfs'])} ({hi['date']})")
    if su.get("flagged"):
        named = "; ".join(f"{x['cfs']:,.0f} cfs on {x['date']}" for x in su["flagged"])
        bits.append(f"{_n(len(su['flagged']), 'published value')} outside any spring's range ({named}) kept as USGS prints it and left out of these statistics")
    return "; ".join(bits)


def clause(lat, lon, registered_no=None) -> str:
    """'; USGS has measured this spring's discharge …' for the registered spring's own readings, else '; no USGS field measurement at this
    spring; the nearest spring USGS has measured is …' within RADIUS_MI, else ''."""
    m_ = meta()
    if not m_:
        return ""
    own = record(registered_no) if registered_no else None
    tail = (" — a discharge measured on a visit, not a continuous record, not a yield, not water at this parcel and nothing about the aquifer under it"
            f" (USGS field measurements, read {m_.get('retrieved') or 'undated'})")
    if own and not own["summary"].get("in_statistics"):
        return f"; USGS's own visits to this spring: {describe(own)} (USGS field measurements, read {m_.get('retrieved') or 'undated'})"
    if own:
        return f"; USGS's own visits to this spring: {describe(own)}" + tail
    hit = nearest(lat, lon)
    if hit is None:
        return ""
    s, m = hit["site"], hit["m"]
    county = f", {s['county']} County" if s.get("county") else ""
    head = "; no USGS field measurement at this spring" if registered_no else ""
    others = f"; {_n(hit['within'] - 1, 'other measured spring')} within {RADIUS_MI:.0f} mi" if hit["within"] > 1 else ""
    return (f"{head}; the nearest spring USGS has measured is {s['name']} (site {s['no']}{county}), {m / MI:,.1f} mi away: {describe(s)}{others}" + tail)
