-- 061_tract_lease_royalty.sql — royalty rates read from the recorded leases on each tract (from lease_rule, 060).
-- Each lessor's royalty is their own lease's rate; a tract-wide average would need the mineral ownership
-- schedule to weight it, so this keeps the range and the most recent lease rather than averaging.
\set ON_ERROR_STOP on
DROP TABLE IF EXISTS tract_lease_royalty;
CREATE TABLE tract_lease_royalty AS
WITH r AS (
    SELECT h.tract_id, h.instrument_id, h.lease_date, h.verdict, lr.roy_main, lr.roy_min, lr.roy_max, lr.roy_text,
           coalesce(i.series || ' ' || i.volume || '/' || i.page, h.cite) AS cite,
           (h.verdict NOT IN ('LIKELY_TERMINATED', 'PUGH_RELEASED', 'RELEASED')) AS live
    FROM hbp_lease_read h JOIN lease_rule lr ON lr.instrument_id = h.instrument_id
    LEFT JOIN instrument i ON i.id = h.instrument_id
    WHERE lr.roy_main IS NOT NULL),
pick0 AS (  -- live leases if the tract has any with a rate read, else every lease read
    SELECT r.* FROM r WHERE r.live OR NOT EXISTS (SELECT 1 FROM r r2 WHERE r2.tract_id = r.tract_id AND r2.live)),
-- The HBP screen still calls many 1950s-80s leases "held" because the tract produces today. Until that
-- read checks releases and each lease's own wells, the range uses leases recorded since 1990 where a tract has any.
pick AS (
    SELECT p.* FROM pick0 p WHERE p.lease_date >= DATE '1990-01-01'
       OR NOT EXISTS (SELECT 1 FROM pick0 q WHERE q.tract_id = p.tract_id AND q.lease_date >= DATE '1990-01-01'))
SELECT p.tract_id,
       count(*) AS leases_with_royalty,
       bool_or(p.live) AS from_live_leases,
       min(p.roy_min) AS roy_min, max(p.roy_max) AS roy_max,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY p.roy_main) AS roy_median,
       (array_agg(p.roy_main ORDER BY p.lease_date DESC NULLS LAST))[1] AS roy_latest,
       (array_agg(p.roy_text ORDER BY p.lease_date DESC NULLS LAST))[1] AS roy_latest_text,
       (array_agg(p.cite ORDER BY p.lease_date DESC NULLS LAST))[1] AS roy_latest_cite,
       max(p.lease_date) AS roy_latest_date,
       bool_and(p.lease_date >= DATE '1990-01-01') AS since_1990
FROM pick p GROUP BY p.tract_id;
CREATE UNIQUE INDEX ON tract_lease_royalty (tract_id);
ANALYZE tract_lease_royalty;
SELECT count(*) tracts, round(avg(roy_median)::numeric, 4) avg_median, count(*) FILTER (WHERE from_live_leases) from_live FROM tract_lease_royalty;
