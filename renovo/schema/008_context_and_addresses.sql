-- Permian mineral platform -- statewide context + owner mailing addresses
--
-- Two gaps this closes:
--   1. Only loaded counties were in the county table, so the map had nothing to
--      draw for the rest of Texas. All 254 go in; is_loaded says which carry
--      data, and the API only offers those as choices.
--   2. mineral_owner held name/city/state but not the mailing address, which is
--      the reason anyone looks an owner up in the first place.

ALTER TABLE county ADD COLUMN IF NOT EXISTS is_loaded boolean NOT NULL DEFAULT false;
COMMENT ON COLUMN county.is_loaded IS
    'True when this county has tracts, wells and parcels loaded. False rows are '
    'outline-only, drawn for context.';
UPDATE county SET is_loaded = true
WHERE  EXISTS (SELECT 1 FROM survey_tract t WHERE t.county_fips = county.fips);

-- the state outline, drawn heavier than the county lines
CREATE TABLE IF NOT EXISTS state_boundary (
    abbr char(2) PRIMARY KEY,
    name text NOT NULL,
    geom geometry(MultiPolygon, 4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS state_boundary_geom_idx ON state_boundary USING gist (geom);

-- owner contact detail
ALTER TABLE mineral_owner ADD COLUMN IF NOT EXISTS in_care_of  text;
ALTER TABLE mineral_owner ADD COLUMN IF NOT EXISTS street      text;
ALTER TABLE mineral_owner ADD COLUMN IF NOT EXISTS zip         text;
ALTER TABLE mineral_owner ADD COLUMN IF NOT EXISTS mail_line   text;
COMMENT ON COLUMN mineral_owner.mail_line IS
    'The address as one line, ready to print on an envelope.';

CREATE INDEX IF NOT EXISTS mineral_owner_state_idx ON mineral_owner (state_abbr);
