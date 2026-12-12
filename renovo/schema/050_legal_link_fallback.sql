-- Link legals that name a block + section but leave out the township ("SEC 13 BLK 46") when exactly one
-- survey tract in the county has that block (any township) and section. Safe to rerun.
--   psql -v county=48495 -f /schema/050_legal_link_fallback.sql
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48495
\endif
WITH cand AS (
    SELECT l.id AS legal_id, min(t.id) AS tract_id, count(DISTINCT t.id) AS n
    FROM instrument_legal l
    JOIN instrument i ON i.id = l.instrument_id AND i.county_fips = :'county'
    JOIN survey_tract t ON t.county_fips = i.county_fips AND t.section = l.section
         AND t.block_key ~ ('^' || regexp_replace(upper(l.block), '[^A-Z0-9]', '', 'g') || 'T[0-9IL]+[NS]$')
    WHERE l.tract_id IS NULL AND l.township IS NULL AND l.section IS NOT NULL AND coalesce(l.block, '') <> ''
    GROUP BY l.id)
UPDATE instrument_legal l SET tract_id = c.tract_id, match_method = 'block_section_any_twp'
FROM cand c WHERE c.legal_id = l.id AND c.n = 1;
SELECT match_method, count(*) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
WHERE i.county_fips = :'county' GROUP BY 1 ORDER BY 2 DESC;
