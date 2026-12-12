-- Merge stage_lease_terms into lease_terms and score each lease against the
-- tract's production (see 030_lease_terms.sql for the verdicts).
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48317
\endif

SET max_parallel_workers_per_gather = 0;

INSERT INTO lease_terms (instrument_id, doc_kind, form, lease_date, lessors, lessee, lands, gross_acres,
       primary_term_years, extension_option_years, royalty, shut_in_clause, shut_in_terms, cessation_days,
       pugh_clause, pugh_terms, depth_clause, depth_terms, retained_acreage, retained_terms,
       continuous_development, cd_terms, pooling_allowed, pooling_terms, granted_depths, other_key_terms,
       confidence, notes)
SELECT instrument_id, doc_kind, form, lease_date, lessors, lessee, lands, gross_acres,
       primary_term_years, extension_option_years, royalty, shut_in_clause, shut_in_terms, cessation_days,
       pugh_clause, pugh_terms, depth_clause, depth_terms, retained_acreage, retained_terms,
       continuous_development, cd_terms, pooling_allowed, pooling_terms, granted_depths, other_key_terms,
       confidence, notes
FROM   stage_lease_terms
ON CONFLICT (instrument_id) DO UPDATE SET
       doc_kind = EXCLUDED.doc_kind, form = EXCLUDED.form, lease_date = EXCLUDED.lease_date,
       lessors = EXCLUDED.lessors, lessee = EXCLUDED.lessee, lands = EXCLUDED.lands,
       gross_acres = EXCLUDED.gross_acres, primary_term_years = EXCLUDED.primary_term_years,
       extension_option_years = EXCLUDED.extension_option_years, royalty = EXCLUDED.royalty,
       shut_in_clause = EXCLUDED.shut_in_clause, shut_in_terms = EXCLUDED.shut_in_terms,
       cessation_days = EXCLUDED.cessation_days, pugh_clause = EXCLUDED.pugh_clause,
       pugh_terms = EXCLUDED.pugh_terms, depth_clause = EXCLUDED.depth_clause,
       depth_terms = EXCLUDED.depth_terms, retained_acreage = EXCLUDED.retained_acreage,
       retained_terms = EXCLUDED.retained_terms, continuous_development = EXCLUDED.continuous_development,
       cd_terms = EXCLUDED.cd_terms, pooling_allowed = EXCLUDED.pooling_allowed,
       pooling_terms = EXCLUDED.pooling_terms, granted_depths = EXCLUDED.granted_depths,
       other_key_terms = EXCLUDED.other_key_terms, confidence = EXCLUDED.confidence, notes = EXCLUDED.notes;

-- term ends; a lease with no date of its own runs from its instrument date, then its recording date
UPDATE lease_terms t
SET    term_end     = (coalesce(t.lease_date, i.instrument_date, i.recorded_date)
                       + make_interval(months => round(t.primary_term_years * 12)::int))::date,
       term_end_max = (coalesce(t.lease_date, i.instrument_date, i.recorded_date)
                       + make_interval(months => round((t.primary_term_years + coalesce(t.extension_option_years, 0)) * 12)::int))::date,
       is_top_lease = coalesce(t.other_key_terms, '') || ' ' || coalesce(t.notes, '') || ' ' || coalesce(t.form, '')
                      ~* '\mtop[- ]?lease'
FROM   instrument i
WHERE  i.id = t.instrument_id;
UPDATE lease_terms SET is_top_lease = coalesce(is_top_lease, false);

