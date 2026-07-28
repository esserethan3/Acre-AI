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

# 4. Score every parcel in the county and write `parcel_scores`
python3 etl/score_to_db.py --county Comal --strategy develop_and_sell_lots

# 5. Export the best parcels to GeoJSON for the map
python3 etl/export_scored.py --county Comal --strategy develop_and_sell_lots

# verify
docker compose exec postgis psql -U postgres -d texas_land_gis \
  -c "SELECT county, count(*) FROM parcels GROUP BY county;"
```

## No Docker? Run it DB-free

The map can show real engine output with no database at all — score `cad_local`
directly and export straight to GeoJSON:

```bash
python3 txgio_pull.py Llano                              # repo root -> cad_local/Llano.json
cd platform
python3 etl/export_scored.py --county Llano --from-cad   # -> app/scored_llano.geojson
```

Then open `app/index.html` (or serve `app/` on any static server) and pick the
county from the dropdown.

- **Schema** (`db/schema.sql`) is applied automatically on first DB start —
  `parcels` (system of record, EPSG:4326) + `parcel_scores` (engine output).
- The loader is **idempotent** (upsert by APN) and streams in 5k batches, so a
  full county (100k+ parcels) loads without holding it all in memory.
- **Scoring** (`etl/score_to_db.py`) is the bulk/baseline pass: it scores every
  parcel from stored attributes + the county ordinance spec (no per-parcel network),
  so unknowns widen the confidence band honestly. Spec counties get tight bands;
  unspecced counties score against statutory floors only (wide bands). The deep,
  live-connector path (`score_parcel.py`) stays the per-parcel route for shortlists.
- **Export** (`etl/export_scored.py`) joins `parcels ⨝ parcel_scores`, keeps only
  gate-clean, non-SENSITIVE parcels (distress signals never enter the ranked map),
  and writes the best-first to `app/scored_<county>.geojson`.
- The map reads any exported county from its dropdown (`?county=<name>` also works)
  and renders polygons or point centroids automatically.
- The ETL transforms are pure and unit-tested offline: `python3 etl/test_etl.py`.

Connection defaults match `docker-compose` (localhost / postgres / texas_land_gis);
override with `DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD` env vars.
