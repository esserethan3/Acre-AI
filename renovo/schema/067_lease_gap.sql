-- 067_lease_gap.sql: lease gap finder v1 (Nov 2026). One row per gap: a piece of the mineral estate that no live
-- lease appears to cover, or will not cover soon. Five detectors, each built on stages already run:
--   DEPTH     a depth clause frees the rights below the producing depth          (046 tract_availability)
--   ACREAGE   a Pugh / retained-acreage clause frees land outside producing units (046)
--   OWNER     a record mineral holder with no lease, ratification or royalty      (046 / co-tenant roll)
--   TIME      past term, read as held, but production stopped longer than the cessation allowance + 30 days
--   EXPIRING  primary term (or option) ends within 12 months, no permit on or bottoming in the tract since the lease
-- Ranking = 35% size + 35% offset activity + 20% clock + 10% confidence, each as a percentile within county and
-- gap type. Leads to verify, not title opinions. Re-run after 046/030b; cheap (a few seconds).
DROP TABLE IF EXISTS lease_gap;
CREATE TABLE lease_gap (
  gap_id serial PRIMARY KEY, county_fips text, tract_id bigint, abstract_label text, tract_acres numeric,
  mineral_class text, gap_type text, gap_acres numeric, instrument_id bigint, cite text, lessee text, lessors text,
  lease_date date, clock_date date, clock_note text, headline text, evidence text, confidence text,
  needs_review int DEFAULT 0, title_blocking boolean, permits_near_3y int, neighbor_boe_ac numeric,
  deepest_prod_td int, deepest_td int, score int, built_at timestamptz DEFAULT now());

WITH ta AS (SELECT a.*, h.deepest_prod_td, h.deepest_td, h.last_prod, h.status hstat, o.permits_near_3y, o.neighbor_boe_ac
            FROM tract_availability a JOIN hbp_tract h ON h.tract_id = a.tract_id LEFT JOIN tract_opportunity o ON o.tract_id = a.tract_id),
dex AS (SELECT tract_id, count(*) n FROM v_depth_exception GROUP BY 1),
sev AS (SELECT r.tract_id, max(lr.sev_offset_ft) off_ft, string_agg(DISTINCT lr.sev_ref, ', ') refs, count(*) n
        FROM hbp_lease_read r JOIN lease_rule lr ON lr.instrument_id = r.instrument_id
        WHERE lr.sev_ref IS NOT NULL AND coalesce(r.verdict,'') NOT IN ('LIKELY_TERMINATED','PUGH_RELEASED','RELEASED','AMENDMENT') GROUP BY 1)
INSERT INTO lease_gap (county_fips, tract_id, abstract_label, tract_acres, mineral_class, gap_type, gap_acres, clock_date, clock_note,
                       headline, evidence, confidence, needs_review, title_blocking, permits_near_3y, neighbor_boe_ac, deepest_prod_td, deepest_td)
-- DEPTH
SELECT ta.county_fips, ta.tract_id, ta.abstract_label, ta.acres, ta.mineral_class, 'DEPTH', ta.acres, NULL::date, NULL::text,
  'Rights below ' || CASE WHEN ta.deepest_prod_td IS NOT NULL THEN 'about ' || to_char(ta.deepest_prod_td + coalesce(s.off_ft,0), 'FM99,999') || ' ft' ELSE 'the producing depth' END
     || ' released' || CASE WHEN ta.deepest_td > ta.deepest_prod_td + coalesce(s.off_ft,0) THEN '; drilled to ' || to_char(ta.deepest_td,'FM99,999') || ' ft' ELSE '' END,
  coalesce(s.n,0) || ' lease(s) with a depth clause (' || coalesce(s.refs,'reference not read') || coalesce(', +' || s.off_ft || ' ft', '') || '). Deepest producing TD '
     || coalesce(to_char(ta.deepest_prod_td,'FM99,999') || ' ft', 'unknown') || '.',
  CASE WHEN coalesce(d.n,0) > 0 THEN 'low' WHEN s.n > 0 AND ta.deepest_prod_td IS NOT NULL THEN 'high' ELSE 'medium' END,
  coalesce(d.n,0), ta.title_blocking, ta.permits_near_3y, ta.neighbor_boe_ac, ta.deepest_prod_td, ta.deepest_td
