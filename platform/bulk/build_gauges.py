#!/usr/bin/env python3
"""USGS stream gauges in Texas with their measured flow → data/water/gauges.json.

What. The active USGS stream-gauging stations in Texas (NWIS site service:
site type ST, active, with instantaneous data) and, per station, the
annual mean discharge by water year from the NWIS statistics service
(parameter 00060, cubic feet per second), summarised: the complete water
years (at least 300 daily values), their span, and the median, lowest and
highest annual mean. The summary is a gauge's own record of the river that
runs past it — measured, dated, and at the gauge.

What it is not. A gauge some miles from a parcel says nothing about water
available to the parcel: the river may not be the parcel's stream, its
flow is already appropriated to the rights TCEQ lists (see
water_rights.json), and the amount an applicant could divert is a Water
Availability Model question. The site line (gauges.py) says all three.

Sources (read 2026-09-15):
  https://waterservices.usgs.gov/nwis/site/?format=rdb&stateCd=tx&siteType=ST&siteStatus=active&hasDataTypeCd=iv
  https://waterservices.usgs.gov/nwis/stat/?format=rdb&sites=<up to 10>&statReportType=annual&parameterCd=00060
The statistics service accepts ten sites per call and answers 400 above
that (its own error text, seen 2026-09-15), so the pull is batched and each
batch cached under data/water/raw/usgs/ so a rerun resumes.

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
import urllib.request

VERSION = "gauges-1"
UA = "Mozilla/5.0 (ACRE AI; stream gauges)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "gauges.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "usgs")
SITES_URL = "https://waterservices.usgs.gov/nwis/site/?format=rdb&stateCd=tx&siteType=ST&siteStatus=active&hasDataTypeCd=iv"
STAT_URL = "https://waterservices.usgs.gov/nwis/stat/?format=rdb&sites={sites}&statReportType=annual&parameterCd=00060"
BATCH = 10                 # the statistics service's own cap per call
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


def _get(url: str, tries: int = 4) -> str:
    delay = 2.0
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read().decode("utf-8", "replace")
        except (OSError, ValueError) as exc:
            if attempt == tries - 1:
                raise
            print(f"  retry in {delay:.0f}s: {exc}", file=sys.stderr)
            time.sleep(delay)
            delay = min(delay * 2, 30)
    return ""


def parse_rdb(text: str) -> list[dict]:
    """USGS RDB: comment lines, a header row, a format row, then data."""
    rows = []
    hdr = None
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if hdr is None:
            hdr = parts
            continue
        if all(p[-1:] in ("s", "n", "d") and p[:-1].isdigit() for p in parts if p):
            continue                                        # the "5s 15s 50s" format row
        rows.append(dict(zip(hdr, parts)))
    return rows


def _cached(path: str, url: str, do_download: bool) -> str:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    if not do_download:
        return ""
    text = _get(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)
    return text


def sites(do_download: bool) -> list[dict]:
    text = _cached(os.path.join(RAW_DIR, "sites.rdb"), SITES_URL, do_download)
    out = []
    for r in parse_rdb(text):
        try:
            lat, lon = float(r["dec_lat_va"]), float(r["dec_long_va"])
        except (KeyError, ValueError):
            continue
        out.append({"no": r["site_no"], "name": r.get("station_nm", "").strip(), "lat": lat, "lon": lon,
                    "huc": r.get("huc_cd", ""), "datum": r.get("dec_coord_datum_cd", "")})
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


def summarize_annual(rows: list[dict], keep_series: bool = False) -> dict[str, dict]:
    """Per site: the complete water years' annual means, summarised. With
    keep_series the annual pairs ride along under "_series" so build() can fit a
    trend; it is off by default so the summary's shape stays what it has always
    been, and build() drops the key before the store is written."""
    by: dict[str, list[tuple[int, float]]] = {}
    for r in rows:
        if r.get("parameter_cd") != PARAM_FLOW:
            continue
        try:
            n = int(r.get("count_nu") or 0)
            yr = int(r["year_nu"])
            v = float(r["mean_va"])
        except (KeyError, ValueError):
            continue
        if n < COMPLETE_DAYS:
            continue
        by.setdefault(r["site_no"], []).append((yr, v))
    out = {}
    for no, pts in by.items():
        pts.sort()
        vals = [v for _, v in pts]
        out[no] = {"years": len(pts), "from": pts[0][0], "to": pts[-1][0], "median_cfs": round(statistics.median(vals), 1),
                   "min_cfs": round(min(vals), 1), "max_cfs": round(max(vals), 1), "latest_year": pts[-1][0], "latest_cfs": round(pts[-1][1], 1),
                   }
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
    fetched = 0
    for i in range(0, len(st), BATCH):
        batch = [s["no"] for s in st[i:i + BATCH]]
        path = os.path.join(RAW_DIR, "stat", f"annual_{batch[0]}_{batch[-1]}.rdb")
        text = _cached(path, STAT_URL.format(sites=",".join(batch)), do_download)
        if not text:
            continue
        fetched += 1
        stats.update(summarize_annual(parse_rdb(text), keep_series=True))
    # ---- trends over one common window, fitted across every gauge at once so
    # the false-discovery correction sees the whole family of tests.
    last_year = max((f["to"] for f in stats.values()), default=0)
    lo = last_year - TREND_WINDOW_Y
    trends, pvals = {}, {}
    for no, f in stats.items():
        t = annual_trend(f.pop("_series", []), lo)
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
    doc = {"meta": {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sites_url": SITES_URL, "stat_url": STAT_URL,
                    "sites": len(gauges), "with_flow": sum(1 for g in gauges if "flow" in g), "batches_read": fetched,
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
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="first N sites only (a trial run)")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, limit=a.limit)
    print(f"{m['sites']} active Texas stream gauges, {m['with_flow']} with a complete-year flow record ({m['batches_read']} statistics batches) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
