#!/usr/bin/env python3
"""
Enrich a parcel file with FEMA flood zone + Census growth — from free sources.

Adds the two signals StratMap (and bare CAD rolls) lack, using only public,
no-key APIs — the same enrichment you'd otherwise pay Regrid for:

  * fema_flood_zone  — FEMA National Flood Hazard Layer at the parcel point
  * growth_score     — 0–100 from Census: county 5-yr population growth
                       + tract median household income (development desirability)
  * area_income      — tract median household income (context)

Output is an enriched CSV that scoring/score_parcels.py reads directly
(it already consumes `fema_flood_zone` and `growth_score`).

Input: a CSV with lat/lon columns (Regrid has lat,lon) OR a GeoJSON (a parcel
centroid is used). Coordinates are required — that's how we look up flood/tract.

Usage:
    python scoring/enrich_parcels.py parcels.csv --out parcels_enriched.csv
    python scoring/enrich_parcels.py stratmap_burnet.geojson --out enriched.csv
    python scoring/enrich_parcels.py parcels.csv --out enriched.csv --no-fema

Requires: pip install -r connectors/requirements.txt   (requests)
Note: run from a normal network. FEMA's endpoint may be blocked on some
corporate/proxy networks; use --no-fema there and the rest still works.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time

import requests

FEMA_URL = "https://hazards.fema.gov/gis/nfhl/rest/services/public/NFHL/MapServer/28/query"
GEOCODER = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
ACS = "https://api.census.gov/data/{year}/acs/acs5"
ACS_CURR, ACS_PREV = 2022, 2017      # 5-year population growth window

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "acre-ai/0.1 (parcel enrichment)"})


# ---- coordinate extraction ---------------------------------------------------
def latlon_from_row(row_l):
    def g(*keys):
        for k in keys:
            if row_l.get(k) not in (None, ""):
                try:
                    return float(row_l[k])
                except ValueError:
                    return None
        return None
    return g("lat", "latitude", "y"), g("lon", "lng", "longitude", "x")


def centroid(geom):
    """Rough centroid of a GeoJSON geometry (average of coordinates)."""
    xs, ys = [], []

    def walk(c):
        if isinstance(c, (list, tuple)):
            if c and isinstance(c[0], (int, float)):
                xs.append(c[0]); ys.append(c[1])
            else:
                for x in c:
                    walk(x)
    walk((geom or {}).get("coordinates"))
    if not xs:
        return None, None
    return sum(ys) / len(ys), sum(xs) / len(xs)


# ---- lookups (cached) --------------------------------------------------------
def fema_zone(lat, lon, timeout=30):
    try:
        r = SESSION.get(FEMA_URL, params={
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint",
            "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
            "outFields": "FLD_ZONE", "returnGeometry": "false", "f": "json",
        }, timeout=timeout)
        feats = r.json().get("features", [])
        return feats[0]["attributes"].get("FLD_ZONE") if feats else "X"
    except Exception:
        return None


def geocode_tract(lat, lon, cache, timeout=30):
    key = (round(lat, 3), round(lon, 3))
    if key in cache:
        return cache[key]
    out = (None, None, None)
    try:
        r = SESSION.get(GEOCODER, params={
            "x": lon, "y": lat, "benchmark": "Public_AR_Current",
            "vintage": "Current_Current", "format": "json",
        }, timeout=timeout)
        tr = r.json()["result"]["geographies"].get("Census Tracts", [])
        if tr:
            t = tr[0]
            out = (t.get("STATE"), t.get("COUNTY"), t.get("TRACT"))
    except Exception:
        pass
    cache[key] = out
    return out


def acs_value(year, get_field, where, api_key=None, timeout=30):
    params = {"get": get_field, **where}
    if api_key:
        params["key"] = api_key
    try:
        r = SESSION.get(ACS.format(year=year), params=params, timeout=timeout)
        rows = r.json()          # HTML error (e.g. missing key) raises -> None
        v = float(rows[1][0])
        return v if v >= 0 else None
    except Exception:
        return None


def tract_income(state, county, tract, cache, api_key):
    ckey = (state, county, tract)
    if ckey in cache:
        return cache[ckey]
    val = acs_value(ACS_CURR, "B19013_001E",
                    {"for": f"tract:{tract}", "in": f"state:{state} county:{county}"}, api_key)
    cache[ckey] = val
    return val


def county_pop_growth(state, county, cache, api_key):
    ckey = (state, county)
    if ckey in cache:
        return cache[ckey]
    cur = acs_value(ACS_CURR, "B01003_001E", {"for": f"county:{county}", "in": f"state:{state}"}, api_key)
    prev = acs_value(ACS_PREV, "B01003_001E", {"for": f"county:{county}", "in": f"state:{state}"}, api_key)
    growth = ((cur - prev) / prev * 100) if (cur and prev) else None
    cache[ckey] = growth
    return growth


def growth_score(county_growth, income):
    """0–100: county population momentum + tract income (development desirability)."""
    base = 35
    growth_pts = max(0, min(50, (county_growth or 0) * 4))
    income_pts = max(0, min(30, ((income or 40000) - 40000) / 80000 * 30))
    return round(max(0, min(100, base + growth_pts + income_pts)), 1)


# ---- driver ------------------------------------------------------------------
def load(path):
    """Return (rows, get_latlon) where rows are dicts of the source columns."""
    if path.lower().endswith(".geojson") or path.lower().endswith(".json"):
        data = json.load(open(path, encoding="utf-8-sig"))
        feats = data.get("features", [])
        rows = []
        for f in feats:
            props = dict(f.get("properties") or {})
            lat, lon = centroid(f.get("geometry"))
            props["_lat"], props["_lon"] = lat, lon
            rows.append(props)
        return rows, lambda r: (r.get("_lat"), r.get("_lon"))
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    return rows, lambda r: latlon_from_row({k.lower(): v for k, v in r.items()})


def main():
    ap = argparse.ArgumentParser(description="Enrich parcels with FEMA flood + Census growth.")
    ap.add_argument("infile", help="Parcel CSV (with lat/lon) or GeoJSON")
    ap.add_argument("--out", required=True, help="Output enriched CSV")
    ap.add_argument("--census-key", help="Free Census API key (or set CENSUS_API_KEY). "
                    "Get one at https://api.census.gov/data/key_signup.html")
    ap.add_argument("--no-fema", action="store_true", help="Skip FEMA (e.g. if blocked on your network)")
    ap.add_argument("--sleep", type=float, default=0.2, help="Delay between API calls (politeness)")
    args = ap.parse_args()

    api_key = args.census_key or os.getenv("CENSUS_API_KEY")
    if not api_key:
        print("Note: no Census key given — growth needs one (free, 2 min at "
              "https://api.census.gov/data/key_signup.html). Flood still works; "
              "growth will be left blank (scorer treats it as neutral).\n")

    rows, get_ll = load(args.infile)
    tract_cache, income_cache, growth_cache = {}, {}, {}
    n_flood = n_growth = 0

    for i, r in enumerate(rows, 1):
        lat, lon = get_ll(r)
        if lat is None or lon is None:
            r["fema_flood_zone"], r["growth_score"], r["area_income"] = "", "", ""
            continue

        if not args.no_fema:
            fz = fema_zone(lat, lon)
            r["fema_flood_zone"] = fz or ""
            if fz:
                n_flood += 1

        state, county, tract = geocode_tract(lat, lon, tract_cache)
        inc = tract_income(state, county, tract, income_cache, api_key) if tract else None
        cg = county_pop_growth(state, county, growth_cache, api_key) if county else None
        r["area_income"] = int(inc) if inc else ""
        if inc is not None or cg is not None:
            r["growth_score"] = growth_score(cg, inc)
            n_growth += 1
        else:
            r["growth_score"] = ""

        if i % 25 == 0:
            print(f"  ...{i}/{len(rows)}")
        time.sleep(args.sleep)

    r0 = rows[0] if rows else {}
    extra = ["fema_flood_zone", "growth_score", "area_income"]
    fields = [c for c in r0.keys() if c not in ("_lat", "_lon") and c not in extra] + extra
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)

    print(f"\nEnriched {len(rows)} parcels -> {args.out}")
    print(f"  flood zone set: {n_flood}   growth score set: {n_growth}")
    if not args.no_fema and n_flood == 0:
        print("  (FEMA returned nothing — likely blocked on this network; re-run elsewhere or use --no-fema)")


if __name__ == "__main__":
    main()
