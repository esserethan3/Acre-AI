"""Current conditions at every Texas stream gauge the gauge line names: the
latest daily mean discharge set against USGS's own percentiles for that
day of the year, the last thirty days, and the water year so far.

Three USGS routes, all public and keyless:
  * the Water Data OGC API's `daily` collection (v1) — every daily mean
    discharge (parameter 00060, statistic 00003) at a Texas site since the
    water year began (WY_START), ten thousand features a page by the API's
    next links;
  * its `latest-daily` collection — the newest daily value per series, read
    as a check (the newest day pulled for a site must be the day it names);
  * the day-of-year percentiles (p05 … p95 and the mean, with the years
    behind each day) from data/water/usgs_doy_stats.json.gz, which
    build_usgs_doy_stats.py computes from the same collection's APPROVED
    daily means over each site's statistics period, as the retiring
    WaterServices statistics service computed them (round 7, step 63).

Until round 7 the tables came from that service itself, the one
WaterServices call left (round 6, step 52). USGS retires it in the first
quarter of 2027, and its replacement, the Water Data Statistics API,
computes over a site's whole approved record, where the service uses USGS's
statistics period: the years after a dam closed, at about one gauge in six.
So the statistics are computed here by the service's own method (Weibull
ranks over the approved daily means from the period's first water year),
checked against its tables before the switch; meta.percentiles_read says
when they were computed.

    python3 platform/bulk/build_gauge_conditions.py [--no-download] [--out PATH] [--rows-out PATH]

→ data/water/gauge_conditions.json.gz (facts the gauge line reads: per site
the latest day with its value, approval and the percentiles for that date,
USGS WaterWatch's class for it, the last thirty days and the water year to
date summarised) and gauge_conditions_rows.json.gz (the record behind them:
each site's 366-day percentile table and its daily values since WY_START).
Raw pages are cached under data/water/raw/gauge_conditions/
(git-ignored, re-fetchable).

A daily mean at a gauge is the river's measured flow at that point on that
day, provisional until USGS approves it. A day-of-year percentile is a
climatology over the site's record. Neither is water available to any
parcel, a right to divert, or a forecast; the gauge line says so.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import gzip
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usgs_waterdata as uw  # noqa: E402  (platform/bulk)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "gauge_conditions.json.gz")
ROWS_OUT = os.path.join(ROOT, "data", "water", "gauge_conditions_rows.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "gauge_conditions")
GAUGES = os.path.join(ROOT, "data", "water", "gauges.json")
FLOW_STATS = os.path.join(ROOT, "data", "water", "flow_stats.json")
DOY = os.path.join(ROOT, "data", "water", "usgs_doy_stats.json.gz")   # round 7, step 63: the tables, computed
# Round 8, step 74: WaterServices' own 90th, as read, at the sites where the computed one does not match it on every day
# (platform/qa/usgs_p90_compare.py --keep): used there in place of the computed 90th, and named in the store
KEPT_P90 = os.path.join(ROOT, "data", "water", "usgs_waterservices_p90.json")
API = uw.OGC
# The current water year's first day: the latest 1 October, worked out from the build date. It was written down by hand,
# and a rebuild on 2026-10-29 still read the water year from 1 October 2025, a year and four weeks long.
_BUILT = dt.date.today()
WY_START = f"{_BUILT.year if _BUILT.month >= 10 else _BUILT.year - 1}-10-01"
PARAM, STAT_MEAN = "00060", "00003"
# WaterWatch's four bounds and the 5th and 95th. The 90th since round 8, step 74: WaterServices fills its own only when
# asked for every statistic, which is why round 7 read it as blank; the computed 90th matches it at 543 of 545 sites
PCTS = ("p05", "p10", "p25", "p50", "p75", "p90", "p95")
WINDOW_DAYS = 30
VERSION = "gauge-conditions-2"
# USGS WaterWatch's five classes of a day's flow against the day-of-year percentiles, in its words; the 5th and 95th are named where passed
CLASSES = (("much below normal", None, 10), ("below normal", 10, 25), ("normal", 25, 75), ("above normal", 75, 90), ("much above normal", 90, None))
CLASSES_SOURCE = ("USGS WaterWatch: below the 10th percentile much below normal, 10th to under the 25th below normal, 25th to 75th normal, "
                  "above the 75th to the 90th above normal, above the 90th much above normal (the 90th split made since round 8, step 74)")


def daily_url(wy_start: str = WY_START) -> str:
    return f"{API}/daily/items?state_code=48&parameter_code={PARAM}&statistic_id={STAT_MEAN}&datetime={wy_start}T00:00:00Z/..&f=json&limit=10000"


LATEST_URL = f"{API}/latest-daily/items?state_code=48&parameter_code={PARAM}&f=json&limit=10000"


def _page(body: bytes) -> bytes:
    if b"Error report" in body[:600]:
        raise ValueError("service error page")          # retried, as a short body is
    return body


def _get(url: str) -> bytes:
    """A body, whole, under usgs_waterdata's rules: a reset, a timeout, a server error or a service error page tried again
    three more times; a 403 or 407 refused at once."""
    return uw.get_bytes(url, check=_page)


def _wgz(path: str, body: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path + ".part", "wb", compresslevel=9) as fh:
        fh.write(body)
    os.replace(path + ".part", path)


def _rgz(path: str) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def gauge_sites() -> list[dict]:
    with open(GAUGES, encoding="utf-8") as fh:
        return sorted((g for g in json.load(fh)["gauges"] if g.get("flow")), key=lambda g: g["no"])


def fetch(sites: list[str], log=print) -> dict:
    for p in glob.glob(os.path.join(RAW, "daily_page_*.json.gz")):
        os.remove(p)
    url, n = daily_url(), 0
    while url:
        n += 1
        body = _get(url)
        d = json.loads(body)
        _wgz(os.path.join(RAW, f"daily_page_{n:04d}.json.gz"), body)
        url = next((ln["href"] for ln in d.get("links") or [] if ln.get("rel") == "next"), None)
        log(f"daily page {n}: {d.get('numberReturned')} features; next={'yes' if url else 'no'}")
    _wgz(os.path.join(RAW, "latest_daily.json.gz"), _get(LATEST_URL))
    for p in glob.glob(os.path.join(RAW, "stats_*.rdb")):     # the old service's tables, no longer read (round 7, step 63)
        os.remove(p)
    manifest = {"retrieved": dt.date.today().isoformat(), "daily_pages": n, "wy_start": WY_START, "stat_sites": len(sites), "daily_url": daily_url(), "latest_url": LATEST_URL,
                "statistics": "computed", "statistics_store": os.path.relpath(DOY, ROOT)}
    with open(os.path.join(RAW, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def classify(value: float, day: dict) -> dict:
    """USGS WaterWatch's class for a day's value against that day's percentiles: the class, the percentile bounds it sits
    between, and — where the day's own percentiles are missing — nothing."""
    p = {k: day.get(k) for k in PCTS}
    p10, p25, p75 = p["p10"], p["p25"], p["p75"]
    if p25 is None or p75 is None:
        return {"class": None, "why": "the day's 25th and 75th percentiles are not both published"}
    out: dict = {}
    if value < p25:
        if p10 is None:
            cls, lo, hi = "below normal", None, "p25"
            out["p10_unpublished"] = True                  # no 10th percentile for this day (fewer than 9 years behind it), so 'much below normal' cannot be told from 'below normal'
        elif value < p10:
            cls, lo, hi = "much below normal", None, "p10"
        else:
            cls, lo, hi = "below normal", "p10", "p25"
    elif value <= p75:
        cls, lo, hi = "normal", "p25", "p75"
    elif p["p90"] is None:
        cls, lo, hi = "above normal", "p75", None
        out["p90_unpublished"] = True                      # no 90th for this day (fewer than 9 years behind it), so 'much above normal' cannot be told from 'above normal'
    elif value > p["p90"]:
        cls, lo, hi = "much above normal", "p90", None
    else:
        cls, lo, hi = "above normal", "p75", "p90"
    out.update({"class": cls, "between": [lo, hi]})
    p05, p95 = p["p05"], p["p95"]
    if p05 is not None and value < p05:
        out["below_p05"] = True
    if p95 is not None and value > p95:
        out["above_p95"] = True
    return out


