#!/usr/bin/env python3
"""Which water datasets hold records in which county → data/water/county_coverage.json
and platform/docs/water-county-coverage.md.

What. Every water store ACRE reads at render time is counted per county: by
the county field the store carries, by the county polygon a point falls
in (data/boundaries/tx_counties.geojson, Census TIGER), or by the county
keys a planning record names. The result is a 254-row matrix (counts per
dataset per county), a per-dataset tally of counties with at least one
record, and the counties with the fewest datasets — the acquisition gaps.

What it is not. A count is records held, not water: a county with no
BRACS well has no BRACS study, not fresh water; a county with no gauge
has no gauge. Statewide stores that cover every county by construction
(the state water plan, the drought map, design storms, CCN release) are
listed as such and not counted as evidence of anything.

Usage:
  python3 platform/bulk/build_water_county_coverage.py
"""
from __future__ import annotations

import datetime as _dt
import gzip
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
W = os.path.join(ROOT, "data", "water")
OUT_JSON = os.path.join(W, "county_coverage.json")
OUT_MD = os.path.join(ROOT, "platform", "docs", "water-county-coverage.md")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
GWDB_WELLS = os.path.join(ROOT, "data", "gwdb", "wells.parquet")
STATEWIDE = ("State water plan 2022 and 2027 (county tables)", "Water use survey estimates by county and category (2000 onward)", "Groundwater pumpage estimates by county, aquifer and category (1980 onward)", "Water use by source — groundwater, surface water and reuse (2000 onward)", "Drought Monitor (county shares, weekly)", "NOAA Atlas 14 design storms (grid)",
             "CCN release screening (county rules)", "Rainfall normals, evaporation quads, planning areas (overlays)")
