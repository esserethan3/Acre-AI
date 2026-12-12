-- 060_lease_rule.sql — royalty and depth terms parsed from each recorded lease (pipeline/lease_rule_parse.py).
-- One row per lease in lease_terms. Every depth or royalty figure the app shows for a lease comes from here,
-- with the clause quoted. Nothing is assumed: a lease whose clause could not be parsed says so (depth_status).
\set ON_ERROR_STOP on
CREATE TABLE IF NOT EXISTS lease_rule (
    instrument_id     bigint PRIMARY KEY,
    county_fips       text,
    roy_text          text,     -- royalty as the reader extracted it
    roy_main          numeric,  -- the lease's stated royalty (first rate, before any "additional ... if pooled")
    roy_min           numeric, roy_max numeric, roy_oil numeric, roy_gas numeric,
    roy_note          text,     -- several rates / varies by formation / pooling add-on
    grant_top_ft      integer,  -- lease covers only depths below this
    grant_bottom_ft   integer,  -- lease covers only depths down to this
    grant_top_fm      text, grant_bottom_fm text,   -- same, by formation ("base spraberry")
    grant_quote       text,
    sev_ref           text,     -- depth clause measured from: perforation / producing_formation / formation_penetrated / depth_drilled
    sev_base          boolean,  -- measured from the BASE of that formation
    sev_strat         boolean,  -- "stratigraphic equivalent"
    sev_offset_ft     integer,  -- feet below the reference that stay held (0 = to the reference itself)
    sev_offset_stated boolean,  -- false when the offset was inferred from wording ("to the base of the deepest formation")
    sev_quote         text,     -- the clause, as read
    sev_source        text,     -- reader (lease_terms.depth_terms) or ocr (lease text)
    sev_conf          text,     -- high: reference and footage stated; medium: footage inferred; low: reference only
    depth_status      text,     -- none / granted / severance / both / present_unparsed
    parsed_at         timestamptz DEFAULT now()
);
-- v2 (rule_version 2026-11-05.1): when the depth clause applies, savings clauses, and the rules that fired
ALTER TABLE lease_rule
    ADD COLUMN IF NOT EXISTS sev_trigger       text,     -- primary_term / end_of_cd / later_of_term_or_cd / years_after_term / years_after_date / unstated
    ADD COLUMN IF NOT EXISTS sev_trigger_years numeric,
    ADD COLUMN IF NOT EXISTS sev_trigger_quote text,
    ADD COLUMN IF NOT EXISTS cd_clause         boolean,  -- continuous development / drilling program clause (null = not found, not "absent")
    ADD COLUMN IF NOT EXISTS cd_days           integer,  -- days allowed between wells
    ADD COLUMN IF NOT EXISTS ops_clause        boolean,  -- continuous operations at the end of the term
    ADD COLUMN IF NOT EXISTS ops_days          integer,
    ADD COLUMN IF NOT EXISTS shut_in           boolean,
    ADD COLUMN IF NOT EXISTS cess_days         integer,  -- days allowed to restore production after it ceases
    ADD COLUMN IF NOT EXISTS savings_src       text,     -- reader / ocr / ocr+reader
    ADD COLUMN IF NOT EXISTS rule_ids          text,     -- ids from the rules library (pipeline/lease_rule_parse.RULES)
    ADD COLUMN IF NOT EXISTS rule_version      text;
-- every earlier reading, kept when the parser is re-run (newest first per lease)
CREATE TABLE IF NOT EXISTS lease_rule_hist (archived_at timestamptz, LIKE lease_rule);
ALTER TABLE lease_rule_hist
    ADD COLUMN IF NOT EXISTS sev_trigger text, ADD COLUMN IF NOT EXISTS sev_trigger_years numeric, ADD COLUMN IF NOT EXISTS sev_trigger_quote text,
    ADD COLUMN IF NOT EXISTS cd_clause boolean, ADD COLUMN IF NOT EXISTS cd_days integer, ADD COLUMN IF NOT EXISTS ops_clause boolean,
    ADD COLUMN IF NOT EXISTS ops_days integer, ADD COLUMN IF NOT EXISTS shut_in boolean, ADD COLUMN IF NOT EXISTS cess_days integer,
    ADD COLUMN IF NOT EXISTS savings_src text, ADD COLUMN IF NOT EXISTS rule_ids text, ADD COLUMN IF NOT EXISTS rule_version text;
