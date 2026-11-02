"""USGS field discharge measurements at every Texas spring site — the readings
USGS staff took on visits, 1894 on, which for all but the fifteen gauged
springs are the only discharge USGS has ever published for the spring.

The USGS Water Data OGC API's field-measurements collection is asked for
every discharge reading (parameter 00060) at a Texas site of type SP, ten
thousand features a page, following the API's own next links; the
latest-field-measurements collection is read as a check (its one row per
site must equal the newest reading in the full pull); and the
monitoring-locations collection gives each spring site its USGS name,
county, aquifer code, altitude and time zone.

    python3 platform/bulk/build_usgs_spring_measurements.py [--no-download] [--out PATH]

→ data/water/usgs_spring_measurements.json.gz: per measured site the
readings as parallel arrays (local date, local time where USGS filed one,
cubic feet per second as published, USGS's own rating of the measurement,
the observing procedure, approval status, the measurement's USGS id), a
summary (count, span, latest, median, low and high, observations of no
flow, readings by decade) and USGS's site attributes; the registered
springs without a reading listed by number. Raw pages are cached under
data/water/raw/usgs_spring_measurements/ (git-ignored, re-fetchable).

A field measurement is a discharge USGS measured at the spring on one
visit — a reading, not a continuous record, not a yield, not water at any
parcel and nothing about the aquifer under one; the springs line says so
each time it renders one. A value is kept exactly as USGS publishes it; a
value below zero, or above IMPLAUSIBLE_CFS, stays in the arrays, is named
in the site's flagged list and is left out of the summary statistics.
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
import urllib.request
import zoneinfo

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "usgs_spring_measurements.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "usgs_spring_measurements")
API = "https://api.waterdata.usgs.gov/ogcapi/v0/collections"
QUERY = "state_code=48&site_type_code=SP&parameter_code=00060&f=json&limit=10000"
MEASUREMENTS_URL = f"{API}/field-measurements/items?{QUERY}"
LATEST_URL = f"{API}/latest-field-measurements/items?{QUERY}"
SITES_URL = f"{API}/monitoring-locations/items?state_code=48&site_type_code=SP&f=json&limit=10000"
VERSION = "usgs-spring-measurements-1"
PARAM = "00060"
IMPLAUSIBLE_CFS = 10_000.0   # Comal Springs' record daily mean is 534 cfs; a field value above this, or below zero, is kept as published, flagged and left out of the statistics
ZONES = {"CST": "America/Chicago", "MST": "America/Denver"}
RATINGS = {"Excellent": "E", "Good": "G", "Fair": "F", "Poor": "P", "Unspecified": "U", "Unknown": "X"}
RATING_NAMES = {v: k for k, v in RATINGS.items()}
APPROVAL = {"Approved": "A", "Provisional": "P"}
COLUMNS = ("dates", "times", "cfs", "rated", "procedure", "approval", "ids")


def _get(url: str, tries: int = 4) -> bytes:
    last: Exception | None = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"}), timeout=300) as r:
                return r.read()
        except Exception as e:                            # noqa: BLE001
            last = e
            time.sleep(5 * 2 ** i)
    raise RuntimeError(f"{url}: {last}")


def _write_gz(path: str, body: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path + ".part", "wb", compresslevel=9) as fh:
        fh.write(body)
    os.replace(path + ".part", path)


def _read_gz(path: str) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def fetch(log=print) -> dict:
    """Every page of the measurements query (following next links), the latest-measurements page and the site list, cached gzipped under RAW."""
    for p in glob.glob(os.path.join(RAW, "field_measurements_page_*.json.gz")):
        os.remove(p)                                       # a refetch starts clean so a shorter pull cannot leave stale pages behind
    url, n = MEASUREMENTS_URL, 0
    while url:
        n += 1
        body = _get(url)
        d = json.loads(body)
        _write_gz(os.path.join(RAW, f"field_measurements_page_{n:04d}.json.gz"), body)
        nxt = next((ln["href"] for ln in d.get("links") or [] if ln.get("rel") == "next"), None)
        log(f"page {n}: {d.get('numberReturned')} features; next={'yes' if nxt else 'no'}")
        url = nxt
    _write_gz(os.path.join(RAW, "latest_field_measurements.json.gz"), _get(LATEST_URL))
    _write_gz(os.path.join(RAW, "monitoring_locations.json.gz"), _get(SITES_URL))
    manifest = {"retrieved": dt.date.today().isoformat(), "pages": n, "measurements_url": MEASUREMENTS_URL, "latest_url": LATEST_URL, "sites_url": SITES_URL}
    with open(os.path.join(RAW, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    return manifest


def load_raw() -> tuple[list[dict], list[dict], list[dict], dict]:
    """(measurement features, latest features, site features, manifest) from the cache."""
    pages = sorted(glob.glob(os.path.join(RAW, "field_measurements_page_*.json.gz")))
    if not pages:
        raise FileNotFoundError(f"no cached pages under {RAW}; run without --no-download")
    feats: list[dict] = []
    for p in pages:
        feats.extend(_read_gz(p).get("features") or [])
    latest = _read_gz(os.path.join(RAW, "latest_field_measurements.json.gz")).get("features") or []
    sites = _read_gz(os.path.join(RAW, "monitoring_locations.json.gz")).get("features") or []
    with open(os.path.join(RAW, "manifest.json"), encoding="utf-8") as fh:
        manifest = json.load(fh)
    return feats, latest, sites, manifest


STANDARD_OFFSET_H = {"America/Chicago": 6, "America/Denver": 7}   # hours behind UTC on standard time


def local_when(iso_utc: str, zone: str) -> tuple[str, str | None]:
    """(local date, local HH:MM or None) for a USGS time stamp. USGS files a date-only measurement at local midnight — under
    standard time for its older readings (06:00 UTC on Central) and daylight time for others (05:00 UTC) — so a stamp at
    exactly midnight on either clock is carried as a date only, the UTC stamp's own calendar date (midnight local falls on the
    same date as the stamp when the zone is behind UTC); any other stamp is converted with the tz database, daylight saving
    applied by its rules."""
    t = dt.datetime.fromisoformat(iso_utc)
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    t = t.astimezone(dt.timezone.utc)
    std = STANDARD_OFFSET_H[zone]
    if (t.minute, t.second) == (0, 0) and t.hour in (std, std - 1):
        return t.date().isoformat(), None
    loc = t.astimezone(zoneinfo.ZoneInfo(zone))
    return loc.date().isoformat(), loc.strftime("%H:%M")


def fold(features: list[dict], zone: str = "America/Chicago") -> dict:
    """One site's measurement features → parallel arrays sorted by time (a repeated measurement id counted once) and the summary."""
    seen: set[str] = set()
    rows: list[tuple] = []
    dup = 0
    for f in features:
        p = f["properties"]
        if f["id"] in seen:
            dup += 1
            continue
        seen.add(f["id"])
        if p.get("parameter_code") != PARAM or p.get("unit_of_measure") != "ft^3/s":
            raise ValueError(f"{f['id']}: not a discharge in ft^3/s ({p.get('parameter_code')}, {p.get('unit_of_measure')})")
        date, tod = local_when(p["time"], zone)
        proc = p.get("observing_procedure")
        rows.append((p["time"], date, tod, float(p["value"]), RATINGS[p.get("measurement_rated") or "Unspecified"], None if proc in (None, "None") else proc,
                     APPROVAL[p["approval_status"]], f["id"], p.get("measuring_agency")))
    rows.sort(key=lambda r: (r[0], r[7]))
    arrays = {"dates": [r[1] for r in rows], "times": [r[2] for r in rows], "cfs": [r[3] for r in rows], "rated": [r[4] for r in rows],
              "procedure": [r[5] for r in rows], "approval": [r[6] for r in rows], "ids": [r[7] for r in rows]}
    agencies = {i: r[8] for i, r in enumerate(rows) if r[8] and r[8] != "USGS"}
    flagged = [{"date": r[1], "cfs": r[3], "why": "below zero — not a discharge" if r[3] < 0 else f"above {IMPLAUSIBLE_CFS:,.0f} cfs — beyond any Texas spring"} for r in rows if r[3] < 0 or r[3] > IMPLAUSIBLE_CFS]
    ok = [r for r in rows if 0 <= r[3] <= IMPLAUSIBLE_CFS]
    summary: dict = {"n": len(rows), "from": rows[0][1] if rows else None, "to": rows[-1][1] if rows else None, "years": len({r[1][:4] for r in rows}),
                     "latest": ({"date": rows[-1][1], "cfs": rows[-1][3], "rated": rows[-1][4], "procedure": rows[-1][5], "approval": rows[-1][6]} if rows else None),
                     "zero_observations": sum(1 for r in rows if r[3] == 0), "observed_zero_flow_procedure": sum(1 for r in rows if r[5] == "Observed Zero Flow"),
                     "estimated": sum(1 for r in rows if r[5] == "Estimated"), "provisional": sum(1 for r in rows if r[6] == "P"),
                     "by_decade": {}, "flagged": flagged, "in_statistics": len(ok), "duplicate_ids_dropped": dup}
    for r in rows:
        k = str(int(r[1][:4]) // 10 * 10)
        summary["by_decade"][k] = summary["by_decade"].get(k, 0) + 1
    if ok:
        summary["median_cfs"] = round(statistics.median(r[3] for r in ok), 3)
        lo = min(ok, key=lambda r: (r[3], r[0]))
        hi = max(ok, key=lambda r: (r[3], -dt.datetime.fromisoformat(r[0]).timestamp()))
        summary["min"] = {"cfs": lo[3], "date": lo[1]}
        summary["max"] = {"cfs": hi[3], "date": hi[1]}
        zeros = [r for r in ok if r[3] == 0]
        if zeros:
            summary["zero_span"] = [zeros[0][1], zeros[-1][1]]
    return {"measurements": arrays, "summary": summary, "agencies_other_than_usgs": agencies}


def _site_row(p: dict, geom: dict) -> dict:
    county = (p.get("county_name") or "").replace(" County", "").strip() or None
    lon, lat = geom["coordinates"][0], geom["coordinates"][1]
    return {"no": p["monitoring_location_number"], "name": p["monitoring_location_name"], "lat": lat, "lon": lon, "county": county, "county_cd": p.get("county_code"),
            "huc": p.get("hydrologic_unit_code"), "aquifer_cd": p.get("aquifer_code"), "national_aquifer_cd": p.get("national_aquifer_code"),
            "alt_ft": p.get("altitude"), "alt_datum": p.get("vertical_datum"), "position_accuracy": p.get("horizontal_positional_accuracy"),
            "time_zone": p.get("time_zone_abbreviation"), "daylight_savings": p.get("uses_daylight_savings")}


def build(download: bool = True, log=print) -> dict:
    manifest = fetch(log) if download else None
    feats, latest, site_feats, manifest = load_raw()
    sites_by = {f["properties"]["id"]: f for f in site_feats}
    by_site: dict[str, list[dict]] = {}
    for f in feats:
        by_site.setdefault(f["properties"]["monitoring_location_id"], []).append(f)
    missing = sorted(set(by_site) - set(sites_by))
    if missing:
        raise RuntimeError(f"{len(missing)} measured sites absent from the site list: {missing[:5]}")
    latest_by = {f["properties"]["monitoring_location_id"]: f["properties"] for f in latest}
    sites: list[dict] = []
    latest_agree = latest_disagree = 0
    for sid, fs in sorted(by_site.items()):
        sp = sites_by[sid]["properties"]
        zone = ZONES[sp["time_zone_abbreviation"]]                # KeyError on a zone this builder has not been told about, by design
        f = fold(fs, zone)
        row = {**_site_row(sp, sites_by[sid]["geometry"]), **f}
        lp = latest_by.get(sid)
        newest = max(fs, key=lambda x: x["properties"]["time"])["properties"]
        if lp and lp["time"] == newest["time"] and float(lp["value"]) == float(newest["value"]):
            latest_agree += 1
        else:
            latest_disagree += 1
            row["latest_check"] = {"latest_collection": {"time": lp["time"], "value": lp["value"]} if lp else None, "newest_in_pull": {"time": newest["time"], "value": newest["value"]}}
        sites.append(row)
    unmeasured = sorted(sites_by[s]["properties"]["monitoring_location_number"] for s in set(sites_by) - set(by_site))
    all_rows = [(s, i) for s in sites for i in range(s["summary"]["n"])]
    by_decade: dict[str, int] = {}
    for s in sites:
        for k, v in s["summary"]["by_decade"].items():
            by_decade[k] = by_decade.get(k, 0) + v
    counts = {"measurements": len(all_rows), "sites_measured": len(sites), "sites_registered": len(sites_by), "sites_unmeasured": len(unmeasured),
              "counties_with_a_measured_spring": len({s["county"] for s in sites if s["county"]}),
              "zero_observations": sum(s["summary"]["zero_observations"] for s in sites), "observed_zero_flow_procedure": sum(s["summary"]["observed_zero_flow_procedure"] for s in sites),
              "estimated": sum(s["summary"]["estimated"] for s in sites), "provisional": sum(s["summary"]["provisional"] for s in sites),
              "flagged": sum(len(s["summary"]["flagged"]) for s in sites), "duplicate_ids_dropped": sum(s["summary"]["duplicate_ids_dropped"] for s in sites),
              "sites_with_one_reading": sum(1 for s in sites if s["summary"]["n"] == 1), "sites_with_10_or_more": sum(1 for s in sites if s["summary"]["n"] >= 10),
              "sites_with_a_reading_since_2020": sum(1 for s in sites if (s["summary"]["to"] or "") >= "2020-01-01"),
              "by_rating": {RATING_NAMES[k]: sum(s["measurements"]["rated"].count(k) for s in sites) for k in RATING_NAMES},
              "by_procedure": {}, "by_decade": dict(sorted(by_decade.items())),
              "readings_by_another_agency": sum(len(s["agencies_other_than_usgs"]) for s in sites)}
    for s in sites:
        for pr in s["measurements"]["procedure"]:
            k = pr or "(none stated)"
            counts["by_procedure"][k] = counts["by_procedure"].get(k, 0) + 1
    counts["by_procedure"] = dict(sorted(counts["by_procedure"].items(), key=lambda kv: -kv[1]))
    dates = [d for s in sites for d in s["measurements"]["dates"]]
    meta = {
        "version": VERSION, "built": dt.date.today().isoformat(), "retrieved": manifest["retrieved"],
        "publisher": "U.S. Geological Survey, Water Data OGC API — field-measurements, latest-field-measurements and monitoring-locations collections",
        "urls": {"measurements": MEASUREMENTS_URL, "latest": LATEST_URL, "sites": SITES_URL},
        "public_evidence": "USGS's own API, read without a key; the query names Texas (state_code 48), the spring site type (SP) and discharge (00060), and every page is followed by the API's own next link",
        "pages_read": manifest["pages"],
        "parameter": f"{PARAM} discharge, cubic feet per second, as USGS publishes each reading",
        "columns": list(COLUMNS),
        "legend": {"rated": RATING_NAMES, "approval": {v: k for k, v in APPROVAL.items()},
                   "procedure": "USGS's observing procedure for the reading as it names it ('Observed Zero Flow', 'Estimated', 'Mid-section', 'Acoustic Doppler Current Profiler', 'Flume' …); null where USGS states none",
                   "times": "local time (the site's own zone, daylight saving applied by the tz database) where USGS filed one; null where the stamp sits at exactly midnight on the zone's standard or daylight clock, which is how USGS's date-only measurements arrive (its older readings at midnight standard time, others at midnight daylight time)",
                   "dates": "the local date of the reading: the stamp's own calendar date for a date-only reading, else the tz-database conversion of USGS's UTC stamp with the site's zone"},
        "counts": counts, "period": [min(dates), max(dates)] if dates else None,
        "unmeasured_sites": unmeasured,
        "checks": {"latest_collection_agrees_with_newest_reading": latest_agree, "latest_collection_disagrees": latest_disagree,
                   "rule": "the latest-field-measurements row for each site carries the same time stamp and value as the newest reading in the full pull; every measured site is in the site list; every reading is discharge in ft^3/s; a repeated measurement id is counted once",
                   "implausible_rule": f"a value below zero or above {IMPLAUSIBLE_CFS:,.0f} cfs is kept as published in the arrays, named in the site's flagged list and left out of the site's median, low and high"},
        "what_a_value_is": "a discharge USGS measured at the spring on one visit, in cubic feet per second, with USGS's own rating of the measurement (Excellent to Poor, or none), its observing procedure and approval status; a zero is a visit at which no flow was observed (where USGS's procedure says 'Observed Zero Flow') or a zero USGS published under another procedure — both carried as zero, the procedure kept",
        "what_is_derived": {"summary": "count, span, distinct years, the latest reading, the median, the lowest and highest reading with their dates (the earliest date on a tie for the low, the latest for the high), zero observations and their span, readings by decade",
                            "county": "USGS's own county for the site (monitoring-locations county_name), not a point-in-polygon here",
                            "local date and time": "USGS's UTC stamp converted with the site's time zone"},
        "is_not": "not a continuous record (the fifteen gauged springs' daily means stay in spring_flow.json.gz), not a yield, not water at any parcel, not a recharge estimate, not an entitlement and nothing about the aquifer under a parcel; a reading in 1936 says what USGS found in 1936 and nothing about today",
        "retention": "none needed — USGS site numbers, names, coordinates and measurement ids only",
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
    c = store["meta"]["counts"]
    print(f"{c['measurements']:,} field discharge measurements at {c['sites_measured']:,} of {c['sites_registered']:,} registered Texas spring sites ({c['counties_with_a_measured_spring']} counties), "
          f"{store['meta']['period']}, {c['zero_observations']:,} zero readings, {c['flagged']} flagged, latest-collection agreement {store['meta']['checks']['latest_collection_agrees_with_newest_reading']}/{c['sites_measured']} → {a.out} ({os.path.getsize(a.out):,} bytes gzipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
