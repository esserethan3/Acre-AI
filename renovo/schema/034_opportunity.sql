-- Opportunity score per survey tract, for the analyst map's heat map and the
-- tract pages. Built only where the HBP screen has run (hbp_tract; Martin today).
-- Run after 029_hbp.sql, the lease-terms load (030/031) and 033 (permits).
--
--   score (0-100) = availability (0-45)  how firmly the tract is held
--                 + open acreage (0-20)  acres outside producing wellbores' reach
--                 + activity     (0-20)  permits issued within a mile, last 3 years
--                 + proven rock  (0-15)  12-month BOE per acre of the tracts within a mile,
--                                        as a percentile within the county
-- A screen for where to look first, not a valuation.
--
-- Also: hbp_band (ordinal, for the HBP shading) and two well flags for the map.

\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;

-- well flags ---------------------------------------------------------------------------
ALTER TABLE well ADD COLUMN IF NOT EXISTS is_gas boolean;
ALTER TABLE well ADD COLUMN IF NOT EXISTS producing boolean;
UPDATE well SET is_gas = (oil_gas = 'G' OR coalesce(prod_gaswell_12, 0) > 0),
                producing = (prod_last >= (SELECT max(month) - interval '2 months' FROM pdq_month));

-- opportunity --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tract_opportunity (
    tract_id         bigint PRIMARY KEY,
    county_fips      text,
    score            integer,
    availability     integer,
    open_pts         integer,
    activity_pts     integer,
    rock_pts         integer,
    hbp_band         smallint,   -- 1 held by horizontals, 2 verticals only, 3 fragile, 4 shut-in / at risk, 5 not held
    leased_recently  boolean,    -- a lease or top lease still in its primary term
    permits_near_3y  integer,
    neighbor_boe_ac  numeric,
    reasons          text,
    built_at         timestamptz DEFAULT now()
);
DELETE FROM tract_opportunity WHERE county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract);

DROP TABLE IF EXISTS _opp_g;
CREATE TEMP TABLE _opp_g AS
SELECT h.tract_id, h.county_fips, h.status, h.hold_strength, h.lease_read, h.open_acres, t.acres, t.vol12,
       ST_Transform(CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END, 3083) AS g
FROM   hbp_tract h JOIN survey_tract t ON t.id = h.tract_id WHERE t.geom IS NOT NULL;
CREATE INDEX ON _opp_g USING gist (g);

DROP TABLE IF EXISTS _opp_p;
CREATE TEMP TABLE _opp_p AS
SELECT permit_no, ST_Transform(geom, 3083) AS g FROM permit
WHERE  geom IS NOT NULL AND coalesce(issued, pmt_issued) >= current_date - interval '3 years'
UNION ALL
SELECT permit_no, ST_Transform(bhl_geom, 3083) FROM permit
WHERE  bhl_geom IS NOT NULL AND coalesce(issued, pmt_issued) >= current_date - interval '3 years';
CREATE INDEX ON _opp_p USING gist (g);

-- all survey tracts near the county, for neighbour productivity
DROP TABLE IF EXISTS _opp_n;
CREATE TEMP TABLE _opp_n AS
SELECT t.id, t.acres, coalesce(t.vol12, 0) AS vol12,
       ST_Transform(CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END, 3083) AS g
FROM   survey_tract t
WHERE  t.geom && (SELECT ST_Expand(ST_Extent(geom), 0.05) FROM survey_tract WHERE county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract));
CREATE INDEX ON _opp_n USING gist (g);

DROP TABLE IF EXISTS _opp;
CREATE TEMP TABLE _opp AS
SELECT o.tract_id, o.county_fips, o.status, o.hold_strength, o.lease_read, o.acres, o.open_acres,
       (SELECT count(DISTINCT p.permit_no) FROM _opp_p p WHERE ST_DWithin(p.g, o.g, 1609)) AS permits_near,
       (SELECT sum(n.vol12) / NULLIF(sum(n.acres), 0) FROM _opp_n n WHERE ST_DWithin(n.g, o.g, 1609)) AS nb_boe_ac
FROM   _opp_g o;

INSERT INTO tract_opportunity (tract_id, county_fips, availability, open_pts, activity_pts, rock_pts,
                               hbp_band, leased_recently, permits_near_3y, neighbor_boe_ac, reasons)
