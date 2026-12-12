-- Stage -> pdq tables, then put production on wells, tracts and counties.
--
-- Run after the \copy of stage_pdq_* (see _prod_load/_load.sql written by
-- load/pdq_extract.py) and after 005_link.sql (it needs well.tract_id).
-- Replaces 013_link_production.sql. Safe to re-run, also with an empty stage:
-- then it only relinks wells and redoes the tract and county rollups (run it
-- that way after 005, 015 or a lateral reload).
--
-- Matching a well to what it reports under:
--   1. api  -- OG_WELL_COMPLETION lists every completion's API number with its
--              district, oil/gas code and lease number or gas ID. A well can
--              hold more than one (recompleted from oil to gas, or dual).
--   2. lease_id -- wells the completion table does not list fall back to the
--              GAS_RRCID from rrc_api_master (well.rrc_lease_id), read as an
--              oil lease or gas ID by the well's own oil_gas flag.
-- Each matched lease's volume is split equally among the wells matched to it,
-- so summing wells never multiplies a lease. A gas ID normally has one well.

\set ON_ERROR_STOP on
\timing on

-- 0. stage -> pdq tables --------------------------------------------------------
--    Only when the stage holds a new extract: run with an empty stage (after a
--    lateral reload, say) this file just relinks wells and redoes the rollups.
DROP TABLE IF EXISTS _fresh;
CREATE TEMP TABLE _fresh AS SELECT EXISTS (SELECT 1 FROM stage_pdq_month) AS yes;

DELETE FROM pdq_month WHERE (SELECT yes FROM _fresh);
INSERT INTO pdq_month
SELECT district, oil_gas, lease_no, month,
       sum(oil_bbl), sum(gas_mcf), sum(cond_bbl), sum(csgd_mcf)
FROM   stage_pdq_month
GROUP  BY district, oil_gas, lease_no, month;
ANALYZE pdq_month;

DELETE FROM pdq_well WHERE EXISTS (SELECT 1 FROM stage_pdq_well);
INSERT INTO pdq_well SELECT DISTINCT * FROM stage_pdq_well;
ANALYZE pdq_well;

-- names: from the new extract, else kept from the last one
DROP TABLE IF EXISTS _names;
CREATE TEMP TABLE _names AS
SELECT DISTINCT ON (district, oil_gas, lease_no) district, oil_gas, lease_no, lease_name, operator_no,
       operator_name, field_no, field_name, gas_well_no
FROM  (SELECT 1 AS pri, district, oil_gas, lease_no, lease_name, operator_no, operator_name,
              field_no, field_name, gas_well_no FROM stage_pdq_lease
       UNION ALL
       SELECT 2, district, oil_gas, lease_no, lease_name, operator_no, operator_name,
              field_no, field_name, gas_well_no FROM pdq_lease) x
ORDER  BY district, oil_gas, lease_no, pri;

-- the trailing twelve months run back from the newest month in the file, not
-- from today: the RRC reports on a lag and every lease must share the window
TRUNCATE pdq_lease;
WITH last AS (SELECT max(month) AS m FROM pdq_month),
agg AS (
    SELECT district, oil_gas, lease_no,
           sum(oil_bbl)  FILTER (WHERE month > (SELECT m FROM last) - interval '12 months') AS oil_12,
           sum(gas_mcf)  FILTER (WHERE month > (SELECT m FROM last) - interval '12 months') AS gas_12,
           sum(cond_bbl) FILTER (WHERE month > (SELECT m FROM last) - interval '12 months') AS cond_12,
           sum(csgd_mcf) FILTER (WHERE month > (SELECT m FROM last) - interval '12 months') AS csgd_12,
           sum(oil_bbl) AS oil_total, sum(gas_mcf) AS gas_total,
           sum(cond_bbl) AS cond_total, sum(csgd_mcf) AS csgd_total,
           min(month) AS first_month, max(month) AS last_month,
           count(*) FILTER (WHERE oil_bbl + gas_mcf + cond_bbl + csgd_mcf > 0) AS months_prod
    FROM   pdq_month GROUP BY 1, 2, 3
)
INSERT INTO pdq_lease
SELECT a.district, a.oil_gas, a.lease_no,
       nullif(trim(s.lease_name), ''), s.operator_no, nullif(trim(s.operator_name), ''),
       s.field_no, nullif(trim(s.field_name), ''), nullif(trim(s.gas_well_no), ''),
       coalesce(a.oil_12, 0), coalesce(a.gas_12, 0), coalesce(a.cond_12, 0), coalesce(a.csgd_12, 0),
       round(coalesce(a.oil_12, 0) + coalesce(a.cond_12, 0)
             + (coalesce(a.gas_12, 0) + coalesce(a.csgd_12, 0)) / 6.0),
       a.oil_total, a.gas_total, a.cond_total, a.csgd_total,
       a.first_month, a.last_month, a.months_prod
