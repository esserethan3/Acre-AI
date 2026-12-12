-- 069_legal_lead.sql — legal review leads (Nov 2026).
--
-- Where the public record shows a lease, a unit or an ownership that does not match how the land is being
-- treated. Each row is a LEAD FOR ATTORNEY REVIEW built from the county records, RRC production and the
-- lease reader: what the record shows, the instruments behind it, the key dates in order, what is at
-- stake, and what counsel would need to confirm. Never a title opinion or a legal conclusion.
--
-- Detectors (SQL, this file):
--   PRODUCING_NO_LIVE_LEASE   the tract produces, but every lease read on it has ended (terminated, released or
--                             Pugh-released), with no lease in term and nothing holding it from elsewhere
--   PUGH_ACREAGE_PRODUCED     a Pugh / retained-acreage lease is "held" here only because a well was drilled on this
--                             tract AFTER the term (and any continuous-development allowance) ran out
--   TERMINATED_UNRELEASED     a lease the record reads as ended, with no release of record, that is still being
--                             assigned, ratified, amended or pooled after it ended (or ended recently: a cloud on title)
--   COTENANT_PRODUCED         record mineral owners with no lease, ratification or royalty of record on a producing tract
--   POOLED_NO_CLAUSE          a live lease the reader found no pooling authority in, on a tract later covered by a
--                             pooling designation, with no ratification or amendment from the lessors of record
--   ROYALTY_REVIEW            a live lease on a producing tract whose royalty clause reads cost-free / no deductions
--   LESSOR_NOT_OWNER          a 1993+ lease signed by someone the record says could not lease then: had deeded out, had died,
--                             signed as a fiduciary with no authority of record, or acquired only after signing
-- Detector (Python, pipeline/legal_depth.py, kept when this file re-runs):
--   DEPTH_PRODUCED            a well completed after a depth clause took effect, producing below the line set by the
--                             wells that existed when it took effect
--
-- Explained leads: a "no live lease" or "ended, unreleased" lead on a tract where the owners later ratified a lease, or where
-- the county appraisal roll carries owners on a producing operator's lease, keeps its place but drops to low confidence and
-- 35% of its score, with those records in explained_by (Nov 2026; Martin A-819 was the case that showed the gap).
-- Refinements (legal_lead_refine, run by every rescore): the Texas case law applied to each lead, with the
-- limitations window, net value at stake, bad-faith signals, adverse possession, and confidence caps. See refine section.
-- Score = 45% confidence + 35% stake (net value inside the limitations window, percentile within the lead type) +
-- 20% recency of the key date (newer first).
-- Runs after 062 (lease evidence), 061 (royalty) and 046 (availability). A few seconds per county.
\set ON_ERROR_STOP on
SET max_parallel_workers_per_gather = 0;
SET client_min_messages = warning;

CREATE TABLE IF NOT EXISTS legal_lead (
    lead_id         bigserial PRIMARY KEY,
    county_fips     text,
    tract_id        bigint,
    abstract_label  text,
    tract_acres     numeric,
    lead_type       text NOT NULL,
    headline        text,
    summary         text,
    instrument_id   bigint,          -- the lease (or deed) the lead turns on
    cite            text,
    lessee          text,
    lessors         text,
    lease_date      date,
    key_date        date,            -- the date the issue turns on (lease ended, clause took effect ...)
    key_date_label  text,
    operators       text,
    wells           jsonb,           -- producing wells on the tract (or the wells in question), with shares
    boe_12          numeric,         -- 12-month BOE attributed to the tract
    royalty         numeric,         -- lease royalty read, where known
    stake_boe_12    numeric,         -- 12-month BOE from the part in question
    confidence      text,            -- high / medium / low / info
    evidence        jsonb,           -- [{kind, label, cite, instrument_id, date}]
    timeline        jsonb,           -- [{d, what, cite, instrument_id}] in date order
    caveats         text[],
    questions       text[],          -- what counsel would need to confirm
    score           int,
    built_at        timestamptz DEFAULT now()
);
-- case-law refinements (Nov 2026): filled by legal_lead_refine(), recomputed on every rescore
ALTER TABLE legal_lead
    ADD COLUMN IF NOT EXISTS confidence_base     text,     -- the detector's own confidence, before the law notes adjust it
    ADD COLUMN IF NOT EXISTS claim_kind          text,     -- trespass / royalty / accounting / title
    ADD COLUMN IF NOT EXISTS prod_start          date,     -- earliest completion among the producing wells in question
    ADD COLUMN IF NOT EXISTS at_issue_since      date,     -- when production from the part in question became an issue
    ADD COLUMN IF NOT EXISTS years_at_issue      numeric,
    ADD COLUMN IF NOT EXISTS lim_years           int,      -- limitations period that governs the money claim
    ADD COLUMN IF NOT EXISTS lim_window_from     date,     -- production before this date is likely out of reach
    ADD COLUMN IF NOT EXISTS lim_note            text,
    ADD COLUMN IF NOT EXISTS stake_lookback_boe  numeric,  -- BOE from the part in question inside the limitations window
    ADD COLUMN IF NOT EXISTS stake_gross_usd     numeric,  -- value of that production (or the royalty / deductions on it)
    ADD COLUMN IF NOT EXISTS stake_net_usd       numeric,  -- after the producer's reasonable costs (good-faith measure)
    ADD COLUMN IF NOT EXISTS stake_badfaith_usd  numeric,  -- no cost credit (bad-faith measure), trespass leads only
    ADD COLUMN IF NOT EXISTS aging_usd_month     numeric,  -- net value that ages out of the window each month
    ADD COLUMN IF NOT EXISTS bad_faith_signals   text[],
    ADD COLUMN IF NOT EXISTS ap_years            numeric,  -- years of production under the ended lease (adverse possession)
    ADD COLUMN IF NOT EXISTS ap_warning          text,
    ADD COLUMN IF NOT EXISTS lease_wording       jsonb,    -- capable-of / shut-in / operations / retained-acreage basis
    ADD COLUMN IF NOT EXISTS law_notes           text[],   -- how the Texas cases bear on this lead
    ADD COLUMN IF NOT EXISTS explained_by        jsonb;    -- records that likely answer the lead (ratification, appraisal roll); see legal_lead_refine
-- the price and cost assumptions behind the dollar figures: change a value, then SELECT legal_lead_rescore();
CREATE TABLE IF NOT EXISTS legal_assumption (key text PRIMARY KEY, val numeric NOT NULL, note text);
INSERT INTO legal_assumption VALUES
 ('price_boe', 55, 'Blended realized price per BOE at the wellhead (oil, gas and NGL), USD'),
 ('cost_share', 0.40, 'Reasonable drilling and operating cost as a share of production value (the good-faith cost credit)'),
 ('deduct_share', 0.15, 'Post-production deductions as a share of royalty value, for royalty wording leads'),
 ('default_royalty', 0.1875, 'Royalty assumed where the lease royalty was not read'),
 ('ap_warn_years', 7, 'Years of production under an ended lease before the adverse possession warning shows')
ON CONFLICT (key) DO NOTHING;
CREATE INDEX IF NOT EXISTS hbp_lease_read_inst_idx ON hbp_lease_read (instrument_id);
CREATE INDEX IF NOT EXISTS legal_lead_cty_idx ON legal_lead (county_fips, lead_type, score DESC);
CREATE INDEX IF NOT EXISTS legal_lead_tract_idx ON legal_lead (tract_id);
-- the SQL detectors are rebuilt here; DEPTH_PRODUCED rows belong to pipeline/legal_depth.py
DELETE FROM legal_lead WHERE lead_type <> 'DEPTH_PRODUCED';

-- ------------------------------------------------------------------ helpers
CREATE OR REPLACE FUNCTION legal_cite(iid bigint) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT coalesce(i.series || ' ' || i.volume || '/' || i.page, i.series || ' ' || i.inst_number, 'instrument ' || i.id)
  FROM instrument i WHERE i.id = iid $$;
-- one timeline event / one piece of evidence; null when there is nothing to show
CREATE OR REPLACE FUNCTION legal_ev(d date, what text, cite text DEFAULT NULL, iid bigint DEFAULT NULL) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN d IS NULL OR what IS NULL THEN NULL
              ELSE jsonb_build_object('d', d, 'what', what, 'cite', cite, 'instrument_id', iid) END $$;
CREATE OR REPLACE FUNCTION legal_doc(kind text, label text, cite text DEFAULT NULL, iid bigint DEFAULT NULL, d date DEFAULT NULL) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN label IS NULL THEN NULL
              ELSE jsonb_build_object('kind', kind, 'label', label, 'cite', cite, 'instrument_id', iid, 'date', d) END $$;
CREATE OR REPLACE FUNCTION legal_list(VARIADIC ev jsonb[]) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
  SELECT coalesce(jsonb_agg(e), '[]'::jsonb) FROM unnest(ev) e WHERE e IS NOT NULL $$;
CREATE OR REPLACE FUNCTION legal_tl(VARIADIC ev jsonb[]) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
  SELECT coalesce(jsonb_agg(e ORDER BY e->>'d'), '[]'::jsonb) FROM unnest(ev) e WHERE e IS NOT NULL $$;
-- producing (or recently producing) wells on a tract, largest share of production first
CREATE OR REPLACE FUNCTION legal_tract_wells(tid bigint) RETURNS jsonb LANGUAGE sql STABLE AS $$
  SELECT coalesce(jsonb_agg(x ORDER BY (x->>'boe_12_tract')::numeric DESC NULLS LAST), '[]'::jsonb) FROM (
    SELECT jsonb_build_object('well_id', w.id, 'api', '42-' || left(w.api8, 3) || '-' || substr(w.api8, 4), 'operator', w.operator,
             'lease_name', w.lease_name, 'well_number', w.well_number, 'horizontal', (w.horizontal OR coalesce(h.has_lateral, false)),
             'completed', left(w.completion, 10), 'status', h.status, 'last_prod', h.last_prod,
             'share', round(vt.share::numeric, 3), 'boe_12_tract', round(coalesce(h.boe_12, 0) * vt.share)) AS x
    FROM v_well_tract vt JOIN well w ON w.id = vt.well_id LEFT JOIN hbp_well h ON h.well_id = w.id
    WHERE vt.tract_id = tid AND (vt.share >= 0.02 OR vt.how = 'surface') AND h.status IN ('producing', 'shut_in', 'stopped_recent')
    ORDER BY coalesce(h.boe_12, 0) * vt.share DESC LIMIT 25) s $$;

-- ------------------------------------------------------------------ working sets
-- every lease or memorandum read, per tract, with the date and the way it ended (from 030b / 062)
DROP TABLE IF EXISTS _lr;
CREATE TEMP TABLE _lr AS
SELECT r.rid, r.tract_id, st.county_fips, st.abstract_label, st.acres, r.instrument_id, r.cite AS pcite,
       coalesce(legal_cite(r.instrument_id), r.cite, 'instrument ' || r.instrument_id) AS cite,
       r.doc_kind, r.lease_date, r.lessors, r.lessee, r.term_end, r.term_end_max, r.verdict, r.verdict_basis,
       r.evidence_instrument_id, r.pugh_clause, r.retained_acreage, r.depth_clause, r.shut_in_clause, r.cessation_days,
       r.last_prod, r.is_top_lease, coalesce(i.series, '') AS series, i.volume, i.page,
       CASE
         WHEN r.verdict = 'RELEASED' THEN (SELECT x.recorded_date FROM instrument x WHERE x.id = r.evidence_instrument_id)
         WHEN r.verdict_basis LIKE 'the same lessor leased again%' THEN (SELECT coalesce(x.instrument_date, x.recorded_date) FROM instrument x WHERE x.id = r.evidence_instrument_id)
         WHEN r.verdict_basis LIKE 'no well on its lands by ten years%' THEN (r.lease_date + interval '10 years')::date
         WHEN r.verdict_basis LIKE 'no well on its lands%' THEN coalesce(r.term_end_max, r.term_end)
         WHEN r.verdict = 'PUGH_RELEASED' THEN coalesce(r.term_end_max, r.term_end)
         WHEN r.verdict = 'LIKELY_TERMINATED' AND r.last_prod IS NOT NULL
              THEN (r.last_prod + make_interval(days => coalesce(r.cessation_days, 90)::int))::date
         WHEN r.verdict = 'LIKELY_TERMINATED' THEN coalesce(r.term_end_max, r.term_end)
       END AS ended,
       CASE
         WHEN r.verdict = 'RELEASED' THEN 'released of record'
         WHEN r.verdict_basis LIKE 'the same lessor leased again%' THEN 'the lessor leased again'
         WHEN r.verdict_basis LIKE 'no well on its lands%' THEN 'no well by the end of the term'
         WHEN r.verdict = 'PUGH_RELEASED' THEN 'Pugh clause at the end of the term'
         WHEN r.verdict = 'LIKELY_TERMINATED' AND r.last_prod IS NOT NULL THEN 'production stopped past the cessation period'
         WHEN r.verdict = 'LIKELY_TERMINATED' THEN 'term ended without production'
       END AS ended_how
