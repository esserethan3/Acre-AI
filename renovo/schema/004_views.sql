-- Permian mineral platform -- views
--
-- v_owner_position is the query the file-based version could not answer:
-- one row per owner name per county, so a single owner's whole footprint
-- across every loaded county comes back in one scan.

CREATE OR REPLACE VIEW v_owner_position AS
SELECT o.name_norm,
       min(o.name)                        AS display_name,
       bool_or(o.is_entity)               AS is_entity,
       count(DISTINCT o.county_fips)      AS counties,
       count(DISTINCT i.tract_id)         AS tracts,
       count(i.id)                        AS interests,
       sum(i.decimal_interest)            AS decimal_total,
       sum(coalesce(i.val_ri, 0))         AS val_ri,
       array_agg(DISTINCT c.name ORDER BY c.name) AS county_names
FROM   mineral_owner o
JOIN   county c            ON c.fips = o.county_fips
LEFT   JOIN mineral_interest i ON i.owner_id = o.id
GROUP  BY o.name_norm;

COMMENT ON VIEW v_owner_position IS
    'Cross-county owner rollup keyed on the normalised name. Names are grouped '
    'literally -- "SMITH JOHN A" and "SMITH JOHN ALLEN" stay separate until '
    'entity resolution runs.';

-- Tract listing with the county name folded in, for the table under the map.
CREATE OR REPLACE VIEW v_tract_listing AS
SELECT t.id, t.county_fips, c.name AS county_name, t.abstract_label,
       t.survey_name, t.block, t.section, t.acres, t.owners, t.interests,
       t.absentee_pct, t.wells, t.wells_plugged, t.val_ri, t.ri_per_owner,
       t.vol12, t.last_prod, t.prod_oil_12, t.prod_gas_12, t.wells_producing,
       t.val_wi, t.val_total
FROM   survey_tract t
JOIN   county c ON c.fips = t.county_fips;

-- Wells with everything a hover card needs, so the API does no joining.
CREATE OR REPLACE VIEW v_well_card AS
SELECT w.id, w.api8, w.county_fips, c.name AS county_name, c.rrc,
       w.operator, w.lease_name, w.field_name, w.completion, w.plug_date,
       w.total_depth, w.oil_gas, w.horizontal, w.well_number, w.on_schedule,
       w.abstract, w.block, w.section, w.survey_name,
       ST_Y(w.geom) AS lat, ST_X(w.geom) AS lon,
       w.tract_id, t.abstract_label AS tract_abstract, t.owners AS tract_owners,
       w.parcel_id, p.owner_name AS surface_owner, p.care_of AS surface_care_of,
       p.mail_address AS surface_mail, p.legal_desc AS surface_legal,
       p.acres AS parcel_acres, p.market_value AS parcel_market_value,
       p.prop_id, p.instrument, p.deed_volume, p.deed_page,
       w.lease_sheet_id, l.rrc_number, l.lease_name AS sheet_lease_name,
       l.operator_name AS sheet_operator, l.ri_value, l.wi_value,
       l.ri_decimal, l.well_count, l.depth_ft
FROM   well w
JOIN   county c        ON c.fips = w.county_fips
LEFT   JOIN survey_tract t ON t.id = w.tract_id
LEFT   JOIN parcel p       ON p.id = w.parcel_id
LEFT   JOIN lease_sheet l  ON l.id = w.lease_sheet_id;

-- Loaded-county register: what the front end reads on boot.
-- Dropped rather than replaced: it selects c.*, so every column added to county
-- shifts the view's column list and CREATE OR REPLACE refuses to rename.
DROP VIEW IF EXISTS v_county_register;
CREATE VIEW v_county_register AS
SELECT c.*,
       ST_XMin(c.geom) AS min_lon, ST_YMin(c.geom) AS min_lat,
       ST_XMax(c.geom) AS max_lon, ST_YMax(c.geom) AS max_lat
FROM   county c
ORDER  BY c.name;
