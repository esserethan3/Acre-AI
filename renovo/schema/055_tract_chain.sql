-- Chain-of-title summary per tract (title.chain run over every tract; see api/title_api.build_chain).
--   reads /schema/_title_load/tract_chain.tsv and gap_class.tsv (from the chain sweep in ~/chainrun on the VM)
-- class: COMPLETE_FROM_PATENT / COMPLETE_NO_PATENT = no surface gaps; LINKABLE = every surface gap has an earlier deed
-- to the grantor elsewhere in the county's records (land link missing, not the record); FEW_/MANY_RECORD_GAPS = 1-2 / 3+
-- surface gaps with no earlier deed to the grantor anywhere in the records held; NO_DEEDS = no conveyance tied to the tract.
\set ON_ERROR_STOP on
DROP TABLE IF EXISTS tract_chain;
CREATE TABLE tract_chain (tract_id bigint PRIMARY KEY, conveyances int, surface_steps int, surface_gaps int, mineral_gaps int,
  first_date date, last_date date, has_patent boolean, surface_gaps_source_found int, surface_gaps_no_record int,
  mineral_gaps_no_record int, class text, holders int, built timestamptz DEFAULT now());
\copy tract_chain (tract_id, conveyances, surface_steps, surface_gaps, mineral_gaps, first_date, last_date, has_patent, surface_gaps_source_found, surface_gaps_no_record, mineral_gaps_no_record, class, holders) FROM '/schema/_title_load/tract_chain.tsv'
DROP TABLE IF EXISTS chain_gap;
CREATE TABLE chain_gap (tract_id bigint, instrument_id bigint, recorded_date date, estate text, kind text, source_instrument_id bigint);
CREATE TEMP TABLE _g (tract_id text, instrument_id text, recorded_date text, estate text, kind text, src text);
\copy _g FROM '/schema/_title_load/gap_class.tsv'
INSERT INTO chain_gap SELECT tract_id::bigint, instrument_id::bigint, nullif(recorded_date,'None')::date, estate, kind, nullif(src,'')::bigint FROM _g;
CREATE INDEX ON chain_gap (tract_id);
SELECT class, count(*), sum(conveyances) conveyances FROM tract_chain GROUP BY 1 ORDER BY 2 DESC;
