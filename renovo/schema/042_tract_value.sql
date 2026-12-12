-- 042_tract_value.sql — royalty value per net mineral acre (NMA) for every survey tract.
--
-- What it answers: "if I owned one net mineral acre here at a 1/8 royalty, what is it worth?"
-- It is the tract-AVERAGE value (royalty PV spread over all the tract's acres), not the value of
-- an acre sitting under a lateral. Two parts, three price cases (low / mid / high):
--   PUD  undeveloped horizontals: open + pending permits, split over the tracts their laterals cross
--        (permit_pad_tract well-equivalents x share still open), first production 15 months after
--        the last permit issue (never sooner than 3 months from now).
--   PDP  wells already producing: horizontals by their actual performance against the type curve,
--        verticals by trailing-12-month revenue on a 7%/yr decline over 15 years.
--
-- Type curve: the median monthly oil and gas of Martin horizontals completed since 2021 (lease
-- production split equally over a lease's wells, as in 025), by month since completion, smoothed,
-- then an 8%/yr tail. The tract's curve is scaled by the median (low = 25th, high = 75th percentile)
-- of the performance of its 40 nearest horizontals against that curve.
--
-- Prices ($/bbl, $/mcf): low 55/2.00, mid 65/2.50, high 75/3.00. Royalty owners bear severance tax:
-- oil x 0.954, gas x 0.925. Discount 10%/yr. 1/8 royalty. No risking of permits.
--
-- Run after 033 (permits), 036 (pads), 024/025 (production) and 034 (so hbp_tract counties exist).
-- Safe to re-run. Counties: those in hbp_tract.
--
-- Checked against the hand-built case studies: A-160 mid PV10 about $21.1k / NRA (low 11.7k, high
-- 31.6k) and A-697 mid about $30.5k (low 17.4k, high 46.0k).

\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;
SET client_min_messages = warning;

CREATE TABLE IF NOT EXISTS tract_value (
    tract_id          bigint PRIMARY KEY,
    county_fips       text,
    acres             numeric,
    pud_well_equiv    numeric,     -- open + pending horizontal permits' laterals on this tract
    pud_first_prod_m  integer,     -- months from today to first production (weighted)
    pdp_horiz_wells   numeric,     -- horizontal wells' shares producing on the tract
    pdp_vert_wells    integer,
    nbr_scale_mid     numeric,     -- tract curve scale vs the county type curve (median of 40 nearest)
    nbr_avg_miles     numeric,     -- average distance to those 40 wells
    pud_low           numeric, pud_mid numeric, pud_high numeric,        -- PV10 per NMA, $
    pdp_low           numeric, pdp_mid numeric, pdp_high numeric,
    total_low         numeric, total_mid numeric, total_high numeric,
    pud_y1_mid        numeric,     -- first 12 months of production, undiscounted, per NMA
    pdp_next12_mid    numeric,     -- next 12 months from existing wells, undiscounted, per NMA
    confidence        text,        -- high / medium / low
    built_at          timestamptz DEFAULT now()
);
DELETE FROM tract_value WHERE county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract);

-- price decks ----------------------------------------------------------------------------------
DROP TABLE IF EXISTS _deck;
CREATE TEMP TABLE _deck (name text, p_oil numeric, p_gas numeric, q numeric);
INSERT INTO _deck VALUES ('low', 55, 2.00, 0.25), ('mid', 65, 2.50, 0.50), ('high', 75, 3.00, 0.75);

-- horizontal wells with a single lease key -------------------------------------------------------
DROP TABLE IF EXISTS _hw;
CREATE TEMP TABLE _hw AS
SELECT w.id AS well_id, w.api8, w.tract_id, w.geom, w.producing, to_date(w.completion, 'YYYY-MM-DD') AS comp,
       split_part(w.prod_leases, '-', 1) AS dist, split_part(w.prod_leases, '-', 2) AS og, split_part(w.prod_leases, '-', 3) AS lno
FROM   well w
WHERE  w.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract)
  AND  (w.horizontal OR EXISTS (SELECT 1 FROM well_lateral_path p WHERE p.api8 = w.api8))
  AND  w.completion ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
  AND  w.prod_leases ~ '^[0-9]{2}-[A-Z]-[0-9]+$';
