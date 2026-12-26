"""The nearest NOAA GHCN-Daily precipitation station, read at render time from
data/water/ghcn_precip.json.gz (build_ghcn_precip.py) and rendered on the
rainfall line after the normals and the districts' own tables: the
station, its network and distance, its period, the last complete year
against the median of its complete years, its wettest and driest complete
years, the current year through its last complete month against the same
months' median, the last complete month, and what NOAA's flags say about
the record (traces, presumed zeros, values left out).

The station chosen is, in order: the nearest National Weather Service
station (cooperative or first-order) within the radius that still reports
(a value since CURRENT_FROM) and holds MIN_COMPLETE_YEARS complete years;
else the nearest CoCoRaHS volunteer gauge that does; else the nearest NWS
station with a closed record, then the nearest closed volunteer record —
and the clause says when a record ended. A station's totals are
context for the county — the 24 hours ending at the station's observation
time, at the station. Never rain at this parcel, never a recharge
estimate, nothing about water under it.
"""
from __future__ import annotations

import functools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "ghcn_precip.json.gz")
RADIUS_MI = 25.0
MIN_COMPLETE_YEARS = 5
CURRENT_FROM = "2024-01-01"      # a station whose last value is on or after this date still reports, for the purpose of choosing one
NWS = ("USC", "USW")
VOLUNTEER = ("US1",)
MI = 1609.344
MM_PER_IN = 25.4
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "stations": []}
    facts: list = []
    d = packedrows.load(PATH, "stations", at=("lat", "lon"), each=lambda block: facts.extend(
        (s["id"], s["network"], s["series"].get("to") or "", s["series"].get("complete_years", 0)) for s in block))
    d["facts"] = facts
    return d


def _station(i: int) -> dict:
    """A station by its place in the store. The month and year rows live in ghcn_precip_rows.json.gz (the record behind
    the facts); this file carries the facts only."""
    s = _load()["stations"][i]
    return dict(s, series={k: v for k, v in s["series"].items() if k not in ("month_rows", "year_rows")})


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def station(sid) -> dict | None:
    k = str(sid or "").strip()
    return next((_station(i) for i, f in enumerate(_load().get("facts", [])) if f[0] == k), None) if k else None


def nearest(lat, lon, radius_mi: float = RADIUS_MI, min_complete_years: int = MIN_COMPLETE_YEARS, current_from: str = CURRENT_FROM) -> dict | None:
    """The nearest station within the radius holding min_complete_years complete years, by tier — a still-reporting NWS station,
    a still-reporting volunteer gauge, a closed NWS record, a closed volunteer record: {"station", "m", "current", "tier",
    "within" (every station in the radius), "within_current", "within_nws", "within_volunteer"} or None."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    lim = radius_mi * MI
    best: list = [[None, lim] for _ in range(4)]           # tier 0 NWS current, 1 volunteer current, 2 NWS closed, 3 volunteer closed
    within = within_cur = within_nws = within_vol = 0
    held = _load()
    at = held["stations"].at if held.get("stations") else {"lat": [], "lon": []}
    for i, d in enumerate(pointgrid.distances_m(la, lo, at["lat"], at["lon"]).tolist()):
        if not d < lim:
            continue
        _id, network, to, complete = held["facts"][i]
        within += 1
        vol = network in VOLUNTEER
        within_vol += vol
        within_nws += not vol
        cur = to >= current_from
        within_cur += cur
        if complete < min_complete_years:
            continue
        t = (0 if cur else 2) + (1 if vol else 0)
        if d < best[t][1]:
            best[t] = [i, d]
    for t, (i, d) in enumerate(best):
        if i is not None:
            return {"station": _station(i), "m": d, "current": t < 2, "tier": t, "within": within,
                    "within_current": within_cur, "within_nws": within_nws, "within_volunteer": within_vol}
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
    elif s["network"] in VOLUNTEER:
        head += f" — a volunteer's gauge, read because no National Weather Service station within {RADIUS_MI:.0f} mi holding {MIN_COMPLETE_YEARS} complete years has reported since {CURRENT_FROM[:4]}"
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
    others = []
    n_nws = hit["within_nws"] - (0 if s["network"] in VOLUNTEER else 1)
    n_vol = hit["within_volunteer"] - (1 if s["network"] in VOLUNTEER else 0)
    if n_nws:
        others.append(_n(n_nws, "other NWS station") if s["network"] not in VOLUNTEER else _n(n_nws, "NWS station"))
    if n_vol:
        others.append(_n(n_vol, "other CoCoRaHS volunteer gauge") if s["network"] in VOLUNTEER else _n(n_vol, "CoCoRaHS volunteer gauge"))
    more = f"; {' and '.join(others)} within {RADIUS_MI:.0f} mi" if others else ""
    return (head + ": " + "; ".join(bits) + obs + more
            + " — a station's observed totals as context for the county, not rain at this parcel, not a recharge estimate and nothing about water under it"
            + f" (NCEI GHCN-Daily, read {m_.get('retrieved') or 'undated'})")