FROM hbp_lease_read r
JOIN survey_tract st ON st.id = r.tract_id
LEFT JOIN instrument i ON i.id = r.instrument_id
WHERE r.doc_kind IN ('lease', 'memorandum');
CREATE INDEX ON _lr (tract_id);
CREATE INDEX ON _lr (rid);
ANALYZE _lr;

-- every lease or memorandum of record on a tract, read or not
DROP TABLE IF EXISTS _li;
CREATE TEMP TABLE _li AS
SELECT DISTINCT il.tract_id, i.id AS instrument_id, coalesce(i.instrument_date, i.recorded_date) AS d, i.recorded_date,
       coalesce(i.series || ' ' || i.volume || '/' || i.page, i.series || ' ' || i.inst_number, 'instrument ' || i.id) AS cite
FROM instrument i JOIN instrument_legal il ON il.instrument_id = i.id AND il.tract_id IS NOT NULL
JOIN hbp_tract h ON h.tract_id = il.tract_id
WHERE i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE');
CREATE INDEX ON _li (tract_id);
ANALYZE _li;

-- wells on each tract (lateral shares), with completion dates and 12-month production on the tract
DROP TABLE IF EXISTS _tw;
CREATE TEMP TABLE _tw AS
SELECT vt.tract_id, w.id AS well_id, w.api8, w.operator, h.status, coalesce(h.boe_12, 0) * vt.share AS boe_tract,
       CASE WHEN w.completion ~ '^\d{4}-\d{2}-\d{2}' THEN to_date(left(w.completion, 10), 'YYYY-MM-DD') END AS comp
FROM v_well_tract vt
JOIN hbp_tract ht ON ht.tract_id = vt.tract_id
JOIN well w ON w.id = vt.well_id
LEFT JOIN hbp_well h ON h.well_id = w.id
WHERE vt.share >= 0.02 OR vt.how = 'surface';
CREATE INDEX ON _tw (tract_id);
ANALYZE _tw;

-- ================================================================== 1. PRODUCING_NO_LIVE_LEASE
WITH t AS (
    SELECT h.tract_id, st.county_fips, st.abstract_label, st.acres, h.status, h.boe_12, h.operators, h.leases_read, h.unit_via,
           coalesce(a.mineral_class, 'PRIVATE') AS mineral_class
    FROM hbp_tract h
    JOIN survey_tract st ON st.id = h.tract_id
    LEFT JOIN tract_availability a ON a.tract_id = h.tract_id
    WHERE h.status IN ('HBP', 'HBP_UNIT')
      AND h.lease_read IN ('LIKELY_OPEN', 'LIKELY_OPEN_TOP_LEASED')
      AND coalesce(h.leases_read, 0) > 0
      AND coalesce(h.boe_12, 0) > 0
      -- state and University Lands leases are made at the GLO / UT Lands, not in the county records
      AND coalesce(a.mineral_class, 'PRIVATE') IN ('PRIVATE', 'STATE_FREE_ROYALTY')
      AND NOT coalesce(a.state_lease_active, false)),
last AS (
    SELECT DISTINCT ON (l.tract_id) l.*
    FROM _lr l JOIN t ON t.tract_id = l.tract_id
    WHERE l.verdict IN ('LIKELY_TERMINATED', 'RELEASED', 'PUGH_RELEASED')
    ORDER BY l.tract_id, l.ended DESC NULLS LAST, l.lease_date DESC NULLS LAST),
unread AS (   -- leases of record on the tract, dated after the last lease read, that have not been read
    SELECT li.tract_id, count(*) AS n, string_agg(li.cite, ', ' ORDER BY li.d DESC) AS cites
    FROM _li li JOIN last ON last.tract_id = li.tract_id
    WHERE li.d > coalesce(last.lease_date, DATE '1900-01-01')
      AND NOT EXISTS (SELECT 1 FROM hbp_lease_read r WHERE r.instrument_id = li.instrument_id AND r.tract_id = li.tract_id)
    GROUP BY 1),
fw AS (
    SELECT tw.tract_id, min(tw.comp) FILTER (WHERE tw.status = 'producing') AS first_comp
    FROM _tw tw JOIN t ON t.tract_id = tw.tract_id GROUP BY 1)
INSERT INTO legal_lead (county_fips, tract_id, abstract_label, tract_acres, lead_type, headline, summary,
                        instrument_id, cite, lessee, lessors, lease_date, key_date, key_date_label,
                        operators, wells, boe_12, royalty, stake_boe_12, confidence, evidence, timeline, caveats, questions)
SELECT t.county_fips, t.tract_id, t.abstract_label, t.acres, 'PRODUCING_NO_LIVE_LEASE',
       'Producing, but every lease read on the tract has ended',
       t.leases_read || ' lease(s) read on this tract, and all have ended. The latest, ' || last.cite || ' to '
         || coalesce(last.lessee, 'a lessee not read') || coalesce(' dated ' || to_char(last.lease_date, 'DD Mon YYYY'), '')
         || ', ended about ' || coalesce(to_char(last.ended, 'Mon YYYY'), '(date not known)') || ' (' || last.ended_how || '). '
         || 'Wells produce here today' || coalesce(' (' || t.operators || ')', '') || ': about '
         || to_char(round(t.boe_12), 'FM999,999,999') || ' BOE in the last 12 months.',
       last.instrument_id, last.cite, last.lessee, last.lessors, last.lease_date, last.ended,
       'last lease read ended (' || last.ended_how || ')',
       t.operators, legal_tract_wells(t.tract_id), t.boe_12, tr.roy_latest, t.boe_12,
       CASE WHEN u.n > 0 THEN 'low'
            WHEN t.status = 'HBP_UNIT' OR last.lease_date < DATE '1993-01-01' OR last.ended IS NULL THEN 'medium'
            ELSE 'high' END,
       legal_list(
         legal_doc('lease', 'Latest lease read: ' || coalesce(last.lessee, 'lessee not read') || coalesce(' from ' || left(last.lessors, 80), ''),
                   last.cite, last.instrument_id, last.lease_date),
         legal_doc(CASE WHEN last.verdict = 'RELEASED' THEN 'release' ELSE 'finding' END,
                   'How it ended: ' || coalesce(last.verdict_basis, last.ended_how),
                   legal_cite(last.evidence_instrument_id), last.evidence_instrument_id, last.ended),
         legal_doc('production', 'Producing now: ' || coalesce(t.operators, 'operator not named') || ', '
                   || to_char(round(t.boe_12), 'FM999,999,999') || ' BOE in 12 months on this tract'),
         CASE WHEN t.status = 'HBP_UNIT' THEN legal_doc('unit', 'Pooling designation of record ties this tract to producing tract(s) ' || coalesce(t.unit_via, '')) END,
         CASE WHEN u.n > 0 THEN legal_doc('unread', u.n || ' later lease(s) of record not yet read: ' || u.cites) END),
       legal_tl(
         legal_ev(last.lease_date, 'Lease to ' || coalesce(last.lessee, '?'), last.cite, last.instrument_id),
         legal_ev(last.ended, 'Lease ended: ' || last.ended_how, legal_cite(last.evidence_instrument_id), last.evidence_instrument_id),
         legal_ev(fw.first_comp, 'Earliest well now producing here completed')),
       array_remove(ARRAY[
         CASE WHEN u.n > 0 THEN 'Later leases of record on this tract have not been read yet (' || u.cites || '); one of them may cover it. Read them first.' END,
         CASE WHEN t.status = 'HBP_UNIT' THEN 'The tract is in a pooled unit of record. A unit holds a lease only if that lease allowed pooling and the unit was validly formed.' END,
         CASE WHEN last.lease_date < DATE '1993-01-01' THEN 'The last lease read is pre-1993; older leases are read only where a pass targeted them, so a lease may exist that has not been read.' END,
         'Leases are found through the county index and its land descriptions; a lease described only by metes and bounds or another survey may not be linked to this tract.'], NULL),
       ARRAY['Is there a lease, ratification or unit designation not yet read (or not indexed to this tract) that covers it?',
             'Under which lease does the operator report this production, and who is paid royalty on it (division order)?',
             'If no lease covers it, how is the operator accounting to the mineral owners?']
FROM t
JOIN last ON last.tract_id = t.tract_id
LEFT JOIN unread u ON u.tract_id = t.tract_id
LEFT JOIN fw ON fw.tract_id = t.tract_id
LEFT JOIN tract_lease_royalty tr ON tr.tract_id = t.tract_id;

-- ================================================================== 2. PUGH_ACREAGE_PRODUCED
WITH c AS (
    SELECT l.*, lr.cd_clause, lr.cd_days, lt.pugh_terms, lt.retained_terms, lr.roy_main,
           coalesce(l.term_end_max, l.term_end) AS te,
           (coalesce(l.term_end_max, l.term_end)
             + make_interval(days => 180 + CASE WHEN coalesce(lr.cd_clause, false) THEN coalesce(lr.cd_days, 180) ELSE 0 END))::date AS allow_until
    FROM _lr l
    LEFT JOIN lease_rule lr ON lr.instrument_id = l.instrument_id
    LEFT JOIN lease_terms lt ON lt.instrument_id = l.instrument_id
    WHERE l.verdict = 'HELD_PUGH'
      AND (coalesce(l.pugh_clause, false) OR coalesce(l.retained_acreage, false))
      AND coalesce(l.term_end_max, l.term_end) < current_date - interval '180 days'),
w AS (
    SELECT c.rid, min(tw.comp) AS first_comp, count(*) FILTER (WHERE tw.comp IS NULL) AS undated,
           sum(tw.boe_tract) FILTER (WHERE tw.status = 'producing') AS boe,
           string_agg(DISTINCT tw.operator, ', ') FILTER (WHERE tw.status = 'producing') AS ops
    FROM c JOIN _tw tw ON tw.tract_id = c.tract_id GROUP BY c.rid),
newer AS (
    SELECT c.rid, count(*) AS n, string_agg(li.cite, ', ' ORDER BY li.d) AS cites
    FROM c JOIN _li li ON li.tract_id = c.tract_id AND li.d > c.te AND li.instrument_id IS DISTINCT FROM c.instrument_id
    GROUP BY 1),
pool AS (
    SELECT c.rid, min(i.recorded_date) AS first_pool, (array_agg(i.id ORDER BY i.recorded_date))[1] AS pool_id
    FROM c JOIN instrument_legal il ON il.tract_id = c.tract_id
    JOIN instrument i ON i.id = il.instrument_id AND i.inst_type = 'POOLING_DESIGNATION' AND i.recorded_date <= c.allow_until
    GROUP BY 1),
h AS (SELECT tract_id, boe_12, operators FROM hbp_tract)
INSERT INTO legal_lead (county_fips, tract_id, abstract_label, tract_acres, lead_type, headline, summary,
                        instrument_id, cite, lessee, lessors, lease_date, key_date, key_date_label,
                        operators, wells, boe_12, royalty, stake_boe_12, confidence, evidence, timeline, caveats, questions)
