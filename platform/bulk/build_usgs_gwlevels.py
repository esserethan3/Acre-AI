"""USGS groundwater-level observations in Texas (USGS-measured sites) →
data/water/usgs_gwlevels.json.

Source: the USGS Water Data OGC API, https://api.waterdata.usgs.gov/ogcapi/v0
— collections `monitoring-locations` (site_type_code GW, agency_code USGS,
state_code 48) and `field-measurements` (parameter_code 72019, depth to
water in feet below land surface). Pulled county by county (the 254
county codes from the boundary file), each county's answer summarised in
memory and cached as a compact per-county file under
data/water/raw/usgs_gw/<fips>.json with the fetch time and counts, so the
pull is resumable and re-runnable. Rows submitted to USGS by TWDB (agency
TX001) are TWDB's own and already held in the GWDB store; they are not
pulled here. Sites whose USGS local name carries a Texas state well
number (e.g. YD-58-58-301 → 5858301) are cross-referenced to the GWDB
wells table so the two stores are never counted as independent evidence
for the same hole.

Per site: coordinates, county, USGS national and local aquifer codes,
constructed depth, number of measurements, first and last dates, the
latest depth to water, and annual medians of depth to water. A
measurement is a field reading on a date at a well; the store never
says what the water does today or under any parcel. The site line says
so.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import statistics
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "usgs_gw")
OUT = os.path.join(ROOT, "data", "water", "usgs_gwlevels.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
GWDB_WELLS = os.path.join(ROOT, "data", "gwdb", "wells.parquet")
API = "https://api.waterdata.usgs.gov/ogcapi/v0/collections"
PARAM = "72019"
VERSION = "usgs-gwlevels-1"
PAUSE_S = 1.0
SWN_RE = re.compile(r"^[A-Z]{2}-(\d\d)-(\d\d)-(\d)(\d\d)(?![\d-])")


def _get(url: str, params: dict | None = None, tries: int = 4):
    import requests
    last: Exception = RuntimeError(f"no attempt made at {url}")
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=180, headers={"User-Agent": "acre-ai water research (python-requests)"})
            if r.status_code == 200:
                return r.json()
            last = RuntimeError(f"{r.status_code} {r.text[:200]}")
        except Exception as e:                       # noqa: BLE001 — retried, then raised
            last = e
        time.sleep(2 ** i)
    raise last


def _items(collection: str, params: dict) -> list:
    """Every feature of a query, following the API's next links."""
    out = []
    url, p = f"{API}/{collection}/items", dict(params, f="json", limit=10000)
    while url:
        d = _get(url, p)
        out.extend(d.get("features") or [])
        nxt = [l.get("href") for l in d.get("links") or [] if l.get("rel") == "next"]
        url, p = (nxt[0], None) if nxt else (None, None)
    return out


def counties() -> list[tuple[str, str]]:
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    return sorted((f["properties"]["fips"], f["properties"]["name"]) for f in feats)


def swn_of(name) -> str | None:
    m = SWN_RE.match(str(name or "").strip().upper())
    return "".join(m.groups()) if m else None


def summarise(sites: list, meas: list) -> list[dict]:
    """Per-site summaries from the API's site and measurement features."""
    by = {}
    for f in sites:
        p = f.get("properties") or {}
        g = (f.get("geometry") or {}).get("coordinates") or [None, None]
        by[p.get("id")] = {"id": p.get("id"), "name": p.get("monitoring_location_name"), "swn": swn_of(p.get("monitoring_location_name")),
                           "lat": g[1], "lon": g[0], "aquifer_code": p.get("national_aquifer_code"), "local_aquifer_code": p.get("aquifer_code"),
                           "depth_ft": p.get("well_constructed_depth") or p.get("hole_constructed_depth"), "obs": []}
    for f in meas:
        p = f.get("properties") or {}
        sid = p.get("monitoring_location_id")
        if not sid or not str(sid).startswith("USGS-"):
            continue
        try:
            v = float(p.get("value", ""))
        except (TypeError, ValueError):
            continue
        if (p.get("unit_of_measure") or "ft") != "ft":
            continue
        t = str(p.get("time") or "")[:10]
        if not t:
            continue
        by.setdefault(sid, {"id": sid, "name": None, "swn": None, "lat": None, "lon": None, "aquifer_code": None, "local_aquifer_code": None, "depth_ft": None, "obs": []})
        by[sid]["obs"].append((t, v, p.get("approval_status")))
    out = []
    for s in by.values():
        obs = sorted(s.pop("obs"))
        if not obs or s["lat"] is None:
            continue
        years = {}
        for t, v, _ in obs:
            years.setdefault(t[:4], []).append(v)
        s.update({"n": len(obs), "first": obs[0][0], "last": obs[-1][0], "latest_ft": obs[-1][1], "latest_date": obs[-1][0],
                  "approved": sum(1 for o in obs if o[2] == "Approved"), "medians": {y: round(statistics.median(v), 2) for y, v in sorted(years.items())}})
        out.append(s)
    return out


