-- Re-key the handwritten-index instruments (adapter index_transcript, Martin) after the 30 Oct adapter fixes:
--   * page ranges ('286-7') keep their first page (were read as 2867);
--   * index rows citing the same series/volume/page are one instrument only when their parties overlap; otherwise
--     they become separate instruments (keys v<vol>p<page>.2, .3 ...).
-- Instrument ids are kept wherever possible (deed/lease OCR, lease readings, parcel links and chain gaps hang off them):
-- each existing instrument is renamed to the new key that holds most of its index rows; where two existing instruments
-- land on one key the one with dependents wins and the other's dependents are moved to it. Index-derived parties,
-- legals (seq < 100) and lots (seq < 100) are then rebuilt from the fresh extraction, and new instruments inserted.
--   reads /schema/_clerk_load_idx2/stage_*.tsv and keymap.tsv (written by clerk extract with the new adapter)
\set ON_ERROR_STOP on
\timing on
BEGIN;
TRUNCATE stage_instrument, stage_party, stage_legal, stage_ref, stage_source_file, stage_probate, stage_court, stage_type_map, stage_lot, stage_idx_book, stage_idx_page, stage_page_sample;
\copy stage_instrument (county_fips, series, inst_key, inst_number, volume, page, inst_type_raw, recorded_date, instrument_date, description, adapter, source_path, source_page, confidence, flags) FROM '/schema/_clerk_load_idx2/stage_instrument.tsv'
\copy stage_party (county_fips, series, inst_key, role, seq, name_raw, name_norm, is_entity) FROM '/schema/_clerk_load_idx2/stage_party.tsv'
\copy stage_legal (county_fips, series, inst_key, seq, aliquot, section, block, township, survey, abstract, acres) FROM '/schema/_clerk_load_idx2/stage_legal.tsv'
\copy stage_lot (county_fips, series, inst_key, seq, lot, part, block, subdivision, sub_key, town) FROM '/schema/_clerk_load_idx2/stage_lot.tsv'
\copy stage_type_map (county_fips, raw, canonical, category) FROM '/schema/_clerk_load_idx2/stage_type_map.tsv'
CREATE TEMP TABLE _km (county_fips text, series text, old_key text, new_key text);
\copy _km FROM '/schema/_clerk_load_idx2/keymap.tsv'
INSERT INTO inst_type_map (county_fips, raw, canonical, category)
SELECT DISTINCT ON (county_fips, raw) county_fips, raw, canonical, category FROM stage_type_map ORDER BY county_fips, raw
ON CONFLICT (county_fips, raw) DO NOTHING;

CREATE TEMP TABLE _cnt AS SELECT series, inst_key, count(*) n FROM stage_instrument GROUP BY 1, 2;
-- 1. primary new key for every existing index instrument
CREATE TEMP TABLE _map AS
SELECT DISTINCT ON (i.id) i.id, i.series, i.inst_key AS old_key, coalesce(k.new_key, i.inst_key) AS new_key
FROM instrument i
LEFT JOIN _km k ON k.series = i.series AND k.old_key = i.inst_key
LEFT JOIN _cnt c ON c.series = k.series AND c.inst_key = k.new_key
WHERE i.county_fips = '48317' AND i.adapter = 'index_transcript'
ORDER BY i.id, coalesce(c.n, 0) DESC, (k.new_key LIKE '%.%'), k.new_key;
-- instruments from other adapters (hand abstracts) that already own a new key take part as fixed winners
INSERT INTO _map SELECT o.id, o.series, o.inst_key, o.inst_key FROM instrument o
WHERE o.county_fips = '48317' AND o.adapter <> 'index_transcript'
  AND EXISTS (SELECT 1 FROM _map m WHERE m.series = o.series AND m.new_key = o.inst_key);
CREATE TEMP TABLE _other AS SELECT id FROM instrument WHERE county_fips = '48317' AND adapter <> 'index_transcript' AND id IN (SELECT id FROM _map);
-- 2. winners where several existing instruments share a new key
CREATE TEMP TABLE _dep AS SELECT id, (EXISTS (SELECT 1 FROM deed_target d WHERE d.instrument_id = m.id) OR EXISTS (SELECT 1 FROM lease_target t WHERE t.instrument_id = m.id)
                                       OR EXISTS (SELECT 1 FROM lease_terms t WHERE t.instrument_id = m.id)) AS has_dep FROM _map m;