ALTER TABLE _hw ADD COLUMN n integer;
UPDATE _hw h SET n = x.n FROM (SELECT dist, og, lno, count(*) n FROM _hw GROUP BY 1, 2, 3) x
WHERE  x.dist = h.dist AND x.og = h.og AND x.lno = h.lno;

-- monthly production per horizontal, indexed by months since completion ---------------------------
DROP TABLE IF EXISTS _wm;
CREATE TEMP TABLE _wm AS
SELECT h.well_id,
       (extract(year FROM age(pm.month, date_trunc('month', h.comp))) * 12
        + extract(month FROM age(pm.month, date_trunc('month', h.comp))))::int + 1 AS k,
       (coalesce(pm.oil_bbl, 0) + coalesce(pm.cond_bbl, 0))::numeric / h.n AS oil,
       (CASE WHEN pm.oil_gas = 'G' THEN coalesce(pm.gas_mcf, 0) ELSE coalesce(pm.csgd_mcf, 0) END)::numeric / h.n AS gas
FROM   _hw h JOIN pdq_month pm ON pm.district = h.dist AND pm.oil_gas = h.og AND pm.lease_no = h.lno
WHERE  h.comp >= date '2021-01-01';
DELETE FROM _wm WHERE k < 1 OR k > 120;
CREATE INDEX ON _wm (well_id);
CREATE INDEX ON _wm (k);

-- county type curve: median by month since completion, 3-month smoothing, non-increasing ----------
DROP TABLE IF EXISTS _tc;
CREATE TEMP TABLE _tc AS
WITH med AS (
    SELECT k, percentile_cont(0.5) WITHIN GROUP (ORDER BY oil) AS oil,
              percentile_cont(0.5) WITHIN GROUP (ORDER BY gas) AS gas, count(*) AS n
    FROM   _wm WHERE k <= 72 GROUP BY k HAVING count(*) >= 25),
sm AS (
    SELECT k, avg(oil) OVER (ORDER BY k ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING) AS oil,
              avg(gas) OVER (ORDER BY k ROWS BETWEEN 1 PRECEDING AND 1 FOLLOWING) AS gas FROM med)