-- verdicts, per lease x tract
-- Rebuilt for THIS county only (:county). It used to drop and rebuild the whole table, which wiped other counties'
-- 062 evidence (verdict_basis) and reverted their verdicts; and v_depth_exception (065) depends on the table.
DROP TABLE IF EXISTS _hlr;
CREATE TEMP TABLE _hlr AS
WITH lt AS (
    SELECT DISTINCT l.tract_id, t.instrument_id, NULL::text AS cite, t.doc_kind, t.lease_date, t.lessors, t.lessee,
           t.lands, t.gross_acres, t.primary_term_years, t.extension_option_years, t.term_end, t.term_end_max,
           t.is_top_lease, t.pugh_clause, t.depth_clause, t.retained_acreage, t.shut_in_clause, t.cessation_days,
           t.continuous_development, t.confidence
    FROM   lease_terms t
    JOIN  (SELECT instrument_id, tract_id FROM instrument_legal WHERE tract_id IS NOT NULL
           UNION SELECT instrument_id, tract_id FROM lease_tract_extra) l ON l.instrument_id = t.instrument_id
    WHERE  t.doc_kind IN ('lease', 'memorandum', 'amendment')
    UNION ALL
    SELECT k.tract_id, NULL::bigint, p.cite, CASE WHEN p.doc_kind = 'lease' THEN 'lease' ELSE 'amendment' END,
           p.lease_date, p.lessors, p.lessee, p.lands, p.gross_acres, p.primary_term_years, p.extension_option_years,
           p.term_end, p.term_end_max, coalesce(p.is_top_lease, false), p.pugh_clause, p.depth_clause,
           p.retained_acreage, p.shut_in_clause, p.cessation_days, p.continuous_development, p.confidence
    FROM   pre93_lease p JOIN pre93_lease_tract k ON k.cite = p.cite
)
SELECT lt.tract_id, lt.instrument_id, lt.cite, lt.doc_kind, lt.lease_date, lt.lessors, lt.lessee, lt.lands,
       lt.gross_acres, lt.primary_term_years, lt.extension_option_years, lt.term_end, lt.term_end_max,
       lt.is_top_lease, lt.pugh_clause, lt.depth_clause, lt.retained_acreage, lt.shut_in_clause,
       lt.cessation_days, lt.continuous_development, lt.confidence,
       h.status AS tract_status, h.hold_strength, h.last_prod,
       CASE
         WHEN lt.is_top_lease                                                  THEN 'TOP_LEASE'
         WHEN lt.term_end IS NULL                                              THEN 'TERMS_UNKNOWN'
         WHEN lt.term_end >= current_date                                      THEN 'PRIMARY_TERM'
         WHEN lt.term_end_max >= current_date                                  THEN 'OPTION_WINDOW'
         WHEN h.status IN ('HBP', 'HBP_UNIT') THEN
              CASE WHEN lt.pugh_clause OR lt.retained_acreage                  THEN 'HELD_PUGH'
                   WHEN lt.depth_clause                                        THEN 'HELD_DEPTH'
                   WHEN lt.doc_kind = 'memorandum' AND lt.pugh_clause IS NULL  THEN 'TERMS_UNKNOWN'
                   ELSE 'HELD' END
         WHEN h.status = 'SHUT_IN' THEN
              CASE WHEN lt.shut_in_clause                                      THEN 'SHUT_IN_ROYALTY'
                   WHEN lt.shut_in_clause IS NULL                              THEN 'TERMS_UNKNOWN'
                   ELSE 'LIKELY_TERMINATED' END
         WHEN h.status IN ('AT_RISK', 'LAPSED') THEN
              CASE WHEN h.last_prod + make_interval(days => coalesce(lt.cessation_days, 90)::int + 30) >= current_date
                                                                               THEN 'CESSATION_WINDOW'
                   ELSE 'LIKELY_TERMINATED' END
         ELSE 'LIKELY_TERMINATED'
       END AS verdict
FROM   lt
JOIN   hbp_tract h ON h.tract_id = lt.tract_id
WHERE  h.county_fips = :'county';
CREATE TABLE IF NOT EXISTS hbp_lease_read AS SELECT * FROM _hlr WHERE false;
DELETE FROM hbp_lease_read r USING survey_tract t WHERE t.id = r.tract_id AND t.county_fips = :'county';
INSERT INTO hbp_lease_read (tract_id, instrument_id, cite, doc_kind, lease_date, lessors, lessee, lands, gross_acres, primary_term_years, extension_option_years, term_end, term_end_max, is_top_lease, pugh_clause, depth_clause, retained_acreage, shut_in_clause, cessation_days, continuous_development, confidence, tract_status, hold_strength, last_prod, verdict)
SELECT tract_id, instrument_id, cite, doc_kind, lease_date, lessors, lessee, lands, gross_acres, primary_term_years, extension_option_years, term_end, term_end_max, is_top_lease, pugh_clause, depth_clause, retained_acreage, shut_in_clause, cessation_days, continuous_development, confidence, tract_status, hold_strength, last_prod, verdict FROM _hlr;
CREATE INDEX IF NOT EXISTS hbp_lease_read_tract_id_idx ON hbp_lease_read (tract_id);