SELECT c.county_fips, c.tract_id, c.abstract_label, c.acres, 'PUGH_ACREAGE_PRODUCED',
       'Produced after a ' || CASE WHEN coalesce(c.pugh_clause, false) THEN 'Pugh' ELSE 'retained-acreage' END || ' clause would have released this tract',
       'Lease ' || c.cite || ' to ' || coalesce(c.lessee, 'a lessee not read') || ' has a '
         || CASE WHEN coalesce(c.pugh_clause, false) THEN 'Pugh' ELSE 'retained-acreage' END || ' clause. Its term ended '
         || to_char(c.te, 'Mon YYYY') || CASE WHEN coalesce(c.cd_clause, false) THEN ' (continuous-development allowance counted)' ELSE '' END
         || ', and the first well on this tract was completed ' || to_char(w.first_comp, 'Mon YYYY')
         || '. The lease is read as held here only because the tract produces today' || coalesce(' (' || w.ops || ')', '') || '.',
       c.instrument_id, c.cite, c.lessee, c.lessors, c.lease_date, c.te,
       'primary term ended; non-producing land released by the clause',
       coalesce(w.ops, h.operators), legal_tract_wells(c.tract_id), h.boe_12, c.roy_main, w.boe,
       CASE WHEN nw.n > 0 THEN 'low'
            WHEN p.first_pool IS NOT NULL OR coalesce(c.cd_clause, false) OR NOT coalesce(c.pugh_clause, false) THEN 'medium'
            ELSE 'high' END,
       legal_list(
         legal_doc('lease', 'Lease with a ' || CASE WHEN coalesce(c.pugh_clause, false) THEN 'Pugh' ELSE 'retained-acreage' END || ' clause, to '
                   || coalesce(c.lessee, '?'), c.cite, c.instrument_id, c.lease_date),
         legal_doc('clause', 'Clause as read: ' || left(coalesce(c.pugh_terms, c.retained_terms), 300)),
         legal_doc('finding', coalesce(c.verdict_basis, 'no dated well on this tract before the term ended')),
         legal_doc('production', 'First well here completed ' || to_char(w.first_comp, 'DD Mon YYYY') || '; producing now: '
                   || coalesce(w.ops, 'operator not named') || ', ' || to_char(round(w.boe), 'FM999,999,999') || ' BOE in 12 months'),
         CASE WHEN p.first_pool IS NOT NULL THEN legal_doc('unit', 'Pooling designation recorded on this tract before the allowance ran out', legal_cite(p.pool_id), p.pool_id, p.first_pool) END,
         CASE WHEN nw.n > 0 THEN legal_doc('newer_lease', 'Newer lease(s) of record on this tract: ' || nw.cites) END),
       legal_tl(
         legal_ev(c.lease_date, 'Lease to ' || coalesce(c.lessee, '?'), c.cite, c.instrument_id),
         legal_ev(c.te, 'Primary term ended'),
         legal_ev(CASE WHEN c.allow_until > c.te + 180 THEN c.allow_until END, 'Continuous-development allowance ran out (approx.)'),
         legal_ev(p.first_pool, 'Pooling designation recorded on this tract', legal_cite(p.pool_id), p.pool_id),
         legal_ev(w.first_comp, 'First well on this tract completed')),
       array_remove(ARRAY[
         'What the clause released (by tract, by unit, by acreage around each well, by depth) depends on its exact words; read the clause.',
         CASE WHEN coalesce(c.cd_clause, false) THEN 'The lease has a continuous-development clause' || coalesce(' (' || c.cd_days || ' days between wells)', ' (days not read)')
              || '; development may have kept land past the term. Completion dates stand in for spud dates, which are not in the data.' END,
         CASE WHEN p.first_pool IS NOT NULL THEN 'A pooling designation was recorded on this tract before the allowance ran out; if it pooled this lease and the unit produced, the tract may have been held.' END,
         CASE WHEN nw.n > 0 THEN 'Newer leases of record exist on this tract (' || nw.cites || '); the well may have been drilled under one of them.' END], NULL),
       ARRAY['What exactly did the Pugh or retained-acreage clause release at the end of the term?',
             'Under which lease was the well on this tract drilled, and to whom is royalty paid on it?',
             'Was this tract pooled or under continuous development when the term ended?']
FROM c
JOIN w ON w.rid = c.rid
LEFT JOIN newer nw ON nw.rid = c.rid
LEFT JOIN pool p ON p.rid = c.rid
LEFT JOIN h ON h.tract_id = c.tract_id
WHERE w.first_comp > c.allow_until AND coalesce(w.undated, 0) = 0 AND coalesce(w.boe, 0) > 0;

-- ================================================================== 3. TERMINATED_UNRELEASED
DROP TABLE IF EXISTS _dead;
CREATE TEMP TABLE _dead AS
SELECT l.* FROM _lr l WHERE l.verdict = 'LIKELY_TERMINATED' AND l.ended IS NOT NULL AND l.ended < current_date;
CREATE INDEX ON _dead (rid);
-- instruments that cite the lease (by instrument, by book and page, or by the pre-1993 cite)
DROP TABLE IF EXISTS _deadref;
CREATE TEMP TABLE _deadref AS
SELECT d.rid, f.instrument_id FROM _dead d JOIN instrument_ref f ON f.ref_instrument_id = d.instrument_id
UNION
SELECT d.rid, f.instrument_id FROM _dead d JOIN instrument_ref f ON f.ref_series = d.series AND f.ref_volume = d.volume AND f.ref_page = d.page
WHERE d.instrument_id IS NOT NULL AND d.series <> ''
UNION
SELECT d.rid, f.instrument_id FROM _dead d
JOIN instrument_ref f ON f.ref_series = split_part(d.pcite, ' ', 1)
                     AND f.ref_volume = split_part(split_part(d.pcite, ' ', 2), '/', 1)
                     AND f.ref_page = split_part(split_part(d.pcite, ' ', 2), '/', 2)
WHERE d.instrument_id IS NULL AND d.pcite ~ '^[A-Z]+ [0-9]+/[0-9]+$';
DROP TABLE IF EXISTS _deadtr;
CREATE TEMP TABLE _deadtr AS
SELECT d.rid, count(DISTINCT i.id) AS n, max(i.recorded_date) AS last_d, min(i.recorded_date) AS first_d,
       string_agg(DISTINCT replace(lower(i.inst_type), '_', ' '), ', ') AS kinds,
       (array_agg(i.id ORDER BY i.recorded_date DESC))[1] AS last_id,
       (array_agg(i.id ORDER BY i.recorded_date))[1] AS first_id
FROM _dead d JOIN _deadref x ON x.rid = d.rid
JOIN instrument i ON i.id = x.instrument_id
WHERE i.recorded_date > d.ended
  AND i.inst_type IN ('ASSIGNMENT', 'ORRI_ASSIGNMENT', 'RATIFICATION', 'LEASE_AMENDMENT', 'POOLING_DESIGNATION', 'MEMO_OIL_GAS_LEASE')
GROUP BY d.rid;
-- one lead per lease: its largest tract carries it, the others are listed
WITH k AS (
    SELECT d.*, coalesce(d.instrument_id::text, d.pcite) AS lkey, t.n AS trades, t.first_d, t.last_d, t.kinds, t.last_id, t.first_id,
           h.status AS tract_status, h.boe_12
    FROM _dead d LEFT JOIN _deadtr t ON t.rid = d.rid LEFT JOIN hbp_tract h ON h.tract_id = d.tract_id
    WHERE t.n > 0
       OR (d.ended >= current_date - interval '10 years' AND d.lease_date >= DATE '1993-01-01' AND d.ended_how <> 'the lessor leased again')),
g AS (
    SELECT lkey, count(DISTINCT tract_id) AS tracts, string_agg(DISTINCT abstract_label, ', ') AS labels, sum(coalesce(boe_12, 0)) AS boe_all
    FROM k GROUP BY lkey),
one AS (SELECT DISTINCT ON (lkey) * FROM k ORDER BY lkey, coalesce(trades, 0) DESC, acres DESC NULLS LAST)
INSERT INTO legal_lead (county_fips, tract_id, abstract_label, tract_acres, lead_type, headline, summary,
                        instrument_id, cite, lessee, lessors, lease_date, key_date, key_date_label,
                        operators, wells, boe_12, royalty, stake_boe_12, confidence, evidence, timeline, caveats, questions)
SELECT o.county_fips, o.tract_id, o.abstract_label, o.acres, 'TERMINATED_UNRELEASED',
       CASE WHEN o.trades > 0 THEN 'Lease reads as ended, no release of record, and it is still being traded'
            ELSE 'Lease reads as ended, with no release of record' END,
       'Lease ' || o.cite || ' to ' || coalesce(o.lessee, 'a lessee not read') || coalesce(' dated ' || to_char(o.lease_date, 'DD Mon YYYY'), '')
         || ' reads as ended about ' || to_char(o.ended, 'Mon YYYY') || ' (' || o.ended_how || '). No release of record was found'
         || CASE WHEN o.trades > 0 THEN ', yet ' || o.trades || ' instrument(s) citing it were recorded after it ended (' || o.kinds || '), the latest in '
                 || to_char(o.last_d, 'YYYY') ELSE '' END
         || '. Covers ' || g.tracts || ' tract(s): ' || g.labels || '.',
       o.instrument_id, o.cite, o.lessee, o.lessors, o.lease_date, o.ended, 'lease ended (' || o.ended_how || ')',
       NULL, CASE WHEN coalesce(o.boe_12, 0) > 0 THEN legal_tract_wells(o.tract_id) ELSE '[]'::jsonb END, o.boe_12, lr.roy_main, g.boe_all,
       CASE WHEN o.trades > 0 AND o.ended_how = 'no well by the end of the term' AND o.lease_date >= DATE '1993-01-01' THEN 'high'
            WHEN o.trades > 0 OR o.ended_how = 'no well by the end of the term' THEN 'medium'
            ELSE 'low' END,
       legal_list(
         legal_doc('lease', 'Lease to ' || coalesce(o.lessee, '?') || coalesce(' from ' || left(o.lessors, 80), ''), o.cite, o.instrument_id, o.lease_date),
         legal_doc('finding', 'How it ended: ' || coalesce(o.verdict_basis, o.ended_how), legal_cite(o.evidence_instrument_id), o.evidence_instrument_id, o.ended),
         legal_doc('finding', 'No release of record found that cites the lease, is granted by the lessee, or runs to the lessors'),
         CASE WHEN o.trades > 0 THEN legal_doc('trade', 'First instrument citing it after it ended', legal_cite(o.first_id), o.first_id, o.first_d) END,
         CASE WHEN o.trades > 1 THEN legal_doc('trade', 'Latest instrument citing it (' || o.trades || ' in all: ' || o.kinds || ')', legal_cite(o.last_id), o.last_id, o.last_d) END),
       legal_tl(
         legal_ev(o.lease_date, 'Lease to ' || coalesce(o.lessee, '?'), o.cite, o.instrument_id),
         legal_ev(coalesce(o.term_end_max, o.term_end), 'Primary term' || CASE WHEN o.term_end_max > o.term_end THEN ' (with option)' ELSE '' END || ' ended'),
         legal_ev(CASE WHEN o.ended IS DISTINCT FROM coalesce(o.term_end_max, o.term_end) THEN o.ended END, 'Lease reads as ended: ' || o.ended_how),
         legal_ev(o.first_d, 'First instrument citing it after it ended', legal_cite(o.first_id), o.first_id),
         legal_ev(CASE WHEN o.last_d > o.first_d THEN o.last_d END, 'Latest instrument citing it', legal_cite(o.last_id), o.last_id)),
       array_remove(ARRAY[
         CASE WHEN o.ended_how = 'production stopped past the cessation period' THEN 'The end date comes from RRC production reports; shut-in payments, operations or a production gap the reports do not show could have kept the lease alive.' END,
         CASE WHEN o.ended_how = 'no well by the end of the term' THEN 'Read as ended because no dated well on its lands was completed by the end of the term (+180 days); operations begun before then, or a well on lands not linked to the lease, would change that.' END,
         CASE WHEN o.lease_date < DATE '1993-01-01' THEN 'Monthly production before 1993 is not in the data.' END,
         'A release may have been recorded under a description the index did not link to this tract.'], NULL),
       ARRAY['Did the lease end by its own terms, and is any savings clause (shut-in, operations, cessation) in play?',
             'Has the lessor demanded a release, and on what basis are the later instruments dealing with the lease?',
             'Does the unreleased lease cloud a later lease or a sale of the minerals?']
FROM one o JOIN g ON g.lkey = o.lkey
LEFT JOIN lease_rule lr ON lr.instrument_id = o.instrument_id;

