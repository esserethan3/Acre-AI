# Running the unified stack (engine + platform)

The engine (repo root) produces free per-county parcel data; the platform (here)
stores it in PostGIS and shows it on the map. End to end:

```bash
# 1. Pull a county's parcels for free (repo root). Needs: pip install fiona
python3 txgio_pull.py Comal            # -> cad_local/Comal.json

# 2. Bring up PostGIS (engine schema) + the map (in platform/)
cd platform
docker compose up -d                   # DB on :5432, map on http://localhost:8080

# 3. Load the parcels into PostGIS. Needs: pip install psycopg2-binary
python3 etl/load_cad_local.py --county Comal      # or omit --county for all

# verify
docker compose exec postgis psql -U postgres -d texas_land_gis \
  -c "SELECT county, count(*) FROM parcels GROUP BY county;"
```

- **Schema** (`db/schema.sql`) is applied automatically on first DB start —
  `parcels` (system of record, EPSG:4326) + `parcel_scores` (engine output).
- The loader is **idempotent** (upsert by APN) and streams in 5k batches, so a
  full county (100k+ parcels) loads without holding it all in memory.
- The map at `:8080` currently shows the Kingsland export
  (`app/scored_kingsland.geojson`). Phase 2 wires the engine to write
  `parcel_scores` and the map to read any county from PostGIS.

Connection defaults match `docker-compose` (localhost / postgres / texas_land_gis);
override with `DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD` env vars.