def fold_daily(features: list[dict]) -> dict[str, dict]:
    """{site_no: {"series_kept", "series_at_site", "dates", "cfs", "approval", "qualifier"}} — one daily-mean series per site (the one with most days,
    then the latest), sorted by date, a repeated date within a series counted once."""
    by: dict[str, dict[str, dict]] = {}
    for f in features:
        p = f["properties"]
        if p.get("parameter_code") != PARAM or p.get("statistic_id") != STAT_MEAN:
            continue
        if p.get("unit_of_measure") != "ft^3/s":
            raise ValueError(f"{p.get('monitoring_location_id')}: daily value in {p.get('unit_of_measure')}")
        no = p["monitoring_location_id"].split("-", 1)[1]
        by.setdefault(no, {}).setdefault(p["time_series_id"], {})[p["time"]] = p
    out = {}
    for no, series in by.items():
        ts = max(series, key=lambda k: (len(series[k]), max(series[k])))
        days = sorted(series[ts])
        rows = [series[ts][d] for d in days]
        out[no] = {"series_kept": ts, "series_at_site": len(series), "dates": days, "cfs": [_f(r["value"]) for r in rows],
                   "approval": ["A" if r.get("approval_status") == "Approved" else "P" for r in rows], "qualifier": [r.get("qualifier") for r in rows]}
    return out