-- ================================================================== 4. COTENANT_PRODUCED
-- the same holder logic as 046 (unleased co-tenant leads), kept per name so the lead can show who and how
DROP TABLE IF EXISTS _ct;
CREATE TEMP TABLE _ct AS
SELECT a.tract_id, a.county_fips, a.abstract_label, a.acres, a.unleased_leads, a.record_holders, h.status, h.boe_12, h.operators
FROM tract_availability a JOIN hbp_tract h ON h.tract_id = a.tract_id
WHERE 'UNLEASED_COTENANT' = ANY(a.paths) AND h.status IN ('HBP', 'HBP_UNIT') AND coalesce(h.boe_12, 0) > 0;
DROP TABLE IF EXISTS _croll;
CREATE TEMP TABLE _croll AS SELECT DISTINCT county_fips, name_key(name) AS k FROM mineral_owner WHERE county_fips IN (SELECT DISTINCT county_fips FROM _ct);
CREATE INDEX ON _croll (county_fips, k);
DROP TABLE IF EXISTS _ch;
CREATE TEMP TABLE _ch AS
SELECT l.tract_id, ct.county_fips, name_key(p.name_norm) AS k, min(p.name_raw) AS name,
       min(coalesce(i.instrument_date, i.recorded_date)) AS since,
       (array_agg(i.id ORDER BY coalesce(i.instrument_date, i.recorded_date)))[1] AS via_id,
       (array_agg(i.inst_type ORDER BY coalesce(i.instrument_date, i.recorded_date)))[1] AS via_type
FROM _ct ct JOIN instrument_legal l ON l.tract_id = ct.tract_id JOIN instrument i ON i.id = l.instrument_id
JOIN instrument_party p ON p.instrument_id = i.id AND p.role = 'grantee'
WHERE i.inst_type IN ('MINERAL_ROYALTY_DEED', 'AFFIDAVIT_OF_HEIRSHIP', 'GIFT_DEED', 'FIDUCIARY_OR_CORRECTION_DEED', 'PARTITION')
  AND NOT p.is_entity AND length(p.name_norm) >= 6 AND p.name_norm !~ '(PUBLIC|UNKNOWN)'
GROUP BY 1, 2, 3;
DELETE FROM _ch WHERE length(k) < 6;
DELETE FROM _ch h WHERE EXISTS (   -- conveyed out later
    SELECT 1 FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
    JOIN instrument_party p ON p.instrument_id = i.id AND p.role = 'grantor'
    WHERE l.tract_id = h.tract_id AND i.category = 'CONVEYANCE' AND coalesce(i.instrument_date, i.recorded_date) > h.since AND name_key(p.name_norm) = h.k);
DELETE FROM _ch h WHERE EXISTS (   -- leased, amended or ratified on the tract
    SELECT 1 FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
    JOIN instrument_party p ON p.instrument_id = i.id AND p.role = 'grantor'
    WHERE l.tract_id = h.tract_id AND (i.category = 'LEASE' OR i.inst_type IN ('RATIFICATION', 'LEASE_AMENDMENT')) AND name_key(p.name_norm) = h.k)
  OR EXISTS (SELECT 1 FROM _croll r WHERE r.county_fips = h.county_fips AND r.k = h.k);   -- on the appraisal roll (paid somewhere)
WITH n AS (
    SELECT tract_id, count(*) AS n, min(since) AS first_since,
           string_agg(name, '; ' ORDER BY since) AS names,
           jsonb_agg(legal_doc('owner', name || ' — acquired by ' || replace(lower(via_type), '_', ' '), legal_cite(via_id), via_id, since) ORDER BY since) AS ev
    FROM _ch GROUP BY tract_id)
INSERT INTO legal_lead (county_fips, tract_id, abstract_label, tract_acres, lead_type, headline, summary,
                        instrument_id, cite, lessee, lessors, lease_date, key_date, key_date_label,
                        operators, wells, boe_12, royalty, stake_boe_12, confidence, evidence, timeline, caveats, questions)
SELECT ct.county_fips, ct.tract_id, ct.abstract_label, ct.acres, 'COTENANT_PRODUCED',
       n.n || ' record mineral owner(s) with no lease of record on a producing tract',
       n.n || ' of ' || ct.record_holders || ' record mineral holders on this tract never signed a lease, amendment or ratification on it, '
         || 'did not convey out, and are not on the appraisal roll: ' || left(n.names, 300)
         || '. The tract produces' || coalesce(' (' || ct.operators || ')', '') || ': about ' || to_char(round(ct.boe_12), 'FM999,999,999') || ' BOE in 12 months.',
       NULL, NULL, NULL, n.names, NULL, n.first_since, 'earliest acquisition of record',
       ct.operators, legal_tract_wells(ct.tract_id), ct.boe_12, tr.roy_latest, ct.boe_12,
       CASE WHEN ct.record_holders >= 4 THEN 'medium' ELSE 'low' END,
       n.ev || jsonb_build_array(legal_doc('production', 'Producing now: ' || coalesce(ct.operators, 'operator not named') || ', '
                                           || to_char(round(ct.boe_12), 'FM999,999,999') || ' BOE in 12 months on this tract')),
       (SELECT coalesce(jsonb_agg(legal_ev(c.since, c.name || ' acquired (' || replace(lower(c.via_type), '_', ' ') || ')', legal_cite(c.via_id), c.via_id) ORDER BY c.since), '[]'::jsonb)
        FROM _ch c WHERE c.tract_id = ct.tract_id),
       ARRAY['Names are matched as word sets across the index and the appraisal roll; spelling variants and interests below the roll threshold also land here.',
             'Later conveyances described without this tract''s legal description, or heirs not in an affidavit of heirship, would change who owns now.',
             'The fraction each owner holds is not computed; the mineral ownership schedule is needed.'],
       ARRAY['Do these owners still hold, and what fraction does each own?',
             'Are they paid, or carried as unleased owners, on the operator''s division order?',
             'If unleased, is the operator accounting to them for their share of production, net of costs?']
FROM _ct ct JOIN n ON n.tract_id = ct.tract_id
LEFT JOIN tract_lease_royalty tr ON tr.tract_id = ct.tract_id;

-- ================================================================== 5. POOLED_NO_CLAUSE
WITH c AS (
    SELECT l.*, lt.pooling_terms, lr.roy_main
    FROM _lr l JOIN lease_terms lt ON lt.instrument_id = l.instrument_id
    LEFT JOIN lease_rule lr ON lr.instrument_id = l.instrument_id
    WHERE lt.pooling_allowed = false AND l.doc_kind = 'lease'
      AND l.verdict NOT IN ('LIKELY_TERMINATED', 'RELEASED', 'PUGH_RELEASED', 'AMENDMENT', 'TOP_LEASE')
      -- an amendment that adds pooling
      AND NOT EXISTS (SELECT 1 FROM lease_amendment m JOIN lease_terms at ON at.instrument_id = m.amend_instrument_id
                      WHERE m.lease_instrument_id = l.instrument_id
                        AND (at.pooling_allowed OR concat_ws(' ', at.pooling_terms, at.other_key_terms) ~* 'pool'))),
pd AS (
    SELECT c.rid, i.id, i.recorded_date
    FROM c JOIN instrument_legal il ON il.tract_id = c.tract_id
    JOIN instrument i ON i.id = il.instrument_id AND i.inst_type = 'POOLING_DESIGNATION' AND i.recorded_date >= c.lease_date),
rat AS (   -- a ratification on the tract by any lessor of record, after the first designation
    SELECT DISTINCT c.rid FROM c
    JOIN (SELECT rid, min(recorded_date) AS d FROM pd GROUP BY rid) f ON f.rid = c.rid
    JOIN instrument_legal il ON il.tract_id = c.tract_id
    JOIN instrument i ON i.id = il.instrument_id AND i.inst_type = 'RATIFICATION' AND i.recorded_date >= f.d
    JOIN instrument_party p ON p.instrument_id = i.id AND p.role = 'grantor'
    CROSS JOIN LATERAL regexp_split_to_table(coalesce(c.lessors, ''), ';') x
    WHERE _nm_match(_nm_tokens(p.name_raw), _nm_tokens(x))),
pdx AS (SELECT rid, count(*) AS n, min(recorded_date) AS first_d, (array_agg(id ORDER BY recorded_date))[1] AS first_id,
               max(recorded_date) AS last_d, (array_agg(id ORDER BY recorded_date DESC))[1] AS last_id
        FROM pd GROUP BY rid),
h AS (SELECT tract_id, status, boe_12, operators FROM hbp_tract)
INSERT INTO legal_lead (county_fips, tract_id, abstract_label, tract_acres, lead_type, headline, summary,
                        instrument_id, cite, lessee, lessors, lease_date, key_date, key_date_label,
                        operators, wells, boe_12, royalty, stake_boe_12, confidence, evidence, timeline, caveats, questions)
SELECT c.county_fips, c.tract_id, c.abstract_label, c.acres, 'POOLED_NO_CLAUSE',
       'Pooling designation of record on a lease read as having no pooling authority',
       'Lease ' || c.cite || ' to ' || coalesce(c.lessee, '?') || ' is read as live (' || replace(lower(c.verdict), '_', ' ') || ') and the reader found no pooling authority in it'
         || coalesce(' ("' || left(c.pooling_terms, 160) || '")', '') || '. ' || x.n || ' pooling designation(s) were recorded on this tract after it, the first in '
         || to_char(x.first_d, 'YYYY') || '. No ratification by the lessors of record and no amendment adding pooling was found.',
       c.instrument_id, c.cite, c.lessee, c.lessors, c.lease_date, x.first_d, 'first pooling designation recorded',
       h.operators, CASE WHEN h.status IN ('HBP', 'HBP_UNIT') THEN legal_tract_wells(c.tract_id) ELSE '[]'::jsonb END,
       h.boe_12, c.roy_main, CASE WHEN h.status IN ('HBP', 'HBP_UNIT') THEN h.boe_12 ELSE 0 END,
       'medium',
       legal_list(
         legal_doc('lease', 'Lease to ' || coalesce(c.lessee, '?') || coalesce(' from ' || left(c.lessors, 80), ''), c.cite, c.instrument_id, c.lease_date),
         legal_doc('clause', 'Pooling, as read: ' || coalesce(left(c.pooling_terms, 300), 'no pooling clause found')),
         legal_doc('unit', 'First pooling designation on the tract', legal_cite(x.first_id), x.first_id, x.first_d),
         CASE WHEN x.n > 1 THEN legal_doc('unit', 'Latest pooling designation (' || x.n || ' in all)', legal_cite(x.last_id), x.last_id, x.last_d) END),
       legal_tl(
         legal_ev(c.lease_date, 'Lease to ' || coalesce(c.lessee, '?'), c.cite, c.instrument_id),
         legal_ev(x.first_d, 'First pooling designation recorded on this tract', legal_cite(x.first_id), x.first_id),
         legal_ev(CASE WHEN x.last_d > x.first_d THEN x.last_d END, 'Latest pooling designation', legal_cite(x.last_id), x.last_id)),
       ARRAY['The pooling reading comes from the lease text the reader saw (OCR); a pooling clause on a page not read, or a rider, would change it.',
             'Which interests and depths each designation pools has not been read; it may not include this lessor''s interest.',
             'A ratification or consent recorded under a name the index spells differently would not be found.'],
       ARRAY['Does the lease (with riders and amendments) give the lessee power to pool?',
             'Does the designation include this lessor''s interest and these depths?',
             'Has the lessor ratified the unit or accepted unit royalty?']
FROM c JOIN pdx x ON x.rid = c.rid
LEFT JOIN h ON h.tract_id = c.tract_id
WHERE NOT EXISTS (SELECT 1 FROM rat WHERE rat.rid = c.rid);

