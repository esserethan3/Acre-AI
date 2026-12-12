-- Stage -> water-well tables, with county, tract and a plain use class.
\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;

-- a point only when it lands in Texas; a positive longitude is a dropped minus sign
CREATE OR REPLACE FUNCTION _tx_point(lat numeric, lon numeric) RETURNS geometry LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE WHEN lat BETWEEN 25.5 AND 36.6 AND abs(lon) BETWEEN 93.4 AND 106.7
                THEN ST_SetSRID(ST_MakePoint(-abs(lon)::float8, lat::float8), 4326) END $$;

TRUNCATE sdr_well, sdr_plug, gwdb_well, gwdb_level, gwdb_wq_latest;

INSERT INTO sdr_well SELECT DISTINCT ON (tracking_no) s.*, NULL, NULL, NULL, _tx_point(s.lat, s.lon)
FROM stage_sdr_well s WHERE tracking_no IS NOT NULL ORDER BY tracking_no, date_submitted DESC;
INSERT INTO sdr_plug SELECT DISTINCT ON (plug_no) s.*, NULL, NULL, _tx_point(s.lat, s.lon)
FROM stage_sdr_plug s WHERE plug_no IS NOT NULL ORDER BY plug_no, date_submitted DESC;
INSERT INTO gwdb_well SELECT DISTINCT ON (state_well_no) s.*, NULL, NULL, _tx_point(s.lat, s.lon)
FROM stage_gwdb_well s WHERE state_well_no IS NOT NULL ORDER BY state_well_no;
INSERT INTO gwdb_level SELECT * FROM stage_gwdb_level;
INSERT INTO gwdb_wq_latest SELECT * FROM stage_gwdb_wq;

CREATE UNIQUE INDEX IF NOT EXISTS sdr_well_pk ON sdr_well (tracking_no);
CREATE UNIQUE INDEX IF NOT EXISTS sdr_plug_pk ON sdr_plug (plug_no);
CREATE UNIQUE INDEX IF NOT EXISTS gwdb_well_pk ON gwdb_well (state_well_no);
CREATE INDEX IF NOT EXISTS gwdb_level_well_idx ON gwdb_level (state_well_no, measured);
CREATE INDEX IF NOT EXISTS sdr_well_geom_idx ON sdr_well USING gist (geom);
CREATE INDEX IF NOT EXISTS sdr_plug_geom_idx ON sdr_plug USING gist (geom);
CREATE INDEX IF NOT EXISTS gwdb_well_geom_idx ON gwdb_well USING gist (geom);
CREATE INDEX IF NOT EXISTS sdr_well_tract_idx ON sdr_well (tract_id);
CREATE INDEX IF NOT EXISTS sdr_plug_tract_idx ON sdr_plug (tract_id);
CREATE INDEX IF NOT EXISTS gwdb_well_tract_idx ON gwdb_well (tract_id);

-- county by name
UPDATE sdr_well w SET county_fips = c.fips FROM county c WHERE upper(c.name) = upper(trim(w.county_name));
UPDATE sdr_plug w SET county_fips = c.fips FROM county c WHERE upper(c.name) = upper(trim(w.county_name));
UPDATE gwdb_well w SET county_fips = c.fips FROM county c WHERE upper(c.name) = upper(trim(w.county_name));

-- use class, from the driller's proposed use
UPDATE sdr_well SET use_class = CASE
    WHEN proposed_use ~* 'domestic'                         THEN 'domestic'
    WHEN proposed_use ~* 'stock|livestock'                  THEN 'livestock'
    WHEN proposed_use ~* 'irrigat'                          THEN 'irrigation'
    WHEN proposed_use ~* 'public|municipal'                 THEN 'public supply'
    WHEN proposed_use ~* 'rig|frac|oil|gas|industr|mining'  THEN 'industrial / oilfield'
    WHEN proposed_use ~* 'monitor|test|piezo|environ'       THEN 'monitoring'
    WHEN proposed_use ~* 'inject|closed.loop|geotherm'      THEN 'injection / geothermal'
    WHEN proposed_use IS NULL                               THEN NULL
    ELSE 'other' END;

-- tract by location (survey tracts exist for the counties loaded so far)
UPDATE sdr_well w SET tract_id = t.id FROM survey_tract t
WHERE w.geom IS NOT NULL AND ST_Intersects(t.geom, w.geom);
UPDATE sdr_plug w SET tract_id = t.id FROM survey_tract t
WHERE w.geom IS NOT NULL AND ST_Intersects(t.geom, w.geom);
UPDATE gwdb_well w SET tract_id = t.id FROM survey_tract t
WHERE w.geom IS NOT NULL AND ST_Intersects(t.geom, w.geom);