CREATE TEMP TABLE _win AS
SELECT DISTINCT ON (m.series, m.new_key) m.series, m.new_key, m.id AS winner
FROM _map m JOIN _dep d USING (id) ORDER BY m.series, m.new_key, (m.id IN (SELECT id FROM _other)) DESC, (m.old_key = m.new_key) DESC, d.has_dep DESC, m.id;
CREATE TEMP TABLE _lose AS SELECT m.id AS loser, w.winner FROM _map m JOIN _win w USING (series, new_key) WHERE m.id <> w.winner;
SELECT count(*) AS duplicates_merged FROM _lose;
-- move every dependent row from losers to winners (any table with an instrument_id-like column), then drop losers
DO $$
DECLARE r record; pk boolean;
BEGIN
  FOR r IN SELECT c.table_name, c.column_name FROM information_schema.columns c JOIN information_schema.tables t
             ON t.table_name = c.table_name AND t.table_schema = c.table_schema AND t.table_type = 'BASE TABLE'
           WHERE c.table_schema = 'public' AND c.column_name IN ('instrument_id', 'source_instrument_id', 'ref_instrument_id')
             AND c.table_name NOT IN ('instrument_party') AND c.table_name NOT LIKE 'stage_%' LOOP
    BEGIN
      EXECUTE format('UPDATE %I x SET %I = l.winner FROM _lose l WHERE x.%I = l.loser', r.table_name, r.column_name, r.column_name);
    EXCEPTION WHEN unique_violation THEN
      -- the winner already has its own row: keep the winner's, drop the loser's
      EXECUTE format('DELETE FROM %I x USING _lose l WHERE x.%I = l.loser', r.table_name, r.column_name);
    END;
  END LOOP;
END $$;
DELETE FROM instrument i USING _lose l WHERE i.id = l.loser;
-- 3. rename (two phases so keys can swap)
UPDATE instrument i SET inst_key = m.new_key || '~' FROM _map m JOIN _win w ON w.winner = m.id WHERE i.id = m.id AND m.old_key <> m.new_key AND i.adapter = 'index_transcript';
UPDATE instrument i SET inst_key = rtrim(inst_key, '~') WHERE i.county_fips = '48317' AND i.adapter = 'index_transcript' AND inst_key LIKE '%~';
-- 4. new instruments (split-off entries and rows that did not parse before)
INSERT INTO instrument (county_fips, series, inst_key, inst_number, volume, page, inst_type_raw, inst_type, category,
                        recorded_date, instrument_date, description, adapter, source_page, confidence, flags)
SELECT DISTINCT ON (s.county_fips, s.series, s.inst_key) s.county_fips, s.series, s.inst_key, s.inst_number, s.volume, s.page, s.inst_type_raw,
       'UNKNOWN', 'OTHER', s.recorded_date, s.instrument_date, nullif(s.description, ''), s.adapter, s.source_page, s.confidence, nullif(s.flags, '')
FROM stage_instrument s ORDER BY s.county_fips, s.series, s.inst_key, (coalesce(s.description, '') <> '') DESC, s.source_path, s.source_page
ON CONFLICT (county_fips, series, inst_key) DO NOTHING;
-- 5. refresh fields of every index instrument from its own index rows
UPDATE instrument i SET volume = s.volume, page = s.page, inst_type_raw = s.inst_type_raw,
       inst_type = coalesce(mc.canonical, md.canonical, 'UNKNOWN'), category = coalesce(mc.category, md.category, 'OTHER'),
       recorded_date = s.recorded_date, instrument_date = s.instrument_date, description = nullif(s.description, ''),
       source_page = s.source_page, confidence = s.confidence, flags = nullif(s.flags, '')
