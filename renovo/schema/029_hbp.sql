-- Held-by-production screen, per well and per survey tract.
--
--   docker exec permian-db psql -U permian -d permian -v county=48317 -f /schema/029_hbp.sql
--
-- (county defaults to Martin, 48317). Inputs, all already loaded:
--   pdq_month / well_prod_key  monthly RRC production per lease or gas well, and which wells report under it
--   pdq_well                   RRC shut-in date and 14(b)(2) status per completion
--   well, v_well_tract         wells, plug dates, TD, and each well's tract shares (laterals by footage)
--   well_lateral_path          lateral lines, for the area each producing well covers
--   instrument(_legal)         recorded leases, releases and pooling designations, linked to tracts
--
-- A screen, not a title opinion. "Held" here means a producing wellbore sits on
-- or crosses the tract, or a recorded pooling designation ties the tract to one
-- that does. Whether a given lease is actually held depends on its own terms
-- (Pugh, retained-acreage and depth clauses, cessation-of-production periods,
-- shut-in royalty) and on whether the unit was validly formed; none of that is
-- in the index. Coverage and depth figures show where those clauses would bite.
--
-- Production status is measured against the newest month the RRC dump carries.
-- The newest month is always partly reported, so "producing" means production
-- in any of the newest three months.

\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;
\if :{?county}
\else
  \set county 48317
\endif
SELECT set_config('hbp.county', :'county', false);

-- reference months
DROP TABLE IF EXISTS _hbp_ref;
CREATE TEMP TABLE _hbp_ref AS
SELECT max(month) AS newest,
       (max(month) - interval '2 months')::date  AS prod_since,     -- producing: last month >= this
       (max(month) - interval '11 months')::date AS recent_since,   -- stopped within a year
       (current_date - interval '3 years')::date AS lease_since     -- "recent" leasing activity
FROM   pdq_month;

-- 1. wells ------------------------------------------------------------------------
-- every well with a share on a tract in the county (laterals from next door count)
DROP TABLE IF EXISTS _hbp_w;
CREATE TEMP TABLE _hbp_w AS
SELECT DISTINCT vt.well_id
FROM   v_well_tract vt JOIN survey_tract t ON t.id = vt.tract_id
WHERE  t.county_fips = current_setting('hbp.county');
CREATE INDEX ON _hbp_w (well_id);

CREATE TABLE IF NOT EXISTS hbp_well (
    well_id      bigint PRIMARY KEY,
    county_fips  text,
    api8         text,
    status       text,       -- producing | shut_in | stopped_recent | stopped_older | plugged | no_production
    last_prod    date,
    shutin_since text,       -- YYYYMM from the RRC completion record
    is_14b2      boolean,
    boe_12       numeric,
    total_depth  integer,
    horizontal   boolean,
    has_lateral  boolean,    -- a mapped RRC lateral (catches horizontals the well table misses)
    operator     text,
    built_at     timestamptz DEFAULT now()
);
ALTER TABLE hbp_well ADD COLUMN IF NOT EXISTS has_lateral boolean;
DELETE FROM hbp_well WHERE well_id IN (SELECT well_id FROM _hbp_w);

INSERT INTO hbp_well (well_id, county_fips, api8, status, last_prod, shutin_since, is_14b2,
                      boe_12, total_depth, horizontal, has_lateral, operator)
SELECT w.id, w.county_fips, w.api8,
       CASE
         WHEN nullif(trim(w.plug_date), '') IS NOT NULL               THEN 'plugged'
         WHEN s.all_shut                                              THEN 'shut_in'
         WHEN p.last_prod >= r.prod_since                             THEN 'producing'
         WHEN coalesce(s.any_14b2, false)                             THEN 'shut_in'
         WHEN p.last_prod >= r.recent_since                           THEN 'stopped_recent'
         WHEN p.last_prod IS NOT NULL                                 THEN 'stopped_older'
         ELSE 'no_production'
       END,
       p.last_prod, s.shutin_since, s.any_14b2,
       w.prod_boe_12, w.total_depth, w.horizontal,
       EXISTS (SELECT 1 FROM well_lateral_path lp WHERE lp.api8 = w.api8), w.operator
