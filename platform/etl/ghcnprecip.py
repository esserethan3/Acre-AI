"""The nearest NOAA GHCN-Daily precipitation station, read at render time from
data/water/ghcn_precip.json.gz (build_ghcn_precip.py) and rendered on the
rainfall line after the normals and the districts' own tables: the
station, its network and distance, its period, the last complete year
against the median of its complete years, its wettest and driest complete
years, the current year through its last complete month against the same
months' median, the last complete month, and what NOAA's flags say about
the record (traces, presumed zeros, values left out).

The station chosen is the nearest within the radius that still reports
(a value since CURRENT_FROM) and holds MIN_COMPLETE_YEARS complete years;
only when none does is the nearest such station with a closed record
named, and the clause says the record ended. A station's totals are
context for the county — the 24 hours ending at the station's observation
time, at the station. Never rain at this parcel, never a recharge
estimate, nothing about water under it.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "ghcn_precip.json.gz")
RADIUS_MI = 25.0
MIN_COMPLETE_YEARS = 5
CURRENT_FROM = "2024-01-01"      # a station whose last value is on or after this date still reports, for the purpose of choosing one
EARTH_M = 6_371_000.0
MI = 1609.344
MM_PER_IN = 25.4
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "stations": []}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    for s in d.get("stations", []):
        s["_lat"], s["_lon"] = math.radians(s["lat"]), math.radians(s["lon"])
        # The month and year rows are the store's record; the clause reads the derived facts only, so they are dropped here to keep the process small.
        s["series"].pop("month_rows", None)
        s["series"].pop("year_rows", None)
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def station(sid) -> dict | None:
    k = str(sid or "").strip()
    return next((s for s in _load().get("stations", []) if s["id"] == k), None) if k else None


def _haversine_m(la1, lo1, la2, lo2) -> float:
    dlat, dlon = la2 - la1, lo2 - lo1
    a = math.sin(dlat / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


def nearest(lat, lon, radius_mi: float = RADIUS_MI, min_complete_years: int = MIN_COMPLETE_YEARS, current_from: str = CURRENT_FROM) -> dict | None:
    """The nearest station within the radius that still reports and holds min_complete_years complete years, else the nearest such
    station with a closed record: {"station", "m", "current", "within", "within_current"} or None."""
    try:
        la, lo = math.radians(float(lat)), math.radians(float(lon))
    except (TypeError, ValueError):
        return None
    lim = radius_mi * MI
    best_cur, best_cur_m, best_old, best_old_m, within, within_cur = None, lim, None, lim, 0, 0
    for s in _load().get("stations", []):
        d = _haversine_m(la, lo, s["_lat"], s["_lon"])
        if d >= lim:
            continue
        within += 1
        se = s["series"]
        cur = (se.get("to") or "") >= current_from
        if cur:
            within_cur += 1
        if se.get("complete_years", 0) < min_complete_years:
            continue
        if cur and d < best_cur_m:
            best_cur, best_cur_m = s, d
        elif not cur and d < best_old_m:
            best_old, best_old_m = s, d
    if best_cur is not None:
        return {"station": best_cur, "m": best_cur_m, "current": True, "within": within, "within_current": within_cur}
    if best_old is not None:
        return {"station": best_old, "m": best_old_m, "current": False, "within": within, "within_current": within_cur}
    return None


def _in(mm) -> str:
    return f"{float(mm) / MM_PER_IN:,.2f} in"


def _ym(ym: str) -> str:
    y, m = ym.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def _n(n: int, word: str) -> str:
    return f"{n:,} {word}{'s' if n != 1 else ''}"


def clause(lat, lon) -> str:
    """'; NOAA's GHCN-Daily record at …' for a station within RADIUS_MI with enough complete years, '' otherwise."""
    hit = nearest(lat, lon)
    if hit is None:
        return ""
    s, m, n = hit["station"], hit["m"], hit["within"]
    se = s["series"]
    m_ = meta()
    net = s.get("network_name") or "a station"
    hcn = ", a Historical Climatology Network station" if s.get("hcn") else ""
    county = f" in {s['county']} County" if s.get("county") else ""
    head = (f"; NOAA's GHCN-Daily record at {s['name']} ({net}, {s['id']}{hcn}), {m / MI:,.1f} mi away{county}, {se['from']} to {se['to']} "
            f"({se['days_with_a_value']:,} days with a value)")
    if not hit["current"]:
        head += f" — a record that ended in {se['to'][:4]}; no station within {RADIUS_MI:.0f} mi holding {MIN_COMPLETE_YEARS} complete years has reported since {CURRENT_FROM[:4]}"
    bits = []
    ly, med = se.get("last_complete_year"), se.get("median_complete_year_mm")
    span = se.get("complete_year_span") or [None, None]
    if ly and med is not None:
        bits.append(f"{ly['year']} totalled {_in(ly['mm'])} against a median of {_in(med)} over {se['complete_years']} complete years ({span[0]}–{span[1]})")
    w, d = se.get("wettest_complete_year"), se.get("driest_complete_year")
    if w and d:
        bits.append(f"the wettest complete year {w['year']} ({_in(w['mm'])}) and the driest {d['year']} ({_in(d['mm'])})")
    ytd = se.get("year_to_date")
    if ytd and ytd.get("median_same_months_mm") is not None and (not ly or ytd["year"] > ly["year"]):
        first_last = "January" if ytd["months"] == 1 else f"January–{MONTHS[ytd['months'] - 1]}"
        bits.append(f"{ytd['year']} through {MONTHS[ytd['months'] - 1]} {_in(ytd['mm'])} against a median of {_in(ytd['median_same_months_mm'])} for {first_last} over {ytd['years_compared']} years")
    lm = se.get("last_complete_month")
    if lm:
        bits.append(f"the last complete month {_ym(lm['ym'])} {_in(lm['mm'])}" + (f" (most in a day {_in(lm['max_day_mm'])} on {lm['max_day']})" if lm.get("max_day_mm") else ""))
    mx = se.get("max_day")
    if mx:
        bits.append(f"the most in one day on record {_in(mx['mm'])} ({mx['date']})")
    flags = []
    if se.get("trace_days"):
        flags.append(f"{_n(se['trace_days'], 'day')} a trace (counted as zero)")
    if se.get("presumed_zero_days"):
        flags.append(f"{_n(se['presumed_zero_days'], 'day')} NOAA marks 'missing, presumed zero'")
    if se.get("quality_flagged_left_out"):
        flags.append(f"{_n(se['quality_flagged_left_out'], 'value')} that failed NOAA's checks left out")
    if flags:
        bits.append("NOAA's flags: " + "; ".join(flags))
    obs = ""
    if s["network"] == "USC":
        ot = s.get("csv", {}).get("obstimes") or {}
        if ot:
            top = max(ot.items(), key=lambda kv: kv[1])[0]
            obs = f" — a cooperative observer's day ends at the observation time, {top[:2]}:{top[2:]} at this station"
    more = f"; {_n(n - 1, 'other station')} within {RADIUS_MI:.0f} mi" if n > 1 else ""
    return (head + ": " + "; ".join(bits) + obs + more
            + " — a station's observed totals as context for the county, not rain at this parcel, not a recharge estimate and nothing about water under it"
            + f" (NCEI GHCN-Daily, read {m_.get('retrieved') or 'undated'})")
