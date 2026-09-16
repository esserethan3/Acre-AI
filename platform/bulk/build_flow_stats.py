"""USGS day-of-year flow statistics for Texas stream gauges and springs →
data/water/flow_stats.json.

Source: the USGS statistics service
(https://waterservices.usgs.gov/nwis/stat/, statReportType=daily,
parameter 00060 discharge). For each site it publishes, per day of the
year, the percentiles of daily mean discharge over the site's whole
period of record: the 5th, 10th, 50th and 90th, the record minimum and
maximum with their years, and how many years went into each day. Those
are USGS's own published statistics, not a computation over raw values.

Sites: every gauge carrying a flow record in data/water/gauges.json
(build_gauges.py) and every Texas spring site the NWIS site service
lists as holding data. The service caps a request at ten sites, so the
pull runs in batches of ten, cached under
data/water/raw/flow_stats/<first-site>.rdb, and is resumable.

Per site the store keeps the period of record, the lowest and highest
day-of-year median, the median across days of the tenth percentile (what
a dry year looks like), how many days of the year have a zero tenth
percentile or a zero median (how often the channel runs dry), and the
record minimum with its year.

A day-of-year percentile is a climatology over the period of record: not
a forecast, not today's flow, not a yield and not water available to any
parcel. The clause says so.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import statistics
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "flow_stats")
OUT = os.path.join(ROOT, "data", "water", "flow_stats.json")
GAUGES = os.path.join(ROOT, "data", "water", "gauges.json")
SPRINGS = os.path.join(ROOT, "data", "water", "springs.json")
STAT_URL = "https://waterservices.usgs.gov/nwis/stat/"
SITE_URL = "https://waterservices.usgs.gov/nwis/site/"
VERSION = "flow-stats-1"
BATCH = 10                                                   # the service's own cap
PAUSE_S = 1.0
MONTHS = ("", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _get(url: str, params: dict, tries: int = 4) -> str:
    import requests
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=180, headers={"User-Agent": "acre-ai water research (python-requests)"})
            if r.status_code == 200:
                return r.text
            last = RuntimeError(f"{r.status_code} {r.text[:200]}")
        except Exception as e:                       # noqa: BLE001 — retried, then raised
            last = e
        time.sleep(2 ** i)
    raise last


def rdb(text: str) -> list[dict]:
    """Rows of a USGS rdb table: comment lines dropped, header then the format line."""
    lines = [l for l in text.splitlines() if l and not l.startswith("#")]
    if len(lines) < 3:
        return []
    hdr = lines[0].split("\t")
    return [dict(zip(hdr, l.split("\t"))) for l in lines[2:] if l.strip()]


def spring_sites() -> dict[str, dict]:
    """{site_no: {name, lat, lon}} for Texas spring sites the site service lists as holding data."""
    t = _get(SITE_URL, {"format": "rdb", "stateCd": "tx", "siteType": "SP", "hasDataTypeCd": "dv,iv,gw,qw", "siteOutput": "expanded"})
    out = {}
    for r in rdb(t):
        try:
            out[r["site_no"]] = {"name": r.get("station_nm"), "lat": float(r["dec_lat_va"]), "lon": float(r["dec_long_va"])}
        except (KeyError, TypeError, ValueError):
            continue
    return out


def targets() -> dict[str, dict]:
    """{site_no: {kind, name, lat, lon}} — gauges with a flow record, then spring sites holding data."""
    out: dict[str, dict] = {}
    if os.path.exists(GAUGES):
        with open(GAUGES, encoding="utf-8") as fh:
            for g in json.load(fh).get("gauges", []):
                if g.get("flow"):
                    out[g["no"]] = {"kind": "stream", "name": g.get("name"), "lat": g.get("lat"), "lon": g.get("lon")}
    for no, s in spring_sites().items():
        out.setdefault(no, {"kind": "spring", **s})
    return out


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def summarise(rows: list[dict]) -> dict[str, dict]:
    """{site_no: summary} from the daily-statistics rows of one or more sites.

    A site can publish more than one discharge time series (a second gauge
    datum, a re-established record). Merging them would count a day of the
    year twice and mix two records, so one series is kept per site — the one
    with the most days, then the one running latest — and the summary says
    how many there were.
    """
    series: dict[tuple, list] = {}
    for r in rows:
        if r.get("parameter_cd") != "00060":
            continue
        series.setdefault((r["site_no"], r.get("ts_id")), []).append(r)
    by: dict[str, list] = {}
    counts: dict[str, int] = {}
    chosen: dict[str, str] = {}
    for (no, ts), rs in series.items():
        counts[no] = counts.get(no, 0) + 1
        end = max((int(r["end_yr"]) for r in rs if str(r.get("end_yr") or "").isdigit()), default=0)
        best = by.get(no)
        if best is None or (len(rs), end) > (len(best), max((int(r["end_yr"]) for r in best if str(r.get("end_yr") or "").isdigit()), default=0)):
            by[no], chosen[no] = rs, ts
    out = {}
    for no, rs in by.items():
        p50 = [(r, _f(r.get("p50_va"))) for r in rs]
        p50 = [(r, v) for r, v in p50 if v is not None]
        if not p50:
            continue
        p10 = [v for v in (_f(r.get("p10_va")) for r in rs) if v is not None]
        mins = [(_f(r.get("min_va")), r.get("min_va_yr")) for r in rs]
        mins = [(v, y) for v, y in mins if v is not None]
        years = [int(r["count_nu"]) for r in rs if str(r.get("count_nu") or "").isdigit()]
        begin = [int(r["begin_yr"]) for r in rs if str(r.get("begin_yr") or "").isdigit()]
        end = [int(r["end_yr"]) for r in rs if str(r.get("end_yr") or "").isdigit()]
        lo_r, lo_v = min(p50, key=lambda t: t[1])
        hi_r, hi_v = max(p50, key=lambda t: t[1])
        rec_v, rec_y = min(mins, key=lambda t: t[0]) if mins else (None, None)
        out[no] = {"days": len(rs), "from": min(begin) if begin else None, "to": max(end) if end else None,
                   "years_typical": int(statistics.median(years)) if years else None,
                   "p50_low_cfs": lo_v, "p50_low_when": f"{int(lo_r['month_nu']):02d}-{int(lo_r['day_nu']):02d}",
                   "p50_high_cfs": hi_v, "p50_high_when": f"{int(hi_r['month_nu']):02d}-{int(hi_r['day_nu']):02d}",
                   "p10_median_cfs": round(statistics.median(p10), 2) if p10 else None,
                   "p10_zero_days": sum(1 for v in p10 if v == 0), "p50_zero_days": sum(1 for _, v in p50 if v == 0),
                   "record_min_cfs": rec_v, "record_min_year": int(rec_y) if str(rec_y or "").isdigit() else None,
                   "series_kept": chosen.get(no), "series_at_site": counts.get(no, 1)}
    return out


def fetch(limit=None, pause=PAUSE_S) -> int:
    os.makedirs(RAW, exist_ok=True)
    tg = sorted(targets())
    print(f"{len(tg)} sites to cover in batches of {BATCH}", flush=True)
    n = 0
    for i in range(0, len(tg), BATCH):
        batch = tg[i:i + BATCH]
        path = os.path.join(RAW, f"{batch[0]}.rdb")
        if os.path.exists(path):
            continue
        if limit is not None and n >= limit:
            break
        t = _get(STAT_URL, {"format": "rdb", "sites": ",".join(batch), "statReportType": "daily",
                            "statTypeCd": "p05,p10,p50,p90,min,max", "parameterCd": "00060"})
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            fh.write(t)
        os.replace(path + ".tmp", path)
        n += 1
        got = len({r["site_no"] for r in rdb(t)})
        print(f"  batch {i // BATCH + 1}: {len(batch)} asked, {got} with statistics", flush=True)
        time.sleep(pause)
    return n


def build(out_path: str = OUT) -> dict:
    tg = targets()
    sites: dict[str, dict] = {}
    for fn in sorted(os.listdir(RAW)) if os.path.exists(RAW) else []:
        if not fn.endswith(".rdb"):
            continue
        with open(os.path.join(RAW, fn), encoding="utf-8") as fh:
            rows = rdb(fh.read())
        for no, s in summarise(rows).items():
            meta = tg.get(no) or {}
            sites[no] = {"kind": meta.get("kind") or "site", "name": meta.get("name"), "lat": meta.get("lat"), "lon": meta.get("lon"), **s}
    kinds: dict = {}
    for s in sites.values():
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(),
            "source": "USGS statistics service — daily statistics of discharge (parameter 00060) by day of the year, over each site's period of record",
            "source_url": STAT_URL, "site_url": SITE_URL, "sites": len(sites), "by_kind": kinds, "targets": len(tg),
            "unit": "cubic feet per second", "batch": BATCH,
            "note": ("USGS's own day-of-year percentiles of daily mean discharge over each site's period of record: the lowest and highest day-of-year median, the median across days of the tenth "
                     "percentile, the days of the year whose tenth percentile or median is zero, and the record minimum with its year. Where a site publishes more than one discharge series, the "
                     "longest (then latest) is kept and series_at_site says how many there were; series are never merged. A climatology over the record — not a forecast, not today's flow, "
                     "not a yield and not water available to any parcel. Read at render time by the gauge and springs lines through flowstats.py.")}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "sites": sites}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(sites)} sites with statistics of {len(tg)} targets ({kinds})")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    if a.fetch:
        fetch(a.limit)
    if a.build:
        build()
    if not (a.fetch or a.build):
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
