-- Permian mineral platform -- move staged clerk rows into the canonical tables
--
-- load_clerk.py COPYs one adapter's output into the stage_* tables, then runs
-- this file. A reload of the same county + adapter replaces what that adapter
-- loaded before, so every run is safe to repeat: fix a parser, rerun, done.
--
-- Steps: source files and volumes -> type map -> instruments -> parties,
-- legals, refs -> probate and court cases -> link legals to survey tracts ->
-- resolve refs to instruments -> audit row -> empty the stage.

\set ON_ERROR_STOP on
\timing on
BEGIN;

ANALYZE stage_instrument; ANALYZE stage_party; ANALYZE stage_legal; ANALYZE stage_ref;

-- 1. source files and volumes ------------------------------------------------
INSERT INTO clerk_source_file AS f
       (county_fips, series, rel_path, fingerprint, bytes, pages, has_text, volume, kind)
SELECT county_fips, series, rel_path, fingerprint, bytes, pages, has_text, volume, kind
FROM   stage_source_file
ON CONFLICT (county_fips, rel_path) DO UPDATE
   SET series = EXCLUDED.series, fingerprint = EXCLUDED.fingerprint,
       bytes = EXCLUDED.bytes, pages = EXCLUDED.pages, has_text = EXCLUDED.has_text,
       volume = EXCLUDED.volume, kind = EXCLUDED.kind, inventoried = now();

-- One volume row per (series, volume). Where a volume exists as several files
-- (PDF and TIFF), prefer the PDF.
INSERT INTO clerk_volume AS v
       (county_fips, series, volume, source_file_id, pages, page_offset, offset_verified)
SELECT DISTINCT ON (s.county_fips, s.series, s.volume)
       s.county_fips, s.series, s.volume, f.id, s.pages,
       coalesce(s.page_offset, 0), coalesce(s.offset_verified, false)
FROM   stage_source_file s
JOIN   clerk_source_file f ON f.county_fips = s.county_fips AND f.rel_path = s.rel_path
WHERE  s.volume IS NOT NULL
ORDER  BY s.county_fips, s.series, s.volume, (s.kind = 'pdf') DESC, s.rel_path
ON CONFLICT (county_fips, series, volume) DO UPDATE
   SET source_file_id = EXCLUDED.source_file_id, pages = EXCLUDED.pages,
       page_offset = EXCLUDED.page_offset, offset_verified = EXCLUDED.offset_verified;

-- 2. instrument type map ------------------------------------------------------
INSERT INTO inst_type_map (county_fips, raw, canonical, category)
SELECT DISTINCT ON (county_fips, raw) county_fips, raw, canonical, category
FROM   stage_type_map
ORDER  BY county_fips, raw
ON CONFLICT (county_fips, raw) DO UPDATE
   SET canonical = EXCLUDED.canonical, category = EXCLUDED.category;

-- 3. instruments --------------------------------------------------------------
--    Replace everything the staged adapters loaded before for these counties.
--    Children go with them (ON DELETE CASCADE).
DELETE FROM instrument i
USING  (SELECT DISTINCT county_fips, adapter FROM stage_instrument) s
WHERE  i.county_fips = s.county_fips AND i.adapter = s.adapter;

-- The same instrument can be staged twice (grantor and grantee views of one
-- index). Keep one row: the one with a description, then the earliest file.
INSERT INTO instrument
       (county_fips, series, inst_key, inst_number, volume, page, inst_type_raw,
        inst_type, category, recorded_date, instrument_date, description,
        adapter, source_file_id, source_page, confidence, flags)
SELECT DISTINCT ON (s.county_fips, s.series, s.inst_key)
       s.county_fips, s.series, s.inst_key, s.inst_number, s.volume, s.page,
       s.inst_type_raw,
       coalesce(mc.canonical, md.canonical, 'UNKNOWN'), coalesce(mc.category, md.category, 'OTHER'),
       s.recorded_date, s.instrument_date, nullif(s.description, ''),
       s.adapter, f.id, s.source_page, s.confidence, nullif(s.flags, '')
FROM   stage_instrument s
LEFT   JOIN clerk_source_file f ON f.county_fips = s.county_fips AND f.rel_path = s.source_path
LEFT   JOIN inst_type_map mc ON mc.county_fips = s.county_fips AND mc.raw = s.inst_type_raw
LEFT   JOIN inst_type_map md ON md.county_fips IS NULL         AND md.raw = s.inst_type_raw
ORDER  BY s.county_fips, s.series, s.inst_key,
          (coalesce(s.description, '') <> '') DESC, s.source_path, s.source_page
