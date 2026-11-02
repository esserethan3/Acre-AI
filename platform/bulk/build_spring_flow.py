"""USGS daily springflow records for the Texas springs the USGS gauges.

The Water Data OGC API's latest-daily collection names every Texas spring
site (site type SP) holding a daily-value series; its time-series-metadata
lists each site's daily series with their windows, and its daily collection
gives each site's daily MEAN discharge (parameter 00060, statistic 00003)
over its whole period of record, each day carrying USGS's approval and
qualifiers (A approved, P provisional, e estimated). Fifteen SP sites hold a
discharge series; four hold only temperature, conductance or pH and are
listed, not read. Two spring records USGS files under a stream site type
(San Marcos Springs; Las Moras Springs below its pool) are named in
EXTRA_SITES on the evidence of USGS's own names and carried as ST. (Round 6,
step 52: the legacy site and daily-values services, which USGS retires in
2027, are no longer read.)

    python3 platform/bulk/build_spring_flow.py [--no-download] [--out PATH]

→ data/water/spring_flow.json.gz: per site the daily means as parallel
arrays (dates, cfs, qualifier), water-year means marked complete when at
least COMPLETE_DAYS daily values went into them (the gauges store's rule),
monthly means marked complete only when every day of the month has a value,
zero-flow days, record low and high with their dates, and the latest day.
Raw answers are cached under data/water/raw/spring_flow/ (git-ignored,
re-fetchable), reused for three days so a stopped run resumes. County by
point in the county polygons.

A gauged spring's discharge is USGS's measurement at the gauging point —
regional evidence of the aquifer's condition. It is not water at any
parcel, not a yield, not a recharge estimate and not an entitlement; the
springs line says so every time it renders one.
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usgs_waterdata as uw  # noqa: E402  (platform/bulk)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "spring_flow.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "spring_flow")
CATALOG_URL = f"{uw.OGC}/latest-daily/items?state_code=48&site_type_code=SP"
SERIES_URL = f"{uw.OGC}/time-series-metadata/items?monitoring_location_id=USGS-{{site}}"
SITE_URL = f"{uw.OGC}/monitoring-locations/items/USGS-{{site}}"
# Spring-named records USGS files under a STREAM site type (ST): named here on the evidence of USGS's own site name, read
# through a second catalog call over these numbers, and carried with site_type "ST" so they are never mistaken for the SP
# inventory or read as an orifice measurement — a downstream gauge is a gauge on the reach, and what it measures is USGS's
# statement, not this store's. Found by searching the stream-gauge store's names for 'Spgs' (build_gauges.py); a 'Spring Creek' is a creek.
EXTRA_SITES = {
    "08170000": "a site USGS files as a stream (ST) and names 'San Marcos Spgs at San Marcos' (daily since 1956), absent from the SP catalog: kept as a spring-named stream gauge whose record USGS attributes to the springs by its name; whether the gauge measures the springs' discharge alone or the reach above it as well is USGS's to state and is not asserted here",
    "08456310": "a site USGS files as a stream (ST) and names 'Las Moras Spgs Dws of pool at Brackettville' (daily since 2014): a gauging point downstream of the pool, kept as a separate station with its own record — not merged with the SP site whose series ended in 2014, and not read as a direct measurement of the springs' orifice discharge",
}
VALUES_URL = f"{uw.OGC}/daily/items?monitoring_location_id=USGS-{{site}}&parameter_code=00060&statistic_id=00003"
VERSION = "spring-flow-2"
REUSE_DAYS = 3               # a cached answer is reused within three days, so a stopped run resumes (round 5, step 42)
COMPLETE_DAYS = 300          # a water year counts when at least this many daily values went into its mean (build_gauges.py's rule)
PARAM = "00060"
STAT_MEAN = "00003"
QUALIFIERS = {"A": "approved for publication (processing and review completed)", "P": "provisional, subject to revision", "e": "estimated by USGS"}
# USGS statistic codes, named as the retired service named them
STAT_NAMES = {"00001": "Maximum", "00002": "Minimum", "00003": "Mean", "00008": "Median", "31200": "Observation at 12:00"}


def _cached(path: str, fetch, download: bool):
    """A cached answer younger than REUSE_DAYS, else a fresh one written whole; without a download, the cache as it is. A
    failed fetch raises, so the build fails and the store on disk is kept."""
    if os.path.exists(path) and (not download or time.time() - os.path.getmtime(path) < REUSE_DAYS * 86400):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    if not download:
        raise FileNotFoundError(path)
    obj = fetch()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path + ".part", "wt", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"))
    os.replace(path + ".part", path)
    return obj


def catalog(download: bool) -> tuple[dict[str, dict], int]:
    """{site_no: {name, site_type, lat, lon, alt_ft, alt_datum, huc, series: [{parm, stat, name, begin, end, count, id}]}}
    for the daily-value series at every Texas SP site holding one and at the EXTRA_SITES, and how many SP sites hold one.
    The metadata does not publish a series' day count, so count is None."""
    latest = _cached(os.path.join(RAW, "latest_daily_sp.json.gz"),
                     lambda: uw.ogc_items("latest-daily", [("state_code", "48"), ("site_type_code", "SP"), ("limit", "10000"), ("properties", "monitoring_location_id")]), download)
    sp = sorted({uw.site_no(f["properties"]["monitoring_location_id"]) for f in latest if f["properties"]["monitoring_location_id"].startswith("USGS-")})
    out: dict[str, dict] = {}
    for no in sp + sorted(set(EXTRA_SITES) - set(sp)):
        loc = _cached(os.path.join(RAW, f"site_{no}.json.gz"), lambda no=no: uw.get_json(SITE_URL.format(site=no) + "?f=json"), download)
        tsm = _cached(os.path.join(RAW, f"series_{no}.json.gz"),
                      lambda no=no: uw.ogc_items("time-series-metadata", [("monitoring_location_id", f"USGS-{no}"), ("limit", "1000")]), download)
        p = loc["properties"]
        lon, lat = loc["geometry"]["coordinates"][:2]
        series = sorted(({"parm": q["parameter_code"], "stat": q.get("statistic_id"), "name": STAT_NAMES.get(q.get("statistic_id") or "") or q.get("computation_identifier"),
                          "begin": (q.get("begin") or "")[:10], "end": (q.get("end") or "")[:10], "count": None, "id": q["id"]}
                         for f in tsm for q in [f["properties"]] if q.get("computation_period_identifier") == "Daily"), key=lambda x: (x["parm"], x["stat"] or "", x["begin"]))
        out[no] = {"no": no, "name": (p.get("monitoring_location_name") or "").strip(), "site_type": p.get("site_type_code") or "", "lat": lat, "lon": lon,
                   "alt_ft": float(p["altitude"]) if p.get("altitude") is not None else None, "alt_datum": p.get("vertical_datum") or None,
                   "huc": (p.get("hydrologic_unit_code") or "")[:8], "series": series}
    return out, len(sp)


