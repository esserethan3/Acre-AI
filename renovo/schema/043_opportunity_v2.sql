-- 043_opportunity_v2.sql — opportunity score v2, written over tract_opportunity.score.
--
-- Run after 034 (v1 score and its components), 040 (clerk record holders) and 042 (royalty value).
-- Safe to re-run; re-running 034 resets the score, so run this again after it.
--
--   score = (availability 0-30 + value 0-40 + executability 0-12 + well condition 0-15 + confidence adj)
--           x 100/97
--
--   availability   v1 availability points x 30/45 (HBP verdict, lease read, Pugh/depth, held-elsewhere)
--   value          24 x percentile of royalty PV per NMA (mid case, PUD + PDP) in the county
--                + 8  x percentile of the PUD part (permits not yet producing)
--                + 0.4 x v1 open-acreage points (0-8)
--   executability  owner count: CAD owners, else clerk record holders (scored neutral, a lower bound):
--                  <=5:12  <=15:10  <=40:7  <=100:4  >100:1  unknown:6
--   well condition (not for tracts held by horizontals) dormancy 0-5 + non-producing share 0-3
--                + last-exit recency 0-2 + paying-quantities / near-zero 0-5, max 15
--   confidence     -6 HBP and no lease read, -3 terms unknown, -2 other unread;
--                + -1 clerk grantee holders, -2 lessors only, -3 no owners found where CAD has none
--
-- The v1 score stays in score_v1 (availability + open + activity + rock), so the old ranking can be rebuilt.
-- A screen for where to look first, not a valuation. Lease economics: oil $65 / gas $2.50, LOE $2,500
-- per well-month, production taxes 7.5%; data cutoff Jun 2026.

\set ON_ERROR_STOP on
\timing on
SET max_parallel_workers_per_gather = 0;
SET client_min_messages = warning;

ALTER TABLE tract_opportunity
    ADD COLUMN IF NOT EXISTS model text,
    ADD COLUMN IF NOT EXISTS score_v1 integer,
    ADD COLUMN IF NOT EXISTS reasons_v1 text,
    ADD COLUMN IF NOT EXISTS avail_pts numeric,
    ADD COLUMN IF NOT EXISTS value_pts numeric,
    ADD COLUMN IF NOT EXISTS exec_pts integer,
    ADD COLUMN IF NOT EXISTS wellcond_pts integer,
    ADD COLUMN IF NOT EXISTS conf_adj integer,
    ADD COLUMN IF NOT EXISTS owners_eff integer,
    ADD COLUMN IF NOT EXISTS owner_src text,
    ADD COLUMN IF NOT EXISTS dorm_pts integer,
    ADD COLUMN IF NOT EXISTS share_pts integer,
    ADD COLUMN IF NOT EXISTS recency_pts integer,
    ADD COLUMN IF NOT EXISTS pq_pts integer,
    ADD COLUMN IF NOT EXISTS n_wells integer,
    ADD COLUMN IF NOT EXISTS n_prod integer,
    ADD COLUMN IF NOT EXISTS n_plug integer,
    ADD COLUMN IF NOT EXISTS n_si integer,
    ADD COLUMN IF NOT EXISTS months_since integer,
    ADD COLUMN IF NOT EXISTS cess_days integer,
    ADD COLUMN IF NOT EXISTS has_si_clause boolean,
    ADD COLUMN IF NOT EXISTS lease_ratio numeric;

CREATE TEMP TABLE _wl AS
SELECT w.tract_id, w.id wid, w.horizontal,
       split_part(l, '-', 1) dist, split_part(l, '-', 2) og, split_part(l, '-', 3) lno
FROM well w, regexp_split_to_table(coalesce(w.prod_leases,''), '[,; ]+') l
WHERE w.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract) AND w.producing AND l ~ '^[0-9]{2}-[A-Z]-[0-9]+$';
CREATE TEMP TABLE _lease AS
SELECT p.district dist, p.oil_gas og, p.lease_no lno,
       (coalesce(p.oil_12,0)*65 + coalesce(p.cond_12,0)*65 +
        CASE WHEN p.oil_gas='G' THEN coalesce(p.gas_12,0) ELSE coalesce(p.csgd_12,0) END * 2.5) * 0.925 AS net_rev,
       (SELECT count(*) FROM _wl x WHERE x.dist=p.district AND x.og=p.oil_gas AND x.lno=p.lease_no) nwells