FROM   _hbp_w x
JOIN   well w ON w.id = x.well_id
CROSS  JOIN _hbp_ref r
LEFT   JOIN LATERAL (
    SELECT max(m.month) AS last_prod
    FROM   well_prod_key k
    JOIN   pdq_month m ON m.district = k.district AND m.oil_gas = k.oil_gas AND m.lease_no = k.lease_no
    WHERE  k.well_id = w.id
      AND  coalesce(m.oil_bbl, 0) + coalesce(m.gas_mcf, 0) + coalesce(m.cond_bbl, 0) + coalesce(m.csgd_mcf, 0) > 0
) p ON true
LEFT   JOIN LATERAL (
    SELECT bool_and(coalesce(q.well_shutin, '000000') > '000000') AS all_shut,
           bool_or(q.status_14b2 = 'Y') AS any_14b2,
           max(nullif(q.well_shutin, '000000')) AS shutin_since
    FROM   pdq_well q WHERE q.api8 = w.api8
) s ON true;
ANALYZE hbp_well;

-- 2. area each producing well covers -------------------------------------------------
-- A proxy for the acreage a producing wellbore develops: the lateral buffered
-- 660 ft each side (a typical half-spacing between Permian laterals), or for a
-- vertical a 40-acre circle around the surface hole. Measured in Texas Centric
-- Albers (EPSG 3083, metres).
DROP TABLE IF EXISTS _hbp_cover;
CREATE TEMP TABLE _hbp_cover AS
SELECT h.well_id,
       CASE WHEN lp.geom IS NOT NULL
            THEN ST_Buffer(ST_Transform(lp.geom, 3083), 201.2)
            ELSE ST_Buffer(ST_Transform(w.geom, 3083), 227.0)
       END AS g
FROM   hbp_well h
JOIN   _hbp_w x ON x.well_id = h.well_id
JOIN   well w ON w.id = h.well_id
LEFT   JOIN LATERAL (SELECT ST_Collect(geom) AS geom FROM well_lateral_path p WHERE p.api8 = w.api8) lp ON true
WHERE  h.status = 'producing' AND (lp.geom IS NOT NULL OR w.geom IS NOT NULL);
CREATE INDEX ON _hbp_cover USING gist (g);

DROP TABLE IF EXISTS _hbp_tg;
CREATE TEMP TABLE _hbp_tg AS
SELECT id AS tract_id, ST_Transform(CASE WHEN ST_IsValid(geom) THEN geom ELSE ST_MakeValid(geom) END, 3083) AS g
FROM   survey_tract WHERE county_fips = current_setting('hbp.county') AND geom IS NOT NULL;
CREATE INDEX ON _hbp_tg USING gist (g);

DROP TABLE IF EXISTS _hbp_area;
CREATE TEMP TABLE _hbp_area AS
SELECT t.tract_id, ST_Area(t.g) AS tract_m2,
       coalesce(ST_Area(ST_Intersection(t.g, ST_Union(c.g))), 0) AS cover_m2,
       ST_Transform(ST_Difference(t.g, coalesce(ST_Union(c.g), ST_SetSRID('POLYGON EMPTY'::geometry, 3083))), 4326) AS open_geom
FROM   _hbp_tg t
LEFT   JOIN _hbp_cover c ON ST_Intersects(c.g, t.g)
GROUP  BY t.tract_id, t.g;

