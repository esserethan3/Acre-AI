-- 039_payzones.sql — wellbore pay zones (RRC Full Wellbore dbf900, Martin pilot) and W-2 formation tops,
-- for the tract "Depth & rights" tab. Files in /schema/_pz_load (from data\processed\rrc_wellbore).
\set ON_ERROR_STOP on
SET max_parallel_workers_per_gather = 0;

DROP TABLE IF EXISTS pz_well, wb_top CASCADE;
CREATE TABLE pz_well (api10 text, abstract text, wellid text, lease text, operator text, field text, completed text, plugged text,
  horizontal text, td numeric, perf_top numeric, perf_base numeric, lateral_len numeric, td_is_tvd text, tops_source text,
  landing_zone text, perf_zones text, bench_code text, wc_offset numeric, bench text, bench_source text, chk text);
\copy pz_well FROM '/schema/_pz_load/48317_well_payzone.csv' WITH (FORMAT csv, HEADER true)
ALTER TABLE pz_well ADD COLUMN api8 text; UPDATE pz_well SET api8 = substr(api10, 3, 8);
CREATE INDEX ON pz_well (api8);

CREATE TEMP TABLE _f (api10 text, compl_seq text, file_key text, seq text, formation text, depth numeric);
\copy _f FROM PROGRAM 'gunzip -c /schema/_pz_load/wb_formation.csv.gz' WITH (FORMAT csv, HEADER true)

-- canonical formation names for the column
CREATE OR REPLACE FUNCTION pz_canon(f text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN f ~* 'SAN ANDRES' THEN 'SAN ANDRES'
    WHEN f ~* 'CLEAR ?FORK|LEONARD' THEN 'CLEARFORK'
    WHEN f ~* 'SPRABERRY.*UP|UP.*SPRABERRY' THEN 'SPRABERRY UPPER'
    WHEN f ~* 'SPRABERRY.*MID|MID.*SPRABERRY' THEN 'SPRABERRY MIDDLE'
    WHEN f ~* 'SPRABERRY.*LOW|LOW.*SPRABERRY' THEN 'SPRABERRY LOWER'
    WHEN f ~* 'JO ?MILL' THEN 'JO MILL'
    WHEN f ~* 'SPRABERRY' THEN 'SPRABERRY'
    WHEN f ~* 'DEAN' THEN 'DEAN'
    WHEN f ~* 'WOLFCAMP|WLFCMP' THEN 'WOLFCAMP'
    WHEN f ~* 'CLINE' THEN 'CLINE'
    WHEN f ~* 'STRAWN' THEN 'STRAWN'
    WHEN f ~* 'ATOKA' THEN 'ATOKA'
    WHEN f ~* 'PENN|CISCO|CANYON' THEN 'PENNSYLVANIAN'
    WHEN f ~* 'BARNETT' THEN 'BARNETT'
    WHEN f ~* 'MISS' THEN 'MISSISSIPPIAN'
    WHEN f ~* 'WOODFORD' THEN 'WOODFORD'
    WHEN f ~* 'DEVONIAN' THEN 'DEVONIAN'
    WHEN f ~* 'SILURIAN' THEN 'SILURIAN'
    WHEN f ~* 'FUSSELMAN' THEN 'FUSSELMAN'
    WHEN f ~* 'MONTOYA' THEN 'MONTOYA'
    WHEN f ~* 'ELLENBURGER' THEN 'ELLENBURGER'
    END $$;

CREATE TABLE wb_top AS
SELECT substr(api10, 3, 8) AS api8, pz_canon(formation) AS formation, min(depth) AS depth
FROM _f WHERE depth > 100 AND depth < 25000 AND pz_canon(formation) IS NOT NULL
GROUP BY 1, 2;
CREATE INDEX ON wb_top (api8);

ANALYZE pz_well; ANALYZE wb_top;
SELECT count(*) pz_wells, count(*) FILTER (WHERE bench <> '') benched FROM pz_well;
SELECT formation, count(*), percentile_cont(0.5) WITHIN GROUP (ORDER BY depth) med FROM wb_top t JOIN well w ON w.api8 = t.api8 AND w.county_fips = '48317' GROUP BY 1 ORDER BY 3;