SELECT k,
       min(oil) OVER (ORDER BY k ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS oil,
       min(gas) OVER (ORDER BY k ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS gas
FROM sm;
-- 8%/yr tail out to 30 years
DROP TABLE IF EXISTS _curve;
CREATE TEMP TABLE _curve AS
SELECT k, oil, gas FROM _tc
UNION ALL
SELECT g.k, l.oil * power(0.92, (g.k - l.k) / 12.0), l.gas * power(0.92, (g.k - l.k) / 12.0)
FROM   generate_series((SELECT max(k) + 1 FROM _tc), 360) g(k), (SELECT * FROM _tc ORDER BY k DESC LIMIT 1) l;

-- monthly revenue per well on the curve, by deck; stop when a well makes under $5,000 a month -----
DROP TABLE IF EXISTS _rev;
CREATE TEMP TABLE _rev AS
SELECT d.name, c.k, c.oil * d.p_oil * 0.954 + c.gas * d.p_gas * 0.925 AS rev
FROM   _curve c CROSS JOIN _deck d;
DELETE FROM _rev WHERE rev < 5000 AND k > 12;

-- PV factors: new well first producing d months from now; remaining value of a well at age k0 -----
DROP TABLE IF EXISTS _pvf;
CREATE TEMP TABLE _pvf AS
SELECT r.name, dl.d, sum(r.rev / power(1.10, (r.k + dl.d - 0.5) / 12.0)) AS pv,
       sum(r.rev) FILTER (WHERE r.k <= 12) AS y1
FROM   _rev r CROSS JOIN generate_series(0, 48) dl(d) GROUP BY 1, 2;
DROP TABLE IF EXISTS _pvrem;
CREATE TEMP TABLE _pvrem AS
SELECT r0.name, a.k0, sum(r.rev / power(1.10, (r.k - a.k0 - 0.5) / 12.0)) AS pv,
       sum(r.rev) FILTER (WHERE r.k <= a.k0 + 12) AS next12
FROM   (SELECT DISTINCT name FROM _rev) r0
CROSS  JOIN generate_series(1, 200) a(k0)
JOIN   _rev r ON r.name = r0.name AND r.k > a.k0
GROUP  BY 1, 2;

-- performance of each existing horizontal vs the curve (mid deck revenue), >= 6 months seen -------
DROP TABLE IF EXISTS _hs;
CREATE TEMP TABLE _hs AS
SELECT h.well_id, h.geom, h.producing, h.tract_id, h.comp,
       (extract(year FROM age(date '2026-07-01', date_trunc('month', h.comp))) * 12
        + extract(month FROM age(date '2026-07-01', date_trunc('month', h.comp))))::int AS k0,
       sum(m.oil * 65 * 0.954 + m.gas * 2.50 * 0.925) / nullif(sum(c.oil * 65 * 0.954 + c.gas * 2.50 * 0.925), 0) AS scale,
       count(*) AS months
FROM   _hw h JOIN _wm m ON m.well_id = h.well_id JOIN _curve c ON c.k = m.k
WHERE  h.comp >= date '2021-01-01'
GROUP  BY h.well_id, h.geom, h.producing, h.tract_id, h.comp
HAVING count(*) >= 6;
UPDATE _hs SET scale = least(3.0, greatest(0.2, scale));
CREATE INDEX ON _hs USING gist (geom);

-- tract curve scale: quantiles of the 40 nearest horizontals ---------------------------------------
DROP TABLE IF EXISTS _tscale;
CREATE TEMP TABLE _tscale AS
SELECT t.id AS tract_id, t.acres, t.county_fips,
       percentile_cont(0.25) WITHIN GROUP (ORDER BY n.scale) AS s_low,
       percentile_cont(0.50) WITHIN GROUP (ORDER BY n.scale) AS s_mid,
       percentile_cont(0.75) WITHIN GROUP (ORDER BY n.scale) AS s_high,
       avg(n.miles) AS avg_miles, count(*) AS nn
FROM   survey_tract t
CROSS  JOIN LATERAL (
         SELECT s.scale, ST_DistanceSphere(s.geom, ST_PointOnSurface(CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END)) / 1609.34 AS miles
         FROM   _hs s
         WHERE  s.comp >= date '2021-01-01' AND s.months >= 9
         ORDER  BY s.geom <-> ST_PointOnSurface(CASE WHEN ST_IsValid(t.geom) THEN t.geom ELSE ST_MakeValid(t.geom) END)
         LIMIT  40) n
WHERE  t.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract) AND t.geom IS NOT NULL
GROUP  BY t.id, t.acres, t.county_fips;
CREATE INDEX ON _tscale (tract_id);

-- PUD: open and pending permits' laterals on each tract ---------------------------------------------
DROP TABLE IF EXISTS _pud;
CREATE TEMP TABLE _pud AS
SELECT pt.tract_id,
       pt.well_equiv * (p.open_permits + coalesce(p.pending, 0))::numeric / nullif(p.permits, 0) AS weq,
       least(48, greatest(3, round(15 - CASE WHEN p.last_issued IS NULL THEN -3
              ELSE (extract(year FROM age(date '2026-10-22', p.last_issued)) * 12
                    + extract(month FROM age(date '2026-10-22', p.last_issued))) END)))::int AS dl
FROM   permit_pad_tract pt JOIN permit_pad p ON p.id = pt.pad_id
WHERE  p.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract) AND p.permits > 0
  AND  (p.open_permits + coalesce(p.pending, 0)) > 0;
CREATE TEMP TABLE _pudv AS
SELECT u.tract_id, sum(u.weq) weq, sum(u.weq * u.dl) / nullif(sum(u.weq), 0) AS dl_avg,
       sum(u.weq * s.s_low  * (SELECT pv FROM _pvf WHERE name = 'low'  AND d = u.dl)) AS pv_low,
       sum(u.weq * s.s_mid  * (SELECT pv FROM _pvf WHERE name = 'mid'  AND d = u.dl)) AS pv_mid,
       sum(u.weq * s.s_high * (SELECT pv FROM _pvf WHERE name = 'high' AND d = u.dl)) AS pv_high,
       sum(u.weq * s.s_mid  * (SELECT y1 FROM _pvf WHERE name = 'mid' AND d = 0))       AS y1_mid
