#!/usr/bin/env python3
"""
Convert a free TxGIO StratMap parcel file into a scorer-ready CSV.

StratMap county downloads come as an Esri Shapefile (.shp) and/or File
Geodatabase (.gdb) — geometry, not a table. This reads either, computes each
parcel's centroid as lat/lon (needed for enrichment), keeps the fields the
scorer/enricher use, and writes a plain CSV.

Usage (point at the .shp inside the StratMap zip's shp/ folder):
    python scoring/stratmap_to_csv.py shp/stratmap25-landparcels_48053_burnet.shp --out burnet_full.csv
    python scoring/stratmap_to_csv.py path/to/parcels.gdb --out out.csv   # geodatabase

Then: enrich (scoring/enrich_batch.py) and score (scoring/score_parcels.py).

Requires: pip install -r scoring/requirements-gis.txt   (geopandas, pyogrio)
"""

from __future__ import annotations

import argparse
import warnings

warnings.filterwarnings("ignore")
import geopandas as gpd  # noqa: E402

# Fields to carry through (matched case-insensitively). These are the StratMap
# columns the scorer + enricher consume.
KEEP = {
    "PROP_ID", "GEO_ID", "OWNER_NAME", "MAIL_ADDR", "MAIL_CITY", "MAIL_STAT",
    "MAIL_ZIP", "COUNTY", "FIPS", "GIS_AREA", "LEGAL_AREA", "LAND_VALUE",
    "IMP_VALUE", "MKT_VALUE", "SITUS_ADDR", "SITUS_CITY",
}


def main():
    ap = argparse.ArgumentParser(description="StratMap parcel file -> scorer-ready CSV.")
    ap.add_argument("infile", help="Path to a StratMap .shp or .gdb")
    ap.add_argument("--out", required=True, help="Output CSV path")
    ap.add_argument("--layer", help="Layer name (for a .gdb with multiple layers)")
    args = ap.parse_args()

    gdf = gpd.read_file(args.infile, layer=args.layer) if args.layer else gpd.read_file(args.infile)
    print(f"read {len(gdf):,} parcels")

    if gdf.crs is not None and gdf.crs.to_epsg() != 4326:
        gdf = gdf.to_crs(4326)
    c = gdf.geometry.centroid
    gdf["lat"], gdf["lon"] = c.y, c.x

    keep = [col for col in gdf.columns if col.upper() in KEEP] + ["lat", "lon"]
    gdf[keep].to_csv(args.out, index=False)
    print(f"wrote {len(gdf):,} rows, {len(keep)} columns -> {args.out}")


if __name__ == "__main__":
    main()
