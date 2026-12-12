-- Attach RRC production to wells, tracts and counties.
--
-- Run after load_production.py, and after 005_link.sql (it needs well.tract_id).
-- Safe to re-run.
--
-- Allocation: a lease's volume is reported for the LEASE, not per well, so each
-- well on a lease carries an equal share of it. That way summing wells inside a
-- tract cannot multiply a lease's production by the number of wells on it. It
-- does mean a tract holding two of a lease's ten wells is credited with a fifth
-- of that lease, which is the honest answer in the absence of per-well
-- allocation factors -- the RRC does not publish those for oil leases.

\set ON_ERROR_STOP on
\timing on

ANALYZE well;

-- 1. wells -> their lease's production share --------------------------------
UPDATE well SET prod_oil_12 = NULL, prod_gas_12 = NULL,
                prod_boe_12 = NULL, prod_last = NULL
WHERE  prod_oil_12 IS NOT NULL OR prod_last IS NOT NULL;

WITH keyed AS (
    SELECT w.id, c.district AS d,
           lpad(ltrim(w.rrc_lease_id, '0'), 6, '0') AS ln
    FROM   well w
    JOIN   county c ON c.fips = w.county_fips
    WHERE  w.rrc_lease_id IS NOT NULL
      AND  w.rrc_lease_id <> ''
      AND  w.rrc_lease_id ~ '^[0-9]+$'
      AND  c.district IS NOT NULL
),
per_lease AS (
    SELECT d, ln, count(*) AS wells FROM keyed GROUP BY 1, 2
)
UPDATE well w
SET    prod_oil_12 = round(s.oil_12::numeric / p.wells),
       prod_gas_12 = round(s.gas_12::numeric / p.wells),
       prod_boe_12 = round(s.boe_12::numeric / p.wells),
       prod_last   = s.last_month
FROM   keyed k
JOIN   per_lease p                ON p.d = k.d AND p.ln = k.ln
JOIN   lease_production_summary s ON s.district = k.d AND s.lease_no = k.ln
WHERE  w.id = k.id;

ANALYZE well;

-- 2. tract rollups -----------------------------------------------------------
UPDATE survey_tract SET prod_oil_12 = NULL, prod_gas_12 = NULL,
                        vol12 = NULL, last_prod = NULL, wells_producing = 0
WHERE  prod_oil_12 IS NOT NULL OR vol12 IS NOT NULL OR wells_producing <> 0;

UPDATE survey_tract t
SET    prod_oil_12     = s.oil,
       prod_gas_12     = s.gas,
       vol12           = s.boe,
       last_prod       = to_char(s.last, 'YYYY-MM'),
       wells_producing = s.producing
FROM ( SELECT tract_id,
              sum(prod_oil_12)  AS oil,
              sum(prod_gas_12)  AS gas,
              sum(prod_boe_12)  AS boe,
              max(prod_last)    AS last,
              count(*) FILTER (WHERE coalesce(prod_boe_12, 0) > 0) AS producing
       FROM   well
       WHERE  tract_id IS NOT NULL AND prod_boe_12 IS NOT NULL
       GROUP  BY tract_id) s
WHERE  s.tract_id = t.id;

-- 3. county rollups ----------------------------------------------------------
UPDATE county c SET prod_oil_12 = NULL, prod_gas_12 = NULL;

UPDATE county c
SET    prod_oil_12 = s.oil,
       prod_gas_12 = s.gas
FROM ( SELECT county_fips, sum(prod_oil_12) AS oil, sum(prod_gas_12) AS gas
       FROM   well WHERE prod_boe_12 IS NOT NULL
       GROUP  BY county_fips) s
WHERE  s.county_fips = c.fips;

ANALYZE survey_tract;
ANALYZE county;

-- 4. what landed -------------------------------------------------------------
SELECT count(*)                                                AS wells,
       count(*) FILTER (WHERE prod_boe_12 IS NOT NULL)          AS wells_matched,
       round(100.0 * count(*) FILTER (WHERE prod_boe_12 IS NOT NULL)
             / nullif(count(*), 0), 1)                          AS pct_matched
FROM   well;

SELECT c.district,
       count(*)                                   AS counties,
       sum(c.prod_oil_12)                         AS oil_12_bbl,
       sum(c.prod_gas_12)                         AS gas_12_mcf
FROM   county c
GROUP  BY c.district ORDER BY sum(c.prod_oil_12) DESC NULLS LAST;

SELECT c.name, c.prod_oil_12 AS oil_12_bbl, c.prod_gas_12 AS gas_12_mcf,
       (SELECT count(*) FROM survey_tract t
        WHERE t.county_fips = c.fips AND coalesce(t.vol12, 0) > 0) AS tracts_producing
FROM   county c
WHERE  c.name IN ('Midland','Martin','Andrews','Ector','Howard','Reeves',
                  'Loving','Upton','Reagan','Glasscock','Ward','Winkler',
                  'Crane','Pecos','Dawson','Gaines','Yoakum','Borden',
                  'Mitchell','Sterling','Irion')
ORDER  BY c.prod_oil_12 DESC NULLS LAST;
