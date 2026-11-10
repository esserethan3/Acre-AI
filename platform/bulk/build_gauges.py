#!/usr/bin/env python3
"""USGS stream gauges in Texas with their measured flow → data/water/gauges.json.

What. The active USGS stream-gauging stations in Texas (site types stream,
canal, ditch and tidal stream, with a continuous record that has a value in
the last 183 days, USGS's own test of an active time-series site) and, per
station, the annual mean discharge by water year (parameter 00060, cubic
feet per second), summarised: the complete water years (at least 300 daily
values), their span, and the median, lowest and highest annual mean. The
summary is a gauge's own record of the river that runs past it — measured,
dated, and at the gauge.

What it is not. A gauge some miles from a parcel says nothing about water
available to the parcel: the river may not be the parcel's stream, its
flow is already appropriated to the rights TCEQ lists (see
water_rights.json), and the amount an applicant could divert is a Water
Availability Model question. The site line (gauges.py) says all three.

Sources (round 6, step 52; the legacy site and statistics services, which
USGS retires in 2027, are no longer read):
  the Water Data OGC API's latest-continuous collection (which Texas stream
  sites hold a current continuous record) and monitoring-locations (their
  names, coordinates and hydrologic units), and the Water Data Statistics
  API's observationIntervals (each water year's mean of daily means and the
  days behind it), ten sites a request, each answer cached under
  data/water/raw/usgs/gauges/ for three days so a stopped run resumes.

Until 2026-10-31 the annual means came from the retired statistics service
asked without a year type, which answers calendar years; they were stored
and described as water years. They are water years now, as the builder, the
store and the gauge line always said.

Usage:
  python3 platform/bulk/build_gauges.py [--no-download] [--limit N]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import re
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usgs_waterdata as uw  # noqa: E402  (platform/bulk)

VERSION = "gauges-2"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "gauges.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "usgs", "gauges")
LATEST_URL = f"{uw.OGC}/latest-continuous/items?state_code=48&site_type_code={{type}}"
SITES_URL = f"{uw.OGC}/monitoring-locations/items?state_code=48&site_type_code={{type}}"
STAT_URL = f"{uw.STATS}/observationIntervals"
INTERVALS_QUERY = (("parameter_code", "00060"), ("interval_type", "WY"), ("computation_type", "arithmetic_mean"))
PERIODS = os.path.join(ROOT, "data", "water", "usgs_statistics_periods.json")
ACTIVE_DAYS = 183          # USGS's test of an active time-series site: data collected within the last 183 days
REUSE_DAYS = 3             # a cached answer is reused within three days, so a stopped run resumes (round 5, step 42)
BATCH = uw.STATS_BATCH
COMPLETE_DAYS = 300        # a water year counts when at least this many daily values went into its mean
PARAM_FLOW = "00060"

# ---- the trend rule -------------------------------------------------------
# WHY THIS IS NOT THE ORDINARY-LEAST-SQUARES FIT USED FOR GROUNDWATER DEPTH.
# Annual mean discharge is heavily right-skewed: a couple of flood years carry
# a mean that a least-squares line then chases, so an OLS slope on streamflow
# reports the wet years rather than the river. The hydrologic standard is the
# non-parametric pair — Sen's slope (the median of every pairwise slope) for
# the magnitude and the Mann-Kendall S statistic for whether the direction is
# detectable at all. Groundwater depth is fitted with OLS on purpose, because
# that rule has to stay identical to the one gwdb_bulk applies at the parcel;
# streamflow has no such prior rule to match, so it gets the right one.
TREND_WINDOW_Y = 30        # the common window, counted back from the store's last year
TREND_MIN_YEARS = 10       # complete water years a gauge needs inside the window
TREND_MIN_SPAN = 20        # years the gauge's own record must span inside it
TREND_Q = 0.05             # the false-discovery rate the q-values are controlled at
# A percentage needs a denominator worth dividing by. The Colorado at Robert Lee
# has a median annual mean of about 1 cfs inside the window, and -0.43 cfs/yr off
# that reads as -49%/yr — arithmetically true and completely misleading. Below
# this floor the slope is reported in cfs only and the percentage is left null.
PCT_MIN_CFS = 10.0
# NAME-BASED, AND SAID TO BE. USGS's site file carries no structure class here,
# so a site whose NAME names a canal, ditch or diversion is flagged for a reader
# to check rather than asserted to be one. A flow trend at a conveyance is an
# operating decision, not a basin's hydrology.
CONVEYANCE = re.compile(r"\b(canal|ditch|diversion|flume|aqueduct|wasteway|siphon)\b", re.I)


def _cached(path: str, fetch, do_download: bool):
    """A cached answer younger than REUSE_DAYS, else a fresh one (written whole before it is used); without a download, the
    cache as it is. A failed fetch raises, so the build fails and the store on disk is kept."""
    fresh = os.path.exists(path) and time.time() - os.path.getmtime(path) < REUSE_DAYS * 86400
    if os.path.exists(path) and (fresh or not do_download):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    if not do_download:
        raise FileNotFoundError(path)
    obj = fetch()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"))
    os.replace(path + ".part", path)
    return obj


def sites(do_download: bool, today: _dt.date | None = None) -> list[dict]:
    """The active USGS stream sites in Texas: a continuous value within ACTIVE_DAYS of today, at a stream, canal, ditch or
    tidal-stream site, with its name, coordinates (USGS's NAD83 decimal coordinates) and hydrologic unit."""
    latest: dict[str, str] = {}
    located: dict[str, dict] = {}
    for t in uw.STREAM_TYPES:
        for f in _cached(os.path.join(RAW_DIR, f"latest_continuous_{t}.json"),
                         lambda t=t: uw.ogc_items("latest-continuous", [("state_code", "48"), ("site_type_code", t), ("limit", "10000"), ("properties", "monitoring_location_id,time")]), do_download):
            p = f["properties"]
            if p["monitoring_location_id"].startswith("USGS-"):
                no = uw.site_no(p["monitoring_location_id"])
                latest[no] = max(latest.get(no, ""), p.get("time") or "")
        for f in _cached(os.path.join(RAW_DIR, f"monitoring_locations_{t}.json"),
                         lambda t=t: uw.ogc_items("monitoring-locations", [("state_code", "48"), ("site_type_code", t), ("limit", "10000"), ("properties", "monitoring_location_name,hydrologic_unit_code")]), do_download):
            if f["id"].startswith("USGS-"):
                located[uw.site_no(f["id"])] = f
    cut = ((today or _dt.date.today()) - _dt.timedelta(days=ACTIVE_DAYS)).isoformat()
    out = []
    for no in sorted(n for n, t in latest.items() if t[:10] >= cut and n in located):
        f = located[no]
        lon, lat = f["geometry"]["coordinates"][:2]
        huc = f["properties"].get("hydrologic_unit_code") or ""
        out.append({"no": no, "name": (f["properties"].get("monitoring_location_name") or "").strip(), "lat": lat, "lon": lon,
                    "huc": huc[:8], "huc12": huc if len(huc) == 12 else None, "datum": "NAD83"})
    return out


def sen_slope(pts: list[tuple[int, float]]) -> float:
    """Sen's slope: the median of the slope between every pair of years. Robust
    to the flood years that drag a least-squares line."""
    sl = []
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            dx = pts[j][0] - pts[i][0]
            if dx:
                sl.append((pts[j][1] - pts[i][1]) / dx)
    return statistics.median(sl) if sl else 0.0


def mann_kendall(vals: list[float]) -> tuple[int, float]:
    """(S, two-sided p) by the normal approximation with the tie correction.
    S counts later-greater pairs minus later-smaller ones; it asks whether a
    monotonic direction exists at all, which is a different question from how
    steep it is, and a gauge can have a steep Sen slope and no detectable
    direction."""
    n = len(vals)
    s = 0
    for i in range(n):
        for j in range(i + 1, n):
            d = vals[j] - vals[i]
            s += (d > 0) - (d < 0)
    counts: dict[float, int] = {}
    for v in vals:
        counts[v] = counts.get(v, 0) + 1
    ties = sum(t * (t - 1) * (2 * t + 5) for t in counts.values() if t > 1)
    var = (n * (n - 1) * (2 * n + 5) - ties) / 18.0
    if var <= 0:
        return s, 1.0
    z = (s - 1) / math.sqrt(var) if s > 0 else ((s + 1) / math.sqrt(var) if s < 0 else 0.0)
    p = math.erfc(abs(z) / math.sqrt(2.0))          # two-sided
    return s, min(1.0, max(0.0, p))


def bh_fdr(pvals: dict[str, float], q: float = TREND_Q) -> dict[str, float]:
    """Benjamini-Hochberg q-values across every gauge tested at once. WITHOUT
    THIS THE STORE WOULD MANUFACTURE TRENDS: testing 500-odd gauges at p<0.05
    yields about 25 'significant' rivers from noise alone. A gauge is only
    called detectable where its q clears the rate."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    prev = 1.0
    for rank in range(m, 0, -1):
        site, p = items[rank - 1]
        prev = min(prev, p * m / rank)
        out[site] = round(min(1.0, prev), 6)
    return out


def annual_trend(pts: list[tuple[int, float]], lo: int) -> dict | None:
    """Sen's slope and Mann-Kendall over the common window, or None where the
    gauge does not hold enough of it. The slope is also expressed as a percent
    of the gauge's OWN median over the same years, because 10 cfs/yr off a 50
    cfs creek and off a 5,000 cfs river are not the same river changing."""
    w = [(y, v) for y, v in pts if y >= lo]
    if len(w) < TREND_MIN_YEARS or w[-1][0] - w[0][0] < TREND_MIN_SPAN:
        return None
    vals = [v for _, v in w]
    med = statistics.median(vals)
    slope = sen_slope(w)
    s, p = mann_kendall(vals)
    return {"years": len(w), "from": w[0][0], "to": w[-1][0],
            "window_median_cfs": round(med, 1),
            "sen_cfs_yr": round(slope, 3),
            "pct_of_median_yr": round(100.0 * slope / med, 3) if med >= PCT_MIN_CFS else None,
            "pct_withheld_small_flow": med < PCT_MIN_CFS,
            "mk_s": s, "p": round(p, 6)}


def statistics_periods(path: str = PERIODS) -> dict[str, int]:
    """{site_no: the first water year of USGS's statistics period} (build_usgs_statistics_periods.py), empty without it."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return {no: s["from_wy"] for no, s in (json.load(fh).get("sites") or {}).items() if s.get("from_wy")}


def summarize_annual(stats: dict[str, dict], keep_series: bool = False, periods: dict[str, int] | None = None) -> dict[str, dict]:
    """Per site: the complete water years' annual means, summarised. One value a water year: where the site publishes
    more than one daily-mean series (a record re-established, or a second gauging point), the year's value comes from the
    series with the most days that year, then the one running latest — a year is never counted twice (until 2026-10-31 a
    site's series were pooled, so a year counted once per series: three times at 08188590). With keep_series the annual
    pairs ride along under "_series" so build() can fit a trend; build() drops the key before the store is written.
    A water year before the site's statistics period (`periods`: USGS's first water year, from the retired statistics
    service — after a dam closed, at a regulated river) is not counted in the series running latest, the one that period
    was USGS's for; an earlier series that had ended counts in full, as the service reported it.
    Where the site's daily maximum and minimum series hold complete water years its daily means lack, for more than half
    of theirs, the Statistics API's daily-mean intervals there are incomplete, not the river's record: the summary is
    marked "api_intervals_incomplete" and the gauge line gives no figure from it (San Miguel Creek near Tilden on
    2026-10-31: two water years of the mean's against 25 of the maximum's, where the retired service held 33)."""
    out = {}
    for no, props in stats.items():
        first = (periods or {}).get(no)
        means = [e for e in props.get("data") or [] if e.get("parameter_code") == PARAM_FLOW and e.get("parent_statistic_id") == uw.MEAN]
        ends = {id(e): max((x["end"] for x in uw.intervals(e, "water_year", "arithmetic_mean")), default="") for e in means}
        current = max(means, key=lambda e: (ends[id(e)], e.get("parent_time_series_id") or "")) if means else None
        by_year: dict[int, tuple] = {}
        for e in means:
            wys = uw.intervals(e, "water_year", "arithmetic_mean")
            last = ends[id(e)]
            for x in wys:
                if (x["days"] or 0) < COMPLETE_DAYS:
                    continue
                y = int(x["end"][:4])                         # a water year is named for the year it ends in
                if first and y < first and e is current:
                    continue
                cand = (x["days"], last, e.get("parent_time_series_id") or "", x["value"])
                if y not in by_year or cand[:3] > by_year[y][:3]:
                    by_year[y] = cand
        if not by_year:
            continue
        others = set()                                       # complete water years of the site's daily maximum and minimum
        for e in props.get("data") or []:
            if e.get("parameter_code") == PARAM_FLOW and e.get("parent_statistic_id") in ("00001", "00002"):
                others |= {int(x["end"][:4]) for x in uw.intervals(e, "water_year", "arithmetic_mean") if (x["days"] or 0) >= COMPLETE_DAYS}
        lacking = others - set(by_year)
        pts = sorted((y, c[3]) for y, c in by_year.items())
        vals = [v for _, v in pts]
        out[no] = {"years": len(pts), "from": pts[0][0], "to": pts[-1][0], "median_cfs": round(statistics.median(vals), 1),
                   "min_cfs": round(min(vals), 1), "max_cfs": round(max(vals), 1), "latest_year": pts[-1][0], "latest_cfs": round(pts[-1][1], 1),
                   "series": sorted({c[2] for c in by_year.values()}), "series_at_site": len(means), "statistics_period_from": first}
        if others and len(lacking) * 2 > len(others):
            out[no]["api_intervals_incomplete"] = {"mean_years": len(pts), "max_min_years": len(others), "lacking": len(lacking)}
        if keep_series:
            # kept only until build() has fitted the trend, then dropped: 549
            # gauges x 90 years is a file nobody reads
            out[no]["_series"] = pts
    return out


def build(out_path: str = OUT_PATH, do_download: bool = True, limit: int | None = None) -> dict:
    st = sites(do_download)
    if limit:
        st = st[:limit]
    stats: dict[str, dict] = {}
    periods = statistics_periods()
    fetched = 0
    for i in range(0, len(st), BATCH):
        batch = [s["no"] for s in st[i:i + BATCH]]
        got = _cached(os.path.join(RAW_DIR, "intervals", f"wy_{batch[0]}_{batch[-1]}.json"),
                      lambda batch=batch: uw.stats_features("observationIntervals", INTERVALS_QUERY, sites=batch, pause=0), do_download)
        fetched += 1
        stats.update(summarize_annual(got, keep_series=True, periods=periods))
    # ---- trends over one common window, fitted across every gauge at once so
    # the false-discovery correction sees the whole family of tests.
    last_year = max((f["to"] for f in stats.values()), default=0)
    lo = last_year - TREND_WINDOW_Y
    trends, pvals = {}, {}
    for no, f in stats.items():
        t = None if f.get("api_intervals_incomplete") else annual_trend(f.pop("_series", []), lo)
        if t:
            trends[no] = t
            pvals[no] = t["p"]
    qs = bh_fdr(pvals) if pvals else {}
    for no, t in trends.items():
        t["q"] = qs.get(no)
        t["detectable"] = bool(t["q"] is not None and t["q"] < TREND_Q)
    for f in stats.values():
        f.pop("_series", None)

    gauges = []
    for s in st:
        g = dict(s)
        if CONVEYANCE.search(s.get("name") or ""):
            g["name_names_a_conveyance"] = True
        if s["no"] in stats:
            g["flow"] = stats[s["no"]]
            if s["no"] in trends:
                g["flow"]["trend"] = trends[s["no"]]
        gauges.append(g)
    fitted = sum(1 for g in gauges if (g.get("flow") or {}).get("trend"))
    det = [g for g in gauges if ((g.get("flow") or {}).get("trend") or {}).get("detectable")]
    doc = {"meta": {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "latest_url": LATEST_URL, "sites_url": SITES_URL, "stat_url": STAT_URL,
                    "stat_query": [list(q) for q in INTERVALS_QUERY], "active_rule": f"a continuous value within the last {ACTIVE_DAYS} days, at a stream, canal, ditch or tidal-stream site",
                    "annual_means_before_2026_10_31": "calendar years from the retired statistics service, stored as water years; water years since",
                    "statistics_period": ("a gauge's water years are counted from the first year of USGS's statistics period, as the retired statistics service counted them "
                                          f"(usgs_statistics_periods.json, {len(periods)} sites; after a dam closed, at a regulated river); a gauge it does not hold is counted over its whole approved record"),
                    "sites": len(gauges), "with_flow": sum(1 for g in gauges if "flow" in g), "batches_read": fetched,
                    "api_intervals_incomplete": sorted(g["no"] for g in gauges if (g.get("flow") or {}).get("api_intervals_incomplete")),
                    "api_intervals_incomplete_rule": ("a gauge whose daily maximum and minimum series hold complete water years its daily mean's lack, for more "
                                                      "than half of theirs: the Statistics API's daily-mean intervals there are incomplete, so the gauge line "
                                                      "gives no annual-mean figure and no trend is fitted"),
                    "complete_year_rule": f"a water year counts when at least {COMPLETE_DAYS} daily values went into its mean",
                    "unit": "cubic feet per second, annual mean of daily mean discharge (USGS parameter 00060)",
                    "trend_window": [lo, last_year] if last_year else None,
                    "trend_rule": (f"Sen's slope (median of pairwise slopes) with a Mann-Kendall test for direction, over "
                                   f"complete water years inside {lo}-{last_year}; a gauge needs >= {TREND_MIN_YEARS} such "
                                   f"years spanning >= {TREND_MIN_SPAN}. NOT least squares: annual mean discharge is heavily "
                                   f"right-skewed and an OLS line chases the flood years."),
                    "trend_gauges_fitted": fitted,
                    "trend_detectable": len(det),
                    "trend_falling": sum(1 for g in det if g["flow"]["trend"]["sen_cfs_yr"] < 0),
                    "trend_rising": sum(1 for g in det if g["flow"]["trend"]["sen_cfs_yr"] > 0),
                    "multiple_testing": (f"p-values are Benjamini-Hochberg corrected across all {len(pvals)} gauges tested "
                                         f"together and only q < {TREND_Q} is called detectable. Uncorrected, testing this "
                                         f"many gauges at p < {TREND_Q} would produce about "
                                         f"{int(len(pvals) * TREND_Q)} 'trending' rivers out of noise alone."),
                    "conveyance_named_sites": sum(1 for g in gauges if g.get("name_names_a_conveyance")),
                    "how_a_conveyance_is_flagged": ("by the site NAME containing canal, ditch, diversion, flume, aqueduct, wasteway "
                                                    "or siphon, and the flag says only that — it is a prompt to check what the gauge "
                                                    "measures, not a USGS classification."),
                    "pct_floor_cfs": PCT_MIN_CFS,
                    "why_some_percentages_are_null": (f"a slope as a percent of the gauge's own median is meaningless when that median "
                                                      f"is near zero: the Colorado at Robert Lee runs about 1 cfs inside the window and "
                                                      f"-0.43 cfs/yr off it reads as -49%/yr. Below {PCT_MIN_CFS} cfs the percentage is "
                                                      f"withheld and only the cfs slope is reported."),
                    "REGULATION_IS_NOT_DISTINGUISHED": ("USGS's site file carries no regulation flag and none is inferred here. "
                                                        "A gauge below a reservoir measures the operator's releases, not the "
                                                        "basin's hydrology, and a trend there is a change in how the reservoir "
                                                        "is run. Every rendered clause says so."),
                    "an_annual_mean_is_not_a_low_flow": ("the trend is in the mean of daily means over a water year. A river can "
                                                         "carry a falling mean with a steady base flow, or the reverse. The "
                                                         "day-of-year low-flow statistics in flow_stats.json answer the other "
                                                         "question and are kept apart from this one."),
                    "a_measured_flow_is_not_available_water": ("what runs past a gauge is already appropriated to the rights TCEQ "
                                                               "lists, and what an applicant could divert is a Water Availability "
                                                               "Model question this store does not answer.")},
           "gauges": gauges}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return doc["meta"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="first N sites only (a trial run)")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, limit=a.limit)
    print(f"{m['sites']} active Texas stream gauges, {m['with_flow']} with a complete-year flow record ({m['batches_read']} statistics batches) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