-- 3. recorded instruments per tract ----------------------------------------------------
DROP TABLE IF EXISTS _hbp_inst;
CREATE TEMP TABLE _hbp_inst AS
SELECT l.tract_id,
       count(DISTINCT i.id) FILTER (WHERE i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE')
                                      AND i.recorded_date >= r.lease_since) AS leases_recent,
       max(i.recorded_date) FILTER (WHERE i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE')) AS last_lease,
       count(DISTINCT i.id) FILTER (WHERE i.inst_type = 'LEASE_RELEASE'
                                      AND i.recorded_date >= r.lease_since) AS releases_recent,
       max(i.recorded_date) FILTER (WHERE i.inst_type = 'LEASE_RELEASE') AS last_release,
       count(DISTINCT i.id) FILTER (WHERE i.inst_type = 'POOLING_DESIGNATION') AS pool_designations,
       max(i.recorded_date) FILTER (WHERE i.inst_type = 'POOLING_DESIGNATION') AS last_pooling
FROM   instrument_legal l
JOIN   instrument i ON i.id = l.instrument_id
CROSS  JOIN _hbp_ref r
WHERE  i.county_fips = current_setting('hbp.county') AND l.tract_id IS NOT NULL
GROUP  BY l.tract_id;

-- 4. tracts --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS hbp_tract (
    tract_id          bigint PRIMARY KEY,
    county_fips       text,
    status            text,      -- HBP | HBP_UNIT | SHUT_IN | AT_RISK | LAPSED | NO_PRODUCTION
    wells_producing   integer,
    wells_shut_in     integer,
    wells_stopped_12  integer,   -- stopped 3-12 months ago
    wells_plugged     integer,
    last_prod         date,
    boe_12            numeric,
    covered_pct       numeric,   -- share of the tract inside producing wellbores' footprint
    open_acres        numeric,
    open_geom         geometry(Geometry, 4326),
    horiz_producing   integer,   -- producing horizontals with a share on the tract
    hold_strength     text,      -- for HBP: HORIZONTAL | VERTICAL_ONLY | FRAGILE
    deepest_prod_td   integer,   -- deepest TD among producing wells
    deepest_td        integer,   -- deepest TD of any well on the tract
    operators         text,      -- producing operators, largest first
    unit_via          text,      -- for HBP_UNIT: the producing tract(s) the designation ties it to
    leases_recent     integer,
    last_lease        date,
    releases_recent   integer,
    last_release      date,
    pool_designations integer,
    last_pooling      date,
    built_at          timestamptz DEFAULT now()
);
ALTER TABLE hbp_tract ALTER COLUMN open_geom TYPE geometry(Geometry, 4326);
ALTER TABLE hbp_tract ADD COLUMN IF NOT EXISTS horiz_producing integer;
ALTER TABLE hbp_tract ADD COLUMN IF NOT EXISTS hold_strength text;
DELETE FROM hbp_tract WHERE county_fips = current_setting('hbp.county');

INSERT INTO hbp_tract (tract_id, county_fips, status, wells_producing, wells_shut_in, wells_stopped_12,
                       wells_plugged, last_prod, boe_12, covered_pct, open_acres, open_geom,
                       deepest_prod_td, deepest_td, operators, horiz_producing,
                       leases_recent, last_lease, releases_recent, last_release, pool_designations, last_pooling)
SELECT t.id, t.county_fips,
       CASE WHEN coalesce(s.producing, 0) > 0 THEN 'HBP'
            WHEN coalesce(s.shut_in, 0)   > 0 THEN 'SHUT_IN'
            WHEN coalesce(s.stopped, 0)   > 0 THEN 'AT_RISK'
            WHEN s.last_prod IS NOT NULL      THEN 'LAPSED'
            ELSE 'NO_PRODUCTION' END,
       coalesce(s.producing, 0), coalesce(s.shut_in, 0), coalesce(s.stopped, 0), coalesce(s.plugged, 0),
       s.last_prod, s.boe_12,
       round((100.0 * a.cover_m2 / NULLIF(a.tract_m2, 0))::numeric, 1),
       round(((a.tract_m2 - a.cover_m2) / 4046.856)::numeric, 1),
       CASE WHEN a.cover_m2 > 0 THEN a.open_geom END,
       s.deep_prod, s.deep_any, s.operators, coalesce(s.horiz, 0),
       coalesce(n.leases_recent, 0), n.last_lease, coalesce(n.releases_recent, 0), n.last_release,
       coalesce(n.pool_designations, 0), n.last_pooling
FROM   survey_tract t
LEFT   JOIN (
    SELECT vt.tract_id,
           count(DISTINCT h.well_id) FILTER (WHERE h.status = 'producing')      AS producing,
           count(DISTINCT h.well_id) FILTER (WHERE h.status = 'shut_in')        AS shut_in,
           count(DISTINCT h.well_id) FILTER (WHERE h.status = 'stopped_recent') AS stopped,
           count(DISTINCT h.well_id) FILTER (WHERE h.status = 'plugged')        AS plugged,
           max(h.last_prod)                                                     AS last_prod,
           round(sum(coalesce(h.boe_12, 0) * vt.share))                         AS boe_12,
           count(DISTINCT h.well_id) FILTER (WHERE h.status = 'producing' AND (h.horizontal OR h.has_lateral)) AS horiz,
           max(h.total_depth) FILTER (WHERE h.status = 'producing')             AS deep_prod,
           max(h.total_depth)                                                   AS deep_any,
           (SELECT string_agg(op, ', ' ORDER BY b DESC) FROM (
               SELECT h2.operator AS op, sum(coalesce(h2.boe_12, 0) * v2.share) AS b
               FROM   v_well_tract v2 JOIN hbp_well h2 ON h2.well_id = v2.well_id
               WHERE  v2.tract_id = vt.tract_id AND h2.status = 'producing' AND h2.operator IS NOT NULL
               GROUP  BY h2.operator ORDER BY 2 DESC LIMIT 3) o)                AS operators
    FROM   v_well_tract vt JOIN hbp_well h ON h.well_id = vt.well_id
    GROUP  BY vt.tract_id
) s ON s.tract_id = t.id
LEFT   JOIN _hbp_area a ON a.tract_id = t.id
LEFT   JOIN _hbp_inst n ON n.tract_id = t.id
WHERE  t.county_fips = current_setting('hbp.county');

-- held through a recorded pooling designation that also covers a producing tract
WITH unit_mates AS (
    SELECT DISTINCT a.tract_id, b.tract_id AS mate
    FROM   instrument i
    JOIN   instrument_legal a ON a.instrument_id = i.id
    JOIN   instrument_legal b ON b.instrument_id = i.id AND b.tract_id <> a.tract_id
    WHERE  i.inst_type = 'POOLING_DESIGNATION' AND i.county_fips = current_setting('hbp.county')
      AND  a.tract_id IS NOT NULL AND b.tract_id IS NOT NULL
)
UPDATE hbp_tract h
SET    status = 'HBP_UNIT',
       unit_via = u.via
FROM ( SELECT m.tract_id, string_agg(DISTINCT st.abstract_label, ', ') AS via
       FROM   unit_mates m
       JOIN   hbp_tract p ON p.tract_id = m.mate AND p.status = 'HBP'
       JOIN   survey_tract st ON st.id = m.mate
       GROUP  BY m.tract_id) u
WHERE  u.tract_id = h.tract_id AND h.status <> 'HBP';
-- how firmly an HBP tract is held: by a producing horizontal; only by
-- verticals; or by at most two producers making under 5 BOE a day between them
-- here, which one bad month could end
UPDATE hbp_tract SET hold_strength =
       CASE WHEN status <> 'HBP' THEN NULL
            WHEN wells_producing <= 2 AND coalesce(boe_12, 0) < 5 * 365 THEN 'FRAGILE'
            WHEN horiz_producing > 0 THEN 'HORIZONTAL'
            ELSE 'VERTICAL_ONLY' END
WHERE  county_fips = current_setting('hbp.county');
ANALYZE hbp_tract;

-- 5. summary ------------------------------------------------------------------------------
\pset footer off
SELECT newest AS newest_rrc_month, prod_since AS producing_if_since FROM _hbp_ref;

SELECT status, count(*) AS wells FROM hbp_well WHERE county_fips = current_setting('hbp.county')
GROUP BY 1 ORDER BY 2 DESC;

SELECT h.status, count(*) AS tracts, round(sum(t.acres)) AS acres,
       round(avg(h.covered_pct), 1) AS avg_covered_pct, round(sum(h.open_acres)) AS open_acres_in_status,
       sum(h.leases_recent) AS leases_3y, sum(h.releases_recent) AS releases_3y
FROM   hbp_tract h JOIN survey_tract t ON t.id = h.tract_id
WHERE  h.county_fips = current_setting('hbp.county')
GROUP  BY 1 ORDER BY 2 DESC;

SELECT h.hold_strength, count(*) AS tracts, round(sum(t.acres)) AS acres, round(avg(h.covered_pct), 1) AS avg_covered_pct,
       round(sum(h.open_acres)) AS open_acres, sum(h.leases_recent) AS leases_3y
FROM   hbp_tract h JOIN survey_tract t ON t.id = h.tract_id
WHERE  h.county_fips = current_setting('hbp.county') AND h.status = 'HBP' GROUP BY 1 ORDER BY 2 DESC;

SELECT width_bucket(covered_pct, 0, 100, 4) AS quartile, min(covered_pct), max(covered_pct), count(*)
FROM   hbp_tract WHERE county_fips = current_setting('hbp.county') AND status = 'HBP'
GROUP  BY 1 ORDER BY 1;

SELECT t.abstract_label, t.block, t.section, h.status, h.wells_producing, h.last_prod, h.covered_pct,
       h.open_acres, h.deepest_prod_td, h.operators, h.leases_recent, h.unit_via
FROM   hbp_tract h JOIN survey_tract t ON t.id = h.tract_id
WHERE  h.county_fips = current_setting('hbp.county') AND t.abstract_label IN ('A-776', 'A-82');
