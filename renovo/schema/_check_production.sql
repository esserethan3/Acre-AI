-- Quick health check after _lateral_load and _prod_load. Read-only.
\pset footer off
\echo '== production loaded'
SELECT (SELECT max(month) FROM pdq_month) AS newest_month,
       (SELECT count(*) FROM pdq_lease WHERE oil_gas = 'O' AND boe_12 > 0) AS oil_leases_producing,
       (SELECT count(*) FROM pdq_lease WHERE oil_gas = 'G' AND boe_12 > 0) AS gas_wells_producing,
       (SELECT count(*) FROM pdq_well) AS rrc_completions;

\echo '== wells matched to production (how / kind)'
SELECT prod_match, prod_kind, count(*) AS wells, sum(prod_boe_12) AS boe_12
FROM well WHERE prod_kind IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2;

\echo '== share of reported production that landed on a well'
SELECT l.oil_gas, sum(l.boe_12) AS reported_boe_12,
       sum(l.boe_12) FILTER (WHERE EXISTS (SELECT 1 FROM well_prod_key k
            WHERE k.district = l.district AND k.oil_gas = l.oil_gas AND k.lease_no = l.lease_no)) AS on_wells_boe_12,
       round(100.0 * sum(l.boe_12) FILTER (WHERE EXISTS (SELECT 1 FROM well_prod_key k
            WHERE k.district = l.district AND k.oil_gas = l.oil_gas AND k.lease_no = l.lease_no))
            / nullif(sum(l.boe_12), 0), 1) AS pct
FROM pdq_lease l GROUP BY 1;

\echo '== laterals and tract splits'
SELECT (SELECT count(*) FROM well_lateral_path) AS laterals,
       (SELECT count(DISTINCT well_id) FROM well_tract_share) AS wells_split,
       (SELECT count(DISTINCT well_id) FROM well_tract_share WHERE share < 1) AS wells_on_2plus_tracts,
       (SELECT count(*) FROM well WHERE horizontal) AS horizontals_in_well_table;

\echo '== Permian counties'
SELECT c.name, c.prod_oil_12 AS oil_12, c.prod_cond_12 AS cond_12, c.prod_gas_12 AS gas_12_mcf,
       (SELECT count(*) FROM well w WHERE w.county_fips = c.fips AND w.horizontal) AS horiz,
       (SELECT count(*) FROM well w WHERE w.county_fips = c.fips AND w.horizontal
          AND EXISTS (SELECT 1 FROM well_tract_share s WHERE s.well_id = w.id)) AS horiz_split,
       (SELECT count(*) FROM well w WHERE w.county_fips = c.fips AND w.prod_kind LIKE '%G%'
          AND coalesce(w.prod_gaswell_12, 0) > 0) AS gas_wells
FROM county c
WHERE c.name IN ('Midland','Martin','Howard','Andrews','Ector','Reeves','Loving','Ward','Winkler',
                 'Culberson','Pecos','Upton','Reagan','Glasscock')
ORDER BY c.prod_gas_12 DESC NULLS LAST;

\echo '== check tract: A-776 and A-82 (Martin Blk 35)'
SELECT t.abstract_label, t.vol12, t.prod_oil_12, t.prod_gas_12, t.wells_producing
FROM survey_tract t WHERE t.county_fips = '48317' AND t.abstract_label IN ('A-776', 'A-82', '776', '82');

\echo '== lease sheet check'
SELECT action, count(*) FROM lease_sheet_fix GROUP BY 1;