-- ================================================================== 6. ROYALTY_REVIEW
WITH c AS (
    SELECT DISTINCT ON (coalesce(l.instrument_id::text, l.pcite)) l.*, lr.roy_main, lr.roy_text, lt.royalty AS roy_clause,
           substring(concat_ws(' | ', lt.royalty, lr.roy_text, lt.other_key_terms) FROM
             '(?i)([^|]{0,90}(free (of|from) (all |any )?(costs?|expenses?|deductions?)|cost[- ]free|without (any )?(deductions?|costs?)|no deductions?|shall not (bear|be charged|be burdened)|gross proceeds|before (any )?deduct)[^|]{0,90})') AS hit,
           h.boe_12, h.operators
    FROM _lr l
    JOIN hbp_tract h ON h.tract_id = l.tract_id AND h.status IN ('HBP', 'HBP_UNIT') AND coalesce(h.boe_12, 0) > 0
    LEFT JOIN lease_rule lr ON lr.instrument_id = l.instrument_id
    LEFT JOIN lease_terms lt ON lt.instrument_id = l.instrument_id
    WHERE l.doc_kind = 'lease' AND l.verdict IN ('HELD', 'HELD_PUGH', 'HELD_DEPTH', 'HELD_ELSEWHERE', 'PRIMARY_TERM', 'OPTION_WINDOW')
      AND concat_ws(' ', lt.royalty, lr.roy_text, lt.other_key_terms) ~*
          '(free (of|from) (all |any )?(costs?|expenses?|deductions?)|cost[- ]free|without (any )?(deductions?|costs?)|no deductions?|shall not (bear|be charged|be burdened)|gross proceeds|before (any )?deduct)'
    ORDER BY coalesce(l.instrument_id::text, l.pcite), h.boe_12 DESC NULLS LAST)
INSERT INTO legal_lead (county_fips, tract_id, abstract_label, tract_acres, lead_type, headline, summary,
                        instrument_id, cite, lessee, lessors, lease_date, key_date, key_date_label,
                        operators, wells, boe_12, royalty, stake_boe_12, confidence, evidence, timeline, caveats, questions)
SELECT c.county_fips, c.tract_id, c.abstract_label, c.acres, 'ROYALTY_REVIEW',
       'Cost-free royalty wording on a producing lease',
       'Lease ' || c.cite || ' to ' || coalesce(c.lessee, '?') || ' is live and its royalty wording reads: "' || trim(left(c.hit, 220)) || '". '
         || 'The tract produces' || coalesce(' (' || c.operators || ')', '') || ': about ' || to_char(round(c.boe_12), 'FM999,999,999') || ' BOE in 12 months'
         || coalesce('; royalty read ' || round(c.roy_main * 100, 3) || '%', '') || '.',
       c.instrument_id, c.cite, c.lessee, c.lessors, c.lease_date, c.lease_date, 'lease date',
       c.operators, legal_tract_wells(c.tract_id), c.boe_12, c.roy_main, round(c.boe_12 * coalesce(c.roy_main, 0.1875)),
       'info',
       legal_list(
         legal_doc('lease', 'Lease to ' || coalesce(c.lessee, '?') || coalesce(' from ' || left(c.lessors, 80), ''), c.cite, c.instrument_id, c.lease_date),
         legal_doc('clause', 'Royalty wording as read: ' || trim(left(c.hit, 300))),
         legal_doc('production', 'Producing now: ' || coalesce(c.operators, 'operator not named') || ', ' || to_char(round(c.boe_12), 'FM999,999,999') || ' BOE in 12 months on this tract')),
       legal_tl(legal_ev(c.lease_date, 'Lease to ' || coalesce(c.lessee, '?'), c.cite, c.instrument_id)),
       ARRAY['No payment data is in the record: this flags wording to compare against the check stubs, not a known underpayment.',
             'Courts read each royalty clause on its own words; similar-sounding phrases can be given different effect.',
             CASE WHEN c.roy_main IS NULL THEN 'The royalty rate was not read; the stake assumes 3/16.' ELSE 'The stake is the tract''s 12-month BOE times the royalty read; the lessor''s share of the tract is not applied.' END],
       ARRAY['Which post-production costs are being deducted from this lessor''s royalty (check stubs, division order)?',
             'Does the clause''s wording reach those deductions?']
FROM c WHERE c.hit IS NOT NULL;

