#!/usr/bin/env python3
"""
Batch-enrich a parcel CSV with Census growth — scales to a whole county.

Per-parcel API calls don't scale (50k parcels = 50k calls). This does the whole
county in ~4 calls + one local spatial join:
  1. county census-tract boundaries      (TIGERweb, 1 call)
  2. median household income per tract    (ACS bulk, 1 call)
  3. county 5-yr population growth         (ACS, 2 calls)
  4. spatial-join parcels -> tract, locally (geopandas)
then computes `growth_score` (0-100) + `area_income` per parcel — the same
growth signal as scoring/enrich_parcels.py, but at scale.

FEMA flood is left to enrich_parcels.py (per-point) or a future batch polygon
join; growth is the higher-value signal and the one that scales cleanly here.

Usage:
    python scoring/enrich_batch.py burnet_full.csv --state 48 --county 053 \
        --census-key YOUR_KEY --out burnet_enriched.csv

Input CSV needs lat/lon columns. Requires: geopandas, requests
(get a free Census key at https://api.census.gov/data/key_signup.html).
"""

from __future__ import annotations

import argparse
import os

import geopandas as gpd
import pandas as pd
import requests

ACS_CURR, ACS_PREV = 2022, 2017
TIGER = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
         "Tracts_Blocks/MapServer/0/query")
ACS = "https://api.census.gov/data/{year}/acs/acs5"


def fetch_tracts(state, county):
    params = {"where": f"STATE='{state}' AND COUNTY='{county}'",
              "outFields": "GEOID", "returnGeometry": "true",
              "outSR": "4326", "f": "geojson"}
    r = requests.get(TIGER, params=params, timeout=90)
    r.raise_for_status()
    return gpd.GeoDataFrame.from_features(r.json()["features"], crs=4326)


def acs(year, field, where, key):
    params = {"get": field, **where, "key": key}
    r = requests.get(ACS.format(year=year), params=params, timeout=90)
    return r.json()


def tract_incomes(state, county, key):
    rows = acs(ACS_CURR, "B19013_001E",
               {"for": "tract:*", "in": f"state:{state} county:{county}"}, key)
    header, out = rows[0], {}
    for row in rows[1:]:
        d = dict(zip(header, row))
        geoid = d["state"] + d["county"] + d["tract"]
        try:
            v = float(d["B19013_001E"])
            out[geoid] = v if v >= 0 else None
        except (TypeError, ValueError):
            out[geoid] = None
    return out


def county_pop_growth(state, county, key):
    def pop(year):
        rows = acs(year, "B01003_001E", {"for": f"county:{county}", "in": f"state:{state}"}, key)
        return float(rows[1][0])
    try:
        cur, prev = pop(ACS_CURR), pop(ACS_PREV)
        return (cur - prev) / prev * 100 if prev else None
    except Exception:
        return None


def growth_score(county_growth, income):
    base = 35
    g = max(0, min(50, (county_growth or 0) * 4))
    i = max(0, min(30, ((income or 40000) - 40000) / 80000 * 30))
    return round(max(0, min(100, base + g + i)), 1)


def find_col(df, *names):
    low = {c.lower(): c for c in df.columns}
    for n in names:
        if n in low:
            return low[n]
    return None


def main():
    ap = argparse.ArgumentParser(description="Batch-enrich a county parcel CSV with Census growth.")
    ap.add_argument("csv", help="Parcel CSV with lat/lon columns")
    ap.add_argument("--state", required=True, help="State FIPS, e.g. 48 (Texas)")
    ap.add_argument("--county", required=True, help="County FIPS, e.g. 053 (Burnet)")
    ap.add_argument("--census-key", help="Free Census API key (or set CENSUS_API_KEY)")
    ap.add_argument("--out", required=True, help="Output enriched CSV")
    args = ap.parse_args()

    key = args.census_key or os.getenv("CENSUS_API_KEY")
    if not key:
        raise SystemExit("A Census key is required: --census-key or CENSUS_API_KEY "
                         "(free: https://api.census.gov/data/key_signup.html)")

    df = pd.read_csv(args.csv)
    latc, lonc = find_col(df, "lat", "latitude", "y"), find_col(df, "lon", "lng", "longitude", "x")
    if not latc or not lonc:
        raise SystemExit("Input needs lat/lon columns.")

    print(f"parcels: {len(df):,}")
    print("fetching tract boundaries + incomes + county growth...")
    tracts = fetch_tracts(args.state, args.county)
    incomes = tract_incomes(args.state, args.county, key)
    cg = county_pop_growth(args.state, args.county, key)
    print(f"  tracts: {len(tracts)}   county 5-yr pop growth: "
          f"{cg:.1f}%" if cg is not None else "  county growth: n/a")

    gdf = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(pd.to_numeric(df[lonc], errors="coerce"),
                                        pd.to_numeric(df[latc], errors="coerce")),
        crs=4326)
    joined = gpd.sjoin(gdf, tracts[["GEOID", "geometry"]], how="left", predicate="within")
    joined = joined[~joined.index.duplicated(keep="first")]  # points on a border

    joined["area_income"] = joined["GEOID"].map(incomes)
    joined["growth_score"] = joined["area_income"].map(lambda inc: growth_score(cg, inc))

    out = joined.drop(columns=["geometry", "index_right", "GEOID"], errors="ignore")
    out.to_csv(args.out, index=False)
    matched = joined["area_income"].notna().sum()
    print(f"enriched {len(out):,} parcels -> {args.out}  (tract income matched: {matched:,})")


if __name__ == "__main__":
    main()