def daily_values(no: str, download: bool) -> list[dict]:
    """Every daily mean discharge USGS publishes for the site, all its daily-mean series, as the API's features."""
    return _cached(os.path.join(RAW, f"daily_{no}.json.gz"),
                   lambda: uw.ogc_items("daily", [("monitoring_location_id", f"USGS-{no}"), ("parameter_code", PARAM), ("statistic_id", STAT_MEAN), ("limit", "50000"),
                                                  ("properties", "time_series_id,time,value,unit_of_measure,approval_status,qualifier")]), download)


def records(features: list[dict], order: list[str]) -> list[tuple[str, float, str, str]]:
    """(date, cfs, qualifier code, series id) per day, the series in catalogue order (earliest first); USGS's approval
    and qualifiers coded as the retired service coded them: A approved or P provisional, prefixed e where estimated."""
    rank = {ts: i for i, ts in enumerate(order)}
    out = []
    for f in features:
        p = f["properties"]
        if p.get("unit_of_measure") not in (None, "ft^3/s"):
            raise ValueError(f"daily value in {p.get('unit_of_measure')}")
        try:
            x = float(p["value"])
        except (TypeError, ValueError):
            continue
        q = p.get("qualifier") or []
        ap = {"Approved": "A", "Provisional": "P"}.get(p.get("approval_status") or "", "?")
        out.append((p["time"][:10], x, ("e" if "ESTIMATED" in q else "") + ap, p.get("time_series_id") or ""))
    return sorted(out, key=lambda r: (rank.get(r[3], len(rank)), r[0]))


def _water_year(d: str) -> int:
    y, m = int(d[:4]), int(d[5:7])
    return y + 1 if m >= 10 else y


def _days_in_month(y: int, m: int) -> int:
    return (dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.date(y, m, 1)).days