FROM   agg a
LEFT   JOIN _names s USING (district, oil_gas, lease_no);
ANALYZE pdq_lease;
TRUNCATE stage_pdq_month, stage_pdq_lease, stage_pdq_well;

-- 1. wells -> the leases / gas wells they report under -----------------------------
DROP TABLE IF EXISTS _well_key;
CREATE TEMP TABLE _well_key AS
SELECT DISTINCT w.id AS well_id, p.district, p.oil_gas, p.lease_no, 'api'::text AS how
FROM   well w
JOIN   pdq_well p  ON p.api8 = w.api8
JOIN   pdq_lease l ON l.district = p.district AND l.oil_gas = p.oil_gas AND l.lease_no = p.lease_no;

INSERT INTO _well_key
SELECT DISTINCT w.id, c.district, CASE WHEN w.oil_gas = 'G' THEN 'G' ELSE 'O' END,
       lpad(ltrim(w.rrc_lease_id, '0'), 6, '0'), 'lease_id'
FROM   well w
JOIN   county c ON c.fips = w.county_fips
JOIN   pdq_lease l ON l.district = c.district
                  AND l.oil_gas = CASE WHEN w.oil_gas = 'G' THEN 'G' ELSE 'O' END
                  AND l.lease_no = lpad(ltrim(w.rrc_lease_id, '0'), 6, '0')
WHERE  w.rrc_lease_id ~ '^[0-9]+$' AND c.district IS NOT NULL
  AND  NOT EXISTS (SELECT 1 FROM _well_key k WHERE k.well_id = w.id);
-- when each well can report: from its completion month to its plug month (unknown = open)
ALTER TABLE _well_key ADD COLUMN from_m date, ADD COLUMN to_m date;
CREATE OR REPLACE FUNCTION _ym(t text) RETURNS date LANGUAGE plpgsql IMMUTABLE AS $f$
BEGIN
  IF t ~ '^\d{4}-\d{2}-\d{2}' THEN RETURN date_trunc('month', to_date(left(t, 10), 'YYYY-MM-DD'))::date; END IF;
  IF t ~ '^(19|20)\d{6}$' THEN RETURN date_trunc('month', to_date(t, 'YYYYMMDD'))::date; END IF;
  RETURN NULL;
EXCEPTION WHEN others THEN RETURN NULL;
END $f$;
UPDATE _well_key k SET from_m = _ym(w.completion), to_m = _ym(w.plug_date)
FROM well w WHERE w.id = k.well_id;
UPDATE _well_key SET from_m = NULL WHERE from_m > to_m;   -- bad dates: leave the well open
CREATE INDEX ON _well_key (district, oil_gas, lease_no);
ANALYZE _well_key;