FROM pdq_lease p
WHERE EXISTS (SELECT 1 FROM _wl x WHERE x.dist=p.district AND x.og=p.oil_gas AND x.lno=p.lease_no);
CREATE TEMP TABLE _pq AS
SELECT t.tract_id,
       min(l.net_rev / NULLIF(greatest(l.nwells,1) * 2500 * 12, 0)) AS min_ratio,
       bool_or(t.horizontal) AS has_horiz,
       min(l.net_rev) AS min_lease_rev,
       min(l.nwells) AS lease_wells
FROM _wl t JOIN _lease l ON l.dist=t.dist AND l.og=t.og AND l.lno=t.lno
GROUP BY t.tract_id;

CREATE TEMP TABLE _wx AS
SELECT w.tract_id, hw.status, hw.last_prod, hw.boe_12,
       CASE WHEN hw.shutin_since ~ '^[0-9]{6}$' AND hw.shutin_since <> '000000' THEN to_date(hw.shutin_since,'YYYYMM') END shutin_d,
       CASE WHEN w.plug_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' THEN w.plug_date::date END plug_d
FROM hbp_well hw JOIN well w ON w.id=hw.well_id
WHERE hw.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract) AND w.tract_id IS NOT NULL;
CREATE TEMP TABLE _wc AS
SELECT tract_id,
  count(*) n_wells,
  count(*) FILTER (WHERE status='producing') n_prod,
  count(*) FILTER (WHERE status<>'producing') n_nonprod,
  count(*) FILTER (WHERE status='plugged') n_plug,
  count(*) FILTER (WHERE status='shut_in') n_si,
  count(*) FILTER (WHERE status IN ('stopped_recent','stopped_older')) n_stop,
  max(last_prod) last_prod,
  greatest(max(plug_d) FILTER (WHERE status='plugged'), max(shutin_d) FILTER (WHERE status='shut_in'),
           max(last_prod) FILTER (WHERE status IN ('stopped_recent','stopped_older'))) last_exit,
  sum(boe_12) FILTER (WHERE status='producing') prod_boe12
FROM _wx GROUP BY 1;
CREATE TEMP TABLE _cess AS
SELECT tract_id, min(cessation_days) FILTER (WHERE NOT coalesce(is_top_lease,false) AND cessation_days IS NOT NULL) cess_days,
       coalesce(bool_or(NOT coalesce(is_top_lease,false) AND coalesce(shut_in_clause::text,'') IN ('t','true','TRUE','yes','Yes','Y')), false) has_si
FROM hbp_lease_read GROUP BY 1;
CREATE TEMP TABLE _wcx AS
SELECT c.tract_id, c.n_wells, c.n_prod, c.n_plug, c.n_si, c.n_stop, c.last_prod, c.last_exit, ce.cess_days, ce.has_si,
       CASE WHEN c.last_prod IS NULL THEN NULL ELSE (extract(year from age(date '2026-07-01', c.last_prod))*12 + extract(month from age(date '2026-07-01', c.last_prod)))::int END months_since,
       round((c.prod_boe12 / 365.0 / nullif(c.n_prod,0))::numeric, 2) bpd_per_well,
       q.min_ratio,
       -- dormancy 0-5: only when nothing on the tract is producing
       least(CASE WHEN c.n_prod > 0 OR c.n_wells = 0 THEN 0
            WHEN c.last_prod IS NULL THEN CASE WHEN ce.cess_days IS NOT NULL THEN 5 ELSE 4 END
            WHEN extract(year from age(date '2026-07-01', c.last_prod))*12 + extract(month from age(date '2026-07-01', c.last_prod)) >= coalesce(ce.cess_days,90)/30.0
                 THEN CASE WHEN ce.cess_days IS NOT NULL THEN 5 ELSE 4 END
            WHEN extract(year from age(date '2026-07-01', c.last_prod))*12 + extract(month from age(date '2026-07-01', c.last_prod)) >= coalesce(ce.cess_days,90)/60.0 THEN 2
            ELSE 0 END, CASE WHEN ce.has_si THEN 3 ELSE 5 END) dorm_pts,
       -- share of the tract's wells that are not producing 0-3
       CASE WHEN c.n_wells = 0 THEN 0
            WHEN c.n_nonprod::numeric / c.n_wells >= 0.9 THEN 3
            WHEN c.n_nonprod::numeric / c.n_wells >= 0.75 THEN 2
            WHEN c.n_nonprod::numeric / c.n_wells >= 0.5 THEN 1 ELSE 0 END share_pts,
       -- how recently the last producer was plugged / shut in / stopped 0-2
       CASE WHEN c.n_prod > 0 OR c.last_exit IS NULL THEN 0
            WHEN c.last_exit >= date '2026-10-22' - interval '24 months' THEN 2
            WHEN c.last_exit >= date '2026-10-22' - interval '60 months' THEN 1 ELSE 0 END recency_pts,
       -- paying-quantities ratio, extended to near-zero producers 0-5
       CASE WHEN c.n_prod = 0 THEN 0
            WHEN q.min_ratio < 0.5 OR c.prod_boe12/365.0/c.n_prod < 0.5 THEN 5
            WHEN q.min_ratio < 1   OR c.prod_boe12/365.0/c.n_prod < 1   THEN 4
            WHEN q.min_ratio < 1.5 THEN 2
            WHEN q.min_ratio < 2.5 THEN 1 ELSE 0 END pq_pts
