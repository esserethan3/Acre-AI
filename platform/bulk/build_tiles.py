#!/usr/bin/env python3
"""
build_tiles — every parcel of an acre or more, from the statewide index, as
one PMTiles archive the portal's map reads by byte range (no tile server):
    python3 platform/bulk/build_tiles.py [--min-acres 1] [--tippecanoe /path/to/tippecanoe] [--keep]
    cad_local/tiles/parcels.geojsonl   the export (deleted afterwards unless --keep)
    cad_local/tiles/parcels.pmtiles    the archive; the portal mounts cad_local/tiles at /tiles
Each point carries compact engine fields for the popup — apn, county (co),
acres (ac), city / etj, tenure floor (ten), special appraisal (sa), the
nearest HV line in miles and kV (hv, kv), floodplain and floodway shares as
percentages (fl, fw), freeway exit and rail in miles (ex, rail), assessed
land value per acre (lv), water and sewer CCN (wc, sc), protected-area kind
(prot). Owner names, addresses and legal descriptions are not in the index
and are not in the tiles. The archive is derived data and lives with the
county files, never in git; the vendored reader is platform/app/vendor/pmtiles.js.
tippecanoe (felt/tippecanoe, v2.x) builds the pyramid: zooms 5–13, the
densest tiles thinned as needed under a 1 MB tile cap, points read in
parallel from the newline-delimited export.
"""
from __future__ import annotations
import argparse, os, shutil, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INDEX = os.path.join(ROOT, "cad_local", "index")
TILES = os.environ.get("ACRE_TILES") or os.path.join(ROOT, "cad_local", "tiles")
MI = 1609.344

EXPORT_SQL = """
copy (
  select '{{"type":"Feature","geometry":{{"type":"Point","coordinates":[' || round("location.lon", 5) || ',' || round("location.lat", 5) || ']}},"properties":' ||
    json_object('apn', apn, 'co', county, 'ac', round("parcel.gross_acres", 1),
                'city', nullif(upper(coalesce("parcel.in_city", 'NONE')), 'NONE'), 'etj', nullif(upper(coalesce("parcel.etj_of", 'NONE')), 'NONE'),
                'ten', "ownership.tenure_min_years", 'sa', "parcel.special_appraisal",
                'hv', round("parcel.grid_hv_m" / {mi}, 1), 'kv', "parcel.grid_hv_kv",
                'fl', round(coalesce("parcel.sfha_fraction", 0) * 100), 'fw', round(coalesce("parcel.floodway_fraction", 0) * 100),
                'ex', round("parcel.interchange_m" / {mi}, 1), 'rail', round("parcel.rail_m" / {mi}, 1),
                'lv', round("parcel.land_value" / nullif("parcel.gross_acres", 0)),
                'wc', nullif(upper(coalesce("parcel.water_ccn", 'NONE')), 'NONE'), 'sc', nullif(upper(coalesce("parcel.sewer_ccn", 'NONE')), 'NONE'),
                'prot', "parcel.protected_area_kind") || '}}' as j
  from read_parquet('{index}/*.parquet', union_by_name=true)
  where "location.lon" is not null and "location.lat" is not null and "parcel.gross_acres" >= {min_acres}
) to '{out}' (format csv, header false, quote '', escape '')
"""


def export(out: str, min_acres: float, index: str = INDEX) -> int:
    import duckdb
    con = duckdb.connect()
    con.execute(EXPORT_SQL.format(index=index, out=out, min_acres=min_acres, mi=MI))
    return (con.execute(f"""select count(*) from read_parquet('{index}/*.parquet', union_by_name=true)
                            where "location.lon" is not null and "location.lat" is not null and "parcel.gross_acres" >= {min_acres}""").fetchone() or (0,))[0]


def tippecanoe_cmd(exe: str, src: str, dest: str, tmp: str) -> list[str]:
    return [exe, "-o", dest, "-l", "parcels", "-Z5", "-z13", "-P", "--drop-densest-as-needed", "--extend-zooms-if-still-dropping",
            "--maximum-tile-bytes=1000000", "--buffer=8", "--force", "-n", "Acre parcels",
            "-N", "Every Texas parcel of an acre or more: centroid and engine fields, from the statewide index", "-t", tmp, src]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min-acres", type=float, default=1.0)
    ap.add_argument("--tippecanoe", default=os.environ.get("TIPPECANOE") or shutil.which("tippecanoe"))
    ap.add_argument("--keep", action="store_true", help="keep the GeoJSON export")
    ap.add_argument("--index", default=INDEX); ap.add_argument("--out-dir", default=TILES)
    a = ap.parse_args()
    if not a.tippecanoe:
        sys.exit("tippecanoe not found: install felt/tippecanoe and pass --tippecanoe or set TIPPECANOE")
    os.makedirs(a.out_dir, exist_ok=True)
    src = os.path.join(a.out_dir, "parcels.geojsonl"); dest = os.path.join(a.out_dir, "parcels.pmtiles")
    t0 = time.time()
    n = export(src, a.min_acres, a.index)
    print(f"exported {n:,} parcels of {a.min_acres:g}+ acres  {os.path.getsize(src) / 1e6:,.0f} MB  ({time.time() - t0:.0f}s)", flush=True)
    r = subprocess.run(tippecanoe_cmd(a.tippecanoe, src, dest, a.out_dir), capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"tippecanoe failed: {r.stderr[-800:]}")
    if not a.keep:
        os.remove(src)
    print(f"{dest}  {os.path.getsize(dest) / 1e6:,.0f} MB  ({time.time() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