DATASETS = (   # key, label, store file, how the county is found
    ("gwdb_wells", "GWDB observation wells", "gwdb/wells.parquet", "county field"),
    ("gwdb_quality", "GWDB wells with chemistry", "gwdb/wells.parquet", "county field"),
    # THREE SEPARATE MEASURES, BECAUSE ONE WOULD OVERSTATE. gwdb_wells above
    # counts wells TWDB has inventoried, and it reaches 254 of 254 — which reads
    # as complete statewide water-level coverage and is not. These count the
    # measurements themselves, the counties still being measured, and the far
    # smaller set of wells holding enough comparable history to fit a trend.
    ("gwdb_levels", "GWDB usable water-level measurements", "gw_levels_county.json", "county field"),
    ("gwdb_levels_recent", "wells measured in the last ten years", "gw_levels_county.json", "county field"),
    ("gwdb_levels_trendable", "wells with enough history to fit a level trend",
     "gw_levels_county.json", "county field"),
    ("gwdb_construction", "GWDB wells with a construction record", "gwdb_construction.json", "county field"),
    ("gwdb_lithology", "GWDB wells with a driller's log", "gwdb_lithology.json", "county field"),
    ("gwdb_chemistry", "GWDB wells with a chemistry panel", "gwdb_chemistry.json", "county field"),
    ("gwdb_hardness", "GWDB wells with a hardness result", "gwdb_chemistry.json", "county field"),
    ("gwdb_sulfate", "GWDB wells with a sulfate result", "gwdb_chemistry.json", "county field"),
    ("gwdb_welltest", "GWDB wells with a recorded well test", "gwdb_welltest.json", "county field"),
    ("sdr_tech_wells", "driller-report wells with a level, test or strata record", "sdr_tech.json", "county field"),
    ("pumpage_entities", "entities the water use survey records pumping groundwater here",
     "entity_pumpage.json", "county field"),
    ("usgs_gw_sites", "USGS-measured groundwater sites", "usgs_gwlevels.json", "county field"),
    ("wqp_stations", "Water Quality Portal stations with results", "wqp_stations.json", "county field"),
    ("wqp_measured", "portal stations with a screened measurement", "wqp_results.json via wqp_stations", "county field"),
    ("flow_sites", "gauges and springs with flow statistics", "flow_stats.json", "point"),
    ("gauge_conditions", "gauges with a daily mean this water year set against the day-of-year percentiles of USGS's approved daily means (current conditions — the record is gauges.json, the climatology flow_stats.json)", "gauge_conditions.json.gz", "point"),
    ("spring_flow_sites", "springs with a USGS daily discharge record (the record itself — daily means back to 1927 at Comal Springs — not the day-of-year climatology in flow_stats)", "spring_flow.json.gz", "point"),
    ("usgs_spring_measurements", "registered springs USGS has measured on a visit (field discharge measurements 1894 on — a visit's reading, not the gauged springs' daily record)", "usgs_spring_measurements.json.gz", "USGS county field, else point"),
    ("subsidence_gnss", "GNSS monuments with a measured subsidence rate", "subsidence.json", "point"),
    ("district_register_wells", "wells on a district's own published register (High Plains UWCD from its own server; 23 districts on the Halff GMS server, Middle Pecos among them; a consultant's Prairielands subset; Kinney's monitoring points)", "district_well_registers.json.gz", "county field, else point"),
    ("district_wq_wells", "wells in a district's own water-quality sampling network (Panhandle GCD) or its published sample tables (Evergreen UWCD)", "district_water_quality.json", "county field, else point"),
    ("district_level_wells", "wells with a water-level series in a district's OWN monitoring network (the networks the districts publish "
     "through public services, pages and sheets: High Plains, Panhandle, Middle Pecos, Mid-East Texas, South Plains, Hickory, "
     "Headwaters, Brazos Valley, Coastal Plains, Clearwater, Panola County, Southeast Texas, Post Oak Savannah, Sutton County, Sandy Land, Evergreen) — the district's readings, kept apart from TWDB's GWDB", "district_water_levels.json", "county field, else the well's position"),
    ("district_production_units", "a district's own allocation units as a public layer (North Plains GCD's Groundwater Production Units)", "district_production_units.json", "county by centroid"),
    ("district_drilling_permits", "a district's own drilling-permit register as a public layer (North Plains GCD, 1950 to date)", "district_drilling_permits.json", "county by expected position"),
    ("district_atlas_contours", "contour lines of a district's own aquifer atlas (High Plains UWCD 2026: water table, saturated thickness, base of aquifer)", "district_aquifer_atlas.json", "county by line midpoint"),
    ("district_study_tests", "a district's own pump-test and sampling study (High Plains UWCD's Dockum study: flow tests and TDS samples)", "district_aquifer_atlas.json via flow_tests and grab_samples", "county field, else point"),
    ("eaa_monitoring_wells", "the Edwards Aquifer Authority's own monitoring wells with a daily-high water-elevation record (1932 onward)", "eaa_wells.json", "county field, else point"),
    ("bracs_wells", "BRACS salinity records", "bracs.json", "county field, else point"),
    ("pws_sources", "PWS source wells and intakes", "pws_sources.json", "point"),
    ("pws_restrictions", "systems reporting restrictions", "pws_restrictions.json", "county field"),
    ("water_loss", "systems with a water loss audit", "water_loss.json", "county field (latest audit)"),
    ("capture_systems", "systems with a capture zone", "overlays/capture_zones.geojson", "zone bbox centre"),
    ("outfalls", "TCEQ outfalls", "outfalls.json", "county field"),
    ("dmr_outfalls", "outfalls with FY reported flow", "dmr_flows.json via outfalls", "county field"),
    ("permit_flow_outfalls", "outfalls with a design flow", "npdes_permits.json via outfalls", "county field"),
    ("wq_permits", "TCEQ water quality individual permits, active or pending", "wq_permits.json", "county field"),
    ("wq_permits_unmapped", "of those, on no mapped outfall (MS4s apart)", "wq_permits.json via outfalls",
     "county field"),
    ("wq_permits_pending_unmapped", "of those, pending applications", "wq_permits.json via outfalls", "county field"),
    ("wq_general_permits", "TCEQ water quality general permit authorizations, active or pending", "wq_general_permits.json",
     "county field"),
    ("wq_general_cafo", "of those, concentrated animal feeding operations", "wq_general_permits.json", "county field"),
    ("wq_general_concrete", "of those, concrete production facilities", "wq_general_permits.json", "county field"),
    ("wq_general_unplaced", "of those, over a mile outside their own record's county", "wq_general_permits.json",
     "county field"),
    ("lpst_releases", "TCEQ leaking petroleum storage tank releases reported", "lpst_sites.json", "county field"),
    ("lpst_open", "of those, still open", "lpst_sites.json", "county field"),
    ("lpst_unplaced", "of those, never measured from (no point, or one over a mile out)", "lpst_sites.json",
     "county field"),
    ("remediation_vcp", "TCEQ Voluntary Cleanup Program sites", "remediation_sites.json", "county field"),
    ("remediation_ihwca", "TCEQ Industrial and Hazardous Waste Corrective Action sites", "remediation_sites.json",
     "county field"),
    ("remediation_iop", "TCEQ Innocent Owner/Operator Program sites", "remediation_sites.json", "county field"),
    ("remediation_unplaced", "of those, never measured from (a point over a mile outside the county)",
     "remediation_sites.json", "county field"),
    ("apo_active", "TCEQ aggregate production operations (quarries and pits), active registrations", "apo_sites.json",
     "county field"),
    ("apo_unplaced", "of those, over a mile outside their own record's county", "apo_sites.json", "county field"),
    ("tri_water", "EPA TRI facilities that reported a release to water, 1987 on", "tri_releases.json", "county field"),
    ("tri_underground", "EPA TRI facilities that reported an underground injection, 1987 on", "tri_releases.json",
     "county field"),
    ("tri_unplaced", "of those, never measured from (a point over a mile outside the county)", "tri_releases.json",
     "county field"),
    ("nid_dams", "USACE National Inventory of Dams structures", "nid_dams.json", "county field"),
    ("nid_high_hazard", "of those, of high hazard potential", "nid_dams.json", "county field"),
    ("nid_poor_condition", "of those, assessed poor or unsatisfactory", "nid_dams.json", "county field"),
    ("nid_unplaced", "of those, never measured from (a point over a mile outside the county)", "nid_dams.json",
     "county field"),
    # RESEARCHED VERSUS FOUND. Every county has the full weekly record, so the
    # first column is a 254 that means only "the record was read". The second is
    # the finding: counties that have actually spent a quarter of the last
    # twenty-six years at severe drought or worse.
    ("drought_history_weeks", "weekly Drought Monitor maps held", "drought_history.json", "county FIPS"),
    ("drought_D2_quarter_of_weeks", "counties at severe drought or worse in >= 25% of weeks",
     "drought_history.json", "county FIPS"),
    # MAPPED SOIL, NOT AQUIFER. Counted here because a seasonal water table
    # governs septic and foundation feasibility, which is a water question about
    # a tract; it is never a groundwater supply and the site clause says so.
    # Two measures: map units held, and map units SSURGO gives a water-table
    # depth for — most Texas map units have none, which is a finding.
    ("soil_map_units", "SSURGO map units with water and drainage attributes", "soil_water.json", "county name"),
    ("soil_units_with_water_table", "map units with a seasonal water-table depth",
     "soil_water.json", "county name"),
    ("soil_units_water_table_60cm", "map units with a water table within 60 cm",
     "soil_water.json", "county name"),
    ("gauges", "USGS stream gauges", "gauges.json", "point"),
    # SEPARATE AGAIN, FOR THE SAME REASON AS THE WATER LEVELS. A county with a
    # gauge is not a county that knows what its river is doing: most gauges hold
    # too little of the common window to fit a trend, and most fitted gauges show
    # no direction the Mann-Kendall test can detect once the false-discovery rate
    # is applied across every gauge at once.
    ("gauges_trend_fitted", "gauges holding enough record to fit a flow trend", "gauges.json", "point"),
    ("gauges_trend_detectable", "gauges whose flow direction is detectable after FDR", "gauges.json", "point"),
    ("flood_gauges", "NWS flood-stage gauges", "flood_stages.json", "county field"),
    # A county's flood record (NOAA Storm Events, 1996 on): events filed under the county, or under a forecast zone the
    # NWS correlation file places in it. A report is where flooding was observed, not its extent.
    ("flood_events", "NOAA Storm Events flood, flash flood, coastal flood and surge events (1996 on)", "flood_events.json",
     "county code"),
    ("high_water_marks", "USGS high-water marks surveyed after a flood (STN)", "high_water_marks.json", "county field"),
    # A county's own NFIP community (the county outside its cities) with a row in FEMA's Community Status Book; the
    # county-to-community tie is FEMA's community layer. A county without one has not joined and is not sanctioned.
    ("nfip_communities", "FEMA NFIP Community Status Book: the county's own community listed", "nfip_communities.json",
     "county code"),
    # Flood mitigation projects, evaluations and strategies the amended 2023 regional flood plans name for the county.
    ("flood_plan_projects", "TWDB regional flood plan projects, evaluations and strategies (2023 plans)", "flood_plan_projects.json",
     "county field"),
    # The projects TWDB's Flood Infrastructure Fund has committed money to in the county.
    ("flood_funding", "TWDB Flood Infrastructure Fund commitments (projects)", "flood_funding.json", "county field"),
    # The pieces of TWDB's provisional Flash Flood Risk Area (Senate Bill 3) in the county: the law covers only the 30
    # counties of the July 2025 disaster declaration.
    ("flash_flood_risk", "TWDB SB 3 provisional flash flood risk area pieces (the July 2025 declaration's 30 counties)",
     "flash_flood_risk.json", "county field"),
    # FEMA Flood Mitigation Assistance projects TWDB maps (its 2015-2022 applications), by the county holding each point.
    ("flood_fma", "FEMA Flood Mitigation Assistance projects TWDB maps (2015-2022 applications)", "flood_fma.json",
     "county code"),
    # FEMA Hazard Mitigation Assistance flood work funded (buyouts, elevations, floodproofing, flood control), by the
    # counties each subapplication names; one naming several counts in each.
    ("hma_mitigation", "FEMA Hazard Mitigation Assistance flood work funded (buyouts, elevations, floodproofing, flood "
     "control)", "hma_mitigation.json", "county code"),
    # The 2023 regional flood plans' floodplain management practices table: one entry per county (and per city, which the
    # county count does not add).
    ("floodplain_practices", "counties whose floodplain management practices the 2023 regional flood plans recorded",
     "floodplain_practices.json", "county name, joined to its code"),
    # The low water crossings of the 2023 regional flood plans' existing-condition flood exposure, by the county each names.
    ("low_water_crossings", "low water crossings the 2023 regional flood plans map", "low_water_crossings.json",
     "county field"),
    # The reservoir sites and stream segments the Legislature designated under Water Code § 16.051, or the 2027 State
    # Water Plan recommends: a site in each county TWDB's file names for it, a segment in each county it runs 100 m in.
    ("unique_sites", "unique reservoir sites and stream segments, designated or recommended (Water Code § 16.051)",
     "unique_sites.json", "county field (sites), counties crossed (segments)"),
    # FEMA's letters of map amendment and of map revision based on fill (the NFHL's layer 34), by the county holding each
    # letter's point; the LOMR areas beside them are not counted here.
    ("flood_map_changes", "FEMA letters of map amendment and revision based on fill (NFHL)", "flood_map_changes.json",
     "point"),
    # FEMA's effective FIRM panels (the NFHL's layer 3), by the county each panel's map is for: a countywide map's county
    # from its DFIRM id, a community-based map's from the Community Status Book. A panel reaching past the county line
    # counts for its map's county only; the preliminary and pending maps beside them are not counted here.
    ("flood_map_status", "FEMA digital FIRM panels in effect (NFHL), by the county of each panel's map",
     "flood_map_status.json", "county field (the map's county)"),
    # FEMA's base flood elevation lines and its cross-sections with a regulatory water surface elevation (the NFHL's
    # layers 16 and 14), by the county holding each line's first vertex.
    ("flood_elevations", "FEMA base flood elevation lines and cross-sections with a water surface (NFHL)",
     "flood_elevations.json.gz", "point (each line's first vertex)"),
    # FEMA's Limit of Moderate Wave Action on coastal maps (the NFHL's layer 19), by the county holding each line's
    # first vertex.
    ("wave_action", "FEMA Limit of Moderate Wave Action lines (NFHL)", "wave_action.json.gz", "point (each line's first vertex)"),
    # NOAA's long-term tide stations with a sea level trend (CO-OPS), by the county holding each station.
    ("tide_stations", "NOAA tide stations with a sea level trend (CO-OPS)", "tide_stations.json", "point (the station)"),
    # NOAA's storm surge risk maps (NHC's SLOSH MOMs): 7.5 arc-second cells with flooded ground at some hurricane
    # category, by the county holding each cell's centre (counted by the builder, read from the store's meta).
    ("storm_surge", "NOAA storm surge risk map cells with flooded ground at some category (NHC SLOSH MOMs, v4)",
     "storm_surge.json.gz", "cell (7.5 arc-seconds, by its centre)"),
    # Structures with repeated NFIP flood claims (FEMA's multiple-loss file), by the county code FEMA files each under.
    ("nfip_multiple_loss", "FEMA NFIP structures with repeated flood claims (multiple-loss file)", "nfip_multiple_loss.json",
     "county code"),
    # FEMA's disaster assistance registrations with flood damage (Individuals and Households Program, Texas flood
    # disasters since 2015), by the county code of the census tract FEMA geocodes each damaged dwelling to.
    ("flood_assistance", "FEMA disaster assistance registrations with flood damage (flood disasters since 2015)",
     "flood_assistance.json", "census tract (its county code)"),
    ("springs", "USGS springs", "springs.json", "county code"),
    ("swqm", "TCEQ SWQM stations", "swqm_stations.json", "county field"),
    ("reservoirs", "monitored reservoirs", "reservoirs.json", "point"),
    ("gw_contamination", "groundwater contamination cases", "gw_contamination.json", "county field"),
    ("rrc_contamination_cases", "of those, cases the Railroad Commission reported", "gw_contamination.json", "county field"),
    # OILFIELD WATER (platform/docs/oilfield-water-from-held-data.md): where oilfield water was sought, who else draws
    # on the water, the band operators buy, and the oil and gas reading of the contamination and discharge stores.
    ("oilfield_supply_reports", "drillers' reports filed for oilfield water (TWDB ProposedUse Rig Supply or Fracking Supply, "
     "the digitised record from 2000)", "oilfield_supply_wells.json.gz", "the county the report names, else point"),
    ("oilfield_register_wells", "wells a district's own register lists under an oilfield use, in the district's own word "
     "(rig, frac, oil and gas) — counts from the registers' county roll-ups, no row carried",
     "oilfield_supply_wells.json.gz via meta.registers", "the roll-up's county"),
    ("og_coded_outfalls", "TCEQ-mapped outfalls whose ICIS-NPDES record carries an oil and gas SIC code (1311, 1381, 1382, "
     "1389 — the codes EPA named for its review of produced-water discharges)", "npdes_sics.json via outfalls", "county field"),
    ("mining_pumpage_aquifers", "aquifers TWDB estimates MINING pumped groundwater from in the latest year (its mining "
     "category: oil and gas with frac sand, sand, gravel and quarrying)", "gw_pumpage.json", "county field"),
    ("brackish_band_zone_wells", "BRACS wells whose TWDB zone ladder shows an interval in the 1,000–9,999 mg/L band "
     "(slightly or moderately saline)", "bracs.json", "county field, else point"),
    ("brackish_band_tds_wells", "BRACS GIS wells with a measured or log-interpreted TDS in the 1,000–9,999 mg/L band",
     "bracs_geology.json", "county field, else point"),
    ("produced_water_samples", "samples of water produced with oil or gas in USGS's compilation (National Produced Waters "
     "Geochemical Database v3.0), however USGS placed them", "produced_water_chem.json.gz", "the county USGS gives the sample"),
    ("produced_water_samples_measurable", "of those, measured from on the produced-water line: their own coordinate, inside "
     "or within a mile of that county", "produced_water_chem.json.gz", "the county USGS gives the sample"),
    ("produced_water_discharge_applications", "pending TPDES applications to discharge treated produced water, confirmed "
     "from each application's own notice package (TCEQ's pending list)", "produced_water_permits.json", "the county TCEQ lists"),
    ("rrc_wellbores", "oil and gas wellbores the Railroad Commission maps (its GIS bottom spots), with or without an API "
     "number", "rrc_wellbores.json.gz", "the county code the API number carries"),
    ("rrc_wellbores_no_record", "of those, with neither a W-3 plugging record nor casing on file in the digital tables",
     "rrc_wellbores.json.gz", "the county code the API number carries"),
    ("surface_casing_wells", "oil and gas wells completed since 2014 whose casing record shows a surface string, placed at "
     "their surface hole (the usable-water bound reads their shoes)", "surface_casing.json.gz",
     "the county code the API number carries"),
    ("earthquakes_located", "earthquakes USGS ComCat locates (TexNet's catalogue among its contributors; dense only since 2017)",
     "seismicity.json.gz", "point"),
    ("earthquakes_m3", "of those, of magnitude 3 or more", "seismicity.json.gz", "point"),
    ("uic_disposal_wells", "disposal wells in the Commission's UIC records (type 1, W-14 into a nonproductive zone; type 2, H-1 "
     "into a productive zone)", "uic_wells.json.gz", "point"),
    ("uic_disposal_reporting", "of those, reporting on Form H-10 in the store's twelve-month window", "uic_wells.json.gz", "point"),
    ("uic_disposal_pressure_tested", "of those, having filed a bottom-hole pressure or step-rate test with the Commission's UIC "
     "section", "uic_tests.json", "the disposal well's point"),
    ("texnet_injection_wells", "disposal wells listed in TexNet's Injection Volume Reporting Tool, where the Railroad "
     "Commission's December 2023 notice has Permian disposal wells report daily volume and pressure",
     "texnet_injection.json.gz", "the county TexNet gives the well, else point"),
    ("texnet_injection_reporting", "of those, reporting a day in the store's twelve-month window", "texnet_injection.json.gz",
     "the county TexNet gives the well, else point"),
    ("frac_jobs", "hydraulic fracturing jobs disclosed to FracFocus, one a job (its download of 2026-10-29)",
     "fracfocus_tx.json.gz", "the county the disclosure names"),
    ("frac_jobs_with_water_sources", "of those, stating where their water came from (FracFocus's 4.0 form, from December 2023)",
     "fracfocus_tx.json.gz", "the county the disclosure names"),
    ("orphan_wells", "wells on the Railroad Commission's monthly orphan list: inactive at least 12 months, the operator's "
     "Form P-5 delinquent more than 12", "orphan_wells.json.gz", "the county the list names"),
    ("rrc_waste_sites", "commercial waste disposal sites on the Railroad Commission's map, by permit type (reclamation "
     "plants and stationary treatment facilities)", "rrc_waste_sites.json", "the county the layer names"),
    # The oil package (2026-11-09): RRC's H-8 loss reports, and the GWDB wells sampled for salinity years apart.
    ("h8_loss_reports", "oilfield loss reports filed with the Railroad Commission on Form H-8, 2009 on, one a report (the "
     "yearly workbooks of 2026-11-09)", "h8_spills.json.gz", "the county the report names"),
    ("h8_loss_reports_reaching_water", "of those, reports the operator marked as reaching water", "h8_spills.json.gz",
     "the county the report names"),
    ("salinity_trend_wells", "GWDB wells and springs sampled for chloride or dissolved solids on dates at least three years "
     "apart", "salinity_trends.json", "county field"),
    ("salinity_trend_rising", "of those, wells or springs whose latest chloride or dissolved-solids result is at least half "
     "again the first and 100 mg/L above it, neither a reporting limit", "salinity_trends.json", "county field"),
    ("district_oilfield_rules_read", "counties under a district whose own rules on oilfield water were read by hand into an "
     "oilfield: block (rig supply, frac and production water, registration, metering, export, short-term permits)",
     "district_rules.yaml", "the counties the district directory records for the district"),
    ("district_frac_water_answered", "of those, under a district whose rules answer whether frac water needs a permit, "
     "rather than staying silent", "district_rules.yaml", "the counties the district directory records for the district"),
    ("disposal_wells", "RRC disposal wells", "disposal_wells.json", "point"),
    ("dfc", "adopted DFC records naming the county", "dfc_2021.json", "county keys"),
    ("dfc_via_district", "counties reached only through the district crosswalk", "dfc_2021.json", "county keys"),
    ("ters", "TERS county rows", "ters.json", "county key"),
    ("water_districts", "TCEQ water districts recorded in the county", "water_districts.json",
     "the county TCEQ recorded on the district"),
    ("water_districts_active", "of those, active in TCEQ's Water Districts Database", "water_districts.json",
     "the county TCEQ recorded on the district"),
    ("watershed_plans", "§319 watershed protection plans over the county", "watershed_plans.json",
     "measured overlap of the plan's own polygon with the county boundary"),
    ("watershed_plans_accepted", "of those, EPA-accepted", "watershed_plans.json",
     "measured overlap of the plan's own polygon with the county boundary"),
    ("conservation_reporting", "systems with a TWDB water-use/loss/conservation reporting requirement",
     "water_conservation.json", "the county TWDB recorded on the system"),
    ("conservation_gpcd_reported", "of those, with a total GPCD reported in a WCP annual report",
     "water_conservation.json", "the county TWDB recorded on the system"),
    ("desal_plants", "TWDB-mapped desalination plants", "desal_plants.json",
     "the county TWDB recorded on the plant"),
    ("desal_plants_operating", "of those, TWDB status Operating", "desal_plants.json",
     "the county TWDB recorded on the plant"),
    ("puc_rate_regulated_utilities", "water/sewer utilities the PUC rate-regulates", "puc_water_utilities.json",
     "every county PUC records the utility serving"),
    ("district_fee_finding", "districts whose own rules were read for a production fee", "district_fees.json",
     "the counties the district directory records for the district"),
    ("district_fee_rate_in_rules", "of those, whose rules settle a PRODUCTION rate", "district_fees.json",
     "the counties the district directory records for the district"),
    ("district_export_rate_in_rules", "of those, whose stated rate is on EXPORTED water instead", "district_fees.json",
     "the counties the district directory records for the district"),
    ("district_fee_schedule_published", "districts publishing a fee schedule, which was downloaded and read",
     "district_fee_schedules.json", "the counties the district directory records for the district"),
    ("district_fee_rate_in_schedule", "of those, whose schedule states a rate priced by VOLUME of water",
     "district_fee_schedules.json", "the counties the district directory records for the district"),
    ("district_fee_schedule_seen_by_ocr", "of those, whose schedule is a SCAN read only by OCR, not yet by a person",
     "district_fee_schedules.json", "the counties the district directory records for the district"),
    ("gam_grid_cells", "counties a TWDB groundwater availability model's GRID computes over",
     "gam_grids.json", "the county TWDB stamps on each model cell, or the county the cell's centre falls in"),
    ("gam_models_covering", "of those, covered by more than one model", "gam_grids.json",
     "the county TWDB stamps on each model cell, or the county the cell's centre falls in"),
    ("gam_modelled_flow_properties", "of those, where the model's own FLOW PROPERTIES are held for that county "
     "(hydraulic conductivity, storage, cell thickness — MODEL INPUTS, never a measurement)",
     "gam_county_properties.json",
     "the county TWDB stamps on the model cell the properties row belongs to"),
    ("district_mgmt_plan_held", "counties under a district whose TWDB-approved management plan is held here",
     "district_mgmt_plans.json", "the counties the district directory records for the district"),
    ("district_rules_inside_the_plan", "of those, where the plan carries the district's own adopted rules",
     "district_mgmt_plans.json", "the counties the district directory records for the district"),
    ("district_mgmt_plan_read_by_ocr", "counties whose district's plan arrived as a SCAN and was read by OCR",
     "district_plan_ocr.json", "the counties the district directory records for the district"),
    ("dfc_county_scale_in_the_report", "counties whose management area adopted a desired future condition "
     "FOR THAT COUNTY in a table inside its own explanatory report (a scale TWDB's summary sheet does not print)",
     "dfc_county_conditions.json", "the county the report's own county-scale table names"),
    ("dfc_area_wide_reaching_the_county", "counties reached by an adopted condition whose extent is the whole "
     "management area — one figure, never divided among the area's counties",
     "dfc_county_conditions.json", "the counties the report names, or TWDB's management-area boundary"),
    ("dfc_adopted_condition_does_not_bind", "counties inside a management area that its adopted condition does "
     "NOT bind, because a subsidence district created for another purpose regulates there",
     "dfc_county_conditions.json", "the counties the report names as not bound"),
    ("dfc_flow_condition_in_the_report", "of those, whose adopted condition is a FLOW in acre-feet per "
     "month of spring and stream discharge under a repeat of the drought of record — a different quantity "
     "from feet of drawdown and never summed with it", "dfc_county_conditions.json",
     "the county the report's own county-scale table names"),
    ("eaa_program_governs", "counties inside the Edwards Aquifer Authority, where the Edwards (BFZ) has "
     "NO adopted desired future condition and a statutory pool of rights and a critical-period programme "
     "govern instead", "eaa_program.json",
     "the counties the Authority's own TWDB-approved management plan names"),
    ("eaa_permits_in_the_register", "of those, counties the Authority's published Permit Holders List "
     "actually names on a permit — the pool is closed and essentially fully issued, so this counts where "
     "the issued rights sit, not where water is available", "eaa_permits.json",
     "the county the Authority's own register records on the permit"),
    ("eaa_base_irrigation_held", "of those, counties holding BASE irrigation groundwater, which must pass "
     "with the ownership of the historically irrigated land rather than being sold away from it",
     "eaa_permits.json",
     "the county the Authority's own register records on the permit"),
    ("dfc_district_tracking", "counties whose groundwater district publishes its OWN year-by-year tracking of the "
     "desired future condition (Headwaters: the DFC figure it applies to its monitor wells, their yearly averages and drawdown "
     "from the baseline, the MAG it applies and its permitted-plus-exempt demand; North Plains: county by county, its select "
     "monitor wells' average depth to water and decline, the saturated thickness and production against the MAG; Clearwater: "
     "by Trinity layer, its DFC figure and trend, MAG, permits, production and what it counts as available; Wintergarden: its "
     "monitor wells' drawdown since 2012 against the 49-foot DFC; Panhandle: by county and aquifer, the MAG it applies by decade, its production, its saturated-thickness estimate and its District-wide level changes) — the "
     "district's statement beside the adopted condition, not a compliance finding", "dfc_district_tracking.json", "the district's own counties"),
    ("twdb_recorder_wells", "TWDB's automated water-level recorder wells (Water Data for Texas: hourly readings folded to daily highs; the well's county as the site records it, else its position)", "twdb_recorder_wells.json.gz", "county field, else point"),
    ("district_rainfall_tables", "counties whose groundwater district publishes its OWN rainfall table (Cow Creek GCD's Kendall County table, 1893 on: a NWS station's record to May 2011, then the CoCoRaHS county average) — a county's rainfall context, never rain at a parcel", "district_rainfall.json", "the table's county"),
    ("ghcn_precip_stations", "NOAA GHCN-Daily precipitation stations read here (National Weather Service cooperative and first-order stations whose daily record is current or thirty-plus years long) — a station's observed totals as the county's rainfall context, never rain at a parcel", "ghcn_precip.json.gz", "point"),
    ("nclimdiv_county", "NOAA's nClimDiv county series (monthly precipitation and the Palmer drought indices NCEI estimates for each county's area, 1895 on) — the county's own century-long context, never a gauge and never rain at a parcel", "nclimdiv_county.json.gz", "county field"),
    ("ghcn_cocorahs_gauges", "CoCoRaHS volunteer rain gauges read from GHCN-Daily (the US1 stations that still report and have spanned five years; the other volunteer gauges are inventoried, not read) — a volunteer's daily totals as the county's rainfall context, never rain at a parcel", "ghcn_precip.json.gz", "point"),
    ("dfc_non_relevant_via_district", "counties where an aquifer is declared NON-RELEVANT for joint "
     "planning by a designation that names the AUTHORITY rather than the county, so no condition was "
     "adopted for it", "dfc_county_conditions.json",
     "the counties the named authority's own published extent covers"),
    ("pws_facility_systems", "active public water systems SDWIS holds a facility inventory for — how many "
     "wells, plants and storage each operates. An inventory, never a capacity: SDWIS carries no design flow",
     "pws/facilities.json", "SDWIS's own county_served on the system"),
    ("pws_systems_that_only_buy", "of those, systems that operate NO source of their own and buy every drop "
     "through a connection from another system, so whether a new load could be served is the seller's question",
     "pws/facilities.json", "SDWIS's own county_served on the system"),
    ("pws_treatment_recorded", "of those, systems SDWIS holds a treatment record for — what the utility "
     "does to its own water, which is not a measurement of the water under any tract",
     "pws/facilities.json", "SDWIS's own county_served on the system"),
    ("pws_treats_a_raw_water_constituent", "of those, systems treating for iron, manganese, hardness, "
     "inorganics, organics, radionuclides or taste and odour — steps a utility installs because something "
     "is in the water it draws, as against disinfection and corrosion control, which every system runs",
     "pws/facilities.json", "SDWIS's own county_served on the system"),
    ("pws_categorical_report", "of those, systems that file TWDB's categorical report — metered "
     "connections and metered volume split by customer class, which is who the utility ALREADY SERVES "
     "rather than where it may serve", "pws_connections.json",
     "SDWIS's own county_served on the joined system"),
    ("pws_meters_industrial", "of those, systems already metering INDUSTRIAL customers. Not a capacity "
     "and not a commitment, but a different starting point from a utility that has only served houses",
     "pws_connections.json", "SDWIS's own county_served on the joined system"),
    ("pws_monthly_intake_recent", "systems whose MONTHLY intake TWDB carries in a filing no more than "
     "two years behind its newest — the only monthly water figure in this project, and the one that says "
     "how hard a system's heaviest month is", "municipal_intake.json",
     "the county TWDB's own intake report records on the entity"),
    ("pws_peaks_above_two", "of those, systems whose heaviest month is at least twice their average "
     "reporting month — the constraint a new load meets first, which an annual figure hides",
     "municipal_intake.json", "the county TWDB's own intake report records on the entity"),
    ("pws_meters_reuse", "of those, systems already METERING RECLAIMED WATER to customers — an "
     "alternative supply a utility is distributing today, which is a different thing from a permitted "
     "discharge and is not an available supply for anyone else", "pws_connections.json",
     "SDWIS's own county_served on the joined system"),
    ("pws_lcr_record", "ACTIVE systems with a LEAD-AND-COPPER tap-sampling record in SDWIS — the 90th "
     "percentile of lead across the homes sampled, per round since 1992, the one tap-water chemistry figure EPA "
     "holds per system; a statistic over the sampled homes' plumbing, never a measurement at any property, and "
     "a recorded zero read as a nondetect", "pws_lcr.json", "SDWIS's own county_served on the system"),
    ("pws_lcr_latest_lead_at_al", "of those, systems whose LATEST completed round put the 90th-percentile "
     "tap at or above the 0.015 mg/L lead action level — a trigger for the system to act on its corrosion "
     "control, not a health-based maximum and not a source-water finding", "pws_lcr.json",
     "SDWIS's own county_served on the system"),
    ("pws_survey_on_record", "ACTIVE systems with a SANITARY SURVEY on record in SDWIS's site visits — the "
     "state's inspection of the source, treatment, storage, pumps, distribution, management, compliance, "
     "data, security and finances on EPA's seven-code scale; how the plant was FOUND, never the water",
     "pws_site_visits.json", "SDWIS's own county_served on the system"),
    ("pws_survey_significant_latest", "of those, systems whose LATEST survey found a SIGNIFICANT DEFICIENCY in "
     "at least one category — the inspector's finding about the plant on the day of the visit, not a "
     "measurement of the water and not a statement about supply", "pws_site_visits.json",
     "SDWIS's own county_served on the system"),
    ("pws_violation_record", "ACTIVE systems with a VIOLATION record in SDWIS — every violation with its category, "
     "health-based flag, contaminant, period and return-to-compliance date, per system back to 1978; a record of "
     "what the system failed to do or exceeded, never a measurement of the water", "pws_compliance.json",
     "SDWIS's own county_served on the system"),
    ("pws_health_violation_since_2020", "of those, systems with a HEALTH-BASED violation (an MCL, MRDL or treatment-"
     "technique failure, as EPA classes it) in a period beginning 2020 or later — monitoring and reporting "
     "violations are never counted here", "pws_compliance.json", "SDWIS's own county_served on the system"),
    ("pws_health_violation_open", "of those, systems with a health-based violation carrying NO return-to-compliance "
     "date — open in the record, which is a statement about the record and not about the tap",
     "pws_compliance.json", "SDWIS's own county_served on the system"),
    ("pws_exceedance_measured_since_2020", "of those, systems with an MCL or MRDL violation since 2020 that carries "
     "the measured value behind it — the compliance figure SDWIS recorded for that period at the system's own "
     "sampling points, verbatim with its unit and the federal level; never a measurement at a parcel",
     "pws_compliance.json", "SDWIS's own county_served on the system"),
    ("pws_formal_action_since_2020", "ACTIVE systems with a FORMAL enforcement action recorded in SDWIS since 2020 "
     "— a formal notice of violation, an administrative order, a boil-water order, a hook-up ban or a court "
     "action; the state's dated response, never a measurement of the water, and informal notices never counted",
     "pws_enforcement.json", "SDWIS's own county_served on the system"),
    ("pws_formal_action_over_health_based_since_2020", "of those, systems whose formal action since 2020 is "
     "recorded against at least one HEALTH-BASED violation in SDWIS's own action-to-violation association — "
     "as against actions over monitoring, reporting or other violations, or actions the record links to nothing",
     "pws_enforcement.json", "SDWIS's own county_served on the system"),
    ("pws_boil_water_order_since_2020", "of those, systems under a BOIL-WATER ORDER recorded by the state since "
     "2020 — an order on a date, not a statement about the water today", "pws_enforcement.json",
     "SDWIS's own county_served on the system"),
    ("sso_reported", "counties with a sanitary sewer overflow reported to TCEQ", "sso.json",
     "the county TCEQ recorded on the incident"),
    ("sso_capacity_related", "of those, with at least one from infiltration and inflow", "sso.json",
     "the county TCEQ recorded on the incident"),
)