-- latest water level and water quality onto the GWDB well
UPDATE gwdb_well w SET last_level_date = l.measured, last_depth_to_water = l.depth_lsd, levels = l.n
FROM ( SELECT DISTINCT ON (state_well_no) state_well_no, measured, depth_lsd,
              count(*) OVER (PARTITION BY state_well_no) n
       FROM gwdb_level WHERE depth_lsd IS NOT NULL AND status ~* 'publish'
       ORDER BY state_well_no, measured DESC NULLS LAST) l
WHERE l.state_well_no = w.state_well_no;
UPDATE gwdb_well w SET tds = q.value, tds_date = q.sample_date FROM gwdb_wq_latest q WHERE q.state_well_no = w.state_well_no AND q.param = 'tds';
UPDATE gwdb_well w SET chloride = q.value FROM gwdb_wq_latest q WHERE q.state_well_no = w.state_well_no AND q.param = 'chloride';
UPDATE gwdb_well w SET sulfate  = q.value FROM gwdb_wq_latest q WHERE q.state_well_no = w.state_well_no AND q.param = 'sulfate';
UPDATE gwdb_well w SET nitrate  = q.value FROM gwdb_wq_latest q WHERE q.state_well_no = w.state_well_no AND q.param = 'nitrate';

-- tract counts, for the map and the tract page
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS water_wells integer;
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS water_wells_plugged integer;
UPDATE survey_tract t SET water_wells = NULL, water_wells_plugged = NULL WHERE water_wells IS NOT NULL OR water_wells_plugged IS NOT NULL;
UPDATE survey_tract t SET water_wells = s.n FROM (SELECT tract_id, count(*) n FROM sdr_well WHERE tract_id IS NOT NULL GROUP BY 1) s WHERE s.tract_id = t.id;
UPDATE survey_tract t SET water_wells_plugged = s.n FROM (SELECT tract_id, count(*) n FROM sdr_plug WHERE tract_id IS NOT NULL GROUP BY 1) s WHERE s.tract_id = t.id;

-- one view of every water well for the map
CREATE OR REPLACE VIEW v_water_well AS
SELECT 'SDR ' || tracking_no AS ref, 'driller report' AS source, county_fips, tract_id, geom,
       owner_name AS owner, use_class, proposed_use AS use_detail, total_depth AS depth_ft,
       static_level AS depth_to_water_ft, level_date AS water_level_date, drill_end AS completed,
       company AS driller, NULL::numeric AS tds, NULL::text AS aquifer
FROM   sdr_well
UNION ALL
SELECT 'GWDB ' || state_well_no, 'state groundwater database', county_fips, tract_id, geom,
       owner, lower(well_use), well_use, well_depth, last_depth_to_water, last_level_date, drill_end,
       driller, tds, aquifer
FROM   gwdb_well;

ANALYZE sdr_well; ANALYZE sdr_plug; ANALYZE gwdb_well; ANALYZE gwdb_level; ANALYZE survey_tract;

-- report
\pset footer off
SELECT 'sdr_well' t, count(*) n, count(geom) located, count(county_fips) with_county, count(tract_id) on_tract FROM sdr_well
UNION ALL SELECT 'sdr_plug', count(*), count(geom), count(county_fips), count(tract_id) FROM sdr_plug
UNION ALL SELECT 'gwdb_well', count(*), count(geom), count(county_fips), count(tract_id) FROM gwdb_well;
SELECT use_class, count(*) FROM sdr_well GROUP BY 1 ORDER BY 2 DESC;
SELECT c.name, (SELECT count(*) FROM sdr_well w WHERE w.county_fips = c.fips) sdr_wells,
       (SELECT count(*) FROM sdr_well w WHERE w.county_fips = c.fips AND w.tract_id IS NOT NULL) on_tract,
       (SELECT count(*) FROM sdr_plug w WHERE w.county_fips = c.fips) plugged,
       (SELECT count(*) FROM gwdb_well w WHERE w.county_fips = c.fips) gwdb_wells,
       (SELECT round(avg(tds)) FROM gwdb_well w WHERE w.county_fips = c.fips) avg_tds
FROM county c WHERE c.name IN ('Martin','Midland','Howard','Andrews','Ector','Reeves','Loving','Upton','Glasscock','Dawson')
ORDER BY 2 DESC;
