"""NOAA's nearest Texas tide station to the parcel, read at render time from data/water/tide_stations.json
(build_tide_stations.py): the station's relative sea level trend, NOAA's annual-chance extreme water levels there and
its high tide flooding days. It gives the water at the station, not on the parcel. Said only for a parcel in a county
NOAA's sea level rise mapping covers, within 50 km of a station. Nothing is stamped.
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
PATH = os.path.join(ROOT, "data", "water", "tide_stations.json")
RADIUS_M = 50_000.0                        # a station farther than this is another stretch of coast


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "stations": []}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def nearest(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """{"station", "m"} for the nearest station within radius_m, else None."""
    best = None
    for s in _load().get("stations") or []:
        m = pointgrid.distance_m(lat, lon, s["lat"], s["lon"])
        if m <= radius_m and (best is None or m < best["m"]):
            best = {"station": s, "m": m}
    return best


def _ft(v) -> str:
    return f"{float(v):,.2f}".rstrip("0").rstrip(".")


def _pct(p: float) -> str:
    return f"{p * 100:g}%"


def trend_text(t: dict) -> str:
    y0, y1 = (t.get("from") or "")[:4], (t.get("to") or "")[:4]
    return (f"relative sea level there rose {_ft(t['in_per_decade'])} inches a decade (± {_ft(t['error_in'])} in) over "
            f"{y0}–{y1}, the land's sinking included")


def extremes_text(x: dict) -> str:
    lv = {round(r[0], 3): r for r in x.get("levels") or []}
    ten, one = lv.get(0.1), lv.get(0.01)
    parts = []
    if ten and one:
        parts.append(f"NOAA's extreme water levels there are {_ft(ten[1])} ft above mean higher high water with a "
                     f"{_pct(ten[0])} chance in any year and {_ft(one[1])} ft with a {_pct(one[0])} chance (90% interval "
                     f"{_ft(one[2])} to {_ft(one[3])} ft)")
    h = x.get("highest")
    if h and x.get("years"):
        epoch = str(x.get("epoch") or "").replace("-", "–")
        parts.append(f"the highest of its {x['years']} annual highs, restated at the sea level of its {epoch} datum epoch "
                     f"as NOAA does, was {_ft(h['ft'])} ft, in {h['year']}")
    return ", and ".join(parts)


def flood_text(f: dict) -> str:
    n, mod, maj = f.get("minor") or 0, f.get("moderate") or 0, f.get("major") or 0
    if not (n or mod or maj):
        return f"no high tide flooding days in {f['year']}"
    out = f"{n} day{'s' if n != 1 else ''} of minor high tide flooding in {f['year']}"
    if mod or maj:
        out += f" ({mod} moderate, {maj} major)"
    return out


def clause(lat, lon) -> str:
    """'NOAA's nearest tide station, Galveston Pier 21, 12 km from the centroid (NOAA CO-OPS, read …): relative sea
    level there rose 2.61 in a decade …', or '' without the store, a position or a station within 50 km."""
    m = meta()
    if not m or lat is None or lon is None:
        return ""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return ""
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return ""
    h = nearest(lat, lon)
    if h is None:
        return ""
    s, d = h["station"], h["m"]
    far = f"{d / 1000:,.1f} km" if d >= 1000 else f"{d:,.0f} m"
    parts = [trend_text(s["trend"])]
    if s.get("extremes"):
        parts.append(extremes_text(s["extremes"]))
    if s.get("flood_days"):
        parts.append(flood_text(s["flood_days"]))
    return (f"NOAA's nearest tide station, {s['name']} ({s['id']}), {far} from the centroid (NOAA CO-OPS, read "
            f"{m.get('retrieved') or 'undated'}): " + "; ".join(p for p in parts if p)
            + " — the water at the station, in the bay or pass it stands in, not on the parcel: a trend is a past rate, "
            "not a projection, and an extreme level is still water without its waves; the sea level line and the flood "
            "zones compare the parcel's ground with the water")