ON CONFLICT (county_fips, series, inst_key) DO NOTHING;   -- another adapter owns it

ANALYZE instrument;

-- 4. parties, legals, refs ----------------------------------------------------
INSERT INTO instrument_party (instrument_id, role, seq, name_raw, name_norm, is_entity)
SELECT DISTINCT ON (i.id, p.role, p.name_raw)
       i.id, p.role, p.seq, p.name_raw, p.name_norm, p.is_entity
FROM   stage_party p
JOIN   instrument i ON i.county_fips = p.county_fips AND i.series = p.series
                   AND i.inst_key = p.inst_key
JOIN   (SELECT DISTINCT county_fips, adapter FROM stage_instrument) s
       ON s.county_fips = i.county_fips AND s.adapter = i.adapter
ORDER  BY i.id, p.role, p.name_raw, p.seq
ON CONFLICT DO NOTHING;

UPDATE instrument i
SET    grantor_count = c.gr, grantee_count = c.ge
FROM  (SELECT instrument_id,
              count(*) FILTER (WHERE role = 'grantor') AS gr,
              count(*) FILTER (WHERE role = 'grantee') AS ge
       FROM   instrument_party GROUP BY 1) c
WHERE  c.instrument_id = i.id
  AND  i.adapter IN (SELECT DISTINCT adapter FROM stage_instrument);

-- Legals: one set per instrument even if both index views staged it.
INSERT INTO instrument_legal
       (instrument_id, seq, aliquot, section, block, township, survey, abstract, acres)
SELECT DISTINCT ON (i.id, l.seq)
       i.id, l.seq, l.aliquot, l.section, l.block, l.township, l.survey, l.abstract, l.acres
FROM   stage_legal l
JOIN   instrument i ON i.county_fips = l.county_fips AND i.series = l.series
                   AND i.inst_key = l.inst_key
JOIN   (SELECT DISTINCT county_fips, adapter FROM stage_instrument) s
       ON s.county_fips = i.county_fips AND s.adapter = i.adapter
ORDER  BY i.id, l.seq;

INSERT INTO instrument_ref (instrument_id, ref_series, ref_volume, ref_page)
SELECT DISTINCT i.id, r.ref_series, r.ref_volume, r.ref_page
FROM   stage_ref r
JOIN   instrument i ON i.county_fips = r.county_fips AND i.series = r.series
                   AND i.inst_key = r.inst_key
JOIN   (SELECT DISTINCT county_fips, adapter FROM stage_instrument) s
       ON s.county_fips = i.county_fips AND s.adapter = i.adapter
ON CONFLICT DO NOTHING;

INSERT INTO instrument_lot (instrument_id, seq, lot, part, block, subdivision, sub_key, town)
SELECT DISTINCT ON (i.id, l.lot, l.block, l.sub_key)
       i.id, l.seq, l.lot, l.part, l.block, l.subdivision, l.sub_key, l.town
FROM   stage_lot l
JOIN   instrument i ON i.county_fips = l.county_fips AND i.series = l.series
                   AND i.inst_key = l.inst_key
JOIN   (SELECT DISTINCT county_fips, adapter FROM stage_instrument) s
       ON s.county_fips = i.county_fips AND s.adapter = i.adapter
ORDER  BY i.id, l.lot, l.block, l.sub_key, l.seq;

-- 5. probate and court cases -------------------------------------------------
INSERT INTO probate_case
       (county_fips, cause_no, name, name_norm, case_type, filed_date, order_date,
        minutes_refs, adapter)
SELECT DISTINCT ON (county_fips, cause_no, name_norm)
       county_fips, cause_no, name, name_norm, case_type, filed_date, order_date,
       minutes_refs, adapter
FROM   stage_probate
ORDER  BY county_fips, cause_no, name_norm, order_date DESC NULLS LAST
ON CONFLICT (county_fips, cause_no, name_norm) DO UPDATE
   SET name = EXCLUDED.name, case_type = EXCLUDED.case_type,
       filed_date = EXCLUDED.filed_date, order_date = EXCLUDED.order_date,
       minutes_refs = EXCLUDED.minutes_refs, adapter = EXCLUDED.adapter;

-- The clerk exports one row per plaintiff/defendant pair, in two files sorted
-- each way. Fold them into one case with party arrays.
INSERT INTO court_case
       (county_fips, court, file_no, plaintiffs, defendants, filed_date,
        suit_type, disposition, minutes_refs, adapter)
