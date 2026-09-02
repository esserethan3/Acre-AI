#!/usr/bin/env python3
"""
Load cad_local/*.json (the engine's free per-county parcel data) into the PostGIS
`parcels` table — the unified system of record.

Workflow:
    python3 txgio_pull.py Comal              # (repo root) fills cad_local/Comal.json
    cd platform && docker compose up -d      # PostGIS up, schema applied
    python3 etl/load_cad_local.py --county Comal      # this script

Connection comes from env (same names as docker-compose / .env), defaulting to
the local stack. Idempotent: re-loading a county upserts by APN.

Needs: pip install psycopg2-binary   (only for the actual load; the transform
below is pure-Python and unit-tested without a database).
"""

from __future__ import annotations
import os, sys, json, glob, argparse


def _cad_load(path):
    """County files may be gzipped at rest (platform/bulk/cadio); sniff, never assume."""
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "cadio", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "bulk", "cadio.py"))
    _m = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_m)
    return _m.load(path)


# ---- pure transform (no DB, unit-tested) ------------------------------------

COLUMNS = ("apn", "county", "lon", "lat", "gross_acres", "owner_name",
           "owner_out_of_state", "owner_is_entity", "owner_occupied",
           "tenure_years", "land_value",
           # Drillers'-report evidence, filled county-wide by
           # bulk/twdb_wells_bulk.py. The ONLY per-parcel water signal the
           # engine has: everything else in score_water — district, drought
           # stage, moratorium — is countywide, so without these water is one
           # number for every parcel in the county and 20% of the composite
           # ranks nothing.
           "existing_well", "area_supply_well_count", "area_well_median_depth_ft",
           # Share of the parcel inside a FEMA Special Flood Hazard Area, filled
           # county-wide by bulk/terrain_bulk.py. Parcel.sfha_fraction defaults
           # to 0.0, so a parcel that never gets this column is scored as though
           # it were flood-free — an optimistic assumption, not a neutral one.
           # It drives a terminal gate at 60% and two penalty tiers below that.
           "sfha_fraction",
           # Box relief over sqrt(parcel area), filled by bulk/terrain_bulk.py
           # from 3DEP. NULL here behaves the OPPOSITE way to sfha_fraction:
           # Parcel.avg_slope_pct defaults to None, and score_physical treats
           # None honestly — it skips the terrain deduction and attenuates
           # confidence to 0.80 with "slope not measured" on the record. Missing
           # slope costs a parcel confidence; missing flood used to cost it
           # nothing. Do not "helpfully" default this to 0.
           "avg_slope_pct",
           "license")

# Default terms for a county export with no declared `_license`. Every county
# pulled so far is a free public download, so this is true today — but it is a
# DEFAULT, not an assumption the loader is entitled to make silently: a file
# that declares its own terms overrides it, and an unrecognised code fails
# closed to 'unknown' (restricted) rather than passing through.
DEFAULT_LICENSE = "public_record"


def record_to_row(county: str, apn: str, rec: dict, license: str = DEFAULT_LICENSE) -> tuple:
    """One cad_local record -> a row tuple in COLUMNS order. lon/lat may be None
    (some parcels have no centroid) -> the row still loads, with NULL geometry."""
    return (
        str(apn), county,
        rec.get("location.lon"), rec.get("location.lat"),
        rec.get("parcel.gross_acres"),
        rec.get("_owner"),
        rec.get("ownership.owner_out_of_state"),
        rec.get("ownership.owner_is_entity"),
        rec.get("ownership.owner_occupied"),
        rec.get("ownership.tenure_years"),
        rec.get("parcel.land_value"),
        rec.get("parcel.existing_well"),
        rec.get("parcel.area_supply_well_count"),
        rec.get("parcel.area_well_median_depth_ft"),
        rec.get("parcel.sfha_fraction"),
        rec.get("parcel.avg_slope_pct"),
        license,
    )


