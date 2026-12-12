-- Split every horizontal well across the survey tracts its lateral crosses.
--
-- Statewide: every lateral in well_lateral_path, matched to wells by API. The
-- share of a tract is its footage of the well's lateral(s). Slivers under 2%
-- of a well's lateral are dropped and the rest renormalised: a lateral that
-- grazes a section corner, or a survey line drawn a few feet off, should not
-- put a well on a third tract. The same 2% rule is used for pay zones.
-- A horizontal with no mapped lateral stays on its surface tract (v_well_tract).
--
-- Run after load_laterals.py's \copy (it is the tail of _lateral_load/_load.sql),
-- then 025_link_production_pdq.sql rolls production up through these shares.

\set ON_ERROR_STOP on
\timing on

TRUNCATE well_lateral_path;
INSERT INTO well_lateral_path (county_fips, api8, api10, stcode, surface_id, bottom_id, geom)
SELECT county_fips, api8, nullif(api10, ''), nullif(stcode, ''), nullif(surface_id, ''),
       nullif(bottom_id, ''), ST_Multi(ST_GeomFromEWKT(wkt))
FROM   stage_lateral_path
WHERE  wkt IS NOT NULL;
UPDATE well_lateral_path SET feet = ST_Length(geom::geography) * 3.28084;
TRUNCATE stage_lateral_path;
ANALYZE well_lateral_path;

-- footage of each well's lateral(s) in each tract
DROP TABLE IF EXISTS _lat_seg;
CREATE TEMP TABLE _lat_seg AS
SELECT w.id AS well_id, t.id AS tract_id,
       -- simplified tract outlines can be invalid; repair only those, and keep
       -- the line part of the intersection (a lateral touching a corner is a point)
       sum(ST_Length(ST_CollectionExtract(ST_Intersection(p.geom,
             CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END), 2)::geography))
         * 3.28084 AS feet
FROM   well_lateral_path p
JOIN   well w          ON w.api8 = p.api8
JOIN   survey_tract t  ON ST_Intersects(p.geom, t.geom)
WHERE  p.feet > 0
GROUP  BY w.id, t.id;

TRUNCATE well_tract_share;
INSERT INTO well_tract_share (well_id, tract_id, feet, share, how)
SELECT s.well_id, s.tract_id, round(s.feet), s.feet / x.tot, 'lateral'
FROM   _lat_seg s
JOIN  (SELECT well_id, sum(feet) AS tot FROM _lat_seg GROUP BY well_id) x USING (well_id)
WHERE  x.tot > 0 AND s.feet / x.tot >= 0.02;

UPDATE well_tract_share s SET share = s.feet / x.f
FROM  (SELECT well_id, sum(feet) AS f FROM well_tract_share GROUP BY well_id) x
WHERE  x.well_id = s.well_id AND x.f > 0;
ANALYZE well_tract_share;

-- what landed
SELECT count(*)                                AS laterals,
       count(DISTINCT api8)                    AS wells_with_lateral,
       round(avg(feet))                        AS avg_feet
FROM   well_lateral_path;
SELECT count(DISTINCT well_id)                 AS wells_split,
       count(*)                                AS well_tract_rows,
       round(count(*)::numeric / nullif(count(DISTINCT well_id), 0), 2) AS tracts_per_well,
       count(DISTINCT well_id) FILTER (WHERE share < 1) AS wells_on_2plus_tracts
FROM   well_tract_share;
-- horizontals flagged in the well table that still have no lateral to split on
SELECT c.name, count(*) FILTER (WHERE w.horizontal) AS horizontals,
       count(*) FILTER (WHERE w.horizontal AND NOT EXISTS
             (SELECT 1 FROM well_tract_share s WHERE s.well_id = w.id)) AS horizontals_unsplit
FROM   well w JOIN county c ON c.fips = w.county_fips
WHERE  c.name IN ('Midland','Martin','Howard','Reeves','Loving','Upton','Reagan','Glasscock',
                  'Ward','Winkler','Andrews','Ector','Culberson','Pecos')
GROUP  BY c.name ORDER BY horizontals DESC;
