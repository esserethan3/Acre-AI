#!/usr/bin/env python3
"""The districts' own well registers and monitoring inventories published as
public ArcGIS layers — twenty-three registers on the Halff GMS server
(gisservices.halff.com, the dashboard vendor behind the districts' public
map pages), Middle Pecos among them, plus a consultant's subset of
Prairielands' register and Kinney's monitoring network found by the
catalogue probe → data/water/district_well_registers.json.gz

The store is gzip-compressed, compact JSON with null-valued keys left off each
row (176,820 rows would be 140 MB indented, past GitHub's 100 MB file limit;
~4 MB gzipped, as data/water/sdr_tech/*.json.gz already is). A row therefore
carries a key only where the layer filed a value; readers use .get().

    python3 platform/bulk/build_district_well_registers.py [--only <source key in SOURCES>] [--out PATH]

WHAT EACH ONE IS — the layer's own meaning, not a reading of it:

  Middle Pecos GCD   the District's well register, served by its own
                     dashboard vendor (gisservices.halff.com, MPGCD_Wells_PROD,
                     "All Wells", 3,893 rows). Every well the District has on
                     file with its use, exempt status, status, aquifer, county,
                     depth, casing, pump, static level and the dates the
                     application and drilling were recorded. The codes on the
                     "All Wells" layer are decoded by the District's own
                     companion layers ("Wells by Exempt Status" carries the
                     use and exempt words for every row; "Monitor Wells"
                     carries the status, aquifer, county and pump-type words
                     for 141 rows, from which every code that occurs on a
                     monitor well is named; a code that occurs on no monitor
                     well stays a code). The county code is the alphabetical
                     index of the Texas county (186 Pecos, 195 Reeves, 53
                     Crockett), checked against the county list here.
  Prairielands GCD   105 well points published by the account CAI_Austin — a
                     consultant, not the District — carrying the District's
                     register fields (PGCD ids, use, status, exempt, aquifer,
                     depth, static level, the test as printed). The item does
                     not say how the 105 were chosen (a Distance field of 0,
                     50 or 55 suggests a buffer export). A CONSULTANT-PUBLISHED
                     SUBSET, labelled as such; not the District's register and
                     not a count of the District's wells.
  Kinney County GCD  111 points in a view titled DRAFT, published by the
                     account u06364ARC — not the District's own account — as
                     "StaticWellsRainGauges": the monitoring network, each
                     point typed Automated, Direct Read, Instrumented Only,
                     Historical, Reported by Others or Rain Gauge. A rain gauge
                     is not a well; a monitoring point is not a permit and
                     carries no reading here. An INVENTORY OF WHERE THE
                     DISTRICT (or its consultant) MONITORS.

A DISTRICT'S OWN PUBLIC FILE (shapefile_register). Barton Springs/EACD's
well-data application (welldata.bseacd.org, linked from bseacd.org) names a
zipped shapefile of the District's ACTIVE PERMITTED WELLS as its public
download, refreshed daily: 353 wells holding a current permit (Individual
or Limited Production Permit; two exempt beside them) with use, aquifer,
formation, management zone, depth and bore. Read as kind 'permitted well
(active)' beside the District's monitoring network; the well id, the
street address, the permit-holder-and-number field and the driller are
dropped at the row. A refresh of one of a district's sources keeps the
district's other publications.

WHAT IS KEPT AND WHAT IS NOT. Location, use, exempt status, status, aquifer,
county, depth, casing, pump depth and size, capacities, static level, dates
as years, TWDB state well numbers (public keys) and SDR report numbers. The
District's own well ids, well names, owner, land-owner, operator, driller,
installer and plugger identities, addresses, parcel ids, property areas,
comment and construction-note fields are dropped at the row. Middle Pecos
flags 547 rows Confidential: those rows are COUNTED and not carried — by
county (the row's county code, else its point, which is not kept) and by the
District's own use word, into the county roll-up as confidential_by_use. Units
are not stated by any of the three services; the field names imply feet for
depths and levels, inches for casing and gallons per minute for capacities,
and the store says so rather than asserting it.

WHAT IT IS NOT. A register says which wells and what for. It carries no
permitted volume and no pumping. A static level on a register row is a
figure filed at completion (or copied from a report), not a measurement
dated here. A count of registered wells is not an allocation, a capacity or
a yield, and nothing here is water under any parcel.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from statistics import median

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import keep as keep_place  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
OUT = os.path.join(ROOT, "data", "water", "district_well_registers.json.gz")
UA = "acre-ai water research (urllib; district well registers)"

MP = "https://gisservices.halff.com/ags/rest/services/MiddlePecosGCD/MPGCD_Wells_PROD/MapServer"
PR = "https://services.arcgis.com/vrxQ2YTzI1s1ARvj/arcgis/rest/services/Prairielands_GCD/FeatureServer/0"
KC = "https://services3.arcgis.com/Cnw4LfslQ07yRXuZ/arcgis/rest/services/DRAFT_Kinney_County_Groundwater_Conservation_District_Monitoring_Wells_view/FeatureServer/0"

SOURCES = {
    "mpgcd": {"district": "Middle Pecos Groundwater Conservation District", "publisher": "the District's dashboard vendor (Halff) on the District's behalf: mpgcd.halff.com's Map/Public page loads this service",
              "layer": f"{MP}/0", "companions": {"words": f"{MP}/2", "monitor": f"{MP}/4"}, "item": None, "meaning": "the District's well register (\"All Wells\")"},
    "prairielands": {"kinds": ["registered well (consultant-published subset)"], "district": "Prairielands Groundwater Conservation District", "publisher": "ArcGIS Online account CAI_Austin (a consultant; not the District's account)",
                     "layer": PR, "item": "fdd20d2bd46e4935974b850829578aed", "meaning": "a consultant-published SUBSET of the District's register: 105 points whose selection the item does not state"},
    "kinney": {"district": "Kinney County Groundwater Conservation District", "kinds": ["monitoring point", "rain gauge"], "publisher": "ArcGIS Online account u06364ARC (a view titled DRAFT; not the District's account)",
               "layer": KC, "item": "3df99b639d0145fb976db1a1f1cfb81f", "meaning": "the monitoring network (static-level wells and rain gauges): an inventory of where readings are taken, not the readings"},
    # The Halff GMS server (below): read only where the district's own public page loads the service or the district labelled it Public.
    "brewster": {"district": "Brewster County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/BrewsterCountyGCD/Brewster_Wells_PROD/MapServer/7",
                 "evidence": "the service's own 'Wells for Search public' layer (7), the District's public variant of its register (1,182 of 1,185 rows; the three it holds back are not on it)"},
    "brush_country": {"district": "Brush Country Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/BrushCountryGCD/BrushCountryGCD_Wells_Prod_Public/MapServer/3",
                      "evidence": "a service the District labelled Public (BrushCountryGCD_Wells_Prod_Public), loaded by brushcountrygcd.halff.com/Map/Public"},
    "gonzales": {"district": "Gonzales County Underground Water Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/GonzalesUWCD/GonzalesUWCD_Wells_PROD/MapServer/6",
                 "evidence": "loaded by the District's public map page gcuwcd.halff.com/Map/Public (its 'Wells For Search' layer, 5,964 rows), which the District's own website (gcuwcd.org) links — the link was found on a re-probe on 2026-09-22; the service's 'Wells with Water Levels' (16,438) and 'Wells with Water Quality' (3,590) layers carry positions and ids only, no readings, and are not read"},
    "cow_creek": {"district": "Cow Creek Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/CowCreekGCD/CowCreekGCD_Wells_PROD/MapServer/3",
                  "evidence": "loaded by the District's public map page cowcreekgcd.halff.com/Map/Public"},
    "duval": {"district": "Duval County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/DuvalGCD/DuvalGCD_Wells_Prod/MapServer/5",
              "evidence": "loaded by the District's public map page duvalgcd.halff.com/Map/Public, which the District's website links"},
    "evergreen": {"district": "Evergreen Underground Water Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/EUWCD/EUWCD_Wells_PROD/MapServer/3",
                  "evidence": "loaded by the District's public map page euwcd.halff.com/Map/Public, which the District's website links"},
    "fayette": {"district": "Fayette County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/FayetteGCD/FayetteGCD_Wells_PROD/MapServer/6",
                "evidence": "loaded by the District's public map page fcgcd.halff.com/Map/Public, which the District's website links"},
    "lost_pines": {"district": "Lost Pines Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/LostPinesGCD/LostPinesGCD_Wells_Prod/MapServer/3",
                   "evidence": "loaded by the District's public map page lostpinesgcd.halff.com/Map/Public, which the District's website links"},
    "mid_east_texas": {"district": "Mid-East Texas Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/METGCD/METGCD_Wells_PROD/MapServer/0",
                       "evidence": "loaded by the District's public map page metgcd.halff.com/Map/Public, which the District's website links"},
    "middle_trinity": {"district": "Middle Trinity Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/MTGCD/MTGCD_Wells_PROD/MapServer/2",
                       "words_by_id": {"url": "https://gisservices.halff.com/ags/rest/services/MTGCD/MTGCD_Wells_PROD/MapServer/14", "fields": ["PermitType"]},
                       "evidence": "loaded by the District's public map page mtgcd.halff.com/Map/Public, which the District's website links; the layer's own Confidential flag is honoured (its '- Secure' twins are not read)"},
    "north_plains": {"district": "North Plains Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/NorthPlainsGCD/NorthPlainsGCD_PROD/MapServer/14",
                     "evidence": "loaded by the District's public map page npgcd.halff.com/Map/Public, which the District's website links; the 'Winter Water Level Well?' layer is the register with the District's winter-measurement flag beside it, and its Confidential flag is honoured"},
    "northern_trinity": {"district": "Northern Trinity Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/NTGCD/NTGCD_Wells_Prod/MapServer/6",
                         "evidence": "loaded by the District's public map page ntgcd.halff.com/Map/Public, which the District's website links"},
    "panhandle": {"district": "Panhandle Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/PanhandleGCD/PanhandleGCD_Wells_PROD/MapServer/3",
                  "evidence": "loaded by the District's public map page panhandlegcd.halff.com/Map/Public (the District's ArcGIS Online Public Map, read for its observation network, is a second publication of the same register)"},
    "panola": {"district": "Panola County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/PCGCD/PCGCD_Wells_Prod_Public/MapServer/0",
               "evidence": "a service the District labelled Public (PCGCD_Wells_Prod_Public), loaded by the District's public map page pcgcd.halff.com/Map/Public, which the District's website links"},
    "post_oak_savannah": {"district": "Post Oak Savannah Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/POSGCD/POSGCD_Wells_PROD/MapServer/2",
                          "evidence": "the service's own 'All Wells Data Public' layer (2), the District's public variant, loaded by posgcd.halff.com/Map/Public, which the District's website links"},
    "prairielands_register": {"district": "Prairielands Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/Prairielands/Prairielands_Wells_PROD/MapServer/3",
                              "evidence": "loaded by the District's public map page prairielandsgcd.halff.com/Map/Public, which the District's website links — the District's own register, beside which the consultant's 105-point subset (above) is kept as a subset",
                              "meaning": "the District's well register (\"Wells for Search\")"},
    "pecan_valley": {"district": "Pecan Valley Groundwater Conservation District", "gms": "coded", "layer": "https://gisservices.halff.com/ags/rest/services/PVGCD/PVGCD_Wells_PROD/MapServer/4",
                     "companions": {"WellUseId": ("https://gisservices.halff.com/ags/rest/services/PVGCD/PVGCD_Wells_PROD/MapServer/0", "WellUse"),
                                    "WellStatusId": ("https://gisservices.halff.com/ags/rest/services/PVGCD/PVGCD_Wells_PROD/MapServer/2", "WellStatus"),
                                    "WellTypeId": ("https://gisservices.halff.com/ags/rest/services/PVGCD/PVGCD_Wells_PROD/MapServer/3", "WellType"),
                                    "AquiferId": ("https://gisservices.halff.com/ags/rest/services/PVGCD/PVGCD_Wells_PROD/MapServer/7", "Aquifer"),
                                    "Exempt": ("https://gisservices.halff.com/ags/rest/services/PVGCD/PVGCD_Wells_PROD/MapServer/5", "Exempt")},
                     "evidence": "loaded by the District's public map page pvgcd.halff.com/Map/Public; the 'All Wells' layer's codes are decoded by the service's own 'Wells by …' and 'For Search' layers"},
    "rusk": {"district": "Rusk County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/RCGCD/RCGCD_Wells_PROD19/MapServer/0",
             "evidence": "loaded by the District's public map page rcgcd.halff.com/Map/Public (the page also loads a 'Well Owners' service, which is not read)"},
    "reeves": {"district": "Reeves County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/Reeves/Reeves_Wells_PROD_Public/MapServer/0",
               "evidence": "a service the District labelled Public (Reeves_Wells_PROD_Public), loaded by the District's public map page reevescountygcd.halff.com/Map/Public"},
    "sandy_land": {"district": "Sandy Land Underground Water Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/SandylandUWCD/Sandyland_Wells_PROD/MapServer/3",
                   "evidence": "loaded by the District's public map page sandylanduwcd.halff.com/Map/Public, which the District's website links"},
    "starr": {"district": "Starr County Drainage and Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/StarrCountyGCD/StarrCountyGCD_Wells_Prod_Public/MapServer/3",
              "evidence": "a service the District labelled Public (StarrCountyGCD_Wells_Prod_Public); no public map page of the District's was found (the District lists no website)"},
    "trinity_glen_rose": {"district": "Trinity Glen Rose Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/TGRGCD/TGRGCD_PROD_PUBLIC/MapServer/0",
                          "evidence": "a service the District labelled PUBLIC (TGRGCD_PROD_PUBLIC), loaded by the District's public map page trinityglenrosegcd.halff.com/Map/Public, which the District's website links"},
    "culberson": {"district": "Culberson County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/CulbersonCounty/Wells_PROD_Public/MapServer/1",
                  "evidence": "a service the District labelled Public (CulbersonCounty/Wells_PROD_Public); no public map page of the District's was found"},
    "high_plains": {"district": "High Plains Underground Water Conservation District No. 1",
                    "layers": {"Permitted/Registered": "https://gis.hpwd.org/arcgis/rest/services/HalffService/WebMapWells/MapServer/0",
                               "All Others": "https://gis.hpwd.org/arcgis/rest/services/HalffService/WebMapWells/MapServer/1"},
                    "meaning": "the District's well register as its public map draws it: permit type and status, use, aquifer, county, depths and the base of the aquifer at the well",
                    "evidence": "loaded by the District's own public map (map.hpwd.org, linked from hpwd.org) from the District's own ArcGIS server gis.hpwd.org, read without login; the batch-7 read of the same server kept only counts from the LiveAllWells inventory — this is the register itself"},
    "hickory": {"district": "Hickory Underground Water Conservation District No. 1", "layer": "https://services7.arcgis.com/UCWuMi7Oyffc7dIq/arcgis/rest/services/july2026wellsPUBLIC/FeatureServer/0",
                "publisher": "the District itself, from its own ArcGIS Online account (Hickoryuwcd)",
                "meaning": "the District's well register as its 'Public' web map draws it: use, formation, depth, static level as filed, casing, pump setting, power, lift, yield as filed, the aquifer's top, base and net thickness at the well, and the TWDB well-report number",
                "evidence": "published as PUBLIC by the District's own ArcGIS Online account — the layer is named 'july2026wellsPUBLIC' and is the WELLS layer of the District's 'Public' web map; the District's website links its all-in-one map, which draws the January 2026 layer of the same register",
                "fields": {"B_TWDB_TRACKING__": "sdr_report_number", "D_COUNTY": "county", "LATITUDE": "lat", "LONGITUDE": "lon", "H_Elev": "elevation_ft", "J_Date_Drilled": "completion_year",
                           "K_Use": "use", "L_DEPTH": "depth_ft", "M_SWL": "static_level_ft", "N_Casing_Depth": "casing_size_in", "O_Casing_Type": "casing_type", "P_Casing_Depth": "casing_depth_ft",
                           "Q_Pump_Set": "pump_depth_ft", "R_Power": "power_as_filed", "S_Lift_Metho": "lift_method", "T_Yield": "yield_gpm_as_filed", "ZO_Formation": "aquifer",
                           "ZP_TOA": "top_of_aquifer_ft", "ZP_BOA": "base_of_aquifer_depth_ft", "ZR_NetThick": "net_thickness_ft"},
                "drop": ["A_FIELD_", "C_WELL_NAME", "I_driller", "zt_WELL_LOG", "FID", "OBJECTID"],
                "bounds": {"casing_size_in": (0.5, 36)},
                "field_notes": "the layer labels two fields 'Casing_Depth': the first (N, values like 4.5 and 6) is read as the casing size in inches and the second (P, values like 65 and 117) as the casing depth in feet, by position and range against the District's other well layer, whose columns are CASING_SIZE, CASING_TYPE, CASING_DEPTH; a first-field value outside 0.5–36 is not an inch size and is not carried, counted; the well-log link repeats the TWDB report number and is dropped",
                "units": "not stated by the service; feet for depth, static level, casing and pump depths and the aquifer top, base and thickness, inches for casing size and gallons per minute for yield are implied by the District's other well layer's column names"},
    "bseacd": {"district": "Barton Springs/Edwards Aquifer Conservation District", "layer": "https://services1.arcgis.com/Uprib3b3kfYrpDX6/arcgis/rest/services/July2019/FeatureServer/0", "kind": "monitoring point",
               "publisher": "the District itself, from its own ArcGIS Online account (jwatson@bseacd.org)",
               "meaning": "the District's groundwater-monitoring network (its 2019 monitor-site list): where the District reads water levels, continuously or periodically, and each site's aquifer and construction as filed — not a well register and not the readings",
               "evidence": "the District's website embeds its 'Monitoring Sites' web map (bseacd.maps.arcgis.com), which draws this layer",
               "fields": {"SWN": "state_well_number", "Status": "monitoring_type", "County": "county", "Date_Drilled": "completion_year", "MP_ft": "measuring_point_as_filed", "TD_ft": "depth_ft",
                          "AquiferSimple": "aquifer_short", "AquiferCode": "aquifer", "AquiferSetting": "aquifer_setting", "Periodofrecord": "period_of_record_as_filed", "ExistingPeriodOfRecord": "existing_period_of_record",
                          "BoreholeDiameter_in": "borehole_diameter_in", "CasingType": "casing_type", "CasingDepth": "casing_depth_ft", "ProductionZoneCompletion": "completion_as_filed",
                          "GeophysicalLog": "geophysical_log_as_filed", "SurfaceGeology": "surface_geology", "DDLat": "lat", "DDLong": "lon", "LSD_ftmsl": "elevation_ft",
                          "MinDTW": "min_depth_to_water_ft_as_filed", "MaxDTW": "max_depth_to_water_ft_as_filed", "ReportedYield_gpm": "yield_gpm_as_filed",
                          "SpecificCapacity_gpm_ft": "specific_capacity_gpm_per_ft_as_filed", "MaxDrawdown_ft": "max_drawdown_ft_as_filed", "WaterConductivity_uScm_mgL": "conductivity_as_filed"},
               "drop": ["ID", "Ranking", "WellName", "OwnerPhone", "Well_Owner", "WellContact", "OwnerEmail", "AddressLocation", "Directions", "Comment", "Comments", "OBJECTID",
                        "CableInfo", "CableLength", "Combinations_Access", "DateProbe", "Hydraulic_Parameter_notes", "LSDSource", "LatLong_Source", "MaxProbeSubmergence_ft", "MinProbeSubmergence_ft",
                        "PSI", "ProbeModel", "ProbeSN", "WLChng", "Webmap"],
               "field_notes": "MinDTW and MaxDTW are the site's filed range of depth to water, not dated readings; WaterConductivity's header names two units (uS/cm and mg/L) and the value is kept as filed; the probe, cable, access-combination and notes fields are equipment and access details, dropped; a County of 'False' is read as none and filled by position",
               "carries_no_volume": "a monitoring site carries no volume and, on this layer, no reading; it says where the District measures"},
    "bseacd_permits": {"district": "Barton Springs/Edwards Aquifer Conservation District", "file": "https://bseacd-data.org/pubfiles/bseacd_wells_active.zip", "kind": "permitted well (active)",
                       "publisher": "the District itself, from the public file its own well-data application (welldata.bseacd.org, linked from bseacd.org) downloads",
                       "meaning": "the District's ACTIVE PERMITTED WELLS — every well holding a current District permit (Individual or Limited Production Permit; two exempt wells beside them), with its use, aquifer, formation, management zone, depth and bore, refreshed daily by the District — not the District's monitoring network and not a list of every well in the District",
                       "evidence": "the District's own well-data application (welldata.bseacd.org) names this file as its public download of active wells; bseacd.org links the application",
                       "fields": {"county_nam": "county", "well_loc_1": "town", "watershed_": "watershed", "tx_grid": "state_grid_cell", "lat_dd": "lat", "lon_dd": "lon", "elevation_": "elevation_ft",
                                  "mgmtzone_n": "management_zone", "district_n": "permitting_district", "well_class": "exempt", "well_subcl": "permit_class", "primary_us": "use", "secondary_": "secondary_use",
                                  "drilled_da": "drilled_year", "well_depth": "depth_ft", "bore_diam_": "borehole_diameter_in", "aquifer_gr": "aquifer", "aquifer_na": "aquifer_unit", "formation_": "formation_code", "formatio_1": "formation"},
                       "drop": ["district_w", "well_locat", "permits_in", "driller_na"],
                       "field_notes": "well_class reads 'Nonexempt' or 'Exempt' and is carried as the exempt field; well_subcl is the District's permit class (IPP = Individual Production Permit, LPP = Limited Production Permit); district_n names the district whose permit the well holds (some wells in the District's file sit under the Edwards Aquifer Authority's or Plum Creek CD's permit); the District's well id, the street address, the permit-holder-and-number field and the driller are dropped at the row",
                       "units": "feet (depth, elevation) and inches (bore) as the field names say; the file states no unit",
                       "carries_no_volume": "no permitted-volume field: the file says which wells hold a permit and of what class, never how much"},
    "brazoria": {"district": "Brazoria County Groundwater Conservation District", "gms": True, "layer": "https://gisservices.halff.com/ags/rest/services/BrazoriaGMS/Brazoria_Wells_PROD/MapServer/3",
                 "evidence": "loaded by the District's public map page bcgroundwater.halff.com/Map/Public, which the District's website links"},
}

# Services on the same host that are NOT read, and why: no public page of the district's loads them and the district
# labelled none of them Public. They are listed so the refusal is visible beside the reads.
NOT_READ = {
    "Brazos Valley Groundwater Conservation District": "BVGCD_NextGen_Wells_Prod (7,823 rows) — the District's website links no dashboard and no service is labelled Public",
    "Hemphill County Underground Water Conservation District": "HemphillGCD_Wells_PROD (2,228 rows, a Confidential flag and a WaterLevelProgram field) — no public page found, none labelled Public",
    "Presidio County Underground Water Conservation District": "GMSPresidio/Presidio_Wells_PROD (916 rows) — no public page found, none labelled Public",
    "GMA 4 (a joint layer of several districts)": "GMA4_Wells_PROD (3,040 rows with a HasWaterLevels flag) — a groundwater management area's compilation, not a district's publication; the districts' own services are read instead",
}

MP_DROP = ["DistrictId", "LegacyId", "WellName", "Address", "ParcelId", "PropertyAreaAc", "DistanceNearestPropLine", "OwnerId", "LandOwnerId", "OperatorId",
           "DrillerId", "PumpInstallerId", "PluggerId", "Comment", "ConstructionNotes", "MeterId", "ApplicationTypeId", "ElevationSourceId", "CoordinateSourceId", "Id", "Position"]
PR_DROP = ["FID", "Id", "District", "WellName", "Driller", "DrillerI", "Address", "ParcelId", "Owner", "OwnerId", "Operator", "Operator_1", "LegacyId", "LandOwne", "LandOwne_1",
           "Plugger", "PluggerI", "Property", "Distance", "XCoord", "YCoord"]
KC_DROP = ["OBJECTID", "EcoKai_ID", "Monitoring_ID", "Local_Well_Name", "Owner_Manager"]


def _get(url: str, params: dict | None = None, tries: int = 5) -> dict:
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def _rows(layer: str, geometry: bool = True) -> tuple[list[dict], dict, int]:
    """Every feature of a layer, paged, checked against the service's own count."""
    info = _get(layer, {"f": "json"})
    expected = _get(f"{layer}/query", {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"]
    page = min(int(info.get("maxRecordCount") or 1000), 2000)
    off, feats = 0, []
    while True:
        d = _get(f"{layer}/query", {"where": "1=1", "outFields": "*", "returnGeometry": "true" if geometry else "false", "outSR": 4326,
                                    "resultOffset": off, "resultRecordCount": page, "f": "json"})
        if "error" in d:
            raise SystemExit(f"{layer}: {d['error']}")
        got = d.get("features") or []
        feats.extend(got)
        if len(got) < page and not d.get("exceededTransferLimit"):
            break
        off += len(got)
        time.sleep(0.4)
    if len(feats) != expected:
        raise SystemExit(f"{layer}: service counts {expected}, {len(feats)} rows read — refused")
    return feats, info, expected


def _num(v):
    if v in (None, "", " ", "-"):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _pos(v):
    """A depth, level, size or capacity: a printed 0 is the register's blank."""
    n = _num(v)
    return n if n is not None and n > 0 else None


def _year(v):
    if v in (None, "", 0):
        return None
    if isinstance(v, (int, float)) and v > 10_000:
        y = _dt.datetime.fromtimestamp(v / 1000, _dt.timezone.utc).year
        return y if 1800 <= y <= 2100 else None
    return None


def _swn(v) -> tuple[str | None, str | None]:
    """TWDB's state well number is seven digits; anything else is kept as a note, not a key."""
    s = str(v or "").strip()
    if not s or s == "0" or s == "-":
        return None, None
    s = s.lstrip("0") if len(s) > 7 else s
    if re.fullmatch(r"\d{7}", s):
        return s, None
    if re.fullmatch(r"\d{6}", s):
        return "0" + s, None
    return None, f"the layer prints '{s}', which is not a seven-digit state well number"


def _edit(info: dict):
    e = (info.get("editingInfo") or {}).get("dataLastEditDate")
    return _dt.datetime.fromtimestamp(e / 1000, _dt.timezone.utc).date().isoformat() if e else None


def _county_of(lon: float, lat: float):
    try:
        import county_shapes  # noqa: E402  (platform/bulk)
        return county_shapes.county_of(lon, lat)
    except Exception:  # noqa: BLE001
        return None


def _county_index() -> dict[int, str]:
    import county_shapes  # noqa: E402  (platform/bulk)
    names = sorted(county_shapes.shapes().keys())
    if len(names) != 254 or names[185] != "Pecos" or names[194] != "Reeves":
        raise SystemExit("the county list is not the 254-name alphabetical list the Middle Pecos county code indexes")
    return {i + 1: n for i, n in enumerate(names)}


# ---------------------------------------------------------------- Middle Pecos
def mpgcd(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["layer"])
    words, _, _ = _rows(spec["companions"]["words"], geometry=False)   # Id, Exempt, WellType, WellUse as words
    mon, _, _ = _rows(spec["companions"]["monitor"], geometry=False)   # 141 monitor wells, every field as words
    by_id = {f["attributes"]["Id"]: f["attributes"] for f in feats}
    use_words = {f["attributes"]["Id"]: f["attributes"] for f in words}
    # Code → word maps, learned from the monitor-well layer's words beside the all-wells layer's codes for the same Id.
    learned: dict[str, dict] = {k: {} for k in ("WellStatus", "Aquifer", "County", "PumpType")}
    conflicts = []
    for f in mon:
        a, c = f["attributes"], by_id.get(f["attributes"]["Id"])
        if not c:
            continue
        for k in learned:
            code, word = c.get(k + "Id"), a.get(k)
            if code is None or word is None:
                continue
            if learned[k].get(code, word) != word:
                conflicts.append((k, code, learned[k][code], word))
            learned[k][code] = word
    if conflicts:
        raise SystemExit(f"a code names two words on the monitor-well layer: {conflicts[:3]}")
    counties = _county_index()
    for code, word in learned["County"].items():
        if counties.get(code) != word:
            raise SystemExit(f"county code {code} is {word} on the monitor layer and {counties.get(code)} by alphabetical index")
    use_map, exempt_map = {}, {}
    for i, a in by_id.items():
        w = use_words.get(i) or {}
        if a.get("WellUseId") is not None and w.get("WellUse") is not None:
            use_map.setdefault(a["WellUseId"], w["WellUse"])
        if a.get("Exempt") is not None and w.get("Exempt") is not None:
            exempt_map.setdefault(a["Exempt"], w["Exempt"])
    rows, confidential, undecoded = [], 0, Counter()
    confidential_by = Counter()    # (county, the District's use word) of the rows it flags Confidential: counted, never carried
    swn_notes = Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        if a.get("Confidential") == 1:
            confidential += 1
            cty = counties.get(a["CountyId"]) if a.get("CountyId") is not None else None
            if cty is None and g.get("x") is not None and g.get("y") is not None:
                cty = _county_of(g["x"], g["y"])     # placed by its point for the count only; the point is not kept
            confidential_by[(cty or "(no county)", use_map.get(a["WellUseId"]) if a.get("WellUseId") is not None else None)] += 1
            continue
        swn, note = _swn(a.get("TwdbSwn"))
        if note:
            swn_notes[note] += 1

        def _code(k: str, m: dict):
            code = a.get(k + "Id") if k != "Exempt" else a.get("Exempt")
            if code is None:
                return None
            if code in m:
                return m[code]
            undecoded[f"{k} code {code}"] += 1
            return f"code {code} (undecoded by any public layer)"

        r = {"district": spec["district"], "kind": "registered well",
             "state_well_number": swn, "state_grid_cell": a.get("StateGridCell") or None,
             "lat": keep_place(g["y"]) if g.get("y") is not None else _num(a.get("Latitude")),
             "lon": keep_place(g["x"]) if g.get("x") is not None else _num(a.get("Longitude")),
             "county": counties.get(a["CountyId"]) if a.get("CountyId") is not None else None,
             "aquifer": _code("Aquifer", learned["Aquifer"]), "use": _code("WellUse", use_map), "exempt": _code("Exempt", exempt_map),
             "status": _code("WellStatus", learned["WellStatus"]), "well_type": (use_words.get(a["Id"]) or {}).get("WellType"),
             "monitoring": {1: True, 2: False}.get(a.get("Monitoring")),
             "elevation_ft": _num(a.get("Elevation")), "depth_ft": _pos(a.get("Depth")), "casing_size_in": _pos(a.get("CasingSize")),
             "pump_depth_ft": _pos(a.get("PumpDepth")), "pump_size": _pos(a.get("PumpSize")), "pump_type": _code("PumpType", learned["PumpType"]),
             "max_capacity_gpm": _pos(a.get("MaxCapacity")), "pump_capacity_gpm": _pos(a.get("PumpCapacity")), "static_level_ft": _pos(a.get("StaticLevel")),
             "casing_height_ft": _pos(a.get("CasingHeight")), "sdr_report_number": int(a["StateWellReport"]) if a.get("StateWellReport") else None,
             "plugging_report_number": int(a["PluggingReport"]) if a.get("PluggingReport") else None,
             "application_year": _year(a.get("ApplicationDate")), "drilling_start_year": _year(a.get("DrillingStartDate")),
             "completion_year": _year(a.get("CompletionDate")), "plugging_year": _year(a.get("PluggingDate"))}
        rows.append(r)
    meta = {"layer": spec["layer"], "companion_layers": spec["companions"], "publisher": spec["publisher"], "meaning": spec["meaning"],
            "service_count": expected, "rows_read": len(feats), "wells_carried": len(rows),
            "confidential_rows_counted_not_carried": confidential,
            "confidential_by_county_and_use": {c: {(u or "(not stated)"): n for (cc, u), n in sorted(confidential_by.items(), key=lambda kv: (-kv[1], str(kv[0][1])))
                                                   if cc == c} for c in sorted({cc for cc, _u in confidential_by}, key=str)},
            "codes_decoded_from": "the District's own companion layers: use and exempt words for every row from 'Wells by Exempt Status'; status, aquifer, county and pump-type words from the 141 rows of 'Monitor Wells', for every code that occurs on a monitor well; the county code checked against the alphabetical Texas county index",
            "code_words": {"use": {str(k): v for k, v in sorted(use_map.items())}, "exempt": {str(k): v for k, v in sorted(exempt_map.items())},
                           "status": {str(k): v for k, v in sorted(learned["WellStatus"].items())}, "aquifer": {str(k): v for k, v in sorted(learned["Aquifer"].items())},
                           "pump_type": {str(k): v for k, v in sorted(learned["PumpType"].items())}},
            "codes_left_undecoded": dict(undecoded.most_common()), "state_well_number_notes": dict(swn_notes),
            "data_last_edited": _edit(info), "document_title": ((_get(MP, {"f": "json"}).get("documentInfo") or {}).get("Title")),
            "dropped_fields": MP_DROP,
            "units": "not stated by the service; the field names imply feet (Depth, StaticLevel, PumpDepth, Elevation, CasingHeight), inches (CasingSize) and gallons per minute (MaxCapacity, PumpCapacity); PumpSize's unit is not implied and is kept as printed",
            "carries_no_volume": "no permitted-volume and no pumped-volume field; ProductionRate and ProductionRateEquipped are blank on every row"}
    return rows, meta


# ---------------------------------------------------------------- Prairielands (consultant subset)
def prairielands(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["layer"])
    rows, swn_notes = [], Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        swn, note = _swn(a.get("TwdbSwn"))
        if note:
            swn_notes[note] += 1
        test = (a.get("Construc") or "").strip()
        rows.append({"district": spec["district"], "kind": "registered well (consultant-published subset)",
                     "state_well_number": swn, "state_grid_cell": a.get("StateGri") or None,
                     "lat": keep_place(g["y"]) if g.get("y") is not None else _num(a.get("Latitude")),
                     "lon": keep_place(g["x"]) if g.get("x") is not None else _num(a.get("Longitud")),
                     "county": a.get("County") or None, "aquifer": (a.get("Aquifer") or None) if a.get("Aquifer") not in ("0", "Unknown") else None,
                     "use": a.get("WellUse") or None, "exempt": a.get("Exempt") or None, "status": a.get("WellStat") or None, "approval": a.get("Approval") or None,
                     "elevation_ft": _num(a.get("Elevatio")), "depth_ft": _pos(a.get("Depth")), "casing_size_in": _pos(a.get("CasingSi")),
                     "pump_depth_ft": _pos(a.get("PumpDept")), "pump_size": _pos(a.get("PumpSize")), "pump_type": (a.get("PumpType") or None) if a.get("PumpType") != "0" else None,
                     "max_capacity_gpm": _pos(a.get("MaxCapac")), "top_of_screen_ft": _pos(a.get("TopDepth")), "static_level_ft": _pos(a.get("StaticLe")),
                     "test_as_printed": test if test and test not in ("0", "No Test Data Specified") else None,
                     "sdr_report_number": int(a["StateWel"]) if _pos(a.get("StateWel")) else None,
                     "application_year": _year(a.get("Applicat")), "drilling_start_year": _year(a.get("Drilling")), "completion_year": _year(a.get("Completi")),
                     "plugging_year": _year(a.get("Plugging"))})
    meta = {"layer": spec["layer"], "item": spec["item"], "publisher": spec["publisher"], "meaning": spec["meaning"],
            "service_count": expected, "rows_read": len(feats), "wells_carried": len(rows),
            "selection": "not stated by the item; every row's Distance field is 0, 50 or 55, which reads as a buffer export around chosen points. The 105 are NOT the District's register and NOT a count of its wells",
            "spatial_reference_as_served": "NAD 1983 StatePlane Texas North Central (EPSG 2276, US feet), re-projected to WGS84 by the service on request",
            "data_last_edited": _edit(info), "dropped_fields": PR_DROP, "state_well_number_notes": dict(swn_notes),
            "units": "not stated by the service; the field names imply feet, inches and gallons per minute as for Middle Pecos; the test is kept as printed",
            "carries_no_volume": "no permitted-volume and no pumped-volume field"}
    return rows, meta


# ---------------------------------------------------------------- Kinney (monitoring network inventory)
def kinney(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["layer"])
    rows, swn_notes = [], Counter()
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        swn, note = _swn(a.get("Well_No"))
        if note:
            swn_notes[note] += 1
        kind = (a.get("Attribute") or "").strip() or None
        aq = (a.get("Aquifer__Edwards_") or "").strip()
        rows.append({"district": spec["district"], "kind": "rain gauge" if kind == "Rain Gauge" else "monitoring point",
                     "monitoring_type": kind, "state_well_number": swn,
                     "lat": keep_place(g["y"]) if g.get("y") is not None else _num(a.get("Lat__DD_")),
                     "lon": keep_place(g["x"]) if g.get("x") is not None else _num(a.get("Long__DD_")),
                     "county": "Kinney", "aquifer": aq if aq and aq != "TBD" else None, "aquifer_as_printed": a.get("Aquifer__Edwards_"),
                     "permitted": {1: True, 0: False}.get(a.get("Permitted")),
                     "casing_size_in": _pos(a.get("NominalCasingDia_in")), "depth_ft": _pos(a.get("Well_Depth_ft")),
                     "deployed_year": _year(a.get("Date_Deployed"))})
    meta = {"layer": spec["layer"], "item": spec["item"], "publisher": spec["publisher"], "meaning": spec["meaning"],
            "service_count": expected, "rows_read": len(feats), "points_carried": len(rows),
            "by_monitoring_type": dict(Counter(r["monitoring_type"] for r in rows).most_common()),
            "rain_gauges": sum(1 for r in rows if r["kind"] == "rain gauge"),
            "carries_no_reading": "the layer places the network; it carries no water level, no rainfall total and no volume",
            "data_last_edited": _edit(info), "dropped_fields": KC_DROP, "state_well_number_notes": dict(swn_notes),
            "units": "the field names state feet (Well_Depth_ft) and inches (NominalCasingDia_in)"}
    return rows, meta


# ---------------------------------------------------------------- the Halff GMS server: one vendor, many districts' registers
# gisservices.halff.com hosts a folder per district with a <District>_Wells map service whose "Wells for Search" layer
# carries the register's words (use, status, aquifer, county, exempt) beside its construction fields and the owner,
# address and parcel identity the row is filed under. A service is read ONLY where the district's own public
# dashboard page (<district>.halff.com/Map/Public) loads it, or where the district labelled the service or layer
# Public; the evidence is recorded per source. The identity fields are dropped at the row as everywhere else.
HALFF = "https://gisservices.halff.com/ags/rest/services"
GMS_FIELDS = {  # source field → store field; a field a layer lacks is simply absent
    "TwdbSwn": "state_well_number", "StateGridCell": "state_grid_cell", "Exempt": "exempt", "Monitoring": "monitoring", "WellType": "well_type",
    "WellStatus": "status", "Aquifer": "aquifer", "County": "county", "WellUse": "use", "Latitude": "lat", "Longitude": "lon", "Elevation": "elevation_ft",
    "Depth": "depth_ft", "CasingSize": "casing_size_in", "PumpDepth": "pump_depth_ft", "PumpSize": "pump_size", "PumpType": "pump_type",
    "MaxCapacity": "max_capacity_gpm", "PumpCapacity": "pump_capacity_gpm", "ProductionRate": "production_rate_gpm_as_filed",
    "StaticLevel": "static_level_ft", "CasingHeight": "casing_height_ft", "StateWellReport": "sdr_report_number", "PluggingReport": "plugging_report_number",
    "ApplicationDate": "application_year", "DrillingStartDate": "drilling_start_year", "CompletionDate": "completion_year", "PluggingDate": "plugging_year",
    "WellReport": "well_report_filed", "Meter": "meter_as_filed", "Approved": "approved_as_filed", "WellCategory": "well_category", "PermitType": "permit_type",
    "WaterLevelProgram": "water_level_program", "HasWaterLevels": "has_water_levels", "CoordinateSource": "coordinate_source",
    "WinterWaterLevelWellStatus": "winter_water_level_well", "CasingDepth": "casing_depth_ft",
    # Panola's own schema on its Public service
    "StateWellNumber": "state_well_number", "WellUseType": "use", "SourceAquifer": "aquifer", "Monitored": "monitoring", "ArtesianWell": "artesian_as_filed",
    "WellClass": "well_class", "ApprovalStatus": "approval", "TopDepth": "top_of_screen_ft",
    "DateEntered": "entered_year", "DiaGreaterThan30in": "diameter_over_30_in_as_filed", "PWSNumber": "pws_id"}
GMS_DROP = ["Id", "OBJECTID", "ESRI_OID", "DistrictId", "DistrictIdStr", "WellDistrictId", "WellId", "IdNotPK", "LegacyId", "WellName", "Address", "City", "State", "Zip",
            "ParcelId", "PropertyAreaAc", "DistanceNearestPropLine", "Owner", "OwnerId", "LandOwner", "LandOwnerId", "Operator", "OperatorId", "Driller", "DrillerId",
            "PumpInstaller", "PumpInstallerId", "Plugger", "PluggerId", "CompanyName", "LastName", "FirstName", "Comments", "Notes", "ConstructionNotes", "MeterId",
            "ApplicationType", "ElevationSource", "XCoord", "YCoord", "Position", "Shape", "SHAPE", "SecondaryUses", "PermitId", "GeoFiftyFeet", "GeoQuarterMile", "LastUpdate",
            "WellID", "LegacyWellID", "RegistrationID", "GlobalID", "OwnerID", "PropertyOwnerID", "AggregateID", "ParcelID", "WellAddress", "GeneralNotes", "Northing", "Easting",
            "MeasurePoint", "WinterWaterLevelWellStatusId", "WellStatusId", "WellUseId", "AquiferId", "CountyId", "PermitID", "DisplayId", "Note",
            "Comment", "Registrant", "RegistrantId", "ProductionRateEquipped", "Confidential"]


def _condense_notes(notes: Counter, keep: int = 12) -> dict:
    """The state-well-number notes as a dict; where a layer prints hundreds of distinct non-state values (Gonzales prints
    its own well ids in TwdbSwn), the most common are kept and the rest counted under one key."""
    if len(notes) <= keep:
        return dict(notes)
    top = notes.most_common(keep)
    rest = sum(n for k, n in notes.items() if k not in dict(top))
    out = dict(top)
    out[f"…and {len(notes) - keep} other non-state values printed, {rest} rows in all"] = rest
    return out


def halff_gms(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["layer"])
    names = [f["name"] for f in info.get("fields") or []]
    conf_field = "Confidential" if "Confidential" in names else None
    rows, confidential, swn_notes, unmapped = [], 0, Counter(), sorted(n for n in names if n not in GMS_FIELDS and n not in GMS_DROP)
    by_position = 0
    # Words a sibling layer of the same service carries for the same wells (Middle Trinity's "Wells by Permit Type" layer
    # carries PermitType where its "Searching Wells" layer does not): joined by the service's own Id before the Id is dropped.
    words_by_id: dict = {}
    if spec.get("words_by_id"):
        sib, _, _ = _rows(spec["words_by_id"]["url"], geometry=False)
        wanted = spec["words_by_id"]["fields"]
        words_by_id = {f["attributes"].get("Id"): {k: f["attributes"].get(k) for k in wanted} for f in sib}
        names = names + [k for k in wanted if k not in names]
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        if words_by_id:
            a = dict(a, **(words_by_id.get(a.get("Id")) or {}))
        if conf_field and a.get(conf_field) in (1, "1", "Yes", "YES", True):
            confidential += 1
            continue
        r: dict = {"district": spec["district"], "kind": "registered well"}
        for src, dst in GMS_FIELDS.items():
            if src not in names:
                continue
            v = a.get(src)
            if dst == "state_well_number":
                r[dst], note = _swn(v)
                if note:
                    swn_notes[note] += 1
            elif dst.endswith("_year"):
                r[dst] = _year(v)
            elif dst in ("lat", "lon", "elevation_ft"):
                r[dst] = _num(v)
            elif dst in ("depth_ft", "casing_size_in", "pump_depth_ft", "pump_size", "max_capacity_gpm", "pump_capacity_gpm", "production_rate_gpm_as_filed",
                         "static_level_ft", "casing_height_ft", "casing_depth_ft", "top_of_screen_ft"):
                r[dst] = _pos(v)
            elif dst in ("sdr_report_number", "plugging_report_number"):
                r[dst] = int(v) if v is not None and _pos(v) else None
            elif dst == "has_water_levels":
                r[dst] = bool(v) if v is not None else None
            else:
                t = str(v).strip() if v not in (None, "") else None
                r[dst] = t if t and t not in ("0", "None", "Not Set") else None
        if g.get("y") is not None:
            r["lat"], r["lon"] = keep_place(g["y"]), keep_place(g["x"])
        if r.get("monitoring") in ("Yes", "No"):
            r["monitoring"] = r["monitoring"] == "Yes"
        elif r.get("monitoring") not in (True, False):
            r["monitoring"] = None
        # A register row with no county filed is placed in one by its position (the Census county polygons), and says so.
        if not r.get("county") and r.get("lat") is not None and r.get("lon") is not None:
            c = _county_of(r["lon"], r["lat"])
            if c:
                r["county"], r["county_by_position"] = c, True
                by_position += 1
        rows.append(r)
    meta = {"layer": spec["layer"], "publisher": "the District's dashboard vendor (Halff) on the District's behalf", "meaning": spec.get("meaning") or "the District's well register",
            "county_filled_by_position": by_position,
            "public_evidence": spec["evidence"], "service_count": expected, "rows_read": len(feats), "wells_carried": len(rows),
            "confidential_rows_counted_not_carried": confidential if conf_field else "the layer carries no Confidential field",
            "data_last_edited": _edit(info), "document_title": spec.get("doc"), "dropped_fields": [n for n in names if n in GMS_DROP],
            "fields_not_mapped": unmapped, "state_well_number_notes": _condense_notes(swn_notes),
            "units": "not stated by the service; the field names imply feet (Depth, StaticLevel, PumpDepth, Elevation, CasingHeight), inches (CasingSize) and gallons per minute "
                     "(MaxCapacity, PumpCapacity, ProductionRate); PumpSize's unit is not implied and is kept as printed",
            "carries_no_volume": "no permitted-volume and no pumped-volume field; a ProductionRate is a rate filed with the well, not a metered volume"}
    return rows, meta


def halff_gms_coded(spec: dict) -> tuple[list[dict], dict]:
    """A GMS service whose full layer carries codes (WellUseId, WellStatusId,
    AquiferId, CountyId, WellTypeId, Exempt 1/2/3) and no domain, with the
    words on companion layers keyed by the same Id — the Middle Pecos shape,
    generalised: spec["companions"] maps a code field to the companion layer
    that carries its word field, the word map is learned by joining on Id and
    refused if a code names two words, a code no companion row carries stays
    a code, and the county code is the alphabetical Texas county index,
    checked against the companion's county words where it has any."""
    feats, info, expected = _rows(spec["layer"])
    by_id = {f["attributes"]["Id"]: f["attributes"] for f in feats}
    learned: dict[str, dict] = {}
    for code_field, (url, word_field) in spec["companions"].items():
        rows_, _, _ = _rows(url, geometry=False)
        m: dict = {}
        for f in rows_:
            a = f["attributes"]
            c = by_id.get(a.get("Id"))
            if not c or c.get(code_field) is None or a.get(word_field) in (None, ""):
                continue
            if m.get(c[code_field], a[word_field]) != a[word_field]:
                raise SystemExit(f"{spec['district']}: {code_field} code {c[code_field]} names two words ({m[c[code_field]]!r}, {a[word_field]!r})")
            m[c[code_field]] = a[word_field]
        learned[code_field] = m
    counties = _county_index()
    for code, word in learned.get("CountyId", {}).items():
        if counties.get(code) != word:
            raise SystemExit(f"{spec['district']}: county code {code} is {word} on the companion and {counties.get(code)} by index")
    names = [f["name"] for f in info.get("fields") or []]
    conf_field = "Confidential" if "Confidential" in names else None
    rows, confidential, swn_notes, undecoded, by_position = [], 0, Counter(), Counter(), 0

    def _code(a: dict, field: str, m: dict):
        code = a.get(field)
        if code is None:
            return None
        if code in m:
            return m[code]
        undecoded[f"{field} code {code}"] += 1
        return f"code {code} (undecoded by any public layer)"

    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        if conf_field and a.get(conf_field) in (1, "1", "Yes", True):
            confidential += 1
            continue
        swn, note = _swn(a.get("TwdbSwn"))
        if note:
            swn_notes[note] += 1
        r: dict = {"district": spec["district"], "kind": "registered well", "state_well_number": swn, "state_grid_cell": a.get("StateGridCell") or None,
                   "lat": keep_place(g["y"]) if g.get("y") is not None else _num(a.get("Latitude")), "lon": keep_place(g["x"]) if g.get("x") is not None else _num(a.get("Longitude")),
                   "county": counties.get(a["CountyId"]) if a.get("CountyId") is not None else None,
                   "aquifer": _code(a, "AquiferId", learned.get("AquiferId", {})), "use": _code(a, "WellUseId", learned.get("WellUseId", {})),
                   "exempt": _code(a, "Exempt", learned.get("Exempt", {})), "status": _code(a, "WellStatusId", learned.get("WellStatusId", {})),
                   "well_type": _code(a, "WellTypeId", learned.get("WellTypeId", {})), "pump_type": _code(a, "PumpTypeId", learned.get("PumpTypeId", {})),
                   "monitoring": {1: True, 2: False}.get(a.get("Monitoring")),
                   "elevation_ft": _num(a.get("Elevation")), "depth_ft": _pos(a.get("Depth")), "casing_size_in": _pos(a.get("CasingSize")), "pump_depth_ft": _pos(a.get("PumpDepth")),
                   "pump_size": _pos(a.get("PumpSize")), "max_capacity_gpm": _pos(a.get("MaxCapacity")), "pump_capacity_gpm": _pos(a.get("PumpCapacity")),
                   "production_rate_gpm_as_filed": _pos(a.get("ProductionRate")), "static_level_ft": _pos(a.get("StaticLevel")), "casing_height_ft": _pos(a.get("CasingHeight")),
                   "sdr_report_number": int(a["StateWellReport"]) if _pos(a.get("StateWellReport")) else None, "plugging_report_number": int(a["PluggingReport"]) if _pos(a.get("PluggingReport")) else None,
                   "application_year": _year(a.get("ApplicationDate")), "drilling_start_year": _year(a.get("DrillingStartDate")), "completion_year": _year(a.get("CompletionDate")),
                   "plugging_year": _year(a.get("PluggingDate"))}
        if not r["county"] and r["lat"] is not None and r["lon"] is not None:
            c = _county_of(r["lon"], r["lat"])
            if c:
                r["county"], r["county_by_position"] = c, True
                by_position += 1
        rows.append(r)
    meta = {"layer": spec["layer"], "companion_layers": {k: v[0] for k, v in spec["companions"].items()}, "publisher": "the District's dashboard vendor (Halff) on the District's behalf",
            "meaning": spec.get("meaning") or "the District's well register", "public_evidence": spec["evidence"], "service_count": expected, "rows_read": len(feats), "wells_carried": len(rows),
            "confidential_rows_counted_not_carried": confidential if conf_field else "the layer carries no Confidential field", "county_filled_by_position": by_position,
            "codes_decoded_from": "the service's own companion layers, joined by Id; the county code is the alphabetical Texas county index, checked against the companion's county words where it carries any",
            "code_words": {k: {str(c): w for c, w in sorted(m.items())} for k, m in learned.items()}, "codes_left_undecoded": dict(undecoded.most_common()),
            "state_well_number_notes": dict(swn_notes), "data_last_edited": _edit(info), "dropped_fields": MP_DROP,
            "units": "not stated by the service; the field names imply feet, inches and gallons per minute as for Middle Pecos",
            "carries_no_volume": "no permitted-volume and no pumped-volume field"}
    return rows, meta


HPWD_FIELDS = {"StateWellNumber": "state_well_number", "County": "county", "Aquifer": "aquifer", "PermitType": "permit_type", "PermitStatus": "status",
               "WaterUse": "use", "GPSUnit": "coordinate_source", "HasDocument": "document_on_file_as_filed", "BaseDepth": "base_of_aquifer_depth_ft",
               "TotalDepth": "depth_ft", "BaseElevation": "base_of_aquifer_elevation_ft", "SpecificCapacityDataType": "specific_capacity_data_as_filed",
               "WellLogUseableType": "well_log_usable_as_filed", "Latitude": "lat", "Longitude": "lon"}
HPWD_DROP = ["WellID", "DistrictNumber", "PermitNumber", "Shape"]


def hpwd_register(spec: dict) -> tuple[list[dict], dict]:
    """High Plains UWCD's register from its own ArcGIS server: the two well layers its public map loads
    ("Permitted/Registered" and "All Others"), each checked against its own count; the District's well id,
    district number and permit number dropped at the row; the layer a row came from kept as a word."""
    rows, swn_notes, per_layer, unmapped = [], Counter(), {}, set()
    for label, url in spec["layers"].items():
        feats, info, expected = _rows(url, geometry=False)
        names = [f["name"] for f in info.get("fields") or []]
        unmapped.update(n for n in names if n not in HPWD_FIELDS and n not in HPWD_DROP)
        for f in feats:
            a = f["attributes"]
            r: dict = {"district": spec["district"], "kind": "registered well", "register_layer": label}
            for src, dst in HPWD_FIELDS.items():
                v = a.get(src)
                if dst == "state_well_number":
                    r[dst], note = _swn(v)
                    if note:
                        swn_notes[note] += 1
                elif dst in ("lat", "lon"):
                    nv = _num(v)
                    r[dst] = keep_place(nv)
                elif dst.endswith("_ft"):
                    r[dst] = _pos(v)
                else:
                    t = str(v).strip() if v not in (None, "") else None
                    r[dst] = t if t and t not in ("0", "None", "Not Set") else None
            if not r.get("county") and r.get("lat") is not None and r.get("lon") is not None:
                c = _county_of(r["lon"], r["lat"])
                if c:
                    r["county"], r["county_by_position"] = c, True
            rows.append(r)
        per_layer[label] = {"layer": url, "service_count": expected, "rows_read": len(feats), "data_last_edited": _edit(info)}
    meta = {"layer": "; ".join(v["layer"] for v in per_layer.values()), "layers": per_layer, "publisher": "the District itself, from its own ArcGIS server (gis.hpwd.org)",
            "meaning": spec.get("meaning"), "public_evidence": spec["evidence"],
            "service_count": sum(v["service_count"] for v in per_layer.values()), "rows_read": sum(v["rows_read"] for v in per_layer.values()),
            "wells_carried": len(rows), "confidential_rows_counted_not_carried": "the layers carry no Confidential field",
            "county_filled_by_position": sum(1 for r in rows if r.get("county_by_position")),
            "dropped_fields": HPWD_DROP, "fields_not_mapped": sorted(unmapped), "state_well_number_notes": dict(swn_notes),
            "units": "not stated by the service; the field names imply feet (TotalDepth, BaseDepth, BaseElevation)",
            "carries_no_volume": "no permitted-volume, pumped-volume or rate field; a permit type and status say a well is permitted, never how much it may pump",
            "register_layers": "the District's public map draws two layers, 'Permitted/Registered' and 'All Others'; the layer names are the District's own and their meaning beyond the names is not stated — a row keeps the layer it came from",
            "retrieved": _dt.date.today().isoformat()}
    return rows, meta


def agol_register(spec: dict) -> tuple[list[dict], dict]:
    """A district's own ArcGIS Online layer read through a field map the spec supplies (Hickory UWCD's PUBLIC well
    layer; Barton Springs/EACD's monitoring sites): every row checked against the layer's count, identity fields
    dropped by name, a field the map does not name listed as unmapped, county filled by position where blank."""
    feats, info, expected = _rows(spec["layer"], geometry=False)
    names = [f["name"] for f in info.get("fields") or []]
    fmap, drop = spec["fields"], spec["drop"]
    bounds = spec.get("bounds") or {}
    rows, swn_notes, by_position, out_of_range = [], Counter(), 0, Counter()
    for f in feats:
        a = f["attributes"]
        r: dict = {"district": spec["district"], "kind": spec.get("kind") or "registered well"}
        for src, dst in fmap.items():
            if src not in names:
                continue
            v = a.get(src)
            if dst == "state_well_number":
                r[dst], note = _swn(v)
                if note:
                    swn_notes[note] += 1
            elif dst in ("lat", "lon"):
                nv = _num(v)
                r[dst] = keep_place(nv)
            elif dst.endswith("_year"):
                r[dst] = _year(v) if isinstance(v, (int, float)) else (int(str(v)[:4]) if v and str(v)[:4].isdigit() and 1800 < int(str(v)[:4]) <= 2100 else None)
            elif dst.endswith(("_ft", "_in", "_gpm", "_gpm_as_filed")):
                r[dst] = _pos(v)
                if dst in bounds and r[dst] is not None and not (bounds[dst][0] <= r[dst] <= bounds[dst][1]):
                    out_of_range[dst] += 1
                    r[dst] = None
            elif dst == "sdr_report_number":
                r[dst] = int(v) if v is not None and _pos(v) else None
            else:
                t = str(v).strip() if v not in (None, "") else None
                if t and dst == "county":
                    t = t.title()
                r[dst] = t if t and t not in ("0", "None", "Not Set", "UNKNOWN", "Unknown", "False", "True", "N/A") else None
        if not r.get("county") and r.get("lat") is not None and r.get("lon") is not None:
            c = _county_of(r["lon"], r["lat"])
            if c:
                r["county"], r["county_by_position"] = c, True
                by_position += 1
        rows.append(r)
    meta = {"layer": spec["layer"], "publisher": spec["publisher"], "meaning": spec["meaning"], "public_evidence": spec["evidence"],
            "service_count": expected, "rows_read": len(feats), "wells_carried": len(rows), "confidential_rows_counted_not_carried": "the layer carries no Confidential field",
            "county_filled_by_position": by_position, "values_outside_the_stated_range_not_carried": dict(out_of_range), "bounds": {k: list(v) for k, v in bounds.items()},
            "data_last_edited": _edit(info), "dropped_fields": [n for n in names if n in drop],
            "fields_not_mapped": sorted(n for n in names if n not in fmap and n not in drop), "state_well_number_notes": dict(swn_notes),
            "field_notes": spec.get("field_notes"), "units": spec.get("units", "not stated by the service; the field names imply feet, inches and gallons per minute where they say so"),
            "carries_no_volume": spec.get("carries_no_volume", "no permitted-volume or pumped-volume field; a yield is a rate filed with the well, not a metered volume"),
            "retrieved": _dt.date.today().isoformat()}
    return rows, meta


def shapefile_register(spec: dict) -> tuple[list[dict], dict]:
    """A district's own public well FILE — a zipped shapefile the district's own application links (Barton
    Springs/EACD's daily 'active wells' export) — read through a field map the spec supplies: every row counted
    against the file's own feature count, identity fields dropped by name, county filled by position where blank."""
    import io
    import zipfile
    from pyogrio import read_info
    from pyogrio.raw import read as _shp_read
    last = None
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(spec["file"], headers={"User-Agent": UA}), timeout=300) as resp:
                blob, modified = resp.read(), resp.headers.get("Last-Modified")
            break
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    else:
        raise SystemExit(f"{spec['file']}: {last}")
    tmp = os.path.join(ROOT, "data", "water", ".shapefile_register.zip")
    with open(tmp, "wb") as fh:
        fh.write(blob)
    try:
        names_in_zip = zipfile.ZipFile(io.BytesIO(blob)).namelist()
        shp = [n for n in names_in_zip if n.lower().endswith(".shp")]
        if len(shp) != 1:
            raise SystemExit(f"{spec['file']}: {len(shp)} shapefiles in the zip — refused")
        path = f"/vsizip/{tmp}/{shp[0]}"
        expected = int(read_info(path)["features"])
        meta_s, _idx, geom, fields = _shp_read(path, read_geometry=True)
    finally:
        os.remove(tmp)
    names = list(meta_s["fields"])
    cols = {n: list(v) for n, v in zip(names, fields)}
    fmap, drop = spec["fields"], spec["drop"]
    rows, by_position = [], 0
    for i in range(expected):
        r: dict = {"district": spec["district"], "kind": spec.get("kind") or "registered well"}
        for src, dst in fmap.items():
            if src not in cols:
                continue
            v = cols[src][i]
            if v is not None and not isinstance(v, str) and hasattr(v, "item"):
                v = v.item()
            if dst in ("lat", "lon"):
                nv = _num(v)
                r[dst] = keep_place(nv)
            elif dst.endswith("_year"):
                t = str(v) if v not in (None, "") else ""
                r[dst] = int(t[:4]) if t[:4].isdigit() and 1800 < int(t[:4]) <= 2100 else None
            elif dst.endswith(("_ft", "_in", "_gpm")):
                r[dst] = _pos(v)
            else:
                t = str(v).strip() if v not in (None, "") else None
                if t and dst == "county":
                    t = t.title()
                r[dst] = t if t and t not in ("0", "None", "Not Set", "UNKNOWN", "Unknown", "NaT", "N/A", "Not Specified") else None
        if not r.get("county") and r.get("lat") is not None and r.get("lon") is not None:
            c = _county_of(r["lon"], r["lat"])
            if c:
                r["county"], r["county_by_position"] = c, True
                by_position += 1
        rows.append(r)
    if len(rows) != expected:
        raise SystemExit(f"{spec['file']}: the file counts {expected} features, {len(rows)} rows read — refused")
    meta = {"layer": spec["file"], "publisher": spec["publisher"], "meaning": spec["meaning"], "public_evidence": spec["evidence"],
            "service_count": expected, "rows_read": expected, "wells_carried": len(rows), "confidential_rows_counted_not_carried": "the file carries no Confidential field",
            "county_filled_by_position": by_position, "data_last_edited": (modified or "").strip() or None, "file_last_modified_header": modified,
            "dropped_fields": [n for n in names if n in drop], "fields_not_mapped": sorted(n for n in names if n not in fmap and n not in drop),
            "field_notes": spec.get("field_notes"), "units": spec.get("units", "the field names imply feet and inches where they say so; the file states no unit"),
            "carries_no_volume": spec.get("carries_no_volume", "no permitted-volume or pumped-volume field; the file says which wells hold a permit, never how much"),
            "retrieved": _dt.date.today().isoformat()}
    return rows, meta


READERS = {"mpgcd": mpgcd, "prairielands": prairielands, "kinney": kinney, "high_plains": hpwd_register, "hickory": agol_register, "bseacd": agol_register,
           "bseacd_permits": shapefile_register}


def rollups(rows: list[dict]) -> list[dict]:
    groups: dict[tuple, dict] = {}
    for r in rows:
        if r["kind"] == "rain gauge":
            continue
        family = "monitoring" if r["kind"] == "monitoring point" else "register"  # a district's monitoring network is rolled up apart from its register
        for scope, key in (("county", r.get("county")), ("aquifer", r.get("aquifer"))):
            if not key:
                continue
            g = groups.setdefault((r["district"], family, scope, key), {"district": r["district"], "kind": family, "scope": scope, "name": key, "wells": 0,
                                                                "by_use": Counter(), "by_status": Counter(), "by_exempt": Counter(),
                                                                "depths": [], "static_levels": []})
            g["wells"] += 1
            g["by_use"][r.get("use") or r.get("monitoring_type") or "(not stated)"] += 1
            g["by_status"][r.get("status") or "(not stated)"] += 1
            g["by_exempt"][r.get("exempt") or "(not stated)"] += 1
            if r.get("depth_ft"):
                g["depths"].append(r["depth_ft"])
            if r.get("static_level_ft"):
                g["static_levels"].append(r["static_level_ft"])
    out = []
    for g in groups.values():
        out.append({"district": g["district"], "kind": g["kind"], "scope": g["scope"], "name": g["name"], "wells": g["wells"],
                    "by_use": dict(g["by_use"].most_common()), "by_status": dict(g["by_status"].most_common()), "by_exempt": dict(g["by_exempt"].most_common()),
                    "wells_with_depth": len(g["depths"]), "median_depth_ft": round(median(g["depths"]), 1) if g["depths"] else None,
                    "wells_with_static_level": len(g["static_levels"]), "median_static_level_ft": round(median(g["static_levels"]), 1) if g["static_levels"] else None})
    out.sort(key=lambda g: (g["district"], g["kind"], g["scope"], g["name"]))
    return out


def confidential_into(roll: list[dict], sources: dict) -> None:
    """Add each source's Confidential rows, counted by county and the District's use word, to that district's county
    roll-up as confidential_by_use (counts only; the rows themselves are never carried). A county whose only rows are
    Confidential gets a roll-up of its own with no carried wells."""
    for m in sources.values():
        by = m.get("confidential_by_county_and_use") or {}
        for county, uses in by.items():
            if county in (None, "None", "(no county)"):
                continue
            g = next((r for r in roll if r["district"] == m.get("district") and r["kind"] == "register" and r["scope"] == "county"
                      and r["name"] == county), None)
            if g is None:
                g = {"district": m.get("district"), "kind": "register", "scope": "county", "name": county, "wells": 0, "by_use": {},
                     "by_status": {}, "by_exempt": {}, "wells_with_depth": 0, "median_depth_ft": None, "wells_with_static_level": 0,
                     "median_static_level_ft": None}
                roll.append(g)
            g["confidential_by_use"] = {str(u if u is not None else "(not stated)"): int(n) for u, n in uses.items()}
    roll.sort(key=lambda g: (g["district"], g["kind"], g["scope"], g["name"]))


def load_store(path: str) -> dict:
    """The store as written (gzip where the name ends .gz, plain JSON otherwise)."""
    opener = (lambda: gzip.open(path, "rt", encoding="utf-8")) if path.endswith(".gz") else (lambda: open(path, encoding="utf-8"))
    with opener() as fh:
        return json.load(fh) or {}


def write_store(doc: dict, out: str) -> None:
    """Atomic: compact JSON, null-valued keys left off each row, gzip where the name ends .gz."""
    slim = dict(doc)
    slim["wells"] = [{k: v for k, v in r.items() if v is not None} for r in doc.get("wells") or []]
    tmp = out + ".tmp"
    opener = (lambda: gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9)) if out.endswith(".gz") else (lambda: open(tmp, "w", encoding="utf-8"))
    with opener() as fh:
        json.dump(slim, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out)


