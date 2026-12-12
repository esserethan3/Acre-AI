-- Re-apply hand-refined chain results (schema/_title_load/tract_chain2.tsv, gap_class2.tsv) over the county sweep (055).
-- Run after 055_tract_chain.sql. Today: the two Block 35 tracts reviewed by hand in Oct 2026 (6053, 6064).
\set ON_ERROR_STOP on
CREATE TEMP TABLE _c2 (tract_id bigint, conveyances int, surface_steps int, surface_gaps int, mineral_gaps int, first_date date, last_date date,
  has_patent boolean, surface_gaps_source_found int, surface_gaps_no_record int, mineral_gaps_no_record int, class text, holders int);
\copy _c2 FROM '/schema/_title_load/tract_chain2.tsv'
CREATE TEMP TABLE _g2 (tract_id text, instrument_id text, recorded_date text, estate text, kind text, src text);
\copy _g2 FROM '/schema/_title_load/gap_class2.tsv'
BEGIN;
DELETE FROM tract_chain WHERE tract_id IN (SELECT tract_id FROM _c2);
INSERT INTO tract_chain (tract_id, conveyances, surface_steps, surface_gaps, mineral_gaps, first_date, last_date, has_patent,
  surface_gaps_source_found, surface_gaps_no_record, mineral_gaps_no_record, class, holders) SELECT * FROM _c2;
DELETE FROM chain_gap WHERE tract_id IN (SELECT DISTINCT tract_id::bigint FROM _g2);
INSERT INTO chain_gap SELECT tract_id::bigint, instrument_id::bigint, nullif(recorded_date,'None')::date, estate, kind, nullif(src,'')::bigint FROM _g2;
COMMIT;
ANALYZE tract_chain; ANALYZE chain_gap;
SELECT t.county_fips, c.class, count(*) FROM tract_chain c JOIN survey_tract t ON t.id = c.tract_id GROUP BY 1, 2 ORDER BY 1, 3 DESC;