def fold(recs: list[tuple[str, float, str, str]]) -> dict:
    """Daily values as parallel arrays plus the derived water-year, month and record facts; a day a later series repeats
    is counted once, from the earlier series."""
    dates: list[str] = []
    cfs: list[float] = []
    qual: list[str] = []
    seen: set[str] = set()
    dup = 0
    for d, x, q, _ts in recs:
        if d in seen:
            dup += 1
            continue
        seen.add(d)
        dates.append(d)
        cfs.append(x)
        qual.append(q)
    order = sorted(range(len(dates)), key=lambda i: dates[i])
    dates = [dates[i] for i in order]
    cfs = [cfs[i] for i in order]
    qual = [qual[i] for i in order]
    wy: dict[int, list[float]] = {}
    mo: dict[str, list[float]] = {}
    for d, x in zip(dates, cfs):
        wy.setdefault(_water_year(d), []).append(x)
        mo.setdefault(d[:7], []).append(x)
    today = dt.date.today()
    water_years = [{"wy": y, "days": len(v), "mean_cfs": round(statistics.fmean(v), 2), "min_cfs": min(v), "max_cfs": max(v), "zero_days": sum(1 for x in v if x == 0),
                    "complete": len(v) >= COMPLETE_DAYS and dt.date(y, 9, 30) <= today} for y, v in sorted(wy.items())]
    months = [{"ym": k, "days": len(v), "mean_cfs": round(statistics.fmean(v), 2), "complete": len(v) == _days_in_month(int(k[:4]), int(k[5:7]))} for k, v in sorted(mo.items())]
    zero_idx = [i for i, x in enumerate(cfs) if x == 0]
    imin = min(range(len(cfs)), key=lambda i: cfs[i]) if cfs else None
    imax = max(range(len(cfs)), key=lambda i: cfs[i]) if cfs else None
    complete = [w for w in water_years if w["complete"]]
    return {
        "series": {"from": dates[0] if dates else None, "to": dates[-1] if dates else None, "days": len(dates), "duplicate_days_dropped": dup,
                   "approved_days": sum(1 for q in qual if q.endswith("A")), "provisional_days": sum(1 for q in qual if q.endswith("P")), "estimated_days": sum(1 for q in qual if q.startswith("e")),
                   "zero_days": len(zero_idx), "zero_years": sorted({dates[i][:4] for i in zero_idx}),
                   "first_zero": dates[zero_idx[0]] if zero_idx else None, "last_zero": dates[zero_idx[-1]] if zero_idx else None,
                   "min": {"cfs": cfs[imin], "date": dates[imin]} if imin is not None else None,
                   "max": {"cfs": cfs[imax], "date": dates[imax]} if imax is not None else None,
                   "latest": {"date": dates[-1], "cfs": cfs[-1], "status": "provisional" if qual[-1].endswith("P") else "approved", "estimated": qual[-1].startswith("e")} if dates else None,
                   "complete_water_years": len(complete),
                   "complete_water_year_span": [complete[0]["wy"], complete[-1]["wy"]] if complete else None,
                   "median_of_complete_water_year_means_cfs": round(statistics.median(w["mean_cfs"] for w in complete), 2) if complete else None,
                   "last_complete_water_year": complete[-1] if complete else None},
        "water_years": water_years,
        "months": months,
        "daily": {"dates": dates, "cfs": cfs, "q": qual},
    }


