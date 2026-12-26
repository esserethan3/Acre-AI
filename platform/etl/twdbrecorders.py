"""The nearest automated water-level recorder in TWDB's Water Data for Texas
network, read at render time from data/water/twdb_recorder_wells.json.gz
(build_twdb_recorder_wells.py): the well's state well number, aquifer,
operator and distance, its period and the latest daily high water level
with its approval status, the change between the first and last complete
water years, the record's shallowest and deepest days.

A recorder's reading is the depth to water in that well on that day —
never the water table under this parcel, never a yield, never a supply
and never a district finding; the clause says so each time.
"""
from __future__ import annotations

import functools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "twdb_recorder_wells.json.gz")
RADIUS_MI = 15.0
MI = 1609.344


@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    """(meta, the wells, {state well number: its place among them}, whether each has a day of readings)."""
    if not os.path.exists(PATH):
        return {}, [], {}, []
    where: dict = {}
    days: list = []

    def each(block: list) -> None:
        for w in block:
            where.setdefault(w["swn"], len(days))
            days.append(bool((w.get("series") or {}).get("days")))

    d = packedrows.load(PATH, "wells", at=("lat", "lon"), each=each)
    return d.get("meta") or {}, d.get("wells") or [], where, days


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def well(swn) -> dict | None:
    s = str(swn or "").strip()
    _meta, wells, where, _days = _load()
    return wells[where[s]] if s in where else None


def nearest(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{"well": {...}, "m": metres, "within": count within the radius} or None."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    _meta, wells, _where, days = _load()
    if not wells:
        return None
    near = [(d, i) for i, d in enumerate(pointgrid.distances_m(la, lo, wells.at["lat"], wells.at["lon"]).tolist())
            if days[i] and d < radius_mi * MI]
    if not near:
        return None
    m, i = min(near)                                  # of two as near, the first the store gives
    return {"well": wells[i], "m": m, "within": len(near)}


def _ft(v) -> str:
    return f"{float(v):,.1f} ft"


def clause(lat, lon) -> str:
    """'; TWDB's automated recorder well …' for a well within RADIUS_MI, '' otherwise."""
    hit = nearest(lat, lon)
    if hit is None:
        return ""
    w, m, n = hit["well"], hit["m"], hit["within"]
    s = w["series"]
    m_ = meta()
    aq = f"{w['aquifer']}{', ' + w['aquifer_type'].lower() if w.get('aquifer_type') and w['aquifer_type'] != 'Unknown' else ''}" if w.get("aquifer") else "aquifer not stated"
    op = f"the recorder operated by {w['entity']}" if w.get("entity") else "the recorder"
    status = "active" if w.get("status") == "Active" else "no longer collecting data"
    latest = s.get("latest") or {}
    bits = [f"hourly readings {s['from']} to {s['to']} ({s['days']:,} days; {s['readings']:,} readings, {100.0 * s['approved_readings'] / s['readings']:.0f}% of them approved by TWDB)" if s.get("readings") else f"readings {s['from']} to {s['to']}"]
    if latest:
        bits.append(f"the latest daily high water level {_ft(latest['high_ft'])} below land surface on {latest['date']} ({latest['status'].replace('raw (not yet approved)', 'raw, not yet approved')})")
    f, l = s.get("first_complete_water_year"), s.get("last_complete_water_year")
    ch = s.get("change_first_to_last_complete_water_year_ft")
    if f and l and ch is not None and f["wy"] != l["wy"]:
        direction = "deeper to water" if ch > 0 else "shallower" if ch < 0 else "unchanged"
        bits.append(f"water year {l['wy']}'s mean daily high {_ft(l['mean_high_ft'])} against water year {f['wy']}'s {_ft(f['mean_high_ft'])} — {_ft(abs(ch))} {direction} over {s['complete_water_years']} complete water years")
    sh, dp = s.get("shallowest") or {}, s.get("deepest") or {}
    if sh and dp:
        bits.append(f"the record's shallowest day {_ft(sh['ft'])} ({sh['date']}) and deepest {_ft(dp['ft'])} ({dp['date']})")
    notes = []
    if "pumping" in (w.get("footnotes") or []):
        notes.append("the site notes this well's pump may run during collection, so readings may be influenced by pumping")
    if w.get("entity") == "Edwards Aquifer Authority":
        notes.append("the Authority reports this well in feet above sea level and TWDB transcribes it to depth using an estimated land surface")
    if w.get("entity") == "U.S. Geological Survey":
        notes.append("USGS-maintained and provisional as the site says")
    more = f"; {n - 1} other recorder{'s' if n - 1 != 1 else ''} within {RADIUS_MI:.0f} mi" if n > 1 else ""
    return (f"; TWDB's automated recorder well {w['swn']} ({aq}; {op}, {status}), {m / MI:,.1f} mi away in {w.get('county') or 'an unstated'} County: " + "; ".join(bits)
            + (" (" + "; ".join(notes) + ")" if notes else "") + more
            + " — a reading at that well, never the water table under this parcel, not a yield, not a supply and not a district finding"
            + f" (Water Data for Texas, read {m_.get('retrieved') or 'undated'})")