FROM (SELECT DISTINCT ON (series, inst_key) * FROM stage_instrument ORDER BY series, inst_key, (coalesce(description, '') <> '') DESC, source_path, source_page) s
LEFT JOIN inst_type_map mc ON mc.county_fips = s.county_fips AND mc.raw = s.inst_type_raw
LEFT JOIN inst_type_map md ON md.county_fips IS NULL AND md.raw = s.inst_type_raw
WHERE i.county_fips = s.county_fips AND i.series = s.series AND i.inst_key = s.inst_key AND i.adapter = 'index_transcript';
-- 6. rebuild index-derived children
DELETE FROM instrument_party p USING instrument i WHERE p.instrument_id = i.id AND i.county_fips = '48317' AND i.adapter = 'index_transcript';
DELETE FROM instrument_legal l USING instrument i WHERE l.instrument_id = i.id AND i.county_fips = '48317' AND i.adapter = 'index_transcript' AND l.seq < 100;
DELETE FROM instrument_lot o USING instrument i WHERE o.instrument_id = i.id AND i.county_fips = '48317' AND i.adapter = 'index_transcript' AND o.seq < 100;
INSERT INTO instrument_party (instrument_id, role, seq, name_raw, name_norm, is_entity)
SELECT DISTINCT ON (i.id, p.role, p.name_raw) i.id, p.role, p.seq, p.name_raw, p.name_norm, p.is_entity
FROM stage_party p JOIN instrument i ON i.county_fips = p.county_fips AND i.series = p.series AND i.inst_key = p.inst_key AND i.adapter = 'index_transcript'
ORDER BY i.id, p.role, p.name_raw, p.seq ON CONFLICT DO NOTHING;
UPDATE instrument i SET grantor_count = c.gr, grantee_count = c.ge
FROM (SELECT p.instrument_id, count(*) FILTER (WHERE role = 'grantor') gr, count(*) FILTER (WHERE role = 'grantee') ge
      FROM instrument_party p JOIN instrument j ON j.id = p.instrument_id AND j.adapter = 'index_transcript' AND j.county_fips = '48317' GROUP BY 1) c
WHERE c.instrument_id = i.id;
INSERT INTO instrument_legal (instrument_id, seq, aliquot, section, block, township, survey, abstract, acres)
SELECT DISTINCT ON (i.id, l.seq) i.id, l.seq, l.aliquot, l.section, l.block, l.township, l.survey, l.abstract, l.acres
FROM stage_legal l JOIN instrument i ON i.county_fips = l.county_fips AND i.series = l.series AND i.inst_key = l.inst_key AND i.adapter = 'index_transcript'
WHERE l.seq < 100 ORDER BY i.id, l.seq ON CONFLICT DO NOTHING;
INSERT INTO instrument_lot (instrument_id, seq, lot, part, block, subdivision, sub_key, town)
SELECT DISTINCT ON (i.id, l.lot, l.block, l.sub_key) i.id, l.seq, l.lot, l.part, l.block, l.subdivision, l.sub_key, l.town
FROM stage_lot l JOIN instrument i ON i.county_fips = l.county_fips AND i.series = l.series AND i.inst_key = l.inst_key AND i.adapter = 'index_transcript'
WHERE NOT EXISTS (SELECT 1 FROM instrument_lot x WHERE x.instrument_id = i.id AND x.lot = l.lot AND coalesce(x.block, '') = coalesce(l.block, '') AND coalesce(x.sub_key, '') = coalesce(l.sub_key, ''))
ORDER BY i.id, l.lot, l.block, l.sub_key, l.seq ON CONFLICT DO NOTHING;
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
WITH csl AS (SELECT county_fips, section, id, survey_name, count(*) OVER (PARTITION BY county_fips, section) n FROM survey_tract WHERE survey_name ~ 'CSL$')
UPDATE instrument_legal l SET tract_id = c.id, match_method = 'csl_league'
FROM instrument i, csl c
WHERE l.instrument_id = i.id AND i.adapter = 'index_transcript' AND l.tract_id IS NULL AND l.survey ~ 'CSL$'
  AND c.county_fips = i.county_fips AND c.section = l.section AND (c.survey_name = l.survey OR (l.survey = 'CSL' AND c.n = 1));
\set county 48317
\i /schema/050_legal_link_fallback.sql

SELECT count(*) index_instruments, count(*) FILTER (WHERE inst_key LIKE '%.%') split_off FROM instrument WHERE county_fips = '48317' AND adapter = 'index_transcript';
SELECT 'on tracts' k, count(DISTINCT l.instrument_id) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id WHERE i.adapter = 'index_transcript' AND l.tract_id IS NOT NULL
UNION ALL SELECT 'deed pages attached', count(*) FROM deed_ocr_text d JOIN instrument i ON i.id = d.instrument_id
UNION ALL SELECT 'deed pages total', count(*) FROM deed_ocr_text
UNION ALL SELECT 'lease targets attached (48317)', count(*) FROM lease_target t JOIN instrument i ON i.id = t.instrument_id WHERE t.county_fips = '48317'
UNION ALL SELECT 'lease targets total (48317)', count(*) FROM lease_target WHERE county_fips = '48317'
UNION ALL SELECT 'parcel links attached', count(*) FROM parcel_instrument p JOIN instrument i ON i.id = p.instrument_id;
