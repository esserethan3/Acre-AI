"""A gauge's or spring's day-of-year flow statistics, looked up at render
time from data/water/flow_stats.json (build_flow_stats.py) by the USGS
site number the gauge or springs line already cites.

The percentiles of USGS's approved daily mean discharge over the site's
statistics period, computed by the method of WaterServices' statistics
service (build_usgs_doy_stats.py; round 7, step 63): what a normal year's
low and high look like, what a dry year looks like, how many days of the
year the channel is dry, and the lowest daily flow recorded there. A climatology over the record — not a
forecast, not today's flow, not a yield, not water available to any
parcel. The clause says so.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flow_stats.json")
MONTHS = ("", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "sites": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def site(no) -> dict | None:
    n = str(no or "").strip()
    return (_load().get("sites") or {}).get(n) if n else None


def _cfs(v) -> str:
    v = float(v)
    if v == 0:
        return "no flow"
    if v >= 100:
        return f"{v:,.0f} cfs"
    return f"{v:,.2f} cfs".replace(".00 cfs", " cfs") if v < 1 else f"{v:,.1f} cfs".replace(".0 cfs", " cfs")


def _when(md) -> str:
    try:
        m, d = str(md).split("-")
        return f"{MONTHS[int(m)]} {int(d)}"
    except (ValueError, IndexError):
        return "an unstated day"


def clause(no, what: str = "the gauge") -> str:
    """'; over 1899–2026 …' for a site with statistics; '' without one."""
    s = site(no)
    if not s or s.get("p50_low_cfs") is None:
        return ""
    span = f"{s['from']}–{s['to']}" if s.get("from") and s.get("to") and s["from"] != s["to"] else str(s.get("from") or "an unstated period")
    bits = [f"a normal year runs from a median of {_cfs(s['p50_low_cfs'])} around {_when(s.get('p50_low_when'))} to {_cfs(s['p50_high_cfs'])} around {_when(s.get('p50_high_when'))}"]
    if s.get("p10_median_cfs") is not None:
        bits.append(f"a dry year's typical day is {_cfs(s['p10_median_cfs'])} (the median of the day-by-day tenth percentiles)")
    z10, z50 = s.get("p10_zero_days") or 0, s.get("p50_zero_days") or 0
    if z50:
        bits.append(f"on {z50} day{'s' if z50 != 1 else ''} of the year the median itself is zero, so the channel is dry in a normal year")
    elif z10:
        bits.append(f"on {z10} day{'s' if z10 != 1 else ''} of the year the tenth percentile is zero, so a dry year can leave it dry")
    else:
        bits.append("no day of the year has a zero tenth percentile")
    if s.get("record_min_cfs") is not None:
        yr = f" ({s['record_min_year']})" if s.get("record_min_year") else ""
        bits.append(f"the lowest daily flow on record is {_cfs(s['record_min_cfs'])}{yr}")
    yt = s.get("years_typical")
    yrs = f", {yt} year{'' if yt == 1 else 's'} behind a typical day" if yt else ""
    return (f"; over {span} (USGS's statistics period){yrs}, day-of-year discharge statistics computed from USGS's approved daily flows for {what} say " + "; ".join(bits)
            + " — a climatology over the record, not a forecast, not today's flow and not water available to this parcel")
