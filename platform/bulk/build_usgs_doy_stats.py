#!/usr/bin/env python3
"""Day-of-year discharge statistics computed from USGS's daily values → data/water/usgs_doy_stats.json.gz (round 7,
step 63).

    python3 platform/bulk/build_usgs_doy_stats.py              # fetch what is not cached, then build
    python3 platform/bulk/build_usgs_doy_stats.py --build      # build from the cache alone
    python3 platform/bulk/build_usgs_doy_stats.py --sites 08167500,08168500

WHY. The day-of-year percentiles behind the gauge rows came from WaterServices' statistics service
(waterservices.usgs.gov/nwis/stat), which USGS retires in the first quarter of 2027. The Water Data Statistics API that
replaces it computes over a site's whole approved record and publishes no period, while WaterServices' period starts
after regulation at a regulated river: at 08168500, below Canyon Dam, from water year 1964 though the record runs from
1927 (round 6, step 52). So this computes what WaterServices published from the daily values themselves, over each
site's own period as WaterServices set it (data/water/usgs_statistics_periods.json, its first water year per site).

THE METHOD, as WaterServices computes it (checked in round 7, step 63, against its own tables):
  * the daily means of discharge (parameter 00060, statistic 00003) from the Water Data OGC API's daily collection,
    APPROVED values only, from the site's first statistics water year on; days are grouped by month and day (29 February
    its own), and years counted as water years (October to September);
  * percentiles by the Weibull plotting position: the p-th percentile sits at rank p(n+1) of the n values sorted, read
    between ranks where it falls between them, and is published only where that rank lies between 1 and n — so a 5th
    percentile needs 19 years and a 10th 9;
  * the mean, the minimum and maximum with their water years, and the number of years;
  * USGS's rounding of a discharge statistic, as WaterServices published them: two decimal places under 1 cfs, two
    significant figures under 100, three from 100 up (the minimum and maximum as published).
Held to WaterServices' own tables at 545 gauges (round 7, step 63), this reproduces 1,247,102 of its 1,285,166 figures
exactly. Every other one is a half at the rounding place, which WaterServices resolves by digits it holds and does not
publish (19,115 down, 18,949 up), so it lies one unit in the last place from it.

THE SERIES. A site with more than one daily-mean series keeps the one with the most approved days within its statistics
period, then the one approved latest; series are never merged. Counted over the whole record, a discontinued series can
win (at 07342470 the 1979-1991 series has 4,382 approved days against the current one's 2,961, and the period starts in
2018), and the period then holds none of it. Four sites hold more than one series in the period; at three the rule picks
the series WaterServices' tables stood on. At the fourth, the GBRA Calhoun Canal near Long Mott (08188590), three
velocity-meter series run side by side and WaterServices used the left meter's, which SERIES names: it reproduces 1,824
of WaterServices' 1,824 figures there, the series with the most approved days 359.

Cached per site under data/water/raw/usgs_daily/<site>.csv.gz (git-ignored): date, value, A or P. A cached site is not
fetched again; delete its file to fetch it again.

A day-of-year statistic is a climatology over the record: not a forecast, not today's flow, not a yield and not water
available to any parcel.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import gzip
import io
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usgs_waterdata as wd                                               # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PERIODS = os.path.join(ROOT, "data", "water", "usgs_statistics_periods.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "usgs_daily")
OUT = os.path.join(ROOT, "data", "water", "usgs_doy_stats.json.gz")
PCTS = (5, 10, 20, 25, 50, 75, 80, 90, 95)
FIELDS = ["years", "begin_wy", "end_wy", "mean", "min", "min_wy", "max", "max_wy"] + [f"p{p:02d}" for p in PCTS]
PAUSE_S = 0.5
# Sites whose statistics stand on another series than the rule picks: the series that reproduces WaterServices' tables
# (round 7, step 63). A named series the site no longer holds falls back to the rule.
SERIES = {"08188590": "df4e724495c64e899d1e46f861f03e49"}   # GBRA Calhoun Canal nr Long Mott: the left velocity meter


def usgs_round(x):
    """USGS's rounding of a discharge statistic, as WaterServices published them: two decimal places under 1 cfs, two
    significant figures under 100, three from 100 up. The binary value as computed is rounded, as Python's round does
    it: of the rules tried against WaterServices' tables (round 7, step 63), it matches the most figures exactly. None
    stays None."""
    if x is None:
        return None
    if x == 0 or not math.isfinite(x):
        return float(x)
    a = abs(x)
    return round(x, 2 if a < 1 else -int(math.floor(math.log10(a))) + (2 if a < 100 else 3) - 1)


def weibull(sorted_vals: list[float], p: int):
    """The p-th percentile at Weibull rank p(n+1), interpolated; None where the rank falls outside 1..n."""
    n = len(sorted_vals)
    r = p / 100.0 * (n + 1)
    if r < 1 - 1e-9 or r > n + 1e-9:
        return None
    lo = int(math.floor(r + 1e-9))
    frac = r - lo
    if lo >= n:
        return sorted_vals[-1]
    return (1 - frac) * sorted_vals[lo - 1] + frac * sorted_vals[lo]


def fetch_site(site: str) -> str:
    """The site's daily means, every series, cached as CSV: series, date, value, A or P."""
    path = os.path.join(RAW, f"{site}.csv.gz")
    if os.path.exists(path):
        return path
    feats = wd.ogc_items("daily", {"monitoring_location_id": f"USGS-{site}", "parameter_code": "00060",
                                   "statistic_id": wd.MEAN, "limit": 10000})
    buf = io.StringIO()
    w = csv.writer(buf)
    for f in feats:
        p = f.get("properties") or {}
        if p.get("value") in (None, ""):
            continue
        w.writerow([p.get("time_series_id") or "", str(p.get("time"))[:10], p["value"],
                    "A" if p.get("approval_status") == "Approved" else "P"])
    os.makedirs(RAW, exist_ok=True)
    with gzip.open(path + ".tmp", "wt", encoding="utf-8") as fh:
        fh.write(buf.getvalue())
    os.replace(path + ".tmp", path)
    return path