def summarise(no: str, daily: dict | None, table: dict | None, as_of: str, wy_start: str = WY_START) -> dict:
    """The facts for one site: the latest day against its date's percentiles, the last WINDOW_DAYS days, the water year to date
    (from wy_start, the build's own water year unless a caller names another)."""
    facts: dict = {"latest": None, "window": None, "water_year": None}
    if not daily or not daily["dates"]:
        return facts
    vals = [(d, v, a) for d, v, a in zip(daily["dates"], daily["cfs"], daily["approval"]) if v is not None]
    if not vals:
        return facts
    ld, lv, la = vals[-1]
    day = (table or {}).get(ld[5:]) or {}
    facts["latest"] = {"date": ld, "cfs": lv, "approval": la, "days_before_retrieval": (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(ld)).days,
                       "percentiles": {k: day.get(k) for k in PCTS} if day else None, "years_behind_the_day": day.get("years") if day else None, **classify(lv, day)} if day else \
                      {"date": ld, "cfs": lv, "approval": la, "days_before_retrieval": (dt.date.fromisoformat(as_of) - dt.date.fromisoformat(ld)).days, "percentiles": None, "class": None, "why": "no day-of-year percentiles for this site"}
    start = (dt.date.fromisoformat(ld) - dt.timedelta(days=WINDOW_DAYS - 1)).isoformat()
    win = [(d, v, a) for d, v, a in vals if d >= start]
    if win:
        typical = [(table or {}).get(d[5:], {}).get("p50") for d, _, _ in win]
        p10s = [(table or {}).get(d[5:], {}).get("p10") for d, _, _ in win]
        p90s = [(table or {}).get(d[5:], {}).get("p90") for d, _, _ in win]
        lo = min(win, key=lambda t: (t[1], t[0]))
        hi = max(win, key=lambda t: (t[1], t[0]))
        facts["window"] = {"from": start, "to": ld, "days_with_a_value": len(win), "mean_cfs": round(statistics.fmean(v for _, v, _ in win), 3),
                           "typical_mean_of_daily_medians_cfs": round(statistics.fmean(t for t in typical if t is not None), 3) if any(t is not None for t in typical) else None,
                           "days_below_p10": sum(1 for (d, v, a), p in zip(win, p10s) if p is not None and v < p), "days_above_p90": sum(1 for (d, v, a), p in zip(win, p90s) if p is not None and v > p),
                           "days_compared": sum(1 for p in p10s if p is not None), "zero_days": sum(1 for _, v, _ in win if v == 0),
                           "low": {"cfs": lo[1], "date": lo[0]}, "high": {"cfs": hi[1], "date": hi[0]}, "provisional_days": sum(1 for _, _, a in win if a == "P")}
    wy = [(d, v, a) for d, v, a in vals if d >= wy_start]
    if wy:
        facts["water_year"] = {"from": wy_start, "to": ld, "days_with_a_value": len(wy), "days_elapsed": (dt.date.fromisoformat(ld) - dt.date.fromisoformat(wy_start)).days + 1,
                               "mean_cfs": round(statistics.fmean(v for _, v, _ in wy), 3), "zero_days": sum(1 for _, v, _ in wy if v == 0),
                               "low": {"cfs": min(v for _, v, _ in wy), "date": min(wy, key=lambda t: (t[1], t[0]))[0]}, "high": {"cfs": max(v for _, v, _ in wy), "date": max(wy, key=lambda t: (t[1], t[0]))[0]}}
    return facts


