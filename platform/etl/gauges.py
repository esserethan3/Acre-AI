"""The nearest active USGS stream gauge to a parcel, looked up at render
time from data/water/gauges.json (build_gauges.py), with the gauge's own
flow record: the median, lowest and highest annual mean discharge over its
complete water years.

Why render time. 804 points against a centroid is a millisecond of
arithmetic; stamping "nearest gauge" on twelve million parcels would cost a
rewrite of every county file for a fact the site page can compute when
asked. The gauge is context about the river that runs past it — never the
parcel's water, and the line says so.
"""
from __future__ import annotations

import functools
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "gauges.json")
RADIUS_M = 40_000.0        # the farthest gauge worth naming; beyond it the line says none
EARTH_M = 6_371_008.8


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "gauges": []}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    for g in d.get("gauges", []):
        g["_lat"], g["_lon"] = math.radians(g["lat"]), math.radians(g["lon"])
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _haversine_m(lat1, lon1, lat2, lon2) -> float:
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def nearest(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"gauge": {...}, "m": metres} for the nearest gauge within the radius, else None;
    the gauge dict is the file's entry (no, name, lat, lon, huc, flow?)."""
    try:
        la, lo = math.radians(float(lat)), math.radians(float(lon))
    except (TypeError, ValueError):
        return None
    best, best_m = None, radius_m
    for g in _load().get("gauges", []):
        # a cheap box first: a degree of latitude is ~111 km, so anything a
        # radius away in latitude alone is out before the trigonometry
        if abs(g["_lat"] - la) * EARTH_M > best_m:
            continue
        d = _haversine_m(la, lo, g["_lat"], g["_lon"])
        if d < best_m:
            best, best_m = g, d
    if best is None:
        return None
    return {"gauge": {k: v for k, v in best.items() if not k.startswith("_")}, "m": round(best_m, 1)}


# ---- the trend clause -----------------------------------------------------
# The record above says what the river HAS carried. This says whether that is
# changing, and the two failure modes it guards are both about overclaiming.
#
# DIRECTION IS NOT THE SAME QUESTION AS MAGNITUDE. Sen's slope says how fast;
# the Mann-Kendall test says whether a monotonic direction is detectable at all.
# A gauge can have a steep slope and no detectable direction, which means its
# record is noisy, not that its river is falling. Only a gauge whose q-value
# clears the false-discovery rate is called detectable — and it is the q, not
# the p: 345 gauges tested at p<0.05 would hand back about 17 "trending" rivers
# out of pure noise.
#
# A GAUGE IS NOT NECESSARILY A RIVER. USGS publishes no regulation flag, so a
# gauge below a reservoir looks exactly like a free-flowing one here, and its
# trend is a change in how the reservoir is operated. Where the site's NAME
# names a canal, ditch or diversion the clause says outright that the figure is
# an operating decision. Where it does not, the clause still says regulation is
# not distinguished, because it is not.

def trend_clause(g: dict | None) -> str:
    """The flow trend at one gauge, or '' where it was never fitted."""
    fl = (g or {}).get("flow") or {}
    t = fl.get("trend")
    if not t:
        return ""
    m = meta()
    w = m.get("trend_window") or [None, None]
    falling = t["sen_cfs_yr"] < 0
    mag = f"{abs(t['sen_cfs_yr']):,.2f} cfs/yr"
    if t.get("pct_of_median_yr") is not None:
        mag += f", {abs(t['pct_of_median_yr']):.1f}% of the gauge's own median a year"
    elif t.get("pct_withheld_small_flow"):
        mag += (f" (no percentage: the median here is {t['window_median_cfs']:,.1f} cfs, too near zero for a "
                f"share of it to mean anything)")
    if t.get("detectable"):
        head = (f"; the record is {'falling' if falling else 'rising'} — Sen's slope {mag} over "
                f"{t['years']} complete water years in {t['from']}–{t['to']}, and Mann-Kendall makes the "
                f"direction detectable (q={t['q']:.3f}) after correcting across all "
                f"{m.get('trend_gauges_fitted', 0)} gauges tested together")
    else:
        head = (f"; no detectable direction in {t['years']} complete water years over {t['from']}–{t['to']} "
                f"(Sen's slope would be {mag} {'down' if falling else 'up'}, but Mann-Kendall does not clear "
                f"the false-discovery rate at q={t['q']:.2f}) — an unchanged record is not the same as a "
                f"steady river, only an absence of a direction this test can see")
    if (g or {}).get("name_names_a_conveyance"):
        head += ("; THIS SITE'S NAME NAMES A CANAL, DITCH OR DIVERSION — what runs through a conveyance is an "
                 "operator's decision, not a basin's hydrology")
    else:
        head += ("; regulation is not distinguished here, so a gauge below a reservoir shows how the reservoir "
                 "is run rather than what the basin yields")
    head += (". The trend is in the annual mean of daily means; a river can lose mean flow and hold its base "
             "flow, or the reverse, and the low-flow statistics beside this answer that separately")
    if w[0]:
        head += f" (USGS annual statistics, window {w[0]}–{w[1]})"
    return head
