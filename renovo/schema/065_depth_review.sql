-- 065_depth_review.sql — reviewer overrides, the depth exception queue, and well elevations for subsea depths.
-- Folds the Renovo Atlas v0.4 review points into the lease depth engine (lease_rule, schema/060; Pay zones API).
--   lease_depth_override  a landman's reading of a lease's depth limit. It takes priority over the parser
--                         in the app; the parsed reading stays in lease_rule. Retire a row to undo it.
--   v_depth_exception     live leases whose depth limit the app cannot compute from the text read,
--                         one row per lease x tract x reason, minus leases with an active override.
--   wb_elev               each wellbore's reported elevation and datum (RRC Full Wellbore, W-2/G-1 filings),
--                         so depths can also be shown subsea (TVDSS = elevation - TVD).
\set ON_ERROR_STOP on
SET max_parallel_workers_per_gather = 0;

CREATE TABLE IF NOT EXISTS lease_depth_override (
    id              serial PRIMARY KEY,
    instrument_id   bigint,           -- the lease (OPR instrument), or
    cite            text,             -- its cite (pre-1993 DR/OGL leases without an instrument row)
    tract_id        integer,          -- null = every tract the lease covers
    limit_kind      text NOT NULL CHECK (limit_kind IN ('severance', 'granted_bottom', 'granted_top', 'no_limit', 'not_effective')),
    line_ft         integer,          -- reviewer's depth (TVD from the surface), or
    line_fm         text,             -- a formation edge, e.g. 'base Wolfcamp B'
    ref             text,             -- for severance: perforation / producing_formation / formation_penetrated / depth_drilled
    offset_ft       integer,
    strat           boolean,          -- follows the stratigraphic equivalent across the tract
    effective_date  date,             -- when the limit takes effect (null = reviewer did not decide)
    note            text NOT NULL,    -- why: the clause as the reviewer reads it
    reviewer        text NOT NULL,
    created_at      timestamptz DEFAULT now(),
    retired_at      timestamptz,
    retired_by      text,
    CHECK (instrument_id IS NOT NULL OR cite IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS lease_depth_override_iid ON lease_depth_override (instrument_id) WHERE retired_at IS NULL;
CREATE INDEX IF NOT EXISTS lease_depth_override_cite ON lease_depth_override (cite) WHERE retired_at IS NULL;

DROP VIEW IF EXISTS v_depth_exception;
CREATE VIEW v_depth_exception AS
WITH live AS (
    SELECT r.tract_id, r.instrument_id, r.cite, r.verdict, r.lease_date, r.lessors, r.lessee, r.depth_clause
    FROM hbp_lease_read r
    WHERE coalesce(r.verdict, '') NOT IN ('LIKELY_TERMINATED', 'PUGH_RELEASED', 'RELEASED', 'AMENDMENT'))
SELECT l.tract_id, t.abstract_label, t.county_fips, l.instrument_id, l.cite, l.verdict, l.lease_date, l.lessors, l.lessee,
       lr.depth_status, lr.sev_ref, lr.sev_offset_ft, lr.sev_conf, lr.sev_trigger, lr.cd_days, lr.rule_ids,
       coalesce(lr.sev_quote, lr.grant_quote) AS quote, x.reason, x.detail,
       CASE WHEN x.reason IN ('timing_unstated', 'footage_inferred') THEN 'confirm' ELSE 'blocks' END AS severity
FROM live l
JOIN survey_tract t ON t.id = l.tract_id
LEFT JOIN lease_rule lr ON lr.instrument_id = l.instrument_id
CROSS JOIN LATERAL (VALUES
    (CASE WHEN lr.depth_status = 'present_unparsed' OR (lr.instrument_id IS NULL AND l.depth_clause) THEN 'clause_unparsed' END,
     'A depth clause is present, but its wording could not be parsed. Read the lease and enter the limit.'),
    (CASE WHEN lr.sev_ref IS NOT NULL AND lr.sev_offset_ft IS NULL THEN 'footage_not_stated' END,
     'Measured from the ' || replace(coalesce(lr.sev_ref, ''), '_', ' ') || ', but the footage below it is not in the text read.'),
    (CASE WHEN lr.sev_ref IS NOT NULL AND lr.sev_offset_ft = 0 AND NOT coalesce(lr.sev_offset_stated, false) THEN 'footage_inferred' END,
     'No footage stated; read as "to the base of the deepest ..." (0 ft). Confirm.'),
    (CASE WHEN lr.depth_status = 'both' THEN 'grant_and_severance' END,
     'The lease limits the granted depths and also has a severance clause. Confirm which governs.'),
    (CASE WHEN lr.sev_trigger IN ('end_of_cd', 'later_of_term_or_cd') AND lr.cd_days IS NULL THEN 'cd_period_unread' END,
     'The depth clause waits for continuous development to end, but the days allowed between wells were not read.'),
    (CASE WHEN lr.sev_ref IS NOT NULL AND lr.sev_trigger = 'unstated' THEN 'timing_unstated' END,
     'When the depth clause takes effect is not in the text read; the app assumes the end of the primary term.')
) x(reason, detail)
WHERE x.reason IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM lease_depth_override o
                  WHERE o.retired_at IS NULL AND (o.instrument_id = l.instrument_id OR (o.cite IS NOT NULL AND o.cite = l.cite))
                    AND (o.tract_id IS NULL OR o.tract_id = l.tract_id));

-- well elevations (W-2 / G-1 filings): prefer a ground-level datum, then the latest filing
\if :{?skip_elev}
\else
CREATE TEMP TABLE _wf (api10 text, compl_seq text, file_key text, file_date text, w2g1_date text, compl_date text,
                       drl_compl_date text, plugback_depth numeric, elevation numeric, elev_code text);
\copy _wf FROM PROGRAM 'gunzip -c /schema/_pz_load/wb_filing.csv.gz' WITH (FORMAT csv, HEADER true)
DROP TABLE IF EXISTS wb_elev;
CREATE TABLE wb_elev AS
SELECT DISTINCT ON (substr(api10, 3, 8)) substr(api10, 3, 8) AS api8, elevation, upper(nullif(trim(elev_code), '')) AS elev_code
FROM _wf WHERE elevation BETWEEN 500 AND 6000
ORDER BY substr(api10, 3, 8), (upper(trim(coalesce(elev_code, ''))) IN ('GL', 'GR')) DESC, (nullif(trim(elev_code), '') IS NOT NULL) DESC, file_date DESC;
CREATE INDEX ON wb_elev (api8);
ANALYZE wb_elev;
\endif

\pset footer off
SELECT elev_code, count(*) wells, round(avg(elevation)) avg_elev FROM wb_elev GROUP BY 1 ORDER BY 2 DESC LIMIT 8;
SELECT county_fips, severity, reason, count(*) rows, count(DISTINCT coalesce(instrument_id::text, cite)) leases
FROM v_depth_exception GROUP BY 1, 2, 3 ORDER BY 1, 2, 4 DESC;