-- ================================================================== 7. LESSOR_NOT_OWNER
-- A lease signed by someone the record says could not lease these minerals on the lease date:
--   CONVEYED_BEFORE        the signer had deeded out of this tract before signing, and had not reacquired
--   DECEASED_SIGNER        the signer is the decedent in an heirship affidavit or probate filing dated before the lease
--   FIDUCIARY_NO_AUTHORITY signed as executor, administrator, trustee, guardian, attorney in fact or in an estate's
--                          name, with no probate record, power of attorney or trust affidavit naming the signer
--   ACQUIRED_AFTER         the signer's first acquisition of record on this tract comes after the lease
-- Leases of record from 1993 on (the index is complete from then), not ended more than two years ago. An issue is dropped
-- where the record shows it cured: the new owner or the heirs signed a lease or ratification on the tract afterwards.
-- Names match on name_key (word sets, roles stripped); a JR / SR / II / III suffix must agree.
CREATE OR REPLACE FUNCTION legal_gen(n text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT coalesce(substring(upper(coalesce(n, '')) FROM '\m(JR|SR|II|III|IV)\M'), '') $$;
CREATE OR REPLACE FUNCTION legal_fid(n text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN upper(n) ~ '\m(TTEE|TRUSTEE|TRUSTEES|TR)\M' THEN 'trustee'
              WHEN upper(n) ~ '\m(AIF|ATTY IN FACT|ATTORNEY IN FACT|AGENT|POA)\M' THEN 'attorney in fact'
              WHEN upper(n) ~ '\m(GDN|GUARDIAN|CONSERVATOR)\M' THEN 'guardian'
              WHEN upper(n) ~ '\m(IND EXEC|INDEP EXEC|IND EXE|IND EX|EXEC|EXECUTOR|EXECUTRIX|ADMR|ADMIN|ADMINISTRATOR|ADMINISTRATRIX)\M' THEN 'executor or administrator'
              WHEN upper(n) ~ '\m(DECD EST|EST OF|ESTATE OF|ESTATE)\M' THEN 'estate'
         END $$;

DROP TABLE IF EXISTS _ls;
CREATE TEMP TABLE _ls AS
SELECT li.tract_id, li.instrument_id, li.d AS lease_d, li.cite, p.name_raw, p.name_norm, coalesce(p.is_entity, false) AS is_entity,
       name_key(p.name_norm) AS k, legal_gen(p.name_raw) AS gen, legal_fid(p.name_raw) AS fid,
       h.status, h.boe_12, h.operators, st.county_fips, st.abstract_label, st.acres
FROM _li li
JOIN instrument_party p ON p.instrument_id = li.instrument_id AND p.role = 'grantor'
JOIN hbp_tract h ON h.tract_id = li.tract_id
JOIN survey_tract st ON st.id = li.tract_id
WHERE li.d >= DATE '1993-01-01'
  AND NOT EXISTS (SELECT 1 FROM _lr r WHERE r.instrument_id = li.instrument_id AND r.tract_id = li.tract_id
                  AND r.verdict IN ('LIKELY_TERMINATED', 'RELEASED', 'PUGH_RELEASED') AND r.ended < current_date - interval '2 years');
DELETE FROM _ls WHERE length(k) < 6;
CREATE INDEX ON _ls (tract_id, k);
ANALYZE _ls;

-- every party on a conveyance or probate instrument tied to a tract, with its name key: the ownership events
DROP TABLE IF EXISTS _own;
CREATE TEMP TABLE _own AS
SELECT il.tract_id, i.id, i.inst_type, i.category, coalesce(i.instrument_date, i.recorded_date) AS d, p.role,
       name_key(p.name_norm) AS k, legal_gen(p.name_raw) AS gen, p.name_raw
FROM instrument i
JOIN instrument_legal il ON il.instrument_id = i.id AND il.tract_id IN (SELECT DISTINCT tract_id FROM _ls)
JOIN instrument_party p ON p.instrument_id = i.id
WHERE i.category IN ('CONVEYANCE', 'PROBATE', 'LEASE');
CREATE INDEX ON _own (tract_id, k);
ANALYZE _own;

DROP TABLE IF EXISTS _lx;
CREATE TEMP TABLE _lx (tract_id bigint, instrument_id bigint, k text, name_raw text, reason text, detail text,
                       ev_id bigint, ev_date date, strength text);

-- CONVEYED_BEFORE: the latest mineral/royalty deed out of this tract by the signer before the lease, with no reacquisition in
-- between, and as many deeds out as acquisitions in (a signer who acquired twice and deeded once may still own a share).
-- Warranty, plain and correction deeds are left out: on the real index most are surface sales that kept the minerals.
INSERT INTO _lx
SELECT DISTINCT ON (s.tract_id, s.instrument_id, s.k)
       s.tract_id, s.instrument_id, s.k, s.name_raw, 'CONVEYED_BEFORE',
       s.name_raw || ' conveyed out of this tract by ' || replace(lower(o.inst_type), '_', ' ') || ' to '
         || coalesce((SELECT string_agg(DISTINCT g.name_raw, '; ') FROM _own g WHERE g.id = o.id AND g.tract_id = o.tract_id AND g.role = 'grantee'), '?')
         || ' dated ' || to_char(o.d, 'DD Mon YYYY') || ', before signing this lease',
       o.id, o.d, 'medium'
FROM _ls s
JOIN _own o ON o.tract_id = s.tract_id AND o.k = s.k AND o.gen = s.gen AND o.role = 'grantor'
           AND o.inst_type = 'MINERAL_ROYALTY_DEED' AND o.d < s.lease_d
WHERE s.name_raw !~* '(STATE OF|TEXAS STATE|UNITED STATES|UNIVERSITY|COUNTY OF|CITY OF)'
  AND (SELECT count(DISTINCT r.id) FROM _own r WHERE r.tract_id = s.tract_id AND r.k = s.k AND r.gen = s.gen AND r.role = 'grantee'
         AND r.category IN ('CONVEYANCE', 'PROBATE') AND r.d < s.lease_d)
      <= (SELECT count(DISTINCT q.id) FROM _own q WHERE q.tract_id = s.tract_id AND q.k = s.k AND q.gen = s.gen AND q.role = 'grantor'
         AND q.inst_type = 'MINERAL_ROYALTY_DEED' AND q.d < s.lease_d)
  AND NOT EXISTS (SELECT 1 FROM _own g WHERE g.id = o.id AND g.tract_id = o.tract_id AND g.role = 'grantee' AND g.k = s.k)   -- not a deed to self
  AND NOT EXISTS (SELECT 1 FROM _own r WHERE r.tract_id = s.tract_id AND r.k = s.k AND r.gen = s.gen AND r.role = 'grantee'
                  AND r.category IN ('CONVEYANCE', 'PROBATE') AND r.d > o.d AND r.d <= s.lease_d)                           -- reacquired
  -- cured: a grantee of that deed signed a lease, amendment or ratification on the tract afterwards
  AND NOT EXISTS (SELECT 1 FROM _own g JOIN _own c ON c.tract_id = g.tract_id AND c.k = g.k AND c.gen = g.gen AND c.id <> s.instrument_id AND c.role = 'grantor' AND c.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE', 'RATIFICATION', 'LEASE_AMENDMENT') AND c.d >= g.d
                  WHERE g.id = o.id AND g.tract_id = o.tract_id AND g.role = 'grantee')
ORDER BY s.tract_id, s.instrument_id, s.k, o.d DESC;

-- DECEASED_SIGNER: the signer is the decedent of an heirship affidavit or probate record on this tract dated before the lease.
-- The index lists affiants as grantors too, so the name must carry a decedent marker (DECD, DECEASED, ESTATE, IN RE) or be the
-- filing's only grantor.
INSERT INTO _lx
SELECT DISTINCT ON (s.tract_id, s.instrument_id, s.k)
       s.tract_id, s.instrument_id, s.k, s.name_raw, 'DECEASED_SIGNER',
       s.name_raw || ' is the decedent in ' || replace(lower(i.inst_type), '_', ' ') || ' dated '
         || to_char(coalesce(i.instrument_date, i.recorded_date), 'DD Mon YYYY') || ', before this lease was signed in that name',
       i.id, coalesce(i.instrument_date, i.recorded_date),
       'medium'
FROM _ls s
JOIN instrument i ON i.county_fips = s.county_fips AND i.inst_type IN ('AFFIDAVIT_OF_HEIRSHIP', 'PROBATE_RECORD')
                 AND coalesce(i.instrument_date, i.recorded_date) < s.lease_d
JOIN instrument_legal xl ON xl.instrument_id = i.id AND xl.tract_id = s.tract_id
JOIN instrument_party p ON p.instrument_id = i.id AND p.role = 'grantor' AND name_key(p.name_norm) = s.k AND legal_gen(p.name_raw) = s.gen
WHERE NOT s.is_entity AND s.fid IS NULL
  AND (upper(p.name_raw) ~ '\m(DECD|DECEASED|DEC''D|EST|ESTATE|IN RE)\M'
       OR (SELECT count(*) FROM instrument_party g WHERE g.instrument_id = i.id AND g.role = 'grantor') = 1)
  -- cured: an heir (grantee of the affidavit or probate) signed a lease, amendment or ratification on the tract
  AND NOT EXISTS (SELECT 1 FROM instrument_party h JOIN _own c ON c.tract_id = s.tract_id AND c.k = name_key(h.name_norm)
                         AND c.gen = legal_gen(h.name_raw) AND c.id <> s.instrument_id AND c.role = 'grantor' AND c.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE', 'RATIFICATION', 'LEASE_AMENDMENT') AND c.d >= s.lease_d
                  WHERE h.instrument_id = i.id AND h.role = 'grantee')
ORDER BY s.tract_id, s.instrument_id, s.k, coalesce(i.instrument_date, i.recorded_date);

-- FIDUCIARY_NO_AUTHORITY: signed in an estate's name, or by an individual as guardian, executor or administrator, with no
-- authority instrument of record naming the signer. Trustees and agents (banks managing mineral accounts) are left out: they
-- lease routinely without recording their authority, so on the real index nearly all of them were noise.
INSERT INTO _lx
SELECT s.tract_id, s.instrument_id, s.k, s.name_raw, 'FIDUCIARY_NO_AUTHORITY',
       CASE WHEN s.fid = 'estate' THEN 'Signed in the name of an estate (' || s.name_raw || ') with no executor or administrator named and no probate record of it'
            ELSE 'Signed as ' || s.fid || ' (' || s.name_raw || ') with no '
                 || CASE s.fid WHEN 'trustee' THEN 'trust affidavit, certificate of trust or probate record'
                               WHEN 'attorney in fact' THEN 'power of attorney'
                               WHEN 'guardian' THEN 'guardianship or probate record'
                               ELSE 'letters, will or probate record' END
                 || ' in the county records naming the signer' END,
       NULL, NULL, CASE WHEN s.fid IN ('estate', 'guardian') THEN 'medium' ELSE 'low' END
FROM _ls s
WHERE s.fid IN ('estate', 'guardian', 'executor or administrator')
  AND upper(s.name_raw) !~ '\m(BANK|N A|NA|TRUST CO|TRUST COMPANY|COMPANY|CORP|INC|LLC|LTD|LP)\M'
  AND NOT EXISTS (SELECT 1 FROM instrument i JOIN instrument_party p ON p.instrument_id = i.id
                  WHERE i.county_fips = s.county_fips
                    AND i.inst_type IN ('PROBATE_RECORD', 'POWER_OF_ATTORNEY', 'AFFIDAVIT', 'MEMORANDUM', 'AFFIDAVIT_OF_HEIRSHIP', 'FIDUCIARY_OR_CORRECTION_DEED')
                    AND coalesce(i.instrument_date, i.recorded_date) <= s.lease_d + 365
                    AND name_key(p.name_norm) = s.k);

-- ACQUIRED_AFTER: the signer's first acquisition of record on this tract is a deed dated after the lease
INSERT INTO _lx
SELECT DISTINCT ON (s.tract_id, s.instrument_id, s.k)
       s.tract_id, s.instrument_id, s.k, s.name_raw, 'ACQUIRED_AFTER',
       s.name_raw || ' first acquired on this tract of record by ' || replace(lower(o.inst_type), '_', ' ') || ' dated '
         || to_char(o.d, 'DD Mon YYYY') || ', after signing this lease',
       o.id, o.d, 'low'
FROM _ls s
JOIN _own o ON o.tract_id = s.tract_id AND o.k = s.k AND o.gen = s.gen AND o.role = 'grantee' AND o.category = 'CONVEYANCE' AND o.d > s.lease_d
WHERE NOT EXISTS (SELECT 1 FROM _own r WHERE r.tract_id = s.tract_id AND r.k = s.k AND r.role = 'grantee'
                  AND (r.category = 'PROBATE' OR (r.category = 'CONVEYANCE' AND r.d <= s.lease_d)))
  AND NOT EXISTS (SELECT 1 FROM _own r WHERE r.tract_id = s.tract_id AND r.k = s.k AND r.role = 'grantor' AND r.category = 'CONVEYANCE' AND r.d <= s.lease_d)
ORDER BY s.tract_id, s.instrument_id, s.k, o.d;
-- on its own this is weak (the later title usually passes to the lessee), so it is kept only beside another issue
DELETE FROM _lx x WHERE x.reason = 'ACQUIRED_AFTER'
  AND NOT EXISTS (SELECT 1 FROM _lx y WHERE y.tract_id = x.tract_id AND y.instrument_id = x.instrument_id AND y.reason <> 'ACQUIRED_AFTER');

WITH g AS (
    SELECT x.tract_id, x.instrument_id,
           count(*) AS n, count(DISTINCT x.reason) AS kinds,
           (array_agg(x.reason ORDER BY CASE x.reason WHEN 'DECEASED_SIGNER' THEN 1 WHEN 'CONVEYED_BEFORE' THEN 2
                                                     WHEN 'FIDUCIARY_NO_AUTHORITY' THEN 3 ELSE 4 END, x.strength DESC))[1] AS top,
           bool_or(x.strength = 'medium') AS any_medium,
           string_agg(DISTINCT x.name_raw, '; ') AS signers,
           jsonb_agg(legal_doc(CASE x.reason WHEN 'CONVEYED_BEFORE' THEN 'deed_out' WHEN 'DECEASED_SIGNER' THEN 'heirship'
                                             WHEN 'FIDUCIARY_NO_AUTHORITY' THEN 'authority' ELSE 'deed_in' END,
                               x.detail, legal_cite(x.ev_id), x.ev_id, x.ev_date) ORDER BY x.ev_date NULLS LAST) AS ev,
           array_agg(DISTINCT x.reason) AS reasons,
           min(x.ev_date) FILTER (WHERE x.reason = 'CONVEYED_BEFORE' AND x.strength = 'medium') AS deed_out_d
    FROM _lx x GROUP BY 1, 2),
l AS (SELECT DISTINCT ON (tract_id, instrument_id) * FROM _ls ORDER BY tract_id, instrument_id)
INSERT INTO legal_lead (county_fips, tract_id, abstract_label, tract_acres, lead_type, headline, summary,
                        instrument_id, cite, lessee, lessors, lease_date, key_date, key_date_label,
                        operators, wells, boe_12, royalty, stake_boe_12, confidence, evidence, timeline, caveats, questions)
SELECT l.county_fips, l.tract_id, l.abstract_label, l.acres, 'LESSOR_NOT_OWNER',
       CASE g.top WHEN 'DECEASED_SIGNER' THEN 'Lease signed in the name of someone who had died'
                  WHEN 'CONVEYED_BEFORE' THEN 'Lease signed by someone who had already deeded the minerals away'
                  WHEN 'FIDUCIARY_NO_AUTHORITY' THEN 'Lease signed for an estate, trust or principal with no authority of record'
                  ELSE 'Lease signed before the lessor acquired the minerals of record' END
         || CASE WHEN g.kinds > 1 THEN ' (and ' || (g.kinds - 1) || ' more issue' || CASE WHEN g.kinds > 2 THEN 's' ELSE '' END || ')' ELSE '' END,
       'Lease ' || l.cite || coalesce(' to ' || le.lessee, '') || ' dated ' || to_char(l.lease_d, 'DD Mon YYYY') || ' was signed by '
         || coalesce(le.lessors, g.signers) || '. The record raises ' || g.n || ' question(s) about whether the signer could lease these minerals then: '
         || (SELECT string_agg(x.detail, '; ' ORDER BY x.ev_date NULLS LAST) FROM _lx x WHERE x.tract_id = g.tract_id AND x.instrument_id = g.instrument_id) || '.'
         || CASE WHEN l.status IN ('HBP', 'HBP_UNIT') AND coalesce(l.boe_12, 0) > 0
                 THEN ' The tract produces' || coalesce(' (' || l.operators || ')', '') || ': about ' || to_char(round(l.boe_12), 'FM999,999,999') || ' BOE in 12 months.'
                 ELSE '' END,
       l.instrument_id, l.cite, le.lessee, le.lessors, l.lease_d, l.lease_d, 'lease signed',
       l.operators, CASE WHEN l.status IN ('HBP', 'HBP_UNIT') THEN legal_tract_wells(l.tract_id) ELSE '[]'::jsonb END,
       l.boe_12, lr.roy_main, CASE WHEN l.status IN ('HBP', 'HBP_UNIT') THEN coalesce(l.boe_12, 0) ELSE 0 END,
       CASE WHEN g.any_medium THEN 'medium' ELSE 'low' END,
       jsonb_build_array(legal_doc('lease', 'Lease signed by ' || coalesce(le.lessors, g.signers) || coalesce(' to ' || le.lessee, ''), l.cite, l.instrument_id, l.lease_d))
         || g.ev
         || CASE WHEN l.status IN ('HBP', 'HBP_UNIT') AND coalesce(l.boe_12, 0) > 0
                 THEN jsonb_build_array(legal_doc('production', 'Producing now: ' || coalesce(l.operators, 'operator not named') || ', '
                                                  || to_char(round(l.boe_12), 'FM999,999,999') || ' BOE in 12 months on this tract'))
                 ELSE '[]'::jsonb END,
       (SELECT legal_tl(VARIADIC array_agg(e)) FROM (
           SELECT legal_ev(l.lease_d, 'Lease signed by ' || coalesce(le.lessors, g.signers), l.cite, l.instrument_id) AS e
           UNION ALL
           SELECT legal_ev(x.ev_date, x.detail, legal_cite(x.ev_id), x.ev_id) FROM _lx x WHERE x.tract_id = g.tract_id AND x.instrument_id = g.instrument_id) t),
       array_remove(ARRAY[
         'Names are matched as word sets with roles (executor, trustee, deceased) removed; a different person with the same name would match.',
         CASE WHEN 'CONVEYED_BEFORE' = ANY(g.reasons) THEN 'The fraction each deed conveyed is not read: a deed of part of the minerals, or a surface deed that reserved them, leaves the signer able to lease what remains.' END,
         CASE WHEN 'DECEASED_SIGNER' = ANY(g.reasons) THEN 'The heirship or probate filing is matched by the decedent''s name; an heir or relative of the same name, or a filing about different land, would also match.' END,
         CASE WHEN 'FIDUCIARY_NO_AUTHORITY' = ANY(g.reasons) THEN 'Authority may exist without being in the deed records: letters issued by a probate court elsewhere, an unrecorded trust, or a power of attorney recorded in another county.' END,
         CASE WHEN 'ACQUIRED_AFTER' = ANY(g.reasons) THEN 'The signer may have owned through an unrecorded or unindexed inheritance or deed before the lease.' END], NULL),
       array_remove(ARRAY[
         'Who owned the minerals in this tract, and in what shares, on the date the lease was signed?',
         CASE WHEN 'FIDUCIARY_NO_AUTHORITY' = ANY(g.reasons) THEN 'Was the signer appointed and authorized to lease on that date, and is the authority on file anywhere?' END,
         CASE WHEN 'ACQUIRED_AFTER' = ANY(g.reasons) THEN 'Did the title the signer acquired later pass to the lessee under the lease''s warranty (after-acquired title)?' END,
         'Has the true owner ratified this lease, leased to someone else, or been paid royalty under it?',
         'Whose interest does the operator''s division order credit for this tract?'], NULL)
FROM g
JOIN l ON l.tract_id = g.tract_id AND l.instrument_id = g.instrument_id
LEFT JOIN LATERAL (SELECT (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = l.instrument_id AND p.role = 'grantor') AS lessors,
                          (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = l.instrument_id AND p.role = 'grantee') AS lessee) le ON true
LEFT JOIN lease_rule lr ON lr.instrument_id = l.instrument_id;

-- ------------------------------------------------------------------ case-law refinements
-- Recomputed from the detector's own output every time legal_lead_rescore() runs (069 and pipeline/legal_depth.py both
-- call it), so re-runs never stack notes or downgrades. Sources: claude/texas-lease-case-law.md.
--   1 cessation      both prongs of the paying-quantities test; "capable of production", shut-in and operations wording
--   2 old endings    adverse possession of production under an ended lease (Natural Gas Pipeline v. Pool)
--   3 retained land  retained acreage measured by RRC proration units where the clause says so (Endeavor v. Discovery)
--   4 net stake      value inside the limitations window, less reasonable costs; bad-faith signals (no cost credit)
--   5 pooling        ratification by accepting unit royalty cannot be seen in the record: kept as a question
--   6 limitations    2 years for trespass / conversion, 4 years for royalty under the lease; the window and what ages out
CREATE OR REPLACE FUNCTION legal_conf_cap(c text, cap text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN c = 'info' THEN c
              WHEN cap = 'medium' AND c = 'high' THEN 'medium'
              WHEN cap = 'low' AND c IN ('high', 'medium') THEN 'low'
              ELSE c END $$;

CREATE OR REPLACE FUNCTION legal_lead_refine() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  price numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'price_boe'), 55);
  cost  numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'cost_share'), 0.40);
  ded   numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'deduct_share'), 0.15);
  droy  numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'default_royalty'), 0.1875);
  apw   numeric := coalesce((SELECT val FROM legal_assumption WHERE key = 'ap_warn_years'), 7);
