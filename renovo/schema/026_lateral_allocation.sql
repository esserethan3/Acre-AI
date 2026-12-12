-- Whole horizontal laterals with their API number (load/load_laterals.py).
-- well_lateral keeps the anonymous map segments; this is the per-well copy.
\set ON_ERROR_STOP on

CREATE TABLE IF NOT EXISTS well_lateral_path (
    id          bigserial PRIMARY KEY,
    county_fips char(5) NOT NULL,          -- county bundle the lateral came from
    api8        char(8) NOT NULL,          -- the well's API; its county can differ
    api10       text,
    stcode      text,                      -- H1, H2 ... one per lateral of a well
    surface_id  text,
    bottom_id   text,
    feet        numeric,
    geom        geometry(MultiLineString, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS well_lateral_path_api_idx  ON well_lateral_path (api8);
CREATE INDEX IF NOT EXISTS well_lateral_path_geom_idx ON well_lateral_path USING gist (geom);

CREATE TABLE IF NOT EXISTS stage_lateral_path (
    county_fips char(5), api8 char(8), api10 text, stcode text,
    surface_id text, bottom_id text, wkt text);