-- 035: a lease past its term is still alive if a well produces anywhere on its lands
-- (lease_producing_well, built from the parsed footprint). Without a Pugh or retained-acreage
-- clause that holds every tract it covers; with one, the non-producing tracts were released.
UPDATE hbp_lease_read r
SET    verdict = CASE WHEN coalesce(r.pugh_clause, false) OR coalesce(r.retained_acreage, false)
                      THEN 'PUGH_RELEASED' ELSE 'HELD_ELSEWHERE' END
WHERE  r.verdict IN ('LIKELY_TERMINATED', 'CESSATION_WINDOW', 'TERMS_UNKNOWN', 'SHUT_IN_ROYALTY')
  AND  r.tract_id IN (SELECT id FROM survey_tract WHERE county_fips = :'county')
  AND  (r.term_end IS NULL OR r.term_end < current_date)
  AND  coalesce(r.lease_date, '1900-01-01') < current_date - interval '3 years'
  AND  EXISTS (SELECT 1 FROM lease_producing_well p
               WHERE p.lease_key = coalesce(r.instrument_id::text, r.cite) AND p.on_tract <> r.tract_id);

-- tract read: the strongest thing the recorded leases say about the tract
ALTER TABLE hbp_tract ADD COLUMN IF NOT EXISTS lease_read text;
ALTER TABLE hbp_tract ADD COLUMN IF NOT EXISTS leases_read integer;
ALTER TABLE hbp_tract ADD COLUMN IF NOT EXISTS term_until date;
UPDATE hbp_tract h SET lease_read = NULL, leases_read = NULL, term_until = NULL
WHERE  h.county_fips = :'county';
UPDATE hbp_tract h
SET    leases_read = r.n,
       term_until  = r.term_until,
       lease_read  = CASE
         WHEN r.term > 0                                        THEN 'LEASED_IN_TERM'
         WHEN h.status IN ('HBP', 'HBP_UNIT') AND r.pugh > 0    THEN 'HELD_PUGH_LIMITED'
         WHEN h.status IN ('HBP', 'HBP_UNIT') AND r.depth > 0   THEN 'HELD_DEPTH_LIMITED'
         WHEN h.status IN ('HBP', 'HBP_UNIT') AND r.held > 0    THEN 'HELD'
         WHEN r.elsewhere > 0                                   THEN 'HELD_BY_LEASE_ELSEWHERE'
         WHEN r.shutin > 0                                      THEN 'SHUT_IN_ROYALTY'
         WHEN r.cess > 0                                        THEN 'CESSATION_WINDOW'
         WHEN r.dead > 0 AND r.top > 0                          THEN 'LIKELY_OPEN_TOP_LEASED'
         WHEN r.dead > 0                                        THEN 'LIKELY_OPEN'
         WHEN r.top > 0                                         THEN 'TOP_LEASED'
         ELSE 'TERMS_UNKNOWN' END
FROM ( SELECT tract_id, count(*) n,
              count(*) FILTER (WHERE verdict IN ('PRIMARY_TERM', 'OPTION_WINDOW')) term,
              max(term_end_max) FILTER (WHERE verdict IN ('PRIMARY_TERM', 'OPTION_WINDOW')) term_until,
              count(*) FILTER (WHERE verdict = 'HELD_PUGH')  pugh,
              count(*) FILTER (WHERE verdict = 'HELD_DEPTH') depth,
              count(*) FILTER (WHERE verdict = 'HELD')       held,
              count(*) FILTER (WHERE verdict = 'SHUT_IN_ROYALTY') shutin,
              count(*) FILTER (WHERE verdict = 'CESSATION_WINDOW') cess,
              count(*) FILTER (WHERE verdict IN ('LIKELY_TERMINATED', 'PUGH_RELEASED')) dead,
              count(*) FILTER (WHERE verdict = 'HELD_ELSEWHERE') elsewhere,
              count(*) FILTER (WHERE verdict = 'TOP_LEASE') top
       FROM hbp_lease_read GROUP BY tract_id) r
