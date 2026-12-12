-- 062_lease_evidence.sql — test each lease's "held" verdict against the lease's own record (runs after 030b).
--
-- 030b calls a lease held when its term is over and the TRACT produces today. That leaves 1950s-80s
-- leases "held" by wells drilled decades later. Here every lease past its term is checked, in order:
--   1. Released of record: a release on the same tract after the lease date that cites the lease, is
--      granted by the lessee, or runs to the lessors (with no later lease from them in between).
--      A release naming only part of the section is noted, not applied.
--   2. Re-leased by the same lessor after the lease's term ended: the old lease is taken to have ended.
--   3. No well on the tract (or on the lease's other lands) completed by the end of the term
--      (+180 days for operations), or within 10 years of the lease date when no term was read.
-- Survivors keep their verdict, with the earliest well that could have held them named in verdict_basis.
-- Amendments are linked to the lease they amend (lease_amendment) and no longer count as leases.
-- The first verdict is kept in verdict_v1. Names compare as word sets (two shared words, or one for
-- one-word names), ignoring et al, et ux, Mrs, Inc and the like.
\set ON_ERROR_STOP on
\if :{?county}
\else
  \set county 48317
\endif
SET max_parallel_workers_per_gather = 0;
SET client_min_messages = warning;

CREATE OR REPLACE FUNCTION _nm_tokens(t text) RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
  SELECT coalesce(array_agg(DISTINCT w), '{}') FROM regexp_split_to_table(upper(regexp_replace(coalesce(t, ''), '[^A-Za-z ]', ' ', 'g')), '\s+') w
  WHERE length(w) >= 2 AND w NOT IN ('ET','AL','ETAL','UX','VIR','MRS','MR','MS','DR','INC','CO','CORP','CORPORATION','COMPANY','LLC','LP','LTD',
        'THE','OF','IND','EXEC','EXE','EXR','TTEE','TRUSTEE','TRST','TRUST','EST','ESTATE','DECD','IN','RE','AND','JR','SR','II','III','IV',
        'AIF','AG','PRT','PRTS','GP','ATTY','FACT','FOR','AS','INDIV','BY','HER','HIS','HUSBAND','WIFE','DBA','FKA','AKA','NKA','OIL','GAS')
$$;
CREATE OR REPLACE FUNCTION _nm_match(a text[], b text[]) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
  -- shared words, allowing one letter of difference in words of 5+ letters (Pollack / Pollock, Walker / Walter)
  SELECT cardinality(a) > 0 AND cardinality(b) > 0 AND
         (SELECT count(DISTINCT x) FROM unnest(a) x JOIN unnest(b) y ON x = y OR (length(x) >= 5 AND length(y) >= 5 AND levenshtein(x, y) <= 1))
         >= least(2, cardinality(a), cardinality(b))
$$;
-- quarters a legal description touches: 'S/2' -> {SE,SW}; 'W/2 SW/4' -> {SW}; '' -> all four
CREATE OR REPLACE FUNCTION _qset(t text) RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
  WITH p AS (SELECT regexp_replace(upper(x), '[^NSEW0-9/]', '', 'g') x FROM regexp_split_to_table(coalesce(t, ''), '[&;,]| AND ') x),
       q AS (SELECT CASE
                WHEN x ~ '(NE|NW|SE|SW)1?/4' THEN ARRAY[(regexp_match(x, '.*(NE|NW|SE|SW)1?/4'))[1]]
                WHEN x ~ '^N1?/2' THEN ARRAY['NE','NW'] WHEN x ~ '^S1?/2' THEN ARRAY['SE','SW']
                WHEN x ~ '^E1?/2' THEN ARRAY['NE','SE'] WHEN x ~ '^W1?/2' THEN ARRAY['NW','SW'] END a FROM p)
  SELECT coalesce((SELECT array_agg(DISTINCT e ORDER BY e) FROM q, unnest(q.a) e), ARRAY['NE','NW','SE','SW'])
$$;

ALTER TABLE hbp_lease_read ADD COLUMN IF NOT EXISTS rid bigserial;
ALTER TABLE hbp_lease_read ADD COLUMN IF NOT EXISTS verdict_v1 text;
ALTER TABLE hbp_lease_read ADD COLUMN IF NOT EXISTS verdict_basis text;
ALTER TABLE hbp_lease_read ADD COLUMN IF NOT EXISTS evidence_instrument_id bigint;

-- this county's rows, with each lease's dates, cite and party tokens
DROP TABLE IF EXISTS _lr;
CREATE TEMP TABLE _lr AS
SELECT r.rid, r.tract_id, r.instrument_id, r.cite, r.doc_kind, r.verdict, r.is_top_lease,
       coalesce(r.lease_date, i.instrument_date, i.recorded_date) AS ld,
       coalesce(r.term_end_max, r.term_end) AS te,
       coalesce(i.series || ' ' || i.volume || '/' || i.page, r.cite, i.series || ' ' || i.inst_number, 'instrument ' || r.instrument_id) AS cite2, i.series, i.volume, i.page
FROM   hbp_lease_read r JOIN survey_tract t ON t.id = r.tract_id
LEFT   JOIN instrument i ON i.id = r.instrument_id
WHERE  t.county_fips = :'county';
-- party name tokens, one row per lessor or lessee
DROP TABLE IF EXISTS _lp;
CREATE TEMP TABLE _lp AS
SELECT l.rid, 'lessor' AS role, _nm_tokens(p.name_raw) tok FROM _lr l JOIN instrument_party p ON p.instrument_id = l.instrument_id AND p.role = 'grantor'
UNION ALL SELECT l.rid, 'lessee', _nm_tokens(p.name_raw) FROM _lr l JOIN instrument_party p ON p.instrument_id = l.instrument_id AND p.role = 'grantee'
UNION ALL SELECT l.rid, 'lessor', _nm_tokens(x) FROM _lr l JOIN hbp_lease_read r ON r.rid = l.rid, regexp_split_to_table(r.lessors, ';') x WHERE l.instrument_id IS NULL
UNION ALL SELECT l.rid, 'lessee', _nm_tokens(x) FROM _lr l JOIN hbp_lease_read r ON r.rid = l.rid, regexp_split_to_table(r.lessee, ';') x WHERE l.instrument_id IS NULL;
DELETE FROM _lp WHERE cardinality(tok) = 0;
CREATE INDEX ON _lp (rid);
CREATE INDEX ON _lr (tract_id);
ALTER TABLE _lr ADD COLUMN q text[];
UPDATE _lr l SET q = coalesce((SELECT _qset(string_agg(il.aliquot, ' & ')) FROM instrument_legal il WHERE il.instrument_id = l.instrument_id AND il.tract_id = l.tract_id AND coalesce(il.aliquot, '') <> ''),
                              _qset(CASE WHEN l.instrument_id IS NULL THEN split_part((SELECT r.lands FROM hbp_lease_read r WHERE r.rid = l.rid), ' Sec', 1) END));
ALTER TABLE _lr ADD COLUMN depth_ltd boolean;
UPDATE _lr l SET depth_ltd = EXISTS (SELECT 1 FROM lease_rule lr WHERE lr.instrument_id = l.instrument_id
                                     AND (lr.grant_top_ft IS NOT NULL OR lr.grant_bottom_ft IS NOT NULL OR lr.grant_top_fm IS NOT NULL OR lr.grant_bottom_fm IS NOT NULL));
-- safe to re-run: start again from 030b's verdict
UPDATE hbp_lease_read r SET verdict = coalesce(r.verdict_v1, r.verdict) FROM _lr l WHERE l.rid = r.rid;
UPDATE _lr l SET verdict = r.verdict FROM hbp_lease_read r WHERE r.rid = l.rid;
UPDATE hbp_lease_read r SET verdict_v1 = r.verdict, verdict_basis = NULL, evidence_instrument_id = NULL FROM _lr l WHERE l.rid = r.rid;

-- 0. amendments: link each to the lease it amends (cites it, else the latest earlier lease on the tract from the same lessors)
CREATE TABLE IF NOT EXISTS lease_amendment (amend_instrument_id bigint, lease_instrument_id bigint, lease_cite text, how text, county_fips text);
DELETE FROM lease_amendment WHERE county_fips = :'county';
INSERT INTO lease_amendment
SELECT DISTINCT ON (a.instrument_id) a.instrument_id, o.instrument_id, o.cite2,
       CASE WHEN EXISTS (SELECT 1 FROM instrument_ref f WHERE f.instrument_id = a.instrument_id
                         AND (f.ref_instrument_id = o.instrument_id OR (f.ref_series = o.series AND f.ref_volume = o.volume AND f.ref_page = o.page)))
            THEN 'cites the lease' WHEN o.ld = a.ld THEN 'recites the lease date' ELSE 'same lessors, earlier lease on the tract' END, :'county'
FROM   _lr a JOIN _lr o ON o.tract_id = a.tract_id AND o.doc_kind = 'lease' AND o.ld <= a.ld AND o.rid <> a.rid
WHERE  a.doc_kind = 'amendment' AND a.instrument_id IS NOT NULL
  AND (o.ld = a.ld OR EXISTS (SELECT 1 FROM instrument_ref f WHERE f.instrument_id = a.instrument_id
               AND (f.ref_instrument_id = o.instrument_id OR (f.ref_series = o.series AND f.ref_volume = o.volume AND f.ref_page = o.page)))
       OR EXISTS (SELECT 1 FROM _lp x JOIN _lp y ON y.rid = o.rid AND y.role = 'lessor' WHERE x.rid = a.rid AND x.role = 'lessor' AND _nm_match(x.tok, y.tok)))
ORDER  BY a.instrument_id, (o.ld = a.ld) DESC,
       (EXISTS (SELECT 1 FROM instrument_ref f WHERE f.instrument_id = a.instrument_id AND (f.ref_instrument_id = o.instrument_id OR (f.ref_series = o.series AND f.ref_volume = o.volume AND f.ref_page = o.page)))) DESC,
       o.ld DESC;
UPDATE hbp_lease_read r SET verdict = 'AMENDMENT', verdict_basis = 'amends ' || coalesce(m.lease_cite, 'an earlier lease') || ' (' || m.how || ')'
FROM   _lr l JOIN lease_amendment m ON m.amend_instrument_id = l.instrument_id
WHERE  l.rid = r.rid;
-- an amendment that lifts a depth limit clears the original lease's granted depths (lease_rule, 060; re-run 060 first)
UPDATE lease_rule lr SET grant_top_ft = NULL, grant_bottom_ft = NULL, grant_top_fm = NULL, grant_bottom_fm = NULL,
       grant_quote = 'Depth limit removed by amendment ' || coalesce(ai.series || ' ' || ai.volume || '/' || ai.page, '') || ': ' || left(coalesce(at.granted_depths, at.depth_terms, at.other_key_terms), 200),
       depth_status = CASE WHEN lr.sev_ref IS NOT NULL THEN 'severance' ELSE 'none' END
FROM   lease_amendment m JOIN lease_terms at ON at.instrument_id = m.amend_instrument_id JOIN instrument ai ON ai.id = m.amend_instrument_id
WHERE  lr.instrument_id = m.lease_instrument_id AND m.county_fips = :'county'
  AND  concat_ws(' ', at.granted_depths, at.depth_terms, at.other_key_terms, at.notes) ~* '(without (any )?depth limit|all depths|depth limitation (is |was )?(hereby )?(deleted|removed))';

-- 1. releases of record
DROP TABLE IF EXISTS _rel;
CREATE TEMP TABLE _rel AS
SELECT i.id, il.tract_id, i.recorded_date, coalesce(i.series || ' ' || i.volume || '/' || i.page, i.series || ' ' || i.inst_number, 'instrument ' || i.id) AS cite, nullif(il.aliquot, '') AS aliquot
FROM   instrument i JOIN instrument_legal il ON il.instrument_id = i.id AND il.tract_id IS NOT NULL
WHERE  i.county_fips = :'county' AND i.inst_type IN ('RELEASE', 'LEASE_RELEASE');
CREATE INDEX ON _rel (tract_id);
DROP TABLE IF EXISTS _relm;
CREATE TEMP TABLE _relm AS
SELECT DISTINCT ON (l.rid) l.rid, x.id AS rel_id, x.cite, x.aliquot, x.recorded_date,
       CASE WHEN EXISTS (SELECT 1 FROM instrument_ref f WHERE f.instrument_id = x.id AND (f.ref_instrument_id = l.instrument_id OR (f.ref_series = l.series AND f.ref_volume = l.volume AND f.ref_page = l.page))) THEN 'cites the lease'
            WHEN EXISTS (SELECT 1 FROM instrument_party p JOIN _lp q ON q.rid = l.rid AND q.role = 'lessee' WHERE p.instrument_id = x.id AND p.role = 'grantor' AND _nm_match(_nm_tokens(p.name_raw), q.tok)) THEN 'granted by the lessee'
            ELSE 'runs to the lessors' END AS how
FROM   _lr l JOIN _rel x ON x.tract_id = l.tract_id AND x.recorded_date >= l.ld
WHERE  l.doc_kind IN ('lease', 'memorandum')
  AND (EXISTS (SELECT 1 FROM instrument_ref f WHERE f.instrument_id = x.id AND (f.ref_instrument_id = l.instrument_id OR (f.ref_series = l.series AND f.ref_volume = l.volume AND f.ref_page = l.page)))
       OR EXISTS (SELECT 1 FROM instrument_party p JOIN _lp q ON q.rid = l.rid AND q.role = 'lessee' WHERE p.instrument_id = x.id AND p.role = 'grantor' AND _nm_match(_nm_tokens(p.name_raw), q.tok))
       OR (EXISTS (SELECT 1 FROM instrument_party p JOIN _lp q ON q.rid = l.rid AND q.role = 'lessor' WHERE p.instrument_id = x.id AND p.role = 'grantee' AND _nm_match(_nm_tokens(p.name_raw), q.tok))
           AND NOT EXISTS (SELECT 1 FROM _lr l2 JOIN _lp q2 ON q2.rid = l2.rid AND q2.role = 'lessor' JOIN _lp q1 ON q1.rid = l.rid AND q1.role = 'lessor'
                           WHERE l2.tract_id = l.tract_id AND l2.doc_kind = 'lease' AND l2.rid <> l.rid AND l2.ld > l.ld AND l2.ld <= x.recorded_date AND _nm_match(q1.tok, q2.tok))))
ORDER  BY l.rid, (x.aliquot IS NULL) DESC, x.recorded_date;
UPDATE hbp_lease_read r SET verdict = 'RELEASED', evidence_instrument_id = m.rel_id,
       verdict_basis = 'released of record: ' || m.cite || ' (' || to_char(m.recorded_date, 'YYYY') || ', ' || m.how || ')'
FROM   _relm m JOIN _lr l ON l.rid = m.rid
WHERE  r.rid = m.rid AND m.aliquot IS NULL AND r.verdict NOT IN ('AMENDMENT', 'PRIMARY_TERM', 'OPTION_WINDOW', 'TOP_LEASE');
UPDATE hbp_lease_read r SET evidence_instrument_id = m.rel_id,
       verdict_basis = 'partial release of record as to ' || m.aliquot || ': ' || m.cite || ' (' || to_char(m.recorded_date, 'YYYY') || ', ' || m.how || ')'
FROM   _relm m WHERE r.rid = m.rid AND m.aliquot IS NOT NULL AND r.verdict NOT IN ('AMENDMENT', 'RELEASED');

-- 2. re-leased by the same lessor after the term ended
WITH sup AS (
  SELECT DISTINCT ON (l.rid) l.rid, l2.cite2, l2.ld, l2.instrument_id
  FROM _lr l JOIN _lr l2 ON l2.tract_id = l.tract_id AND l2.doc_kind = 'lease' AND l2.rid <> l.rid AND NOT coalesce(l2.is_top_lease, false)
       AND l2.ld > coalesce(l.te, l.ld + interval '10 years')
       AND l.q <@ l2.q AND NOT l.depth_ltd AND NOT l2.depth_ltd
  WHERE l.doc_kind IN ('lease', 'memorandum')
    AND EXISTS (SELECT 1 FROM _lp q1 JOIN _lp q2 ON q2.rid = l2.rid AND q2.role = 'lessor' WHERE q1.rid = l.rid AND q1.role = 'lessor' AND _nm_match(q1.tok, q2.tok))
  ORDER BY l.rid, l2.ld)
UPDATE hbp_lease_read r SET verdict = 'LIKELY_TERMINATED', evidence_instrument_id = s.instrument_id,
       verdict_basis = 'the same lessor leased again after its term ended: ' || s.cite2 || ' (' || to_char(s.ld, 'YYYY') || ')'
FROM   sup s
WHERE  r.rid = s.rid AND r.verdict IN ('HELD', 'HELD_PUGH', 'HELD_DEPTH', 'HELD_ELSEWHERE', 'SHUT_IN_ROYALTY', 'TERMS_UNKNOWN', 'CESSATION_WINDOW');

-- 3. a well to hold it: on the tract, or on the lease's other lands (lease_producing_well), completed by the end of the term
DROP TABLE IF EXISTS _w;
CREATE TEMP TABLE _w AS
SELECT vt.tract_id, w.api8, to_date(left(w.completion, 10), 'YYYY-MM-DD') AS comp
FROM   v_well_tract vt JOIN well w ON w.id = vt.well_id JOIN survey_tract t ON t.id = vt.tract_id
WHERE  t.county_fips = :'county' AND (vt.share >= 0.02 OR vt.how = 'surface') AND w.completion ~ '^\d{4}-\d{2}-\d{2}';
CREATE INDEX ON _w (tract_id);
DROP TABLE IF EXISTS _nodate;
CREATE TEMP TABLE _nodate AS   -- tracts with a well whose completion date is unknown: no "no well" conclusion there
SELECT DISTINCT vt.tract_id FROM v_well_tract vt JOIN well w ON w.id = vt.well_id
WHERE (vt.share >= 0.02 OR vt.how = 'surface') AND (w.completion IS NULL OR w.completion !~ '^\d{4}-\d{2}-\d{2}');
WITH chk AS (
  SELECT l.rid, coalesce(l.te, l.ld + interval '10 years')::date AS until, l.te IS NULL AS no_term,
         (SELECT min(comp) FROM _w WHERE _w.tract_id = l.tract_id) AS first_well
  FROM _lr l JOIN hbp_lease_read r ON r.rid = l.rid
  WHERE l.doc_kind IN ('lease', 'memorandum') AND r.verdict IN ('HELD', 'HELD_PUGH', 'HELD_DEPTH', 'TERMS_UNKNOWN', 'SHUT_IN_ROYALTY', 'CESSATION_WINDOW')
    AND l.ld IS NOT NULL
    AND NOT EXISTS (SELECT 1 FROM _nodate n WHERE n.tract_id = l.tract_id)
    AND NOT EXISTS (SELECT 1 FROM lease_producing_well p JOIN well w2 ON w2.api8 = p.api8
                    WHERE p.lease_key = coalesce(l.instrument_id::text, l.cite) AND w2.completion ~ '^\d{4}-\d{2}-\d{2}'
                      AND to_date(left(w2.completion, 10), 'YYYY-MM-DD') <= coalesce(l.te, l.ld + interval '10 years') + interval '180 days'))
UPDATE hbp_lease_read r SET verdict = 'LIKELY_TERMINATED',
       verdict_basis = 'no well on its lands by ' || CASE WHEN c.no_term THEN 'ten years after the lease date (no term read)' ELSE 'the end of its term (' || to_char(c.until, 'Mon YYYY') || ')' END ||
                       coalesce('; first well here ' || to_char(c.first_well, 'YYYY'), '; no dated well here')
FROM   chk c
WHERE  r.rid = c.rid AND (c.first_well IS NULL OR c.first_well > c.until + interval '180 days');
-- survivors: name the earliest well that could have held them
UPDATE hbp_lease_read r SET verdict_basis = 'well completed ' || to_char(x.comp, 'Mon YYYY') || ' (API 42-' || left(x.api8, 3) || '-' || substr(x.api8, 4) || ') before the term ended; continuous production since then is not checked'
FROM  (SELECT l.rid, w.comp, w.api8, row_number() OVER (PARTITION BY l.rid ORDER BY w.comp) rn
       FROM _lr l JOIN _w w ON w.tract_id = l.tract_id AND w.comp <= coalesce(l.te, l.ld + interval '10 years') + interval '180 days') x
WHERE  r.rid = x.rid AND x.rn = 1 AND r.verdict IN ('HELD', 'HELD_PUGH', 'HELD_DEPTH') AND r.verdict_basis IS NULL;

UPDATE hbp_lease_read r SET verdict_basis = 'held only because the tract produces today: no dated well here before the term ended'
       || CASE WHEN EXISTS (SELECT 1 FROM _nodate n WHERE n.tract_id = r.tract_id) THEN ', and some wells here have no completion date' ELSE '' END
FROM   _lr l WHERE l.rid = r.rid AND r.verdict IN ('HELD', 'HELD_PUGH', 'HELD_DEPTH') AND r.verdict_basis IS NULL;

-- tract read again from the corrected verdicts (same rules as 030b)
UPDATE hbp_tract h SET lease_read = NULL, leases_read = NULL, term_until = NULL WHERE h.county_fips = :'county';
UPDATE hbp_tract h
SET    leases_read = r.n, term_until = r.term_until,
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
FROM ( SELECT tract_id, count(*) FILTER (WHERE verdict <> 'AMENDMENT') n,
              count(*) FILTER (WHERE verdict IN ('PRIMARY_TERM', 'OPTION_WINDOW')) term,
              max(term_end_max) FILTER (WHERE verdict IN ('PRIMARY_TERM', 'OPTION_WINDOW')) term_until,
              count(*) FILTER (WHERE verdict = 'HELD_PUGH')  pugh,
              count(*) FILTER (WHERE verdict = 'HELD_DEPTH') depth,
              count(*) FILTER (WHERE verdict = 'HELD')       held,
              count(*) FILTER (WHERE verdict = 'SHUT_IN_ROYALTY') shutin,
              count(*) FILTER (WHERE verdict = 'CESSATION_WINDOW') cess,
              count(*) FILTER (WHERE verdict IN ('LIKELY_TERMINATED', 'PUGH_RELEASED', 'RELEASED')) dead,
              count(*) FILTER (WHERE verdict = 'HELD_ELSEWHERE') elsewhere,
              count(*) FILTER (WHERE verdict = 'TOP_LEASE') top
       FROM hbp_lease_read GROUP BY tract_id) r
WHERE  r.tract_id = h.tract_id AND h.county_fips = :'county';
UPDATE hbp_tract h SET lease_read = 'HELD_BY_LEASE_ELSEWHERE'
WHERE  h.county_fips = :'county'
  AND  coalesce(h.lease_read, 'NONE') IN ('LIKELY_OPEN', 'LIKELY_OPEN_TOP_LEASED', 'TERMS_UNKNOWN', 'NONE', 'SHUT_IN_ROYALTY', 'CESSATION_WINDOW')
  AND  EXISTS (SELECT 1 FROM old_lease_hold o WHERE o.tract_id = h.tract_id);
UPDATE hbp_tract h SET lease_read = 'PERMITTED_NO_LEASE_FOUND'
WHERE  h.county_fips = :'county'
  AND  coalesce(h.lease_read, 'NONE') IN ('LIKELY_OPEN', 'LIKELY_OPEN_TOP_LEASED', 'TERMS_UNKNOWN', 'NONE')
  AND  h.status NOT IN ('HBP', 'HBP_UNIT')
  AND  EXISTS (SELECT 1 FROM permit p WHERE (p.tract_id = h.tract_id OR p.bhl_tract_id = h.tract_id)
               AND p.state IN ('permitted', 'drilled') AND coalesce(p.issued, p.pmt_issued) >= current_date - interval '2 years');
ANALYZE hbp_lease_read; ANALYZE hbp_tract;

-- report
\pset footer off
SELECT r.verdict_v1, r.verdict, count(*) FROM hbp_lease_read r JOIN _lr l ON l.rid = r.rid GROUP BY 1, 2 ORDER BY 1, 3 DESC;
SELECT split_part(r.verdict_basis, $$:$$, 1) AS basis, count(*) FROM hbp_lease_read r JOIN _lr l ON l.rid = r.rid WHERE r.verdict IS DISTINCT FROM r.verdict_v1 GROUP BY 1 ORDER BY 2 DESC LIMIT 12;
SELECT count(*) AS amendments_linked FROM lease_amendment WHERE county_fips = :'county';