def doy_tables(site_nos: list[str], path: str = DOY, kept_path: str = KEPT_P90) -> tuple[dict, dict, str]:
    """({site: {"MM-DD": {"p05" … "p95", "mean", "years"}}}, {site: series facts}, the date they were computed) from
    usgs_doy_stats.json.gz (round 7, step 63): the day-of-year statistics of USGS's approved daily means over each
    site's statistics period, by the method of WaterServices' statistics service. Without that store the build fails,
    and the stores on disk are kept. At a site usgs_waterservices_p90.json holds, the 90th is WaterServices' own, as
    read, and the site's series facts say so (round 8, step 74)."""
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    kept, kept_read = {}, None
    if kept_path and os.path.exists(kept_path):
        with open(kept_path, encoding="utf-8") as fh:
            k = json.load(fh)
        kept, kept_read = k.get("sites") or {}, (k.get("meta") or {}).get("read")
    F = d["meta"]["fields"]
    tables, metas = {}, {}
    for no in site_nos:
        s = d["sites"].get(no)
        if not s:
            continue
        rows = {md: dict(zip(F, v)) for md, v in s["days"].items()}
        tables[no] = {md: {**{p: r.get(p) for p in PCTS}, "mean": r.get("mean"), "years": r.get("years")} for md, r in rows.items()}
        metas[no] = {"series_at_site": s.get("series_at_site", 1), "series_kept": s.get("series"),
                     "begin": min(r["begin_wy"] for r in rows.values()), "end": max(r["end_wy"] for r in rows.values()),
                     "approved_through": s.get("approved_through")}
        if no in kept:
            ws = kept[no].get("p90") or {}
            for md, day in tables[no].items():
                day["p90"] = ws.get(md)
            metas[no]["p90_from"] = f"WaterServices, read {kept_read}"
    return tables, metas, d["meta"]["built"]