-- kept: each well's share of each lease / gas well it reports under, so the
-- app can draw a tract's monthly production without redoing the match
CREATE TABLE IF NOT EXISTS well_prod_key (
    well_id  bigint  NOT NULL,
    district text    NOT NULL,
    oil_gas  char(1) NOT NULL,
    lease_no char(6) NOT NULL,
    share    numeric NOT NULL,          -- current share: 1 / wells on this lease not plugged before the 12-month window
    how      text,
    PRIMARY KEY (well_id, district, oil_gas, lease_no)
);
-- from_month / to_month: the months this well can report (completion .. plug). v_well_prod_month splits
-- each month only across the wells open that month, so a plugged well stops taking a share at its plug
-- date and a new well starts at its completion.
ALTER TABLE well_prod_key ADD COLUMN IF NOT EXISTS from_month date, ADD COLUMN IF NOT EXISTS to_month date;
TRUNCATE well_prod_key;
WITH win AS (SELECT (max(month) - interval '11 months')::date AS m FROM pdq_month),
k AS (SELECT well_id, district, oil_gas, lease_no, min(how) AS how, min(from_m) AS from_m, max(to_m) AS to_m,
             bool_and(to_m IS NULL) OR max(to_m) >= (SELECT m FROM win) AS live
      FROM _well_key GROUP BY 1, 2, 3, 4),
n AS (SELECT district, oil_gas, lease_no, count(*) AS n_all, count(*) FILTER (WHERE live) AS n_live FROM k GROUP BY 1, 2, 3)
INSERT INTO well_prod_key (well_id, district, oil_gas, lease_no, share, how, from_month, to_month)
SELECT k.well_id, k.district, k.oil_gas, k.lease_no,
       CASE WHEN n.n_live = 0 THEN 1.0 / n.n_all      -- every well plugged: keep the old even split
            WHEN k.live      THEN 1.0 / n.n_live
            ELSE 0 END,
       k.how, k.from_m, k.to_m
FROM   k JOIN n USING (district, oil_gas, lease_no);
CREATE INDEX IF NOT EXISTS well_prod_key_lease_idx ON well_prod_key (district, oil_gas, lease_no);
ANALYZE well_prod_key;

UPDATE well SET prod_oil_12 = NULL, prod_gas_12 = NULL, prod_boe_12 = NULL, prod_last = NULL,
                prod_cond_12 = NULL, prod_csgd_12 = NULL, prod_gaswell_12 = NULL,
                prod_kind = NULL, prod_leases = NULL, prod_match = NULL
WHERE  prod_last IS NOT NULL OR prod_kind IS NOT NULL OR prod_oil_12 IS NOT NULL;

WITH per_well AS (
    SELECT k.well_id,
           sum(l.oil_12::numeric  * k.share) AS oil,
           sum(l.cond_12::numeric * k.share) AS cond,
           sum(l.csgd_12::numeric * k.share) AS csgd,
           sum(l.gas_12::numeric  * k.share) AS gas,
           sum(l.boe_12::numeric  * k.share) AS boe,
           max(l.last_month) FILTER (WHERE k.share > 0 OR k.to_month IS NULL) AS last,
           string_agg(DISTINCT k.oil_gas, '' ORDER BY k.oil_gas DESC) AS kind,
           string_agg(k.district || '-' || k.oil_gas || '-' || k.lease_no, ' ' ORDER BY k.oil_gas DESC, k.lease_no) AS leases,
           min(k.how) AS how
    FROM   well_prod_key k
    JOIN   pdq_lease l USING (district, oil_gas, lease_no)
    GROUP  BY k.well_id
)
UPDATE well w
SET    prod_oil_12     = round(p.oil),
       prod_cond_12    = round(p.cond),
       prod_csgd_12    = round(p.csgd),
       prod_gaswell_12 = round(p.gas),
       prod_gas_12     = round(p.csgd + p.gas),
       prod_boe_12     = round(p.boe),
       prod_last       = p.last,
       prod_kind       = p.kind,
       prod_leases     = p.leases,
       prod_match      = p.how
FROM   per_well p
WHERE  w.id = p.well_id;
ANALYZE well;
-- a plugged well's last production month is its plug month at the latest
UPDATE well w SET prod_last = least(w.prod_last, k.to_month)
FROM (SELECT well_id, max(to_month) AS to_month FROM well_prod_key GROUP BY 1 HAVING bool_and(to_month IS NOT NULL)) k
WHERE k.well_id = w.id AND w.prod_last > k.to_month;

