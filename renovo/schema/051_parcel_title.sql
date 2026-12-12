-- Parcel title: appraisal-roll parcels linked to the clerk documents on the same town lot (built by db/title/build_links.py),
-- plus the lookups the title report uses. Rural parcels reach their documents through the survey tracts under them (API).
--   load: \i /schema/051_parcel_title.sql   (reads /schema/_title_load/*.tsv)
\set ON_ERROR_STOP on
CREATE TABLE IF NOT EXISTS parcel_lot (
    parcel_id bigint NOT NULL REFERENCES parcel(id) ON DELETE CASCADE, lot text, block text, subdivision text, sub_key text, town text);
CREATE INDEX IF NOT EXISTS parcel_lot_parcel ON parcel_lot (parcel_id);
CREATE TABLE IF NOT EXISTS parcel_instrument (
    parcel_id bigint NOT NULL REFERENCES parcel(id) ON DELETE CASCADE,
    instrument_id bigint NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    how text NOT NULL, lot text, block text, sub_key text, PRIMARY KEY (parcel_id, instrument_id));
CREATE INDEX IF NOT EXISTS parcel_instrument_inst ON parcel_instrument (instrument_id);

BEGIN;
TRUNCATE parcel_lot;
\copy parcel_lot FROM '/schema/_title_load/parcel_lot.tsv'
DELETE FROM parcel_instrument WHERE how = 'lot';
CREATE TEMP TABLE _pi (parcel_id bigint, instrument_id bigint, how text, lot text, block text, sub_key text);
\copy _pi FROM '/schema/_title_load/parcel_instrument.tsv'
INSERT INTO parcel_instrument SELECT DISTINCT ON (parcel_id, instrument_id) * FROM _pi
  WHERE EXISTS (SELECT 1 FROM instrument i WHERE i.id = _pi.instrument_id) ON CONFLICT DO NOTHING;
COMMIT;

-- address search
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS parcel_situs_trgm ON parcel USING gin (upper(situs_address) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS party_norm_idx2 ON instrument_party (name_norm);

SELECT p.county_fips, count(DISTINCT pi.parcel_id) parcels, count(*) links FROM parcel_instrument pi JOIN parcel p ON p.id = pi.parcel_id GROUP BY 1;
CREATE INDEX IF NOT EXISTS parcel_legal_trgm ON parcel USING gin (upper(legal_desc) gin_trgm_ops);
CREATE INDEX IF NOT EXISTS parcel_ownernorm_trgm2 ON parcel USING gin (owner_norm gin_trgm_ops);
