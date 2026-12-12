-- 038_permit_pending.sql — RRC drilling permits pending approval (twice-daily snapshot).
-- Run after each permit load (033b truncates permit) and before 036 (pads):
--   python load/permit_pending_extract.py ; psql -f /schema/038_permit_pending.sql ; psql -f /schema/036_permit_pad.sql
-- Pending applications go into permit_pending and are mirrored into permit with state 'pending'
-- (permit_no 'P' || universal doc no) so maps, tract lists and pads pick them up.
\set ON_ERROR_STOP on
SET max_parallel_workers_per_gather = 0;

CREATE TABLE IF NOT EXISTS permit_pending (
  doc_no text PRIMARY KEY, status_no text, lease_name text, well_no text, operator_name text, operator_no text,
  district text, county_code text, horizontal text, directional text, total_depth integer, filing_purpose text,
  submitted text, expedite text, api text, surf_lat numeric, surf_lon numeric, sp_zone text, sp_x numeric, sp_y numeric,
  bhl_lat numeric, bhl_lon numeric, nearest_town text, town_miles numeric, town_dir text, reported_lease text,
  field_no text, unit_acres numeric, well_count integer, stacked_lateral text, allocation text, psa text, snapshot text,
  submitted_at timestamp, county_fips text, geom geometry(Point, 4326), bhl_geom geometry(Point, 4326), tract_id bigint,
  first_seen timestamptz DEFAULT now());
CREATE TEMP TABLE _ppend (LIKE permit_pending);
ALTER TABLE _ppend DROP COLUMN submitted_at, DROP COLUMN county_fips, DROP COLUMN geom, DROP COLUMN bhl_geom, DROP COLUMN tract_id, DROP COLUMN first_seen;
\copy _ppend FROM '/schema/_permit_load/permit_pending.tsv'

-- an application drops off the pending file once it is approved or withdrawn; keep only the current snapshot
DELETE FROM permit_pending p WHERE NOT EXISTS (SELECT 1 FROM _ppend x WHERE x.doc_no = p.doc_no);
INSERT INTO permit_pending (doc_no, status_no, lease_name, well_no, operator_name, operator_no, district, county_code,
  horizontal, directional, total_depth, filing_purpose, submitted, expedite, api, surf_lat, surf_lon, sp_zone, sp_x, sp_y,
  bhl_lat, bhl_lon, nearest_town, town_miles, town_dir, reported_lease, field_no, unit_acres, well_count, stacked_lateral,
  allocation, psa, snapshot)
SELECT * FROM _ppend
ON CONFLICT (doc_no) DO UPDATE SET status_no = EXCLUDED.status_no, lease_name = EXCLUDED.lease_name, well_no = EXCLUDED.well_no,
  total_depth = EXCLUDED.total_depth, surf_lat = EXCLUDED.surf_lat, surf_lon = EXCLUDED.surf_lon, sp_zone = EXCLUDED.sp_zone,
  sp_x = EXCLUDED.sp_x, sp_y = EXCLUDED.sp_y, bhl_lat = EXCLUDED.bhl_lat, bhl_lon = EXCLUDED.bhl_lon, snapshot = EXCLUDED.snapshot;

UPDATE permit_pending SET
  submitted_at = to_timestamp(left(submitted, 18), 'DD-MON-YY HH12.MI.SS') + CASE WHEN submitted ~ 'PM$' AND substr(submitted, 11, 2) <> '12' THEN interval '12 hours'
                                                                                  WHEN submitted ~ 'AM$' AND substr(submitted, 11, 2) = '12' THEN interval '-12 hours' ELSE interval '0' END,
  county_fips = '48' || lpad(county_code, 3, '0'),
  -- lat/long when given, else Texas State Plane NAD83 (US ft): zone 1-5 = EPSG 2275-2279
  geom = coalesce(_tx_point(surf_lat, surf_lon),
                  CASE WHEN sp_x IS NOT NULL AND sp_zone ~ '^[1-5]$'
                       THEN ST_Transform(ST_SetSRID(ST_MakePoint(sp_x, sp_y), 2274 + sp_zone::int), 4326) END),
  bhl_geom = _tx_point(bhl_lat, bhl_lon);
UPDATE permit_pending p SET tract_id = t.id FROM survey_tract t WHERE p.geom IS NOT NULL AND ST_Intersects(t.geom, p.geom);

-- mirror into permit so the app sees them
DELETE FROM permit WHERE state = 'pending';
INSERT INTO permit (permit_no, status_no, lease_name, well_no, operator_name, operator_no, district, county_code, total_depth,
                    horizontal, directional, api, received, geom, bhl_geom, county_fips, tract_id, state)
SELECT 'P' || doc_no, status_no, coalesce(reported_lease, lease_name), well_no, operator_name, operator_no, district, county_code, total_depth,
       horizontal, directional, nullif(api, ''), submitted_at::date, geom, bhl_geom, county_fips, tract_id, 'pending'
FROM permit_pending
ON CONFLICT (permit_no) DO NOTHING;

SELECT count(*) pending, count(geom) located, count(tract_id) on_tract, min(submitted_at), max(submitted_at) FROM permit_pending;
SELECT operator_name, lease_name, well_no, county_fips, horizontal, total_depth, tract_id FROM permit_pending ORDER BY submitted_at DESC LIMIT 10;
