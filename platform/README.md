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
│   ├── minerals.html         # GLO minerals over StratMap parcels (red on black)
│   ├── datasets.json         # Dataset manifest — the map's dropdown
│   ├── scored_*.geojson      # Engine output, written by etl/export_scored.py
│   └── tx/                   # minerals.html's data. Only counties.geojson +
│                             #  index.json are committed; the rest is rebuilt
├── db/
│   └── schema.sql            # THE schema: parcels + parcel_scores (EPSG:4326)
├── etl/                      # The engine ↔ database bridge
│   ├── load_cad_local.py     # cad_local/*.json  → parcels
│   ├── score_to_db.py        # parcels → engine → parcel_scores
│   ├── export_scored.py      # parcels ⨝ parcel_scores → GeoJSON + manifest
│   ├── export_leads.py       # value-screen leads → GeoJSON + manifest
│   │                         #  (docs/value-leads.md; outputs gitignored)
│   ├── stratmap_convert.py   # StratMap ZIP → cad_local/*.json, no GDAL
│   ├── enrich_legal.py       # LEGAL_DESC/owner → structure (regex + Batch API)
│   ├── import_deep_scan.py   # a deep-scan shortlist → GeoJSON + manifest
│   └── test_etl.py           # offline unit tests (no DB, no network)
├── bulk/                     # County-scale precompute (the bulk pass can't
│   ├── census_growth_batch.py#  make per-parcel calls: ~4 calls + local join)
│   ├── value_screen.py       # the mispricing screen (docs/value-leads.md)
│   ├── vet_leads.py          # leads → engine gates, local-only, 3-valued
│   ├── refine_cad.py         # improvement-blind leads → live county CAD split
│   ├── glo_energy_bulk.py    # download whole GLO lease layers
│   ├── build_tx_map.py       # GLO dumps + parcel slices → app/tx/ (see
│   │                         #  docs/texas-map.md)
│   ├── smoke_app.py          # headless Chromium: does the map actually render?
│   ├── explain_parcel.py     # why this parcel is a lead — or why it is not
│   ├── intake_chain.py       # runs the thirty-one intake passes county by county,
│   │                         #  three at a time, with a restartable ledger
│   ├── ccn_bulk.py           # water + sewer CCN membership (build_ccn.py)
│   ├── highway_bulk.py       # nearest state highway / interstate (TxDOT)
│   ├── roads_bulk.py         # nearest mapped public road of any class (TxDOT)
│   ├── streams_bulk.py       # nearest NHD stream reach, perennial water, pond or lake (USGS)
│   ├── wetlands_bulk.py      # nearest mapped vegetated wetland (USFWS NWI geodatabase)
│   ├── landcover_bulk.py     # NLCD 2021 class mix over a parcel-sized window (MRLC WCS)
│   ├── services_bulk.py      # nearest hospital, fire/EMS, school; cemetery, dam, wind, solar, earthquakes nearby
│   ├── city_bulk.py          # city limits, statutory ETJ, nearest 50k+ city / 5k+ town
│   ├── zoning_bulk.py        # city zoning code + class (build_zoning.py, 45 cities)
│   ├── schools_bulk.py       # school district + TEA A-F (build_schools.py; read by etl/schoolratings.py)
│   ├── geology_bulk.py       # Geologic Atlas formation, lithology, faults (build_geology.py)
│   ├── polytree.py           # one bulk STRtree lookup the polygon passes share (ring walk as fallback)
│   ├── spotcheck.py          # random finished parcels end to end, plus six real-data audits: --markers, --redaction, --prose, --index, --ranges, --exports
│   ├── designations_bulk.py  # Opportunity Zone, EPA nonattainment, electric utility, PAD-US protected land, GCD / aquifer / Edwards / PGMA, USFWS critical habitat (build_incentives/air_quality/electric/protected/habitat + build_overlays)
│   ├── rrc_infra_bulk.py     # RRC pipelines (nearest line, nearest gas line) + disposal wells
│   ├── traffic_bulk.py       # nearest TxDOT annual count station (build_traffic.py)
│   ├── floodzones_bulk.py    # FEMA floodway, 0.2% and velocity-zone shares (after terrain_bulk --flood)
│   ├── build_tax_rates.py    # Comptroller total tax rate per taxing unit -> landtax (no pass; rendered per parcel)
│   ├── projects_bulk.py      # nearest funded TxDOT project
│   ├── growth_bulk.py        # county growth, tract jobs (Census PEP, LODES)
│   ├── facilities_bulk.py    # rail, airports, military land (build_facilities.py)
│   ├── environment_bulk.py   # TCEQ registries, outfalls, water rights (build_tceq.py)
│   ├── twdb_wells_bulk.py    # supply-well evidence from drillers' reports
│   ├── grid_bulk.py          # transmission kV/distance, substations (HIFLD)
│   ├── soil_bulk.py          # SSURGO map unit, septic rating, slope (USDA SDA)
│   ├── terrain_bulk.py       # FEMA flood share, 3DEP slope
│   ├── tx_geom.py            # stdlib GeoJSON simplify/thin — no GDAL, no shapely
│   └── test_tx_map.py        # offline tests for the above
├── portal/                   # app.acreai.com: the customer portal (FastAPI + SQLite,
│   ├── app.py                #  static/app.js) — search, site pages, memos, the
│   ├── research.py           #  verification workflow, the data room, the CRM, the
│   ├── wsexport.py           #  research agent, the knowledge network, webhooks, the
│   ├── test_portal.py        #  digest, the workspace export as CSV or JSON
│   └── smoke_portal.py       #  every page in headless Chromium (CI runs both)
├── site/                     # acreai.com: the public marketing page (static)
├── scaffold/                 # Designed, not wired — deliberately NOT auto-run
│   └── registry_schema.sql   # Source Registry control plane
├── export/                   # The repository as Markdown files, for a drive
│   ├── markdown_set.py       #  one commit's files → a folder outside the repo
│   └── restore_files.py      #  goes inside the set: rebuilds the files, checked
├── notebooks/                # Colab notebook for the GLO pull
└── docs/
    ├── texas-map.md          # The minerals + parcels map: build, tune, gotchas
    ├── texas-data-sources.md # Which GLO/TNRIS endpoints answer, what each
    │                         #  dataset holds, and the routes that are dead
    ├── deployment-notes.md   # Docker/Windows setup + troubleshooting
    ├── scoring-model.md      # How the Opportunity Score works (plain English)
    ├── value-leads.md        # The deal-flow pipeline: screen → vet → export
    ├── data-intake-plan.md   # Every statewide intake source, its pass, its coverage
    ├── site-fields.md        # Every parcel.* field the passes stamp (generated)
    ├── ordinance-queue.md    # County ordinance research, ordered by the leads
    ├── deploy.md             # app.acreai.com on one VM: Docker, Caddy, backups
    ├── ...                   # every doc is linked from the docs table in the
    │                         #  repo-root README (company plan, product evidence,
    │                         #  data rights, verification, research, knowledge)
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
kept for reference only and is no longer mounted — see `docs/MERGE-PLAN.md`.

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

