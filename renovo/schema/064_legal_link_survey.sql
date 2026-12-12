-- Link legals that name a survey and a section but no block ("ESTES HP sec 103", "PARMER CSL league 316") to the
-- one survey tract in the county with that survey name and section and no block. Names compare letters and digits
-- only, so "ESTES HP" meets "ESTES, H P" and "GAINES CSL" meets "GAINES CSL". Safe to rerun.
--   psql -v county=48003 -f /schema/064_legal_link_survey.sql
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48003
\endif
WITH t AS (
    SELECT id, county_fips, section, regexp_replace(upper(survey_name), '[^A-Z0-9]', '', 'g') AS sk
    FROM survey_tract
    WHERE county_fips = :'county' AND coalesce(block_key, '') = '' AND coalesce(section, '') <> '' AND survey_name IS NOT NULL),
cand AS (
    SELECT l.id AS legal_id, min(t.id) AS tract_id, count(DISTINCT t.id) AS n
    FROM instrument_legal l
    JOIN instrument i ON i.id = l.instrument_id AND i.county_fips = :'county'
    JOIN t ON t.county_fips = i.county_fips AND t.section = l.section
          AND t.sk = regexp_replace(upper(l.survey), '[^A-Z0-9]', '', 'g')
    WHERE l.tract_id IS NULL AND l.survey IS NOT NULL AND coalesce(l.block_key, '') = ''
    GROUP BY l.id)
UPDATE instrument_legal l SET tract_id = c.tract_id, match_method = 'survey_section'
FROM cand c WHERE c.legal_id = l.id AND c.n = 1;
