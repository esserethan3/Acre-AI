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
    -- Drillers'-report evidence (TWDB/TDLR), filled county-wide by
    -- bulk/twdb_wells_bulk.py. existing_well is asymmetric on purpose: TRUE or
    -- NULL, never FALSE, because the report database starts in Feb 2001 and an
    -- older well simply is not in it. Absence is not proof of absence.
    existing_well              BOOLEAN,
    area_supply_well_count     INTEGER,
    area_well_median_depth_ft  NUMERIC,
    -- Share of the parcel inside a FEMA Special Flood Hazard Area, filled
    -- county-wide by bulk/terrain_bulk.py against the parcel POLYGON, not a
    -- centroid. NULL is not "no flood": Parcel.sfha_fraction defaults to 0.0,
    -- so an unfilled parcel is scored as flood-free, which is optimistic.
    sfha_fraction              NUMERIC,
    -- Box relief / sqrt(parcel area) from USGS 3DEP, filled by
    -- bulk/terrain_bulk.py. NULL is honest here and the engine treats it that
    -- way: score_physical skips the terrain deduction and attenuates
    -- confidence rather than assuming flat ground.
    avg_slope_pct              NUMERIC,
    -- The twelve intake passes and the PUC water/sewer CCN as one document,
    -- keyed without the `parcel.` prefix (etl/load_cad_local.site_document):
    -- highway_m, in_city, zoning_class, school_rating, rail_m, env_site_m,
    -- water_ccn ... NULL = no pass has touched the parcel. A pass that ran and
    -- found nothing leaves its own marker inside ("NONE", env_checked_m), so
    -- "unmeasured" and "measured absent" never share a value. The engine reads
    -- water_ccn (public supply vs. well); the exporter renders the rest.
    site                       JSONB,
    source              TEXT,
    -- What we are ALLOWED to do with this row's attribute values, as a
    -- landingest.License code ('public_record', 'proprietary:regrid', ...).
    -- `source` says where the row came from; `license` says what may leave the
    -- building with it. Without this column a purge-on-termination clause is a
    -- promise we cannot execute and an export cannot be gated — see
    -- docs/data-licensing.md.
    --
    -- Row-level, not field-level, because a parcels row is loaded whole from one
    -- county file. If a loader ever merges two sources into one row, this has to
    -- become per-field before that lands.
    license             TEXT NOT NULL DEFAULT 'public_record',
    as_of               DATE,
    updated_at          TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_parcels_geom   ON parcels USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_parcels_county ON parcels (county);

-- Migration for databases created before the column existed. CREATE TABLE
-- IF NOT EXISTS above is a no-op on those, so without this they never get it.
-- MUST precede the index below: on a legacy database the index would otherwise
-- be created against a column that does not exist yet, error, and never be
-- retried -- leaving the purge query unindexed on exactly the databases that
-- have been around long enough to hold data.
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS license TEXT NOT NULL DEFAULT 'public_record';
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS existing_well BOOLEAN;
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS area_supply_well_count INTEGER;
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS area_well_median_depth_ft NUMERIC;
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS sfha_fraction NUMERIC;
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS avg_slope_pct NUMERIC;
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS site JSONB;

-- Partial: only licensed rows need finding, and they are the rare case.
CREATE INDEX IF NOT EXISTS idx_parcels_license ON parcels (license)
    WHERE license <> 'public_record';

-- The site document is queried by containment — every parcel with
-- site @> '{"water_ccn": "CITY OF CHICO"}', every one with a floodway share —
-- and a GIN index over jsonb_path_ops is what makes @> an index scan rather
-- than a scan of 12 million documents. Proximity questions belong to the
-- GiST index above through ST_DWithin, never ST_Distance(...) < x, which
-- cannot use it.
CREATE INDEX IF NOT EXISTS idx_parcels_site ON parcels USING GIN (site jsonb_path_ops);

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