-- month by month: each lease month split across the wells open that month (completion .. plug); a month in
-- which none of the lease's wells is open falls back to an even split over all of them
CREATE INDEX IF NOT EXISTS pdq_month_lease_idx ON pdq_month (district, oil_gas, lease_no, month);
CREATE OR REPLACE VIEW v_well_prod_month AS
SELECT k.well_id, k.district, k.oil_gas, k.lease_no, m.month,
       m.oil_bbl, m.gas_mcf, m.cond_bbl, m.csgd_mcf,
       CASE WHEN c.n_open > 0 THEN CASE WHEN o.open THEN 1.0 / c.n_open ELSE 0 END
            ELSE 1.0 / c.n_all END AS share
FROM   well_prod_key k
JOIN   pdq_month m ON m.district = k.district AND m.oil_gas = k.oil_gas AND m.lease_no = k.lease_no
CROSS  JOIN LATERAL (SELECT (k.from_month IS NULL OR k.from_month <= m.month)
                        AND (k.to_month   IS NULL OR k.to_month   >= m.month) AS open) o
CROSS  JOIN LATERAL (SELECT count(*) AS n_all,
                            count(*) FILTER (WHERE (x.from_month IS NULL OR x.from_month <= m.month)
                                               AND (x.to_month   IS NULL OR x.to_month   >= m.month)) AS n_open
                     FROM well_prod_key x
                     WHERE x.district = k.district AND x.oil_gas = k.oil_gas AND x.lease_no = k.lease_no) c;

-- 2. tract rollups -------------------------------------------------------------------
--    Through v_well_tract: a horizontal well counts on every tract its lateral
--    crosses (2%+ of its footage, see 026b), weighted by footage; any other well
--    counts wholly on its surface tract. A well is "producing" on each tract it
--    touches, so wells_producing is a count of wells, not of shares.
UPDATE survey_tract SET prod_oil_12 = NULL, prod_gas_12 = NULL, prod_cond_12 = NULL,
                        vol12 = NULL, last_prod = NULL, wells_producing = 0, gas_wells_producing = 0
WHERE  prod_oil_12 IS NOT NULL OR vol12 IS NOT NULL OR wells_producing <> 0 OR gas_wells_producing <> 0;

UPDATE survey_tract t
SET    prod_oil_12         = round(s.oil),
       prod_gas_12         = round(s.gas),
       prod_cond_12        = round(s.cond),
       vol12               = round(s.boe),
       last_prod           = to_char(s.last, 'YYYY-MM'),
       wells_producing     = s.producing,
       gas_wells_producing = s.gas_producing
FROM ( SELECT vt.tract_id,
              sum(w.prod_oil_12  * vt.share) AS oil,
              sum(w.prod_gas_12  * vt.share) AS gas,
              sum(w.prod_cond_12 * vt.share) AS cond,
              sum(w.prod_boe_12  * vt.share) AS boe,
              max(w.prod_last) AS last,
              count(*) FILTER (WHERE coalesce(w.prod_boe_12, 0) > 0) AS producing,
              count(*) FILTER (WHERE w.prod_kind LIKE '%G%' AND coalesce(w.prod_gaswell_12, 0) > 0) AS gas_producing
       FROM   v_well_tract vt
       JOIN   well w ON w.id = vt.well_id
       WHERE  w.prod_boe_12 IS NOT NULL
       GROUP  BY vt.tract_id) s
WHERE  s.tract_id = t.id;

-- 3. county rollups ------------------------------------------------------------------
UPDATE county SET prod_oil_12 = NULL, prod_gas_12 = NULL, prod_cond_12 = NULL;
UPDATE county c
SET    prod_oil_12 = s.oil, prod_gas_12 = s.gas, prod_cond_12 = s.cond
FROM ( SELECT county_fips, sum(prod_oil_12) AS oil, sum(prod_gas_12) AS gas, sum(prod_cond_12) AS cond
       FROM   well WHERE prod_boe_12 IS NOT NULL GROUP BY county_fips) s
