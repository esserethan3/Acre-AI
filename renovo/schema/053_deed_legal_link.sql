-- Legal descriptions read off recorded pages (pipeline/deed_legals.py) -> instrument_legal / instrument_lot, then link
-- to survey tracts (same rules as 019 step 6). Only pages that name one of the instrument's parties are used.
--   reads /schema/_deed_load/deed_legal.tsv and deed_lot.tsv; safe to rerun (replaces seq >= 100 rows).
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48317
\endif
BEGIN;
CREATE TEMP TABLE _dl (instrument_id bigint, seq int, section text, block text, township text, abstract text, page_ok boolean);
\copy _dl FROM '/schema/_deed_load/deed_legal.tsv'
CREATE TEMP TABLE _dlot (instrument_id bigint, seq int, lot text, block text, subdivision text, sub_key text, town text, page_ok boolean);
\copy _dlot FROM '/schema/_deed_load/deed_lot.tsv'
DELETE FROM instrument_legal l USING instrument i WHERE l.instrument_id = i.id AND i.county_fips = :'county' AND l.seq >= 100;
DELETE FROM instrument_lot l USING instrument i WHERE l.instrument_id = i.id AND i.county_fips = :'county' AND l.seq >= 100;
INSERT INTO instrument_legal (instrument_id, seq, section, block, township, abstract)
SELECT d.instrument_id, d.seq, d.section, d.block, d.township, d.abstract FROM _dl d
JOIN instrument i ON i.id = d.instrument_id AND i.county_fips = :'county' WHERE d.page_ok;
INSERT INTO instrument_lot (instrument_id, seq, lot, part, block, subdivision, sub_key, town)
SELECT DISTINCT ON (d.instrument_id, d.lot, d.block, d.sub_key) d.instrument_id, d.seq, d.lot, false, d.block, d.subdivision, d.sub_key, d.town
FROM _dlot d JOIN instrument i ON i.id = d.instrument_id AND i.county_fips = :'county'
WHERE d.page_ok
ORDER BY d.instrument_id, d.lot, d.block, d.sub_key, d.seq;
COMMIT;
-- link: abstract first, then block + township + section, then block + section with any township (050)
UPDATE instrument_legal l SET tract_id = t.id, match_method = 'abstract'
FROM instrument i, survey_tract t
WHERE l.instrument_id = i.id AND i.county_fips = :'county' AND l.seq >= 100 AND l.tract_id IS NULL AND l.abstract IS NOT NULL
  AND t.county_fips = i.county_fips AND t.label_num = ltrim(l.abstract, '0');
WITH pick AS (SELECT DISTINCT ON (county_fips, block_key, section) county_fips, block_key, section, id FROM survey_tract
              WHERE county_fips = :'county' AND block_key <> '' AND coalesce(section, '') <> ''
              ORDER BY county_fips, block_key, section, acres DESC NULLS LAST, id)
UPDATE instrument_legal l SET tract_id = p.id, match_method = 'block_section'
FROM instrument i, pick p
WHERE l.instrument_id = i.id AND i.county_fips = :'county' AND l.seq >= 100 AND l.tract_id IS NULL
  AND l.block_key <> '' AND l.section IS NOT NULL AND p.block_key = l.block_key AND p.section = l.section;
\i /schema/050_legal_link_fallback.sql
SELECT count(DISTINCT l.instrument_id) instruments_on_tracts, count(*) links FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
WHERE i.county_fips = :'county' AND l.seq >= 100 AND l.tract_id IS NOT NULL;
SELECT count(DISTINCT instrument_id) instruments_with_lots FROM instrument_lot l JOIN instrument i ON i.id = l.instrument_id WHERE i.county_fips = :'county' AND l.seq >= 100;