def build(download: bool = True, pause: float = 0.5) -> dict:
    cat, sp_sites = catalog(download)
    for no, why in EXTRA_SITES.items():
        if no in cat:
            cat[no]["included_because"] = why
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from build_water_county_coverage import Counties  # noqa: PLC0415
    cs = Counties()
    today = dt.date.today().isoformat()
    sites: list[dict] = []
    without: list[dict] = []
    checks: list[dict] = []
    for no, s in sorted(cat.items()):
        disch = [x for x in s["series"] if x["parm"] == PARAM]
        if not disch:
            without.append({"no": no, "name": s["name"], "parameters_published": sorted({x["parm"] for x in s["series"]})})
            continue
        listed = sorted((x for x in disch if x["stat"] == STAT_MEAN), key=lambda x: x["begin"])
        others = sorted({x["name"] for x in disch if x["stat"] != STAT_MEAN and x["name"]})
        # One request per site for its daily means: the daily collection answers every daily-mean series a site publishes
        # (San Solomon Springs has two, 1931–1965 and 2017 on), and records() orders them by the catalogue's windows.
        feats = daily_values(no, download) if listed else []
        recs = records(feats, [x["id"] for x in listed])
        if not recs:
            without.append({"no": no, "name": s["name"], "parameters_published": sorted({x["parm"] for x in s["series"]}), "note": "discharge listed but no daily MEAN series returned"})
            continue
        f = fold(recs)
        checks.append({"no": no, "catalog_mean_series": len(listed), "catalog_days": None, "days_read": f["series"]["days"],
                       "catalog_begin": min(x["begin"] for x in listed) if listed else None, "catalog_end": max(x["end"] for x in listed) if listed else None,
                       "read_from": f["series"]["from"], "read_to": f["series"]["to"]})
        sites.append({"no": no, "name": s["name"], "site_type": s.get("site_type") or "SP", "included_because": s.get("included_because") or "a spring site (SP) in USGS's Texas catalog with a daily discharge series",
                      "lat": s["lat"], "lon": s["lon"], "county": cs.at(s["lat"], s["lon"]), "huc": s["huc"], "alt_ft": s["alt_ft"], "alt_datum": s["alt_datum"],
                      "other_discharge_statistics_published": others, "catalog": [{k: x[k] for k in ("parm", "stat", "begin", "end", "count")} for x in listed], **f})
        if download:
            time.sleep(pause)
    totals = {"daily_values": sum(x["series"]["days"] for x in sites), "approved": sum(x["series"]["approved_days"] for x in sites), "provisional": sum(x["series"]["provisional_days"] for x in sites),
              "estimated": sum(x["series"]["estimated_days"] for x in sites), "zero_flow_days": sum(x["series"]["zero_days"] for x in sites),
              "complete_water_years": sum(x["series"]["complete_water_years"] for x in sites), "months": sum(len(x["months"]) for x in sites),
              "complete_months": sum(1 for x in sites for m in x["months"] if m["complete"])}
    meta = {
        "version": VERSION, "built": today, "retrieved": today,
        "publisher": "U.S. Geological Survey — Water Data OGC API (latest-daily, time-series-metadata, monitoring-locations, daily)",
        "catalog_url": CATALOG_URL, "series_url": SERIES_URL, "site_url": SITE_URL, "values_url": VALUES_URL,
        "public_evidence": "USGS's own API, read without a key; latest-daily names which Texas spring sites (site type SP) hold a daily-value series, time-series-metadata gives each series' window, and the daily collection returns each site's whole record",
        "sites_in_catalog_with_daily_values": sp_sites, "sites_with_daily_discharge": len(sites), "sites_without_discharge": without,
        "stream_typed_spring_sites": {no: why for no, why in EXTRA_SITES.items() if any(x["no"] == no for x in sites)},
        "parameter": f"{PARAM} discharge, cubic feet per second, the daily MEAN (statistic {STAT_MEAN}); a site's daily maximum and minimum series, and Barton Springs' 'observation at 12:00' series 1978–2000, are named per site and not kept",
        "qualifiers": QUALIFIERS,
        "counts": totals,
        "period": [min(x["series"]["from"] for x in sites), max(x["series"]["to"] for x in sites)] if sites else None,
        "what_a_value_is": "USGS's daily mean discharge at the spring's gauging point — where the spring's outflow is measured, which at some springs is a channel below several orifices; a zero is a measured day of no flow, and a day with no value is a day USGS published none (an absent day, never a zero)",
        "what_is_derived": {"water_year_mean": f"the mean of that water year's (October–September) daily means, complete when the water year has ended and at least {COMPLETE_DAYS} daily values went into it; the median of complete water years is the record's typical year",
                            "month_mean": "the mean of the month's daily means, complete only when every day of the month has a value",
                            "county": "by point in the county polygons"},
        "checks": {"per_site": checks, "rule": "the read span equals the span time-series-metadata gives the site's mean series (the metadata publishes no day count, so catalog_days is null)",
                   "duplicate_days_dropped": sum(x["series"]["duplicate_days_dropped"] for x in sites)},
        "is_not": "not water at any parcel, not a yield, not a recharge estimate, not an entitlement and not a finding about the aquifer under a parcel: regional evidence of the aquifer's condition at the gauged spring, read at render time by the springs line; the day-of-year climatology stays in flow_stats.json and the springs register in springs.json",
        "retention": "none needed — USGS site numbers, names and coordinates only",
        "series_at_site_rule": "one daily-mean series per site; where USGS lists a second discharge statistic it is named, never merged",
    }
    return {"meta": meta, "sites": sites}


def write(store: dict, out: str = OUT) -> None:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.open(out + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(store, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out + ".tmp", out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the raw cache only")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    store = build(download=not a.no_download)
    write(store, a.out)
    m = store["meta"]
    print(f"{m['sites_with_daily_discharge']} spring sites with daily discharge ({len(m['sites_without_discharge'])} listed without), {m['counts']['daily_values']:,} daily values {m['period']}, "
          f"{m['counts']['zero_flow_days']:,} zero-flow days, {m['counts']['complete_water_years']} complete water years → {a.out} ({os.path.getsize(a.out):,} bytes gzipped)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