SELECT tract_id, county_fips,
       least(45, CASE
         WHEN lease_read = 'LIKELY_OPEN'              THEN 45
         WHEN lease_read = 'LIKELY_OPEN_TOP_LEASED'   THEN 30
         WHEN lease_read = 'LEASED_IN_TERM'           THEN 5
         WHEN lease_read = 'TOP_LEASED'               THEN 15
         WHEN lease_read = 'HELD_BY_LEASE_ELSEWHERE'  THEN 12   -- 035: held by a well elsewhere on its lease
         WHEN lease_read = 'PERMITTED_NO_LEASE_FOUND' THEN 5    -- a live permit means someone holds a lease
         WHEN status IN ('NO_PRODUCTION', 'LAPSED')   THEN 35
         WHEN status IN ('SHUT_IN', 'AT_RISK')        THEN 28
         WHEN status = 'HBP_UNIT'                     THEN 10
         WHEN hold_strength = 'FRAGILE'               THEN 30
         WHEN hold_strength = 'VERTICAL_ONLY'         THEN 20
         ELSE 5 END
         + CASE WHEN lease_read IN ('HELD_PUGH_LIMITED', 'HELD_DEPTH_LIMITED') THEN 5 ELSE 0 END),
       CASE WHEN lease_read IN ('LEASED_IN_TERM', 'PERMITTED_NO_LEASE_FOUND') THEN 0
            WHEN lease_read = 'HELD_BY_LEASE_ELSEWHERE' THEN round(10 * least(1, coalesce(acres, 0) / 320.0))
            WHEN status = 'HBP' THEN round(20 * least(1, coalesce(open_acres, 0) / 320.0))
            ELSE round(20 * least(1, coalesce(acres, 0) / 320.0)) END,
       round(20 * least(1, permits_near / 15.0)),
       NULL,
       CASE WHEN lease_read = 'PERMITTED_NO_LEASE_FOUND' THEN 2
            WHEN lease_read = 'HELD_BY_LEASE_ELSEWHERE' THEN 3
            WHEN status = 'HBP' AND hold_strength = 'HORIZONTAL' THEN 1
            WHEN status = 'HBP' AND hold_strength = 'VERTICAL_ONLY' THEN 2
            WHEN status = 'HBP' AND hold_strength = 'FRAGILE' THEN 3
            WHEN status IN ('HBP_UNIT') THEN 2
            WHEN status IN ('SHUT_IN', 'AT_RISK') THEN 4
            ELSE 5 END,
       lease_read IN ('LEASED_IN_TERM', 'TOP_LEASED', 'LIKELY_OPEN_TOP_LEASED', 'PERMITTED_NO_LEASE_FOUND'),
       permits_near, round(nb_boe_ac::numeric, 2), NULL
FROM   _opp;

-- proven rock: percentile of neighbour BOE/acre within the county
UPDATE tract_opportunity o SET rock_pts = round(15 * r.pr)
FROM ( SELECT tract_id, percent_rank() OVER (PARTITION BY county_fips ORDER BY coalesce(neighbor_boe_ac, 0)) pr
       FROM tract_opportunity ) r
WHERE r.tract_id = o.tract_id;

UPDATE tract_opportunity SET score = availability + open_pts + activity_pts + coalesce(rock_pts, 0);

UPDATE tract_opportunity o SET reasons = concat_ws('; ',
    CASE WHEN h.lease_read = 'HELD_BY_LEASE_ELSEWHERE' THEN 'its lease is held by a well on another tract'
         WHEN h.lease_read = 'PERMITTED_NO_LEASE_FOUND' THEN 'drilling permit on it, so a lease almost certainly exists'
         ELSE CASE o.hbp_band WHEN 5 THEN 'not held by a producing well' WHEN 4 THEN 'held only by shut-in wells'
                    WHEN 3 THEN 'held by 1-2 marginal wells' WHEN 2 THEN 'held only by vertical wells' END END,
    CASE h.lease_read WHEN 'LIKELY_OPEN' THEN 'recorded leases past term'
                      WHEN 'HELD_PUGH_LIMITED' THEN 'Pugh clause limits what production holds'
                      WHEN 'HELD_DEPTH_LIMITED' THEN 'depth clause releases deeper rights'
                      WHEN 'LEASED_IN_TERM' THEN 'leased recently, in primary term'
                      WHEN 'SHUT_IN_ROYALTY' THEN 'held by shut-in royalty' END,
    CASE WHEN o.open_pts >= 10 THEN round(h.open_acres) || ' ac outside producing wellbores' END,
    CASE WHEN o.permits_near_3y > 0 THEN o.permits_near_3y || ' permits within a mile, last 3 yrs' END,
    CASE WHEN o.rock_pts >= 11 THEN 'neighbours in the top quarter for production per acre' END)
FROM hbp_tract h WHERE h.tract_id = o.tract_id;
CREATE INDEX IF NOT EXISTS tract_opportunity_score ON tract_opportunity (county_fips, score DESC);
ANALYZE tract_opportunity;

-- report
\pset footer off
SELECT width_bucket(score, 0, 100, 5) band, min(score), max(score), count(*) tracts FROM tract_opportunity GROUP BY 1 ORDER BY 1;
SELECT hbp_band, count(*), round(avg(score)) avg_score FROM tract_opportunity GROUP BY 1 ORDER BY 1;
SELECT t.abstract_label, round(t.acres) ac, o.score, o.availability av, o.open_pts op, o.activity_pts act, o.rock_pts rk, o.reasons
FROM tract_opportunity o JOIN survey_tract t ON t.id = o.tract_id ORDER BY o.score DESC, t.acres DESC LIMIT 20;
SELECT count(*) FILTER (WHERE is_gas) gas_wells, count(*) FILTER (WHERE is_gas AND producing) gas_producing, count(*) FILTER (WHERE producing) producing FROM well;