FROM ta LEFT JOIN sev s ON s.tract_id = ta.tract_id LEFT JOIN dex d ON d.tract_id = ta.tract_id
WHERE ta.avail_reason ~ 'Depth clause frees'
UNION ALL
-- ACREAGE (Pugh)
SELECT ta.county_fips, ta.tract_id, ta.abstract_label, ta.acres, ta.mineral_class, 'ACREAGE',
  (regexp_match(ta.avail_reason, 'Pugh clause frees about ([0-9]+) of'))[1]::numeric, NULL::date, NULL::text,
  'About ' || (regexp_match(ta.avail_reason, 'Pugh clause frees about ([0-9]+) of'))[1] || ' of ' || round(ta.acres) || ' acres outside producing units',
  ta.pugh_leases || ' lease(s) with a Pugh or retained-acreage clause; ' || ta.wellcond_pts::text || ' well-condition pts; status ' || coalesce(ta.hstat,'?') || '.',
  CASE WHEN ta.pooled THEN 'medium' ELSE 'high' END, 0, ta.title_blocking, ta.permits_near_3y, ta.neighbor_boe_ac, ta.deepest_prod_td, ta.deepest_td
FROM ta WHERE ta.avail_reason ~ 'Pugh clause frees about'
UNION ALL
-- OWNER
SELECT ta.county_fips, ta.tract_id, ta.abstract_label, ta.acres, ta.mineral_class, 'OWNER',
  round(ta.acres * ta.unleased_leads / greatest(ta.record_holders, ta.unleased_leads, 1), 1), NULL::date, NULL::text,
  ta.unleased_leads || ' of ' || greatest(ta.record_holders, ta.unleased_leads) || ' record mineral holder(s) with no lease of record',
  'No lease, ratification or royalty on the roll for these holders. Tract status ' || coalesce(ta.status,'?') || '.'
     || CASE WHEN ta.unleased_leads >= ta.record_holders THEN ' No holder on this tract links to a lease, so the lease index may simply be unlinked here: check before relying on it.' ELSE '' END,
  CASE WHEN ta.unleased_leads >= ta.record_holders THEN 'low' WHEN ta.leases_read > 0 THEN 'high' ELSE 'medium' END, 0, ta.title_blocking, ta.permits_near_3y, ta.neighbor_boe_ac, ta.deepest_prod_td, ta.deepest_td
FROM ta WHERE ta.unleased_leads > 0 AND ta.mineral_class IN ('PRIVATE','STATE_FREE_ROYALTY');

-- lease-level detectors (counties with lease reads)
WITH tt AS (SELECT t.id, t.county_fips, t.abstract_label, t.acres, a.mineral_class, a.title_blocking, o.permits_near_3y, o.neighbor_boe_ac, h.deepest_prod_td, h.deepest_td, h.status hstat, h.last_prod
            FROM survey_tract t JOIN hbp_tract h ON h.tract_id = t.id LEFT JOIN tract_availability a ON a.tract_id = t.id LEFT JOIN tract_opportunity o ON o.tract_id = t.id)
INSERT INTO lease_gap (county_fips, tract_id, abstract_label, tract_acres, mineral_class, gap_type, gap_acres, instrument_id, cite, lessee, lessors, lease_date,
                       clock_date, clock_note, headline, evidence, confidence, title_blocking, permits_near_3y, neighbor_boe_ac, deepest_prod_td, deepest_td)
SELECT tt.county_fips, tt.id, tt.abstract_label, tt.acres, tt.mineral_class, 'TIME', least(coalesce(r.gross_acres, tt.acres), tt.acres), r.instrument_id, r.cite, r.lessee, r.lessors, r.lease_date,
  h.last_prod + make_interval(days => coalesce(lr.cess_days, r.cessation_days::int, 90)), 'cessation allowance ran out',
  'No production since ' || to_char(h.last_prod, 'Mon YYYY') || '; allowance ' || coalesce(lr.cess_days, r.cessation_days::int, 90) || ' days',
  'Past its primary term and read as ' || r.verdict || '. Tract status ' || h.status || '.' || CASE WHEN lr.shut_in THEN ' Lease has a shut-in clause: check for royalty payments.' ELSE '' END,
  CASE WHEN lr.shut_in OR r.shut_in_clause THEN 'low' WHEN h.status = 'LAPSED' THEN 'high' ELSE 'medium' END,
  tt.title_blocking, tt.permits_near_3y, tt.neighbor_boe_ac, tt.deepest_prod_td, tt.deepest_td
