# Acre-AI — Texas Land Acquisition GIS MVP

A parcel-level GIS intelligence system for identifying and ranking potential
land acquisition opportunities across Texas. It combines public parcel,
ownership, risk, infrastructure, and distress data into a weekly **opportunity
score**, and shows the results on an interactive map.

## What's in here

```
Acre-AI/
├── docker-compose.yml        # Runs PostGIS + the web map locally
├── .env.example              # Copy to .env and fill in
├── app/
│   └── index.html            # MapLibre GL web map (the dashboard)
├── data/
│   ├── sql/                  # Runs automatically when the DB first starts
│   │   ├── 01_schema.sql     # Tables + spatial indexes
│   │   ├── 02_scoring.sql    # calculate_opportunity_scores() function
│   │   └── 03_sample_data.sql# A few demo parcels so nothing is empty
│   └── etl/                  # (future) loaders that write source data → tables
├── connectors/               # Pull external data (returns dicts; no DB writes)
│   ├── fema_flood.py         # FEMA flood zones  (real, free API)
│   ├── census_acs.py         # Census tract + demographics (real, free API)
│   └── registry/schema.sql   # Source Registry control-plane schema (scaffold)
└── docs/
    ├── deployment-notes.md   # Docker/Windows setup + troubleshooting
    ├── scoring-model.md      # How the Opportunity Score works (plain English)
    └── architecture/         # Design standards + Texas data source catalog
```

**How the pieces connect:** `connectors/` fetch external data → `data/etl/`
writes it into the PostGIS tables in `data/sql/` → scoring ranks parcels → the
`app/` map shows the result.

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

## Testing the database

```bash
# List the tables
docker compose exec postgis psql -U postgres -d texas_land_gis -c "\dt"

# Confirm PostGIS is installed
docker compose exec postgis psql -U postgres -d texas_land_gis -c "SELECT postgis_version();"

# Run the scoring function against the sample data
docker compose exec postgis psql -U postgres -d texas_land_gis -c "SELECT * FROM calculate_opportunity_scores();"
```

> The SQL files in `data/sql/` only run the **first** time the database is
> created (i.e. on an empty volume). If you change them, re-run with a clean
> database: `docker compose down -v && docker compose up -d`.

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