def build(download: bool = True, log=print, rows_path: str = ROWS_OUT) -> tuple[dict, dict]:
    gs = gauge_sites()
    site_nos = [g["no"] for g in gs]
    if download:
        fetch(site_nos, log=log)
    with open(os.path.join(RAW, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    feats: list[dict] = []
    for p in sorted(glob.glob(os.path.join(RAW, "daily_page_*.json.gz"))):
        feats.extend(_rgz(p).get("features") or [])
    daily = fold_daily(feats)
    latest = {}
    for f in _rgz(os.path.join(RAW, "latest_daily.json.gz")).get("features") or []:
        p = f["properties"]
        if p.get("parameter_code") == PARAM and p.get("statistic_id") == STAT_MEAN:
            no = p["monitoring_location_id"].split("-", 1)[1]
            if no not in latest or p["time"] > latest[no]["time"]:
                latest[no] = p
    flow_stats = {}
    if os.path.exists(FLOW_STATS):
        with open(FLOW_STATS, encoding="utf-8") as fh:
            flow_stats = json.load(fh).get("sites") or {}
    tables, table_meta, percentiles_read = doy_tables(site_nos)
    as_of = manifest["retrieved"]
    sites, rows = [], []
    checks = {"latest_collection_agrees": 0, "latest_collection_later_than_pull": 0, "latest_collection_absent": 0, "no_daily_value_this_water_year": 0, "no_percentile_table": 0,
              "percentile_series_matches_flow_stats": 0, "percentile_series_differs_from_flow_stats": 0}
    for g in gs:
        no = g["no"]
        d = daily.get(no)
        t = tables.get(no)
        facts = summarise(no, d, t, as_of)
        lp = latest.get(no)
        if d and lp:
            if lp["time"] == d["dates"][-1]:
                checks["latest_collection_agrees"] += 1
            elif lp["time"] > d["dates"][-1]:
                checks["latest_collection_later_than_pull"] += 1
                facts["latest_check"] = {"latest_collection": {"time": lp["time"], "value": lp["value"]}, "newest_pulled": d["dates"][-1]}
        elif not lp:
            checks["latest_collection_absent"] += 1
        if not d:
            checks["no_daily_value_this_water_year"] += 1
            if lp:
                facts["latest_before_water_year"] = {"date": lp["time"], "cfs": _f(lp["value"]), "approval": "A" if lp.get("approval_status") == "Approved" else "P"}
        if not t:
            checks["no_percentile_table"] += 1
        else:
            fs_ts = (flow_stats.get(no) or {}).get("series_kept")
            if fs_ts and fs_ts == table_meta[no]["series_kept"]:
                checks["percentile_series_matches_flow_stats"] += 1
            elif fs_ts:
                checks["percentile_series_differs_from_flow_stats"] += 1
        sites.append({"no": no, "name": g.get("name"), "lat": g.get("lat"), "lon": g.get("lon"), "huc": g.get("huc"),
                      "daily_series": {k: d[k] for k in ("series_kept", "series_at_site")} if d else None, "percentile_series": table_meta.get(no), **facts})
        rows.append({"no": no, "percentiles_by_day": t, "daily": d})
    n_latest = sum(1 for s in sites if s["latest"])
    counts = {"gauges": len(sites), "with_a_daily_value_this_water_year": n_latest, "latest_within_7_days": sum(1 for s in sites if s["latest"] and s["latest"]["days_before_retrieval"] <= 7),
              "with_a_percentile_table": sum(1 for s in sites if s["percentile_series"]), "classed": sum(1 for s in sites if s["latest"] and s["latest"].get("class")),
              "by_class": {c[0]: sum(1 for s in sites if s["latest"] and s["latest"].get("class") == c[0]) for c in CLASSES},
              "latest_provisional": sum(1 for s in sites if s["latest"] and s["latest"]["approval"] == "P"), "latest_zero": sum(1 for s in sites if s["latest"] and s["latest"]["cfs"] == 0),
              "daily_values": sum(len(r["daily"]["dates"]) for r in rows if r["daily"]), "percentile_days": sum(len(r["percentiles_by_day"]) for r in rows if r["percentiles_by_day"]),
              "sites_with_a_second_daily_series": sum(1 for s in sites if s["daily_series"] and s["daily_series"]["series_at_site"] > 1),
              "window_days_below_p10_total": sum(s["window"]["days_below_p10"] for s in sites if s["window"]), "window_days_above_p90_total": sum(s["window"]["days_above_p90"] for s in sites if s["window"]),
              "window_days_compared_total": sum(s["window"]["days_compared"] for s in sites if s["window"]),
              "p90_from_waterservices": sorted(s["no"] for s in sites if (s["percentile_series"] or {}).get("p90_from"))}
    dates = [s["latest"]["date"] for s in sites if s["latest"]]
    meta = {
        "version": VERSION, "built": dt.date.today().isoformat(), "retrieved": as_of, "water_year_start": WY_START, "window_days": WINDOW_DAYS,
        "percentiles_read": percentiles_read,
        "percentiles": (f"computed {percentiles_read} from USGS's daily values (its approved daily means) over USGS's statistics period for each site, "
                        "by the method of WaterServices' statistics service (data/water/usgs_doy_stats.json.gz, build_usgs_doy_stats.py; round 7, step 63); "
                        "the 90th too since round 8, step 74, but WaterServices' own, as read, at the sites usgs_waterservices_p90.json holds, where the "
                        "computed one does not match it on every day"),
        "publisher": "U.S. Geological Survey — Water Data OGC API (daily, latest-daily); the day-of-year statistics computed from its approved daily means by the method of WaterServices' statistics service",
        "urls": {"daily": daily_url(), "latest": LATEST_URL, "statistics": os.path.relpath(DOY, ROOT)},
        "public_evidence": "USGS's own services, read without a key; the daily query names Texas, discharge, the daily mean and the water year's first day, and every page is followed by the API's own next link",
        "sites": "the gauge store's flow sites (build_gauges.py: active Texas stream gauges with a complete water year of daily flow) — the gauges the gauge line can name",
        "counts": counts, "latest_dates": [min(dates), max(dates)] if dates else None,
        "classes": {"source": CLASSES_SOURCE, "rule": "the latest daily mean against the percentiles of USGS's approved daily means for that day of the year over the site's statistics period: much below normal under the 10th, below normal to under the 25th, normal to the 75th, above normal to the 90th, much above normal beyond, with the 5th and 95th named where the value passes them; where a day's 10th percentile is unpublished a value under the 25th is 'below normal' and says so, and where its 90th is unpublished a value over the 75th is 'above normal' and says so", "percentiles_unpublished": "a day's 5th and 95th percentiles are blank where fewer than 19 years stand behind it, its 10th and 90th under 9 and its 25th and 75th under 3, as WaterServices left them"},
        "checks": {**checks, "rule": "the latest-daily collection's day for a site equals the newest day pulled (or is later, named per site); one daily-mean series per site, the one with most days then the latest; the percentile series is the one usgs_doy_stats.json.gz kept (the most approved days), which flow_stats.json reads too; a value in another unit is refused"},
        "what_a_value_is": "USGS's daily mean discharge at the gauge for one day, in cubic feet per second, approved or provisional as USGS marks it; a day-of-year percentile is the statistic of that calendar day's approved daily means over the site's statistics period, computed by the method of WaterServices' statistics service",
        "what_is_derived": {"class": "USGS WaterWatch's five classes applied to the latest day", "window": f"the last {WINDOW_DAYS} days ending on the latest day: their mean, the mean of the same dates' medians (a typical figure for these dates), how many fell below the date's 10th percentile or above its 90th, days of no flow, the lowest and highest day",
                            "water_year": f"the days since {WY_START}: mean, days of no flow, lowest and highest"},
        "is_not": "not water available to any parcel, not a right to divert, not a forecast and not a finding about the parcel's own stream (the gauge may sit on another); a provisional value may be revised by USGS; a gauge below a reservoir shows how the reservoir is run",
        "retention": "none needed — USGS site numbers, names and coordinates only",
        "rows_file": os.path.basename(ROWS_OUT),
    }
    return {"meta": meta, "sites": sites}, {"meta": {"version": VERSION, "retrieved": as_of, "water_year_start": WY_START, "note": "the record behind gauge_conditions.json.gz: each site's 366-day percentile table (p05–p95 and the mean of USGS's approved daily means, with the years behind each day) and its daily means since the water year began"}, "sites": rows}


def _dump(obj: dict, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(obj, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(path + ".tmp", path)


def write(store: dict, rows: dict, out: str = OUT, rows_out: str = ROWS_OUT) -> None:
    _dump(store, out)
    _dump(rows, rows_out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the raw cache only")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--rows-out", default=ROWS_OUT)
    a = ap.parse_args(argv)
    store, rows = build(download=not a.no_download, rows_path=a.rows_out)
    write(store, rows, a.out, a.rows_out)
    c = store["meta"]["counts"]
    print(f"{c['gauges']} gauges: {c['with_a_daily_value_this_water_year']} with a daily value this water year ({c['latest_within_7_days']} within 7 days of {store['meta']['retrieved']}), "
          f"{c['classed']} classed {c['by_class']}, {c['daily_values']:,} daily values, {c['with_a_percentile_table']} percentile tables → {a.out} ({os.path.getsize(a.out):,} B), {a.rows_out} ({os.path.getsize(a.rows_out):,} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