def key(name) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def county_names(text) -> list[str]:
    """['Collin', 'Denton'] from 'Collin/Denton', 'Hays County', 'Denton, Collin and Grayson', 'Montgomery Co'."""
    out = []
    for part in re.split(r"\s*(?:/|,|\band\b|&)\s*", str(text or "")):
        part = re.sub(r"\s+(?:county|co\.?)$", "", part.strip(), flags=re.I).strip()
        if part:
            out.append(part)
    return out


def _load(name):
    p = os.path.join(W, name)
    if not os.path.exists(p):
        return None
    if p.endswith(".gz"):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


class Counties:
    """County polygons with a point test and the name/FIPS maps."""

    def __init__(self, path: str = COUNTIES):
        from shapely.geometry import shape
        from shapely.strtree import STRtree
        with open(path, encoding="utf-8") as fh:
            feats = json.load(fh)["features"]
        self.names = [f["properties"]["name"] for f in feats]
        self.fips = {f["properties"]["name"]: f["properties"]["fips"] for f in feats}
        self.by_key = {key(n): n for n in self.names}
        self.by_code = {f["properties"]["fips"][-3:]: f["properties"]["name"] for f in feats}
        self._geoms = [shape(f["geometry"]) for f in feats]
        self._tree = STRtree(self._geoms)

    def at(self, lat, lon) -> str | None:
        from shapely.geometry import Point
        try:
            p = Point(float(lon), float(lat))
        except (TypeError, ValueError):
            return None
        for i in self._tree.query(p):
            if self._geoms[i].covers(p):
                return self.names[i]
        return None

    def named(self, name) -> str | None:
        return self.by_key.get(key(name))


