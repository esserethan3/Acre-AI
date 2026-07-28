-- =====================================================================
-- Acre-AI unified schema — the engine is the system of record.
--
-- Supersedes the platform's original data/sql/01_schema.sql for the parcels
-- table: geometry is standardized to EPSG:4326 and generic (a centroid POINT
-- from cad_local today, a full POLYGON later from StratMap/CAD), and the columns
-- match what the scoring engine actually reads + what the map shows.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS postgis;

-- Parcels — loaded by platform/etl/load_cad_local.py from cad_local/*.json,
-- which txgio_pull.py fills for free (owner, acreage, tenure, centroid).
CREATE TABLE IF NOT EXISTS parcels (
    apn                 TEXT PRIMARY KEY,
    county              TEXT NOT NULL,
    geom                GEOMETRY(Geometry, 4326),   -- point now, polygon later
    gross_acres         NUMERIC,
    owner_name          TEXT,
    owner_out_of_state  BOOLEAN,
    owner_is_entity     BOOLEAN,
    owner_occupied      BOOLEAN,
    tenure_years        NUMERIC,
    land_value          NUMERIC,
    source              TEXT,
    as_of               DATE,
    updated_at          TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_parcels_geom   ON parcels USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_parcels_county ON parcels (county);

-- Engine output — Phase 2 writes here (one row per parcel × strategy).
CREATE TABLE IF NOT EXISTS parcel_scores (
    apn           TEXT REFERENCES parcels(apn) ON DELETE CASCADE,
    strategy      TEXT NOT NULL,
    score         NUMERIC,
    band_lo       NUMERIC,
    band_hi       NUMERIC,
    gates_passed  BOOLEAN,
    conduct       TEXT,          -- STANDARD | SENSITIVE (conduct quarantine)
    water         NUMERIC,
    physical      NUMERIC,
    entitlement   NUMERIC,
    financial     NUMERIC,
    location      NUMERIC,
    acquisition   NUMERIC,
    scored_at     TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (apn, strategy)
);
CREATE INDEX IF NOT EXISTS idx_scores_score ON parcel_scores (score DESC);
