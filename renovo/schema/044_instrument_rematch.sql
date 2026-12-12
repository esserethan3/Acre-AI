-- 044_instrument_rematch.sql — quarter-section re-match of instruments to tracts where several abstracts share a section.
--
-- The clerk loader matched most instruments by block and section only, so when a section is split between
-- abstracts (e.g. Blk 36 T2N Sec 18 = A-692 + A-1050) every instrument landed on one of them.
-- This builds a NEW table and leaves instrument_legal untouched:
--   instrument_tract_rematch (legal_id, instrument_id, tract_id, basis, n_cand, old_tract_id, quads)
--   basis: abstract  = the legal names the abstract, kept as is
--          quadrant  = aliquot read as quarters; tract(s) covering those quarters
--          whole     = no usable aliquot, so every tract in the section is a candidate (n_cand > 1)
-- Quarters come from the section's own geometry (the union of its abstracts) cut into NE/NW/SE/SW by its bounding box.
-- A tract covers a quarter when it fills 25% or more of it; if none does, the biggest overlap takes it.
-- Aliquot reading: each part between & is read by its last quarter (NE/4...) or, failing that, its last half (N/2...).
-- "N/2 SW/4" is the north half of the SW/4, so it is read as the SW quarter. This is a tract-level screen, not a legal reading.

\set ON_ERROR_STOP on
SET max_parallel_workers_per_gather = 0;
SET client_min_messages = warning;

CREATE OR REPLACE FUNCTION aliquot_quads(a text) RETURNS text[] LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE part text; q text[] := '{}'; m text[]; h text;
BEGIN
  IF a IS NULL OR btrim(a) = '' THEN RETURN NULL; END IF;
  FOREACH part IN ARRAY regexp_split_to_array(upper(replace(replace(a, ' AND ', '&'), ',', '&')), '\s*&\s*') LOOP
    SELECT array_agg(x[1]) INTO m FROM regexp_matches(part, '(NE|NW|SE|SW)/4', 'g') x;
    IF m IS NOT NULL THEN q := q || m[array_upper(m, 1)]; CONTINUE; END IF;
    SELECT array_agg(x[1]) INTO m FROM regexp_matches(part, '([NSEW])/2', 'g') x;
    IF m IS NOT NULL THEN
      h := m[array_upper(m, 1)];
      q := q || CASE h WHEN 'N' THEN ARRAY['NE','NW'] WHEN 'S' THEN ARRAY['SE','SW'] WHEN 'E' THEN ARRAY['NE','SE'] ELSE ARRAY['NW','SW'] END;
      CONTINUE;
    END IF;
    RETURN NULL;                                   -- a part we cannot read: treat as the whole section
  END LOOP;
  RETURN ARRAY(SELECT DISTINCT unnest(q));
END $$;

DROP TABLE IF EXISTS instrument_tract_rematch;
DROP TABLE IF EXISTS _grp; DROP TABLE IF EXISTS _qd; DROP TABLE IF EXISTS _cov; DROP TABLE IF EXISTS _qt;

CREATE TEMP TABLE _grp AS
SELECT county_fips, block_key, section, array_agg(id) AS ids, ST_Union(geom) AS g
FROM   survey_tract WHERE block_key <> '' AND section IS NOT NULL AND county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract)
GROUP  BY 1,2,3 HAVING count(*) > 1;

CREATE TEMP TABLE _qd AS
SELECT g.county_fips, g.block_key, g.section, q.name,
       ST_MakeEnvelope(CASE WHEN q.name IN ('NW','SW') THEN ST_XMin(g.g) ELSE (ST_XMin(g.g)+ST_XMax(g.g))/2 END,
                       CASE WHEN q.name IN ('SE','SW') THEN ST_YMin(g.g) ELSE (ST_YMin(g.g)+ST_YMax(g.g))/2 END,
                       CASE WHEN q.name IN ('NW','SW') THEN (ST_XMin(g.g)+ST_XMax(g.g))/2 ELSE ST_XMax(g.g) END,
                       CASE WHEN q.name IN ('SE','SW') THEN (ST_YMin(g.g)+ST_YMax(g.g))/2 ELSE ST_YMax(g.g) END, 4326) AS box
