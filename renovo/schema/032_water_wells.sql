-- Water wells from the Texas Water Development Board, statewide.
--
--   sdr_well          Submitted Drillers Reports: every water-well report filed by a
--                     licensed driller since ~2001 (TDLR / TWDB). Owner, location,
--                     proposed use, depth, static water level, driller.
--   sdr_plug          plugging reports for water wells (same system)
--   gwdb_well         Groundwater Database: wells the state monitors, with aquifer,
--                     latest water level and latest TDS / chloride / sulfate / nitrate
--   gwdb_level        every water-level measurement in the GWDB
--   gwdb_wq_latest    latest result per well for TDS, chloride, sulfate, nitrate
-- Each well is placed on its survey tract by location. TWDB warns that driller-
-- reported locations are not verified, so a share of points sit on the wrong tract.
-- Loaded by schema/_water_load/_load.sql (load/water_extract.py builds it).

\set ON_ERROR_STOP on

CREATE TABLE IF NOT EXISTS stage_sdr_well (
    tracking_no text, date_submitted date, owner_name text, owner_city text, owner_state text,
    owner_well_no text, county_name text, well_address text, location_desc text, elevation numeric,
    lat numeric, lon numeric, datum text, loc_verified text, known_loc_error text, grid_no text,
    type_of_work text, orig_report_no text, proposed_use text, pws_no text, drill_start date,
    drill_end date, total_depth numeric, static_level numeric, level_date date, artesian_flow numeric,
    completion text, pump_type text, pump_depth numeric, injurious_water text, company text,
    driller text, license_no text, plug_report_no text, comments text);
CREATE TABLE IF NOT EXISTS stage_sdr_plug (
    plug_no text, date_submitted date, owner_name text, owner_well_no text, county_name text,
    location_desc text, lat numeric, lon numeric, datum text, original_use text,
    original_drill_date text, plugging_method text, plugging_date date, company text, plugger text,
    license_no text, well_report_no text, comments text);
CREATE TABLE IF NOT EXISTS stage_gwdb_well (
    state_well_no text, county_name text, gcd text, aquifer_code text, aquifer_code_desc text,
    aquifer text, classification text, lat numeric, lon numeric, coord_source text, owner text,
    driller text, well_depth numeric, elevation numeric, drill_end date, drill_year text,
    well_type text, well_use text, water_level_status text, current_level_well text,
    wq_available text, reporting_agency text, sdr_report_no text, plug_report_no text,
    usgs_site text, remarks text);
CREATE TABLE IF NOT EXISTS stage_gwdb_level (
    state_well_no text, measured date, depth_lsd numeric, water_elev numeric, status text, aquifer_group text);
CREATE TABLE IF NOT EXISTS stage_gwdb_wq (
    state_well_no text, param text, sample_date date, value numeric, flag text);

CREATE TABLE IF NOT EXISTS sdr_well (LIKE stage_sdr_well);
ALTER TABLE sdr_well ADD COLUMN IF NOT EXISTS county_fips text;
ALTER TABLE sdr_well ADD COLUMN IF NOT EXISTS tract_id bigint;
ALTER TABLE sdr_well ADD COLUMN IF NOT EXISTS use_class text;
ALTER TABLE sdr_well ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);

CREATE TABLE IF NOT EXISTS sdr_plug (LIKE stage_sdr_plug);
ALTER TABLE sdr_plug ADD COLUMN IF NOT EXISTS county_fips text;
ALTER TABLE sdr_plug ADD COLUMN IF NOT EXISTS tract_id bigint;
ALTER TABLE sdr_plug ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);

CREATE TABLE IF NOT EXISTS gwdb_well (LIKE stage_gwdb_well);
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS county_fips text;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS tract_id bigint;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326);
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS last_level_date date;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS last_depth_to_water numeric;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS levels integer;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS tds numeric;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS tds_date date;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS chloride numeric;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS sulfate numeric;
ALTER TABLE gwdb_well ADD COLUMN IF NOT EXISTS nitrate numeric;

CREATE TABLE IF NOT EXISTS gwdb_level (LIKE stage_gwdb_level);
CREATE TABLE IF NOT EXISTS gwdb_wq_latest (LIKE stage_gwdb_wq);
