# Water data coverage by county

Generated 2026-09-17 by `platform/bulk/build_water_county_coverage.py` from the stores under `data/water/` (and the GWDB parquet). Counts are records held per county — by the store's county field, the county polygon a point falls in (Census TIGER boundaries), or the county keys a planning record names. A zero is an absence of records, never a finding about water. Statewide stores that cover every county by construction are listed, not counted.

## Datasets

| dataset | store | county by | counties with a record | records |
|---|---|---|---|---|
| GWDB observation wells | `gwdb/wells.parquet` | county field | 254 of 254 | 143,246 |
| GWDB wells with chemistry | `gwdb/wells.parquet` | county field | 254 of 254 | 58,650 |
| GWDB wells with a construction record | `gwdb_construction.json` | county field | 254 of 254 | 45,365 |
| GWDB wells with a driller's log | `gwdb_lithology.json` | county field | 244 of 254 | 7,159 |
| GWDB wells with a recorded well test | `gwdb_welltest.json` | county field | 231 of 254 | 7,291 |
| driller-report wells with a level, test or strata record | `sdr_tech.json` | county field | 254 of 254 | 680,653 |
| entities the water use survey records pumping groundwater here | `entity_pumpage.json` | county field | 250 of 254 | 6,717 |
| USGS-measured groundwater sites | `usgs_gwlevels.json` | county field | 144 of 254 | 7,647 |
| Water Quality Portal stations with results | `wqp_stations.json` | county field | 253 of 254 | 22,256 |
| portal stations with a screened measurement | `wqp_results.json via wqp_stations` | county field | 250 of 254 | 18,915 |
| gauges and springs with flow statistics | `flow_stats.json` | point | 179 of 254 | 561 |
| GNSS monuments with a measured subsidence rate | `subsidence.json` | point | 25 of 254 | 184 |
| BRACS salinity records | `bracs.json` | county field, else point | 181 of 254 | 8,269 |
| PWS source wells and intakes | `pws_sources.json` | point | 252 of 254 | 19,119 |
| systems reporting restrictions | `pws_restrictions.json` | county field | 57 of 254 | 168 |
| systems with a water loss audit | `water_loss.json` | county field (latest audit) | 245 of 254 | 2,706 |
| systems with a capture zone | `overlays/capture_zones.geojson` | zone bbox centre | 240 of 254 | 5,728 |
| TCEQ outfalls | `outfalls.json` | county field | 215 of 254 | 4,626 |
| outfalls with FY reported flow | `dmr_flows.json via outfalls` | county field | 203 of 254 | 3,165 |
| outfalls with a design flow | `npdes_permits.json via outfalls` | county field | 212 of 254 | 3,783 |
| USGS stream gauges | `gauges.json` | point | 194 of 254 | 799 |
| NWS flood-stage gauges | `flood_stages.json` | county field | 195 of 254 | 721 |
| USGS springs | `springs.json` | county code | 192 of 254 | 2,149 |
| TCEQ SWQM stations | `swqm_stations.json` | county field | 227 of 254 | 10,291 |
| monitored reservoirs | `reservoirs.json` | point | 84 of 254 | 119 |
| groundwater contamination cases | `gw_contamination.json` | county field | 229 of 254 | 4,719 |
| RRC disposal wells | `disposal_wells.json` | point | 207 of 254 | 48,789 |
| adopted DFC records naming the county | `dfc_2021.json` | county keys | 125 of 254 | 241 |
| TERS county rows | `ters.json` | county key | 251 of 254 | 731 |
| TCEQ water districts recorded in the county | `water_districts.json` | the county TCEQ recorded on the district | 179 of 254 | 2,765 |
| of those, TCEQ status A | `water_districts.json` | the county TCEQ recorded on the district | 162 of 254 | 1,990 |
| §319 watershed protection plans over the county | `watershed_plans.json` | measured overlap of the plan's own polygon with the county boundary | 104 of 254 | 175 |
| of those, EPA-accepted | `watershed_plans.json` | measured overlap of the plan's own polygon with the county boundary | 98 of 254 | 149 |
| systems with a TWDB water-use/loss/conservation reporting requirement | `water_conservation.json` | the county TWDB recorded on the system | 254 of 254 | 4,179 |
| of those, with a total GPCD reported in a WCP annual report | `water_conservation.json` | the county TWDB recorded on the system | 185 of 254 | 661 |

Statewide by construction: State water plan 2022 and 2027 (county tables); Water use survey estimates by county and category (2000 onward); Groundwater pumpage estimates by county, aquifer and category (1980 onward); Water use by source — groundwater, surface water and reuse (2000 onward); Drought Monitor (county shares, weekly); NOAA Atlas 14 design storms (grid); CCN release screening (county rules); Rainfall normals, evaporation quads, planning areas (overlays).

Not counted: water rights (no location in the store; joined by basin and watermaster area at render time), impaired segments (basin-scoped geometry), capture-zone and service-area polygons beyond the system count above.

## Reading the gaps

The counties with the fewest datasets are largely High Plains and Trans-Pecos counties with no gauged perennial stream, no monitored reservoir and few permitted dischargers: an absence of records that mostly reflects an absence of the thing recorded, not a gap in acquisition. The DFC column counts only statements that name the county; district-scoped and GMA-wide statements reach every county in the district or area at render time through `dfc.for_parcel`, so a dash there is not an absent DFC. Restrictions are a self-reported list. The acquisition queue in `water-coverage.md` is what remains to pull; this page is where a pull would land.

## Counties with the fewest datasets

| county | datasets with a record (of 35) | missing |
|---|---|---|
| Castro | 16 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Yoakum | 16 | GWDB wells with a recorded well test, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Bailey | 17 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Cochran | 17 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Floyd | 17 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Glasscock | 17 | USGS-measured groundwater sites, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, systems with a water loss audit, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Parmer | 17 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Brooks | 18 | USGS-measured groundwater sites, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, systems with a water loss audit, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, USGS springs, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Lamb | 18 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted |
| Swisher | 18 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, outfalls with FY reported flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Upton | 18 | USGS-measured groundwater sites, Water Quality Portal stations with results, portal stations with a screened measurement, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Dallam | 19 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted |
| Hockley | 19 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted |
| King | 19 | GWDB wells with a driller's log, GWDB wells with a recorded well test, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, systems with a water loss audit, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, monitored reservoirs, groundwater contamination cases, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Lynn | 19 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted |
| Sherman | 19 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, groundwater contamination cases, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Terry | 19 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted |
| Carson | 20 | gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, outfalls with FY reported flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Crane | 20 | USGS-measured groundwater sites, portal stations with a screened measurement, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, monitored reservoirs, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Dickens | 20 | USGS-measured groundwater sites, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, groundwater contamination cases, adopted DFC records naming the county, §319 watershed protection plans over the county, of those, EPA-accepted |
| Kenedy | 20 | USGS-measured groundwater sites, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, systems with a water loss audit, outfalls with FY reported flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, adopted DFC records naming the county, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Kent | 20 | USGS-measured groundwater sites, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, systems with a water loss audit, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, adopted DFC records naming the county, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Shackelford | 20 | GWDB wells with a driller's log, GWDB wells with a recorded well test, entities the water use survey records pumping groundwater here, USGS-measured groundwater sites, GNSS monuments with a measured subsidence rate, BRACS salinity records, systems reporting restrictions, systems with a capture zone, monitored reservoirs, adopted DFC records naming the county, TERS county rows, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted |
| Throckmorton | 20 | GWDB wells with a driller's log, GWDB wells with a recorded well test, USGS-measured groundwater sites, GNSS monuments with a measured subsidence rate, BRACS salinity records, PWS source wells and intakes, systems reporting restrictions, systems with a water loss audit, systems with a capture zone, NWS flood-stage gauges, monitored reservoirs, adopted DFC records naming the county, §319 watershed protection plans over the county, of those, EPA-accepted, of those, with a total GPCD reported in a WCP annual report |
| Winkler | 20 | portal stations with a screened measurement, gauges and springs with flow statistics, GNSS monuments with a measured subsidence rate, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, TCEQ water districts recorded in the county, of those, TCEQ status A, §319 watershed protection plans over the county, of those, EPA-accepted |

## Matrix (254 counties)