FROM   _pud u JOIN _tscale s ON s.tract_id = u.tract_id GROUP BY u.tract_id;

-- PDP: every producing well, by class ---------------------------------------------------------------------
--   curve  horizontals completed since 2021: remaining value on the type curve at the well's own
--          performance (1.0 until six months of data exist)
--   mature everything else (older horizontals, verticals): trailing-12-month revenue, 7%/yr decline,
--          15 years, 10% discount
DROP TABLE IF EXISTS _pw;
CREATE TEMP TABLE _pw AS
SELECT w.id AS well_id, w.prod_oil_12, w.prod_cond_12, w.prod_boe_12,
       (w.horizontal OR EXISTS (SELECT 1 FROM well_lateral_path p WHERE p.api8 = w.api8)) AS is_h,
       CASE WHEN w.completion ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' THEN to_date(w.completion, 'YYYY-MM-DD') END AS comp
FROM   well w
WHERE  w.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract) AND w.producing;
ALTER TABLE _pw ADD COLUMN k0 integer, ADD COLUMN cls text;
UPDATE _pw SET k0 = (extract(year FROM age(date '2026-07-01', date_trunc('month', comp))) * 12
                     + extract(month FROM age(date '2026-07-01', date_trunc('month', comp))))::int
WHERE  comp IS NOT NULL;
UPDATE _pw SET cls = CASE WHEN is_h AND comp >= date '2021-01-01' AND k0 BETWEEN 0 AND 200 THEN 'curve' ELSE 'mature' END;
CREATE INDEX ON _pw (well_id);

DROP TABLE IF EXISTS _pdph;
CREATE TEMP TABLE _pdph AS
SELECT v.tract_id, sum(v.share) AS w,
       sum(v.share * coalesce(h.scale, 1.0) * (SELECT pv FROM _pvrem WHERE name = 'low'  AND k0 = least(200, greatest(1, p.k0)))) AS pv_low,
       sum(v.share * coalesce(h.scale, 1.0) * (SELECT pv FROM _pvrem WHERE name = 'mid'  AND k0 = least(200, greatest(1, p.k0)))) AS pv_mid,
       sum(v.share * coalesce(h.scale, 1.0) * (SELECT pv FROM _pvrem WHERE name = 'high' AND k0 = least(200, greatest(1, p.k0)))) AS pv_high,
       sum(v.share * coalesce(h.scale, 1.0) * (SELECT next12 FROM _pvrem WHERE name = 'mid' AND k0 = least(200, greatest(1, p.k0)))) AS next12_mid
FROM   _pw p JOIN v_well_tract v ON v.well_id = p.well_id LEFT JOIN _hs h ON h.well_id = p.well_id
WHERE  p.cls = 'curve'
GROUP  BY v.tract_id;

DROP TABLE IF EXISTS _vfac;
CREATE TEMP TABLE _vfac AS
SELECT sum(exp(-0.07 * m / 12.0) / power(1.10, (m - 0.5) / 12.0)) / 12.0 AS pv_f,
       sum(exp(-0.07 * m / 12.0)) FILTER (WHERE m <= 12) / 12.0 AS n12_f
FROM   generate_series(1, 180) m;
DROP TABLE IF EXISTS _pdpv;
CREATE TEMP TABLE _pdpv AS
SELECT v.tract_id, count(*) AS wells,
       sum(v.share * (greatest(p.prod_oil_12, 0) + coalesce(p.prod_cond_12, 0))) AS oil,
       sum(v.share * greatest(p.prod_boe_12 - greatest(p.prod_oil_12, 0) - coalesce(p.prod_cond_12, 0), 0) * 6) AS gas
FROM   _pw p JOIN v_well_tract v ON v.well_id = p.well_id
WHERE  p.cls = 'mature'
GROUP  BY v.tract_id;