BEGIN
  -- start from the detector's own reading
  UPDATE legal_lead SET confidence_base = confidence WHERE confidence_base IS NULL;
  UPDATE legal_lead SET confidence = confidence_base, law_notes = '{}', bad_faith_signals = '{}', ap_warning = NULL, ap_years = NULL,
                        explained_by = NULL;

  -- Records that likely answer a "no live lease" lead (Nov 2026, after Martin A-819):
  --   a) the owners ratified a lease to someone after the last lease read ended: the ratified lease (often an older one,
  --      or one recorded where the index does not tie it to the tract) is the likely cover for today's production;
  --   b) the county appraisal roll lists owners paid on a lease on this tract run by one of the producing operators:
  --      the operator is accounting to them, so a lease (read or not) is in place.
  -- Such a lead is kept, capped at low confidence and scored down, with the records listed so it can be checked.
  UPDATE legal_lead l SET explained_by = x.j FROM (
    SELECT g.lead_id, jsonb_agg(e.item ORDER BY e.d NULLS LAST) AS j
    FROM legal_lead g
    CROSS JOIN LATERAL (
        SELECT DISTINCT ON (i.id) i.recorded_date AS d,
               jsonb_build_object('kind', 'ratification', 'instrument_id', i.id, 'cite', legal_cite(i.id), 'date', i.recorded_date,
                                  'label', 'Owners ratified a lease to ' || coalesce((SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq)
                                       FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee'), '(grantee not indexed)')
                                  || ' after the last lease read ended'
                                  || coalesce(' (ratifies ' || (SELECT string_agg(r.ref_series || ' ' || r.ref_volume || '/' || r.ref_page, ', ')
                                       FROM instrument_ref r WHERE r.instrument_id = i.id) || ')', '')) AS item
        FROM instrument_legal il JOIN instrument i ON i.id = il.instrument_id
        WHERE il.tract_id = g.tract_id
          AND (i.inst_type = 'RATIFICATION' OR i.inst_type_raw ~* '^RATIF')
          AND i.recorded_date >= coalesce(g.key_date, g.lease_date, DATE '1900-01-01') - 30
          AND NOT EXISTS (SELECT 1 FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee' AND p.name_raw ~* '^PUBLIC$')
        UNION ALL
        SELECT NULL::date,
               jsonb_build_object('kind', 'appraisal_roll',
                                  'label', 'County appraisal roll: ' || count(DISTINCT mi.owner_id) || ' owner(s) carried on lease '
                                           || mi.lease_name || ' (' || mi.operator || ') on this tract, decimals totalling '
                                           || round(sum(mi.decimal_interest)::numeric, 4)
                                           || coalesce('; e.g. ' || left(string_agg(DISTINCT mo.name, '; '), 120), ''))
        FROM mineral_interest mi LEFT JOIN mineral_owner mo ON mo.id = mi.owner_id
        WHERE mi.tract_id = g.tract_id AND coalesce(mi.decimal_interest, 0) > 0 AND mi.lease_name IS NOT NULL
          AND g.operators IS NOT NULL
          AND upper(g.operators) LIKE '%' || split_part(upper(regexp_replace(coalesce(mi.operator, ''), '[^A-Za-z0-9 &]', '', 'g')), ' ', 1) || '%'
          AND length(split_part(coalesce(mi.operator, ''), ' ', 1)) >= 3
        GROUP BY mi.lease_name, mi.operator) e
    WHERE g.lead_type IN ('PRODUCING_NO_LIVE_LEASE', 'TERMINATED_UNRELEASED')
    GROUP BY g.lead_id) x
  WHERE x.lead_id = l.lead_id;
  UPDATE legal_lead SET confidence = legal_conf_cap(confidence, 'low'),
         law_notes = array_append(law_notes, ('Records on file likely answer this lead: '
             || (SELECT string_agg(e->>'label', '; ') FROM jsonb_array_elements(explained_by) e)
             || '. Read them before anything else; the lead stands only if they do not cover the tract and depths producing.')::text)
  WHERE explained_by IS NOT NULL;

  -- lease wording that changes how the lease ends or what it keeps
  UPDATE legal_lead l SET lease_wording = w.j FROM (
    SELECT l2.lead_id, jsonb_build_object(
             'capable_of', t.txt ~* 'capable of (being )?produc',
             'shut_in', coalesce(r.shut_in, false) OR t.txt ~* 'shut[- ]?in',
             'operations', t.txt ~* '(drilling|reworking|re-working) operations|operations (are|be|is) (conducted|prosecuted|carried on)|so long (thereafter )?as operations',
             'cessation_days', r.cess,
             'retained_basis', CASE WHEN t.ret ~* 'proration|spacing|density|field rules|railroad commission' THEN 'rrc_proration'
                                    WHEN t.ret ~* '[0-9]+ *acres' THEN 'fixed_acres'
                                    WHEN t.ret <> '' THEN 'other' END,
             'retained_acres', substring(t.ret FROM '([0-9]+) *acres')::int,
             'retained_quote', nullif(left(t.ret, 240), '')) AS j
    FROM legal_lead l2
    LEFT JOIN LATERAL (SELECT bool_or(x.shut_in_clause) AS shut_in, max(x.cessation_days) AS cess
                       FROM hbp_lease_read x WHERE x.instrument_id = l2.instrument_id) r ON true
    LEFT JOIN LATERAL (SELECT coalesce(concat_ws(' ', lt.royalty, lt.pugh_terms, lt.retained_terms, lt.pooling_terms, lt.other_key_terms), '') AS txt,
                              coalesce(concat_ws(' ', lt.pugh_terms, lt.retained_terms), '') AS ret
                       FROM (SELECT 1) one LEFT JOIN lease_terms lt ON lt.instrument_id = l2.instrument_id) t ON true
    WHERE l2.instrument_id IS NOT NULL) w
  WHERE w.lead_id = l.lead_id;

  -- when production from the part in question began, the claim it supports, and its limitations window
  UPDATE legal_lead l SET prod_start = (
      SELECT min(to_date(left(w->>'completed', 10), 'YYYY-MM-DD')) FROM jsonb_array_elements(coalesce(l.wells, '[]')) w
      WHERE w->>'completed' ~ '^\d{4}-\d{2}-\d{2}' AND coalesce(w->>'status', 'producing') IN ('producing', 'shut_in', 'stopped_recent'));
  UPDATE legal_lead l SET
      claim_kind = CASE WHEN lead_type IN ('ROYALTY_REVIEW', 'POOLED_NO_CLAUSE') THEN 'royalty'
                        WHEN lead_type = 'COTENANT_PRODUCED' THEN 'accounting'
                        WHEN lead_type IN ('TERMINATED_UNRELEASED', 'LESSOR_NOT_OWNER') AND (coalesce(stake_boe_12, 0) = 0 OR jsonb_array_length(coalesce(wells, '[]')) = 0) THEN 'title'
                        ELSE 'trespass' END,
      at_issue_since = CASE WHEN lead_type = 'ROYALTY_REVIEW' THEN coalesce(prod_start, lease_date)
                            ELSE greatest(key_date, prod_start) END;
  -- an ended lease whose production is already a trespass lead on the same tract keeps only the title side (no double count)
  UPDATE legal_lead t SET claim_kind = 'title',
         law_notes = array_append(t.law_notes, 'The money claim on this tract''s production is carried by the lead "' || o.headline || '" (lead ' || o.lead_id || '); this lead covers the unreleased lease itself.')
  FROM (SELECT DISTINCT ON (tract_id, instrument_id) lead_id, tract_id, instrument_id, headline FROM legal_lead
        WHERE lead_type IN ('PRODUCING_NO_LIVE_LEASE', 'PUGH_ACREAGE_PRODUCED', 'DEPTH_PRODUCED') ORDER BY tract_id, instrument_id, lead_id) o
  WHERE t.lead_type = 'TERMINATED_UNRELEASED' AND t.claim_kind = 'trespass' AND o.tract_id = t.tract_id AND o.instrument_id = t.instrument_id;
  UPDATE legal_lead SET
      lim_years = CASE claim_kind WHEN 'royalty' THEN 4 WHEN 'title' THEN NULL ELSE 2 END,
      years_at_issue = round(greatest(0, (current_date - at_issue_since) / 365.25)::numeric, 1);
  UPDATE legal_lead SET
      lim_window_from = (current_date - make_interval(years => lim_years))::date,
      stake_lookback_boe = CASE WHEN lim_years IS NULL THEN 0 ELSE round(coalesce(stake_boe_12, 0) * least(lim_years, coalesce(years_at_issue, 0))) END;
  UPDATE legal_lead SET
      stake_gross_usd = round(stake_lookback_boe * price * CASE WHEN lead_type = 'POOLED_NO_CLAUSE' THEN coalesce(royalty, droy) ELSE 1 END),
      stake_net_usd = round(stake_lookback_boe * price * CASE claim_kind WHEN 'trespass' THEN 1 - cost WHEN 'accounting' THEN 1 - cost
                                                         WHEN 'title' THEN 0
                                                         ELSE CASE WHEN lead_type = 'POOLED_NO_CLAUSE' THEN coalesce(royalty, droy) ELSE ded END END),
      stake_badfaith_usd = CASE WHEN claim_kind = 'trespass' THEN round(stake_lookback_boe * price) END;
  UPDATE legal_lead SET aging_usd_month = CASE WHEN lim_years IS NOT NULL AND years_at_issue >= lim_years AND stake_net_usd > 0
                                               THEN round(stake_net_usd / (lim_years * 12)) ELSE 0 END;
  UPDATE legal_lead SET lim_note = CASE claim_kind
      WHEN 'trespass' THEN 'Trespass or conversion of minerals: 2 years (Tex. Civ. Prac. & Rem. Code §16.003). Each month''s taking is its own claim, so production before '
           || to_char(lim_window_from, 'Mon YYYY') || ' is likely out of reach unless the discovery rule or fraudulent concealment applies; courts apply both narrowly where the facts are in the public record.'
      WHEN 'accounting' THEN 'An unleased co-tenant''s claim is an accounting for its share of production, not trespass. The period depends on how counsel frames it (2 years as conversion, up to 4 as a debt); the window here uses 2 years to stay conservative.'
      WHEN 'royalty' THEN 'Royalty owed under the lease is a contract claim: 4 years, each payment its own claim, so payments before ' || to_char(lim_window_from, 'Mon YYYY')
           || ' are likely out of reach. Royalty owners are expected to check their own payments, so the discovery rule rarely helps (Shell Oil v. Ross, Tex. 2011).'
      ELSE CASE WHEN coalesce(stake_boe_12, 0) > 0
                THEN 'The production is measured in the other lead on this tract; this lead is the unreleased lease, a cloud on title cleared by a demand that the lessee record a release or a suit to quiet title, which has no limitations period of its own.'
                ELSE 'No production from the part in question: this is a cloud on title, cleared by a demand that the lessee record a release or a suit to quiet title. No money claim is running.' END END
    || CASE WHEN lim_years IS NOT NULL AND years_at_issue < lim_years AND at_issue_since IS NOT NULL
            THEN ' Nothing has aged out yet; the first month drops out of the window in ' || to_char(at_issue_since + make_interval(years => lim_years), 'Mon YYYY') || '.'
            ELSE '' END;

  -- 4 bad-faith signals: a producer with no reasonable basis to believe it had title gets no credit for its costs
  UPDATE legal_lead l SET bad_faith_signals = array_remove(ARRAY[
      CASE WHEN EXISTS (SELECT 1 FROM jsonb_array_elements(coalesce(l.evidence, '[]')) e
                        WHERE e->>'kind' = 'release' AND (e->>'date')::date < l.prod_start)
           THEN 'A release of the lease was of record before the producing well was completed (' || to_char(l.prod_start, 'Mon YYYY') || ').' END,
      CASE WHEN l.key_date_label LIKE '%lessor leased again%' AND l.key_date < l.prod_start
           THEN 'The mineral owner had leased to someone else of record (' || to_char(l.key_date, 'Mon YYYY') || ') before the well was completed.' END,
      CASE WHEN l.lead_type = 'PUGH_ACREAGE_PRODUCED'
           THEN 'The clause that released this land is in the lessee''s own recorded lease, and the well came after the release date.' END,
      CASE WHEN l.lead_type = 'DEPTH_PRODUCED'
           THEN 'The depth limit is written in the lessee''s own recorded lease.' END,
      CASE WHEN l.lead_type = 'LESSOR_NOT_OWNER' AND EXISTS (SELECT 1 FROM jsonb_array_elements(coalesce(l.evidence, '[]')) e
                        WHERE e->>'kind' IN ('deed_out', 'heirship') AND (e->>'date')::date < l.lease_date)
           THEN 'The deed or heirship filing showing the signer could not lease was of record before the lease was taken.' END,
      CASE WHEN l.key_date_label LIKE '%no well by the end of the term%' AND l.prod_start > l.key_date
           THEN 'No well was completed on the lease''s lands before its term ended, a fact the lessee''s own drilling records show.' END], NULL)
  WHERE l.claim_kind = 'trespass';
  UPDATE legal_lead SET law_notes = array_append(law_notes, (CASE WHEN cardinality(bad_faith_signals) > 0
      THEN 'Good faith is a fact question: a producer that honestly and reasonably believed it held title recovers its drilling and operating costs; one that did not, does not (Mecom; Hunt v. HNG). The net figure assumes good faith; the bad-faith figure gives no cost credit.'
      ELSE 'The value shown assumes the producer acted in good faith and recovers its reasonable drilling and operating costs (Mecom).' END)::text)
  WHERE claim_kind = 'trespass';

  -- 2 adverse possession: years of production under an ended lease
  UPDATE legal_lead SET ap_years = years_at_issue
  WHERE claim_kind = 'trespass' AND prod_start IS NOT NULL;
  UPDATE legal_lead SET
      ap_warning = CASE WHEN ap_years >= 10
            THEN 'Production has continued about ' || round(ap_years) || ' years since ' || to_char(at_issue_since, 'Mon YYYY')
                 || '. Under Natural Gas Pipeline Co. v. Pool (Tex. 2003), open, continuous production under an ended lease can ripen into title by adverse possession (10-year statute, §16.026). Counsel should test this first; if it ripened, the claim to this production may be gone.'
            ELSE 'Production has continued about ' || round(ap_years) || ' years since ' || to_char(at_issue_since, 'Mon YYYY')
                 || '; the 10-year adverse possession period (Natural Gas Pipeline Co. v. Pool) would run about ' || to_char(at_issue_since + interval '10 years', 'Mon YYYY') || '.' END,
      confidence = CASE WHEN ap_years >= 10 THEN legal_conf_cap(confidence, 'medium') ELSE confidence END
  WHERE ap_years >= apw;

  -- 1 cessation and term-end wording
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('Cessation is judged on both prongs of the paying-quantities test: whether production over a reasonable period paid a profit over operating costs, and whether a prudent operator would have kept producing (Clifton v. Koontz; Garcia v. King). A short stoppage for a cause like a mechanical failure may be a temporary cessation that does not end the lease.')::text),
      confidence = legal_conf_cap(confidence, 'medium')
  WHERE key_date_label LIKE '%production stopped%';
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The habendum reads "capable of production": a well able to produce in paying quantities keeps the lease even with no sales (Anadarko v. Thompson). The RRC reports show sales, not capability.')::text),
      confidence = legal_conf_cap(confidence, 'low')
  WHERE key_date_label LIKE '%production stopped%' AND (lease_wording->>'capable_of')::boolean;
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The lease has a shut-in clause: timely shut-in royalty payments would keep it alive through the stoppage. Ask whether any were tendered.')::text),
      confidence = legal_conf_cap(confidence, 'low')
  WHERE key_date_label LIKE '%production stopped%' AND (lease_wording->>'shut_in')::boolean;
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The lease has an operations clause: drilling or reworking begun within its allowed time, which RRC reports do not show, would keep it alive.')::text),
      confidence = legal_conf_cap(confidence, 'medium')
  WHERE (key_date_label LIKE '%production stopped%' OR key_date_label LIKE '%no well by the end of the term%')
    AND (lease_wording->>'operations')::boolean;

  -- 3 retained acreage
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The clause measures retained acreage by RRC proration or spacing units. Under Endeavor Energy v. Discovery Operating (Tex. 2018, Martin County), what each well kept is the acreage its proration unit took, so pull the P-15 / P-16 and plats filed for each well before the deadline.')::text),
      confidence = legal_conf_cap(confidence, 'medium')
  WHERE lead_type = 'PUGH_ACREAGE_PRODUCED' AND lease_wording->>'retained_basis' = 'rrc_proration';
  UPDATE legal_lead SET
      law_notes = array_append(law_notes, ('The clause keeps a fixed ' || coalesce((lease_wording->>'retained_acres') || ' acres', 'acreage') || ' around each well. A timely well on other land under the same lease could have kept part of this tract; map each retained tract before relying on the lead.')::text)
  WHERE lead_type = 'PUGH_ACREAGE_PRODUCED' AND lease_wording->>'retained_basis' = 'fixed_acres';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Land a Pugh or retained-acreage clause released is unleased: later production from it without a new lease is a trespass claim for the owner, and the clause''s own words decide what was released.')::text)
  WHERE lead_type = 'PUGH_ACREAGE_PRODUCED';

  -- 5 pooling
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A lessee can pool only as the lease allows (Tichacek; Southland Royalty). Where the pooling fails, the lessor is still owed royalty under the lease on production from its own land (Samson v. T.S. Reed), which is what the stake measures. '
      || 'A lessor who accepted royalty computed on the unit, or signed a unit division order, may have ratified the pooling by conduct. The record cannot show this: ask for the payment history before treating the lead as open.')::text)
  WHERE lead_type = 'POOLED_NO_CLAUSE';

  -- lessor not owner
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A lease passes only what the signer owned when signing: from someone who had conveyed out, or had died, it passes nothing, and the true owner is unleased as to that interest. If the signer still owned a share, the lessee holds that share and is a co-tenant of the rest (Cox v. Davison).')::text)
  WHERE lead_type = 'LESSOR_NOT_OWNER';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A representative binds an estate, trust or principal only within the authority held on the date signed; authority on file with a probate court or in an unrecorded trust can still be valid, and the beneficiaries can ratify.')::text)
  WHERE lead_type = 'LESSOR_NOT_OWNER' AND evidence @> '[{"kind": "authority"}]';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Title the signer acquired after signing may pass to the lessee under the lease''s warranty (after-acquired title, estoppel by deed); read the granting and warranty clauses.')::text)
  WHERE lead_type = 'LESSOR_NOT_OWNER' AND evidence @> '[{"kind": "deed_in"}]';

  -- co-tenants, depth, royalty wording
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('A co-tenant may produce without the others'' consent, but must account to each unleased co-tenant for its share of production value, less the reasonable costs of producing it (Cox v. Davison). The net figure is for the whole tract; scale it by the owners'' fractions.')::text)
  WHERE lead_type = 'COTENANT_PRODUCED';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Depths a lease released or never granted are unleased: production from them without a lease covering those depths is a trespass claim for the mineral owner, measured like any other.')::text)
  WHERE lead_type = 'DEPTH_PRODUCED';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('Cost-free wording does not override a royalty valued at the well (Heritage Resources v. NationsBank); it can bar post-production deductions where the clause values the royalty on gross proceeds or at the point of sale (Chesapeake v. Hyder; BlueStone v. Randle). The stake assumes ' || round(ded * 100) || '% of royalty value is being deducted.')::text)
  WHERE lead_type = 'ROYALTY_REVIEW';
  UPDATE legal_lead SET law_notes = array_append(law_notes, ('With no production from the lease''s land, the ended lease is a cloud on title rather than a money claim. The owner can demand that the lessee record a release.')::text)
  WHERE claim_kind = 'title' AND coalesce(stake_boe_12, 0) = 0;