def count(cs: Counties) -> tuple[dict, dict]:
    """{county: {dataset: n}} and {dataset: note}."""
    tally = {n: {k: 0 for k, *_ in DATASETS} for n in cs.names}
    notes = {}

    def add(ds, county, n=1):
        if county in tally:
            tally[county][ds] += n

    # GWDB. The rows name the table they were counted from by the download it was built from, so a refresh job that
    # restored the table from the workflow's cache says which GWDB it read (round 8, step 75).
    if os.path.exists(GWDB_WELLS):
        import pyarrow.parquet as pq
        import build_gwdb                                               # noqa: PLC0415
        t = pq.read_table(GWDB_WELLS, columns=["county", "quality_available"])
        for c, q in zip(t.column("county").to_pylist(), t.column("quality_available").to_pylist()):
            n = cs.named(c)
            if n:
                add("gwdb_wells", n)
                if str(q).lower().startswith("y"):
                    add("gwdb_quality", n)
        notes["gwdb_wells"] = notes["gwdb_quality"] = "counted from " + build_gwdb.described(GWDB_WELLS)
    else:
        notes["gwdb_wells"] = "store absent"
    # Water levels, from the county summary rather than the parquet, so the
    # counts survive in a checkout that does not carry the gitignored GWDB store.
    d = _load("gw_levels_county.json")
    for cty, row in ((d or {}).get("counties") or {}).items():
        n = cs.named(cty)
        add("gwdb_levels", n, row.get("measurements") or 0)
        add("gwdb_levels_recent", n, row.get("wells_measured_recently") or 0)
        add("gwdb_levels_trendable", n, row.get("wells_trendable") or 0)
    if not d:
        notes["gwdb_levels"] = "store absent"
    d = _load("gwdb_construction.json")
    for w in ((d or {}).get("wells") or {}).values():
        add("gwdb_construction", cs.named(w.get("county")))
    d = _load("gwdb_lithology.json")
    for w in ((d or {}).get("wells") or {}).values():
        add("gwdb_lithology", cs.named(w.get("county")))
    # Three rows off one store, because "the well has a panel" and "the well
    # has the constituent you asked about" are different coverage questions and
    # collapsing them would overstate both.
    d = _load("gwdb_chemistry.json")
    for w, rec in (d.get("wells") or {}).items():
        cty = cs.named(rec.get("c"))
        add("gwdb_chemistry", cty)
        panel = rec.get("a") or {}
        if "hardness" in panel:
            add("gwdb_hardness", cty)
        if "sulfate" in panel:
            add("gwdb_sulfate", cty)
    d = _load("gwdb_welltest.json")
    for cty in ((d or {}).get("well_county") or {}).values():
        add("gwdb_welltest", cs.named(cty))
    d = _load("sdr_tech.json")
    for cty, row in ((d or {}).get("counties") or {}).items():
        add("sdr_tech_wells", cs.named(cty), row.get("wells") or 0)
    d = _load("entity_pumpage.json")
    # counted as surveyed entities, not rows: the store holds one row per reported
    # source record and the same entity recurs every year it reported. Rows carrying
    # the source's own NON-SURVEYED ESTIMATE are not an entity and are left out.
    _epf = ((d or {}).get("meta") or {}).get("row_fields") or []
    if _epf:
        _isn, _iyr = _epf.index("survey_no"), _epf.index("year")
        for cty, rows in ((d or {}).get("counties") or {}).items():
            n = len({r[_isn] for r in rows} - {"0000000"})
            if n:
                add("pumpage_entities", cs.named(cty), n)
    d = _load("usgs_gwlevels.json")
    for w in (d or {}).get("sites", []):
        add("usgs_gw_sites", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("wqp_stations.json")
    measured = set(((_load("wqp_results.json") or {}).get("stations") or {}))
    for w in (d or {}).get("stations", []):
        if (w.get("results") or 0) > 0:
            n = cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon"))
            add("wqp_stations", n)
            if w.get("id") in measured:                          # the station's own results for a screened characteristic
                add("wqp_measured", n)
    d = _load("flow_stats.json")
    for site in ((d or {}).get("sites") or {}).values():
        add("flow_sites", cs.at(site.get("lat"), site.get("lon")))
    d = _load("gauge_conditions.json.gz")
    for site in (d or {}).get("sites") or []:
        if site.get("latest"):
            add("gauge_conditions", cs.at(site.get("lat"), site.get("lon")))
    d = _load("spring_flow.json.gz")
    for site in (d or {}).get("sites") or []:
        add("spring_flow_sites", cs.named(site.get("county")) or cs.at(site.get("lat"), site.get("lon")))
    d = _load("usgs_spring_measurements.json.gz")
    for site in (d or {}).get("sites") or []:
        add("usgs_spring_measurements", cs.named(site.get("county")) or cs.at(site.get("lat"), site.get("lon")))
    d = _load("subsidence.json")
    for st in (d or {}).get("stations") or []:
        add("subsidence_gnss", cs.at(st.get("lat"), st.get("lon")))
    d = _load("bracs.json")
    for w in (d or {}).get("wells", []):
        n = cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon"))
        add("bracs_wells", n)
    d = _load("district_well_registers.json.gz")
    for w in (d or {}).get("wells", []):
        if w.get("kind") == "rain gauge":
            continue
        add("district_register_wells", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("district_water_quality.json")
    for w in (d or {}).get("wells", []):
        add("district_wq_wells", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("district_water_levels.json")
    for w in (d or {}).get("wells", []):
        if w.get("series"):
            add("district_level_wells", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("district_production_units.json")
    for u in (d or {}).get("units", []):
        add("district_production_units", cs.named(u.get("county")) or cs.at(u.get("lat"), u.get("lon")))
    d = _load("district_drilling_permits.json")
    for p in (d or {}).get("permits", []):
        add("district_drilling_permits", cs.named(p.get("county")) or cs.at(p.get("lat"), p.get("lon")))
    d = _load("district_aquifer_atlas.json")
    for c in (d or {}).get("contours", []):
        b = c.get("bbox") or []
        if len(b) == 4:
            add("district_atlas_contours", cs.at((b[1] + b[3]) / 2, (b[0] + b[2]) / 2))
    for t in (d or {}).get("flow_tests", []) + (d or {}).get("grab_samples", []):
        add("district_study_tests", cs.named(t.get("county")) or cs.at(t.get("lat"), t.get("lon")))
    d = _load("eaa_wells.json")
    for w in (d or {}).get("wells", []):
        if w.get("years"):
            add("eaa_monitoring_wells", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("pws_sources.json")
    for w in (d or {}).get("wells", []) + (d or {}).get("intakes", []):
        add("pws_sources", cs.at(w.get("lat"), w.get("lon")))
    d = _load("pws_restrictions.json")
    for s in (d or {}).get("systems", []):
        for c in county_names(s.get("county")):                 # TCEQ's list writes "Hays County", "Collin/Denton", "Denton, Collin and Grayson"
            add("pws_restrictions", cs.named(c))
    d = _load("water_loss.json")
    for pws, sy in ((d or {}).get("systems") or {}).items():
        add("water_loss", cs.named(sy.get("county")))
    cz = os.path.join(ROOT, "data", "overlays", "capture_zones.geojson")
    if os.path.exists(cz):
        with open(cz, encoding="utf-8") as fh:
            feats = json.load(fh)["features"]
        seen = set()
        for f in feats:
            pws, b = f["properties"].get("PWS_ID"), f.get("bbox")
            if not pws or not b or pws in seen:
                continue
            seen.add(pws)
            add("capture_systems", cs.at((b[1] + b[3]) / 2, (b[0] + b[2]) / 2))
    d = _load("outfalls.json")
    dmr = (_load("dmr_flows.json") or {}).get("outfalls", {})
    permits = (_load("npdes_permits.json") or {}).get("permits", {})
    for o in (d or {}).get("outfalls", []):
        n = cs.named(o.get("county")) or cs.at(o.get("lat"), o.get("lon"))
        add("outfalls", n)
        pid = ("TX" + o["npdes"]) if o.get("npdes") and not str(o["npdes"]).startswith("TX") else o.get("npdes")
        if pid and f"{pid}/{o.get('outfall')}" in dmr:
            add("dmr_outfalls", n)
        if pid and (permits.get(pid) or {}).get("design_flow_mgd") is not None:
            add("permit_flow_outfalls", n)
    # TCEQ's water quality permits list, matched to the outfall map by TCEQ's permit number (10027-005 there is
    # WQ0010027005 here): a permit on no mapped outfall is one the outfall rows cannot see. A Phase I MS4 permit covers a
    # city's whole stormwater system and has no outfall of its own on the map, so it is counted apart.
    mapped = set()
    for o in (d or {}).get("outfalls", []):
        digits = re.sub(r"\D", "", str(o.get("permit") or ""))
        if digits:
            mapped.add(int(digits))
    for p in (_load("wq_permits.json") or {}).get("permits", []):
        n = cs.named(p.get("county")) or cs.at(p.get("lat"), p.get("lon"))
        add("wq_permits", n)
        if p.get("type") != "MS4 PHI" and int(re.sub(r"\D", "", p["permit"])) not in mapped:
            add("wq_permits_unmapped", n)
            if p.get("status") == "PENDING":
                add("wq_permits_pending_unmapped", n)
    # TCEQ's water quality general permits list: each authorization in the county its own record names, the feeding
    # operations and concrete plants apart, and the points that lie over a mile outside that county, which no line
    # measures from (countyplace.py).
    for p in (_load("wq_general_permits.json") or {}).get("permits", []):
        n = cs.named(p.get("county")) or cs.at(p.get("lat"), p.get("lon"))
        add("wq_general_permits", n)
        if p.get("program") == "WW92":
            add("wq_general_cafo", n)
        elif p.get("program") == "WW11":
            add("wq_general_concrete", n)
        if p.get("off_county_mi") is not None and p["off_county_mi"] > 1.0:
            add("wq_general_unplaced", n)
    # TCEQ's leaking petroleum storage tank list, by the county each release's record names: the open releases, and
    # those no line measures from (no point on TCEQ's map or at a held site, or one more than a mile outside the county
    # or from the site's registered tank facility).
    for r in (_load("lpst_sites.json") or {}).get("releases", []):
        n = cs.named(r.get("county"))
        add("lpst_releases", n)
        if r.get("open"):
            add("lpst_open", n)
        if (r.get("off_county_mi") is None or r["off_county_mi"] > 1.0
                or (r.get("tank_apart_m") is not None and r["tank_apart_m"] > 1609.344)):
            add("lpst_unplaced", n)
    # TCEQ's Voluntary Cleanup, Corrective Action and Innocent Owner/Operator program layers, by the county each
    # site's own record names, and those no line measures from (a point more than a mile outside that county).
    for r in (_load("remediation_sites.json") or {}).get("sites", []):
        n = cs.named(r.get("county"))
        if r.get("program") in ("vcp", "ihwca", "iop"):
            add("remediation_" + r["program"], n)
        if r.get("off_county_mi") is None or r["off_county_mi"] > 1.0:
            add("remediation_unplaced", n)
    # TCEQ's register of aggregate production operations: each active registration in the county its own record
    # names, and those no line measures from (a point more than a mile outside that county).
    for r in (_load("apo_sites.json") or {}).get("sites", []):
        if r.get("status") != "ACTIVE":
            continue
        n = cs.named(r.get("county"))
        add("apo_active", n)
        if r.get("off_county_mi") is None or r["off_county_mi"] > 1.0:
            add("apo_unplaced", n)
    # EPA's Toxics Release Inventory, by the county each facility's newest report names: the facilities that
    # reported a release to water, or an underground injection, in any year, and those no line measures from.
    for r in (_load("tri_releases.json") or {}).get("facilities", []):
        n = cs.named(r.get("county"))
        ks = {ku.rsplit("_", 1)[0] for q in (r.get("q") or {}).values() for ku in q}
        if "water" in ks:
            add("tri_water", n)
        if ks & {"underground", "class_i", "class_ii_v"}:
            add("tri_underground", n)
        if r.get("off_county_mi") is None or r["off_county_mi"] > 1.0:
            add("tri_unplaced", n)
    # USACE's National Inventory of Dams, by the county each record names: every structure, those of high hazard
    # potential, those assessed poor or unsatisfactory, and those no line measures from. A record naming no Texas
    # county is in no county's row; the store's meta counts those.
    for r in (_load("nid_dams.json") or {}).get("dams", []):
        n = cs.named(r.get("county"))
        add("nid_dams", n)
        if r.get("hazard") == "High":
            add("nid_high_hazard", n)
        if r.get("condition") in ("Poor", "Unsatisfactory"):
            add("nid_poor_condition", n)
        if r.get("off_county_mi") is None or r["off_county_mi"] > 1.0:
            add("nid_unplaced", n)
    d = _load("drought_history.json")
    for row in ((d or {}).get("counties") or {}).values():
        n = cs.named(row.get("county"))
        f = row.get("full") or {}
        add("drought_history_weeks", n, f.get("weeks") or 0)
        if (f.get("share_at_or_worse") or {}).get("D2", 0) >= 0.25:
            add("drought_D2_quarter_of_weeks", n)
    if not d:
        notes["drought_history_weeks"] = "store absent"
    d = _load("soil_water.json")
    for cty, row in ((d or {}).get("counties") or {}).items():
        n = cs.named(cty)
        us = (row.get("map_units") or {}).values()
        add("soil_map_units", n, len(us))
        add("soil_units_with_water_table", n, sum(1 for u in us if u.get("wt_min_cm") is not None))
        add("soil_units_water_table_60cm", n,
            sum(1 for u in us if u.get("wt_min_cm") is not None and u["wt_min_cm"] <= 60))
    if not d:
        notes["soil_map_units"] = "store absent"
    d = _load("gauges.json")
    for g in (d or {}).get("gauges", []):
        n = cs.at(g.get("lat"), g.get("lon"))
        add("gauges", n)
        t = (g.get("flow") or {}).get("trend")
        if t:
            add("gauges_trend_fitted", n)
            if t.get("detectable"):
                add("gauges_trend_detectable", n)
    d = _load("flood_stages.json")
    for g in (d or {}).get("gauges", []):
        add("flood_gauges", cs.named(g.get("county")) or cs.at(g.get("lat"), g.get("lon")))
    d = _load("flood_events.json")
    if d and "counties" in (d.get("columns") or []):
        ci = d["columns"].index("counties")
        for e in d.get("events", []):
            for f in e[ci] or []:
                add("flood_events", cs.by_code.get(str(f)[-3:]))
    d = _load("high_water_marks.json")
    if d and "county" in (d.get("columns") or []):
        ci, la, lo = (d["columns"].index(c) for c in ("county", "lat", "lon"))
        for m in d.get("marks", []):
            add("high_water_marks", cs.named(m[ci]) or cs.at(m[la], m[lo]))
    d = _load("nfip_communities.json")
    if d:
        listed = d.get("communities") or {}
        for f, cid in (d.get("counties") or {}).items():
            if cid in listed:
                add("nfip_communities", cs.by_code.get(str(f)[-3:]))
    d = _load("flood_plan_projects.json")
    for f, v in ((d or {}).get("counties") or {}).items():
        add("flood_plan_projects", cs.by_code.get(str(f)[-3:]), len(v.get("fmp") or []) + (v.get("fme") or [0])[0] + (v.get("fms") or [0])[0])
    d = _load("flood_funding.json")
    for f, v in ((d or {}).get("counties") or {}).items():
        add("flood_funding", cs.by_code.get(str(f)[-3:]), len(v or []))
    d = _load("flash_flood_risk.json")
    for name, v in ((d or {}).get("counties") or {}).items():
        add("flash_flood_risk", cs.named(name), sum((v.get("pieces") or {}).values()))
    d = _load("flood_fma.json")
    for f, v in ((d or {}).get("counties") or {}).items():
        add("flood_fma", cs.by_code.get(str(f)[-3:]), len(v or []))
    d = _load("hma_mitigation.json")
    for f, v in ((d or {}).get("counties") or {}).items():
        add("hma_mitigation", cs.by_code.get(str(f)[-3:]), sum((a or [0])[0] for a in (v or {}).values()))
    d = _load("floodplain_practices.json")
    for f in ((d or {}).get("counties") or {}):
        add("floodplain_practices", cs.by_code.get(str(f)[-3:]), 1)
    d = _load("low_water_crossings.json")
    if d:
        ci = (d.get("columns") or []).index("county")
        for row in d.get("crossings") or []:
            # Exhibit D asks for one county on an exposure; 15 crossings list several, and each listed county counts.
            for name in str(row[ci] or "").split(","):
                add("low_water_crossings", cs.named(name.strip()), 1)
    d = _load("unique_sites.json")
    if d:
        si, gi = (d.get("site_columns") or []).index("counties"), (d.get("segment_columns") or []).index("counties")
        for row in d.get("sites") or []:
            for name in row[si] or []:
                add("unique_sites", cs.named(name), 1)
        for seg in d.get("segments") or []:
            for name in (seg.get("p") or [])[gi] or []:
                add("unique_sites", cs.named(name), 1)
    d = _load("flood_map_changes.json")
    if d:
        cols = d.get("loma_columns") or []
        la, lo = cols.index("lat"), cols.index("lon")
        for row in d.get("lomas") or []:
            add("flood_map_changes", cs.at(row[la], row[lo]), 1)
    d = _load("flood_map_status.json")
    if d:
        mc = (d.get("meta") or {}).get("map_counties") or {}
        di = (d.get("panel_columns") or []).index("dfirm")
        for p in d.get("panels") or []:
            add("flood_map_status", cs.named((mc.get(p["p"][di]) or {}).get("county")), 1)
    d = _load("flood_elevations.json.gz")
    if d:
        wi = (d.get("xs_columns") or []).index("wsel")
        for row in (d.get("bfes") or []) + [x for x in d.get("xss") or [] if x["p"][wi] is not None]:
            q = row["lines"][0][0]
            add("flood_elevations", cs.at(q[1], q[0]), 1)
    d = _load("wave_action.json.gz")
    for row in (d or {}).get("lines") or []:
        q = row["paths"][0][0]
        add("wave_action", cs.at(q[1], q[0]), 1)
    d = _load("tide_stations.json")
    for st in (d or {}).get("stations") or []:
        add("tide_stations", cs.at(st["lat"], st["lon"]), 1)
    d = _load("storm_surge.json.gz")
    for name, v in (((d or {}).get("meta") or {}).get("counties") or {}).items():
        add("storm_surge", cs.named(name), v.get("any", 0))
    d = _load("nfip_multiple_loss.json")
    for f, row in ((d or {}).get("counties") or {}).items():
        add("nfip_multiple_loss", cs.by_code.get(str(f)[-3:]), row[0])
    d = _load("flood_assistance.json")
    for t, by in ((d or {}).get("tracts") or {}).items():
        add("flood_assistance", cs.by_code.get(str(t)[2:5]), sum(c[0] for c in by.values()))
    d = _load("springs.json")
    for s in (d or {}).get("springs", []):
        add("springs", cs.by_code.get(str(s.get("county_cd") or "").zfill(3)) or cs.at(s.get("lat"), s.get("lon")))
    d = _load("swqm_stations.json")
    st = (d or {}).get("stations", [])
    for s in (st if isinstance(st, list) else st.values()):
        add("swqm", cs.named(s.get("county")) or cs.at(s.get("lat"), s.get("lon")))
    d = _load("reservoirs.json")
    for r in (d or {}).get("reservoirs", []):
        add("reservoirs", cs.at(r.get("lat"), r.get("lon")))
    d = _load("gw_contamination.json")
    for c in (d or {}).get("cases", []):
        n = cs.named(c.get("county")) or cs.at(c.get("lat"), c.get("lon"))
        add("gw_contamination", n)
        if c.get("agency") == "RRC":
            add("rrc_contamination_cases", n)
    # OILFIELD WATER. Reports where they say they are; register wells by the roll-up's county; coded outfalls by the
    # county TCEQ records on the outfall, joined to the SIC table on the NPDES id alone.
    d = _load("oilfield_supply_wells.json.gz")
    for w in (d or {}).get("wells", []):
        add("oilfield_supply_reports", cs.named(w[4]) or cs.at(w[2], w[3]))
    for cty, by in (((d or {}).get("meta") or {}).get("registers") or {}).items():
        add("oilfield_register_wells", cs.named(cty),
            sum(int(v.get(k) or 0) for v in by.values() for k in ("rig", "frac", "oil and gas")))
    if not d:
        notes["oilfield_supply_reports"] = "store absent"
    sic = _load("npdes_sics.json") or {}
    og_codes = set(((sic.get("meta") or {}).get("oil_and_gas_codes") or {}))
    og_permits = {pid for pid, v in (sic.get("permits") or {}).items() if any(c[0] in og_codes for c in v)}
    for o in (_load("outfalls.json") or {}).get("outfalls", []):
        raw = "".join(ch for ch in str(o.get("npdes") or "") if ch.isalnum()).upper()
        pid = raw if raw.startswith("TX") else ("TX" + raw.zfill(7) if raw else "")
        if pid in og_permits:
            add("og_coded_outfalls", cs.named(o.get("county")) or cs.at(o.get("lat"), o.get("lon")))
    if not sic:
        notes["og_coded_outfalls"] = "store absent"
    d = _load("gw_pumpage.json")
    if d:
        latest = str(max(int(y) for c in (d.get("counties") or {}).values() for h in c.values() for y in h))
        for cty, aqs in (d.get("counties") or {}).items():
            add("mining_pumpage_aquifers", cs.named(cty),
                sum(1 for h in aqs.values() if len(h.get(latest) or []) > 2 and h[latest][2] > 0))
    band = ("Slightly Saline", "Moderately Saline")
    d = _load("bracs.json")
    for w in (d or {}).get("wells", []):
        if any(z[2] in band for z in w.get("zones") or []):
            add("brackish_band_zone_wells", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("bracs_geology.json")
    if d:
        fields = d.get("well_fields") or []
        wells = {r[0]: dict(zip(fields, r)) for r in d.get("wells") or []} if fields else {}
        hit = {r["id"] for r in d.get("measured") or [] if r.get("tds") is not None and 1000 <= r["tds"] <= 9999}
        hit |= {r[0] for r in d.get("calc_tds") or [] if r[4] is not None and 1000 <= r[4] <= 9999}
        for i in hit:
            w = wells.get(i) or {}
            add("brackish_band_tds_wells", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("uic_wells.json.gz")
    tested = set(((_load("uic_tests.json") or {}).get("wells") or {}))
    for w in (d or {}).get("wells", []):
        if w[2] in (1, 2):
            n = cs.at(w[12], w[13]) if w[12] is not None else None
            add("uic_disposal_wells", n)
            if w[15]:
                add("uic_disposal_reporting", n)
            if w[0] in tested:
                add("uic_disposal_pressure_tested", n)
    if not d:
        notes["uic_disposal_wells"] = "store absent"
    # TexNet's daily reporters by the county TexNet gives each well; one well's county holds a field's name, so its point
    # places it.
    d = _load("texnet_injection.json.gz")
    if d:
        tf = (d.get("meta") or {}).get("fields") or []
        for row in d.get("wells") or []:
            w = dict(zip(tf, row))
            n = cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon"))
            add("texnet_injection_wells", n)
            if w.get("days"):
                add("texnet_injection_reporting", n)
    else:
        notes["texnet_injection_wells"] = "store absent"
    # FracFocus's frac jobs by the county each disclosure names (the store keeps them all, flagged where the point disagrees).
    d = _load("fracfocus_tx.json.gz")
    if d:
        ff = (d.get("meta") or {}).get("fields") or []
        for row in d.get("jobs") or []:
            j = dict(zip(ff, row))
            n = cs.named(j.get("county"))
            add("frac_jobs", n)
            if j.get("sources"):
                add("frac_jobs_with_water_sources", n)
    else:
        notes["frac_jobs"] = "store absent"
    # The Commission's orphan list, by the county it names (its offshore areas name none of the 254).
    d = _load("orphan_wells.json.gz")
    if d:
        for c in d.get("county") or []:
            add("orphan_wells", cs.named(c))
    else:
        notes["orphan_wells"] = "store absent"
    # RRC's commercial waste disposal sites, by the county its layer names (round 6, step 55).
    d = _load("rrc_waste_sites.json")
    if d:
        for s in d.get("sites") or []:
            add("rrc_waste_sites", cs.named(s.get("county")))
    else:
        notes["rrc_waste_sites"] = "store absent"
    # RRC's H-8 loss reports, by the county each report names (the oil package, 2026-11-09).
    d = _load("h8_spills.json.gz")
    if d:
        for r in d.get("reports") or []:
            n = cs.named(r.get("county"))
            add("h8_loss_reports", n)
            if r.get("reached_water"):
                add("h8_loss_reports_reaching_water", n)
    else:
        notes["h8_loss_reports"] = "store absent"
    # TWDB's wells and springs sampled for salinity three years apart or more, by the county GWDB gives each; a rise is
    # the store's own flag (index 9 of a parameter's record).
    d = _load("salinity_trends.json")
    if d:
        for _k, w in sorted((d.get("wells") or {}).items()):
            n = cs.named(w.get("county"))
            add("salinity_trend_wells", n)
            if any(len(w.get(par) or []) > 9 and w[par][9] for par in ("chloride", "tds")):
                add("salinity_trend_rising", n)
    else:
        notes["salinity_trend_wells"] = "store absent"
    # THE DISTRICTS' OWN RULES ON OILFIELD WATER, read by hand into district_rules.yaml's oilfield: blocks
    # (districtoilfield.py). Counties come from the district directory's mapped boundary, joined on the directory's own
    # rules_key, as for the management plans. A county under a district whose rules were not read for oilfield water is
    # blank, and blank is unread — never that the district has no rule. SILENT on frac water is a reading, not an
    # answer, so it is not counted in the second column.
    rules_path = os.path.join(W, "district_rules.yaml")
    if os.path.exists(rules_path):
        import yaml
        with open(rules_path, encoding="utf-8") as fh:
            ruled = (yaml.safe_load(fh) or {}).get("districts") or {}
        for dd in (_load("gcd_directory.json") or {}).get("districts") or []:
            o = (ruled.get(dd.get("rules_key")) or {}).get("oilfield")
            if not isinstance(o, dict):
                continue
            frac = str((o.get("frac_supply_requires_permit") or {}).get("value") or "SILENT").upper()
            for c in (dd.get("overlay") or {}).get("counties") or []:
                n = cs.named(c)
                if not n:
                    continue
                add("district_oilfield_rules_read", n)
                if frac != "SILENT":
                    add("district_frac_water_answered", n)
    else:
        notes["district_oilfield_rules_read"] = "store absent"
    # PRODUCED-WATER CHEMISTRY by the county USGS gives each sample. The second column is what the line measures from:
    # a centroid is not a well, and a point more than a mile outside its own county disagrees with its record.
    d = _load("produced_water_chem.json.gz")
    if d:
        pf = {n: i for i, n in enumerate((d.get("meta") or {}).get("fields") or [])}
        for s in d.get("samples") or []:
            n = cs.named(s[pf["county"]])
            add("produced_water_samples", n)
            off = s[pf["off_county_mi"]]
            if s[pf["located"]] in ("exact", "approx") and off is not None and off <= 1.0:
                add("produced_water_samples_measurable", n)
    else:
        notes["produced_water_samples"] = "store absent"
    d = _load("produced_water_permits.json")
    for p in ((d or {}).get("permits") or {}).values():
        add("produced_water_discharge_applications", cs.named(p.get("county")))
    if not d:
        notes["produced_water_discharge_applications"] = "store absent"
    # The Commission's mapped wellbores by the county code in their API number (a Texas FIPS county code), which a
    # well mapped with no API number still carries.
    d = _load("rrc_wellbores.json.gz")
    if d:
        for a, w3, csg in zip(d.get("api") or [], d.get("w3") or [], d.get("csg") or []):
            n = cs.by_code.get(f"{(a // 100000) if a > 0 else -a:03d}")
            add("rrc_wellbores", n)
            if not w3 and not csg:
                add("rrc_wellbores_no_record", n)
    else:
        notes["rrc_wellbores"] = "store absent"
    # The surface-casing shoes by the county code in the API number; every well in the store carries one.
    d = _load("surface_casing.json.gz")
    if d:
        for a in d.get("api") or []:
            add("surface_casing_wells", cs.by_code.get(f"{a // 100000:03d}"))
    else:
        notes["surface_casing_wells"] = "store absent"
    d = _load("seismicity.json.gz")
    for e in (d or {}).get("events", []):
        n = cs.at(e[2], e[3])
        add("earthquakes_located", n)
        if (e[5] or 0) >= 3.0:
            add("earthquakes_m3", n)
    if not d:
        notes["earthquakes_located"] = "store absent"
    d = _load("disposal_wells.json")
    for w in (d or {}).get("wells", []):
        add("disposal_wells", cs.at(w.get("lat"), w.get("lon")))
    d = _load("dfc_2021.json")
    for r in (d or {}).get("records", []):
        if r.get("non_relevant"):
            continue
        for k in r.get("county_keys") or []:
            add("dfc", cs.named(k))
        # A condition that names only a district reaches its counties through
        # the crosswalk, and only where TWDB's own county count agreed with our
        # intersect (build_gcd_counties.py --resolve-dfc). The two are counted
        # on separate rows below so a reader can see which is which.
        for k in r.get("county_keys_from_district") or []:
            add("dfc", cs.named(k))
            add("dfc_via_district", cs.named(k))
    d = _load("dfc_district_tracking.json")
    for t in (d or {}).get("districts", []):
        # one row per district-county: the district's own table, counted for the counties its own boundary covers
        for c in t.get("counties") or []:
            add("dfc_district_tracking", cs.named(c))
    d = _load("district_rainfall.json")
    for t in (d or {}).get("tables", []):
        add("district_rainfall_tables", cs.named(t.get("county")))
    d = _load("twdb_recorder_wells.json.gz")
    for w in (d or {}).get("wells", []):
        if (w.get("series") or {}).get("days"):
            add("twdb_recorder_wells", cs.named(w.get("county")) or cs.at(w.get("lat"), w.get("lon")))
    d = _load("ghcn_precip.json.gz")
    for st in (d or {}).get("stations", []):
        if (st.get("series") or {}).get("days_with_a_value"):
            add("ghcn_cocorahs_gauges" if st.get("network") == "US1" else "ghcn_precip_stations", cs.named(st.get("county")) or cs.at(st.get("lat"), st.get("lon")))
    d = _load("nclimdiv_county.json.gz")
    for c in (d or {}).get("counties", []):
        if (c.get("precip") or {}).get("years"):
            add("nclimdiv_county", cs.named(c.get("name")))
    d = _load("ters.json")
    for r in (d or {}).get("records", []):
        if r.get("county_key"):
            add("ters", cs.named(r["county_key"]))
    # TCEQ water districts. Counted once per DISTRICT, not per feature, and only
    # against the county TCEQ recorded on it — districts cross county lines, so
    # this undercounts extent rather than guessing at it.
    d = _load("water_districts.json")
    db_read = bool((((d or {}).get("meta") or {}).get("activity_status") or {}).get("read"))
    for r in ((d or {}).get("districts") or {}).values():
        for c in r.get("counties_resolved") or []:
            n = cs.named(c)
            if not n:
                continue
            add("water_districts", n)
            # Active as TCEQ's Water Districts Database records it (the registry's activity_status). The layer's own
            # code, which is not kept in step with the database, counts only in a registry built without the database.
            if (r.get("activity_status") == "ACTIVE") if db_read else (r.get("status") == "A"):
                add("water_districts_active", n)
    if not d:
        notes["water_districts"] = "store absent"
    # Watershed protection plans. A plan spans counties, and TCEQ publishes no
    # county field, so the counties come from build_watershed_plans.py's own
    # measured overlap of the plan polygon with the county boundary — never a
    # name match, and never a boundary touch: overlaps under the store's
    # threshold are held in county_overlap_below_threshold and not counted here.
    w = _load("watershed_plans.json")
    for r in ((w or {}).get("plans") or {}).values():
        for c in r.get("counties") or []:
            n = cs.named(c)
            if not n:
                continue
            add("watershed_plans", n)
            if r.get("epa_accepted"):
                add("watershed_plans_accepted", n)
    if not w:
        notes["watershed_plans"] = "store absent"
    # TWDB conservation reporting. The county is TWDB's own field on the
    # requirements sheet, resolved to the roster's spelling by case alone in
    # build_water_conservation.py; a system with no county there is not counted.
    c = _load("water_conservation.json")
    _rep = (c or {}).get("total_gpcd_reported") or {}
    for pid, r in ((c or {}).get("requirements") or {}).items():
        n = cs.named(r.get("county"))
        if not n:
            continue
        add("conservation_reporting", n)
        if pid in _rep:
            add("conservation_gpcd_reported", n)
    if not c:
        notes["conservation_reporting"] = "store absent"
    # Desalination plants. Counted against TWDB's own county for the plant, and
    # a plant's figure is its own capacity — never the county's spare water.
    dp = _load("desal_plants.json")
    for r in ((dp or {}).get("plants") or []):
        n = cs.named(r.get("county"))
        if not n:
            continue
        add("desal_plants", n)
        if r.get("status") == "Operating":
            add("desal_plants_operating", n)
    if not dp:
        notes["desal_plants"] = "store absent"
    # PUC-rate-regulated utilities, counted against every county PUC records the
    # utility serving. A utility is counted once per county, never once per row.
    pu = _load("puc_water_utilities.json")
    for r in ((pu or {}).get("utilities") or {}).values():
        seen = set()
        for c in (r.get("counties") or []) + ([r["primary_county"]] if r.get("primary_county") else []):
            n = cs.named(c)
            if n and n not in seen:
                seen.add(n)
                add("puc_rate_regulated_utilities", n)
    if not pu:
        notes["puc_rate_regulated_utilities"] = "store absent"
    # District fee findings. Counted once per district per county. The second
    # column counts ONLY the districts whose rules settle a PRODUCTION rate,
    # because a ceiling is not a fee, a fee the rules do not name is not a fee,
    # and — the distinction that split this column in two — a rate charged on
    # water TRANSPORTED OUT of the district is a different fee entirely. Three
    # districts state one of those, and a county whose only fee evidence is an
    # export rate knows nothing about what producing water there costs.
    df = _load("district_fees.json")
    for r in ((df or {}).get("districts") or {}).values():
        for c in (r.get("counties") or []):
            n = cs.named(c)
            if not n:
                continue
            add("district_fee_finding", n)
            if r.get("settles_a_production_rate"):
                add("district_fee_rate_in_rules", n)
            elif (r.get("finding") in ("ADOPTED_IN_RULES", "DISCRETIONARY_RATE_IN_RULES")
                  and r.get("charged_on") == "EXPORT_OR_TRANSPORT"):
                add("district_export_rate_in_rules", n)
    if not df:
        notes["district_fee_finding"] = "store absent"
    # THE RATE IS USUALLY NOT IN THE RULES. A rulebook says a production fee
    # exists and that the board sets it; the figure is in a separately adopted
    # fee schedule. These two columns count what reading those schedules found,
    # and they are kept apart from the rules columns above because they come
    # from a different document with its own adoption date. The second column
    # counts only a figure priced per acre-foot, per thousand gallons or per
    # gallon — a flat application fee is a real charge and is not the price of
    # water — and excludes ceilings and the charge for producing beyond a
    # permit, which is a penalty and not what permitted water costs.
    fs = _load("district_fee_schedules.json")
    for r in ((fs or {}).get("districts") or {}).values():
        for c in (r.get("counties") or []):
            n = cs.named(c)
            if not n:
                continue
            add("district_fee_schedule_published", n)
            if r.get("finding") == "SCHEDULE_STATES_RATES":
                add("district_fee_rate_in_schedule", n)
            # COUNTED APART, AND NOT A RATE. The scanned schedules were read by
            # OCR and the figures found in them are published as SEEN IN OCR
            # TEXT: a figure a machine read off a picture points a person at a
            # page, and a decimal point it misread would be a wrong price for
            # water under a district's name. Since 2026-11-14 a person has read
            # every scan held (district_fee_hand_read.yaml), and a district
            # counts by what the person read, so this column holds only a scan
            # still waiting for a person.
            elif r.get("finding") == "SCHEDULE_SCAN_READ_BY_OCR":
                add("district_fee_schedule_seen_by_ocr", n)
    if not fs:
        notes["district_fee_schedule_published"] = "store absent"
    # Groundwater availability model grids. A county counts when a model's GRID
    # has cells in it — where the model actually computes, which the smooth
    # aquifer-boundary polygons are not. THIS IS NOT A MEASUREMENT and not a
    # statement that water is available: it says a regional-scale model covers
    # the county, and TWDB's own regional-scale disclaimer travels with it. The
    # second column counts only counties more than one model reaches, because a
    # county sitting under two models has two different modelled answers and
    # that is a fact worth seeing.
    gg = _load("gam_grids.json")
    if gg:
        per = {}
        for r in (gg.get("models") or {}).values():
            if not r.get("read"):
                continue
            for c in (r.get("counties") or {}):
                n = cs.named(c)
                if n:
                    per[n] = per.get(n, 0) + 1
        for n, k in per.items():
            add("gam_grid_cells", n)
            if k > 1:
                add("gam_models_covering", n)
    else:
        notes["gam_grid_cells"] = "store absent"
    # The same grids joined to each model's flow properties. A county appears
    # here only when a model's PROPERTIES rows land on cells TWDB stamped with
    # that county, which is a narrower thing than the grid computing there.
    gcp = _load("gam_county_properties.json")
    if gcp:
        for r in (gcp.get("models") or {}).values():
            if not r.get("joined"):
                continue
            for c in (r.get("counties") or {}):
                n = cs.named(c)
                if n:
                    add("gam_modelled_flow_properties", n)
    else:
        notes["gam_modelled_flow_properties"] = "store absent"
    # TWDB's own copy of each district's management plan. The counties come
    # from the district directory's mapped boundary, not from the plan, because
    # the plan is a document about the district and the boundary is what says
    # where the district is.
    #
    # HELD is not READ and READ is not RULES. The first column counts a plan
    # whose text this platform actually has; the second counts only the plans
    # that carry the district's adopted rules as an attachment, which is a much
    # smaller thing and the reason the store exists. A county under a district
    # with no plan held is blank, and blank means nobody here has the document —
    # never that the district failed to file one.
    mp = _load("district_mgmt_plans.json")
    if mp:
        dirn = _load("gcd_directory.json") or {}
        counties_of = {d["name"]: ((d.get("overlay") or {}).get("counties") or [])
                       for d in (dirn.get("districts") or [])}
        for name, r in (mp.get("districts") or {}).items():
            if not r.get("read"):
                continue
            for c in counties_of.get(name, []):
                n = cs.named(c)
                if not n:
                    continue
                add("district_mgmt_plan_held", n)
                if r.get("rules_embedded"):
                    add("district_rules_inside_the_plan", n)
    else:
        notes["district_mgmt_plan_held"] = "store absent"
    # A PLAN READ BY OCR IS COUNTED APART FROM ONE WHOSE TEXT LAYER WAS READ,
    # and this column does not add to district_mgmt_plan_held. Eight plans
    # arrived as scans whose text layer is a cover sheet -- Coastal Plains is
    # 1,058 characters over 153 pages -- so their bodies had never been searched
    # at all. OCR recovered them, but text a machine read off a picture is not
    # the document's own text: tesseract misreads characters, and a rule number
    # or a volume taken from here has been guessed at rather than read. The
    # county is counted as one whose plan is now searchable, which is a
    # different and weaker thing.
    oc = _load("district_plan_ocr.json")
    if oc:
        dirn2 = _load("gcd_directory.json") or {}
        counties_ocr = {d["name"]: ((d.get("overlay") or {}).get("counties") or [])
                        for d in (dirn2.get("districts") or [])}
        for name, r in (oc.get("districts") or {}).items():
            if not r.get("read_by_ocr"):
                continue
            for c in counties_ocr.get(name, []):
                n = cs.named(c)
                if n:
                    add("district_mgmt_plan_read_by_ocr", n)
    else:
        notes["district_mgmt_plan_read_by_ocr"] = "store absent"
    # Adopted conditions read out of the explanatory reports. THREE COLUMNS, not
    # one, because the three are different claims: a figure adopted for the
    # county, one figure adopted for the whole area and attached to the county
    # under it, and a county the area's condition does not bind at all. Summing
    # them would say a county is covered three times over.
    eaa = _load("eaa_program.json")
    if eaa:
        for c in ((eaa.get("meta") or {}).get("counties") or []):
            n = cs.named(c)
            if n:
                add("eaa_program_governs", n)
    else:
        notes["eaa_program_governs"] = "store absent"
    # The register is a SECOND column against the programme's, not a refinement
    # of it: the Authority's plan reaches eight counties and its register names
    # seven. Caldwell is inside the Authority and holds no listed permit, which
    # is a real finding about where the issued rights sit and would be erased by
    # folding the two columns together.
    eap = _load("eaa_permits.json")
    if eap:
        for c, rec in (eap.get("by_county") or {}).items():
            n = cs.named(c)
            if not n:
                continue
            add("eaa_permits_in_the_register", n)
            if (rec.get("base_irrigation_acre_feet_per_year") or 0) > 0:
                add("eaa_base_irrigation_held", n)
    else:
        for k in ("eaa_permits_in_the_register", "eaa_base_irrigation_held"):
            notes[k] = "store absent"
    dcc = _load("dfc_county_conditions.json")
    if dcc:
        for c, rec in (dcc.get("counties") or {}).items():
            n = cs.named(c)
            if not n:
                continue
            if rec.get("county_scale"):
                add("dfc_county_scale_in_the_report", n)
            if rec.get("area_wide"):
                add("dfc_area_wide_reaching_the_county", n)
            if rec.get("not_bound"):
                add("dfc_adopted_condition_does_not_bind", n)
            if any(r.get("units") == "acre-feet per month" for r in rec.get("county_scale") or []):
                add("dfc_flow_condition_in_the_report", n)
            if rec.get("non_relevant_via_district"):
                add("dfc_non_relevant_via_district", n)
    else:
        for k in ("dfc_county_scale_in_the_report", "dfc_area_wide_reaching_the_county",
                  "dfc_adopted_condition_does_not_bind", "dfc_non_relevant_via_district",
                  "dfc_flow_condition_in_the_report"):
            notes[k] = "store absent"
    # What the systems OPERATE, as against where they report serving. Counted
    # per county from SDWIS's own county_served, so a system serving several
    # counties is counted in each and the columns do not sum to a state total.
    # _load resolves under data/water/; this store lives under data/pws/, which
    # is the same estate and a different directory.
    _pf = os.path.join(ROOT, "data", "pws", "facilities.json")
    pfac = None
    if os.path.exists(_pf):
        with open(_pf, encoding="utf-8") as fh:
            pfac = json.load(fh)
    if pfac:
        for county, rec in (pfac.get("by_county") or {}).items():
            n = cs.named(county)
            if not n:
                continue
            for _ in range(int(rec.get("systems") or 0)):
                add("pws_facility_systems", n)
            for _ in range(int(rec.get("systems_that_only_buy") or 0)):
                add("pws_systems_that_only_buy", n)
            for _ in range(int(rec.get("systems_with_a_treatment_record") or 0)):
                add("pws_treatment_recorded", n)
            for _ in range(int(rec.get("systems_treating_a_raw_water_constituent") or 0)):
                add("pws_treats_a_raw_water_constituent", n)
    else:
        for k in ("pws_facility_systems", "pws_systems_that_only_buy", "pws_treatment_recorded",
                  "pws_treats_a_raw_water_constituent"):
            notes[k] = "store absent"
    # WHO EACH SYSTEM ALREADY SERVES. Counted from the connections store's own
    # county rollup, which it builds from the same SDWIS county table the
    # facility columns use, so the two are comparable — and so this page does not
    # depend on a raw file that is not in the checkout.
    pcon = _load("pws_connections.json")
    if pcon:
        for county, rec in (pcon.get("by_county") or {}).items():
            n = cs.named(county)
            if not n:
                continue
            for _ in range(int(rec.get("systems_with_a_categorical_report") or 0)):
                add("pws_categorical_report", n)
            for _ in range(int(rec.get("systems_metering_industrial") or 0)):
                add("pws_meters_industrial", n)
            for _ in range(int(rec.get("systems_metering_reuse") or 0)):
                add("pws_meters_reuse", n)
    else:
        for k in ("pws_categorical_report", "pws_meters_industrial", "pws_meters_reuse"):
            notes[k] = "store absent"
    # WHAT THE TAPS SHOWED. Counted on SDWIS's own county for the system; the
    # second column is the LATEST completed round only, because a round that
    # reached the action level in 2017 and has been under it since is a
    # different fact from one that is over it now, and the systems dict keeps
    # both.
    plcr = _load("pws_lcr.json")
    if plcr:
        for county, rec in (plcr.get("by_county") or {}).items():
            n = cs.named(county)
            if not n:
                continue
            for _ in range(int(rec.get("systems_with_a_lead_record") or 0)):
                add("pws_lcr_record", n)
            for _ in range(int(rec.get("systems_whose_latest_lead_is_at_or_above_action_level") or 0)):
                add("pws_lcr_latest_lead_at_al", n)
    else:
        for k in ("pws_lcr_record", "pws_lcr_latest_lead_at_al"):
            notes[k] = "store absent"
    # HOW THE PLANT WAS FOUND. Active systems only, on SDWIS's own county; the
    # second column is the latest survey, because a deficiency found in 2015 and
    # cleared since is a different fact from one standing now.
    psv = _load("pws_site_visits.json")
    if psv:
        for county, rec in (psv.get("by_county") or {}).items():
            n = cs.named(county)
            if not n:
                continue
            for _ in range(int(rec.get("active_systems_with_a_survey") or 0)):
                add("pws_survey_on_record", n)
            for _ in range(int(rec.get("active_systems_whose_latest_survey_found_a_significant_deficiency") or 0)):
                add("pws_survey_significant_latest", n)
    else:
        for k in ("pws_survey_on_record", "pws_survey_significant_latest"):
            notes[k] = "store absent"
    # WHAT THE SYSTEM WAS CITED FOR. Active systems only, on SDWIS's own county;
    # health-based and monitoring violations are never summed, and "open" is
    # the absence of a return-to-compliance date in the record.
    pcmp = _load("pws_compliance.json")
    if pcmp:
        for county, rec in (pcmp.get("by_county") or {}).items():
            n = cs.named(county)
            if not n:
                continue
            for _ in range(int(rec.get("active_systems_with_a_violation_record") or 0)):
                add("pws_violation_record", n)
            for _ in range(int(rec.get("active_systems_with_a_health_based_violation_since_recent") or 0)):
                add("pws_health_violation_since_2020", n)
            for _ in range(int(rec.get("active_systems_with_a_health_based_violation_open_in_record") or 0)):
                add("pws_health_violation_open", n)
            for _ in range(int(rec.get("active_systems_with_a_measured_exceedance_since_recent") or 0)):
                add("pws_exceedance_measured_since_2020", n)
    else:
        for k in ("pws_violation_record", "pws_health_violation_since_2020", "pws_health_violation_open",
                  "pws_exceedance_measured_since_2020"):
            notes[k] = "store absent"
    # WHAT THE STATE DID. Active systems only; formal actions only, since the
    # informal notices were never pulled and an absence must mean the absence
    # of a formal action.
    penf = _load("pws_enforcement.json")
    if penf:
        for county, rec in (penf.get("by_county") or {}).items():
            n = cs.named(county)
            if not n:
                continue
            for _ in range(int(rec.get("active_systems_with_a_formal_action_since_recent") or 0)):
                add("pws_formal_action_since_2020", n)
            for _ in range(int(rec.get("active_systems_with_a_formal_action_over_health_based_since_recent") or 0)):
                add("pws_formal_action_over_health_based_since_2020", n)
            for _ in range(int(rec.get("active_systems_with_a_boil_water_order_since_recent") or 0)):
                add("pws_boil_water_order_since_2020", n)
    else:
        for k in ("pws_formal_action_since_2020", "pws_formal_action_over_health_based_since_2020",
                  "pws_boil_water_order_since_2020"):
            notes[k] = "store absent"
    # HOW PEAKED EACH SYSTEM'S YEAR IS. Counted on the county the intake report
    # itself records for the entity, not through the PWS join — the report is the
    # only source for both the figure and the county, so they agree by
    # construction. Stale filings are excluded from both columns.
    mint = _load("municipal_intake.json")
    if mint:
        newest = max((r.get("year") or 0) for r in (mint.get("entities") or {}).values()) or None
        for rec in (mint.get("entities") or {}).values():
            behind = rec.get("years_behind_the_newest_report")
            if behind is None or behind > 2:
                continue
            n2 = cs.named(rec.get("county"))
            if not n2:
                continue
            add("pws_monthly_intake_recent", n2)
            if (rec.get("peaking_factor") or 0) >= 2:
                add("pws_peaks_above_two", n2)
    else:
        for k in ("pws_monthly_intake_recent", "pws_peaks_above_two"):
            notes[k] = "store absent"
    # Sanitary sewer overflows. The second column counts only counties with a
    # wet-weather (infiltration and inflow) overflow, because that is the only
    # cause here that is about capacity; a county full of grease blockages must
    # not read as a county with a capacity problem.
    so = _load("sso.json")
    for name, r in ((so or {}).get("counties") or {}).items():
        n = cs.named(name)
        if not n or not r.get("incidents"):
            continue
        add("sso_reported", n)
        if r.get("capacity_related_incidents"):
            add("sso_capacity_related", n)
    if not so:
        notes["sso_reported"] = "store absent"
    return tally, notes


# The GWDB parquet is gitignored, so a checkout without it (a refresh run on GitHub's runners, a fresh session) would
# write these two rows as zeros, and a refresh pull request would carry the zeros into the working branch. They are
# carried from the coverage file on disk instead, and say so; they move only when a build with the parquet on disk
# rewrites them (oilfield-water round 7, the check-in of 2026-11-01).
CARRIED_WHEN_ABSENT = {"gwdb_wells": GWDB_WELLS, "gwdb_quality": GWDB_WELLS}
CARRIED_NOTE = "the GWDB parquet is not in this checkout (gitignored); carried from county_coverage.json as built"


def carry_absent(tally: dict, notes: dict, previous_path: str, inputs: dict | None = None) -> list[str]:
    """Carry each dataset whose gitignored input is absent from the coverage file at previous_path, county by county,
    into tally; note it, keeping a carried row's first note so its date stays the full build's. Returns the keys
    carried; none where the previous file is missing or never held the dataset."""
    inputs = CARRIED_WHEN_ABSENT if inputs is None else inputs
    absent = [k for k, path in inputs.items() if not os.path.exists(path)]
    if not absent or not os.path.exists(previous_path):
        return []
    with open(previous_path, encoding="utf-8") as fh:
        prev = json.load(fh)
    pc = prev.get("counties") or {}
    pm = prev.get("meta") or {}
    carried = []
    for k in absent:
        if not any(k in (pc.get(n) or {}) for n in tally):
            continue
        for n in tally:
            tally[n][k] = int((pc.get(n) or {}).get(k) or 0)
        was = str((pm.get("notes") or {}).get(k) or "")
        notes[k] = was if was.startswith(CARRIED_NOTE) else (f"{CARRIED_NOTE} {pm.get('built')}"
                                                             + (f", whose rows were {was}" if was.startswith("counted from") else ""))
        carried.append(k)
    return carried


def build(out_json: str = OUT_JSON, out_md: str = OUT_MD) -> dict:
    cs = Counties()
    tally, notes = count(cs)
    carry_absent(tally, notes, out_json)
    keys = [k for k, *_ in DATASETS]
    per_ds = {k: {"counties": sum(1 for n in cs.names if tally[n][k] > 0), "records": sum(tally[n][k] for n in cs.names)} for k in keys}
    covered = {n: sum(1 for k in keys if tally[n][k] > 0) for n in cs.names}
    today = _dt.date.today().isoformat()
    meta = {"version": "county-coverage-1", "built": today, "counties": len(cs.names), "datasets": [{"key": k, "label": l, "store": s, "county_by": h} for k, l, s, h in DATASETS],
            "statewide_by_construction": list(STATEWIDE), "per_dataset": per_ds, "notes": notes,
            "note": "records held per county, attributed by the store's county field, the county polygon a point falls in, or the county keys a planning record names; "
                    "a zero is an absence of records, never a finding about water. Water rights carry no location in the store and impaired segments are basin-scoped, so neither is counted."}
    doc = {"meta": meta, "counties": {n: dict(tally[n], fips=cs.fips[n], datasets_with_records=covered[n]) for n in cs.names}}
    with open(out_json + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(out_json + ".tmp", out_json)
    # the markdown
    lines = ["# Water data coverage by county", "",
             f"Generated {today} by `platform/bulk/build_water_county_coverage.py` from the stores under `data/water/` (and the GWDB parquet). "
             "Counts are records held per county — by the store's county field, the county polygon a point falls in (Census TIGER boundaries), "
             "or the county keys a planning record names. A zero is an absence of records, never a finding about water. "
             "Statewide stores that cover every county by construction are listed, not counted.", "",
             "## Datasets", "", "| dataset | store | county by | counties with a record | records |", "|---|---|---|---|---|"]
    for k, l, s, h in DATASETS:
        lines.append(f"| {l} | `{s}` | {h} | {per_ds[k]['counties']} of 254 | {per_ds[k]['records']:,} |")
    # Some of the thinnest counties are oil counties: thin on surface water, not on oilfield water, and the paragraph
    # below says so from the matrix itself rather than from a list written down once. A county counts as one here when
    # it holds OIL_FLOOR or more of any of the three: wells completed since 2014 with a surface-casing shoe, disposal
    # wells in the Commission's UIC records, drillers' reports filed for rig or frac water; a county with a stray well
    # or two is not called an oil county.
    OIL_FLOOR = 25
    oil_cols = (("surface_casing_wells", "wells completed since 2014 with a surface-casing shoe"),
                ("uic_disposal_wells", "disposal wells in the Commission's UIC records"),
                ("oilfield_supply_reports", "drillers' reports filed for rig or frac water"))
    thin = sorted(cs.names, key=lambda n: (covered[n], n))[:10]
    oily = [n for n in thin if any((tally[n].get(k) or 0) >= OIL_FLOOR for k, _ in oil_cols)]

    def _held(n: str) -> str:
        items = [f"{tally[n].get(k) or 0:,} {label}" for k, label in oil_cols if tally[n].get(k)]
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]

    word = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "all ten"}
    oil_sentence = ((f"{', '.join(oily[:-1]) + ' and ' + oily[-1] if len(oily) > 1 else oily[0]}, "
                     f"{word[len(oily)]} of the ten thinnest, {'are oil counties' if len(oily) > 1 else 'is an oil county'} — "
                     + "; ".join(f"{n} holds {_held(n)}" for n in oily)
                     + f" — and {'they are' if len(oily) > 1 else 'it is'} thin on surface water, not on oilfield water, which the "
                     "oilfield columns record: the supply reports and the districts' registers, the Commission's wellbores, casing "
                     "shoes, disposal wells and cases, produced-water samples, mining pumpage and the brackish band "
                     "(`platform/docs/oilfield-water.md`). ") if oily else "")
    lines += ["", "Statewide by construction: " + "; ".join(STATEWIDE) + ".", "",
              "Not counted: water rights (no location in the store; joined by basin and watermaster area at render time), impaired segments (basin-scoped geometry), "
              "capture-zone and service-area polygons beyond the system count above.", "",
              "## Reading the gaps", "",
              "The counties with the fewest datasets are mostly dry or small counties with no gauged perennial stream, no monitored "
              "reservoir and few permitted dischargers: an absence of records that mostly reflects an absence of the thing recorded, not a gap "
              "in acquisition. " + oil_sentence + "The DFC column counts only statements that name the county; district-scoped and GMA-wide statements reach every "
              "county in the district or area at render time through `dfc.for_parcel`, so a dash there is not an absent DFC. Restrictions are a "
              "self-reported list. The acquisition queue in `water-coverage.md` is what remains to pull; this page is where a pull would land.", "",
              "## Counties with the fewest datasets", ""]
    order = sorted(cs.names, key=lambda n: (covered[n], n))
    lines += ["| county | datasets with a record (of %d) | missing |" % len(keys), "|---|---|---|"]
    labels = {k: l for k, l, *_ in DATASETS}
    for n in order[:25]:
        missing = [labels[k] for k in keys if tally[n][k] == 0]
        lines.append(f"| {n} | {covered[n]} | {', '.join(missing)} |")
    lines += ["", "## Matrix (254 counties)", "", "| county | " + " | ".join(labels[k] for k in keys) + " | datasets |", "|---|" + "---|" * (len(keys) + 1)]
    for n in cs.names:
        lines.append(f"| {n} | " + " | ".join(f"{tally[n][k]:,}" if tally[n][k] else "—" for k in keys) + f" | {covered[n]} |")
    with open(out_md + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(out_md + ".tmp", out_md)
    return meta


def main(argv=None) -> int:
    m = build()
    p = m["per_dataset"]
    print("; ".join(f"{k} {v['counties']}/254 ({v['records']:,})" for k, v in p.items()))
    print(f"→ {OUT_JSON}, {OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