-- assemble -------------------------------------------------------------------------------------------
INSERT INTO tract_value (tract_id, county_fips, acres, pud_well_equiv, pud_first_prod_m, pdp_horiz_wells, pdp_vert_wells,
                         nbr_scale_mid, nbr_avg_miles, pud_low, pud_mid, pud_high, pdp_low, pdp_mid, pdp_high,
                         total_low, total_mid, total_high, pud_y1_mid, pdp_next12_mid, confidence)
SELECT s.tract_id, s.county_fips, s.acres,
       round(u.weq::numeric, 3), round(u.dl_avg::numeric), round(h.w::numeric, 2), v.wells,
       round(s.s_mid::numeric, 3), round(s.avg_miles::numeric, 1),
       round(0.125 * coalesce(u.pv_low, 0)  / nullif(s.acres, 0)), round(0.125 * coalesce(u.pv_mid, 0)  / nullif(s.acres, 0)), round(0.125 * coalesce(u.pv_high, 0) / nullif(s.acres, 0)),
       round(0.125 * (coalesce(h.pv_low, 0)  + coalesce((v.oil * 55 * 0.954 + v.gas * 2.00 * 0.925) * (SELECT pv_f FROM _vfac), 0)) / nullif(s.acres, 0)),
       round(0.125 * (coalesce(h.pv_mid, 0)  + coalesce((v.oil * 65 * 0.954 + v.gas * 2.50 * 0.925) * (SELECT pv_f FROM _vfac), 0)) / nullif(s.acres, 0)),
       round(0.125 * (coalesce(h.pv_high, 0) + coalesce((v.oil * 75 * 0.954 + v.gas * 3.00 * 0.925) * (SELECT pv_f FROM _vfac), 0)) / nullif(s.acres, 0)),
       0, 0, 0,
       round(0.125 * coalesce(u.y1_mid, 0) / nullif(s.acres, 0)),
       round(0.125 * (coalesce(h.next12_mid, 0) + coalesce((v.oil * 65 * 0.954 + v.gas * 2.50 * 0.925) * (SELECT n12_f FROM _vfac), 0)) / nullif(s.acres, 0)),
       CASE WHEN s.avg_miles <= 5 THEN 'high' WHEN s.avg_miles <= 10 THEN 'medium' ELSE 'low' END
FROM   _tscale s
LEFT   JOIN _pudv u ON u.tract_id = s.tract_id
LEFT   JOIN _pdph h ON h.tract_id = s.tract_id
LEFT   JOIN _pdpv v ON v.tract_id = s.tract_id;
UPDATE tract_value SET total_low = coalesce(pud_low, 0) + coalesce(pdp_low, 0),
                       total_mid = coalesce(pud_mid, 0) + coalesce(pdp_mid, 0),
                       total_high = coalesce(pud_high, 0) + coalesce(pdp_high, 0)
WHERE  county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract);
CREATE INDEX IF NOT EXISTS tract_value_county ON tract_value (county_fips, total_mid DESC);
ANALYZE tract_value;

-- report
\pset footer off
SELECT 'curve' AS what, count(*) months, round(max(oil)) peak_oil_bbl_mo, round(max(gas)) peak_gas_mcf_mo,
       round(sum(oil)) eur_oil_bbl, round(sum(gas)) eur_gas_mcf FROM _curve;
SELECT name, d, round(pv) pv_per_well, round(y1) y1 FROM _pvf WHERE d IN (0, 10, 16) ORDER BY name, d;
SELECT t.abstract_label, round(t.acres) ac, v.pud_well_equiv, v.pud_first_prod_m, v.pdp_horiz_wells, v.pdp_vert_wells, v.nbr_scale_mid, v.nbr_avg_miles,
       v.pud_low, v.pud_mid, v.pud_high, v.pdp_mid, v.total_low, v.total_mid, v.total_high, v.pud_y1_mid, v.pdp_next12_mid, v.confidence
FROM   tract_value v JOIN survey_tract t ON t.id = v.tract_id WHERE t.abstract_label IN ('A-160', 'A-697') AND v.county_fips = '48317';
SELECT count(*) tracts, count(*) FILTER (WHERE total_mid > 0) with_value,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY total_mid) FILTER (WHERE total_mid > 0)) median_mid,
       round(max(total_mid)) max_mid FROM tract_value;