END $$;

-- ------------------------------------------------------------------ score
-- refine first (law notes, confidence caps, net value), then score on net value inside the limitations window
DROP FUNCTION IF EXISTS legal_lead_rescore();
CREATE OR REPLACE FUNCTION legal_lead_rescore() RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  PERFORM legal_lead_refine();
  WITH p AS (
      SELECT lead_id,
             percent_rank() OVER (PARTITION BY lead_type ORDER BY coalesce(stake_net_usd, 0), coalesce(stake_boe_12, 0)) AS s_stake,
             CASE confidence WHEN 'high' THEN 1 WHEN 'medium' THEN 0.6 WHEN 'low' THEN 0.3 ELSE 0.2 END AS s_conf,
             CASE WHEN key_date IS NULL THEN 0.3 ELSE least(1, greatest(0, 1 - (current_date - key_date) / 3650.0)) END AS s_recent
      FROM legal_lead)
  UPDATE legal_lead l SET score = round(100 * (0.45 * p.s_conf + 0.35 * p.s_stake + 0.20 * p.s_recent)
                                       * CASE WHEN l.explained_by IS NOT NULL THEN 0.35 ELSE 1 END)
  FROM p WHERE p.lead_id = l.lead_id;
END $$;
SELECT legal_lead_rescore();
ANALYZE legal_lead;

\pset footer off
-- money columns count each tract once per lead type (several leads on one tract share the same production)
SELECT l.county_fips, l.lead_type, count(*) AS leads, count(DISTINCT l.tract_id) AS tracts,
       count(*) FILTER (WHERE l.confidence = 'high') AS high, count(*) FILTER (WHERE l.confidence = 'medium') AS medium,
       max(t.boe) AS stake_boe_12_tracts, max(t.usd) AS net_usd_tracts, max(l.score) AS top_score
FROM legal_lead l
JOIN (SELECT county_fips, lead_type, round(sum(b)) AS boe, round(sum(u)) AS usd FROM
        (SELECT county_fips, lead_type, tract_id, max(stake_boe_12) AS b, max(stake_net_usd) AS u FROM legal_lead GROUP BY 1, 2, 3) x
      GROUP BY 1, 2) t ON t.county_fips = l.county_fips AND t.lead_type = l.lead_type
GROUP BY 1, 2 ORDER BY 1, 2;
SELECT lead_type, abstract_label, score, confidence, left(headline, 70) AS headline, cite, key_date
FROM (SELECT *, row_number() OVER (PARTITION BY lead_type ORDER BY score DESC) rn FROM legal_lead) x WHERE rn <= 3 ORDER BY lead_type, score DESC;
-- how many leads records on file likely answer, by type and by which record
SELECT lead_type, count(*) AS explained,
       count(*) FILTER (WHERE explained_by @> '[{"kind": "ratification"}]') AS by_ratification,
       count(*) FILTER (WHERE explained_by @> '[{"kind": "appraisal_roll"}]') AS by_appraisal_roll
FROM legal_lead WHERE explained_by IS NOT NULL GROUP BY 1 ORDER BY 1;
