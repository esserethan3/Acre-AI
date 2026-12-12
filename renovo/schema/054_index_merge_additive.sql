-- Additive merge of a re-run of the handwritten-index adapter (index_transcript).
-- Unlike 019 it never deletes: instruments already loaded keep their ids, so OCR'd pages (deed_target /
-- deed_ocr_text), page-read legals (instrument_legal seq >= 100) and parcel links stay attached.
-- New instruments are inserted; parties, index legals (seq < 100) and lots are added where missing.
--   reads /schema/_clerk_load_idx2/stage_*.tsv
\set ON_ERROR_STOP on
\timing on
BEGIN;
TRUNCATE stage_instrument, stage_party, stage_legal, stage_ref, stage_source_file, stage_probate, stage_court, stage_type_map, stage_lot, stage_idx_book, stage_idx_page, stage_page_sample;
\copy stage_instrument (county_fips, series, inst_key, inst_number, volume, page, inst_type_raw, recorded_date, instrument_date, description, adapter, source_path, source_page, confidence, flags) FROM '/schema/_clerk_load_idx2/stage_instrument.tsv'
\copy stage_party (county_fips, series, inst_key, role, seq, name_raw, name_norm, is_entity) FROM '/schema/_clerk_load_idx2/stage_party.tsv'
\copy stage_legal (county_fips, series, inst_key, seq, aliquot, section, block, township, survey, abstract, acres) FROM '/schema/_clerk_load_idx2/stage_legal.tsv'
\copy stage_lot (county_fips, series, inst_key, seq, lot, part, block, subdivision, sub_key, town) FROM '/schema/_clerk_load_idx2/stage_lot.tsv'
\copy stage_type_map (county_fips, raw, canonical, category) FROM '/schema/_clerk_load_idx2/stage_type_map.tsv'

INSERT INTO inst_type_map (county_fips, raw, canonical, category)
SELECT DISTINCT ON (county_fips, raw) county_fips, raw, canonical, category FROM stage_type_map ORDER BY county_fips, raw
ON CONFLICT (county_fips, raw) DO UPDATE SET canonical = EXCLUDED.canonical, category = EXCLUDED.category;

CREATE TEMP TABLE _before AS SELECT count(*) n FROM instrument WHERE adapter = 'index_transcript';

INSERT INTO instrument (county_fips, series, inst_key, inst_number, volume, page, inst_type_raw, inst_type, category,
                        recorded_date, instrument_date, description, adapter, source_page, confidence, flags)
SELECT DISTINCT ON (s.county_fips, s.series, s.inst_key)
       s.county_fips, s.series, s.inst_key, s.inst_number, s.volume, s.page, s.inst_type_raw,
       coalesce(mc.canonical, md.canonical, 'UNKNOWN'), coalesce(mc.category, md.category, 'OTHER'),
       s.recorded_date, s.instrument_date, nullif(s.description, ''), s.adapter, s.source_page, s.confidence, nullif(s.flags, '')
FROM stage_instrument s
LEFT JOIN inst_type_map mc ON mc.county_fips = s.county_fips AND mc.raw = s.inst_type_raw
LEFT JOIN inst_type_map md ON md.county_fips IS NULL AND md.raw = s.inst_type_raw
ORDER BY s.county_fips, s.series, s.inst_key, (coalesce(s.description, '') <> '') DESC, s.source_path, s.source_page
ON CONFLICT (county_fips, series, inst_key) DO NOTHING;

INSERT INTO instrument_party (instrument_id, role, seq, name_raw, name_norm, is_entity)
SELECT DISTINCT ON (i.id, p.role, p.name_raw) i.id, p.role, p.seq, p.name_raw, p.name_norm, p.is_entity
FROM stage_party p
JOIN instrument i ON i.county_fips = p.county_fips AND i.series = p.series AND i.inst_key = p.inst_key AND i.adapter = 'index_transcript'
WHERE NOT EXISTS (SELECT 1 FROM instrument_party x WHERE x.instrument_id = i.id)
ORDER BY i.id, p.role, p.name_raw, p.seq
ON CONFLICT DO NOTHING;

UPDATE instrument i SET grantor_count = c.gr, grantee_count = c.ge
FROM (SELECT p.instrument_id, count(*) FILTER (WHERE role = 'grantor') gr, count(*) FILTER (WHERE role = 'grantee') ge
      FROM instrument_party p JOIN instrument j ON j.id = p.instrument_id AND j.adapter = 'index_transcript' GROUP BY 1) c
WHERE c.instrument_id = i.id AND i.grantor_count IS DISTINCT FROM c.gr;