| county | GWDB observation wells | GWDB wells with chemistry | GWDB wells with a construction record | GWDB wells with a driller's log | GWDB wells with a recorded well test | driller-report wells with a level, test or strata record | entities the water use survey records pumping groundwater here | USGS-measured groundwater sites | Water Quality Portal stations with results | portal stations with a screened measurement | gauges and springs with flow statistics | GNSS monuments with a measured subsidence rate | BRACS salinity records | PWS source wells and intakes | systems reporting restrictions | systems with a water loss audit | systems with a capture zone | TCEQ outfalls | outfalls with FY reported flow | outfalls with a design flow | USGS stream gauges | NWS flood-stage gauges | USGS springs | TCEQ SWQM stations | monitored reservoirs | groundwater contamination cases | RRC disposal wells | adopted DFC records naming the county | TERS county rows | TCEQ water districts recorded in the county | of those, TCEQ status A | §319 watershed protection plans over the county | of those, EPA-accepted | systems with a TWDB water-use/loss/conservation reporting requirement | of those, with a total GPCD reported in a WCP annual report | datasets |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Anderson | 503 | 238 | 262 | 32 | 21 | 1,463 | 34 | — | 85 | 84 | 1 | — | — | 86 | — | 12 | 25 | 13 | 11 | 12 | 3 | 1 | 3 | 50 | 1 | 8 | 166 | 3 | 3 | 2 | 1 | — | — | 23 | 2 | 29 |
| Andrews | 287 | 183 | 126 | 6 | 11 | 3,104 | 14 | 3 | 3 | 2 | — | — | 20 | 47 | — | 1 | 4 | 5 | 1 | 5 | — | — | 1 | — | — | 18 | 2,920 | — | 4 | — | — | — | — | 1 | 1 | 23 |
| Angelina | 385 | 220 | 212 | 51 | 29 | 1,961 | 36 | — | 77 | 72 | 3 | 1 | 6 | 111 | — | 14 | 27 | 18 | 12 | 12 | 3 | 4 | 2 | 74 | — | 24 | 4 | 3 | 5 | 5 | 5 | — | — | 19 | 5 | 30 |
| Aransas | 269 | 105 | 79 | 5 | 3 | 1,928 | 16 | — | 327 | 225 | — | — | 7 | 22 | 3 | 6 | 11 | 6 | 3 | 4 | — | 2 | — | 141 | — | 8 | 8 | 1 | 1 | 4 | 3 | 1 | 1 | 11 | 2 | 29 |
| Archer | 223 | 206 | 3 | — | — | 243 | 1 | — | 12 | 11 | 2 | — | — | 8 | — | 5 | — | 7 | 5 | 6 | 2 | 4 | 2 | 7 | 1 | 3 | 570 | — | 1 | 2 | 2 | — | — | 9 | 1 | 25 |
| Armstrong | 507 | 101 | 197 | 33 | 16 | 457 | 2 | 1 | 4 | 3 | 1 | — | — | 13 | — | 2 | 3 | — | — | — | 1 | 1 | 1 | 1 | — | — | — | 4 | 2 | — | — | — | — | 2 | — | 21 |
| Atascosa | 1,139 | 378 | 143 | 81 | 371 | 2,431 | 24 | 6 | 144 | 142 | 1 | — | 131 | 53 | — | 8 | 9 | 19 | 12 | 14 | 2 | 2 | — | 22 | — | 7 | 111 | — | 6 | 1 | — | 1 | — | 10 | 4 | 28 |
| Austin | 324 | 107 | 120 | 24 | 13 | 3,407 | 33 | — | 54 | 52 | 2 | 1 | 18 | 73 | — | 17 | 30 | 21 | 7 | 17 | 3 | 3 | 1 | 27 | — | 8 | 27 | — | 3 | 7 | — | 2 | 2 | 19 | 1 | 30 |
| Bailey | 604 | 242 | 391 | 32 | 1 | 1,179 | 4 | 5 | 4 | 2 | — | — | — | 169 | — | 1 | 4 | — | — | — | — | — | 1 | — | — | 1 | — | — | 2 | — | — | — | — | 2 | — | 17 |
| Bandera | 510 | 141 | 284 | 69 | 54 | 2,764 | 33 | 82 | 61 | 49 | 3 | — | 8 | 111 | 1 | 13 | 55 | 2 | 1 | 2 | 7 | 7 | 33 | 19 | — | — | — | 1 | 2 | 3 | 2 | 1 | — | 22 | 2 | 30 |
| Bastrop | 862 | 279 | 198 | 100 | 171 | 2,607 | 24 | 4 | 222 | 212 | 2 | — | 142 | 81 | — | 10 | 11 | 32 | 19 | 31 | 2 | 4 | 2 | 43 | — | 2 | 18 | — | 9 | 24 | 14 | 1 | — | 19 | 6 | 30 |
| Baylor | 559 | 215 | 26 | 7 | 11 | 259 | 4 | 1 | 26 | 24 | 3 | — | 1 | 45 | — | 2 | 2 | 1 | 1 | 1 | 3 | 5 | 4 | 14 | 2 | 2 | 63 | 2 | 1 | 1 | — | — | — | 1 | 1 | 30 |
| Bee | 638 | 247 | 444 | 10 | 7 | 2,387 | 12 | 43 | 172 | 171 | 2 | — | 28 | 25 | 1 | 3 | 8 | 5 | 4 | 5 | 6 | 2 | — | 21 | — | 13 | 49 | 1 | 4 | 2 | 2 | 2 | 2 | 5 | 1 | 32 |
| Bell | 530 | 174 | 253 | 138 | 62 | 3,253 | 24 | 27 | 167 | 153 | 8 | — | 46 | 40 | 1 | 23 | 13 | 42 | 24 | 37 | 9 | 4 | 35 | 124 | 2 | 10 | — | 1 | 2 | 13 | 8 | 4 | 4 | 32 | 12 | 33 |
| Bexar | 1,699 | 629 | 697 | 115 | 92 | 24,023 | 190 | 498 | 980 | 895 | 23 | — | 42 | 467 | 4 | 22 | 88 | 60 | 45 | 55 | 28 | 21 | 62 | 358 | — | 121 | 7 | — | 7 | 11 | 10 | 3 | 2 | 33 | 9 | 32 |
| Blanco | 986 | 710 | 503 | 64 | 64 | 2,715 | 9 | 2 | 53 | 46 | 1 | — | 7 | 32 | 2 | 4 | 8 | 3 | 2 | 3 | 4 | 4 | 43 | 42 | — | 2 | — | — | 5 | 1 | — | — | — | 8 | 3 | 28 |
| Borden | 66 | 39 | 30 | 4 | 3 | 427 | 4 | 1 | 4 | 4 | 1 | — | — | 1 | — | 1 | — | — | — | — | 1 | 1 | 1 | 1 | — | 4 | 376 | — | 3 | — | — | — | — | 2 | 2 | 22 |
| Bosque | 270 | 148 | 100 | 9 | 5 | 1,097 | 36 | 1 | 63 | 57 | 3 | — | 31 | 80 | — | 17 | 33 | 12 | 11 | 12 | 3 | 4 | 5 | 38 | 1 | — | — | — | 2 | 1 | 1 | — | — | 26 | 2 | 28 |
| Bowie | 327 | 118 | 145 | 10 | 6 | 2,296 | 10 | 1 | 98 | 72 | 2 | — | 31 | 12 | — | 13 | 7 | 12 | 11 | 11 | 2 | 2 | 4 | 82 | — | 21 | 5 | 1 | 4 | 2 | 2 | — | — | 15 | 4 | 30 |
| Brazoria | 1,435 | 515 | 630 | 65 | 50 | 12,411 | 215 | 425 | 631 | 579 | 3 | 6 | 16 | 578 | — | 60 | 245 | 187 | 135 | 155 | 19 | 7 | 1 | 210 | — | 72 | 245 | — | 1 | 95 | 63 | 3 | 3 | 128 | 7 | 32 |
| Brazos | 730 | 229 | 79 | 44 | 25 | 2,114 | 30 | — | 113 | 106 | — | 1 | 24 | 60 | 1 | 6 | 13 | 28 | 19 | 28 | 5 | 3 | 2 | 60 | — | 33 | 40 | 1 | 10 | 7 | 5 | 2 | 1 | 7 | 3 | 32 |
| Brewster | 613 | 221 | 267 | 51 | 45 | 824 | 14 | 2 | 64 | 49 | 1 | — | 4 | 43 | 1 | 4 | 11 | 5 | 3 | 4 | 2 | 4 | 27 | 43 | — | — | — | — | 5 | 1 | — | — | — | 5 | — | 26 |
| Briscoe | 1,241 | 136 | 97 | 10 | — | 326 | 7 | 3 | 11 | 8 | — | — | 1 | 21 | — | 3 | 4 | — | — | — | — | 1 | 38 | 5 | 1 | — | — | 1 | 3 | 1 | 1 | — | — | 4 | 1 | 23 |
| Brooks | 478 | 125 | 279 | 15 | 11 | 926 | 6 | — | 71 | 71 | — | — | 22 | 16 | — | — | 4 | — | — | — | — | 1 | — | 1 | — | 23 | 42 | — | 2 | — | — | — | — | 2 | — | 18 |
| Brown | 1,674 | 851 | 159 | 3 | 2 | 1,122 | 4 | — | 30 | 27 | 2 | — | — | 13 | — | 7 | 2 | 4 | 4 | 4 | 2 | 4 | 42 | 31 | 1 | 12 | 101 | 3 | 3 | 2 | 2 | — | — | 9 | 5 | 29 |
| Burleson | 1,074 | 301 | 105 | 107 | 20 | 2,079 | 27 | — | 94 | 93 | 4 | — | 13 | 78 | — | 13 | 26 | 3 | 3 | 3 | 4 | 4 | 28 | 31 | 1 | 5 | 17 | 1 | 9 | 2 | 2 | 1 | — | 22 | 1 | 31 |
| Burnet | 535 | 193 | 256 | 82 | 62 | 6,347 | 60 | 5 | 78 | 67 | 2 | — | 4 | 145 | 6 | 32 | 53 | 5 | 1 | 4 | 2 | 6 | 22 | 57 | 3 | 4 | — | 3 | 4 | 16 | 4 | 1 | 1 | 37 | 4 | 33 |
| Caldwell | 615 | 280 | 158 | 60 | 105 | 1,338 | 24 | 3 | 261 | 247 | 4 | — | 68 | 39 | 1 | 8 | 8 | 33 | 6 | 30 | 5 | 4 | 8 | 49 | — | 7 | 118 | — | 4 | 19 | 10 | 1 | 1 | 9 | 4 | 32 |
| Calhoun | 204 | 95 | 83 | 12 | 8 | 1,887 | 17 | — | 379 | 273 | 2 | 1 | 12 | 31 | — | 6 | 11 | 54 | 44 | 47 | 2 | 5 | 2 | 217 | — | 9 | 24 | 1 | 1 | 12 | 9 | 2 | 2 | 9 | 2 | 32 |
| Callahan | 557 | 279 | 21 | 3 | 2 | 967 | 1 | — | 8 | 7 | — | — | 3 | 22 | — | 3 | 2 | 2 | 1 | 2 | — | — | 5 | 4 | — | 1 | 133 | — | 1 | — | — | — | — | 8 | 1 | 23 |
| Cameron | 554 | 336 | 386 | 48 | 185 | 2,663 | 14 | — | 269 | 141 | 6 | — | 633 | 54 | — | 19 | 5 | 51 | 35 | 34 | 9 | 4 | — | 205 | — | 36 | — | 1 | 1 | 29 | 23 | 1 | 1 | 22 | 13 | 29 |
| Camp | 145 | 51 | 29 | 2 | 1 | 289 | 11 | 1 | 45 | 39 | 1 | — | 1 | 31 | — | 5 | 7 | 3 | 3 | 2 | 1 | — | — | 28 | — | 2 | 49 | 2 | 2 | — | — | — | — | 9 | — | 25 |
| Carson | 959 | 246 | 739 | 49 | 23 | 2,520 | 17 | 8 | 7 | 6 | — | — | — | 93 | — | 4 | 10 | 2 | — | 1 | — | — | — | — | — | 3 | 67 | 2 | 2 | — | — | — | — | 5 | — | 20 |
| Cass | 307 | 137 | 59 | 14 | 13 | 1,412 | 21 | — | 129 | 104 | — | — | 17 | 42 | — | 8 | 11 | 10 | 9 | 9 | 1 | — | 1 | 50 | 1 | 5 | 35 | 3 | 2 | — | — | — | — | 15 | — | 25 |
| Castro | 375 | 175 | 230 | 26 | 5 | 1,899 | 8 | 4 | 7 | 7 | — | — | — | 32 | — | 2 | 3 | — | — | — | — | — | — | — | — | 11 | — | — | 2 | — | — | — | — | 4 | — | 16 |
| Chambers | 699 | 455 | 51 | 31 | 17 | 1,832 | 37 | 355 | 769 | 658 | — | 4 | 14 | 101 | — | 12 | 40 | 90 | 61 | 57 | 7 | — | — | 182 | — | 11 | 145 | — | 1 | 16 | 11 | 2 | 2 | 26 | 2 | 29 |
| Cherokee | 704 | 408 | 192 | 20 | 7 | 1,607 | 34 | — | 37 | 30 | 3 | — | — | 66 | — | 19 | 24 | 18 | 12 | 11 | 4 | 6 | 3 | 31 | 1 | 7 | 25 | 3 | 3 | — | — | — | — | 33 | 4 | 27 |
| Childress | 370 | 231 | 135 | 4 | 9 | 656 | 1 | 55 | 31 | 31 | 1 | — | 1 | 1 | 1 | 6 | — | 1 | 1 | 1 | 1 | 2 | 1 | 10 | — | 9 | 2 | 4 | 2 | — | — | 1 | 1 | 9 | — | 29 |
| Clay | 348 | 284 | 115 | 5 | — | 1,038 | 7 | — | 38 | 34 | 3 | — | — | 51 | — | 4 | 7 | 8 | 7 | 8 | 3 | 4 | 3 | 19 | 1 | 4 | 221 | — | 1 | 1 | 1 | — | — | 8 | 1 | 27 |
| Cochran | 275 | 134 | 105 | 27 | 2 | 2,210 | 5 | 5 | 7 | 5 | — | — | — | 12 | — | 1 | 5 | — | — | — | — | — | — | — | — | 9 | 1,117 | — | 2 | — | — | — | — | 3 | — | 17 |
| Coke | 697 | 193 | 105 | 27 | 92 | 1,100 | 7 | — | 52 | 52 | 2 | — | — | 27 | 2 | 3 | 5 | 1 | 1 | 1 | 2 | 4 | 12 | 29 | 2 | 6 | 142 | 1 | 3 | 2 | 2 | 1 | 1 | 3 | 1 | 32 |
| Coleman | 541 | 398 | 4 | — | — | 326 | — | — | 24 | 23 | 2 | — | — | 5 | — | 2 | — | 5 | 2 | 5 | 3 | 4 | 12 | 9 | 3 | 1 | 146 | — | 2 | 1 | 1 | 1 | 1 | 2 | 1 | 26 |
| Collin | 160 | 101 | 114 | 17 | 13 | 4,154 | 22 | 1 | 207 | 161 | 6 | — | 33 | 53 | 3 | 29 | 13 | 64 | 24 | 55 | 6 | 3 | — | 140 | 1 | 49 | — | — | 2 | 65 | 41 | 2 | 1 | 42 | 20 | 31 |
| Collingsworth | 1,483 | 456 | 326 | 33 | 42 | 1,194 | 4 | 16 | 21 | 20 | 1 | — | 4 | 13 | — | 4 | 4 | — | — | — | 1 | 1 | 77 | 8 | — | 4 | 3 | 2 | 3 | — | — | 1 | 1 | 4 | — | 26 |
| Colorado | 579 | 164 | 356 | 26 | 11 | 3,767 | 33 | — | 31 | 27 | 2 | 2 | 28 | 85 | — | 5 | 38 | 11 | 10 | 11 | 5 | 3 | — | 26 | — | 7 | 28 | 2 | 1 | 2 | 2 | 1 | 1 | 11 | 1 | 31 |
| Comal | 732 | 280 | 306 | 50 | 46 | 4,847 | 95 | 77 | 332 | 280 | 10 | — | 21 | 259 | 5 | 22 | 92 | 26 | 15 | 24 | 11 | 11 | 49 | 94 | 1 | 7 | — | — | 4 | 29 | 20 | 4 | 4 | 28 | 3 | 32 |
| Comanche | 1,221 | 337 | 1,017 | 24 | 13 | 2,719 | 6 | 2 | 53 | 49 | 4 | — | 8 | 8 | — | 5 | 1 | 5 | 5 | 5 | 4 | 3 | 1 | 41 | 1 | 6 | 8 | — | 1 | 1 | 1 | 1 | 1 | 7 | 3 | 32 |
| Concho | 373 | 137 | 97 | 21 | 84 | 1,176 | 3 | — | 18 | 16 | 1 | — | 4 | 14 | — | 3 | 4 | 1 | 1 | 1 | 1 | 1 | — | 16 | — | 2 | 70 | 1 | 4 | — | — | 1 | 1 | 3 | 2 | 28 |
| Cooke | 247 | 86 | 140 | 21 | 22 | 1,927 | 29 | 1 | 49 | 46 | 3 | — | 25 | 82 | — | 9 | 24 | 13 | 9 | 11 | 3 | 2 | 1 | 30 | 1 | 12 | 545 | — | 2 | 9 | 4 | — | — | 20 | 3 | 30 |
| Coryell | 173 | 96 | 35 | 17 | 8 | 873 | 5 | 1 | 20 | 19 | 2 | — | 32 | 28 | 3 | 9 | 6 | 9 | 8 | 7 | 10 | 2 | 2 | 13 | — | 3 | — | — | 1 | — | — | 3 | 3 | 12 | 2 | 29 |
| Cottle | 59 | 33 | 41 | 2 | 1 | 194 | 1 | 12 | 13 | 12 | — | — | 9 | 3 | — | 1 | 1 | — | — | — | 1 | 1 | 5 | 5 | — | — | 9 | 1 | 1 | — | — | — | — | 1 | 1 | 23 |
| Crane | 204 | 83 | 79 | 29 | 50 | 686 | 8 | — | 1 | — | — | — | 34 | 59 | — | 1 | 2 | — | — | — | — | — | — | 1 | — | 11 | 1,304 | 2 | 3 | 1 | 1 | — | — | 1 | — | 20 |
| Crockett | 1,665 | 820 | 57 | 3 | 10 | 1,084 | 9 | — | 12 | 11 | 1 | — | 104 | 13 | — | 1 | 2 | 2 | — | 2 | 1 | 1 | 5 | 6 | — | 6 | 348 | 1 | 3 | 1 | 1 | — | — | 1 | — | 27 |
| Crosby | 305 | 106 | 76 | 10 | 6 | 675 | 5 | 2 | 13 | 12 | — | — | — | 37 | — | 4 | 7 | 1 | — | 1 | — | 1 | 1 | 8 | 1 | 3 | 393 | — | 2 | 1 | 1 | — | — | 4 | — | 25 |
| Culberson | 722 | 312 | 231 | 22 | 22 | 271 | 9 | 11 | 199 | 140 | — | — | 11 | 15 | — | 1 | 8 | 1 | — | — | 1 | — | 13 | 2 | — | 2 | 163 | — | 7 | — | — | — | — | 1 | — | 22 |
| Dallam | 521 | 207 | 308 | 57 | 24 | 3,737 | 5 | 13 | 10 | 10 | — | — | — | 22 | — | 2 | 3 | — | — | — | — | — | 1 | — | — | 8 | — | 2 | 3 | — | — | — | — | 2 | 1 | 19 |
| Dallas | 501 | 256 | 96 | 14 | 8 | 23,909 | 44 | 1 | 410 | 303 | 13 | — | 43 | 70 | — | 28 | 15 | 26 | 23 | 18 | 19 | 7 | 3 | 282 | 2 | 459 | — | — | 2 | 25 | 19 | 2 | 1 | 32 | 21 | 31 |
| Dawson | 603 | 251 | 107 | 13 | — | 2,652 | 10 | 6 | 4 | 3 | — | — | — | 22 | 1 | 3 | 4 | 1 | 1 | 1 | — | — | 1 | — | — | 13 | 734 | — | 2 | 1 | 1 | — | — | 4 | 1 | 24 |
| DeWitt | 583 | 248 | 74 | 43 | 46 | 4,040 | 8 | 4 | 19 | 18 | 3 | — | 85 | 33 | — | 2 | 10 | 3 | 3 | 3 | 4 | 3 | 1 | 11 | — | 10 | 45 | 1 | 2 | 1 | 1 | 2 | 1 | 4 | 1 | 32 |
| Deaf Smith | 1,057 | 279 | 742 | 53 | 3 | 2,242 | 10 | 8 | 12 | 11 | 1 | — | — | 100 | — | 1 | 5 | 1 | 1 | 1 | 1 | 1 | 1 | 8 | — | 12 | — | — | 2 | 1 | 1 | — | — | 2 | — | 26 |
| Delta | 30 | 14 | 15 | — | — | 23 | 3 | — | 23 | 22 | 1 | — | 11 | 9 | — | 2 | 3 | 2 | 2 | 2 | 1 | 2 | — | 21 | — | 1 | — | — | 2 | 3 | 3 | — | — | 5 | 1 | 24 |
| Denton | 616 | 251 | 404 | 70 | 45 | 6,519 | 119 | — | 189 | 151 | 8 | — | 74 | 313 | 11 | 48 | 98 | 69 | 35 | 59 | 10 | 4 | 1 | 120 | 2 | 55 | 8 | — | 2 | 94 | 63 | 1 | 1 | 83 | 15 | 32 |
| Dickens | 612 | 133 | 36 | 5 | 6 | 473 | 4 | — | 6 | 6 | — | — | 16 | 14 | — | 4 | 3 | — | — | — | — | — | 10 | — | — | — | 73 | — | 3 | 1 | 1 | — | — | 5 | 1 | 20 |
| Dimmit | 553 | 207 | 312 | 13 | 4 | 1,116 | 9 | 3 | 15 | 14 | 1 | — | 45 | 26 | — | 2 | 9 | 5 | 4 | 5 | 1 | 1 | 1 | 2 | — | — | 250 | — | 1 | — | — | — | — | 7 | — | 25 |
| Donley | 992 | 288 | 355 | 60 | 46 | 1,189 | 6 | 3 | 27 | 25 | 1 | — | — | 22 | — | 3 | 5 | — | — | — | 1 | 2 | 53 | 15 | 1 | — | — | 1 | 2 | 1 | 1 | 1 | 1 | 5 | — | 26 |
| Duval | 702 | 253 | 39 | 20 | 20 | 1,478 | 13 | 1 | 66 | 66 | — | — | 34 | 29 | — | 3 | 8 | 3 | 2 | 3 | — | — | 1 | — | — | 1 | 219 | — | 3 | 3 | 3 | 1 | 1 | 6 | — | 26 |
| Eastland | 993 | 300 | 61 | 13 | 3 | 1,638 | 5 | — | 11 | 9 | — | — | 1 | 27 | — | 10 | 3 | 8 | 6 | 8 | — | 2 | 4 | 9 | 2 | 13 | 192 | — | 1 | 1 | 1 | — | — | 11 | 5 | 27 |
| Ector | 931 | 418 | 46 | 6 | 29 | 10,642 | 37 | 14 | 1 | — | — | — | 14 | 77 | — | 3 | 15 | 1 | 1 | 1 | — | — | — | — | — | 62 | 3,394 | 1 | 4 | 1 | 1 | — | — | 4 | 2 | 24 |
| Edwards | 613 | 75 | 25 | 8 | 14 | 1,369 | 3 | 1 | 19 | 18 | 1 | — | — | 4 | — | 2 | 2 | 1 | 1 | 1 | 1 | 1 | 36 | 9 | — | 1 | 18 | 1 | 1 | — | — | 1 | 1 | 2 | — | 28 |
| El Paso | 1,950 | 794 | 1,126 | 129 | 63 | 2,294 | 74 | 257 | 242 | 227 | — | — | 27 | 379 | 1 | 13 | 34 | 18 | 13 | 15 | 1 | 3 | — | 24 | — | 38 | — | — | — | 24 | 18 | — | — | 12 | 5 | 26 |
| Ellis | 384 | 210 | 88 | 46 | 17 | 1,303 | 35 | — | 62 | 55 | 5 | — | 40 | 95 | 1 | 18 | 27 | 42 | 20 | 30 | 5 | 3 | 1 | 42 | 2 | 13 | 4 | — | 3 | 30 | 16 | 1 | 1 | 32 | 7 | 32 |
| Erath | 570 | 214 | 156 | 29 | 7 | 4,142 | 22 | 1 | 71 | 68 | — | — | 15 | 92 | 1 | 6 | 26 | 6 | 5 | 6 | — | — | — | 74 | — | 6 | 10 | — | 1 | 1 | 1 | 1 | 1 | 11 | 3 | 28 |
| Falls | 243 | 64 | 22 | 38 | 3 | 339 | 10 | — | 37 | 22 | 2 | — | 11 | 21 | — | 8 | 8 | 5 | 4 | 5 | 4 | 1 | 1 | 19 | — | 2 | — | 2 | 8 | — | — | 1 | 1 | 12 | 2 | 28 |
| Fannin | 146 | 75 | 106 | 21 | 11 | 736 | 29 | — | 36 | 32 | 3 | — | 25 | 64 | — | 14 | 22 | 18 | 11 | 18 | 4 | 1 | — | 21 | 2 | 4 | — | — | 2 | 8 | 6 | 2 | 2 | 23 | 10 | 29 |
| Fayette | 899 | 348 | 145 | 39 | 49 | 3,753 | 23 | — | 33 | 32 | 1 | — | 155 | 59 | — | 10 | 15 | 16 | 12 | 16 | 3 | 1 | 1 | 27 | — | 5 | 34 | 1 | 12 | 1 | 1 | 1 | 1 | 8 | 2 | 31 |
| Fisher | 68 | 51 | 24 | 7 | 7 | 634 | 5 | — | 8 | 8 | 1 | — | 18 | 5 | — | 2 | 1 | — | — | — | 1 | 1 | — | 5 | — | 1 | 208 | 3 | 3 | — | — | — | — | 6 | 1 | 23 |
| Floyd | 496 | 209 | 251 | 30 | 4 | 1,019 | 3 | 1 | 1 | 1 | — | — | — | 19 | — | 3 | 4 | — | — | — | — | — | 45 | — | — | 3 | — | — | 3 | — | — | — | — | 3 | — | 17 |
| Foard | 104 | 25 | 35 | 1 | — | 184 | 1 | — | 11 | 10 | 1 | — | — | 2 | 1 | 2 | 1 | 1 | 1 | 1 | 1 | — | 2 | 2 | — | 1 | 34 | 2 | 2 | — | — | — | — | 5 | — | 24 |
| Fort Bend | 1,025 | 452 | 193 | 77 | 58 | 8,304 | 183 | 749 | 291 | 279 | 4 | 31 | 16 | 442 | 5 | 90 | 206 | 188 | 124 | 168 | 8 | 3 | — | 99 | — | 67 | 98 | — | 2 | 292 | 217 | 3 | 2 | 174 | 22 | 32 |
| Franklin | 147 | 48 | 15 | 1 | — | 163 | 6 | — | 41 | 40 | 1 | — | 14 | 13 | — | 4 | 3 | 2 | 2 | 2 | 1 | — | 4 | 29 | 1 | 2 | 39 | 1 | 2 | 2 | 2 | — | — | 5 | 3 | 28 |
| Freestone | 534 | 340 | 68 | 20 | 18 | 2,379 | 27 | 5 | 47 | 44 | 1 | — | 19 | 86 | — | 14 | 26 | 14 | 11 | 13 | 2 | — | 5 | 10 | — | 11 | 53 | — | 6 | — | — | — | — | 21 | — | 25 |
| Frio | 772 | 247 | 49 | 32 | 56 | 1,211 | 8 | 2 | 51 | 48 | 1 | — | 125 | 22 | — | 3 | 6 | 6 | 5 | 5 | 1 | 1 | — | 9 | — | 5 | 184 | — | 5 | — | — | — | — | 4 | — | 25 |
| Gaines | 1,866 | 874 | 78 | 25 | 6 | 13,071 | 14 | 29 | 20 | 19 | — | — | 1 | 104 | 2 | 3 | 7 | 7 | 6 | 7 | — | — | 3 | — | — | 14 | 2,667 | — | 3 | 1 | — | — | — | 3 | 2 | 25 |
| Galveston | 355 | 213 | 40 | 5 | 1 | 4,818 | 38 | 121 | 692 | 465 | — | 18 | 9 | 116 | — | 15 | 48 | 97 | 67 | 80 | 2 | 9 | 1 | 469 | — | 77 | 36 | — | 1 | 70 | 47 | 2 | 2 | 24 | 6 | 31 |
| Garza | 181 | 85 | 40 | 5 | — | 626 | 3 | — | 12 | 12 | 1 | — | — | 18 | — | 2 | 5 | 2 | — | — | 1 | 2 | — | 7 | 1 | 4 | 892 | — | 3 | — | — | — | — | 2 | — | 21 |
| Gillespie | 811 | 310 | 533 | 37 | 106 | 5,039 | 34 | — | 38 | 30 | 1 | — | 1 | 99 | — | 4 | 29 | 3 | 1 | 2 | 1 | 2 | 33 | 24 | — | 6 | — | 3 | 4 | 3 | 2 | — | — | 12 | 1 | 28 |
| Glasscock | 1,299 | 410 | 102 | 3 | 8 | 2,381 | 6 | — | 1 | 1 | — | — | 1 | 6 | — | — | 2 | — | — | — | — | — | — | — | — | 4 | 329 | 2 | 4 | — | — | — | — | 1 | — | 17 |
| Goliad | 559 | 186 | 282 | 23 | 17 | 2,075 | 7 | 10 | 34 | 32 | 3 | — | 16 | 10 | — | 4 | 6 | 2 | 2 | 2 | 3 | 5 | 1 | 21 | — | 4 | 28 | 4 | 1 | — | — | 1 | 1 | 4 | 1 | 30 |
| Gonzales | 736 | 305 | 259 | 99 | 224 | 2,334 | 22 | 1 | 161 | 156 | 5 | — | 300 | 56 | — | 3 | 7 | 13 | 7 | 12 | 7 | 5 | 5 | 31 | — | 2 | 47 | 1 | 5 | — | — | 2 | 2 | 4 | 1 | 30 |
| Gray | 547 | 176 | 325 | 42 | 24 | 1,251 | 15 | 4 | 11 | 10 | — | — | 1 | 44 | — | 3 | 12 | 2 | 2 | 2 | — | — | — | 2 | — | 12 | 219 | 1 | 1 | 1 | — | — | — | 4 | 1 | 25 |
| Grayson | 383 | 243 | 288 | 32 | 25 | 2,167 | 55 | 1 | 83 | 73 | 2 | — | 52 | 230 | 5 | 30 | 47 | 34 | 17 | 31 | 2 | 2 | 2 | 58 | 1 | 19 | 131 | — | 2 | 47 | 22 | 2 | 2 | 32 | 8 | 33 |
| Gregg | 148 | 94 | 36 | 6 | 6 | 2,676 | 22 | — | 65 | 59 | 3 | — | 2 | 41 | — | 10 | 9 | 19 | 16 | 13 | 4 | 3 | — | 62 | — | 52 | 80 | 2 | 2 | 3 | 3 | — | — | 19 | 2 | 28 |
| Grimes | 366 | 231 | 62 | 33 | 7 | 3,112 | 31 | 16 | 157 | 142 | — | — | 32 | 72 | 1 | 4 | 26 | 23 | 13 | 20 | 1 | 2 | 7 | 25 | 1 | 6 | 14 | — | 7 | 1 | — | 4 | 3 | 15 | 1 | 31 |
| Guadalupe | 664 | 178 | 102 | 28 | 84 | 2,581 | 22 | 7 | 189 | 173 | 2 | — | 122 | 25 | — | 8 | 8 | 21 | 8 | 17 | 5 | 4 | 15 | 53 | — | 7 | 63 | — | 4 | 26 | 15 | 4 | 4 | 8 | 3 | 31 |
| Hale | 822 | 157 | 283 | 27 | — | 2,446 | 23 | 10 | 14 | 11 | 1 | — | — | 75 | — | 4 | 20 | 2 | 2 | 2 | 1 | 1 | — | 5 | — | 23 | 126 | — | 3 | — | — | — | — | 11 | 1 | 24 |
| Hall | 679 | 200 | 21 | 13 | 8 | 569 | 6 | 36 | 30 | 27 | 1 | — | 2 | 5 | — | 4 | 2 | 2 | — | 2 | 1 | 1 | 19 | 1 | — | 2 | — | 3 | 2 | — | — | — | — | 5 | — | 25 |
| Hamilton | 216 | 100 | 122 | 13 | 1 | 1,460 | 5 | — | 17 | 16 | 2 | — | 19 | 11 | — | 2 | 6 | 3 | 3 | 3 | 2 | 2 | — | 16 | — | 1 | — | — | 1 | — | — | 2 | 2 | 2 | 1 | 26 |
| Hansford | 393 | 172 | 288 | 41 | 20 | 1,689 | 7 | 4 | 10 | 9 | 1 | — | — | 13 | — | 1 | 5 | 2 | 1 | 2 | 1 | 2 | 1 | 4 | 1 | — | 13 | 1 | 1 | 1 | 1 | — | — | 3 | — | 28 |
| Hardeman | 450 | 118 | 7 | 2 | 4 | 664 | 3 | 44 | 12 | 11 | 1 | — | 1 | 8 | — | 6 | 2 | 2 | 1 | 2 | 1 | 1 | 8 | 4 | — | 5 | 34 | 2 | 2 | — | — | — | — | 8 | — | 27 |
| Hardin | 599 | 183 | 39 | 10 | 9 | 2,504 | 34 | 10 | 66 | 62 | 3 | 1 | 9 | 63 | — | 9 | 24 | 12 | 12 | 12 | 3 | 9 | 1 | 31 | — | 9 | 155 | — | 1 | 2 | 2 | — | — | 18 | 3 | 30 |
| Harris | 3,419 | 1,197 | 677 | 147 | 171 | 39,066 | 1,000 | 1,670 | 1,291 | 1,148 | 38 | 84 | 25 | 2,648 | 6 | 408 | 1,118 | 935 | 759 | 737 | 54 | 30 | 1 | 703 | 3 | 1,001 | 122 | — | 1 | 632 | 541 | 7 | 5 | 578 | 59 | 34 |
| Harrison | 381 | 184 | 75 | 9 | 3 | 4,072 | 38 | 12 | 106 | 89 | — | — | 3 | 91 | — | 13 | 36 | 32 | 25 | 30 | — | 1 | 4 | 92 | — | 22 | 109 | 2 | 2 | — | — | — | — | 22 | 1 | 26 |
| Hartley | 268 | 144 | 197 | 54 | 22 | 4,434 | 4 | 10 | 15 | 15 | — | — | — | 19 | — | 1 | 2 | 1 | 1 | 1 | — | 1 | 1 | 3 | — | — | 12 | 2 | 3 | — | — | — | — | 2 | — | 23 |
| Haskell | 1,000 | 620 | 411 | 2 | 1 | 1,453 | 7 | 1 | 9 | 7 | 1 | — | — | 20 | — | 6 | 5 | 2 | 1 | 2 | 1 | 1 | 7 | 5 | 1 | 4 | 119 | 1 | 1 | 2 | 2 | — | — | 9 | — | 29 |
| Hays | 1,074 | 538 | 517 | 284 | 204 | 4,639 | 77 | 134 | 313 | 233 | 10 | — | 18 | 191 | 11 | 27 | 87 | 30 | 12 | 27 | 12 | 9 | 61 | 121 | — | 12 | — | — | 6 | 54 | 32 | 3 | 3 | 44 | 3 | 31 |
| Hemphill | 638 | 228 | 313 | 96 | 33 | 988 | 5 | 1 | 7 | 6 | 1 | — | — | 8 | — | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 4 | — | 5 | 65 | 1 | 1 | — | — | — | — | 1 | — | 26 |
| Henderson | 789 | 413 | 194 | 19 | 7 | 2,484 | 83 | 5 | 100 | 94 | 1 | — | 9 | 185 | 1 | 36 | 66 | 23 | 18 | 23 | 2 | 3 | 26 | 64 | 2 | 14 | 24 | 2 | 4 | 8 | 7 | 1 | 1 | 64 | 6 | 34 |
| Hidalgo | 1,069 | 549 | 644 | 69 | 221 | 3,997 | 27 | — | 79 | 43 | — | — | 1,562 | 74 | 1 | 20 | 11 | 38 | 32 | 35 | 5 | 8 | — | 128 | — | 49 | 67 | 1 | 2 | 19 | 19 | 1 | 1 | 22 | 14 | 30 |
| Hill | 254 | 126 | 77 | 46 | 20 | 784 | 39 | — | 67 | 64 | 5 | — | 36 | 89 | — | 28 | 34 | 19 | 17 | 19 | 5 | 2 | 1 | 43 | 1 | 2 | 4 | — | 3 | 3 | 2 | — | — | 41 | 2 | 29 |
| Hockley | 404 | 208 | 166 | 27 | 4 | 3,010 | 11 | 40 | 9 | 5 | — | — | — | 51 | — | 5 | 13 | — | — | — | — | — | 1 | — | — | 18 | 2,525 | — | 2 | — | — | — | — | 7 | 3 | 19 |
| Hood | 329 | 155 | 190 | 36 | 39 | 2,595 | 70 | 1 | 112 | 97 | 1 | — | 26 | 247 | — | 20 | 63 | 21 | 17 | 19 | 2 | 1 | 6 | 97 | 1 | 9 | 12 | — | 1 | 5 | 4 | 1 | 1 | 52 | 3 | 32 |
| Hopkins | 81 | 56 | 59 | 8 | — | 605 | 10 | — | 42 | 38 | — | — | 40 | 52 | — | 8 | 9 | 5 | 5 | 5 | — | — | 1 | 40 | 2 | 5 | 22 | 1 | 2 | 3 | 1 | — | — | 16 | 3 | 26 |
| Houston | 404 | 98 | 20 | 9 | 3 | 994 | 14 | — | 33 | 30 | 1 | 1 | 14 | 25 | — | 4 | 16 | 10 | 10 | 9 | 4 | 4 | 4 | 14 | 1 | 7 | 55 | 3 | 4 | 1 | 1 | — | — | 8 | 1 | 31 |
| Howard | 753 | 499 | 79 | 8 | 3 | 5,365 | 14 | 2 | 24 | 23 | — | — | — | 8 | — | 2 | 1 | 8 | 5 | 7 | — | 2 | 3 | 6 | — | 32 | 1,284 | — | 3 | 1 | 1 | — | — | 3 | 1 | 26 |
| Hudspeth | 828 | 378 | 254 | 43 | 55 | 168 | 10 | 7 | 48 | 46 | — | — | 71 | 38 | — | 3 | 4 | 4 | 2 | 3 | — | 1 | 11 | 8 | — | — | — | — | 3 | 3 | 3 | — | — | 6 | — | 24 |
| Hunt | 162 | 59 | 80 | 13 | 1 | 1,421 | 23 | — | 54 | 43 | 4 | — | 23 | 76 | — | 19 | 16 | 39 | 18 | 33 | 5 | 2 | — | 47 | — | 17 | 2 | — | 3 | 22 | 17 | 1 | 1 | 28 | 5 | 29 |
| Hutchinson | 291 | 130 | 165 | 13 | 3 | 2,614 | 22 | 3 | 78 | 63 | — | — | — | 61 | — | 3 | 6 | 30 | 18 | 3 | — | 1 | 1 | 33 | 1 | 18 | 265 | 1 | 1 | — | — | — | — | 7 | 1 | 26 |
| Irion | 601 | 255 | 134 | 13 | 52 | 1,240 | 5 | — | 15 | 13 | 1 | — | 1 | 16 | — | 1 | 3 | — | — | — | 1 | — | 4 | 7 | — | 4 | 174 | 1 | 3 | — | — | — | — | 2 | 1 | 23 |
| Jack | 449 | 264 | 333 | 6 | 3 | 1,660 | 7 | — | 9 | 9 | 2 | — | — | 16 | — | 2 | 4 | 2 | 2 | 2 | 3 | 2 | 5 | 15 | 1 | 4 | 288 | — | 1 | 2 | 2 | — | — | 3 | 1 | 28 |
| Jackson | 559 | 218 | 113 | 20 | 16 | 1,790 | 21 | — | 134 | 130 | 5 | 1 | 19 | 43 | — | 5 | 19 | 17 | 14 | 15 | 5 | 6 | 3 | 58 | 1 | 7 | 251 | 1 | 1 | 5 | 5 | 3 | 2 | 11 | — | 32 |
| Jasper | 490 | 251 | 61 | 12 | 10 | 2,398 | 30 | 12 | 83 | 79 | 1 | — | 11 | 80 | — | 15 | 26 | 12 | 10 | 9 | 1 | 5 | 1 | 23 | 1 | 12 | 31 | — | 2 | 5 | 4 | — | — | 19 | 6 | 30 |
| Jeff Davis | 530 | 198 | 189 | 22 | 24 | 391 | 13 | 12 | 20 | 18 | 1 | — | 1 | 27 | — | 1 | 14 | 3 | 2 | 3 | — | — | 37 | 3 | — | 1 | — | — | 6 | — | — | — | — | 3 | — | 23 |
| Jefferson | 428 | 325 | 34 | 9 | 1 | 4,020 | 16 | 113 | 452 | 421 | 2 | 3 | 16 | 29 | — | 11 | 7 | 178 | 127 | 101 | 8 | 18 | 1 | 119 | — | 82 | 115 | — | 1 | 17 | 15 | — | — | 17 | 8 | 30 |
| Jim Hogg | 83 | 36 | 23 | 8 | 3 | 506 | 3 | — | 2 | 1 | — | — | 28 | 8 | — | 1 | 1 | 1 | 1 | 1 | — | — | — | — | — | 1 | 9 | — | 3 | 1 | 1 | — | — | 1 | — | 22 |
| Jim Wells | 611 | 153 | 44 | 12 | 1 | 3,169 | 8 | — | 21 | 21 | 3 | — | 11 | 42 | — | 2 | 12 | 4 | 4 | 4 | 3 | 2 | — | 6 | 1 | 19 | 30 | — | 2 | 2 | 2 | 2 | 2 | 6 | 1 | 30 |
| Johnson | 604 | 261 | 428 | 70 | 67 | 3,337 | 82 | — | 39 | 38 | 1 | — | 58 | 258 | 2 | 30 | 61 | 49 | 19 | 46 | 2 | 1 | 2 | 43 | 1 | 11 | 39 | — | 2 | 18 | 8 | 2 | 2 | 51 | 5 | 32 |
| Jones | 1,465 | 874 | 20 | 4 | 6 | 1,138 | 1 | — | 53 | 52 | 4 | — | — | 3 | — | 6 | — | 5 | 5 | 5 | 4 | 4 | — | 43 | 1 | 15 | 242 | — | 2 | — | — | — | — | 6 | 1 | 24 |
| Karnes | 434 | 361 | 49 | 25 | 42 | 2,594 | 12 | 1 | 44 | 40 | 5 | — | 209 | 25 | 1 | 3 | 6 | 4 | 3 | 4 | 5 | 3 | 1 | 26 | — | 6 | 77 | 2 | 5 | 3 | 3 | 2 | 2 | 6 | — | 32 |
| Kaufman | 99 | 31 | 48 | 8 | 7 | 1,169 | 4 | — | 48 | 46 | 4 | — | 20 | 4 | — | 22 | 1 | 36 | 15 | 31 | 5 | 3 | — | 41 | 2 | 6 | 10 | — | 3 | 51 | 39 | — | — | 28 | 8 | 28 |
| Kendall | 594 | 234 | 426 | 44 | 20 | 3,706 | 25 | 11 | 60 | 42 | 3 | — | 4 | 103 | 3 | 7 | 38 | 8 | 3 | 6 | 3 | 4 | 64 | 39 | — | 2 | — | 3 | 4 | 10 | 6 | 1 | 1 | 13 | 1 | 32 |
| Kenedy | 391 | 130 | 34 | 8 | 5 | 480 | 3 | — | 270 | 160 | — | — | 31 | 9 | — | — | 3 | 1 | — | 1 | — | — | 1 | 60 | — | 10 | 23 | — | 1 | — | — | — | — | 2 | — | 20 |
| Kent | 159 | 71 | 15 | 5 | 5 | 226 | 3 | — | 31 | 31 | — | — | 10 | 5 | — | — | 2 | — | — | — | — | — | 2 | 3 | — | 1 | 307 | — | 3 | 1 | 1 | — | — | 2 | — | 20 |
| Kerr | 578 | 140 | 335 | 70 | 63 | 2,940 | 100 | 5 | 50 | 42 | 6 | — | 8 | 195 | 1 | 15 | 104 | 3 | 1 | 2 | 9 | 7 | 71 | 57 | — | 7 | — | — | 4 | 1 | 1 | 1 | 1 | 55 | 1 | 31 |
| Kimble | 808 | 121 | 106 | 11 | 3 | 1,603 | 4 | — | 38 | 38 | 3 | — | — | 10 | — | 1 | 4 | 2 | 2 | 2 | 3 | 2 | 62 | 30 | — | — | — | 3 | 4 | — | — | 1 | 1 | 2 | 1 | 26 |
| King | 55 | 21 | 27 | — | — | 105 | 2 | 4 | 53 | 48 | — | — | 15 | 3 | — | — | 1 | — | — | — | 1 | 2 | 4 | 5 | — | — | 179 | 1 | 1 | — | — | — | — | 1 | — | 19 |
| Kinney | 308 | 168 | 70 | 17 | 27 | 448 | 2 | 4 | 41 | 40 | 3 | — | 5 | 7 | — | 1 | 3 | 1 | — | 1 | 2 | 3 | 10 | 11 | — | — | — | 1 | 2 | 1 | 1 | — | — | 3 | — | 26 |
| Kleberg | 407 | 142 | 118 | 12 | 3 | 2,670 | 20 | — | 377 | 204 | 1 | — | 13 | 34 | — | 4 | 13 | 7 | 5 | 7 | 1 | 3 | 1 | 119 | — | 46 | 14 | — | 1 | 2 | 2 | 1 | 1 | 7 | 1 | 30 |
| Knox | 1,228 | 707 | 399 | 5 | 2 | 805 | 3 | 66 | 111 | 95 | 1 | — | — | 18 | — | 7 | 2 | 3 | 1 | 3 | 1 | 3 | 17 | 20 | — | 19 | 53 | 2 | 2 | 3 | 3 | — | — | 6 | — | 28 |
| La Salle | 374 | 127 | 132 | 11 | 12 | 1,012 | 8 | — | 74 | 74 | 1 | — | 55 | 13 | — | 1 | 6 | 2 | 1 | 1 | 1 | 1 | 1 | 4 | — | 2 | 74 | — | 4 | — | — | — | — | 4 | 1 | 26 |
| Lamar | 149 | 47 | 68 | 6 | 3 | 408 | 3 | 7 | 34 | 28 | 1 | — | 27 | 5 | — | 7 | 2 | 18 | 13 | 15 | 1 | 2 | 1 | 25 | 2 | 8 | — | — | 4 | 5 | 5 | — | — | 9 | 2 | 29 |
| Lamb | 669 | 330 | 365 | 36 | 5 | 2,667 | 12 | 15 | 12 | 10 | — | — | — | 113 | — | 2 | 11 | — | — | — | — | — | — | — | — | 6 | 50 | — | 2 | — | — | — | — | 8 | 1 | 18 |
| Lampasas | 206 | 83 | 89 | 9 | 7 | 933 | 3 | — | 26 | 24 | 2 | — | 4 | 7 | 1 | 4 | 1 | 3 | 3 | 3 | 3 | 2 | 5 | 22 | — | — | — | 3 | 4 | — | — | 1 | 1 | 2 | 1 | 28 |
| Lavaca | 392 | 118 | 63 | 22 | 6 | 4,270 | 12 | — | 21 | 20 | 3 | — | 37 | 30 | — | 4 | 7 | 5 | 5 | 4 | 6 | 5 | 2 | 23 | — | 5 | 37 | 1 | 3 | 1 | 1 | 2 | 1 | 3 | — | 30 |
| Lee | 533 | 151 | 70 | 40 | 20 | 1,169 | 11 | 2 | 42 | 39 | 1 | — | 47 | 41 | — | 4 | 8 | 11 | 9 | 10 | 1 | 1 | 4 | 14 | — | 2 | 10 | — | 9 | 2 | 2 | 1 | — | 5 | 2 | 30 |
| Leon | 341 | 82 | 84 | 25 | 15 | 1,763 | 25 | 4 | 50 | 49 | 2 | — | 1 | 80 | — | 12 | 22 | 11 | 8 | 10 | 5 | 1 | 19 | 21 | — | 9 | 85 | — | 8 | — | — | 1 | 1 | 14 | 1 | 29 |
| Liberty | 584 | 225 | 50 | 12 | 6 | 3,128 | 92 | 170 | 152 | 152 | 6 | 2 | 14 | 182 | 2 | 30 | 78 | 43 | 17 | 31 | 9 | 6 | 6 | 25 | — | 17 | 105 | — | 1 | 49 | 17 | 3 | 3 | 63 | 10 | 33 |
| Limestone | 351 | 125 | 39 | 15 | 15 | 1,449 | 16 | — | 110 | 101 | 2 | — | 11 | 38 | — | 13 | 12 | 19 | 12 | 15 | 2 | 2 | 5 | 24 | — | 4 | 26 | 3 | 6 | 2 | 2 | 1 | 1 | 18 | 4 | 31 |
| Lipscomb | 154 | 79 | 68 | 19 | 6 | 917 | 5 | 9 | 12 | 12 | 1 | — | — | 11 | — | 4 | 4 | 1 | — | 1 | 1 | 1 | 1 | 3 | — | 1 | 40 | 1 | 1 | — | — | — | — | 4 | — | 25 |
| Live Oak | 545 | 115 | 94 | 3 | 4 | 1,823 | 9 | 42 | 42 | 39 | 4 | — | 67 | 22 | 1 | 1 | 6 | 7 | 7 | 7 | 4 | 6 | — | 24 | 1 | 9 | 69 | — | 4 | 1 | — | 2 | 2 | 6 | 1 | 31 |
| Llano | 333 | 108 | 186 | 9 | 7 | 4,019 | 19 | — | 40 | 34 | 2 | — | — | 60 | — | 15 | 17 | 3 | 2 | 3 | 3 | 4 | 14 | 30 | 1 | 4 | — | — | 3 | 4 | 3 | — | — | 16 | 2 | 27 |
| Loving | 113 | 64 | 35 | 17 | 10 | 590 | 4 | — | 3 | 3 | 1 | — | 10 | 8 | — | — | 1 | 1 | — | — | 1 | — | 3 | 4 | 1 | 2 | 561 | 3 | 3 | 1 | — | — | — | 1 | — | 24 |
| Lubbock | 900 | 343 | 364 | 24 | 5 | 11,300 | 63 | 9 | 39 | 34 | 1 | — | — | 234 | — | 13 | 70 | 7 | 6 | 6 | 1 | 1 | 7 | 34 | — | 62 | 224 | — | 2 | 1 | 1 | — | — | 16 | 3 | 28 |
| Lynn | 429 | 277 | 83 | 20 | 1 | 1,807 | 5 | 2 | 2 | 1 | — | — | — | 25 | — | 5 | 6 | — | — | — | — | — | 1 | — | — | 9 | 34 | — | 2 | — | — | — | — | 4 | 2 | 19 |
| Madison | 103 | 43 | 18 | 9 | 6 | 1,313 | 10 | — | 14 | 12 | 1 | — | 35 | 22 | — | 4 | 8 | 9 | 8 | 9 | 4 | 1 | — | 4 | — | 2 | 53 | — | 8 | 1 | 1 | 1 | 1 | 3 | 1 | 29 |
| Marion | 138 | 43 | 30 | 3 | — | 467 | 14 | 17 | 90 | 76 | 4 | — | 5 | 32 | — | 7 | 17 | 10 | 5 | 7 | 4 | 3 | 1 | 53 | 1 | 2 | 36 | 3 | 2 | 2 | 2 | — | — | 9 | 1 | 30 |
| Martin | 340 | 145 | 76 | 8 | 3 | 5,783 | 16 | 5 | 8 | 5 | — | — | 10 | 63 | — | 1 | 6 | — | — | — | — | — | 3 | — | — | 15 | 422 | — | 3 | 1 | 1 | — | — | 2 | — | 21 |
| Mason | 697 | 216 | 389 | 10 | 11 | 1,971 | 3 | — | 17 | 13 | 2 | — | — | 8 | — | 1 | 3 | 1 | 1 | 1 | 2 | 2 | 29 | 10 | — | — | — | 2 | 4 | 1 | — | — | — | 1 | 1 | 25 |
| Matagorda | 577 | 276 | 271 | 27 | 13 | 3,084 | 42 | — | 426 | 323 | 3 | 2 | 30 | 80 | — | 13 | 44 | 41 | 24 | 39 | 7 | 7 | — | 144 | — | 12 | 63 | 1 | 1 | 10 | 10 | 2 | 2 | 23 | 2 | 31 |
| Maverick | 185 | 72 | 102 | — | — | 686 | 1 | — | 16 | 13 | — | — | 4 | 2 | — | 1 | — | 14 | 8 | 12 | — | 2 | — | 19 | — | 2 | 338 | — | 1 | 1 | 1 | — | — | 2 | 1 | 22 |
| McCulloch | 510 | 163 | 269 | 11 | 9 | 933 | 15 | — | 25 | 20 | 1 | — | — | 33 | — | 6 | 9 | 1 | 1 | 1 | 1 | 3 | 14 | 23 | 1 | 3 | 22 | 2 | 4 | 1 | 1 | 1 | 1 | 7 | 2 | 31 |
| McLennan | 483 | 216 | 132 | 52 | 12 | 1,731 | 72 | — | 133 | 111 | 3 | — | 61 | 149 | 2 | 33 | 64 | 18 | 10 | 14 | 4 | 4 | 1 | 96 | 1 | 33 | — | — | 3 | 4 | 2 | 1 | 1 | 45 | 7 | 31 |
| McMullen | 370 | 70 | 8 | 7 | 27 | 395 | 7 | — | 78 | 77 | 3 | — | 53 | 7 | — | — | 3 | 3 | 2 | 2 | 3 | 3 | — | 13 | — | 2 | 77 | — | 7 | — | — | — | — | 2 | — | 23 |
| Medina | 1,506 | 351 | 779 | 29 | 27 | 2,777 | 54 | 317 | 209 | 196 | 6 | — | 20 | 75 | — | 21 | 38 | 10 | 7 | 9 | 6 | 7 | 53 | 29 | 1 | 3 | 43 | — | 8 | 10 | 6 | 1 | — | 25 | 3 | 31 |
| Menard | 1,009 | 503 | 30 | 1 | 3 | 812 | 2 | — | 6 | 6 | 1 | — | — | 11 | — | 1 | 4 | 2 | 2 | 2 | 3 | 1 | 13 | 3 | — | — | 29 | 3 | 3 | 1 | 1 | 2 | 2 | 1 | — | 28 |
| Midland | 766 | 346 | 35 | 19 | 21 | 14,884 | 45 | 26 | 7 | 2 | — | — | 3 | 162 | — | 2 | 36 | 6 | 3 | 5 | — | — | 2 | — | — | 73 | 460 | 1 | 3 | 3 | 2 | — | — | 7 | 1 | 26 |
| Milam | 483 | 196 | 162 | 55 | 14 | 1,212 | 9 | 2 | 36 | 34 | 2 | — | 5 | 36 | — | 11 | 7 | 10 | 4 | 9 | 5 | 3 | 10 | 32 | — | 7 | 170 | 1 | 9 | 5 | 3 | 4 | 1 | 8 | 2 | 32 |
| Mills | 94 | 57 | 31 | 6 | 4 | 1,005 | 2 | — | 7 | 7 | 1 | — | 2 | 16 | — | 2 | 5 | 3 | 2 | 2 | 1 | 1 | — | 5 | — | 1 | — | 3 | 3 | — | — | 2 | 2 | 2 | 1 | 27 |
| Mitchell | 808 | 218 | 169 | 9 | 4 | 1,936 | 4 | — | 25 | 25 | 2 | — | — | 35 | — | 3 | 2 | 3 | 2 | 1 | 2 | 4 | 3 | 10 | 2 | 5 | 1,246 | — | 1 | — | — | — | — | 4 | 1 | 26 |
| Montague | 631 | 409 | 416 | 55 | 42 | 3,167 | 7 | 2 | 20 | 17 | — | — | 7 | 43 | 1 | 6 | 13 | 5 | 5 | 5 | — | 2 | 9 | 6 | 2 | 7 | 370 | — | 1 | 3 | 2 | — | — | 10 | 1 | 29 |
| Montgomery | 1,101 | 251 | 401 | 131 | 111 | 13,820 | 380 | 519 | 338 | 300 | 12 | 9 | 41 | 913 | 13 | 151 | 322 | 247 | 166 | 221 | 21 | 10 | — | 141 | 1 | 68 | 89 | — | 1 | 266 | 165 | 4 | 3 | 297 | 19 | 33 |
| Moore | 609 | 255 | 498 | 23 | 6 | 2,761 | 19 | 6 | 38 | 30 | 1 | — | — | 61 | 1 | 3 | 11 | 15 | 5 | 15 | 1 | 1 | — | 6 | — | 13 | 47 | 2 | 2 | — | — | — | — | 5 | 1 | 27 |
| Morris | 171 | 67 | 18 | 1 | — | 297 | 4 | — | 50 | 46 | 2 | — | 12 | 14 | — | 4 | 3 | 8 | 6 | 8 | 2 | 1 | 2 | 36 | — | 6 | 1 | 2 | 3 | 1 | 1 | — | — | 6 | 2 | 28 |
| Motley | 513 | 234 | 45 | 2 | 6 | 361 | 3 | — | 3 | 1 | — | — | 11 | 13 | — | 1 | 3 | — | — | — | — | — | 18 | 1 | — | — | 9 | 3 | 4 | 1 | 1 | — | — | 3 | — | 21 |
| Nacogdoches | 498 | 350 | 170 | 42 | 15 | 2,481 | 20 | 1 | 58 | 55 | 3 | — | — | 98 | — | 11 | 15 | 9 | 8 | 7 | 4 | 1 | 8 | 42 | 1 | 11 | 20 | 3 | 4 | 3 | 3 | 2 | 2 | 16 | 3 | 32 |
| Navarro | 268 | 166 | 5 | 2 | 1 | 551 | 3 | — | 112 | 108 | 3 | — | 48 | 22 | — | 16 | 2 | 15 | 13 | 14 | 3 | 3 | — | 97 | 3 | 9 | 93 | 3 | 8 | 4 | 1 | — | — | 20 | 1 | 29 |
| Newton | 371 | 152 | 18 | 3 | 1 | 1,106 | 12 | 5 | 53 | 48 | 4 | — | 10 | 28 | — | 5 | 10 | 6 | 5 | 5 | 7 | 9 | 2 | 27 | — | 1 | 43 | — | 2 | 1 | 1 | — | — | 8 | — | 28 |
| Nolan | 514 | 96 | 148 | 8 | 17 | 1,478 | 7 | — | 4 | 3 | — | — | — | 67 | — | 3 | 3 | 3 | 1 | 3 | — | 1 | — | 2 | 1 | 9 | 264 | — | 3 | 2 | 2 | 1 | 1 | 3 | 2 | 27 |
| Nueces | 371 | 93 | 34 | 18 | 68 | 6,936 | 9 | — | 635 | 403 | 4 | — | 23 | 16 | 1 | 6 | 3 | 106 | 80 | 75 | 5 | 11 | 1 | 328 | — | 104 | 53 | 1 | 1 | 8 | 8 | 2 | 2 | 11 | 4 | 32 |
| Ochiltree | 234 | 132 | 161 | 20 | 7 | 1,542 | 6 | 12 | 7 | 7 | — | — | — | 21 | — | 2 | 6 | — | — | — | — | — | 1 | 1 | — | 4 | 111 | 1 | 1 | — | — | — | — | 3 | 1 | 21 |
| Oldham | 340 | 85 | 114 | 13 | 1 | 370 | 9 | 1 | 7 | 7 | — | — | — | 10 | — | 1 | 5 | — | — | — | — | — | 4 | 3 | — | — | 21 | 2 | 2 | 1 | 1 | — | — | 3 | — | 21 |
| Orange | 530 | 334 | 48 | 15 | 4 | 2,553 | 77 | 205 | 436 | 427 | 2 | — | 5 | 86 | — | 11 | 45 | 49 | 43 | 24 | 13 | 11 | — | 112 | — | 24 | 29 | — | 1 | 5 | 5 | — | — | 20 | 4 | 28 |
| Palo Pinto | 83 | 50 | 33 | 2 | — | 1,643 | 5 | — | 57 | 52 | 2 | — | — | 25 | 1 | 13 | 4 | 22 | 12 | 9 | 4 | 3 | — | 36 | 2 | 13 | 125 | — | 1 | 7 | 5 | — | — | 11 | 5 | 27 |
| Panola | 171 | 100 | 110 | 8 | 3 | 3,674 | 25 | 4 | 36 | 30 | 1 | — | 3 | 53 | — | 9 | 21 | 8 | 7 | 6 | 2 | 2 | — | 18 | 1 | 18 | 165 | 1 | 1 | 1 | 1 | — | — | 19 | 1 | 30 |
| Parker | 765 | 300 | 352 | 85 | 45 | 15,286 | 89 | 15 | 60 | 51 | 4 | — | 33 | 314 | 6 | 30 | 78 | 31 | 18 | 28 | 5 | 4 | 4 | 44 | 2 | 31 | 29 | — | 1 | 8 | 4 | 1 | 1 | 68 | 8 | 33 |
| Parmer | 412 | 257 | 330 | 33 | 11 | 1,258 | 9 | 22 | 3 | 3 | — | — | — | 63 | 1 | 3 | 6 | — | — | — | — | — | — | — | — | 5 | — | — | 2 | — | — | — | — | 3 | — | 17 |
| Pecos | 899 | 416 | 276 | 61 | 134 | 972 | 28 | 61 | 90 | 88 | 3 | — | 145 | 35 | — | 5 | 11 | — | — | — | 2 | 2 | 24 | 15 | — | 12 | 899 | 8 | 10 | 3 | 3 | — | — | 5 | 1 | 27 |
| Polk | 878 | 275 | 101 | 34 | 21 | 2,099 | 85 | 4 | 102 | 94 | 3 | 1 | 11 | 178 | 1 | 48 | 75 | 35 | 30 | 31 | 4 | 3 | 9 | 38 | 1 | 6 | 50 | — | 2 | 2 | 2 | — | — | 56 | 18 | 32 |
| Potter | 364 | 113 | 161 | 38 | 29 | 3,660 | 24 | — | 42 | 39 | 2 | — | 1 | 46 | — | 2 | 14 | 16 | 3 | 14 | 2 | 1 | 2 | 21 | — | 21 | 21 | 4 | 2 | 2 | — | — | — | 2 | 1 | 28 |
| Presidio | 810 | 258 | 249 | 43 | 35 | 260 | 8 | 7 | 30 | 29 | — | — | — | 19 | — | 4 | 7 | 2 | 1 | 2 | 1 | 6 | 56 | 13 | — | — | — | — | 2 | 1 | 1 | — | — | 4 | 1 | 25 |
| Rains | 69 | 42 | 55 | — | — | 202 | 4 | — | 26 | 25 | — | — | 15 | 19 | — | 3 | — | 10 | 9 | 9 | — | 1 | — | 13 | — | 1 | 1 | 1 | 2 | 1 | — | — | — | 7 | 3 | 22 |
| Randall | 1,548 | 223 | 1,020 | 40 | 9 | 7,026 | 20 | 8 | 18 | 16 | 1 | — | — | 167 | — | 4 | 31 | 6 | 2 | 5 | 1 | 1 | 1 | 21 | — | 12 | — | 2 | 2 | 2 | 1 | — | — | 7 | 1 | 28 |
| Reagan | 1,134 | 406 | 133 | 11 | 27 | 3,000 | 6 | — | 2 | 1 | — | — | 130 | 39 | — | 1 | 1 | 1 | 1 | 1 | — | — | — | — | — | 12 | 266 | 2 | 2 | 1 | 1 | — | — | 1 | — | 23 |
| Real | 100 | 48 | 12 | 2 | 7 | 783 | 8 | 4 | 16 | 15 | — | — | — | 30 | — | 4 | 11 | — | — | — | 1 | 1 | 31 | 11 | — | — | — | 1 | 2 | — | — | 1 | 1 | 8 | — | 22 |
| Red River | 268 | 119 | 150 | 5 | 3 | 249 | 8 | — | 23 | 19 | 1 | — | 94 | 17 | — | 5 | 3 | 7 | 5 | 6 | 1 | 1 | 2 | 16 | — | 1 | 23 | — | 6 | 1 | 1 | — | — | 8 | 1 | 28 |
| Reeves | 890 | 467 | 434 | 109 | 142 | 2,058 | 9 | 2 | 22 | 19 | 5 | — | 239 | 39 | — | 3 | 2 | 11 | 4 | 6 | 2 | 5 | 15 | 13 | — | 13 | 701 | 3 | 6 | 3 | 2 | — | — | 4 | 1 | 30 |
| Refugio | 414 | 186 | 27 | 10 | 7 | 1,227 | 6 | — | 185 | 160 | 4 | — | 14 | 18 | — | 3 | 6 | 6 | 4 | 6 | 5 | 3 | 1 | 35 | — | 20 | 313 | 1 | 1 | 4 | 3 | 1 | 1 | 5 | 1 | 31 |
| Roberts | 339 | 106 | 159 | 33 | 23 | 763 | 11 | 8 | 6 | 6 | — | — | — | 32 | — | 1 | 2 | 1 | 1 | 1 | — | — | 2 | 1 | — | 4 | 39 | 1 | 1 | — | — | — | — | 1 | — | 23 |
| Robertson | 949 | 356 | 150 | 125 | 50 | 2,283 | 24 | 3 | 29 | 28 | 1 | — | 2 | 44 | 1 | 8 | 12 | 15 | 14 | 13 | 3 | 2 | 11 | 24 | 1 | 4 | 14 | 1 | 8 | — | — | 1 | 1 | 11 | — | 31 |
| Rockwall | 12 | 8 | 9 | 2 | 1 | 290 | 1 | — | 26 | 26 | 1 | — | — | — | — | 7 | — | 8 | 5 | 8 | 1 | — | — | 18 | — | 7 | — | — | 3 | 13 | 10 | — | — | 5 | 2 | 22 |
| Runnels | 387 | 268 | 59 | 36 | 49 | 1,149 | 4 | — | 42 | 39 | 2 | — | 7 | 19 | — | 4 | 1 | — | — | — | 2 | 2 | 2 | 34 | — | 12 | 63 | — | 1 | 1 | 1 | 1 | 1 | 5 | 2 | 27 |
| Rusk | 623 | 141 | 265 | 178 | 158 | 3,409 | 42 | — | 81 | 75 | 1 | — | 2 | 107 | — | 19 | 35 | 13 | 10 | 10 | 1 | 3 | 4 | 47 | 3 | 17 | 212 | 3 | 2 | 2 | 2 | 1 | 1 | 29 | 1 | 32 |
| Sabine | 212 | 146 | 8 | 4 | 2 | 446 | 10 | 1 | 29 | 26 | — | 1 | 3 | 23 | — | 4 | 10 | 13 | 11 | 13 | 2 | — | 6 | 19 | — | 1 | 4 | 3 | 4 | 2 | 1 | — | — | 11 | 2 | 29 |
| San Augustine | 196 | 152 | 12 | 3 | 2 | 913 | 16 | 1 | 43 | 39 | 1 | — | 1 | 27 | — | 6 | 12 | 6 | 3 | 5 | 1 | 2 | 9 | 23 | — | 1 | 19 | 3 | 3 | — | — | 1 | 1 | 15 | 1 | 30 |
| San Jacinto | 525 | 187 | 42 | 16 | 12 | 1,724 | 41 | 12 | 54 | 51 | 1 | 1 | 10 | 115 | 2 | 22 | 33 | 11 | 11 | 10 | 4 | 1 | 14 | 28 | — | 3 | 17 | — | 1 | 5 | 5 | 1 | 1 | 30 | 9 | 33 |
| San Patricio | 482 | 191 | 127 | 14 | 107 | 2,999 | 10 | — | 101 | 91 | 1 | — | 25 | 23 | 4 | 9 | 8 | 50 | 32 | 26 | 2 | 5 | 1 | 27 | — | 46 | 73 | — | 1 | 5 | 5 | 2 | 2 | 12 | 3 | 31 |
| San Saba | 507 | 228 | 221 | 9 | 6 | 912 | 8 | — | 10 | 8 | 1 | — | — | 22 | 1 | 4 | 8 | 1 | 1 | 1 | 1 | 1 | 83 | 12 | — | 1 | — | 2 | 3 | — | — | 1 | 1 | 3 | — | 27 |
| Schleicher | 1,222 | 554 | 69 | 6 | 15 | 613 | 5 | — | 1 | 1 | — | — | — | 6 | — | 1 | 3 | 1 | 1 | 1 | — | — | 1 | — | — | 1 | 60 | 1 | 2 | — | — | — | — | 1 | 1 | 22 |
| Scurry | 320 | 116 | 174 | 4 | 2 | 1,414 | 12 | — | 39 | 37 | 2 | — | 1 | 11 | — | 4 | 5 | 1 | 1 | 1 | 2 | 3 | 7 | 14 | 1 | 21 | 1,719 | — | 1 | 1 | 1 | — | — | 3 | 1 | 29 |
| Shackelford | 139 | 88 | 21 | — | — | 71 | — | — | 23 | 23 | 4 | — | — | 2 | — | 3 | — | 1 | 1 | 1 | 4 | 2 | 5 | 7 | — | 2 | 357 | — | — | — | — | — | — | 3 | 2 | 20 |
| Shelby | 147 | 106 | 77 | 33 | 4 | 1,737 | 22 | 3 | 21 | 19 | 3 | — | — | 57 | — | 8 | 16 | 11 | 11 | 9 | 3 | — | 2 | 17 | — | 7 | 68 | 3 | 1 | 2 | 1 | 1 | 1 | 18 | 1 | 30 |
| Sherman | 450 | 172 | 353 | 49 | 19 | 3,493 | 5 | 8 | 10 | 9 | — | — | — | 7 | — | 2 | 2 | — | — | — | — | — | 1 | 1 | — | — | 16 | 2 | 2 | — | — | — | — | 3 | — | 19 |
| Smith | 627 | 250 | 257 | 37 | 27 | 3,972 | 49 | — | 73 | 64 | — | — | — | 214 | — | 27 | 50 | 27 | 21 | 25 | — | — | 8 | 55 | 1 | 37 | 91 | 3 | 2 | 4 | 3 | — | — | 29 | 4 | 26 |
| Somervell | 148 | 42 | 100 | 7 | 3 | 679 | 14 | 1 | 25 | 13 | 2 | — | 8 | 30 | — | 2 | 23 | 16 | 9 | 16 | 2 | 3 | 3 | 19 | 1 | 2 | 5 | — | 1 | 1 | 1 | — | — | 5 | 2 | 30 |
| Starr | 567 | 209 | 435 | 16 | 30 | 1,196 | 6 | — | 20 | 20 | — | — | 530 | 15 | — | 4 | 2 | 4 | 4 | 4 | 1 | 4 | — | 23 | 1 | 18 | 65 | — | 3 | 1 | — | — | — | 7 | 3 | 26 |
| Stephens | 395 | 286 | 146 | — | — | 275 | — | — | 54 | 54 | 3 | — | — | 2 | — | 2 | — | 2 | 1 | 2 | 3 | 3 | 4 | 26 | 1 | 7 | 757 | — | — | — | — | — | — | 5 | 2 | 21 |
| Sterling | 551 | 299 | 14 | 22 | 77 | 424 | 2 | — | 6 | 4 | 2 | — | — | 4 | — | 1 | 2 | — | — | — | 2 | 1 | 10 | 3 | — | 3 | 111 | 1 | 3 | — | — | — | — | 1 | — | 22 |
| Stonewall | 76 | 44 | 26 | 4 | 4 | 341 | 2 | — | 34 | 32 | 2 | — | 25 | 2 | — | 3 | — | — | — | — | 2 | 2 | 4 | 7 | — | 5 | 385 | — | 2 | 2 | 1 | — | — | 3 | — | 23 |
| Sutton | 643 | 317 | 57 | 16 | 17 | 756 | 3 | — | 3 | 3 | — | — | — | 11 | — | 1 | 5 | 2 | 2 | 2 | — | — | 2 | 2 | — | 5 | 30 | 1 | 1 | — | — | 1 | 1 | 1 | — | 24 |
| Swisher | 1,409 | 137 | 489 | 26 | 2 | 630 | 3 | 7 | 3 | 2 | — | — | — | 17 | — | 1 | 2 | 1 | — | 1 | — | — | — | — | — | 11 | — | — | 2 | — | — | — | — | 2 | — | 18 |
| Tarrant | 987 | 535 | 199 | 33 | 15 | 22,456 | 104 | 119 | 473 | 327 | 10 | — | 67 | 402 | 1 | 42 | 92 | 26 | 19 | 18 | 12 | 10 | 2 | 332 | 5 | 238 | 15 | — | 2 | 16 | 13 | 2 | 2 | 63 | 18 | 33 |
| Taylor | 557 | 320 | 13 | 1 | 1 | 1,799 | 7 | — | 70 | 62 | 3 | — | — | 8 | — | 9 | 4 | 3 | 3 | 3 | 4 | 2 | 5 | 68 | 1 | 19 | 123 | 1 | 3 | 3 | 3 | 1 | 1 | 10 | 2 | 31 |
| Terrell | 154 | 87 | 25 | 6 | 6 | 113 | 3 | — | 17 | 17 | 2 | — | 2 | 21 | — | — | 1 | — | — | — | 2 | 2 | 13 | 26 | — | — | 2 | 1 | 1 | 1 | 1 | — | — | 1 | — | 23 |
| Terry | 452 | 225 | 102 | 29 | 1 | 4,397 | 5 | 14 | 25 | 24 | — | — | — | 29 | — | 2 | 3 | — | — | — | — | — | 3 | — | — | 5 | 589 | — | 2 | — | — | — | — | 3 | 2 | 19 |
| Throckmorton | 155 | 125 | 3 | — | — | 86 | 2 | — | 11 | 9 | 1 | — | — | — | — | — | — | 1 | 1 | 1 | 1 | — | 2 | 5 | — | 1 | 269 | — | 1 | 1 | 1 | — | — | 1 | — | 20 |
| Titus | 523 | 80 | 11 | 1 | 1 | 663 | 6 | — | 64 | 63 | 2 | — | 20 | 5 | — | 5 | 2 | 12 | 7 | 11 | 2 | 3 | 3 | 51 | 2 | 9 | 44 | 2 | 3 | 2 | 2 | — | — | 3 | 1 | 30 |
| Tom Green | 1,170 | 231 | 288 | 51 | 124 | 5,515 | 24 | 27 | 99 | 93 | 10 | — | 33 | 96 | — | 3 | 16 | 1 | — | 1 | 10 | 10 | 14 | 53 | 3 | 22 | 119 | — | 3 | 5 | 5 | 1 | 1 | 12 | 2 | 31 |
| Travis | 1,526 | 1,012 | 447 | 91 | 61 | 12,094 | 76 | 128 | 496 | 389 | 29 | — | 26 | 252 | 19 | 66 | 54 | 48 | 23 | 42 | 29 | 27 | 110 | 346 | 2 | 85 | 2 | 1 | 9 | 115 | 80 | 2 | 1 | 83 | 14 | 34 |
| Trinity | 106 | 44 | 53 | 11 | 7 | 418 | 27 | — | 23 | 18 | — | — | 6 | 68 | 1 | 10 | 16 | 12 | 11 | 11 | 1 | — | 1 | 15 | — | — | 3 | 3 | 5 | 1 | 1 | — | — | 15 | 5 | 27 |
| Tyler | 599 | 86 | 36 | 5 | 4 | 1,738 | 23 | 1 | 47 | 44 | 1 | — | 20 | 58 | — | 14 | 20 | 4 | 4 | 4 | 1 | 2 | 2 | 15 | 1 | 4 | 32 | — | 2 | 2 | 2 | — | — | 16 | — | 29 |
| Upshur | 221 | 106 | 92 | 22 | 18 | 1,301 | 20 | — | 54 | 49 | 2 | — | 9 | 97 | — | 5 | 13 | 10 | 9 | 9 | 2 | 2 | 1 | 36 | — | 8 | 46 | 3 | 2 | 2 | 2 | — | — | 9 | — | 28 |
| Upton | 688 | 223 | 133 | 56 | 308 | 2,237 | 9 | — | — | — | — | — | 3 | 23 | — | 1 | 3 | — | — | — | — | — | — | — | — | 10 | 689 | 1 | 3 | 1 | 1 | — | — | 2 | — | 18 |
| Uvalde | 660 | 218 | 346 | 22 | 33 | 2,073 | 24 | 257 | 238 | 209 | 9 | — | 28 | 67 | 2 | 7 | 19 | 7 | 3 | 4 | 12 | 11 | 27 | 38 | — | 1 | — | 2 | 7 | — | — | — | — | 9 | 1 | 28 |
| Val Verde | 674 | 327 | 243 | 17 | 26 | 1,388 | 23 | 2 | 73 | 70 | 3 | — | — | 50 | — | 5 | 34 | 4 | 3 | 4 | 4 | 13 | 28 | 69 | 1 | 3 | 11 | 1 | 1 | 1 | 1 | — | — | 8 | 1 | 30 |
| Van Zandt | 399 | 190 | 140 | 12 | 7 | 2,682 | 29 | 4 | 76 | 72 | 2 | — | 10 | 101 | — | 18 | 18 | 13 | 9 | 12 | 4 | — | 1 | 26 | 1 | 9 | 44 | 2 | 2 | 1 | — | 1 | 1 | 16 | 4 | 31 |
| Victoria | 404 | 133 | 254 | 28 | 26 | 4,835 | 23 | 1 | 34 | 29 | 4 | 1 | 16 | 88 | — | 3 | 37 | 24 | 20 | 21 | 6 | 6 | 1 | 28 | 1 | 22 | 127 | 1 | 1 | 6 | 6 | 2 | 1 | 7 | 2 | 34 |
| Walker | 209 | 113 | 68 | 8 | 2 | 1,963 | 40 | 17 | 34 | 27 | 2 | 1 | 34 | 89 | — | 11 | 31 | 20 | 12 | 18 | 8 | 3 | 1 | 16 | — | 8 | 11 | — | 7 | 8 | 3 | 2 | 1 | 19 | 2 | 32 |
| Waller | 429 | 129 | 42 | 25 | 5 | 3,873 | 48 | 88 | 58 | 51 | — | 6 | 10 | 116 | 4 | 11 | 49 | 68 | 21 | 53 | — | 2 | — | 11 | — | 6 | 49 | — | 2 | 60 | 21 | 2 | 2 | 24 | 1 | 30 |
| Ward | 816 | 491 | 441 | 33 | 325 | 1,357 | 23 | — | 6 | 3 | — | — | 19 | 138 | — | 3 | 6 | — | — | — | — | 1 | — | 2 | — | 17 | 1,198 | 4 | 4 | 2 | 2 | — | — | 6 | 1 | 23 |
| Washington | 504 | 250 | 63 | 29 | 12 | 4,260 | 20 | — | 177 | 174 | 2 | 1 | 29 | 44 | — | 10 | 20 | 6 | 3 | 6 | 4 | 2 | 5 | 19 | — | 5 | 7 | — | 6 | 1 | 1 | 1 | 1 | 9 | 2 | 31 |
| Webb | 340 | 129 | 142 | 30 | 25 | 3,402 | 10 | 114 | 59 | 58 | 3 | — | 98 | 29 | — | 3 | 10 | 18 | 8 | 15 | 5 | 9 | 6 | 61 | — | 17 | 86 | 1 | 5 | 4 | 1 | — | — | 7 | 2 | 30 |
| Wharton | 1,058 | 259 | 103 | 15 | 5 | 3,641 | 32 | — | 117 | 110 | 3 | 4 | 24 | 71 | — | 4 | 34 | 16 | 10 | 14 | 5 | 4 | — | 47 | — | 13 | 134 | 1 | 1 | 7 | 5 | 3 | 3 | 11 | 1 | 31 |
| Wheeler | 712 | 229 | 160 | 49 | 32 | 1,476 | 8 | 16 | 18 | 16 | 2 | — | 3 | 28 | — | 1 | 6 | 1 | 1 | 1 | 2 | 2 | 36 | 11 | — | 7 | 100 | 1 | 2 | 1 | — | — | — | 3 | — | 28 |
| Wichita | 175 | 37 | 41 | 6 | 4 | 2,153 | 3 | — | 48 | 40 | 3 | — | — | 134 | — | 6 | 1 | 7 | 7 | 6 | 4 | 6 | 3 | 35 | 1 | 34 | 1,426 | — | 1 | 1 | 1 | — | — | 8 | 2 | 28 |
| Wilbarger | 1,005 | 539 | 52 | 4 | — | 808 | 6 | 3 | 14 | 12 | 1 | — | — | 50 | — | 7 | 3 | 8 | 5 | 5 | 1 | 1 | 14 | 7 | — | 4 | 248 | — | 2 | — | — | — | — | 5 | 1 | 25 |
| Willacy | 87 | 61 | 64 | 12 | 10 | 231 | 3 | — | 66 | 31 | — | — | 175 | 7 | — | 4 | — | 6 | 4 | 6 | — | — | — | 23 | — | 4 | 39 | 1 | 1 | 5 | 5 | 1 | 1 | 4 | 1 | 26 |
| Williamson | 789 | 474 | 470 | 46 | 15 | 4,510 | 56 | 128 | 224 | 175 | 10 | — | 28 | 136 | 4 | 27 | 32 | 72 | 18 | 61 | 19 | 16 | 34 | 100 | 2 | 20 | 4 | 3 | 9 | 110 | 82 | 3 | 1 | 27 | 5 | 34 |
| Wilson | 529 | 193 | 297 | 63 | 246 | 2,572 | 26 | 25 | 60 | 54 | 2 | — | 206 | 73 | — | 14 | 19 | 8 | 5 | 6 | 2 | 2 | 15 | 31 | — | 2 | 67 | — | 4 | 1 | — | 1 | 1 | 13 | 1 | 30 |
| Winkler | 438 | 306 | 221 | 65 | 89 | 1,078 | 22 | 1 | 1 | — | — | — | 36 | 97 | — | 2 | 4 | — | — | — | — | — | 2 | — | — | 17 | 793 | 4 | 5 | — | — | — | — | 2 | 1 | 20 |
| Wise | 354 | 165 | 227 | 48 | 21 | 7,557 | 43 | 7 | 51 | 46 | 3 | — | 21 | 130 | 7 | 17 | 35 | 23 | 15 | 19 | 4 | 3 | — | 31 | 1 | 11 | 77 | — | 1 | 13 | 12 | 1 | 1 | 36 | 1 | 32 |
| Wood | 451 | 213 | 219 | 14 | 12 | 1,646 | 25 | — | 102 | 96 | 3 | — | 5 | 128 | 1 | 14 | 23 | 19 | 19 | 19 | 3 | 4 | 6 | 46 | 1 | 18 | 188 | 3 | 2 | 3 | 3 | — | — | 11 | 1 | 31 |
| Yoakum | 229 | 97 | 49 | 10 | — | 3,573 | 4 | 4 | 28 | 25 | — | — | — | 33 | — | 2 | 4 | — | — | — | — | — | — | — | — | 18 | 2,700 | — | 2 | — | — | — | — | 2 | — | 16 |
| Young | 482 | 466 | 407 | — | — | 843 | 1 | — | 22 | 20 | 2 | — | — | 3 | — | 6 | 1 | 4 | 4 | 4 | 2 | 2 | 2 | 13 | 1 | 2 | 523 | — | 1 | 1 | 1 | — | — | 5 | 2 | 26 |
| Zapata | 91 | 45 | 63 | 2 | 1 | 214 | — | — | 15 | 14 | — | — | 28 | 3 | — | 5 | — | 2 | 2 | 2 | — | — | 1 | 10 | — | 1 | 39 | — | 2 | 2 | 2 | — | — | 5 | 1 | 23 |
| Zavala | 764 | 237 | 470 | 24 | 18 | 652 | 6 | 2 | 21 | 17 | — | — | 49 | 14 | — | 3 | 4 | 2 | 2 | 2 | 1 | 1 | — | 11 | — | 1 | 39 | — | 2 | 1 | 1 | — | — | 4 | 1 | 27 |
