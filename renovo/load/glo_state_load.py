"""Write schema/_glo_load/glo_state_load.sql from the GLO state-minerals GeoJSON downloads.

    python3 load/glo_state_load.py      (from db/)

Source: data/raw/glo_state_minerals/glo_<county>_<layer>.geojson, pulled from the
GLO ArcGIS services (services1.arcgis.com/YWG34dhJxrbxQWdF): Oil and Gas Leases
Active / In Active, Oil and Gas Units Active / In Active, Permanent School Fund
Lands, Oil and Gas Lease Sale Nominated Tracts. Re-runnable: deletes its rows first.
"""
import glob, json, os, re
DB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(os.path.dirname(DB), "data", "raw", "glo_state_minerals")
OUT = os.path.join(DB, "schema", "_glo_load", "glo_state_load.sql")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
q = lambda s: "'" + s.replace("'", "''") + "'"
sql = ["SET max_parallel_workers_per_gather = 0;",
       """CREATE TABLE IF NOT EXISTS glo_state_feature (
    id bigserial PRIMARY KEY, layer text NOT NULL, county text, lease_number text, lease_type text,
    lease_status text, props jsonb NOT NULL, geom geometry(MultiPolygon, 4326), source_file text,
    loaded timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS glo_state_feature_geom ON glo_state_feature USING gist (geom);""",
       "BEGIN;"]
for f in sorted(glob.glob(os.path.join(SRC, "glo_*.geojson"))):
    m = re.match(r"glo_([a-z]+)_(.+)\.geojson", os.path.basename(f))
    county, layer = m.group(1), m.group(2)
    sql.append("DELETE FROM glo_state_feature WHERE source_file = %s;" % q(os.path.basename(f)))
    for ft in json.load(open(f, encoding="utf-8"))["features"]:
        p = ft.get("properties") or {}
        g = ft.get("geometry")
        geom = ("ST_Multi(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)))" % q(json.dumps(g))) if g else "NULL"
        sql.append("INSERT INTO glo_state_feature (layer, county, lease_number, lease_type, lease_status, props, geom, source_file) "
                   "SELECT %s, %s, %s, %s, %s, %s::jsonb, CASE WHEN GeometryType(x) IN ('MULTIPOLYGON','POLYGON') THEN ST_Multi(x) "
                   "ELSE ST_Multi(ST_CollectionExtract(x, 3)) END, %s FROM (SELECT %s AS x) s;" % (
                       q(layer), q(str(p.get("COUNTY") or p.get("County") or county)), q(str(p.get("LEASE_NUMBER") or p.get("ControlNumber") or p.get("MGL_NO") or "")),
                       q(str(p.get("LEASE_TYPE") or p.get("LandType") or "")), q(str(p.get("LEASE_STATUS") or "")),
                       q(json.dumps(p)), q(os.path.basename(f)), geom.replace("ST_Multi(ST_MakeValid(", "ST_MakeValid((")))
sql += ["COMMIT;", "SELECT layer, lease_type, count(*), count(geom) FROM glo_state_feature GROUP BY 1,2 ORDER BY 1,3 DESC;"]
open(OUT + ".tmp", "w", encoding="utf-8").write("\n".join(sql) + "\n")
os.replace(OUT + ".tmp", OUT)
print("wrote", OUT, len(sql))
