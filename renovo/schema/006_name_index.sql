-- Permian mineral platform -- normalised lease-name columns
--
-- Step 3b of 005_link.sql matches a well to a lease sheet by name when the RRC
-- lease id is missing. Computing upper(regexp_replace(...)) on both sides at
-- query time meant two sequential scans and a regex per row: 69 seconds on six
-- counties. Storing the normalised form and indexing it turns that into an
-- index join.
--
-- Safe to run on an existing database; 002_tables.sql now creates these on a
-- fresh one, in which case this file is a no-op.

ALTER TABLE well ADD COLUMN IF NOT EXISTS lease_name_norm text
    GENERATED ALWAYS AS
    (upper(regexp_replace(coalesce(lease_name, ''), '[^A-Za-z0-9 ]', ' ', 'g'))) STORED;

ALTER TABLE lease_sheet ADD COLUMN IF NOT EXISTS lease_name_norm text
    GENERATED ALWAYS AS
    (upper(regexp_replace(coalesce(lease_name, ''), '[^A-Za-z0-9 ]', ' ', 'g'))) STORED;

CREATE INDEX IF NOT EXISTS well_lease_name_norm_idx
    ON well (county_fips, lease_name_norm) WHERE lease_sheet_id IS NULL;
CREATE INDEX IF NOT EXISTS lease_sheet_name_norm_idx
    ON lease_sheet (county_fips, lease_name_norm);

ANALYZE well;
ANALYZE lease_sheet;
