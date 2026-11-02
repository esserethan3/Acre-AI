"""Current conditions at a USGS stream gauge, read at render time from
data/water/gauge_conditions.json.gz (build_gauge_conditions.py) by the site
number the gauge line already cites: the latest daily mean discharge
against the percentiles of USGS's approved daily means for that day of
the year (USGS WaterWatch's classes; the percentiles computed by
build_usgs_doy_stats.py, round 7, step 63), the last thirty days, and the
water year so far.

A daily mean is the river's measured flow at the gauge on that day,
provisional until USGS approves it; a day-of-year percentile is a
climatology over the site's record. Not water available to any parcel,
not a right to divert, not a forecast; the clause says so.
"""
from __future__ import annotations

import functools
import gzip
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "gauge_conditions.json.gz")
MONTHS = ("", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "sites": []}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    d["_by"] = {s["no"]: s for s in d.get("sites", [])}
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def site(no) -> dict | None:
    n = str(no or "").strip()
    return _load().get("_by", {}).get(n) if n else None


def _cfs(v) -> str:
    v = float(v)
    if v == 0:
        return "no flow"
    if v >= 100:
        return f"{v:,.0f} cfs"
    return (f"{v:,.2f} cfs" if v < 1 else f"{v:,.1f} cfs").replace(".00 cfs", " cfs").replace(".0 cfs", " cfs")


def _date(d: str) -> str:
    return f"{int(d[8:10])} {MONTHS[int(d[5:7])]} {d[:4]}"


def _n(n: int, word: str) -> str:
    return f"{n:,} {word}{'s' if n != 1 else ''}"


def clause(no) -> str:
    """'; the latest daily mean at the gauge …' or '' where the store holds nothing for the site."""
    s = site(no)
    m_ = meta()
    if not s or not m_:
        return ""
    rd = m_.get("retrieved") or "undated"
    lt = s.get("latest")
    if not lt:
        before = s.get("latest_before_water_year")
        if before:
            return (f"; no daily mean published at this gauge since the water year began on {_date(m_.get('water_year_start') or '')} — its last daily value {_cfs(before['cfs'])} on {_date(before['date'])}"
                    f" (USGS daily values, read {rd})")
        return ""
    appr = "provisional" if lt.get("approval") == "P" else "approved"
    head = f"; the latest daily mean at the gauge {_cfs(lt['cfs'])} on {_date(lt['date'])} ({appr}"
    if lt.get("days_before_retrieval", 0) > 7:
        head += f", {lt['days_before_retrieval']} days before the read"
    head += ")"
    bits = []
    p = lt.get("percentiles") or {}
    if lt.get("class"):
        yrs = lt.get("years_behind_the_day")
        ref = (f"the percentiles of USGS's approved daily means for {_date(lt['date'])[:-5]} over {yrs} years" if yrs
               else "the percentiles of USGS's approved daily means for that day of the year")
        if lt.get("below_p05"):
            where = f"below the 5th percentile ({_cfs(p['p05'])})"
        elif lt.get("above_p95"):
            where = f"above the 95th percentile ({_cfs(p['p95'])})"
        else:
            lo, hi = (lt.get("between") or [None, None])[:2]
            names = {"p10": "10th", "p25": "25th", "p75": "75th", "p90": "90th"}
            if lo and hi:
                where = f"between the {names[lo]} ({_cfs(p[lo])}) and {names[hi]} ({_cfs(p[hi])}) percentiles"
            elif hi:
                where = f"below the {names[hi]} percentile ({_cfs(p[hi])})"
            elif lo:
                where = f"above the {names[lo]} percentile ({_cfs(p[lo])})"
            else:
                where = "against the day's percentiles"
        note = (" (no 10th percentile for the date: too few years stand behind it, so 'much below normal' cannot be told apart)" if lt.get("p10_unpublished")
                else " (no 90th percentile for the date: too few years stand behind it, so 'much above normal' cannot be told apart)" if lt.get("p90_unpublished") else "")
        bits.append(f"{lt['class']} for the date by USGS WaterWatch's classes{note} — {where}, the median for the date {_cfs(p['p50'])} ({ref})" if p.get("p50") is not None
                    else f"{lt['class']} for the date by USGS WaterWatch's classes{note} — {where} ({ref})")
    elif lt.get("why"):
        bits.append(f"no class for the date: {lt['why']}")
    w = s.get("window")
    if w:
        wb = f"the {w['days_with_a_value']} days to {_date(w['to'])[:-5]} averaged {_cfs(w['mean_cfs'])}"
        if w.get("typical_mean_of_daily_medians_cfs") is not None:
            wb += f" against {_cfs(w['typical_mean_of_daily_medians_cfs'])} for the same dates' medians"
        if w.get("days_compared"):
            wb += f"; {w['days_below_p10']} of {w['days_compared']} below the date's 10th percentile" + (f" and {w['days_above_p90']} above its 90th" if w.get("days_above_p90") else "")
        if w.get("zero_days"):
            wb += f"; {_n(w['zero_days'], 'day')} of no flow"
        bits.append(wb)
    wy = s.get("water_year")
    if wy:
        bits.append(f"the water year since {_date(wy['from'])} ({wy['days_with_a_value']} of {wy['days_elapsed']} days with a value) averaged {_cfs(wy['mean_cfs'])}, "
                    f"lowest {_cfs(wy['low']['cfs'])} ({_date(wy['low']['date'])}) and highest {_cfs(wy['high']['cfs'])} ({_date(wy['high']['date'])})"
                    + (f", {_n(wy['zero_days'], 'day')} of no flow" if wy.get("zero_days") else ""))
    p90_from = (s.get("percentile_series") or {}).get("p90_from")
    return (head + ": " + "; ".join(bits)
            + " — the measured flow at the gauge on those days, provisional values open to USGS's revision, a class against the site's own record and not a forecast, and not water available to this parcel"
            + f" (USGS daily values, read {rd}; day-of-year statistics computed from its approved daily means over USGS's statistics period"
            + (f", the 90th percentile {p90_from.replace('WaterServices, read', 'as WaterServices published it, read')}" if p90_from else "") + ")")