WHERE  s.county_fips = c.fips;
ANALYZE survey_tract; ANALYZE county;

-- 4. the well card carries production and the tracts a lateral crosses ----------
CREATE OR REPLACE VIEW v_well_card AS
SELECT w.id, w.api8, w.county_fips, c.name AS county_name, c.rrc,
       w.operator, w.lease_name, w.field_name, w.completion, w.plug_date,
       w.total_depth, w.oil_gas, w.horizontal, w.well_number, w.on_schedule,
       w.abstract, w.block, w.section, w.survey_name,
       ST_Y(w.geom) AS lat, ST_X(w.geom) AS lon,
       w.tract_id, t.abstract_label AS tract_abstract, t.owners AS tract_owners,
       w.parcel_id, p.owner_name AS surface_owner, p.care_of AS surface_care_of,
       p.mail_address AS surface_mail, p.legal_desc AS surface_legal,
       p.acres AS parcel_acres, p.market_value AS parcel_market_value,
       p.prop_id, p.instrument, p.deed_volume, p.deed_page,
       w.lease_sheet_id, l.rrc_number, l.lease_name AS sheet_lease_name,
       l.operator_name AS sheet_operator, l.ri_value, l.wi_value,
       l.ri_decimal, l.well_count, l.depth_ft,
       w.prod_oil_12, w.prod_cond_12, w.prod_csgd_12, w.prod_gaswell_12, w.prod_gas_12,
       w.prod_boe_12, w.prod_last, w.prod_kind, w.prod_leases, w.prod_match,
       (SELECT json_agg(json_build_object('tract_id', s.tract_id, 'abstract', st.abstract_label,
                                          'feet', s.feet, 'share', round(s.share, 4))
                        ORDER BY s.share DESC)
        FROM well_tract_share s JOIN survey_tract st ON st.id = s.tract_id
        WHERE s.well_id = w.id) AS lateral_tracts
FROM   well w
JOIN   county c        ON c.fips = w.county_fips
LEFT   JOIN survey_tract t ON t.id = w.tract_id
LEFT   JOIN parcel p       ON p.id = w.parcel_id
LEFT   JOIN lease_sheet l  ON l.id = w.lease_sheet_id;

-- 5. what landed ---------------------------------------------------------------------
SELECT (SELECT max(month) FROM pdq_month) AS newest_month,
       (SELECT count(*) FROM pdq_lease WHERE oil_gas = 'O' AND boe_12 > 0) AS oil_leases_producing,
       (SELECT count(*) FROM pdq_lease WHERE oil_gas = 'G' AND boe_12 > 0) AS gas_wells_producing;

SELECT prod_match, prod_kind, count(*) AS wells, sum(prod_boe_12) AS boe_12
FROM   well WHERE prod_kind IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2;

-- statewide check: what the wells carry against what the leases reported
SELECT l.oil_gas, sum(l.boe_12) AS reported_boe_12,
       sum(l.boe_12) FILTER (WHERE EXISTS (SELECT 1 FROM _well_key k
             WHERE k.district = l.district AND k.oil_gas = l.oil_gas AND k.lease_no = l.lease_no)) AS on_wells_boe_12
FROM   pdq_lease l GROUP BY 1;

SELECT c.name, c.prod_oil_12 AS oil_12_bbl, c.prod_cond_12 AS cond_12_bbl, c.prod_gas_12 AS gas_12_mcf,
       (SELECT count(*) FROM well w WHERE w.county_fips = c.fips AND w.prod_kind LIKE '%G%'
          AND coalesce(w.prod_gaswell_12, 0) > 0) AS gas_wells_producing
FROM   county c
WHERE  c.name IN ('Midland','Martin','Andrews','Ector','Howard','Reeves','Loving','Upton',
                  'Reagan','Glasscock','Ward','Winkler','Crane','Pecos','Dawson','Gaines',
                  'Yoakum','Borden','Mitchell','Sterling','Irion','Culberson')
ORDER  BY c.prod_gas_12 DESC NULLS LAST;