def file_license(data: dict) -> str:
    """The terms a county export declares for itself, via a top-level
    `"_license"` key. Same rule LocalCadConnector and export_scored apply, so
    the database, the engine and the map can never disagree about what a
    county's data allows. An unrecognised code becomes 'unknown', which is not
    redistributable — a typo must not silently free vendor data."""
    declared = data.get("_license")
    if declared is None:
        return DEFAULT_LICENSE
    try:
        sys.path.insert(0, os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..")))
        from landingest import LICENSE_CODES
    except ImportError:
        return "unknown"
    return declared if declared in LICENSE_CODES else "unknown"


def iter_rows(cad_dir: str, county: str | None = None):
    """Yield (county, row-tuple) for every parcel in the requested county files."""
    files = ([os.path.join(cad_dir, f"{county}.json")] if county
             else [f for f in glob.glob(os.path.join(cad_dir, "*.json"))
                   if not f.endswith(".example.json")])
    for path in files:
        cty = os.path.splitext(os.path.basename(path))[0]
        try:
            data = _cad_load(path)             # plain or gzipped at rest
        except (FileNotFoundError, ValueError, OSError) as e:
            print(f"  skip {path}: {e}", file=sys.stderr)
            continue
        lic = file_license(data)
        for apn, rec in data.items():
            if isinstance(rec, dict):
                yield cty, record_to_row(cty, apn, rec, lic)


# ---- DB load (psycopg2, imported lazily) ------------------------------------

_INSERT = """
INSERT INTO parcels
  (apn, county, geom, gross_acres, owner_name,
   owner_out_of_state, owner_is_entity, owner_occupied, tenure_years, land_value,
   existing_well, area_supply_well_count, area_well_median_depth_ft,
   sfha_fraction, avg_slope_pct, license, source, as_of, updated_at)
VALUES %s
ON CONFLICT (apn) DO UPDATE SET
  county=EXCLUDED.county, geom=EXCLUDED.geom, gross_acres=EXCLUDED.gross_acres,
  owner_name=EXCLUDED.owner_name, owner_out_of_state=EXCLUDED.owner_out_of_state,
  owner_is_entity=EXCLUDED.owner_is_entity, owner_occupied=EXCLUDED.owner_occupied,
  tenure_years=EXCLUDED.tenure_years, land_value=EXCLUDED.land_value,
  existing_well=EXCLUDED.existing_well,
  area_supply_well_count=EXCLUDED.area_supply_well_count,
  area_well_median_depth_ft=EXCLUDED.area_well_median_depth_ft,
  sfha_fraction=EXCLUDED.sfha_fraction,
  avg_slope_pct=EXCLUDED.avg_slope_pct,
  license=EXCLUDED.license, updated_at=NOW();
"""

# geometry built in-SQL from lon/lat; NULL lon/lat -> NULL geom.
# The placeholder count must equal len(COLUMNS): two here, two inside
# ST_MakePoint, and the rest in the trailing run. A mismatch is not a syntax
# error -- psycopg2 raises at execute time, after the load looks fine in
# review. test_etl.py counts them rather than trusting a read-through.
_TEMPLATE = ("(%s,%s, ST_SetSRID(ST_MakePoint(%s,%s),4326), %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,"
             "'txgio_stratmap', CURRENT_DATE, NOW())")


def connect():
    import psycopg2
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"), port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", os.getenv("POSTGRES_DB", "texas_land_gis")),
        user=os.getenv("DB_USER", os.getenv("POSTGRES_USER", "postgres")),
        password=os.getenv("DB_PASSWORD", os.getenv("POSTGRES_PASSWORD", "postgres")))


def load(cad_dir: str, county: str | None, batch: int = 5000) -> int:
    from psycopg2.extras import execute_values
    conn = connect(); cur = conn.cursor()
    n = 0; buf = []
    for _, row in iter_rows(cad_dir, county):
        buf.append(row)
        if len(buf) >= batch:
            execute_values(cur, _INSERT, buf, template=_TEMPLATE); conn.commit()
            n += len(buf); buf = []; print(f"  loaded {n:,}", end="\r")
    if buf:
        execute_values(cur, _INSERT, buf, template=_TEMPLATE); conn.commit(); n += len(buf)
    cur.close(); conn.close()
    return n


def main():
    ap = argparse.ArgumentParser(description="Load cad_local parcels into PostGIS.")
    ap.add_argument("--county", help="one county (default: all cad_local files)")
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    args = ap.parse_args()
    total = load(os.path.abspath(args.cad_dir), args.county)
    print(f"\nloaded {total:,} parcels into `parcels`.")


if __name__ == "__main__":
    main()
