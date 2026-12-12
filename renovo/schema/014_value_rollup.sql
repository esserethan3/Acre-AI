-- Working-interest and total appraised value, alongside royalty value.
--
-- val_ri is royalty value, which is the right headline for a mineral buyer but
-- a poor description of a county. Crane appraises $1.10bn of minerals, of which
-- $967.8m is working interest held by 1,325 accounts and only $131.8m is
-- royalty across 43,817. Shading the map on val_ri alone shows Crane as a $92m
-- county -- off by an order of magnitude, and in a way that looks like a bug.
--
-- The data was always there: survey_tract.val_wi is filled by step 7 and
-- lease_sheet.wi_value by the loader. Only the rollup and the columns were
-- missing.

\set ON_ERROR_STOP on

ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS val_total bigint;
ALTER TABLE county       ADD COLUMN IF NOT EXISTS val_wi    bigint;
ALTER TABLE county       ADD COLUMN IF NOT EXISTS val_total bigint;

CREATE INDEX IF NOT EXISTS tract_val_total_idx
    ON survey_tract (county_fips, val_total DESC);
