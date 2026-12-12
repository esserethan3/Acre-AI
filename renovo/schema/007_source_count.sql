-- Permian mineral platform -- record the source row count per county.
--
-- Without this there is no way to prove a load did not duplicate rows: the
-- interest table's own primary key can never disagree with itself. The loader
-- writes what the flat file actually contained, and verify.py asserts the
-- loaded count matches.
ALTER TABLE county ADD COLUMN IF NOT EXISTS mineral_records_source integer;
COMMENT ON COLUMN county.mineral_records_source IS
    'Royalty records read from the CAD flat file. mineral_interest for this '
    'county must equal it exactly; anything more means a join fanned out.';