def build(only: str | None = None) -> dict:
    held_rows, held_sources = [], {}
    if only and os.path.exists(OUT):
        # A refresh of one district keeps the others' rows and source records as they are.
        prev = load_store(OUT)
        emitted = set(SOURCES[only].get("kinds") or [SOURCES[only].get("kind") or "registered well"])
        held_rows = [r for r in prev.get("wells") or [] if r["district"] != SOURCES[only]["district"] or r["kind"] not in emitted]
        held_sources = {k: v for k, v in (prev.get("meta") or {}).get("sources", {}).items() if k != only}
    rows, sources = list(held_rows), dict(held_sources)
    for key, spec in SOURCES.items():
        if only and key != only:
            continue
        got, m = (halff_gms_coded if spec.get("gms") == "coded" else halff_gms if spec.get("gms") else READERS[key])(spec)
        rows.extend(got)
        m["district"] = spec["district"]
        m["retrieved"] = _dt.date.today().isoformat()
        sources[key] = m
        print(f"{spec['district']}: {len(got):,} rows carried of {m['service_count']:,} served (edited {m.get('data_last_edited')})", flush=True)
    rows.sort(key=lambda r: (r["district"], r.get("county") or "", r.get("state_well_number") or "", r.get("lat") or 0, r.get("lon") or 0))
    roll = rollups(rows)
    confidential_into(roll, sources)
    # The store is as fresh as its oldest district: a refresh of one does not re-date the others.
    oldest = min((v.get("retrieved") for v in sources.values() if v.get("retrieved")), default=_dt.date.today().isoformat())
    doc = {"meta": {"version": "district-well-registers-1", "built": _dt.date.today().isoformat(), "retrieved": oldest,
                    "districts": sorted({r["district"] for r in rows}), "wells": sum(1 for r in rows if r["kind"] != "rain gauge"),
                    "rain_gauges": sum(1 for r in rows if r["kind"] == "rain gauge"), "rows": len(rows), "rollups": len(roll),
                    "kinds": dict(Counter(r["kind"] for r in rows).most_common()),
                    "sources": sources, "not_read": NOT_READ,
                    "is_not": "a register says WHICH wells and WHAT FOR: it carries no permitted volume and no pumping; a static level on a register row is a figure filed at completion or copied from a report, not a measurement dated here; a count of registered wells is not an allocation, a capacity or a yield; a consultant-published subset is not the District's register; a monitoring point is not a permit and carries no reading; nothing here is water under any parcel",
                    "retention": "the District's own well ids, well names, owner, land-owner, operator, driller, installer and plugger identities, addresses, parcel ids, property areas, comment and construction-note fields are dropped at the row; Middle Pecos rows the District flags Confidential are counted by county and use and not carried; TWDB state well numbers and SDR report numbers are public keys and are kept",
                    "access": "public ArcGIS services read without login; every layer's rows checked against its own count and a short read refused; a refresh of one district keeps the others, and the store is dated by its oldest district's read"},
           "wells": rows, "rollups": roll}
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(SOURCES))
    ap.add_argument("--out", default=OUT, help="write elsewhere (a trial of one source into scratch)")
    a = ap.parse_args(argv)
    doc = build(a.only)
    out = a.out
    write_store(doc, out)
    m = doc["meta"]
    print(f"wrote {out}: {m['wells']:,} wells and {m['rain_gauges']} rain gauges across {len(m['districts'])} districts, {m['rollups']} roll-ups")
    return 0


if __name__ == "__main__":
    sys.exit(main())
