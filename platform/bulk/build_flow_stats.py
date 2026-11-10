"""USGS day-of-year flow statistics for Texas stream gauges and springs →
data/water/flow_stats.json.

    python3 platform/bulk/build_flow_stats.py --build

Source: data/water/usgs_doy_stats.json.gz (build_usgs_doy_stats.py): per
site and day of the year, the percentiles, mean, minimum and maximum of
USGS's APPROVED daily mean discharge (parameter 00060) over the site's
statistics period, computed from the Water Data OGC API's daily values by
the method of WaterServices' statistics service and checked against its
tables (round 7, step 63). Until then this store was read from that
service itself (statReportType=daily), which USGS retires in 2027.

Sites: the 564 the service published statistics for
(data/water/usgs_statistics_periods.json): every gauge carrying a flow
record in data/water/gauges.json and the Texas spring sites holding data.
Names and positions come from the gauge store and, for the springs, the
spring-flow store; a site neither lists any longer (a gauge discontinued
since) keeps the name and position the store's previous build held, and
meta.positions_carried counts them.

Per site the store keeps the span of water years, the lowest and highest
day-of-year median with their days, the median across days of the tenth
percentile (what a dry year looks like), how many days of the year have a
zero tenth percentile or a zero median (how often the channel runs dry),
and the record minimum with its water year. One daily-mean series per
site, the one with the most approved days; series are never merged.

A day-of-year percentile is a climatology over the period of record: not
a forecast, not today's flow, not a yield and not water available to any
parcel. The clause says so.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import os
import statistics
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "flow_stats.json")
GAUGES = os.path.join(ROOT, "data", "water", "gauges.json")
DOY = os.path.join(ROOT, "data", "water", "usgs_doy_stats.json.gz")
SPRING_FLOW = os.path.join(ROOT, "data", "water", "spring_flow.json.gz")
VERSION = "flow-stats-2"


def summarise(site: dict, fields: list[str]) -> dict | None:
    """One site's summary from its usgs_doy_stats record ({"series", "series_at_site", "days": {"MM-DD": [fields…]}}),
    or None where no day has a median. Ties go to the earliest day of the year, as the service's rows, in day order, gave
    them; the record minimum's tie to the earliest water year, as build_usgs_doy_stats.py keeps it per day."""
    rows = {md: dict(zip(fields, v)) for md, v in sorted(site["days"].items())}
    p50 = [(md, r["p50"]) for md, r in rows.items() if r.get("p50") is not None]
    if not p50:
        return None
    p10 = [r["p10"] for r in rows.values() if r.get("p10") is not None]
    lo, hi = min(p50, key=lambda t: t[1]), max(p50, key=lambda t: t[1])
    mins = [(r["min"], r["min_wy"]) for r in rows.values() if r.get("min") is not None]
    rec = min(mins, key=lambda t: (t[0], t[1])) if mins else (None, None)
    return {"days": len(rows), "from": min(r["begin_wy"] for r in rows.values()), "to": max(r["end_wy"] for r in rows.values()),
            "years_typical": int(statistics.median(r["years"] for r in rows.values())),
            "p50_low_cfs": lo[1], "p50_low_when": lo[0], "p50_high_cfs": hi[1], "p50_high_when": hi[0],
            "p10_median_cfs": round(statistics.median(p10), 2) if p10 else None,
            "p10_zero_days": sum(1 for v in p10 if v == 0), "p50_zero_days": sum(1 for _md, v in p50 if v == 0),
            "record_min_cfs": rec[0], "record_min_year": rec[1],
            "series_kept": site.get("series"), "series_at_site": site.get("series_at_site", 1)}


def _where(previous: str = OUT) -> tuple[dict[str, dict], set[str]]:
    """({site_no: {name, lat, lon}}, the sites whose position came from the previous build): the gauge store, then the
    spring-flow store, then the store's previous build for a site neither lists any longer."""
    where: dict[str, dict] = {}
    if os.path.exists(GAUGES):
        with open(GAUGES, encoding="utf-8") as fh:
            for g in json.load(fh).get("gauges", []):
                where[g["no"]] = {"name": g.get("name"), "lat": g.get("lat"), "lon": g.get("lon")}
    if os.path.exists(SPRING_FLOW):
        with gzip.open(SPRING_FLOW, "rt", encoding="utf-8") as fh:
            for sp in json.load(fh).get("sites", []):
                where.setdefault(sp["no"], {"name": sp.get("name"), "lat": sp.get("lat"), "lon": sp.get("lon")})
    carried: set[str] = set()
    if os.path.exists(previous):
        with open(previous, encoding="utf-8") as fh:
            for no, v in (json.load(fh).get("sites") or {}).items():
                if no not in where and v.get("lat") is not None:
                    where[no] = {"name": v.get("name"), "lat": v.get("lat"), "lon": v.get("lon")}
                    carried.add(no)
    return where, carried


def build(out_path: str = OUT, doy_path: str = DOY) -> dict:
    with gzip.open(doy_path, "rt", encoding="utf-8") as fh:
        doy = json.load(fh)
    F = doy["meta"]["fields"]
    where, carried = _where(out_path)
    sites: dict[str, dict] = {}
    for no, d in sorted(doy["sites"].items()):
        s = summarise(d, F)
        if s is not None:
            sites[no] = {"kind": d.get("kind") or "site", **where.get(no, {"name": None, "lat": None, "lon": None}), **s}
    kinds: dict = {}
    for s_ in sites.values():
        kinds[s_["kind"]] = kinds.get(s_["kind"], 0) + 1
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(),
            "source": ("day-of-year statistics of USGS's approved daily mean discharge (parameter 00060) over each site's statistics "
                       "period, computed by the method of WaterServices' statistics service (data/water/usgs_doy_stats.json.gz, "
                       f"built {doy['meta'].get('built')}; round 7, step 63)"),
            "source_url": doy["meta"].get("source_url"), "from_store": os.path.relpath(doy_path, ROOT),
            "sites": len(sites), "by_kind": kinds, "unit": "cubic feet per second",
            "positions": "names and positions from gauges.json, then spring_flow.json.gz, then this store's previous build for a site neither lists any longer",
            "positions_carried": sorted(no for no in carried if no in sites),
            "note": ("The lowest and highest day-of-year median, the median across days of the tenth percentile, the days of the year whose tenth "
                     "percentile or median is zero, and the record minimum with its water year, from USGS's approved daily means over each site's "
                     "statistics period. A site with more than one daily-mean series keeps the one with the most approved days; series are never "
                     "merged. Until round 7 the figures were the statistics service's own; they are now computed by its method, checked against "
                     "its tables. A climatology over the record — not a forecast, not today's flow, not a yield and not water available to any "
                     "parcel. Read at render time by the gauge and springs lines through flowstats.py.")}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "sites": sites}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(sites)} sites from {os.path.relpath(doy_path, ROOT)} ({kinds}); "
          f"{sum(1 for v in sites.values() if v['name'] is None)} without a name or position on record")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--build", action="store_true", help="build from usgs_doy_stats.json.gz")
    a = ap.parse_args(argv)
    if a.build:
        build()
        return 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