## Data sources

| Source                     | Provides             |
|----------------------------|----------------------|
| TNRIS / TxGIO              | Statewide parcels    |
| Texas General Land Office  | GIS layers           |
| County appraisal districts | Parcel values/owners |
| FEMA                       | Flood zones          |
| TxDOT                      | Infrastructure       |
| Probate / tax sale / foreclosure notices | Distress signals |

Texas county data is fragmented: some counties offer clean GIS downloads or
ArcGIS REST services, others only PDFs or paid exports. The approach is reusable
connectors for statewide sources (in the engine's `landingest.py`) and, for the
rest, the free per-county StratMap download that `txgio_pull.py` handles.

## Status

- [x] Real parcel data: 12,122,481 parcels in 253 counties, 248 engine fields each, in the statewide index (`bulk/build_index.py`); the PostGIS path above loads a county at a time
- [x] The map reads engine-scored parcels (no demo data anywhere)
- [x] ETL: load → score → export, with offline tests (`etl/test_etl.py`)
- [x] Leads pipeline: 234,440 leads in 724 datasets (value, industrial, energy, solar), gate-vetted, on the map
- [x] The portal (`portal/`): a sentence screens the index in about two seconds; a site page, a memo and a research plan per parcel; the monitor re-runs saved searches every six hours
- [x] Address → parcel: a street address or a pair of coordinates in the portal's search box finds the nearest parcels of the index and opens the Site Intelligence page (the Census Bureau's geocoder for the address; the index for the rest)

## Notes

- The map is **self-contained**: MapLibre is vendored in `app/vendor/`, and the
  basemap is declared inline rather than fetched as a remote style. If the basemap
  tiles are unreachable the parcels still render on a blank ground — the tool
  degrades, it doesn't disappear.
- Nothing in the map is generated or sampled. Every parcel shown is engine output
  written by `etl/export_scored.py`.
- `.env` is git-ignored on purpose — never commit real passwords or API keys.