def water_year(day: str) -> int:
    """The water year of an ISO date: October to September, named by the year it ends."""
    y, m = int(day[:4]), int(day[5:7])
    return y + 1 if m >= 10 else y


def site_stats(path: str, from_wy: int, prefer: str | None = None) -> dict | None:
    """{"series", "series_at_site", "approved_days", "approved_through", "days": {"MM-DD": [FIELDS…]}} or None, where no
    series holds an approved daily mean from the period's first water year on. `prefer` names a series to keep where the
    site holds it in the period."""
    by_series: dict[str, list] = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for ts, day, value, appr in csv.reader(fh):
            by_series.setdefault(ts, []).append((day, float(value), appr))
    if not by_series:
        return None
    in_period = {ts: [r for r in rs if r[2] == "A" and water_year(r[0]) >= from_wy] for ts, rs in by_series.items()}
    if prefer and in_period.get(prefer):
        ts = prefer
    else:
        ts = max(in_period, key=lambda k: (len(in_period[k]), max((r[0] for r in in_period[k]), default="")))
    rows = sorted(in_period[ts])                                   # by date, so a day's values are summed in date order
    groups: dict[str, list] = {}
    for day, value, _a in rows:
        groups.setdefault(day[5:10], []).append((water_year(day), value))
    if not groups:
        return None
    days = {}
    for md in sorted(groups):
        vals = groups[md]
        sv = sorted(v for _wy, v in vals)
        lo = min(vals, key=lambda t: (t[1], t[0]))
        hi = max(vals, key=lambda t: (t[1], -t[0]))
        days[md] = [len(vals), min(wy for wy, _v in vals), max(wy for wy, _v in vals), usgs_round(sum(v for _wy, v in vals) / len(vals)),
                    lo[1], lo[0], hi[1], hi[0]] + [usgs_round(weibull(sv, p)) for p in PCTS]
    return {"series": ts, "series_at_site": len(by_series), "series_in_period": sum(1 for v in in_period.values() if v),
            "series_preferred": ts == prefer, "approved_days": len(rows),
            "approved_through": max(r[0] for r in rows) if rows else None, "days": days}


