-- RRC drilling permits (Form W-1), statewide, January 2018 onward.
--   permit         one row per permit, latest version; surface and bottom-hole points,
--                  county, survey tract, and the well it became (by API number)
--   permit_field   the fields each permit was filed for
-- Loaded by schema/_permit_load/_load.sql (load/permit_extract.py builds it).
\set ON_ERROR_STOP on

CREATE TABLE IF NOT EXISTS stage_permit (
    permit_no text, status_no text, status_seq text, month date, county_code text, district text,
    lease_name text, well_no text, operator_no text, operator_name text, type_app text, other_expl text,
    total_depth integer, app_received date, received date, issued date, pmt_issued date, amended date,
    extended date, spud date, surface_casing date, well_status text, well_status_date date, expired date,
    cancelled date, cancel_reason text, withdrawn date, status_flag text, substandard text, rule37_case text,
    section text, block text, survey text, abstract text, acres numeric, miles numeric, direction text,
    city text, lease_ft1 numeric, lease_dir1 text, lease_ft2 numeric, lease_dir2 text, survey_ft1 numeric,
    survey_dir1 text, survey_ft2 numeric, survey_dir2 text, directional text, sidetrack text,
    horizontal text, api text, surf_lon numeric, surf_lat numeric, bhl_lon numeric, bhl_lat numeric, ecap text);
CREATE TABLE IF NOT EXISTS stage_permit_field (permit_no text, field_no text);

CREATE TABLE IF NOT EXISTS permit (LIKE stage_permit);
ALTER TABLE permit ADD COLUMN IF NOT EXISTS county_fips text;
ALTER TABLE permit ADD COLUMN IF NOT EXISTS tract_id bigint;
ALTER TABLE permit ADD COLUMN IF NOT EXISTS tract_how text;
ALTER TABLE permit ADD COLUMN IF NOT EXISTS bhl_tract_id bigint;
ALTER TABLE permit ADD COLUMN IF NOT EXISTS well_id bigint;
ALTER TABLE permit ADD COLUMN IF NOT EXISTS state text;        -- drilled | permitted | expired | cancelled | withdrawn
ALTER TABLE permit ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);
ALTER TABLE permit ADD COLUMN IF NOT EXISTS bhl_geom geometry(Point, 4326);
CREATE TABLE IF NOT EXISTS permit_field (LIKE stage_permit_field);
