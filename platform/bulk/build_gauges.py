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
import os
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


def summarize_annual(rows: list[dict]) -> dict[str, dict]:
    """Per site: the complete water years' annual means, summarised."""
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
                   "min_cfs": round(min(vals), 1), "max_cfs": round(max(vals), 1), "latest_year": pts[-1][0], "latest_cfs": round(pts[-1][1], 1)}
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
        stats.update(summarize_annual(parse_rdb(text)))
    gauges = []
    for s in st:
        g = dict(s)
        if s["no"] in stats:
            g["flow"] = stats[s["no"]]
        gauges.append(g)
    doc = {"meta": {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sites_url": SITES_URL, "stat_url": STAT_URL,
                    "sites": len(gauges), "with_flow": sum(1 for g in gauges if "flow" in g), "batches_read": fetched,
                    "complete_year_rule": f"a water year counts when at least {COMPLETE_DAYS} daily values went into its mean",
                    "unit": "cubic feet per second, annual mean of daily mean discharge (USGS parameter 00060)"},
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
