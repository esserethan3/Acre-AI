# Acre-AI — Texas Land Acquisition GIS MVP

A parcel-level GIS intelligence system for identifying and ranking potential
land acquisition opportunities across Texas. It combines public parcel,
ownership, risk, infrastructure, and distress data into a weekly **opportunity
score**, and shows the results on an interactive map.

## What's in here

```
platform/
├── docker-compose.yml        # Runs PostGIS + the web map locally
├── .env.example              # Copy to .env and fill in
├── RUN.md                    # End-to-end run steps (start here)
├── app/
│   ├── index.html            # MapLibre GL web map (the dashboard)
│   ├── datasets.json         # Dataset manifest — the map's dropdown
│   └── scored_*.geojson      # Engine output, written by etl/export_scored.py
├── db/
│   └── schema.sql            # THE schema: parcels + parcel_scores (EPSG:4326)
├── etl/                      # The engine ↔ database bridge
│   ├── load_cad_local.py     # cad_local/*.json  → parcels
│   ├── score_to_db.py        # parcels → engine → parcel_scores
│   ├── export_scored.py      # parcels ⨝ parcel_scores → GeoJSON + manifest
│   ├── import_deep_scan.py   # a deep-scan shortlist → GeoJSON + manifest
│   └── test_etl.py           # offline unit tests (no DB, no network)
├── bulk/                     # County-scale precompute (the bulk pass can't
│   ├── census_growth_batch.py#  make per-parcel calls: ~4 calls + local join)
│   └── glo_energy_bulk.py    # download whole GLO lease layers
├── scaffold/                 # Designed, not wired — deliberately NOT auto-run
│   └── registry_schema.sql   # Source Registry control plane
├── notebooks/                # Colab notebook for the GLO pull
└── docs/
    ├── deployment-notes.md   # Docker/Windows setup + troubleshooting
    ├── scoring-model.md      # How the Opportunity Score works (plain English)
    └── architecture/         # Design standards + Texas data source catalog
```

**Per-parcel connectors live in the engine**, not here — `landingest.py` at the
repo root holds them (FEMA flood, USGS slope, TCEQ water CCN, GLO minerals,
Census ACS, school ratings, broadband, county CAD), each carrying provenance and
a confidence score. `platform/bulk/` holds only the county-scale precompute
tools, which exist because the bulk pass cannot make a network call per parcel.

**How the pieces connect:** the scoring engine at the repo root is the core;
this directory is its datastore and front-end.

    txgio_pull.py  →  cad_local/*.json  →  [load_cad_local]  →  parcels
                                                                  ↓
                                                          [score_to_db] → engine
                                                                  ↓
                                                            parcel_scores
                                                                  ↓
                                                    [export_scored] → the map

The `parcels` table is the system of record; `db/schema.sql` defines it and is
applied automatically on first database start. The older `data/sql/*.sql` is
kept for reference only and is no longer mounted — see `MERGE-PLAN.md`.

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/)
installed and **running** (the whale icon in your tray should be steady, not
animating).

```bash
# 1. Get your own copy of the settings file
cp .env.example .env          # macOS / Linux
# Copy-Item .env.example .env # Windows PowerShell

# 2. Start everything
docker compose up -d

# 3. Confirm both containers are up (texas-postgis + texas-webapp)
docker compose ps
```

Then open the map: **http://localhost:8080**

To stop: `docker compose down` (add `-v` to also wipe the database).

The database starts **empty** — there is no demo data. Load real parcels and
score them by following **[RUN.md](RUN.md)**; the map reads whatever
`etl/export_scored.py` has written. (The map also works with no database at
all — see the DB-free path in RUN.md.)

## Testing the database

```bash
# List the tables (expect: parcels, parcel_scores)
docker compose exec postgis psql -U postgres -d texas_land_gis -c "\dt"

# Confirm PostGIS is installed
docker compose exec postgis psql -U postgres -d texas_land_gis -c "SELECT postgis_version();"

# How many parcels are loaded, and how many are scored?
docker compose exec postgis psql -U postgres -d texas_land_gis \
  -c "SELECT county, count(*) FROM parcels GROUP BY county ORDER BY 2 DESC;"
docker compose exec postgis psql -U postgres -d texas_land_gis \
  -c "SELECT strategy, count(*), round(avg(score),1) FROM parcel_scores GROUP BY strategy;"
```

Test the ETL transforms without a database or network: `python3 etl/test_etl.py`.

> `db/schema.sql` only runs the **first** time the database is created (i.e. on
> an empty volume). If you change it, re-run with a clean database:
> `docker compose down -v && docker compose up -d`.

## Data sources (planned)

| Source                     | Provides             |
|----------------------------|----------------------|
| TNRIS / TxGIO              | Statewide parcels    |
| Texas General Land Office  | GIS layers           |
| County appraisal districts | Parcel values/owners |
| FEMA                       | Flood zones          |
| TxDOT                      | Infrastructure       |
| Probate / tax sale / foreclosure notices | Distress signals |

Texas county data is fragmented: some counties offer clean GIS downloads or
ArcGIS REST services, others only PDFs or paid exports. The plan is
reusable connectors for statewide sources and per-county adapters for the rest,
with loaders living in `data/etl/`.

## Roadmap

- [ ] Load real parcel data (start with one county) into the `parcels` table
- [ ] Wire the web map to live PostGIS data instead of in-browser demo parcels
- [ ] Add ETL loaders in `data/etl/` for TNRIS, FEMA, TxDOT, distress signals
- [ ] Schedule the weekly scoring refresh

## Notes

- The web map currently generates 100 random demo parcels in the browser so you
  can see the UI working before real data is connected. Replace
  `generateSampleData()` in `app/index.html` with a `fetch()` to your data
  once it's being served from the database.
- `.env` is git-ignored on purpose — never commit real passwords or API keys.
