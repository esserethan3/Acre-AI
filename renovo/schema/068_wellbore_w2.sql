-- 068_wellbore_w2.sql (10 Nov 2026): the rest of the RRC Full Wellbore (W-2 / G-1) file for every county loaded.
--   wb_filing  every W-2/G-1 filing: file date, W-2/G-1 date, completion date, drilling completion date, plug-back depth, elevation
--   wb_root    original completion date and total depth per wellbore
--   well       + w2_first_compl, w2_last_compl, w2_drl_compl, w2_filed, plugback_depth, completion_src;
--              completion filled from the W-2 where the RRC well record has none
--   pz_well    perforations, landing zone and bench for Andrews, Glasscock, Howard, Loving, Reagan and Winkler
--              (scripts/wellbore_payzones_v2.py, which adds the Delaware Basin formations), next to Martin
-- Then re-run hbp and the lease stages per county (db\rerun_after_w2.bat).
\set ON_ERROR_STOP on
SET max_parallel_workers_per_gather = 0;

CREATE OR REPLACE FUNCTION ymd(t text) RETURNS date LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  IF t IS NULL OR t !~ '^(19|20)\d{6}$' THEN RETURN NULL; END IF;
  RETURN to_date(t, 'YYYYMMDD');
EXCEPTION WHEN others THEN RETURN NULL;
END $$;

DROP TABLE IF EXISTS wb_filing, wb_root CASCADE;
CREATE TABLE wb_filing (api10 text, compl_seq text, file_key text, file_date text, w2g1_date text, compl_date text, drl_compl_date text,
                        plugback_depth int, elevation int, elev_code text);
\copy wb_filing FROM PROGRAM 'gunzip -c /schema/_pz_load/wb_filing.csv.gz' WITH (FORMAT csv, HEADER true)
ALTER TABLE wb_filing ADD COLUMN api8 text; UPDATE wb_filing SET api8 = substr(api10, 3, 8);
CREATE INDEX ON wb_filing (api8);
CREATE TABLE wb_root (api10 text, county text, orig_compl_date text, total_depth int, plug_flag text);
\copy wb_root FROM PROGRAM 'gunzip -c /schema/_pz_load/wb_root.csv.gz' WITH (FORMAT csv, HEADER true)
ALTER TABLE wb_root ADD COLUMN api8 text; UPDATE wb_root SET api8 = substr(api10, 3, 8);
CREATE INDEX ON wb_root (api8);

DROP TABLE IF EXISTS well_w2;
CREATE TABLE well_w2 AS
SELECT f.api8,
       min(ymd(f.compl_date)) AS first_compl, max(ymd(f.compl_date)) AS last_compl, max(ymd(f.drl_compl_date)) AS drl_compl,
       max(coalesce(ymd(f.w2g1_date), ymd(f.file_date))) AS filed, count(*) AS filings,
       (array_agg(f.plugback_depth ORDER BY coalesce(ymd(f.w2g1_date), ymd(f.file_date)) DESC NULLS LAST) FILTER (WHERE f.plugback_depth > 0))[1] AS plugback_depth,
       ymd(max(r.orig_compl_date)) AS root_compl
FROM wb_filing f LEFT JOIN wb_root r ON r.api10 = f.api10
GROUP BY f.api8;
CREATE INDEX ON well_w2 (api8);

ALTER TABLE well ADD COLUMN IF NOT EXISTS w2_first_compl date, ADD COLUMN IF NOT EXISTS w2_last_compl date, ADD COLUMN IF NOT EXISTS w2_drl_compl date,
                 ADD COLUMN IF NOT EXISTS w2_filed date, ADD COLUMN IF NOT EXISTS plugback_depth int, ADD COLUMN IF NOT EXISTS completion_src text;
UPDATE well w SET w2_first_compl = coalesce(x.root_compl, x.first_compl), w2_last_compl = x.last_compl, w2_drl_compl = x.drl_compl,
                  w2_filed = x.filed, plugback_depth = x.plugback_depth
FROM well_w2 x WHERE x.api8 = w.api8;
UPDATE well SET completion_src = 'rrc well record' WHERE completion IS NOT NULL AND completion_src IS NULL;
UPDATE well SET completion = to_char(w2_first_compl, 'YYYY-MM-DD'), completion_src = 'W-2 (Full Wellbore)'
WHERE completion IS NULL AND w2_first_compl IS NOT NULL;

-- pay zones for the other counties (Martin stays as loaded by 039)
DELETE FROM pz_well WHERE substr(api10, 3, 3) IN ('003', '173', '227', '301', '383', '495');
ALTER TABLE pz_well DROP COLUMN IF EXISTS api8;
\copy pz_well FROM '/schema/_pz_load/48003_well_payzone.csv' WITH (FORMAT csv, HEADER true)
\copy pz_well FROM '/schema/_pz_load/48173_well_payzone.csv' WITH (FORMAT csv, HEADER true)
\copy pz_well FROM '/schema/_pz_load/48227_well_payzone.csv' WITH (FORMAT csv, HEADER true)
\copy pz_well FROM '/schema/_pz_load/48301_well_payzone.csv' WITH (FORMAT csv, HEADER true)
\copy pz_well FROM '/schema/_pz_load/48383_well_payzone.csv' WITH (FORMAT csv, HEADER true)
\copy pz_well FROM '/schema/_pz_load/48495_well_payzone.csv' WITH (FORMAT csv, HEADER true)
ALTER TABLE pz_well ADD COLUMN api8 text; UPDATE pz_well SET api8 = substr(api10, 3, 8);
CREATE INDEX IF NOT EXISTS pz_well_api8_idx ON pz_well (api8);
ANALYZE wb_filing; ANALYZE well_w2; ANALYZE well; ANALYZE pz_well;

\pset footer off
SELECT county_fips, count(*) wells, count(completion) completion, count(*) FILTER (WHERE completion_src = 'W-2 (Full Wellbore)') filled_from_w2,
       count(w2_drl_compl) drl_compl, count(plugback_depth) plugback FROM well
WHERE county_fips IN ('48003','48173','48227','48301','48317','48383','48495') GROUP BY 1 ORDER BY 1;
SELECT substr(api10, 3, 3) cty, count(*) bores, count(*) FILTER (WHERE perf_top IS NOT NULL) perfs, count(*) FILTER (WHERE coalesce(bench,'') <> '') benched,
       count(*) FILTER (WHERE coalesce(landing_zone,'') <> '') landed FROM pz_well GROUP BY 1 ORDER BY 1;
