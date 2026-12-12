-- 040_tract_holder_clerk.sql — record holders for tracts the CAD roll leaves empty (Martin: 48317).
-- Saved from the run that built the table (db/_q/cl6.sql). Record holders from the clerk index, not verified ownership.
-- Per county (-v county=<fips>): replaces only that county's rows, so running it for one county keeps the others.
\if :{?county}
\else
  \set county 48317
\endif
\pset pager off
-- Clerk-derived record holders per Martin tract (1993 - Aug 2026 OPR index).
-- NOT verified ownership: grantees of conveyances/probate on the tract with no later conveyance out under the same
-- normalised name, plus lessors of record. Separate table; survey_tract.owners is untouched.
DROP TABLE IF EXISTS _thc;
CREATE TEMP TABLE _thc AS
WITH ev AS (
  SELECT l.tract_id, p.name_norm, min(p.name_raw) name_example, bool_or(p.is_entity) is_entity,
         i.category, i.inst_type, p.role, i.recorded_date, i.id inst_id
  FROM instrument i
  JOIN instrument_legal l ON l.instrument_id=i.id AND l.tract_id IS NOT NULL
  JOIN instrument_party p ON p.instrument_id=i.id
  WHERE i.county_fips=:'county' AND i.category IN ('CONVEYANCE','PROBATE','LEASE') AND i.recorded_date IS NOT NULL
  GROUP BY l.tract_id, p.name_norm, i.category, i.inst_type, p.role, i.recorded_date, i.id
), agg AS (
  SELECT tract_id, name_norm, min(name_example) name_example, bool_or(is_entity) is_entity,
    max(recorded_date) FILTER (WHERE role='grantee' AND category IN ('CONVEYANCE','PROBATE')) last_acq,
    max(recorded_date) FILTER (WHERE role='grantor' AND category='CONVEYANCE')                 last_disp,
    max(recorded_date) FILTER (WHERE role='grantor' AND category='LEASE')                      last_lease_as_lessor,
    count(DISTINCT inst_id) FILTER (WHERE role='grantee' AND category IN ('CONVEYANCE','PROBATE')) n_acq,
    bool_or(inst_type='MINERAL_ROYALTY_DEED' AND role='grantee') got_mineral_deed
  FROM ev GROUP BY 1,2
)
SELECT tract_id, :'county'::char(5) county_fips, name_norm, name_example, is_entity,
       CASE WHEN last_acq IS NOT NULL AND (last_disp IS NULL OR last_acq > last_disp) THEN 'grantee_net'
            WHEN last_lease_as_lessor IS NOT NULL AND last_acq IS NULL THEN 'lessor_only' END AS basis,
       last_acq, last_disp, last_lease_as_lessor, n_acq, got_mineral_deed, now() built_at
FROM agg
WHERE ((last_acq IS NOT NULL AND (last_disp IS NULL OR last_acq > last_disp))
   OR (last_lease_as_lessor IS NOT NULL AND last_acq IS NULL))
  AND name_norm !~ '^(STATE OF TEXAS|UNITED STATES)' AND name_norm !~ '\mCOUNTY\M';
CREATE TABLE IF NOT EXISTS tract_holder_clerk AS SELECT * FROM _thc WHERE false;
DELETE FROM tract_holder_clerk WHERE county_fips = :'county';
INSERT INTO tract_holder_clerk SELECT * FROM _thc;
CREATE INDEX IF NOT EXISTS tract_holder_clerk_tract_id_idx ON tract_holder_clerk (tract_id);
ANALYZE tract_holder_clerk;

-- lessors named in the lease documents we have read (hbp_lease_read), for tracts the index cannot reach
INSERT INTO tract_holder_clerk (tract_id, county_fips, name_norm, name_example, is_entity, basis, last_lease_as_lessor, n_acq, got_mineral_deed, built_at)
SELECT r.tract_id, :'county', upper(btrim(n)), btrim(n), false, 'lessor_read', max(r.lease_date), 0, false, now()
FROM hbp_lease_read r, regexp_split_to_table(coalesce(r.lessors,''), '\s*;\s*|\s*\n\s*') n
WHERE r.tract_id IS NOT NULL AND btrim(n) <> '' AND NOT r.is_top_lease
  AND EXISTS (SELECT 1 FROM survey_tract t WHERE t.id = r.tract_id AND t.county_fips = :'county')
  AND NOT EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=r.tract_id AND c.basis<>'lessor_read')
GROUP BY r.tract_id, upper(btrim(n)), btrim(n);
ANALYZE tract_holder_clerk;
SELECT basis, count(*) rows, count(DISTINCT tract_id) tracts FROM tract_holder_clerk WHERE county_fips = :'county' GROUP BY 1 ORDER BY 1;
SELECT t.abstract_label, c.name_example FROM tract_holder_clerk c JOIN survey_tract t ON t.id=c.tract_id WHERE c.basis='lessor_read' AND t.abstract_label IN ('A-764','A-412') LIMIT 8;
DROP TABLE IF EXISTS _z;
CREATE TEMP TABLE _z AS SELECT t.id tract_id, t.abstract_label, t.acres FROM survey_tract t WHERE t.county_fips=:'county' AND coalesce(t.owners,0)=0;
SELECT count(*) zero_tracts,
  count(*) FILTER (WHERE EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id AND c.basis='grantee_net')) net_holders,
  count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id AND c.basis='grantee_net') AND EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id AND c.basis='lessor_only')) lessor_only,
  count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id AND c.basis IN ('grantee_net','lessor_only')) AND EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id AND c.basis='lessor_read')) lessor_read_only,
  count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id)) still_empty,
  round(sum(acres) FILTER (WHERE NOT EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id))) still_empty_ac,
  count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM tract_holder_clerk c WHERE c.tract_id=z.tract_id) AND acres<=20) empty_slivers
FROM _z z;
