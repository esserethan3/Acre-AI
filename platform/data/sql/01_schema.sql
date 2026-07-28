-- =====================================================================
-- Texas Land Acquisition GIS MVP — database schema
-- Runs automatically on first `docker compose up` (empty DB volume).
-- Coordinate system: NAD83 geographic (SRID 4269), common for US parcels.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

-- ---------------------------------------------------------------------
-- Parcels: the core land records.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS parcels (
    parcel_id         SERIAL PRIMARY KEY,
    geoid             VARCHAR(50) UNIQUE,
    geometry          GEOMETRY(MultiPolygon, 4269),
    county            VARCHAR(100),
    acres             DECIMAL(10,2),
    land_value        DECIMAL(15,2),
    improvement_value DECIMAL(15,2),
    total_value       DECIMAL(15,2),
    owner_name        VARCHAR(255),
    owner_address     TEXT,
    last_sale_date    DATE,
    last_sale_price   DECIMAL(15,2),
    created_at        TIMESTAMP DEFAULT NOW(),
    updated_at        TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_parcels_geometry ON parcels USING GIST (geometry);
CREATE INDEX IF NOT EXISTS idx_parcels_county   ON parcels (county);

-- ---------------------------------------------------------------------
-- Ownership: who owns a parcel (supports fractional / multiple owners).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ownership (
    ownership_id      SERIAL PRIMARY KEY,
    parcel_id         INTEGER REFERENCES parcels(parcel_id),
    owner_name        VARCHAR(255),
    owner_type        VARCHAR(50),
    ownership_percent DECIMAL(5,2),
    acquisition_date  DATE
);

-- ---------------------------------------------------------------------
-- Flood zones (risk layer, e.g. FEMA).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS flood_zones (
    flood_id   SERIAL PRIMARY KEY,
    geometry   GEOMETRY(MultiPolygon, 4269),
    zone_type  VARCHAR(10),
    risk_level VARCHAR(20)
);

CREATE INDEX IF NOT EXISTS idx_flood_geometry ON flood_zones USING GIST (geometry);

-- ---------------------------------------------------------------------
-- Infrastructure projects (e.g. TxDOT roads, utilities).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS infrastructure_projects (
    project_id            SERIAL PRIMARY KEY,
    project_name          VARCHAR(255),
    project_type          VARCHAR(100),
    geometry              GEOMETRY(Point, 4269),
    status                VARCHAR(50),
    estimated_completion  DATE
);

CREATE INDEX IF NOT EXISTS idx_infra_geometry ON infrastructure_projects USING GIST (geometry);

-- ---------------------------------------------------------------------
-- Distress signals (probate, tax sale, foreclosure, etc.).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS distress_signals (
    signal_id   SERIAL PRIMARY KEY,
    parcel_id   INTEGER REFERENCES parcels(parcel_id),
    signal_type VARCHAR(50),
    signal_date DATE,
    description TEXT,
    source      VARCHAR(100)
);

CREATE INDEX IF NOT EXISTS idx_distress_parcel ON distress_signals (parcel_id);

-- ---------------------------------------------------------------------
-- Opportunity scores (output of the weekly scoring run).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS opportunity_scores (
    score_id             SERIAL PRIMARY KEY,
    parcel_id            INTEGER REFERENCES parcels(parcel_id),
    score_date           DATE DEFAULT CURRENT_DATE,
    score_profile        VARCHAR(30) DEFAULT 'balanced',
    motivation_score     DECIMAL(5,2),  -- seller likely to sell
    growth_score         DECIMAL(5,2),  -- development upside
    developability_score DECIMAL(5,2),  -- room to build / raw-land share
    price_score          DECIMAL(5,2),  -- undervalued vs county comps
    penalty              DECIMAL(5,2),  -- deal-killers (flood)
    total_score          DECIMAL(5,2),
    rank                 INTEGER
);

CREATE INDEX IF NOT EXISTS idx_scores_date ON opportunity_scores (score_date);

-- ---------------------------------------------------------------------
-- Refresh log: bookkeeping for each ETL / scoring run.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS refresh_log (
    log_id            SERIAL PRIMARY KEY,
    refresh_type      VARCHAR(50),
    status            VARCHAR(20),
    records_processed INTEGER,
    started_at        TIMESTAMP,
    completed_at      TIMESTAMP,
    error_message     TEXT
);
