-- Per-tract coverage of every data layer: what the platform knows about any abstract, and what is
-- still missing. Rebuilt for every county by the pipeline's coverage stage (scope: all).
-- completeness (0-100) weights the layers a landman needs for a decision:
--   ownership 20 (roll owners or clerk holders), recorded docs 15, lease terms read 25 (share of the
--   tract's leases read, capped), production/HBP 10, value 10, availability 10, root of title 10
--   (GLO grant, a patent recorded in the county index, or pre-1993 links).
SET max_parallel_workers_per_gather = 0;
CREATE TABLE IF NOT EXISTS pre93_page_tract (page_id bigint, tract_id bigint, how text);  -- filled by pipeline.pre93_text

DROP TABLE IF EXISTS _lc;
CREATE TEMP TABLE _lc AS
SELECT l.tract_id, count(DISTINCT i.id) AS leases,
       count(DISTINCT i.id) FILTER (WHERE lt.instrument_id IS NOT NULL) AS leases_read,
       max(coalesce(i.instrument_date, i.recorded_date)) AS last_lease
FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
LEFT JOIN lease_terms lt ON lt.instrument_id = i.id
WHERE l.tract_id IS NOT NULL AND i.category = 'LEASE' AND i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE', 'LEASE_AMENDMENT')
GROUP BY 1;

DROP TABLE IF EXISTS tract_coverage CASCADE;
CREATE TABLE tract_coverage AS
SELECT t.id AS tract_id, t.county_fips, t.abstract_label, round(t.acres) AS acres,
       coalesce(t.wells, 0) AS wells,
       (SELECT count(DISTINCT m.owner_id) FROM mineral_interest m WHERE m.tract_id = t.id) AS roll_owners,
       (SELECT count(*) FROM tract_holder_clerk h WHERE h.tract_id = t.id) AS clerk_holders,
       (SELECT count(DISTINCT l.instrument_id) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
         WHERE l.tract_id = t.id AND coalesce(i.adapter, '') <> 'pre1993_abstract') AS docs_indexed,
       coalesce(lc.leases, 0) AS leases, coalesce(lc.leases_read, 0) AS leases_read,
       (SELECT count(*) FROM hbp_lease_read r WHERE r.tract_id = t.id) AS lease_verdicts,
       EXISTS (SELECT 1 FROM hbp_tract h WHERE h.tract_id = t.id) AS has_hbp,
       EXISTS (SELECT 1 FROM tract_value v WHERE v.tract_id = t.id AND v.total_mid IS NOT NULL) AS has_value,
       (SELECT a.status FROM tract_availability a WHERE a.tract_id = t.id) AS avail_status,
       EXISTS (SELECT 1 FROM glo_land_grant g WHERE g.tract_id = t.id) AS has_glo_grant,
       (SELECT count(DISTINCT l.instrument_id) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
         WHERE l.tract_id = t.id AND i.adapter = 'pre1993_abstract') AS pre93_read,
       (SELECT count(DISTINCT p.page_id) FROM pre93_page_tract p WHERE p.tract_id = t.id) AS pre93_pages,
       (SELECT count(*) FROM title_flag f WHERE f.tract_id = t.id) AS title_flags,
       (SELECT count(DISTINCT l.instrument_id) FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
         WHERE l.tract_id = t.id AND i.inst_type = 'PATENT') AS patents_recorded,
       NULL::numeric AS completeness, NULL::text AS missing
FROM survey_tract t
LEFT JOIN _lc lc ON lc.tract_id = t.id
WHERE t.county_fips IN (SELECT DISTINCT county_fips FROM hbp_tract)
   OR t.county_fips IN (SELECT DISTINCT county_fips FROM instrument);

UPDATE tract_coverage SET completeness = round(
      20 * CASE WHEN roll_owners > 0 THEN 1 WHEN clerk_holders > 0 THEN 0.6 ELSE 0 END
    + 15 * CASE WHEN docs_indexed >= 5 THEN 1 WHEN docs_indexed > 0 THEN 0.5 ELSE 0 END
    + 25 * CASE WHEN leases = 0 THEN CASE WHEN lease_verdicts > 0 THEN 1 ELSE 0.5 END
                ELSE least(1, (leases_read::numeric / leases) * 2) END   -- half the leases read counts as full: the newest decide
    + 10 * CASE WHEN has_hbp THEN 1 ELSE 0 END
    + 10 * CASE WHEN has_value THEN 1 ELSE 0 END
    + 10 * CASE WHEN avail_status IS NOT NULL AND avail_status <> 'UNRESOLVED' THEN 1 ELSE 0 END
    + 10 * CASE WHEN has_glo_grant OR pre93_read > 0 OR patents_recorded > 0 THEN 1 WHEN pre93_pages > 0 THEN 0.5 ELSE 0 END);

UPDATE tract_coverage SET missing = nullif(concat_ws('; ',
    CASE WHEN roll_owners = 0 AND clerk_holders = 0 THEN 'no mineral owners found' END,
    CASE WHEN docs_indexed = 0 THEN 'no recorded instruments matched' END,
    CASE WHEN leases > 0 AND leases_read = 0 THEN 'none of ' || leases || ' leases read'
         WHEN leases > 0 AND leases_read::numeric / leases < 0.5 THEN leases_read || ' of ' || leases || ' leases read' END,
    CASE WHEN NOT has_hbp THEN 'no production screen' END,
    CASE WHEN NOT has_value THEN 'no royalty value' END,
    CASE WHEN avail_status IS NULL OR avail_status = 'UNRESOLVED' THEN 'availability unresolved' END,
    CASE WHEN NOT has_glo_grant AND pre93_read = 0 AND pre93_pages = 0 AND patents_recorded = 0 THEN 'no root of title (GLO grant or pre-1993 records)' END), '');

CREATE INDEX ON tract_coverage (tract_id);
CREATE INDEX ON tract_coverage (county_fips);

CREATE OR REPLACE VIEW v_county_coverage AS
SELECT county_fips, count(*) AS tracts, round(avg(completeness)) AS completeness,
       count(*) FILTER (WHERE roll_owners > 0 OR clerk_holders > 0) AS with_owners,
       count(*) FILTER (WHERE docs_indexed > 0) AS with_docs,
       sum(leases) AS leases, sum(leases_read) AS leases_read,
       count(*) FILTER (WHERE has_hbp) AS with_hbp, count(*) FILTER (WHERE has_value) AS with_value,
       count(*) FILTER (WHERE avail_status IS NOT NULL AND avail_status <> 'UNRESOLVED') AS with_availability,
       count(*) FILTER (WHERE has_glo_grant) AS with_glo_grant,
       count(*) FILTER (WHERE patents_recorded > 0) AS with_patent_doc,
       count(*) FILTER (WHERE pre93_read > 0 OR pre93_pages > 0) AS with_pre93
FROM tract_coverage GROUP BY county_fips;

SELECT * FROM v_county_coverage;
