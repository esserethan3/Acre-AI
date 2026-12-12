-- 037_water_lithology.sql — driller lithology logs and water-bearing strata (TWDB),
-- classified into rock classes, plus a per-tract water summary.
-- Load: python load/lith_extract.py, then psql -f /schema/037_water_lithology.sql
\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;

DROP TABLE IF EXISTS water_lith, water_strata, tract_water_summary CASCADE;
CREATE TEMP TABLE _sl (tracking_no text, top_ft numeric, bot_ft numeric, descr text);
CREATE TEMP TABLE _ss (tracking_no text, top_ft numeric, bot_ft numeric, water_type text);
CREATE TEMP TABLE _gl (state_well_no text, aquifer text, top_ft numeric, bot_ft numeric, descr text);
\copy _sl FROM PROGRAM 'gunzip -c /schema/_water_load/sdr_lith.tsv.gz'
\copy _ss FROM '/schema/_water_load/sdr_strata.tsv'
\copy _gl FROM '/schema/_water_load/gwdb_lith.tsv'

CREATE OR REPLACE FUNCTION rock_class(d text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN d IS NULL OR d = '' THEN 'other'
    WHEN d ~* 'red ?bed|redbed' THEN 'red beds'
    WHEN d ~* 'gyp|anhydrite' THEN 'gypsum/anhydrite'
    WHEN d ~* '\msalt' THEN 'salt'
    WHEN d ~* 'sand ?stone|sand rock|rock sand' THEN 'sandstone'
    WHEN d ~* 'caliche|calechi|caleche|calichi' THEN 'caliche'
    WHEN d ~* 'shale|shail|shele' THEN 'shale'
    WHEN d ~* 'clay|mud' THEN 'clay'
    WHEN d ~* 'gravel|cobble' THEN 'gravel'
    WHEN d ~* 'sand' THEN 'sand'
    WHEN d ~* 'lime|dolomite|chalk|marl' THEN 'limestone'
    WHEN d ~* 'top ?soil|soil|dirt|fill|surface' THEN 'soil'
    WHEN d ~* 'granite|basalt|igneous|schist' THEN 'hard rock'
    ELSE 'other' END $$;

CREATE TABLE water_lith AS
SELECT 'SDR ' || tracking_no AS ref, top_ft, bot_ft, descr, rock_class(descr) AS rock, NULL::text AS aquifer
FROM _sl WHERE top_ft IS NOT NULL AND bot_ft IS NOT NULL AND bot_ft >= top_ft AND bot_ft < 20000
UNION ALL
SELECT 'GWDB ' || state_well_no, top_ft, bot_ft, descr, rock_class(descr), aquifer
FROM _gl WHERE top_ft IS NOT NULL AND bot_ft IS NOT NULL AND bot_ft >= top_ft AND bot_ft < 20000;
CREATE INDEX water_lith_ref ON water_lith (ref, top_ft);

CREATE TABLE water_strata AS
SELECT 'SDR ' || tracking_no AS ref, top_ft, bot_ft, water_type,
       CASE WHEN water_type ~* 'salt|saline|brine|briny' THEN 'salt'
            WHEN water_type ~* 'brack|mineral|sulph|sulf|gyp|hard|bad|poor|red' THEN 'brackish'
            WHEN water_type ~* 'fresh|good|sweet|clear|drink|potable|soft|great|ok' THEN 'fresh'
            ELSE 'unknown' END AS quality
FROM _ss WHERE top_ft IS NOT NULL AND bot_ft IS NOT NULL AND bot_ft >= top_ft AND bot_ft < 20000;
CREATE INDEX water_strata_ref ON water_strata (ref, top_ft);

-- per-tract summary from wells located on the tract
CREATE TABLE tract_water_summary AS
WITH w AS (
  SELECT v.tract_id, v.ref FROM v_water_well v WHERE v.tract_id IS NOT NULL),
fz AS (  -- per well: shallowest and deepest fresh zone
  SELECT w.tract_id, s.ref, min(s.top_ft) AS f_top, max(s.bot_ft) AS f_bot
  FROM w JOIN water_strata s ON s.ref = w.ref WHERE s.quality = 'fresh' GROUP BY 1, 2),
sz AS (
  SELECT w.tract_id, s.ref, min(s.top_ft) AS s_top
  FROM w JOIN water_strata s ON s.ref = w.ref WHERE s.quality IN ('salt', 'brackish') GROUP BY 1, 2),
lg AS (
  SELECT w.tract_id, count(DISTINCT l.ref) AS logged, max(l.bot_ft) AS deepest_log
  FROM w JOIN water_lith l ON l.ref = w.ref GROUP BY 1),
rk AS (  -- most common rock (by thickness) in the upper 300 ft
  SELECT tract_id, rock FROM (
    SELECT w.tract_id, l.rock, sum(least(l.bot_ft, 300) - l.top_ft) AS th,
           row_number() OVER (PARTITION BY w.tract_id ORDER BY sum(least(l.bot_ft, 300) - l.top_ft) DESC) AS rn
    FROM w JOIN water_lith l ON l.ref = w.ref WHERE l.top_ft < 300 AND l.rock NOT IN ('other', 'soil') GROUP BY 1, 2) q WHERE rn = 1),
fa AS (SELECT tract_id, count(*) AS fresh_wells,
              round(percentile_cont(0.5) WITHIN GROUP (ORDER BY f_top)::numeric) AS fresh_top_ft,
              round(percentile_cont(0.5) WITHIN GROUP (ORDER BY f_bot)::numeric) AS fresh_bottom_ft,
              round(max(f_bot)) AS fresh_bottom_max FROM fz GROUP BY 1),
sa AS (SELECT tract_id, count(*) AS salty_wells, round(min(s_top)) AS salty_top_ft FROM sz GROUP BY 1)
SELECT lg.tract_id, lg.logged, round(lg.deepest_log) AS deepest_log,
       coalesce(fa.fresh_wells, 0) AS fresh_wells, fa.fresh_top_ft, fa.fresh_bottom_ft, fa.fresh_bottom_max,
       coalesce(sa.salty_wells, 0) AS salty_wells, sa.salty_top_ft, rk.rock AS main_rock_300ft
FROM lg LEFT JOIN rk ON rk.tract_id = lg.tract_id
LEFT JOIN fa ON fa.tract_id = lg.tract_id LEFT JOIN sa ON sa.tract_id = lg.tract_id;
ALTER TABLE tract_water_summary ADD PRIMARY KEY (tract_id);

ANALYZE water_lith; ANALYZE water_strata; ANALYZE tract_water_summary;
SELECT rock, count(*) FROM water_lith GROUP BY 1 ORDER BY 2 DESC;
SELECT quality, count(*) FROM water_strata GROUP BY 1 ORDER BY 2 DESC;
SELECT count(*) tracts, sum(logged) wells FROM tract_water_summary;
SELECT * FROM tract_water_summary WHERE tract_id = 5957;
