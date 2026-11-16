"""The Edwards Aquifer Authority's own monitoring well nearest a point and
its daily-high water-elevation record, from data/water/eaa_wells.json
(build_eaa_wells.py), read at render time on the USGS groundwater line.

The Authority reads 69 wells (2026-11-16) across Bexar, Comal, Uvalde, Medina, Hays and
Atascosa and publishes each well's daily high water elevation on its own
portal, back to 1932 at J-17. Within 10 miles of a parcel the line names the
nearest such well, its record, its latest day and status, the record's own
extremes, the change in the yearly median over the last ten full years (a full
year holds 300 days or more and ended before the store was read) and,
for the two index wells the Authority's rules name (J-17 for the San Antonio
Pool, J-27 for the Uvalde Pool), the critical-period stage levels the
Authority declares stages below.

WHAT IT IS NOT. A daily high is the Authority's reading at that well on that
day, provisional unless its status says approved; an imputed day is the
Authority's fill. None of it is the water table under this parcel, a yield,
a permit or a supply — the Authority's permitted pool is closed, and a stage
follows 10-day averages and springflow, never one day's reading.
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
PATH = os.path.join(ROOT, "data", "water", "eaa_wells.json")
RADIUS_KM = 16.0934  # 10 miles
FULL_YEAR_DAYS = 300


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _km(lat1, lon1, lat2, lon2) -> float:
    return pointgrid.distance_m(lat1, lon1, lat2, lon2) / 1000.0   # along the GRS80 ellipsoid (round 7, step 62)


def _coords(lat, lon):
    if lat is None or lon is None:
        return None
    try:
        return float(lat), float(lon)
    except (TypeError, ValueError):
        return None


def within(lat, lon, radius_km: float = RADIUS_KM) -> list[tuple[float, dict]]:
    """[(km, well), ...] nearest first, for the Authority's wells with a daily-high record within the radius."""
    c = _coords(lat, lon)
    d = _load()
    if not c or not d:
        return []
    y, x = c
    out = []
    for w in d.get("wells") or []:
        if not w.get("years") or w.get("lat") is None or w.get("lon") is None:
            continue
        if abs(w["lat"] - y) > radius_km / 100.0 or abs(w["lon"] - x) > radius_km / 100.0:
            continue
        km = _km(y, x, w["lat"], w["lon"])
        if km <= radius_km:
            out.append((km, w))
    out.sort(key=lambda t: (t[0], t[1]["site"]))
    return out


def nearest(lat, lon):
    hits = within(lat, lon)
    return hits[0] if hits else None


def _read_year() -> int | None:
    r = str(meta().get("retrieved") or "")[:4]
    return int(r) if r.isdigit() else None


def ten_year_change(w: dict, read_year: int | None = None):
    """(earlier year row, latest full year row) — the latest full year against the full year ten before it (or the
    earliest full year). A full year holds 300 days or more and ended before the record was read: the year the store
    was read in (read_year, else the store's own) is never full, however many days it holds. Until 2026-11-16 a year
    in progress counted once it passed 300 days, and J-17's 2026, 318 days to 11-14, was set against 2016."""
    if read_year is None:
        read_year = _read_year()
    full = [y for y in w.get("years") or [] if (y.get("days") or 0) >= FULL_YEAR_DAYS
            and (read_year is None or y["year"] < read_year)]
    if len(full) < 2:
        return None
    last = full[-1]
    before = [y for y in full if y["year"] <= last["year"] - 10]
    first = before[-1] if before else full[0]
    if first["year"] == last["year"]:
        return None
    return first, last


def _stages(w: dict) -> str:
    cp = w.get("critical_period") or {}
    st = [s for s in cp.get("stages") or [] if s.get("index_well_below_ft_msl") is not None]
    if not st:
        return ""
    levels = ", ".join(f"{s['index_well_below_ft_msl']:,.0f} ({s['stage']}, {s.get('withdrawal_reduction') or 'cut not stated'})" for s in st[:-1])
    lastst = st[-1]
    levels += f" and {lastst['index_well_below_ft_msl']:,.0f} ft ({lastst['stage']}, {lastst.get('withdrawal_reduction') or 'cut not stated'})"
    latest = (w.get("daily_high_record") or {}).get("latest") or {}
    where = ""
    if latest.get("ft_msl") is not None:
        below = [s for s in st if latest["ft_msl"] < s["index_well_below_ft_msl"]]
        where = (f"; the latest daily high sits below the Stage {below[-1]['stage']} level" if below
                 else f"; the latest daily high sits above the Stage {st[0]['stage']} level")
    return (f"; as the {cp.get('pool', 'pool')}'s index well ({cp.get('index_well')}) the Authority declares critical-period stages when its 10-day average falls below "
            f"{levels}{where} — a stage follows 10-day averages and springflow, never one day's reading")


def clause(lat, lon) -> str:
    hits = within(lat, lon)
    if not hits:
        return ""
    km, w = hits[0]
    m = meta()
    rec = w.get("daily_high_record") or {}
    latest = rec.get("latest") or {}
    mi = km * 0.621371
    ident = w["site"] + (f" ({w['name']})" if w.get("name") else "")
    facts = []
    if w.get("state_well_number"):
        facts.append(f"state well {w['state_well_number']}")
    if w.get("county"):
        facts.append(f"{w['county']} County")
    if w.get("aquifer_zone") and w["aquifer_zone"] != "None":
        facts.append(w["aquifer_zone"].lower())
    if w.get("well_depth_ft"):
        facts.append(f"{w['well_depth_ft']:,.0f} ft deep")
    out = (f"; the Edwards Aquifer Authority's own monitoring well {ident}{' — ' + ', '.join(facts) if facts else ''} — {mi:.1f} mi away, "
           f"has a daily high water elevation on {rec.get('days_read', 0):,} days {rec.get('first')} to {rec.get('last')}")
    if latest.get("ft_msl") is not None:
        out += (f": latest {latest['ft_msl']:,.1f} ft above sea level"
                + (f" ({latest['depth_ft']:,.1f} ft below land surface)" if latest.get("depth_ft") is not None else "")
                + f" on {latest.get('date')}, {latest.get('status') or 'status not stated'}")
    lo, hi = rec.get("lowest") or {}, rec.get("highest") or {}
    if lo.get("ft_msl") is not None and hi.get("ft_msl") is not None:
        out += f"; the record's lowest {lo['ft_msl']:,.1f} ft ({lo.get('date')}) and highest {hi['ft_msl']:,.1f} ft ({hi.get('date')})"
    ch = ten_year_change(w)
    if ch:
        a, b = ch
        diff = b["median_ft_msl"] - a["median_ft_msl"]
        out += (f"; the yearly median of daily highs {a['year']} → {b['year']}: {a['median_ft_msl']:,.1f} → {b['median_ft_msl']:,.1f} ft, "
                f"{'higher' if diff > 0.5 else 'lower' if diff < -0.5 else 'level'}{' by ' + format(abs(diff), ',.1f') + ' ft' if abs(diff) > 0.5 else ''}")
    out += _stages(w)
    n = len(hits)
    if n > 1:
        out += f"; {n - 1} other Authority well{'s' if n - 1 != 1 else ''} with a daily-high record within 10 mi"
    out += (f" (the Authority's own data portal, read {m.get('retrieved') or 'undated'}). "
            "A daily high is the Authority's reading at that well on that day, provisional unless approved — not the water table under this parcel, "
            "not a yield, not a permit and not a supply; the Authority's permitted pool is closed and a level at its well says nothing about what a tract may obtain")
    return out