WHERE  r.tract_id = h.tract_id;
-- 036: old leases we have not read, seen through the 1993+ index. When assignments, override
-- assignments, ratifications or amendments recorded since 2010 cite a pre-1993 lease (DR/OGL
-- vol/page, or an OPR cite the index cannot resolve), the trade says the lease is believed alive.
-- Its footprint is the tracts those instruments describe; if any of them produces, the others
-- are held too (the A-283 and Sec 44 E/2 pattern), unless a recorded release covers the tract.
DROP TABLE IF EXISTS old_lease_ref;
CREATE TABLE old_lease_ref AS
SELECT r.ref_series || ' ' || r.ref_volume || '/' || r.ref_page AS lease_key, i.id AS instrument_id, i.inst_type,
       i.recorded_date, il.tract_id
FROM   instrument_ref r
JOIN   instrument i ON i.id = r.instrument_id
JOIN   instrument_legal il ON il.instrument_id = i.id AND il.tract_id IS NOT NULL
WHERE  i.county_fips = :'county'
  AND  i.inst_type IN ('ASSIGNMENT', 'ORRI_ASSIGNMENT', 'RATIFICATION', 'LEASE_AMENDMENT', 'LEASE_RELEASE', 'RELEASE')
  AND  i.recorded_date >= '2010-01-01'
  AND  (r.ref_series IN ('DR', 'OGL') OR (r.ref_series = 'OPR' AND r.ref_instrument_id IS NULL));
-- widen each cited legal to every abstract in the described part of the section (the clerk
-- resolves 'NE/4 Sec 44' to one abstract; Sec 44 is split into four)
DROP TABLE IF EXISTS _sec2;
CREATE TEMP TABLE _sec2 AS
SELECT block_key, section, ST_Envelope(ST_Collect(ST_Transform(geom, 3083))) env
FROM survey_tract WHERE county_fips = :'county' AND geom IS NOT NULL AND section IS NOT NULL AND block_key IS NOT NULL GROUP BY 1, 2;
INSERT INTO old_lease_ref (lease_key, instrument_id, inst_type, recorded_date, tract_id)
SELECT DISTINCT o.lease_key, o.instrument_id, o.inst_type, o.recorded_date, t2.id
FROM   old_lease_ref o
JOIN   instrument_legal il ON il.instrument_id = o.instrument_id AND il.tract_id = o.tract_id
JOIN   survey_tract t1 ON t1.id = il.tract_id
JOIN   _sec2 s ON s.block_key = t1.block_key AND s.section = t1.section
JOIN   survey_tract t2 ON t2.county_fips = :'county' AND t2.block_key = t1.block_key AND t2.section = t1.section AND t2.id <> t1.id
WHERE  ST_Area(ST_Intersection(ST_Transform(CASE WHEN ST_IsValid(t2.geom) THEN t2.geom ELSE ST_MakeValid(t2.geom) END, 3083),
               aliquot_box(s.env, upper(regexp_replace(coalesce(il.aliquot, ''), '[^NSEW/24&]', '', 'g')))))
       / NULLIF(ST_Area(ST_Transform(t2.geom, 3083)), 0) > 0.25;
DROP TABLE IF EXISTS old_lease_hold;
CREATE TABLE old_lease_hold AS
WITH fp AS (SELECT lease_key, tract_id, max(recorded_date) last_trade, count(DISTINCT instrument_id) trades
            FROM old_lease_ref WHERE inst_type NOT IN ('LEASE_RELEASE', 'RELEASE') GROUP BY 1, 2),
     rel AS (SELECT DISTINCT lease_key, tract_id FROM old_lease_ref WHERE inst_type IN ('LEASE_RELEASE', 'RELEASE')),
     prod AS (SELECT fp.lease_key, string_agg(DISTINCT t.abstract_label, ', ') producing_tracts, max(fp.last_trade) last_trade
              FROM fp JOIN hbp_tract h ON h.tract_id = fp.tract_id AND h.status IN ('HBP', 'HBP_UNIT')
              JOIN survey_tract t ON t.id = fp.tract_id GROUP BY 1)
