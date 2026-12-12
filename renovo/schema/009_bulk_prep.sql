-- Permian mineral platform -- prepare for a statewide bulk load
--
-- Maintaining a GiST index while inserting 13 million parcels costs several
-- times what building it once afterwards does. Drop the heavy indexes, load,
-- then re-run 003_indexes.sql (now idempotent) and 005_link.sql.
--
-- Only run this before a large load. It is not needed for a single county.

DROP INDEX IF EXISTS parcel_geom_idx;
DROP INDEX IF EXISTS well_geom_idx;
DROP INDEX IF EXISTS well_lateral_geom_idx;
DROP INDEX IF EXISTS survey_tract_geom_idx;
DROP INDEX IF EXISTS parcel_owner_trgm_idx;
DROP INDEX IF EXISTS parcel_prop_idx;
DROP INDEX IF EXISTS parcel_geo_idx;
DROP INDEX IF EXISTS parcel_county_idx;
DROP INDEX IF EXISTS well_county_idx;
DROP INDEX IF EXISTS well_api8_idx;
DROP INDEX IF EXISTS well_lateral_county_idx;

-- autovacuum chasing a bulk load is wasted work; it resumes on re-enable
ALTER TABLE parcel       SET (autovacuum_enabled = false);
ALTER TABLE well         SET (autovacuum_enabled = false);
ALTER TABLE well_lateral SET (autovacuum_enabled = false);
ALTER TABLE survey_tract SET (autovacuum_enabled = false);
