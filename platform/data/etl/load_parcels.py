#!/usr/bin/env python3
"""
Load a parcels GeoJSON file into the `parcels` table.

Designed for the official free exports — e.g. the Travis County GIS Open Data
Hub (https://tnr-traviscountytx.opendata.arcgis.com/), which lets you download
the Parcels layer as GeoJSON — or TNRIS StratMap parcels.

Two steps:

  1. Inspect the file to see what columns it actually has:
         python data/etl/load_parcels.py --inspect path/to/parcels.geojson

  2. Set FIELD_MAP below to match those columns, then load:
         python data/etl/load_parcels.py path/to/parcels.geojson --county Travis

Connection comes from the same env vars as docker-compose (.env), defaulting to
the local stack. Make sure the DB is up first: `docker compose up -d`.

Requires: pip install -r connectors/requirements.txt   (psycopg2-binary)

Notes:
  * GeoJSON coordinates are WGS84 (EPSG:4326); the parcels.geometry column is
    NAD83 (4269), so geometries are transformed on insert.
  * Loading is idempotent on `geoid` (re-running updates instead of duplicating),
    so you MUST map a column that uniquely identifies each parcel to `geoid`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

# --- Field mapping -----------------------------------------------------------
# Left = column in the `parcels` table. Right = candidate property names in the
# GeoJSON (first one found wins, case-insensitive). Run --inspect first, then
# fix these to match your file. `geoid` is required and must be unique.
# Candidates are matched case-insensitively; the first one present wins.
# Regrid's standardized column names are listed FIRST so a Regrid export loads
# with no editing; the later names cover TNRIS / county appraisal exports.
FIELD_MAP = {
    "geoid":             ["parcelnumb", "ll_uuid", "GEOID", "PROP_ID", "PROPID", "PARCEL_ID", "OBJECTID"],
    "county":            ["county", "COUNTY", "CAD"],
    "owner_name":        ["owner", "OWNER_NAME", "OWNER", "NAME_CARE"],
    "owner_address":     ["mail_address3", "mailadd", "OWNER_ADDR", "MAIL_ADDR", "OWNER_ADDRESS"],
    "acres":             ["ll_gisacre", "gisacre", "deededacres", "gis_area", "legal_area", "ACRES", "GIS_ACRES", "LEGAL_ACRE"],
    "land_value":        ["landval", "land_value", "LAND_VAL", "MKT_LAND"],
    "improvement_value": ["improvval", "imp_value", "IMP_VAL", "IMPROVEMENT_VALUE", "MKT_IMP"],
    "total_value":       ["parval", "mkt_value", "MKT_VAL", "TOTAL_VALUE", "MARKET_VAL", "APPR_VAL"],
    "last_sale_date":    ["saledate", "SALE_DATE", "DEED_DATE"],
    "last_sale_price":   ["saleprice", "SALE_PRICE", "SALE_AMT"],
}


def db_connect():
    import psycopg2  # imported here so --inspect works without the DB driver
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "texas_land_gis"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "postgres"),
    )


def load_features(path):
    with open(path) as f:
        data = json.load(f)
    feats = data.get("features")
    if not feats:
        sys.exit(f"No 'features' found in {path} — is it a GeoJSON FeatureCollection?")
    return feats


def inspect(path):
    feats = load_features(path)
    props = feats[0].get("properties", {})
    geom = feats[0].get("geometry", {})
    print(f"{len(feats):,} features")
    print(f"geometry type: {geom.get('type')}")
    print("\nAvailable property columns:")
    for k in sorted(props):
        sample = props[k]
        print(f"  {k:<24} e.g. {sample!r}")
    print("\nSet FIELD_MAP at the top of this script to match the columns above.")


def pick(props_lower, candidates):
    for c in candidates:
        if c.lower() in props_lower:
            return props_lower[c.lower()]
    return None


def load(path, county_override=None):
    import psycopg2.extras
    feats = load_features(path)

    rows, skipped = [], 0
    for feat in feats:
        props = feat.get("properties") or {}
        props_lower = {k.lower(): v for k, v in props.items()}
        values = {col: pick(props_lower, cands) for col, cands in FIELD_MAP.items()}

        if not values.get("geoid"):
            skipped += 1
            continue
        if county_override:
            values["county"] = county_override
        # Fill total_value from parts when the file doesn't carry it directly.
        if values.get("total_value") is None:
            land = values.get("land_value") or 0
            imp = values.get("improvement_value") or 0
            values["total_value"] = (land + imp) or None

        rows.append((values, json.dumps(feat.get("geometry"))))

    if not rows:
        sys.exit("No rows had a usable `geoid`. Run --inspect and fix FIELD_MAP.")

    conn = db_connect()
    cur = conn.cursor()
    cols = list(FIELD_MAP.keys())
    # geometry: parse GeoJSON, tag as 4326, transform to the table's 4269, force MultiPolygon.
    geom_sql = "ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 4269))"
    insert = f"""
        INSERT INTO parcels ({", ".join(cols)}, geometry)
        VALUES ({", ".join("%s" for _ in cols)}, {geom_sql})
        ON CONFLICT (geoid) DO UPDATE SET
            owner_name        = EXCLUDED.owner_name,
            total_value       = EXCLUDED.total_value,
            land_value        = EXCLUDED.land_value,
            improvement_value = EXCLUDED.improvement_value,
            geometry          = EXCLUDED.geometry,
            updated_at        = NOW()
    """
    inserted = 0
    for values, geom_json in rows:
        cur.execute(insert, [values[c] for c in cols] + [geom_json])
        inserted += 1
        if inserted % 1000 == 0:
            conn.commit()
            print(f"  ...{inserted:,} parcels")
    conn.commit()
    cur.close()
    conn.close()
    print(f"Loaded {inserted:,} parcels ({skipped:,} skipped for missing geoid).")


def main():
    ap = argparse.ArgumentParser(description="Load parcels GeoJSON into PostGIS.")
    ap.add_argument("geojson", help="Path to a parcels GeoJSON FeatureCollection")
    ap.add_argument("--inspect", action="store_true", help="Print columns and exit")
    ap.add_argument("--county", help="Override the county name for every row")
    args = ap.parse_args()

    if args.inspect:
        inspect(args.geojson)
    else:
        load(args.geojson, county_override=args.county)


if __name__ == "__main__":
    main()