FROM _wc c LEFT JOIN _cess ce ON ce.tract_id=c.tract_id LEFT JOIN _pq q ON q.tract_id=c.tract_id;

-- value percentiles within the county -------------------------------------------------------------
CREATE TEMP TABLE _vp AS
SELECT tract_id,
       percent_rank() OVER (PARTITION BY county_fips ORDER BY coalesce(total_mid, 0)) AS pr_tot,
       percent_rank() OVER (PARTITION BY county_fips ORDER BY coalesce(pud_mid, 0))   AS pr_pud
FROM   tract_value;

CREATE TEMP TABLE _s AS
SELECT o.tract_id, h.status, h.hold_strength, h.lease_read, o.hbp_band,
       coalesce(nullif(t.owners, 0),
                (SELECT count(DISTINCT c.name_norm) FROM tract_holder_clerk c
                 WHERE c.tract_id = t.id AND c.basis IN ('grantee_net', 'lessor_only', 'lessor_read')), 0) AS owners_eff,
       CASE WHEN coalesce(t.owners, 0) > 0 THEN 'cad'
            WHEN EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id = t.id) THEN 'clerk' ELSE 'none' END AS owner_src,
       round((o.availability * 30.0 / 45)::numeric, 1) AS avail_pts,
       round((24 * coalesce(p.pr_tot, 0) + 8 * coalesce(p.pr_pud, 0) + o.open_pts * 0.4)::numeric, 1) AS value_pts,
       CASE WHEN coalesce(h.hold_strength, '') = 'HORIZONTAL' OR coalesce(q.has_horiz, false) THEN 0
            ELSE least(15, coalesce(x.dorm_pts, 0) + coalesce(x.share_pts, 0) + coalesce(x.recency_pts, 0) + coalesce(x.pq_pts, 0)) END AS wc_pts,
       x.dorm_pts, x.share_pts, x.recency_pts, x.pq_pts, x.n_wells, x.n_prod, x.n_plug, x.n_si, x.months_since, x.cess_days, x.has_si, q.min_ratio,
       (CASE WHEN h.lease_read IS NULL AND h.status = 'HBP' THEN -6
             WHEN h.lease_read = 'TERMS_UNKNOWN' THEN -3
             WHEN h.lease_read IS NULL THEN -2 ELSE 0 END
        + CASE WHEN coalesce(t.owners, 0) > 0 THEN 0
               WHEN EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id = t.id AND c.basis = 'grantee_net') THEN -1
               WHEN EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id = t.id) THEN -2 ELSE -3 END) AS conf_adj
FROM   tract_opportunity o
JOIN   survey_tract t ON t.id = o.tract_id
JOIN   hbp_tract h ON h.tract_id = o.tract_id
LEFT   JOIN _vp p ON p.tract_id = o.tract_id
LEFT   JOIN _pq q ON q.tract_id = o.tract_id
LEFT   JOIN _wcx x ON x.tract_id = o.tract_id
WHERE  o.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract);
UPDATE _s SET owners_eff = coalesce(owners_eff, 0);