INSERT INTO instrument_legal (instrument_id, seq, aliquot, section, block, township, survey, abstract, acres)
SELECT DISTINCT ON (i.id, l.seq) i.id, l.seq, l.aliquot, l.section, l.block, l.township, l.survey, l.abstract, l.acres
FROM stage_legal l
JOIN instrument i ON i.county_fips = l.county_fips AND i.series = l.series AND i.inst_key = l.inst_key AND i.adapter = 'index_transcript'
WHERE l.seq < 100 AND NOT EXISTS (SELECT 1 FROM instrument_legal x WHERE x.instrument_id = i.id AND x.seq < 100)
ORDER BY i.id, l.seq
ON CONFLICT DO NOTHING;

INSERT INTO instrument_lot (instrument_id, seq, lot, part, block, subdivision, sub_key, town)
SELECT DISTINCT ON (i.id, l.lot, l.block, l.sub_key) i.id, l.seq, l.lot, l.part, l.block, l.subdivision, l.sub_key, l.town
FROM stage_lot l
JOIN instrument i ON i.county_fips = l.county_fips AND i.series = l.series AND i.inst_key = l.inst_key AND i.adapter = 'index_transcript'
WHERE NOT EXISTS (SELECT 1 FROM instrument_lot x WHERE x.instrument_id = i.id AND x.lot = l.lot
                  AND coalesce(x.block, '') = coalesce(l.block, '') AND coalesce(x.sub_key, '') = coalesce(l.sub_key, ''))
ORDER BY i.id, l.lot, l.block, l.sub_key, l.seq
ON CONFLICT DO NOTHING;
COMMIT;

ANALYZE instrument; ANALYZE instrument_legal;
UPDATE instrument_legal l SET tract_id = t.id, match_method = 'abstract'
FROM instrument i, survey_tract t
WHERE l.instrument_id = i.id AND i.adapter = 'index_transcript' AND l.tract_id IS NULL AND l.abstract IS NOT NULL
  AND t.county_fips = i.county_fips AND t.label_num = ltrim(l.abstract, '0') AND (l.section IS NULL OR t.section IS NULL OR t.section = l.section);
WITH pick AS (SELECT DISTINCT ON (county_fips, block_key, section) county_fips, block_key, section, id FROM survey_tract
              WHERE county_fips = '48317' AND block_key <> '' AND coalesce(section, '') <> ''
              ORDER BY county_fips, block_key, section, acres DESC NULLS LAST, id)
UPDATE instrument_legal l SET tract_id = p.id, match_method = 'block_section'
FROM instrument i, pick p
WHERE l.instrument_id = i.id AND i.adapter = 'index_transcript' AND l.tract_id IS NULL
  AND l.block_key <> '' AND l.section IS NOT NULL AND p.county_fips = i.county_fips AND p.block_key = l.block_key AND p.section = l.section;
-- county school land: 'League 259 (Borden CSL)' -> the tract whose survey is that county's CSL and section is the league;
-- with no county named, only when the league number is unique among the county's CSL tracts
WITH csl AS (SELECT county_fips, section, id, survey_name, count(*) OVER (PARTITION BY county_fips, section) n
             FROM survey_tract WHERE survey_name ~ 'CSL$')
UPDATE instrument_legal l SET tract_id = c.id, match_method = 'csl_league'
FROM instrument i, csl c
WHERE l.instrument_id = i.id AND i.adapter = 'index_transcript' AND l.tract_id IS NULL AND l.survey ~ 'CSL$'
  AND c.county_fips = i.county_fips AND c.section = l.section
  AND (c.survey_name = l.survey OR (l.survey = 'CSL' AND c.n = 1));
\set county 48317
\i /schema/050_legal_link_fallback.sql

SELECT (SELECT n FROM _before) before, count(*) after FROM instrument WHERE adapter = 'index_transcript';
SELECT series, count(*), min(recorded_date), max(recorded_date) FROM instrument WHERE adapter = 'index_transcript' GROUP BY 1 ORDER BY 2 DESC;
SELECT 'csl league links' k, count(*) FROM instrument_legal WHERE match_method='csl_league'
UNION ALL SELECT 'on tracts' k, count(DISTINCT l.instrument_id) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
WHERE i.adapter = 'index_transcript' AND l.tract_id IS NOT NULL
UNION ALL SELECT 'with lots', count(DISTINCT l.instrument_id) FROM instrument_lot l JOIN instrument i ON i.id = l.instrument_id WHERE i.adapter = 'index_transcript'
UNION ALL SELECT 'deed pages still attached', count(*) FROM deed_ocr_text d JOIN instrument i ON i.id = d.instrument_id
UNION ALL SELECT 'deed pages total', count(*) FROM deed_ocr_text;
