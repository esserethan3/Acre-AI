\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;

TRUNCATE permit, permit_field;
INSERT INTO permit SELECT DISTINCT ON (permit_no) s.* FROM stage_permit s WHERE permit_no IS NOT NULL
ORDER BY permit_no, month DESC;
INSERT INTO permit_field SELECT DISTINCT * FROM stage_permit_field;
CREATE UNIQUE INDEX IF NOT EXISTS permit_pk ON permit (permit_no);
CREATE INDEX IF NOT EXISTS permit_field_idx ON permit_field (permit_no);

UPDATE permit SET geom     = _tx_point(surf_lat, surf_lon),
                  bhl_geom = CASE WHEN bhl_lat IS NOT NULL AND (bhl_lat, bhl_lon) IS DISTINCT FROM (surf_lat, surf_lon)
                                  THEN _tx_point(bhl_lat, bhl_lon) END;
UPDATE permit p SET county_fips = c.fips FROM county c WHERE ltrim(c.rrc, '0') = ltrim(p.county_code, '0');
CREATE INDEX IF NOT EXISTS permit_geom_idx ON permit USING gist (geom);

-- tract: surface point first, else the permit's own abstract in its county
UPDATE permit p SET tract_id = t.id, tract_how = 'point' FROM survey_tract t
WHERE p.geom IS NOT NULL AND ST_Intersects(t.geom, p.geom);
UPDATE permit p SET tract_id = t.id, tract_how = 'abstract'
FROM survey_tract t
WHERE p.tract_id IS NULL AND p.abstract ~ '\d' AND t.county_fips = p.county_fips
  AND t.label_num::text = ltrim(regexp_replace(p.abstract, '\D', '', 'g'), '0');
UPDATE permit p SET bhl_tract_id = t.id FROM survey_tract t
WHERE p.bhl_geom IS NOT NULL AND ST_Intersects(t.geom, p.bhl_geom);

-- the well it became
UPDATE permit p SET well_id = w.id FROM well w WHERE p.api IS NOT NULL AND w.api8 = p.api;

UPDATE permit SET state = CASE
    WHEN withdrawn IS NOT NULL                                   THEN 'withdrawn'
    WHEN cancelled IS NOT NULL                                   THEN 'cancelled'
    WHEN spud IS NOT NULL OR well_id IS NOT NULL AND EXISTS (SELECT 1 FROM well w WHERE w.id = permit.well_id
                                   AND nullif(w.completion,'') >= coalesce(permit.issued, permit.pmt_issued)::text)
                                                                 THEN 'drilled'
    WHEN coalesce(expired, coalesce(issued, pmt_issued) + interval '2 years') < current_date THEN 'expired'
    ELSE 'permitted' END;
CREATE INDEX IF NOT EXISTS permit_tract_idx ON permit (tract_id);
CREATE INDEX IF NOT EXISTS permit_well_idx ON permit (well_id);

-- tract counts: live permits not yet drilled, and permits in the last 3 years
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS permits_open integer;
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS permits_3y integer;
ALTER TABLE survey_tract ADD COLUMN IF NOT EXISTS last_permit date;
UPDATE survey_tract SET permits_open = NULL, permits_3y = NULL, last_permit = NULL
WHERE permits_open IS NOT NULL OR permits_3y IS NOT NULL OR last_permit IS NOT NULL;
UPDATE survey_tract t SET permits_open = s.open, permits_3y = s.n3, last_permit = s.last
FROM ( SELECT tid, count(DISTINCT permit_no) FILTER (WHERE state = 'permitted') open,
              count(DISTINCT permit_no) FILTER (WHERE coalesce(issued, pmt_issued) >= current_date - interval '3 years') n3,
              max(coalesce(issued, pmt_issued)) last
       FROM (SELECT tract_id tid, * FROM permit WHERE tract_id IS NOT NULL
             UNION ALL SELECT bhl_tract_id, * FROM permit WHERE bhl_tract_id IS NOT NULL AND bhl_tract_id <> coalesce(tract_id, 0)) x
       GROUP BY tid) s
WHERE s.tid = t.id;
ANALYZE permit; ANALYZE survey_tract;

\pset footer off
SELECT count(*) permits, count(geom) located, count(county_fips) county, count(tract_id) tract,
       count(*) FILTER (WHERE tract_how = 'abstract') tract_by_abstract, count(well_id) became_well,
       count(*) FILTER (WHERE horizontal = 'Y') horizontal, min(coalesce(issued, pmt_issued)), max(coalesce(issued, pmt_issued))
FROM permit;
SELECT state, count(*) FROM permit GROUP BY 1 ORDER BY 2 DESC;
SELECT extract(year FROM coalesce(issued, pmt_issued))::int yr, count(*), count(*) FILTER (WHERE county_fips = '48317') martin FROM permit GROUP BY 1 ORDER BY 1;
SELECT c.name, count(*) permits, count(*) FILTER (WHERE p.state = 'permitted') open_now, count(*) FILTER (WHERE p.horizontal = 'Y') horiz
FROM permit p JOIN county c ON c.fips = p.county_fips GROUP BY 1 ORDER BY 2 DESC LIMIT 12;
SELECT t.abstract_label, p.permit_no, p.issued, p.operator_name, p.lease_name, p.well_no, p.total_depth, p.state, h.status, h.hold_strength
FROM permit p JOIN survey_tract t ON t.id = p.tract_id LEFT JOIN hbp_tract h ON h.tract_id = t.id
WHERE p.county_fips = '48317' AND p.state = 'permitted' ORDER BY p.issued DESC LIMIT 15;