def fetch(limit=None, pause=PAUSE_S, only=None) -> int:
    os.makedirs(RAW, exist_ok=True)
    n = 0
    for fips, name in counties():
        if only and name not in only:
            continue
        path = os.path.join(RAW, f"{fips}.json")
        if os.path.exists(path):
            continue
        if limit is not None and n >= limit:
            break
        cc = fips[2:]
        sites = _items("monitoring-locations", {"state_code": "48", "county_code": cc, "site_type_code": "GW", "agency_code": "USGS"})
        meas = _items("field-measurements", {"state_code": "48", "county_code": cc, "parameter_code": PARAM})
        summ = summarise(sites, meas)
        rec = {"fips": fips, "county": name, "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "sites_listed": len(sites),
               "measurement_features": len(meas), "tx001_rows_skipped": sum(1 for f in meas if str((f.get("properties") or {}).get("monitoring_location_id", "")).startswith("TX001")),
               "sites": summ}
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(rec, fh, separators=(",", ":"))
        os.replace(path + ".tmp", path)
        n += 1
        print(f"  {name} ({fips}): {len(sites)} USGS sites listed, {len(meas)} measurement rows, {len(summ)} sites with readings", flush=True)
        time.sleep(pause)
    return n


def _gwdb_wells() -> set[str]:
    if not os.path.exists(GWDB_WELLS):
        return set()
    import pyarrow.parquet as pq
    return set(pq.read_table(GWDB_WELLS, columns=["well"]).column("well").to_pylist())


def build(out_path: str = OUT) -> dict:
    gw = _gwdb_wells()
    sites, per_county, fetched = [], {}, {}
    for fn in sorted(os.listdir(RAW)) if os.path.exists(RAW) else []:
        if not fn.endswith(".json"):
            continue
        with open(os.path.join(RAW, fn), encoding="utf-8") as fh:
            rec = json.load(fh)
        fetched[rec["county"]] = rec["fetched"]
        per_county[rec["county"]] = len(rec["sites"])
        for s in rec["sites"]:
            s = dict(s, county=rec["county"], in_gwdb=bool(s.get("swn") and s["swn"] in gw))
            sites.append(s)
    sites.sort(key=lambda s: s["id"])
    dates = [s["last"] for s in sites]
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "source": "USGS Water Data OGC API — monitoring-locations (GW, agency USGS) and field-measurements (parameter 72019, depth to water)",
            "source_url": API, "parameter": PARAM, "units": "feet below land surface", "counties_fetched": len(per_county), "sites": len(sites),
            "measurements": sum(s["n"] for s in sites), "in_gwdb": sum(1 for s in sites if s["in_gwdb"]), "with_swn": sum(1 for s in sites if s.get("swn")),
            "latest_reading": max(dates) if dates else None, "earliest_reading": min(s["first"] for s in sites) if sites else None,
            "fetched": {"first": min(fetched.values()) if fetched else None, "last": max(fetched.values()) if fetched else None},
            "note": ("USGS-measured depth-to-water readings at USGS groundwater sites in Texas, summarised per site (count, first and last dates, latest reading, annual medians). "
                     "Rows TWDB submitted to USGS (agency TX001) are not pulled — they are TWDB's own and live in the GWDB store; sites whose USGS name carries a state well number are flagged "
                     "in_gwdb when the GWDB wells table holds it. A reading is a field measurement on a date at a well: not today's water level, not this parcel's, not a yield or a supply. "
                     "Read at render time by the usgs_groundwater line through usgsgw.py.")}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "sites": sites}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(sites)} sites in {len(per_county)} counties, {meta['measurements']:,} readings, {meta['in_gwdb']} also in the GWDB")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--counties", help="comma-separated names")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch(a.limit, only=set(a.counties.split(",")) if a.counties else None)
    if a.build:
        build()
    if not (a.fetch or a.build):
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