CREATE INDEX IF NOT EXISTS lease_rule_hist_iid ON lease_rule_hist (instrument_id, archived_at DESC);
CREATE TABLE IF NOT EXISTS depth_rule_run (rule_version text, county_fips text, run_at timestamptz DEFAULT now(), leases integer, changed integer);
-- leases whose depth reading changed since the previous run, and how
CREATE OR REPLACE VIEW v_lease_rule_change AS
SELECT r.instrument_id, r.county_fips, h.rule_version AS old_version, r.rule_version AS new_version,
       concat_ws('; ',
         CASE WHEN r.depth_status IS DISTINCT FROM h.depth_status THEN 'depth status ' || coalesce(h.depth_status, '-') || ' -> ' || coalesce(r.depth_status, '-') END,
         CASE WHEN r.sev_ref IS DISTINCT FROM h.sev_ref THEN 'reference ' || coalesce(h.sev_ref, '-') || ' -> ' || coalesce(r.sev_ref, '-') END,
         CASE WHEN r.sev_offset_ft IS DISTINCT FROM h.sev_offset_ft THEN 'offset ' || coalesce(h.sev_offset_ft::text, '-') || ' -> ' || coalesce(r.sev_offset_ft::text, '-') END,
         CASE WHEN r.grant_top_ft IS DISTINCT FROM h.grant_top_ft OR r.grant_bottom_ft IS DISTINCT FROM h.grant_bottom_ft
                   OR r.grant_top_fm IS DISTINCT FROM h.grant_top_fm OR r.grant_bottom_fm IS DISTINCT FROM h.grant_bottom_fm THEN 'granted depths changed' END,
         CASE WHEN r.roy_main IS DISTINCT FROM h.roy_main THEN 'royalty ' || coalesce(h.roy_main::text, '-') || ' -> ' || coalesce(r.roy_main::text, '-') END,
         CASE WHEN r.sev_trigger IS DISTINCT FROM h.sev_trigger THEN 'timing ' || coalesce(h.sev_trigger, '-') || ' -> ' || coalesce(r.sev_trigger, '-') END) AS change
FROM lease_rule r
JOIN LATERAL (SELECT * FROM lease_rule_hist h WHERE h.instrument_id = r.instrument_id ORDER BY archived_at DESC LIMIT 1) h ON true
WHERE (r.depth_status, r.sev_ref, r.sev_offset_ft, r.grant_top_ft, r.grant_bottom_ft, r.grant_top_fm, r.grant_bottom_fm, r.roy_main, r.sev_trigger)
      IS DISTINCT FROM (h.depth_status, h.sev_ref, h.sev_offset_ft, h.grant_top_ft, h.grant_bottom_ft, h.grant_top_fm, h.grant_bottom_fm, h.roy_main, h.sev_trigger);
-- load (pipeline/lease_rule_stage.py runs everything above this line, then loads one county itself)
INSERT INTO lease_rule_hist SELECT now(), * FROM lease_rule;
TRUNCATE lease_rule;
\copy lease_rule (instrument_id, county_fips, roy_text, roy_main, roy_min, roy_max, roy_oil, roy_gas, roy_note, grant_top_ft, grant_bottom_ft, grant_top_fm, grant_bottom_fm, grant_quote, sev_ref, sev_base, sev_strat, sev_offset_ft, sev_offset_stated, sev_quote, sev_source, sev_conf, depth_status, sev_trigger, sev_trigger_years, sev_trigger_quote, cd_clause, cd_days, ops_clause, ops_days, shut_in, cess_days, savings_src, rule_ids, rule_version) FROM '/q/lease_rule_out.tsv' WITH (FORMAT csv, DELIMITER E'\t', HEADER, NULL '')
ANALYZE lease_rule;
INSERT INTO depth_rule_run (rule_version, county_fips, leases, changed)
SELECT r.rule_version, r.county_fips, count(*), (SELECT count(*) FROM v_lease_rule_change c WHERE c.county_fips = r.county_fips)
FROM lease_rule r GROUP BY 1, 2;
SELECT * FROM depth_rule_run ORDER BY run_at DESC LIMIT 6;
SELECT county_fips, sev_trigger, count(*) FROM lease_rule WHERE sev_ref IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 3 DESC;
SELECT county_fips, count(*) FILTER (WHERE cd_clause) cd, count(cd_days) cd_days, count(*) FILTER (WHERE ops_clause) ops,
       count(*) FILTER (WHERE shut_in) shut_in, count(cess_days) cess FROM lease_rule GROUP BY 1;
SELECT county_fips, depth_status, count(*) FROM lease_rule GROUP BY 1, 2 ORDER BY 1, 2;
SELECT county_fips, count(*) leases, count(roy_main) with_royalty, count(*) FILTER (WHERE sev_conf = 'high') sev_high,
       count(*) FILTER (WHERE sev_conf = 'medium') sev_med, count(*) FILTER (WHERE sev_conf = 'low') sev_low FROM lease_rule GROUP BY 1;