def why_missing(path: str, from_wy: int) -> str:
    """What the daily collection holds for a site that gets no statistics, in its own counts."""
    if not os.path.exists(path):
        return "not fetched"
    n = approved = in_period = 0
    first = last = None
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for _ts, day, _value, appr in csv.reader(fh):
            n += 1
            first, last = min(first or day, day), max(last or day, day)
            if appr == "A":
                approved += 1
                in_period += water_year(day) >= from_wy
    if not n:
        return "the daily collection holds no daily mean for the site"
    return f"{n:,} daily means {first} to {last}, {approved:,} approved, {in_period:,} of them from water year {from_wy} on"


def build(sites: dict, out_path: str = OUT) -> dict:
    out, missing = {}, {}
    for site in sorted(sites):
        path = os.path.join(RAW, f"{site}.csv.gz")
        s = site_stats(path, int(sites[site]["from_wy"]), SERIES.get(site)) if os.path.exists(path) else None
        if s is None:
            missing[site] = why_missing(path, int(sites[site]["from_wy"]))
            continue
        out[site] = {"kind": sites[site].get("kind"), "from_wy": int(sites[site]["from_wy"]), **s}
    if missing and len(missing) > len(sites) // 10:
        raise SystemExit(f"{len(missing)} of {len(sites)} sites have no approved daily values cached; fetch them first. Nothing is written")
    meta = {"version": "usgs-doy-stats-1", "built": _dt.date.today().isoformat(),
            "source": "USGS Water Data OGC API, daily collection (daily means of discharge, parameter 00060, statistic 00003), approved values only",
            "source_url": f"{wd.OGC}/daily/items", "periods": os.path.relpath(PERIODS, ROOT),
            "method": ("each day of the year over the water years from the site's first statistics water year on; percentiles at the Weibull "
                       "rank p(n+1), read between ranks, published only where that rank lies between 1 and n; the mean, the minimum and "
                       "maximum with their water years, and the count of years — WaterServices' own method, checked against its tables"),
            "fields": FIELDS, "unit": "cubic feet per second", "rounding": ("USGS's rounding of discharge statistics, as WaterServices published them: two decimal places under 1 cfs, "
                         "two significant figures under 100, three from 100 up; the minimum and maximum as published"),
            "series_rule": ("the series with the most approved days in the period, then the one approved latest; where WaterServices' tables "
                            "stood on another, the series that reproduces them (series_preferred)"),
            "series_preferred": SERIES,
            "sites": len(out), "sites_without_approved_values": missing,
            "is_not": "a forecast, today's flow, a yield or water available to any parcel"}
    store = {"meta": meta, "sites": out}
    with gzip.open(out_path + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(store, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    print(f"{len(out)} sites' day-of-year statistics → {os.path.relpath(out_path, ROOT)} ({os.path.getsize(out_path) / 1e6:.1f} MB); "
          f"{len(missing)} without approved values: {missing}")
    return store


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="build from the cache alone")
    ap.add_argument("--sites", help="comma-separated site numbers (default: every site in usgs_statistics_periods.json)")
    a = ap.parse_args(argv)
    with open(PERIODS, encoding="utf-8") as fh:
        sites = json.load(fh)["sites"]
    if a.sites:
        sites = {s: sites[s] for s in a.sites.split(",")}
    if not a.build:
        todo = [s for s in sorted(sites) if not os.path.exists(os.path.join(RAW, f"{s}.csv.gz"))]
        t0 = time.time()
        for i, s in enumerate(todo, 1):
            fetch_site(s)
            if i % 10 == 0 or i == len(todo):
                print(f"  fetched {i}/{len(todo)} ({time.time() - t0:.0f} s)", flush=True)
            time.sleep(PAUSE_S)
    build(sites)
    return 0


if __name__ == "__main__":
    sys.exit(main())
