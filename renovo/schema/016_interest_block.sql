-- Block and section on the mineral interest, for a third placement path.
--
-- Abstract matching needs the roll to print an abstract; the lease path needs a
-- real RRC lease number. Ector has neither -- its description gives
-- "T&P T1S BLK 43 SEC 11" and its lease ids are CAD-internal -- so 157,868
-- interests had no way to reach a tract.
--
-- The survey grid stores a block WITH its township ("43 T2S", "B15"), so the
-- match normalises both sides: letters and digits only, uppercased.

\set ON_ERROR_STOP on

ALTER TABLE mineral_interest ADD COLUMN IF NOT EXISTS block   text;
ALTER TABLE mineral_interest ADD COLUMN IF NOT EXISTS section text;

ALTER TABLE mineral_interest ADD COLUMN IF NOT EXISTS block_key text
    GENERATED ALWAYS AS (regexp_replace(upper(coalesce(block, '')),
                                        '[^A-Z0-9]', '', 'g')) STORED;
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS block_key text
    GENERATED ALWAYS AS (regexp_replace(upper(coalesce(block, '')),
                                        '[^A-Z0-9]', '', 'g')) STORED;

CREATE INDEX IF NOT EXISTS tract_block_sec_idx
    ON survey_tract (county_fips, block_key, section);
CREATE INDEX IF NOT EXISTS interest_block_sec_idx
    ON mineral_interest (county_fips, block_key, section)
    WHERE tract_id IS NULL;