SELECT county_fips, court, file_no,
       coalesce(array_agg(DISTINCT plaintiff) FILTER (WHERE plaintiff <> ''), '{}'),
       coalesce(array_agg(DISTINCT defendant) FILTER (WHERE defendant <> ''), '{}'),
       min(filed_date), max(suit_type), max(disposition), max(minutes_refs),
       max(adapter)
FROM   stage_court
GROUP  BY county_fips, court, file_no
ON CONFLICT (county_fips, court, file_no) DO UPDATE
   SET plaintiffs = EXCLUDED.plaintiffs, defendants = EXCLUDED.defendants,
       filed_date = EXCLUDED.filed_date, suit_type = EXCLUDED.suit_type,
       disposition = EXCLUDED.disposition, minutes_refs = EXCLUDED.minutes_refs,
       adapter = EXCLUDED.adapter;

ANALYZE instrument_legal;

-- 6. legals -> survey tracts ---------------------------------------------------
--    a) A printed abstract number wins: it names the tract outright.
UPDATE instrument_legal l
SET    tract_id = t.id, match_method = 'abstract'
FROM   instrument i, survey_tract t
WHERE  l.instrument_id = i.id
  AND  l.tract_id IS NULL AND l.abstract IS NOT NULL
  AND  t.county_fips = i.county_fips
  AND  t.label_num = ltrim(l.abstract, '0')
  -- when the description also names a section, the abstract must agree with it;
  -- an index line can attach one abstract to a list of sections
  AND  (l.section IS NULL OR t.section IS NULL OR t.section = l.section);

--    b) Otherwise block + township + section, the way 005_link.sql places CAD
--       interests. The grid stores the township inside the block ("35 T2N").
--       Where that names more than one tract the largest wins.
WITH pick AS (
    SELECT DISTINCT ON (county_fips, block_key, section)
           county_fips, block_key, section, id
    FROM   survey_tract
    WHERE  block_key <> '' AND coalesce(section, '') <> ''
    ORDER  BY county_fips, block_key, section, acres DESC NULLS LAST, id
)
UPDATE instrument_legal l
SET    tract_id = p.id, match_method = 'block_section'
FROM   instrument i, pick p
WHERE  l.instrument_id = i.id
  AND  l.tract_id IS NULL
  AND  l.block_key <> '' AND l.section IS NOT NULL
  AND  p.county_fips = i.county_fips
  AND  p.block_key = l.block_key
  AND  p.section = l.section;

-- 7. refs -> the instrument they cite, where it is loaded ----------------------
--    Adapters strip leading zeros from volume and page, so this is a plain
--    equality the vol/page index can serve (an ltrim() here ran for 10+ min).
ANALYZE instrument; ANALYZE instrument_ref;
UPDATE instrument_ref r
SET    ref_instrument_id = t.id
FROM   instrument src, instrument t
WHERE  r.instrument_id = src.id
  AND  r.ref_instrument_id IS NULL
  AND  t.county_fips = src.county_fips
  AND  t.series = r.ref_series
  AND  t.volume = r.ref_volume
  AND  t.page   = r.ref_page;

-- 8. audit and county flag -----------------------------------------------------
INSERT INTO clerk_ingest_run (county_fips, adapter, files, rows_in, rows_loaded, flagged)
SELECT s.county_fips, s.adapter,
       count(DISTINCT s.source_path), count(*),
       (SELECT count(*) FROM instrument i WHERE i.county_fips = s.county_fips AND i.adapter = s.adapter),
       count(*) FILTER (WHERE coalesce(s.flags, '') <> '')
FROM   stage_instrument s
GROUP  BY s.county_fips, s.adapter;

INSERT INTO clerk_ingest_run (county_fips, adapter, rows_in, rows_loaded)
SELECT county_fips, max(adapter), count(*),
       (SELECT count(*) FROM probate_case c WHERE c.county_fips = s.county_fips)
FROM stage_probate s GROUP BY county_fips;
INSERT INTO clerk_ingest_run (county_fips, adapter, rows_in, rows_loaded)
SELECT county_fips, max(adapter), count(*),
       (SELECT count(*) FROM court_case c WHERE c.county_fips = s.county_fips)
FROM stage_court s GROUP BY county_fips;

TRUNCATE stage_instrument, stage_party, stage_legal, stage_ref, stage_source_file,
         stage_probate, stage_court, stage_type_map, stage_lot;

COMMIT;

ANALYZE instrument; ANALYZE instrument_party; ANALYZE instrument_legal; ANALYZE instrument_ref; ANALYZE instrument_lot;