FROM _grp g, (VALUES ('NE'),('NW'),('SE'),('SW')) q(name);

CREATE TEMP TABLE _cov AS
SELECT d.county_fips, d.block_key, d.section, d.name AS quad, t.id AS tract_id,
       ST_Area(ST_Intersection(ST_MakeValid(t.geom), d.box)) / NULLIF(ST_Area(d.box), 0) AS cov
FROM   _qd d JOIN _grp g USING (county_fips, block_key, section)
JOIN   survey_tract t ON t.id = ANY (g.ids);

-- tracts per quarter: those filling >= 25%, else the best overlap
CREATE TEMP TABLE _qt AS
SELECT county_fips, block_key, section, quad, tract_id FROM _cov WHERE cov >= 0.25
UNION
SELECT county_fips, block_key, section, quad, tract_id FROM (
  SELECT DISTINCT ON (c.county_fips, c.block_key, c.section, c.quad) c.county_fips, c.block_key, c.section, c.quad, c.tract_id
  FROM   _cov c WHERE NOT EXISTS (SELECT 1 FROM _cov c2 WHERE c2.county_fips = c.county_fips AND c2.block_key = c.block_key
                                  AND c2.section = c.section AND c2.quad = c.quad AND c2.cov >= 0.25)
  ORDER  BY c.county_fips, c.block_key, c.section, c.quad, c.cov DESC) b;

CREATE TABLE instrument_tract_rematch AS
WITH rows AS (
  SELECT l.id AS legal_id, l.instrument_id, l.tract_id AS old_tract_id, l.match_method, l.aliquot, aliquot_quads(l.aliquot) AS quads,
         t.county_fips, t.block_key, t.section
  FROM   instrument_legal l JOIN survey_tract t ON t.id = l.tract_id
  JOIN   _grp g ON g.county_fips = t.county_fips AND g.block_key = t.block_key AND g.section = t.section)
SELECT r.legal_id, r.instrument_id, c.tract_id,
       CASE WHEN r.match_method = 'abstract' THEN 'abstract' WHEN r.quads IS NULL THEN 'whole' ELSE 'quadrant' END AS basis,
       r.old_tract_id, r.quads,
       count(*) OVER (PARTITION BY r.legal_id) AS n_cand
FROM   rows r
JOIN LATERAL (
    SELECT tract_id FROM (
      SELECT old_tract_id AS tract_id WHERE r.match_method = 'abstract'
      UNION
      SELECT q.tract_id FROM _qt q WHERE r.match_method <> 'abstract' AND r.quads IS NOT NULL AND q.county_fips = r.county_fips
             AND q.block_key = r.block_key AND q.section = r.section AND q.quad = ANY (r.quads)
      UNION
      SELECT t2.id FROM survey_tract t2 JOIN _grp g ON t2.id = ANY (g.ids) AND g.county_fips = r.county_fips
             AND g.block_key = r.block_key AND g.section = r.section WHERE r.match_method <> 'abstract' AND r.quads IS NULL) z) c ON true;

CREATE INDEX ON instrument_tract_rematch (tract_id);
CREATE INDEX ON instrument_tract_rematch (instrument_id);
ANALYZE instrument_tract_rematch;

-- report
SELECT basis, count(DISTINCT legal_id) legal_rows, count(DISTINCT legal_id) FILTER (WHERE n_cand = 1) resolved_to_one,
       count(DISTINCT legal_id) FILTER (WHERE n_cand > 1) several_candidates FROM instrument_tract_rematch GROUP BY 1 ORDER BY 1;
SELECT count(DISTINCT legal_id) FILTER (WHERE tract_id <> old_tract_id) AS rows_moved_or_added FROM instrument_tract_rematch;
