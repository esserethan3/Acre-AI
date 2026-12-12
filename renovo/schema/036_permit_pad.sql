-- 036_permit_pad.sql — drilling pads derived from RRC horizontal permits.
-- Surface point per permit: the permit's own lat/long; else the RRC well layer's point for its API
-- (new permits arrive without coordinates in the monthly master); else placed from the W-1
-- survey-line calls (feet from the section's N/S and E/W lines) on the surface tract's extent.
-- A pad = surface points that chain within 70 m (~230 ft) of each other (DBSCAN, min 1).
-- permit_pad_tract: which survey tracts each pad's laterals cross, as well-equivalents
-- (each permit contributes 1, split by its well's lateral tract shares, else by its
-- surface-to-bottom-hole line).
SET max_parallel_workers_per_gather = 0;

DROP TABLE IF EXISTS permit_pad_member, permit_pad_tract, permit_pad CASCADE;

CREATE TEMP TABLE _calls AS
WITH b AS (
  SELECT p.permit_no, upper(left(p.survey_dir1, 1)) d1, p.survey_ft1 * 0.3048 m1,
         upper(left(p.survey_dir2, 1)) d2, p.survey_ft2 * 0.3048 m2,
         ST_Transform(CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END, 3081) g
  FROM permit p JOIN survey_tract t ON t.id = p.tract_id
  WHERE p.geom IS NULL AND p.horizontal = 'Y' AND p.state IN ('permitted', 'drilled', 'pending'))
SELECT permit_no, ST_Transform(ST_SetSRID(ST_MakePoint(
         coalesce(CASE d1 WHEN 'E' THEN ST_XMax(g) - m1 WHEN 'W' THEN ST_XMin(g) + m1 END,
                  CASE d2 WHEN 'E' THEN ST_XMax(g) - m2 WHEN 'W' THEN ST_XMin(g) + m2 END, ST_X(ST_Centroid(g))),
         coalesce(CASE d1 WHEN 'N' THEN ST_YMax(g) - m1 WHEN 'S' THEN ST_YMin(g) + m1 END,
                  CASE d2 WHEN 'N' THEN ST_YMax(g) - m2 WHEN 'S' THEN ST_YMin(g) + m2 END, ST_Y(ST_Centroid(g)))), 3081), 4326) AS pt
FROM b;

CREATE TEMP TABLE _pp AS
SELECT p.permit_no, p.county_fips, p.state, p.operator_name, p.lease_name, p.well_no, p.api,
       coalesce(p.issued, p.pmt_issued) AS issued, p.spud, p.bhl_geom, p.tract_id, w.id AS well_id,
       coalesce(p.geom, w.geom, c.pt) AS geom,
       CASE WHEN p.geom IS NOT NULL THEN 'permit' WHEN w.geom IS NOT NULL THEN 'well layer' WHEN c.pt IS NOT NULL THEN 'survey calls' END AS placed
FROM   permit p
LEFT   JOIN (SELECT DISTINCT ON (api8) api8, id, geom FROM well
             WHERE geom IS NOT NULL AND api8 IN (SELECT api FROM permit WHERE horizontal = 'Y' AND api IS NOT NULL)
             ORDER BY api8, id) w ON w.api8 = p.api
LEFT   JOIN _calls c ON c.permit_no = p.permit_no
WHERE  p.horizontal = 'Y' AND p.state IN ('permitted', 'drilled', 'pending');
DELETE FROM _pp WHERE geom IS NULL;
ALTER TABLE _pp ADD COLUMN g geometry; UPDATE _pp SET g = ST_Transform(geom, 3081);

CREATE TEMP TABLE _pc0 AS
SELECT permit_no, county_fips,
       ST_ClusterDBSCAN(g, eps := 70, minpoints := 1) OVER (PARTITION BY county_fips) AS cid
FROM _pp;
CREATE TEMP TABLE _pc AS
SELECT c.*, dense_rank() OVER (ORDER BY c.county_fips, c.cid)::int AS pad_id FROM _pc0 c;

CREATE TABLE permit_pad AS
SELECT c.pad_id AS id,
       c.county_fips,
       count(*)::int                                            AS permits,
       count(*) FILTER (WHERE x.state IN ('permitted', 'pending'))::int AS open_permits,
       count(*) FILTER (WHERE x.state = 'pending')::int         AS pending,
       count(*) FILTER (WHERE x.state = 'drilled')::int         AS drilled,
       min(x.issued) AS first_issued, max(x.issued) AS last_issued, max(x.spud) AS last_spud,
       string_agg(DISTINCT x.operator_name, '; ')               AS operators,
       (array_agg(DISTINCT regexp_replace(x.lease_name, '\s+\S*$', '')))[1:6] AS leases,
       bool_or(x.placed = 'survey calls')                       AS approx,
       ST_Centroid(ST_Collect(x.geom))::geometry(Point, 4326)   AS geom,
       ST_Transform(ST_Buffer(ST_ConvexHull(ST_Collect(x.g)), 25), 4326)::geometry(Polygon, 4326) AS hull,
       mode() WITHIN GROUP (ORDER BY x.tract_id)                AS surface_tract_id
FROM   _pc c JOIN _pp x USING (permit_no)
GROUP  BY c.pad_id, c.county_fips;

ALTER TABLE permit_pad ADD PRIMARY KEY (id);
CREATE INDEX permit_pad_geom ON permit_pad USING gist (geom);
CREATE INDEX permit_pad_hull ON permit_pad USING gist (hull);
CREATE INDEX permit_pad_county ON permit_pad (county_fips);
-- a dashed box per pad for the maps: oriented rectangle around the hull, at least ~90 m across
ALTER TABLE permit_pad ADD COLUMN box geometry(Polygon, 4326);
UPDATE permit_pad SET box = ST_Transform(ST_OrientedEnvelope(ST_Buffer(ST_Transform(hull, 3081), 20)), 4326);
CREATE INDEX permit_pad_box ON permit_pad USING gist (box);

CREATE TABLE permit_pad_member AS
SELECT c.pad_id, x.permit_no, x.placed FROM _pc c JOIN _pp x USING (permit_no);
CREATE INDEX ON permit_pad_member (pad_id);
CREATE INDEX ON permit_pad_member (permit_no);

-- per-permit tract weights (sum to 1 per permit)
CREATE TEMP TABLE _pw AS
SELECT x.permit_no, s.tract_id, s.share::numeric AS w
FROM   _pp x JOIN well_tract_share s ON s.well_id = x.well_id
WHERE  s.share > 0;
INSERT INTO _pw
SELECT permit_no, tract_id, len / nullif(sum(len) OVER (PARTITION BY permit_no), 0)
FROM (
  SELECT x.permit_no, t.id AS tract_id,
         ST_Length(ST_Intersection(l.line, CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END)::geography)::numeric AS len
  FROM _pp x
  CROSS JOIN LATERAL (SELECT ST_MakeLine(x.geom, x.bhl_geom) AS line) l
  JOIN survey_tract t ON t.geom && l.line AND ST_Intersects(t.geom, l.line)
  WHERE x.bhl_geom IS NOT NULL AND NOT ST_Equals(x.geom, x.bhl_geom)
    AND NOT EXISTS (SELECT 1 FROM _pw y WHERE y.permit_no = x.permit_no)) q
WHERE len > 30;

CREATE TABLE permit_pad_tract AS
SELECT m.pad_id, w.tract_id, round(sum(w.w), 2) AS well_equiv,
       round(sum(w.w) / nullif(sum(sum(w.w)) OVER (PARTITION BY m.pad_id), 0), 3) AS share
FROM   permit_pad_member m JOIN _pw w USING (permit_no)
GROUP  BY 1, 2
HAVING sum(w.w) >= 0.05;
CREATE INDEX ON permit_pad_tract (tract_id);
CREATE INDEX ON permit_pad_tract (pad_id);

ANALYZE permit_pad; ANALYZE permit_pad_tract; ANALYZE permit_pad_member;

SELECT placed, count(*) FROM permit_pad_member GROUP BY 1;
SELECT count(*) pads, sum(permits) permits, count(*) FILTER (WHERE permits >= 4) pads_4plus,
       count(*) FILTER (WHERE open_permits > 0) pads_open, max(permits) biggest,
       (SELECT count(DISTINCT pad_id) FROM permit_pad_tract) pads_with_reach FROM permit_pad;
SELECT p.id, p.permits, p.open_permits, p.operators, p.leases, p.approx,
       (SELECT string_agg(t.abstract_label || ' ' || x.well_equiv, ', ' ORDER BY x.well_equiv DESC) FROM permit_pad_tract x JOIN survey_tract t ON t.id = x.tract_id WHERE x.pad_id = p.id) AS reaches
FROM permit_pad p WHERE p.id IN (SELECT pad_id FROM permit_pad_tract WHERE tract_id = 5957);
