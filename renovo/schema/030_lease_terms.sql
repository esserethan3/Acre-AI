-- Recorded lease terms (abstracted from the OPR images) and what they mean for
-- held-by-production. Run after 029_hbp.sql:
--
--   docker exec permian-db psql -U permian -d permian -f /schema/_lease_terms/_load.sql
--
-- lease_terms: one row per abstracted instrument (lease, memorandum, amendment ...),
--   from the first-pass reading of the 988 leases and memoranda on Martin tracts
--   that are not firmly held (fragile, vertical-only, shut-in, lapsed, no production).
-- hbp_lease_read: one row per lease x tract it covers, with a verdict:
--   PRIMARY_TERM       still inside its primary term
--   OPTION_WINDOW      past the primary term but inside the lessee's extension option
--   TOP_LEASE          a top lease; only matters if the base lease ends
--   HELD               past term, tract producing, no Pugh/depth clause read
--   HELD_PUGH          past term, tract producing, but a Pugh / retained-acreage clause
--                      limits what production holds (only producing or pooled units)
--   HELD_DEPTH         past term, tract producing, depth clause releases deeper rights
--   SHUT_IN_ROYALTY    tract has only shut-in wells; lease has a shut-in clause
--   CESSATION_WINDOW   production stopped, still within the lease's cessation days
--   LIKELY_TERMINATED  past term, and production / shut-in / cessation does not save it
--   TERMS_UNKNOWN      a memorandum that does not state the clause that decides it
-- A screen, not a title opinion: the verdict looks at the tract's wells, not at
-- whether a producing well is on this lease's own acreage or in a unit including it.

\set ON_ERROR_STOP on
SET max_parallel_workers_per_gather = 0;

CREATE TABLE IF NOT EXISTS lease_terms (
    instrument_id bigint PRIMARY KEY,
    doc_kind text, form text, lease_date date, lessors text, lessee text, lands text,
    gross_acres numeric, primary_term_years numeric, extension_option_years numeric, royalty text,
    shut_in_clause boolean, shut_in_terms text, cessation_days numeric,
    pugh_clause boolean, pugh_terms text, depth_clause boolean, depth_terms text,
    retained_acreage boolean, retained_terms text, continuous_development boolean, cd_terms text,
    pooling_allowed boolean, pooling_terms text, granted_depths text, other_key_terms text,
    confidence text, notes text,
    term_end date, term_end_max date, is_top_lease boolean,
    source text DEFAULT 'ocr+reader 2026-10'
);
CREATE TABLE IF NOT EXISTS stage_lease_terms (LIKE lease_terms INCLUDING DEFAULTS);
ALTER TABLE stage_lease_terms DROP COLUMN IF EXISTS term_end, DROP COLUMN IF EXISTS term_end_max,
                              DROP COLUMN IF EXISTS is_top_lease, DROP COLUMN IF EXISTS source;
