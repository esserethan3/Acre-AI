-- Leases found for tracts the 1993+ index never linked (see claude/hbp-martin.md):
--   pre93_lease        leases (mostly pre-1993) found by following citations in later
--                      assignments, releases and pooling designations, read from the
--                      DR / OGL / OPR page images
--   pre93_lease_tract  which tracts each one covers (as read from the lease)
--   lease_tract_extra  1993+ leases in lease_terms whose index legal never linked to
--                      the tract, found by section/block text or lessor surname search
-- 030b_lease_verdict.sql scores all three sources together.
\set ON_ERROR_STOP on
CREATE TABLE IF NOT EXISTS pre93_lease (
    cite text PRIMARY KEY, series text, vol integer, page integer, doc_kind text,
    recorded_date date, lease_date date, lessors text, lessee text, lands text, gross_acres numeric,
    primary_term_years numeric, extension_option_years numeric, royalty text,
    shut_in_clause boolean, shut_in_terms text, cessation_days numeric,
    pugh_clause boolean, pugh_terms text, depth_clause boolean, depth_terms text,
    retained_acreage boolean, retained_terms text, continuous_development boolean, cd_terms text,
    pooling_allowed boolean, pooling_terms text, granted_depths text, refers_to text,
    other_key_terms text, confidence text, notes text,
    term_end date, term_end_max date, is_top_lease boolean
);
CREATE TABLE IF NOT EXISTS pre93_lease_tract (cite text, abstract_label text, tract_id bigint, PRIMARY KEY (cite, abstract_label));
CREATE TABLE IF NOT EXISTS lease_tract_extra (instrument_id bigint, tract_id bigint, how text, PRIMARY KEY (instrument_id, tract_id));
CREATE TEMP TABLE _pl (LIKE pre93_lease);
ALTER TABLE _pl DROP COLUMN term_end, DROP COLUMN term_end_max, DROP COLUMN is_top_lease;
CREATE TEMP TABLE _plt (cite text, abstract_label text);