UPDATE tract_opportunity o SET score_v1 = o.availability + o.open_pts + o.activity_pts + coalesce(o.rock_pts, 0)
WHERE  o.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract);
UPDATE tract_opportunity o SET reasons_v1 = o.reasons
WHERE  o.reasons_v1 IS NULL AND o.model IS DISTINCT FROM 'v2';

UPDATE tract_opportunity o SET
    model = 'v2',
    avail_pts = s.avail_pts, value_pts = s.value_pts,
    exec_pts = CASE WHEN s.owner_src <> 'cad' THEN 6 WHEN s.owners_eff <= 5 THEN 12 WHEN s.owners_eff <= 15 THEN 10
                    WHEN s.owners_eff <= 40 THEN 7 WHEN s.owners_eff <= 100 THEN 4 ELSE 1 END,
    wellcond_pts = s.wc_pts, conf_adj = s.conf_adj, owners_eff = s.owners_eff, owner_src = s.owner_src,
    dorm_pts = s.dorm_pts, share_pts = s.share_pts, recency_pts = s.recency_pts, pq_pts = s.pq_pts,
    n_wells = s.n_wells, n_prod = s.n_prod, n_plug = s.n_plug, n_si = s.n_si, months_since = s.months_since,
    cess_days = s.cess_days, has_si_clause = s.has_si, lease_ratio = round(s.min_ratio::numeric, 2)
FROM   _s s WHERE s.tract_id = o.tract_id;

UPDATE tract_opportunity o SET score = greatest(0, round((o.avail_pts + o.value_pts + o.exec_pts + o.wellcond_pts + o.conf_adj) * 100.0 / 97))::int
WHERE  o.model = 'v2' AND o.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract);

-- reasons, in plain words ---------------------------------------------------------------------------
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
    CASE WHEN v.total_mid >= 1000 THEN 'royalty worth about $' || to_char(round(v.total_mid, -2), 'FM999,999') || ' per net mineral acre (mid case)' END,
    CASE WHEN v.pud_well_equiv >= 0.5 THEN round(v.pud_well_equiv, 1) || ' well-equivalents permitted, not yet producing' END,
    CASE WHEN o.dorm_pts >= 4 THEN 'nothing producing for ' || coalesce(o.months_since::text || ' months', 'over 3 years')
                                   || CASE WHEN o.cess_days IS NOT NULL THEN ' against a ' || o.cess_days || '-day cessation clause' ELSE '' END END,
    CASE WHEN o.share_pts >= 2 AND o.n_wells >= 3 THEN o.n_plug || ' of ' || o.n_wells || ' wells plugged, ' || o.n_si || ' shut in' END,
    CASE WHEN o.pq_pts >= 4 THEN 'lease revenue near or below operating cost' END,
    CASE WHEN o.owner_src = 'clerk' THEN 'owners from clerk records only' WHEN o.owner_src = 'none' THEN 'no owners found yet' END)
FROM   hbp_tract h LEFT JOIN tract_value v ON v.tract_id = h.tract_id
WHERE  h.tract_id = o.tract_id AND o.model = 'v2';

CREATE INDEX IF NOT EXISTS tract_opportunity_score ON tract_opportunity (county_fips, score DESC);
ANALYZE tract_opportunity;

-- report
\pset footer off
SELECT width_bucket(score, 0, 70, 7) AS band, min(score), max(score), count(*) AS tracts FROM tract_opportunity WHERE model = 'v2' GROUP BY 1 ORDER BY 1;
SELECT percentile_cont(ARRAY[0.5, 0.75, 0.9, 0.99]) WITHIN GROUP (ORDER BY score) AS score_quantiles FROM tract_opportunity WHERE model = 'v2';
SELECT t.abstract_label, round(t.acres) ac, o.score, o.score_v1, o.avail_pts, o.value_pts, o.exec_pts, o.wellcond_pts, o.conf_adj, round(v.total_mid) pv_mid, o.reasons
FROM   tract_opportunity o JOIN survey_tract t ON t.id = o.tract_id LEFT JOIN tract_value v ON v.tract_id = o.tract_id
WHERE  o.model = 'v2' ORDER BY o.score DESC, t.acres DESC LIMIT 20;
