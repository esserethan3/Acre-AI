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
  * the legacy statistics service — USGS's day-of-year percentiles of daily
    mean discharge (p05 … p95 and the mean, with the years behind each day)
    for the gauge store's flow sites, ten sites a request, the same route
    build_flow_stats.py reads and the same series-choice rule.

The statistics service is the one WaterServices call left (round 6, step
52). USGS retires it in the first quarter of 2027, but its replacement, the
Water Data Statistics API, computes day-of-year statistics over a site's
whole approved record and cannot be limited to years, where the service
uses USGS's statistics period: the years after a dam closed, at about one
gauge in six (61 years from 1965 at the Canadian near Canadian, below Lake
Meredith, against the API's 88 from 1938). So the service is read while it
answers. When it does not — its retirement campaign slows it and takes it
down from November 2026 — the percentile tables of the last build are
carried forward, and the store says when they were read
(meta.percentiles_read). It moves by 2027-01-15, or sooner if the
Statistics API publishes the statistics period.

    python3 platform/bulk/build_gauge_conditions.py [--no-download] [--out PATH] [--rows-out PATH]

→ data/water/gauge_conditions.json.gz (facts the gauge line reads: per site
the latest day with its value, approval and the percentiles for that date,
USGS WaterWatch's class for it, the last thirty days and the water year to
date summarised) and gauge_conditions_rows.json.gz (the record behind them:
each site's 366-day percentile table and its daily values since WY_START).
Raw pages and tables are cached under data/water/raw/gauge_conditions/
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
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usgs_waterdata as uw  # noqa: E402  (platform/bulk)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "gauge_conditions.json.gz")
ROWS_OUT = os.path.join(ROOT, "data", "water", "gauge_conditions_rows.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "gauge_conditions")
GAUGES = os.path.join(ROOT, "data", "water", "gauges.json")
FLOW_STATS = os.path.join(ROOT, "data", "water", "flow_stats.json")
API = uw.OGC
STAT_URL = "https://waterservices.usgs.gov/nwis/stat/"   # recorded in round 6, step 52: moves by 2027-01-15 (see the docstring)
# The current water year's first day: the latest 1 October, worked out from the build date. It was written down by hand,
# and a rebuild on 2026-10-29 still read the water year from 1 October 2025, a year and four weeks long.
_BUILT = dt.date.today()
WY_START = f"{_BUILT.year if _BUILT.month >= 10 else _BUILT.year - 1}-10-01"
PARAM, STAT_MEAN = "00060", "00003"
PCTS = ("p05", "p10", "p25", "p50", "p75", "p95")   # the daily-statistics service publishes NO 90th percentile (its p90 column is empty for every day at every Texas site), so none is asked for
STAT_TYPES = ",".join(PCTS + ("mean",))
WINDOW_DAYS = 30
VERSION = "gauge-conditions-2"
# USGS WaterWatch's classes of a day's flow against the day-of-year percentiles, in its words — except that WaterWatch splits the top at the 90th
# percentile and the statistics service publishes none, so everything above the 75th is 'above normal' here and the 95th is named where exceeded
CLASSES = (("much below normal", None, 10), ("below normal", 10, 25), ("normal", 25, 75), ("above normal", 75, None))
CLASSES_SOURCE = ("USGS WaterWatch: below the 10th percentile much below normal, 10th to under the 25th below normal, 25th to 75th normal, above the 75th above normal; WaterWatch's "
                  "'much above normal' (above the 90th) is not assigned because the statistics service publishes no 90th percentile")
STATS_PER_REQUEST = 10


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


def fetch(sites: list[str], pause: float = 0.5, log=print) -> dict:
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
    for p in glob.glob(os.path.join(RAW, "stats_*.rdb")):
        os.remove(p)
    carried = None
    for i in range(0, len(sites), STATS_PER_REQUEST):
        batch = sites[i:i + STATS_PER_REQUEST]
        path = os.path.join(RAW, f"stats_{batch[0]}.rdb")
        q = urllib.parse.urlencode({"format": "rdb", "sites": ",".join(batch), "statReportType": "daily", "statTypeCd": STAT_TYPES, "parameterCd": PARAM})
        try:
            body = _get(STAT_URL + "?" + q)
        except (RuntimeError, uw.Refused) as e:          # the retiring service did not answer: the last build's tables are carried
            carried = f"{type(e).__name__}: {str(e)[-300:]}"
            for p in glob.glob(os.path.join(RAW, "stats_*.rdb")):
                os.remove(p)
            log(f"statistics service did not answer ({carried}); the last build's percentile tables are carried forward")
            break
        with open(path + ".part", "wb") as fh:
            fh.write(body)
        os.replace(path + ".part", path)
        log(f"stats {i // STATS_PER_REQUEST + 1}/{(len(sites) + STATS_PER_REQUEST - 1) // STATS_PER_REQUEST}")
        time.sleep(pause)
    manifest = {"retrieved": dt.date.today().isoformat(), "daily_pages": n, "wy_start": WY_START, "stat_sites": len(sites), "daily_url": daily_url(), "latest_url": LATEST_URL, "stat_url": STAT_URL,
                "statistics": "carried" if carried else "read", "statistics_failure": carried}
    with open(os.path.join(RAW, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


def parse_rdb(text: str) -> list[dict]:
    rows = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    if len(rows) < 2:
        return []
    head = rows[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in rows[2:]]


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def percentile_table(rows: list[dict], prefer_ts: str | None = None) -> tuple[dict | None, dict]:
    """One site's day-of-year table {"MM-DD": {"p05": …, "p95": …, "mean": …, "years": n}} from its statistics rows, the
    series chosen as build_flow_stats.py chooses (the one with most days, then the latest end) unless prefer_ts names one
    the site publishes; and {"series_at_site", "series_kept", "begin", "end"}."""
    series: dict[str, list] = {}
    for r in rows:
        if r.get("parameter_cd") != PARAM:
            continue
        series.setdefault(r.get("ts_id") or "", []).append(r)
    if not series:
        return None, {"series_at_site": 0}
    if prefer_ts and prefer_ts in series:
        ts = prefer_ts
    else:
        def _end(rs):
            return max((int(r["end_yr"]) for r in rs if str(r.get("end_yr") or "").isdigit()), default=0)
        ts = max(series, key=lambda k: (len(series[k]), _end(series[k])))
    table = {}
    for r in series[ts]:
        key = f"{int(r['month_nu']):02d}-{int(r['day_nu']):02d}"
        table[key] = {**{p: _f(r.get(p + "_va")) for p in PCTS}, "mean": _f(r.get("mean_va")), "years": int(r["count_nu"]) if str(r.get("count_nu") or "").isdigit() else None}
    begin = [int(r["begin_yr"]) for r in series[ts] if str(r.get("begin_yr") or "").isdigit()]
    end = [int(r["end_yr"]) for r in series[ts] if str(r.get("end_yr") or "").isdigit()]
    return table, {"series_at_site": len(series), "series_kept": ts, "begin": min(begin) if begin else None, "end": max(end) if end else None}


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
            out["p10_unpublished"] = True                  # USGS publishes no 10th percentile for this day, so 'much below normal' cannot be told from 'below normal'
        elif value < p10:
            cls, lo, hi = "much below normal", None, "p10"
        else:
            cls, lo, hi = "below normal", "p10", "p25"
    elif value <= p75:
        cls, lo, hi = "normal", "p25", "p75"
    else:
        cls, lo, hi = "above normal", "p75", None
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


def carried_tables(rows_path: str = ROWS_OUT) -> tuple[dict, dict, str]:
    """The last build's percentile tables, their series and the date they were read, from its rows and facts stores: what
    a build carries forward when the statistics service does not answer. Without them the build fails, and the stores on
    disk are kept."""
    if not os.path.exists(rows_path) or not os.path.exists(rows_path.replace("_rows", "")):
        raise RuntimeError("the statistics service did not answer and no earlier tables are held to carry forward")
    rows, facts = _rgz(rows_path), _rgz(rows_path.replace("_rows", ""))
    read = (facts.get("meta") or {}).get("percentiles_read") or (facts.get("meta") or {}).get("retrieved")
    series = {s["no"]: s.get("percentile_series") for s in facts.get("sites") or []}
    tables = {r["no"]: r["percentiles_by_day"] for r in rows.get("sites") or [] if r.get("percentiles_by_day")}
    return tables, {no: series[no] for no in tables if series.get(no)}, read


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
    tables: dict[str, dict] = {}
    table_meta: dict[str, dict] = {}
    percentiles_read = manifest["retrieved"]
    if manifest.get("statistics") == "carried":
        tables, table_meta, percentiles_read = carried_tables(rows_path)
    for p in sorted(glob.glob(os.path.join(RAW, "stats_*.rdb"))) if manifest.get("statistics") != "carried" else []:
        with open(p, encoding="utf-8", errors="replace") as fh:
            rows = parse_rdb(fh.read())
        by_site: dict[str, list] = {}
        for r in rows:
            by_site.setdefault(r["site_no"], []).append(r)
        for no, rs in by_site.items():
            t, m = percentile_table(rs, (flow_stats.get(no) or {}).get("series_kept"))
            if t:
                tables[no], table_meta[no] = t, m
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
              "window_days_below_p10_total": sum(s["window"]["days_below_p10"] for s in sites if s["window"]), "window_days_compared_total": sum(s["window"]["days_compared"] for s in sites if s["window"])}
    dates = [s["latest"]["date"] for s in sites if s["latest"]]
    meta = {
        "version": VERSION, "built": dt.date.today().isoformat(), "retrieved": as_of, "water_year_start": WY_START, "window_days": WINDOW_DAYS,
        "percentiles_read": percentiles_read, "percentiles": "read from the statistics service" if manifest.get("statistics") != "carried" else f"carried forward from the build of {percentiles_read}: the statistics service did not answer ({manifest.get('statistics_failure')})",
        "publisher": "U.S. Geological Survey — Water Data OGC API (daily, latest-daily) and the NWIS statistics service (daily statistics)",
        "urls": {"daily": daily_url(), "latest": LATEST_URL, "statistics": STAT_URL + "?format=rdb&sites=…&statReportType=daily&statTypeCd=" + STAT_TYPES + "&parameterCd=" + PARAM},
        "public_evidence": "USGS's own services, read without a key; the daily query names Texas, discharge, the daily mean and the water year's first day, and every page is followed by the API's own next link; the statistics service is asked ten sites at a time",
        "sites": "the gauge store's flow sites (build_gauges.py: active Texas stream gauges with a complete water year of daily flow) — the gauges the gauge line can name",
        "counts": counts, "latest_dates": [min(dates), max(dates)] if dates else None,
        "classes": {"source": CLASSES_SOURCE, "rule": "the latest daily mean against USGS's percentiles for that day of the year over the site's record: much below normal under the 10th, below normal to under the 25th, normal to the 75th, above normal beyond, with the 5th and 95th named where the value passes them; where a day's 10th percentile is unpublished a value under the 25th is 'below normal' and says so", "percentiles_unpublished": "the service leaves the 5th and 95th blank for some days and sites and the 10th for fewer; the 90th is blank everywhere"},
        "checks": {**checks, "rule": "the latest-daily collection's day for a site equals the newest day pulled (or is later, named per site); one daily-mean series per site, the one with most days then the latest; the percentile series is the one flow_stats.json kept where the site publishes it, else the same rule; a value in another unit is refused"},
        "what_a_value_is": "USGS's daily mean discharge at the gauge for one day, in cubic feet per second, approved or provisional as USGS marks it; a day-of-year percentile is USGS's statistic of that calendar day's daily means over the site's whole record",
        "what_is_derived": {"class": "USGS WaterWatch's five classes applied to the latest day", "window": f"the last {WINDOW_DAYS} days ending on the latest day: their mean, the mean of the same dates' medians (a typical figure for these dates), how many fell below the date's 10th percentile or above its 90th, days of no flow, the lowest and highest day",
                            "water_year": f"the days since {WY_START}: mean, days of no flow, lowest and highest"},
        "is_not": "not water available to any parcel, not a right to divert, not a forecast and not a finding about the parcel's own stream (the gauge may sit on another); a provisional value may be revised by USGS; a gauge below a reservoir shows how the reservoir is run",
        "retention": "none needed — USGS site numbers, names and coordinates only",
        "rows_file": os.path.basename(ROWS_OUT),
    }
    return {"meta": meta, "sites": sites}, {"meta": {"version": VERSION, "retrieved": as_of, "water_year_start": WY_START, "note": "the record behind gauge_conditions.json.gz: each site's 366-day percentile table (USGS's p05–p95 and mean with the years behind each day) and its daily means since the water year began"}, "sites": rows}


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