FROM hbp_lease_read r JOIN hbp_tract h ON h.tract_id = r.tract_id JOIN tt ON tt.id = r.tract_id LEFT JOIN lease_rule lr ON lr.instrument_id = r.instrument_id
WHERE r.verdict IN ('HELD','HELD_PUGH','HELD_DEPTH','CESSATION_WINDOW','TERMS_UNKNOWN') AND h.status IN ('AT_RISK','LAPSED','SHUT_IN')
  AND h.last_prod < current_date - make_interval(days => coalesce(lr.cess_days, r.cessation_days::int, 90) + 30)
UNION ALL
SELECT tt.county_fips, tt.id, tt.abstract_label, tt.acres, tt.mineral_class, 'EXPIRING', least(coalesce(r.gross_acres, tt.acres), tt.acres), r.instrument_id, r.cite, r.lessee, r.lessors, r.lease_date,
  coalesce(r.term_end_max, r.term_end), CASE WHEN r.term_end_max > r.term_end THEN 'end of option period' ELSE 'end of primary term' END,
  'Term ends ' || to_char(coalesce(r.term_end_max, r.term_end), 'DD Mon YYYY') || '; nothing permitted since the lease',
  'Lease of ' || to_char(r.lease_date, 'DD Mon YYYY') || ' to ' || coalesce(r.lessee,'?') || '. No drilling permit on or bottoming in the tract since then.',
  CASE WHEN r.confidence = 'high' THEN 'high' ELSE 'medium' END,
  tt.title_blocking, tt.permits_near_3y, tt.neighbor_boe_ac, tt.deepest_prod_td, tt.deepest_td
FROM hbp_lease_read r JOIN tt ON tt.id = r.tract_id
WHERE r.verdict IN ('PRIMARY_TERM','OPTION_WINDOW') AND coalesce(r.term_end_max, r.term_end) BETWEEN current_date AND current_date + interval '12 months'
  AND NOT EXISTS (SELECT 1 FROM permit p WHERE (p.tract_id = r.tract_id OR p.bhl_tract_id = r.tract_id) AND p.issued >= r.lease_date);

-- score
WITH p AS (SELECT gap_id,
  percent_rank() OVER (PARTITION BY county_fips, gap_type ORDER BY coalesce(gap_acres,0)) s_size,
  percent_rank() OVER (PARTITION BY county_fips, gap_type ORDER BY coalesce(permits_near_3y,0)) s_perm,
  percent_rank() OVER (PARTITION BY county_fips, gap_type ORDER BY coalesce(neighbor_boe_ac,0)) s_boe,
  CASE gap_type WHEN 'EXPIRING' THEN greatest(0, 1 - (clock_date - current_date) / 365.0)
                WHEN 'TIME' THEN least(1, greatest(0, (current_date - clock_date) / 365.0)) ELSE 0.5 END s_time,
  CASE confidence WHEN 'high' THEN 1 WHEN 'medium' THEN 0.6 ELSE 0.3 END s_conf FROM lease_gap)
UPDATE lease_gap g SET score = round(100 * (0.35 * p.s_size + 0.35 * (0.5 * p.s_perm + 0.5 * p.s_boe) + 0.2 * p.s_time + 0.1 * p.s_conf)
                                      - CASE WHEN g.title_blocking THEN 10 ELSE 0 END)
FROM p WHERE p.gap_id = g.gap_id;
CREATE INDEX ON lease_gap (county_fips, gap_type, score DESC);
CREATE INDEX ON lease_gap (tract_id);
\pset footer off
SELECT county_fips, gap_type, count(*) gaps, count(DISTINCT tract_id) tracts, round(sum(gap_acres)) acres, round(avg(score)) avg_score
FROM lease_gap GROUP BY 1, 2 ORDER BY 1, 2;