SELECT fp.tract_id, fp.lease_key, fp.last_trade, fp.trades, prod.producing_tracts
FROM   fp JOIN prod ON prod.lease_key = fp.lease_key
JOIN   hbp_tract h ON h.tract_id = fp.tract_id
WHERE  h.status NOT IN ('HBP', 'HBP_UNIT')
  AND  fp.last_trade >= '2015-01-01'
  AND  NOT EXISTS (SELECT 1 FROM rel WHERE rel.lease_key = fp.lease_key AND rel.tract_id = fp.tract_id);
UPDATE hbp_tract h SET lease_read = 'HELD_BY_LEASE_ELSEWHERE'
WHERE  h.county_fips = :'county'
  AND  coalesce(h.lease_read, 'NONE') IN ('LIKELY_OPEN', 'LIKELY_OPEN_TOP_LEASED', 'TERMS_UNKNOWN', 'NONE', 'SHUT_IN_ROYALTY', 'CESSATION_WINDOW')
  AND  EXISTS (SELECT 1 FROM old_lease_hold o WHERE o.tract_id = h.tract_id);

-- a tract read as open (or with no lease found) that carries a live or recently drilled permit
-- almost certainly has a lease the index search has not found
UPDATE hbp_tract h SET lease_read = 'PERMITTED_NO_LEASE_FOUND'
WHERE  h.county_fips = :'county'
  AND  coalesce(h.lease_read, 'NONE') IN ('LIKELY_OPEN', 'LIKELY_OPEN_TOP_LEASED', 'TERMS_UNKNOWN', 'NONE')
  AND  h.status NOT IN ('HBP', 'HBP_UNIT')
  AND  EXISTS (SELECT 1 FROM permit p WHERE (p.tract_id = h.tract_id OR p.bhl_tract_id = h.tract_id)
               AND p.state IN ('permitted', 'drilled') AND coalesce(p.issued, p.pmt_issued) >= current_date - interval '2 years');
ANALYZE hbp_tract;

-- report
\pset footer off
SELECT doc_kind, count(*), count(*) FILTER (WHERE term_end IS NOT NULL) with_term,
       count(*) FILTER (WHERE pugh_clause) pugh, count(*) FILTER (WHERE depth_clause) depth,
       count(*) FILTER (WHERE retained_acreage) retained, count(*) FILTER (WHERE shut_in_clause) shut_in,
       count(*) FILTER (WHERE continuous_development) cont_dev, count(*) FILTER (WHERE is_top_lease) top
FROM lease_terms GROUP BY 1 ORDER BY 2 DESC;
SELECT verdict, count(*) lease_tract_rows, count(DISTINCT instrument_id) leases, count(DISTINCT tract_id) tracts
FROM hbp_lease_read GROUP BY 1 ORDER BY 2 DESC;
SELECT h.status, coalesce(h.hold_strength, '-') hold, h.lease_read, count(*) tracts, round(sum(t.acres)) acres
FROM hbp_tract h JOIN survey_tract t ON t.id = h.tract_id
WHERE h.county_fips = :'county' AND (h.status <> 'HBP' OR h.hold_strength IN ('FRAGILE', 'VERTICAL_ONLY'))
GROUP BY 1, 2, 3 ORDER BY 1, 2, 4 DESC;
-- the 65 tracts that had no 1993+ lease linked
SELECT n.abstract_label, n.acres, n.status, coalesce(n.hold_strength,'') hold, coalesce(h.lease_read, '(still none)') lease_read, h.leases_read, h.term_until,
       (SELECT string_agg(DISTINCT coalesce(r.cite, 'OPR inst ' || r.instrument_id) || ' ' || coalesce(to_char(r.lease_date,'YYYY'),'') || ' ' || left(coalesce(r.lessee,''),18), '; ') FROM hbp_lease_read r WHERE r.tract_id = n.tract_id AND r.doc_kind = 'lease') leases
FROM hbp_nolease n JOIN hbp_tract h ON h.tract_id = n.tract_id ORDER BY n.acres DESC;
SELECT o.lease_key, t.abstract_label, round(t.acres) ac, o.last_trade, o.trades, o.producing_tracts FROM old_lease_hold o JOIN survey_tract t ON t.id = o.tract_id ORDER BY t.acres DESC LIMIT 30;
