# Water data coverage by county

Generated 2026-09-16 by `platform/bulk/build_water_county_coverage.py` from the stores under `data/water/` (and the GWDB parquet). Counts are records held per county — by the store's county field, the county polygon a point falls in (Census TIGER boundaries), or the county keys a planning record names. A zero is an absence of records, never a finding about water. Statewide stores that cover every county by construction are listed, not counted.

## Datasets

| dataset | store | county by | counties with a record | records |
|---|---|---|---|---|
| GWDB observation wells | `gwdb/wells.parquet` | county field | 254 of 254 | 143,246 |
| GWDB wells with chemistry | `gwdb/wells.parquet` | county field | 254 of 254 | 58,650 |
| GWDB wells with a construction record | `gwdb_construction.json` | county field | 254 of 254 | 45,365 |
| GWDB wells with a driller's log | `gwdb_lithology.json` | county field | 244 of 254 | 7,159 |
| BRACS salinity records | `bracs.json` | county field, else point | 181 of 254 | 8,269 |
| PWS source wells and intakes | `pws_sources.json` | point | 252 of 254 | 19,119 |
| systems reporting restrictions | `pws_restrictions.json` | county field | 57 of 254 | 168 |
| systems with a water loss audit | `water_loss.json` | county field (latest audit) | 245 of 254 | 2,706 |
| systems with a capture zone | `overlays/capture_zones.geojson` | zone bbox centre | 240 of 254 | 5,728 |
| TCEQ outfalls | `outfalls.json` | county field | 215 of 254 | 4,626 |
| outfalls with FY reported flow | `dmr_flows.json via outfalls` | county field | 203 of 254 | 3,015 |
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

Statewide by construction: State water plan 2022 and 2027 (county tables); Water use survey estimates by county and category (2000 onward); Groundwater pumpage estimates by county, aquifer and category (1980 onward); Drought Monitor (county shares, weekly); NOAA Atlas 14 design storms (grid); CCN release screening (county rules); Rainfall normals, evaporation quads, planning areas (overlays).

Not counted: water rights (no location in the store; joined by basin and watermaster area at render time), impaired segments (basin-scoped geometry), capture-zone and service-area polygons beyond the system count above.

## Reading the gaps

The counties with the fewest datasets are largely High Plains and Trans-Pecos counties with no gauged perennial stream, no monitored reservoir and few permitted dischargers: an absence of records that mostly reflects an absence of the thing recorded, not a gap in acquisition. The DFC column counts only statements that name the county; district-scoped and GMA-wide statements reach every county in the district or area at render time through `dfc.for_parcel`, so a dash there is not an absent DFC. Restrictions are a self-reported list. The acquisition queue in `water-coverage.md` is what remains to pull; this page is where a pull would land.

## Counties with the fewest datasets

| county | datasets with a record (of 21) | missing |
|---|---|---|
| Castro | 9 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Bailey | 10 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Cochran | 10 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Floyd | 10 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Lamb | 10 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Parmer | 10 | BRACS salinity records, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Yoakum | 10 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Dallam | 11 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells |
| Dickens | 11 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, groundwater contamination cases, adopted DFC records naming the county |
| Glasscock | 11 | systems reporting restrictions, systems with a water loss audit, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs |
| Hockley | 11 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Lynn | 11 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Swisher | 11 | BRACS salinity records, systems reporting restrictions, outfalls with FY reported flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Terry | 11 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Brooks | 12 | systems reporting restrictions, systems with a water loss audit, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, USGS springs, monitored reservoirs, adopted DFC records naming the county |
| Kent | 12 | systems reporting restrictions, systems with a water loss audit, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, adopted DFC records naming the county |
| Martin | 12 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Oldham | 12 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, groundwater contamination cases |
| Rockwall | 12 | BRACS salinity records, PWS source wells and intakes, systems reporting restrictions, systems with a capture zone, NWS flood-stage gauges, USGS springs, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Sherman | 12 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, groundwater contamination cases |
| Throckmorton | 12 | GWDB wells with a driller's log, BRACS salinity records, PWS source wells and intakes, systems reporting restrictions, systems with a water loss audit, systems with a capture zone, NWS flood-stage gauges, monitored reservoirs, adopted DFC records naming the county |
| Upton | 12 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs |
| Armstrong | 13 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, monitored reservoirs, groundwater contamination cases, RRC disposal wells |
| Borden | 13 | BRACS salinity records, systems reporting restrictions, systems with a capture zone, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, monitored reservoirs, adopted DFC records naming the county |
| Carson | 13 | BRACS salinity records, systems reporting restrictions, outfalls with FY reported flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs |

## Matrix (254 counties)

| county | GWDB observation wells | GWDB wells with chemistry | GWDB wells with a construction record | GWDB wells with a driller's log | BRACS salinity records | PWS source wells and intakes | systems reporting restrictions | systems with a water loss audit | systems with a capture zone | TCEQ outfalls | outfalls with FY reported flow | outfalls with a design flow | USGS stream gauges | NWS flood-stage gauges | USGS springs | TCEQ SWQM stations | monitored reservoirs | groundwater contamination cases | RRC disposal wells | adopted DFC records naming the county | TERS county rows | datasets |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Anderson | 503 | 238 | 262 | 32 | — | 86 | — | 12 | 25 | 13 | 11 | 12 | 3 | 1 | 3 | 50 | 1 | 8 | 166 | 3 | 3 | 19 |
| Andrews | 287 | 183 | 126 | 6 | 20 | 47 | — | 1 | 4 | 5 | 1 | 5 | — | — | 1 | — | — | 18 | 2,920 | — | 4 | 15 |
| Angelina | 385 | 220 | 212 | 51 | 6 | 111 | — | 14 | 27 | 18 | 12 | 12 | 3 | 4 | 2 | 74 | — | 24 | 4 | 3 | 5 | 19 |
| Aransas | 269 | 105 | 79 | 5 | 7 | 22 | 3 | 6 | 11 | 6 | 3 | 4 | — | 2 | — | 141 | — | 8 | 8 | 1 | 1 | 18 |
| Archer | 223 | 206 | 3 | — | — | 8 | — | 5 | — | 7 | 5 | 6 | 2 | 4 | 2 | 7 | 1 | 3 | 570 | — | 1 | 16 |
| Armstrong | 507 | 101 | 197 | 33 | — | 13 | — | 2 | 3 | — | — | — | 1 | 1 | 1 | 1 | — | — | — | 4 | 2 | 13 |
| Atascosa | 1,139 | 378 | 143 | 81 | 131 | 53 | — | 8 | 9 | 19 | 10 | 14 | 2 | 2 | — | 22 | — | 7 | 111 | — | 6 | 17 |
| Austin | 324 | 107 | 120 | 24 | 18 | 73 | — | 17 | 30 | 21 | 6 | 17 | 3 | 3 | 1 | 27 | — | 8 | 27 | — | 3 | 18 |
| Bailey | 604 | 242 | 391 | 32 | — | 169 | — | 1 | 4 | — | — | — | — | — | 1 | — | — | 1 | — | — | 2 | 10 |
| Bandera | 510 | 141 | 284 | 69 | 8 | 111 | 1 | 13 | 55 | 2 | 1 | 2 | 7 | 7 | 33 | 19 | — | — | — | 1 | 2 | 18 |
| Bastrop | 862 | 279 | 198 | 100 | 142 | 81 | — | 10 | 11 | 32 | 13 | 31 | 2 | 4 | 2 | 43 | — | 2 | 18 | — | 9 | 18 |
| Baylor | 559 | 215 | 26 | 7 | 1 | 45 | — | 2 | 2 | 1 | 1 | 1 | 3 | 5 | 4 | 14 | 2 | 2 | 63 | 2 | 1 | 20 |
| Bee | 638 | 247 | 444 | 10 | 28 | 25 | 1 | 3 | 8 | 5 | 4 | 5 | 6 | 2 | — | 21 | — | 13 | 49 | 1 | 4 | 19 |
| Bell | 530 | 174 | 253 | 138 | 46 | 40 | 1 | 23 | 13 | 42 | 24 | 37 | 9 | 4 | 35 | 124 | 2 | 10 | — | 1 | 2 | 20 |
| Bexar | 1,699 | 629 | 697 | 115 | 42 | 467 | 4 | 22 | 88 | 60 | 38 | 55 | 28 | 21 | 62 | 358 | — | 121 | 7 | — | 7 | 19 |
| Blanco | 986 | 710 | 503 | 64 | 7 | 32 | 2 | 4 | 8 | 3 | 1 | 3 | 4 | 4 | 43 | 42 | — | 2 | — | — | 5 | 18 |
| Borden | 66 | 39 | 30 | 4 | — | 1 | — | 1 | — | — | — | — | 1 | 1 | 1 | 1 | — | 4 | 376 | — | 3 | 13 |
| Bosque | 270 | 148 | 100 | 9 | 31 | 80 | — | 17 | 33 | 12 | 11 | 12 | 3 | 4 | 5 | 38 | 1 | — | — | — | 2 | 17 |
| Bowie | 327 | 118 | 145 | 10 | 31 | 12 | — | 13 | 7 | 12 | 11 | 11 | 2 | 2 | 4 | 82 | — | 21 | 5 | 1 | 4 | 19 |
| Brazoria | 1,435 | 515 | 630 | 65 | 16 | 578 | — | 60 | 245 | 187 | 128 | 155 | 19 | 7 | 1 | 210 | — | 72 | 245 | — | 1 | 18 |
| Brazos | 730 | 229 | 79 | 44 | 24 | 60 | 1 | 6 | 13 | 28 | 19 | 28 | 5 | 3 | 2 | 60 | — | 33 | 40 | 1 | 10 | 20 |
| Brewster | 613 | 221 | 267 | 51 | 4 | 43 | 1 | 4 | 11 | 5 | 3 | 4 | 2 | 4 | 27 | 43 | — | — | — | — | 5 | 17 |
| Briscoe | 1,241 | 136 | 97 | 10 | 1 | 21 | — | 3 | 4 | — | — | — | — | 1 | 38 | 5 | 1 | — | — | 1 | 3 | 14 |
| Brooks | 478 | 125 | 279 | 15 | 22 | 16 | — | — | 4 | — | — | — | — | 1 | — | 1 | — | 23 | 42 | — | 2 | 12 |
| Brown | 1,674 | 851 | 159 | 3 | — | 13 | — | 7 | 2 | 4 | 4 | 4 | 2 | 4 | 42 | 31 | 1 | 12 | 101 | 3 | 3 | 19 |
| Burleson | 1,074 | 301 | 105 | 107 | 13 | 78 | — | 13 | 26 | 3 | 3 | 3 | 4 | 4 | 28 | 31 | 1 | 5 | 17 | 1 | 9 | 20 |
| Burnet | 535 | 193 | 256 | 82 | 4 | 145 | 6 | 32 | 53 | 5 | 1 | 4 | 2 | 6 | 22 | 57 | 3 | 4 | — | 3 | 4 | 20 |
| Caldwell | 615 | 280 | 158 | 60 | 68 | 39 | 1 | 8 | 8 | 33 | 5 | 30 | 5 | 4 | 8 | 49 | — | 7 | 118 | — | 4 | 19 |
| Calhoun | 204 | 95 | 83 | 12 | 12 | 31 | — | 6 | 11 | 54 | 44 | 47 | 2 | 5 | 2 | 217 | — | 9 | 24 | 1 | 1 | 19 |
| Callahan | 557 | 279 | 21 | 3 | 3 | 22 | — | 3 | 2 | 2 | 1 | 2 | — | — | 5 | 4 | — | 1 | 133 | — | 1 | 16 |
| Cameron | 554 | 336 | 386 | 48 | 633 | 54 | — | 19 | 5 | 51 | 34 | 34 | 9 | 4 | — | 205 | — | 36 | — | 1 | 1 | 17 |
| Camp | 145 | 51 | 29 | 2 | 1 | 31 | — | 5 | 7 | 3 | 3 | 2 | 1 | — | — | 28 | — | 2 | 49 | 2 | 2 | 17 |
| Carson | 959 | 246 | 739 | 49 | — | 93 | — | 4 | 10 | 2 | — | 1 | — | — | — | — | — | 3 | 67 | 2 | 2 | 13 |
| Cass | 307 | 137 | 59 | 14 | 17 | 42 | — | 8 | 11 | 10 | 9 | 9 | 1 | — | 1 | 50 | 1 | 5 | 35 | 3 | 2 | 19 |
| Castro | 375 | 175 | 230 | 26 | — | 32 | — | 2 | 3 | — | — | — | — | — | — | — | — | 11 | — | — | 2 | 9 |
| Chambers | 699 | 455 | 51 | 31 | 14 | 101 | — | 12 | 40 | 90 | 58 | 57 | 7 | — | — | 182 | — | 11 | 145 | — | 1 | 16 |
| Cherokee | 704 | 408 | 192 | 20 | — | 66 | — | 19 | 24 | 18 | 12 | 11 | 4 | 6 | 3 | 31 | 1 | 7 | 25 | 3 | 3 | 19 |
| Childress | 370 | 231 | 135 | 4 | 1 | 1 | 1 | 6 | — | 1 | 1 | 1 | 1 | 2 | 1 | 10 | — | 9 | 2 | 4 | 2 | 19 |
| Clay | 348 | 284 | 115 | 5 | — | 51 | — | 4 | 7 | 8 | 7 | 8 | 3 | 4 | 3 | 19 | 1 | 4 | 221 | — | 1 | 18 |
| Cochran | 275 | 134 | 105 | 27 | — | 12 | — | 1 | 5 | — | — | — | — | — | — | — | — | 9 | 1,117 | — | 2 | 10 |
| Coke | 697 | 193 | 105 | 27 | — | 27 | 2 | 3 | 5 | 1 | 1 | 1 | 2 | 4 | 12 | 29 | 2 | 6 | 142 | 1 | 3 | 20 |
| Coleman | 541 | 398 | 4 | — | — | 5 | — | 2 | — | 5 | 2 | 5 | 3 | 4 | 12 | 9 | 3 | 1 | 146 | — | 2 | 16 |
| Collin | 160 | 101 | 114 | 17 | 33 | 53 | 3 | 29 | 13 | 64 | 19 | 55 | 6 | 3 | — | 140 | 1 | 49 | — | — | 2 | 18 |
| Collingsworth | 1,483 | 456 | 326 | 33 | 4 | 13 | — | 4 | 4 | — | — | — | 1 | 1 | 77 | 8 | — | 4 | 3 | 2 | 3 | 16 |
| Colorado | 579 | 164 | 356 | 26 | 28 | 85 | — | 5 | 38 | 11 | 10 | 11 | 5 | 3 | — | 26 | — | 7 | 28 | 2 | 1 | 18 |
| Comal | 732 | 280 | 306 | 50 | 21 | 259 | 5 | 22 | 92 | 26 | 15 | 24 | 11 | 11 | 49 | 94 | 1 | 7 | — | — | 4 | 19 |
| Comanche | 1,221 | 337 | 1,017 | 24 | 8 | 8 | — | 5 | 1 | 5 | 5 | 5 | 4 | 3 | 1 | 41 | 1 | 6 | 8 | — | 1 | 19 |
| Concho | 373 | 137 | 97 | 21 | 4 | 14 | — | 3 | 4 | 1 | 1 | 1 | 1 | 1 | — | 16 | — | 2 | 70 | 1 | 4 | 18 |
| Cooke | 247 | 86 | 140 | 21 | 25 | 82 | — | 9 | 24 | 13 | 9 | 11 | 3 | 2 | 1 | 30 | 1 | 12 | 545 | — | 2 | 19 |
| Coryell | 173 | 96 | 35 | 17 | 32 | 28 | 3 | 9 | 6 | 9 | 8 | 7 | 10 | 2 | 2 | 13 | — | 3 | — | — | 1 | 18 |
| Cottle | 59 | 33 | 41 | 2 | 9 | 3 | — | 1 | 1 | — | — | — | 1 | 1 | 5 | 5 | — | — | 9 | 1 | 1 | 15 |
| Crane | 204 | 83 | 79 | 29 | 34 | 59 | — | 1 | 2 | — | — | — | — | — | — | 1 | — | 11 | 1,304 | 2 | 3 | 13 |
| Crockett | 1,665 | 820 | 57 | 3 | 104 | 13 | — | 1 | 2 | 2 | — | 2 | 1 | 1 | 5 | 6 | — | 6 | 348 | 1 | 3 | 18 |
| Crosby | 305 | 106 | 76 | 10 | — | 37 | — | 4 | 7 | 1 | — | 1 | — | 1 | 1 | 8 | 1 | 3 | 393 | — | 2 | 16 |
| Culberson | 722 | 312 | 231 | 22 | 11 | 15 | — | 1 | 8 | 1 | — | — | 1 | — | 13 | 2 | — | 2 | 163 | — | 7 | 15 |
| Dallam | 521 | 207 | 308 | 57 | — | 22 | — | 2 | 3 | — | — | — | — | — | 1 | — | — | 8 | — | 2 | 3 | 11 |
| Dallas | 501 | 256 | 96 | 14 | 43 | 70 | — | 28 | 15 | 26 | 20 | 18 | 19 | 7 | 3 | 282 | 2 | 459 | — | — | 2 | 18 |
| Dawson | 603 | 251 | 107 | 13 | — | 22 | 1 | 3 | 4 | 1 | 1 | 1 | — | — | 1 | — | — | 13 | 734 | — | 2 | 15 |
| DeWitt | 583 | 248 | 74 | 43 | 85 | 33 | — | 2 | 10 | 3 | 3 | 3 | 4 | 3 | 1 | 11 | — | 10 | 45 | 1 | 2 | 19 |
| Deaf Smith | 1,057 | 279 | 742 | 53 | — | 100 | — | 1 | 5 | 1 | 1 | 1 | 1 | 1 | 1 | 8 | — | 12 | — | — | 2 | 16 |
| Delta | 30 | 14 | 15 | — | 11 | 9 | — | 2 | 3 | 2 | 2 | 2 | 1 | 2 | — | 21 | — | 1 | — | — | 2 | 15 |
| Denton | 616 | 251 | 404 | 70 | 74 | 313 | 11 | 48 | 98 | 69 | 33 | 59 | 10 | 4 | 1 | 120 | 2 | 55 | 8 | — | 2 | 20 |
| Dickens | 612 | 133 | 36 | 5 | 16 | 14 | — | 4 | 3 | — | — | — | — | — | 10 | — | — | — | 73 | — | 3 | 11 |
| Dimmit | 553 | 207 | 312 | 13 | 45 | 26 | — | 2 | 9 | 5 | 4 | 5 | 1 | 1 | 1 | 2 | — | — | 250 | — | 1 | 17 |
| Donley | 992 | 288 | 355 | 60 | — | 22 | — | 3 | 5 | — | — | — | 1 | 2 | 53 | 15 | 1 | — | — | 1 | 2 | 14 |
| Duval | 702 | 253 | 39 | 20 | 34 | 29 | — | 3 | 8 | 3 | 2 | 3 | — | — | 1 | — | — | 1 | 219 | — | 3 | 15 |
| Eastland | 993 | 300 | 61 | 13 | 1 | 27 | — | 10 | 3 | 8 | 5 | 8 | — | 2 | 4 | 9 | 2 | 13 | 192 | — | 1 | 18 |
| Ector | 931 | 418 | 46 | 6 | 14 | 77 | — | 3 | 15 | 1 | 1 | 1 | — | — | — | — | — | 62 | 3,394 | 1 | 4 | 15 |
| Edwards | 613 | 75 | 25 | 8 | — | 4 | — | 2 | 2 | 1 | 1 | 1 | 1 | 1 | 36 | 9 | — | 1 | 18 | 1 | 1 | 18 |
| El Paso | 1,950 | 794 | 1,126 | 129 | 27 | 379 | 1 | 13 | 34 | 18 | 12 | 15 | 1 | 3 | — | 24 | — | 38 | — | — | — | 16 |
| Ellis | 384 | 210 | 88 | 46 | 40 | 95 | 1 | 18 | 27 | 42 | 19 | 30 | 5 | 3 | 1 | 42 | 2 | 13 | 4 | — | 3 | 20 |
| Erath | 570 | 214 | 156 | 29 | 15 | 92 | 1 | 6 | 26 | 6 | 5 | 6 | — | — | — | 74 | — | 6 | 10 | — | 1 | 16 |
| Falls | 243 | 64 | 22 | 38 | 11 | 21 | — | 8 | 8 | 5 | 3 | 5 | 4 | 1 | 1 | 19 | — | 2 | — | 2 | 8 | 18 |
| Fannin | 146 | 75 | 106 | 21 | 25 | 64 | — | 14 | 22 | 18 | 11 | 18 | 4 | 1 | — | 21 | 2 | 4 | — | — | 2 | 17 |
| Fayette | 899 | 348 | 145 | 39 | 155 | 59 | — | 10 | 15 | 16 | 11 | 16 | 3 | 1 | 1 | 27 | — | 5 | 34 | 1 | 12 | 19 |
| Fisher | 68 | 51 | 24 | 7 | 18 | 5 | — | 2 | 1 | — | — | — | 1 | 1 | — | 5 | — | 1 | 208 | 3 | 3 | 15 |
| Floyd | 496 | 209 | 251 | 30 | — | 19 | — | 3 | 4 | — | — | — | — | — | 45 | — | — | 3 | — | — | 3 | 10 |
| Foard | 104 | 25 | 35 | 1 | — | 2 | 1 | 2 | 1 | 1 | 1 | 1 | 1 | — | 2 | 2 | — | 1 | 34 | 2 | 2 | 18 |
| Fort Bend | 1,025 | 452 | 193 | 77 | 16 | 442 | 5 | 90 | 206 | 188 | 116 | 168 | 8 | 3 | — | 99 | — | 67 | 98 | — | 2 | 18 |
| Franklin | 147 | 48 | 15 | 1 | 14 | 13 | — | 4 | 3 | 2 | 2 | 2 | 1 | — | 4 | 29 | 1 | 2 | 39 | 1 | 2 | 19 |
| Freestone | 534 | 340 | 68 | 20 | 19 | 86 | — | 14 | 26 | 14 | 10 | 13 | 2 | — | 5 | 10 | — | 11 | 53 | — | 6 | 17 |
| Frio | 772 | 247 | 49 | 32 | 125 | 22 | — | 3 | 6 | 6 | 5 | 5 | 1 | 1 | — | 9 | — | 5 | 184 | — | 5 | 17 |
| Gaines | 1,866 | 874 | 78 | 25 | 1 | 104 | 2 | 3 | 7 | 7 | 6 | 7 | — | — | 3 | — | — | 14 | 2,667 | — | 3 | 16 |
| Galveston | 355 | 213 | 40 | 5 | 9 | 116 | — | 15 | 48 | 97 | 66 | 80 | 2 | 9 | 1 | 469 | — | 77 | 36 | — | 1 | 18 |
| Garza | 181 | 85 | 40 | 5 | — | 18 | — | 2 | 5 | 2 | — | — | 1 | 2 | — | 7 | 1 | 4 | 892 | — | 3 | 15 |
| Gillespie | 811 | 310 | 533 | 37 | 1 | 99 | — | 4 | 29 | 3 | 1 | 2 | 1 | 2 | 33 | 24 | — | 6 | — | 3 | 4 | 18 |
| Glasscock | 1,299 | 410 | 102 | 3 | 1 | 6 | — | — | 2 | — | — | — | — | — | — | — | — | 4 | 329 | 2 | 4 | 11 |
| Goliad | 559 | 186 | 282 | 23 | 16 | 10 | — | 4 | 6 | 2 | 2 | 2 | 3 | 5 | 1 | 21 | — | 4 | 28 | 4 | 1 | 19 |
| Gonzales | 736 | 305 | 259 | 99 | 300 | 56 | — | 3 | 7 | 13 | 6 | 12 | 7 | 5 | 5 | 31 | — | 2 | 47 | 1 | 5 | 19 |
| Gray | 547 | 176 | 325 | 42 | 1 | 44 | — | 3 | 12 | 2 | 2 | 2 | — | — | — | 2 | — | 12 | 219 | 1 | 1 | 16 |
| Grayson | 383 | 243 | 288 | 32 | 52 | 230 | 5 | 30 | 47 | 34 | 17 | 31 | 2 | 2 | 2 | 58 | 1 | 19 | 131 | — | 2 | 20 |
| Gregg | 148 | 94 | 36 | 6 | 2 | 41 | — | 10 | 9 | 19 | 14 | 13 | 4 | 3 | — | 62 | — | 52 | 80 | 2 | 2 | 18 |
| Grimes | 366 | 231 | 62 | 33 | 32 | 72 | 1 | 4 | 26 | 23 | 13 | 20 | 1 | 2 | 7 | 25 | 1 | 6 | 14 | — | 7 | 20 |
| Guadalupe | 664 | 178 | 102 | 28 | 122 | 25 | — | 8 | 8 | 21 | 7 | 17 | 5 | 4 | 15 | 53 | — | 7 | 63 | — | 4 | 18 |
| Hale | 822 | 157 | 283 | 27 | — | 75 | — | 4 | 20 | 2 | 2 | 2 | 1 | 1 | — | 5 | — | 23 | 126 | — | 3 | 16 |
| Hall | 679 | 200 | 21 | 13 | 2 | 5 | — | 4 | 2 | 2 | — | 2 | 1 | 1 | 19 | 1 | — | 2 | — | 3 | 2 | 17 |
| Hamilton | 216 | 100 | 122 | 13 | 19 | 11 | — | 2 | 6 | 3 | 3 | 3 | 2 | 2 | — | 16 | — | 1 | — | — | 1 | 16 |
| Hansford | 393 | 172 | 288 | 41 | — | 13 | — | 1 | 5 | 2 | 1 | 2 | 1 | 2 | 1 | 4 | 1 | — | 13 | 1 | 1 | 18 |
| Hardeman | 450 | 118 | 7 | 2 | 1 | 8 | — | 6 | 2 | 2 | 1 | 2 | 1 | 1 | 8 | 4 | — | 5 | 34 | 2 | 2 | 19 |
| Hardin | 599 | 183 | 39 | 10 | 9 | 63 | — | 9 | 24 | 12 | 12 | 12 | 3 | 9 | 1 | 31 | — | 9 | 155 | — | 1 | 18 |
| Harris | 3,419 | 1,197 | 677 | 147 | 25 | 2,648 | 6 | 408 | 1,118 | 935 | 733 | 737 | 54 | 30 | 1 | 703 | 3 | 1,001 | 122 | — | 1 | 20 |
| Harrison | 381 | 184 | 75 | 9 | 3 | 91 | — | 13 | 36 | 32 | 25 | 30 | — | 1 | 4 | 92 | — | 22 | 109 | 2 | 2 | 18 |
| Hartley | 268 | 144 | 197 | 54 | — | 19 | — | 1 | 2 | 1 | 1 | 1 | — | 1 | 1 | 3 | — | — | 12 | 2 | 3 | 16 |
| Haskell | 1,000 | 620 | 411 | 2 | — | 20 | — | 6 | 5 | 2 | 1 | 2 | 1 | 1 | 7 | 5 | 1 | 4 | 119 | 1 | 1 | 19 |
| Hays | 1,074 | 538 | 517 | 284 | 18 | 191 | 11 | 27 | 87 | 30 | 12 | 27 | 12 | 9 | 61 | 121 | — | 12 | — | — | 6 | 18 |
| Hemphill | 638 | 228 | 313 | 96 | — | 8 | — | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 4 | — | 5 | 65 | 1 | 1 | 18 |
| Henderson | 789 | 413 | 194 | 19 | 9 | 185 | 1 | 36 | 66 | 23 | 17 | 23 | 2 | 3 | 26 | 64 | 2 | 14 | 24 | 2 | 4 | 21 |
| Hidalgo | 1,069 | 549 | 644 | 69 | 1,562 | 74 | 1 | 20 | 11 | 38 | 31 | 35 | 5 | 8 | — | 128 | — | 49 | 67 | 1 | 2 | 19 |
| Hill | 254 | 126 | 77 | 46 | 36 | 89 | — | 28 | 34 | 19 | 16 | 19 | 5 | 2 | 1 | 43 | 1 | 2 | 4 | — | 3 | 19 |
| Hockley | 404 | 208 | 166 | 27 | — | 51 | — | 5 | 13 | — | — | — | — | — | 1 | — | — | 18 | 2,525 | — | 2 | 11 |
| Hood | 329 | 155 | 190 | 36 | 26 | 247 | — | 20 | 63 | 21 | 16 | 19 | 2 | 1 | 6 | 97 | 1 | 9 | 12 | — | 1 | 19 |
| Hopkins | 81 | 56 | 59 | 8 | 40 | 52 | — | 8 | 9 | 5 | 5 | 5 | — | — | 1 | 40 | 2 | 5 | 22 | 1 | 2 | 18 |
| Houston | 404 | 98 | 20 | 9 | 14 | 25 | — | 4 | 16 | 10 | 9 | 9 | 4 | 4 | 4 | 14 | 1 | 7 | 55 | 3 | 4 | 20 |
| Howard | 753 | 499 | 79 | 8 | — | 8 | — | 2 | 1 | 8 | 5 | 7 | — | 2 | 3 | 6 | — | 32 | 1,284 | — | 3 | 16 |
| Hudspeth | 828 | 378 | 254 | 43 | 71 | 38 | — | 3 | 4 | 4 | 2 | 3 | — | 1 | 11 | 8 | — | — | — | — | 3 | 15 |
| Hunt | 162 | 59 | 80 | 13 | 23 | 76 | — | 19 | 16 | 39 | 18 | 33 | 5 | 2 | — | 47 | — | 17 | 2 | — | 3 | 17 |
| Hutchinson | 291 | 130 | 165 | 13 | — | 61 | — | 3 | 6 | 30 | 18 | 3 | — | 1 | 1 | 33 | 1 | 18 | 265 | 1 | 1 | 18 |
| Irion | 601 | 255 | 134 | 13 | 1 | 16 | — | 1 | 3 | — | — | — | 1 | — | 4 | 7 | — | 4 | 174 | 1 | 3 | 15 |
| Jack | 449 | 264 | 333 | 6 | — | 16 | — | 2 | 4 | 2 | 2 | 2 | 3 | 2 | 5 | 15 | 1 | 4 | 288 | — | 1 | 18 |
| Jackson | 559 | 218 | 113 | 20 | 19 | 43 | — | 5 | 19 | 17 | 14 | 15 | 5 | 6 | 3 | 58 | 1 | 7 | 251 | 1 | 1 | 20 |
| Jasper | 490 | 251 | 61 | 12 | 11 | 80 | — | 15 | 26 | 12 | 10 | 9 | 1 | 5 | 1 | 23 | 1 | 12 | 31 | — | 2 | 19 |
| Jeff Davis | 530 | 198 | 189 | 22 | 1 | 27 | — | 1 | 14 | 3 | 2 | 3 | — | — | 37 | 3 | — | 1 | — | — | 6 | 15 |
| Jefferson | 428 | 325 | 34 | 9 | 16 | 29 | — | 11 | 7 | 178 | 111 | 101 | 8 | 18 | 1 | 119 | — | 82 | 115 | — | 1 | 18 |
| Jim Hogg | 83 | 36 | 23 | 8 | 28 | 8 | — | 1 | 1 | 1 | 1 | 1 | — | — | — | — | — | 1 | 9 | — | 3 | 14 |
| Jim Wells | 611 | 153 | 44 | 12 | 11 | 42 | — | 2 | 12 | 4 | 4 | 4 | 3 | 2 | — | 6 | 1 | 19 | 30 | — | 2 | 18 |
| Johnson | 604 | 261 | 428 | 70 | 58 | 258 | 2 | 30 | 61 | 49 | 19 | 46 | 2 | 1 | 2 | 43 | 1 | 11 | 39 | — | 2 | 20 |
| Jones | 1,465 | 874 | 20 | 4 | — | 3 | — | 6 | — | 5 | 5 | 5 | 4 | 4 | — | 43 | 1 | 15 | 242 | — | 2 | 16 |
| Karnes | 434 | 361 | 49 | 25 | 209 | 25 | 1 | 3 | 6 | 4 | 3 | 4 | 5 | 3 | 1 | 26 | — | 6 | 77 | 2 | 5 | 20 |
| Kaufman | 99 | 31 | 48 | 8 | 20 | 4 | — | 22 | 1 | 36 | 14 | 31 | 5 | 3 | — | 41 | 2 | 6 | 10 | — | 3 | 18 |
| Kendall | 594 | 234 | 426 | 44 | 4 | 103 | 3 | 7 | 38 | 8 | 2 | 6 | 3 | 4 | 64 | 39 | — | 2 | — | 3 | 4 | 19 |
| Kenedy | 391 | 130 | 34 | 8 | 31 | 9 | — | — | 3 | 1 | — | 1 | — | — | 1 | 60 | — | 10 | 23 | — | 1 | 14 |
| Kent | 159 | 71 | 15 | 5 | 10 | 5 | — | — | 2 | — | — | — | — | — | 2 | 3 | — | 1 | 307 | — | 3 | 12 |
| Kerr | 578 | 140 | 335 | 70 | 8 | 195 | 1 | 15 | 104 | 3 | 1 | 2 | 9 | 7 | 71 | 57 | — | 7 | — | — | 4 | 18 |
| Kimble | 808 | 121 | 106 | 11 | — | 10 | — | 1 | 4 | 2 | 2 | 2 | 3 | 2 | 62 | 30 | — | — | — | 3 | 4 | 16 |
| King | 55 | 21 | 27 | — | 15 | 3 | — | — | 1 | — | — | — | 1 | 2 | 4 | 5 | — | — | 179 | 1 | 1 | 13 |
| Kinney | 308 | 168 | 70 | 17 | 5 | 7 | — | 1 | 3 | 1 | — | 1 | 2 | 3 | 10 | 11 | — | — | — | 1 | 2 | 16 |
| Kleberg | 407 | 142 | 118 | 12 | 13 | 34 | — | 4 | 13 | 7 | 5 | 7 | 1 | 3 | 1 | 119 | — | 46 | 14 | — | 1 | 18 |
| Knox | 1,228 | 707 | 399 | 5 | — | 18 | — | 7 | 2 | 3 | 1 | 3 | 1 | 3 | 17 | 20 | — | 19 | 53 | 2 | 2 | 18 |
| La Salle | 374 | 127 | 132 | 11 | 55 | 13 | — | 1 | 6 | 2 | 1 | 1 | 1 | 1 | 1 | 4 | — | 2 | 74 | — | 4 | 18 |
| Lamar | 149 | 47 | 68 | 6 | 27 | 5 | — | 7 | 2 | 18 | 13 | 15 | 1 | 2 | 1 | 25 | 2 | 8 | — | — | 4 | 18 |
| Lamb | 669 | 330 | 365 | 36 | — | 113 | — | 2 | 11 | — | — | — | — | — | — | — | — | 6 | 50 | — | 2 | 10 |
| Lampasas | 206 | 83 | 89 | 9 | 4 | 7 | 1 | 4 | 1 | 3 | 3 | 3 | 3 | 2 | 5 | 22 | — | — | — | 3 | 4 | 18 |
| Lavaca | 392 | 118 | 63 | 22 | 37 | 30 | — | 4 | 7 | 5 | 4 | 4 | 6 | 5 | 2 | 23 | — | 5 | 37 | 1 | 3 | 19 |
| Lee | 533 | 151 | 70 | 40 | 47 | 41 | — | 4 | 8 | 11 | 8 | 10 | 1 | 1 | 4 | 14 | — | 2 | 10 | — | 9 | 18 |
| Leon | 341 | 82 | 84 | 25 | 1 | 80 | — | 12 | 22 | 11 | 8 | 10 | 5 | 1 | 19 | 21 | — | 9 | 85 | — | 8 | 18 |
| Liberty | 584 | 225 | 50 | 12 | 14 | 182 | 2 | 30 | 78 | 43 | 16 | 31 | 9 | 6 | 6 | 25 | — | 17 | 105 | — | 1 | 19 |
| Limestone | 351 | 125 | 39 | 15 | 11 | 38 | — | 13 | 12 | 19 | 10 | 15 | 2 | 2 | 5 | 24 | — | 4 | 26 | 3 | 6 | 19 |
| Lipscomb | 154 | 79 | 68 | 19 | — | 11 | — | 4 | 4 | 1 | — | 1 | 1 | 1 | 1 | 3 | — | 1 | 40 | 1 | 1 | 17 |
| Live Oak | 545 | 115 | 94 | 3 | 67 | 22 | 1 | 1 | 6 | 7 | 7 | 7 | 4 | 6 | — | 24 | 1 | 9 | 69 | — | 4 | 19 |
| Llano | 333 | 108 | 186 | 9 | — | 60 | — | 15 | 17 | 3 | 2 | 3 | 3 | 4 | 14 | 30 | 1 | 4 | — | — | 3 | 17 |
| Loving | 113 | 64 | 35 | 17 | 10 | 8 | — | — | 1 | 1 | — | — | 1 | — | 3 | 4 | 1 | 2 | 561 | 3 | 3 | 16 |
| Lubbock | 900 | 343 | 364 | 24 | — | 234 | — | 13 | 70 | 7 | 6 | 6 | 1 | 1 | 7 | 34 | — | 62 | 224 | — | 2 | 17 |
| Lynn | 429 | 277 | 83 | 20 | — | 25 | — | 5 | 6 | — | — | — | — | — | 1 | — | — | 9 | 34 | — | 2 | 11 |
| Madison | 103 | 43 | 18 | 9 | 35 | 22 | — | 4 | 8 | 9 | 8 | 9 | 4 | 1 | — | 4 | — | 2 | 53 | — | 8 | 17 |
| Marion | 138 | 43 | 30 | 3 | 5 | 32 | — | 7 | 17 | 10 | 5 | 7 | 4 | 3 | 1 | 53 | 1 | 2 | 36 | 3 | 2 | 20 |
| Martin | 340 | 145 | 76 | 8 | 10 | 63 | — | 1 | 6 | — | — | — | — | — | 3 | — | — | 15 | 422 | — | 3 | 12 |
| Mason | 697 | 216 | 389 | 10 | — | 8 | — | 1 | 3 | 1 | 1 | 1 | 2 | 2 | 29 | 10 | — | — | — | 2 | 4 | 16 |
| Matagorda | 577 | 276 | 271 | 27 | 30 | 80 | — | 13 | 44 | 41 | 24 | 39 | 7 | 7 | — | 144 | — | 12 | 63 | 1 | 1 | 18 |
| Maverick | 185 | 72 | 102 | — | 4 | 2 | — | 1 | — | 14 | 7 | 12 | — | 2 | — | 19 | — | 2 | 338 | — | 1 | 14 |
| McCulloch | 510 | 163 | 269 | 11 | — | 33 | — | 6 | 9 | 1 | 1 | 1 | 1 | 3 | 14 | 23 | 1 | 3 | 22 | 2 | 4 | 19 |
| McLennan | 483 | 216 | 132 | 52 | 61 | 149 | 2 | 33 | 64 | 18 | 10 | 14 | 4 | 4 | 1 | 96 | 1 | 33 | — | — | 3 | 19 |
| McMullen | 370 | 70 | 8 | 7 | 53 | 7 | — | — | 3 | 3 | 2 | 2 | 3 | 3 | — | 13 | — | 2 | 77 | — | 7 | 16 |
| Medina | 1,506 | 351 | 779 | 29 | 20 | 75 | — | 21 | 38 | 10 | 7 | 9 | 6 | 7 | 53 | 29 | 1 | 3 | 43 | — | 8 | 19 |
| Menard | 1,009 | 503 | 30 | 1 | — | 11 | — | 1 | 4 | 2 | 2 | 2 | 3 | 1 | 13 | 3 | — | — | 29 | 3 | 3 | 17 |
| Midland | 766 | 346 | 35 | 19 | 3 | 162 | — | 2 | 36 | 6 | 1 | 5 | — | — | 2 | — | — | 73 | 460 | 1 | 3 | 16 |
| Milam | 483 | 196 | 162 | 55 | 5 | 36 | — | 11 | 7 | 10 | 3 | 9 | 5 | 3 | 10 | 32 | — | 7 | 170 | 1 | 9 | 19 |
| Mills | 94 | 57 | 31 | 6 | 2 | 16 | — | 2 | 5 | 3 | 2 | 2 | 1 | 1 | — | 5 | — | 1 | — | 3 | 3 | 17 |
| Mitchell | 808 | 218 | 169 | 9 | — | 35 | — | 3 | 2 | 3 | 2 | 1 | 2 | 4 | 3 | 10 | 2 | 5 | 1,246 | — | 1 | 18 |
| Montague | 631 | 409 | 416 | 55 | 7 | 43 | 1 | 6 | 13 | 5 | 4 | 5 | — | 2 | 9 | 6 | 2 | 7 | 370 | — | 1 | 19 |
| Montgomery | 1,101 | 251 | 401 | 131 | 41 | 913 | 13 | 151 | 322 | 247 | 160 | 221 | 21 | 10 | — | 141 | 1 | 68 | 89 | — | 1 | 19 |
| Moore | 609 | 255 | 498 | 23 | — | 61 | 1 | 3 | 11 | 15 | 5 | 15 | 1 | 1 | — | 6 | — | 13 | 47 | 2 | 2 | 18 |
| Morris | 171 | 67 | 18 | 1 | 12 | 14 | — | 4 | 3 | 8 | 6 | 8 | 2 | 1 | 2 | 36 | — | 6 | 1 | 2 | 3 | 19 |
| Motley | 513 | 234 | 45 | 2 | 11 | 13 | — | 1 | 3 | — | — | — | — | — | 18 | 1 | — | — | 9 | 3 | 4 | 13 |
| Nacogdoches | 498 | 350 | 170 | 42 | — | 98 | — | 11 | 15 | 9 | 7 | 7 | 4 | 1 | 8 | 42 | 1 | 11 | 20 | 3 | 4 | 19 |
| Navarro | 268 | 166 | 5 | 2 | 48 | 22 | — | 16 | 2 | 15 | 13 | 14 | 3 | 3 | — | 97 | 3 | 9 | 93 | 3 | 8 | 19 |
| Newton | 371 | 152 | 18 | 3 | 10 | 28 | — | 5 | 10 | 6 | 5 | 5 | 7 | 9 | 2 | 27 | — | 1 | 43 | — | 2 | 18 |
| Nolan | 514 | 96 | 148 | 8 | — | 67 | — | 3 | 3 | 3 | 1 | 3 | — | 1 | — | 2 | 1 | 9 | 264 | — | 3 | 16 |
| Nueces | 371 | 93 | 34 | 18 | 23 | 16 | 1 | 6 | 3 | 106 | 75 | 75 | 5 | 11 | 1 | 328 | — | 104 | 53 | 1 | 1 | 20 |
| Ochiltree | 234 | 132 | 161 | 20 | — | 21 | — | 2 | 6 | — | — | — | — | — | 1 | 1 | — | 4 | 111 | 1 | 1 | 13 |
| Oldham | 340 | 85 | 114 | 13 | — | 10 | — | 1 | 5 | — | — | — | — | — | 4 | 3 | — | — | 21 | 2 | 2 | 12 |
| Orange | 530 | 334 | 48 | 15 | 5 | 86 | — | 11 | 45 | 49 | 38 | 24 | 13 | 11 | — | 112 | — | 24 | 29 | — | 1 | 17 |
| Palo Pinto | 83 | 50 | 33 | 2 | — | 25 | 1 | 13 | 4 | 22 | 12 | 9 | 4 | 3 | — | 36 | 2 | 13 | 125 | — | 1 | 18 |
| Panola | 171 | 100 | 110 | 8 | 3 | 53 | — | 9 | 21 | 8 | 7 | 6 | 2 | 2 | — | 18 | 1 | 18 | 165 | 1 | 1 | 19 |
| Parker | 765 | 300 | 352 | 85 | 33 | 314 | 6 | 30 | 78 | 31 | 18 | 28 | 5 | 4 | 4 | 44 | 2 | 31 | 29 | — | 1 | 20 |
| Parmer | 412 | 257 | 330 | 33 | — | 63 | 1 | 3 | 6 | — | — | — | — | — | — | — | — | 5 | — | — | 2 | 10 |
| Pecos | 899 | 416 | 276 | 61 | 145 | 35 | — | 5 | 11 | — | — | — | 2 | 2 | 24 | 15 | — | 12 | 899 | 8 | 10 | 16 |
| Polk | 878 | 275 | 101 | 34 | 11 | 178 | 1 | 48 | 75 | 35 | 29 | 31 | 4 | 3 | 9 | 38 | 1 | 6 | 50 | — | 2 | 20 |
| Potter | 364 | 113 | 161 | 38 | 1 | 46 | — | 2 | 14 | 16 | 2 | 14 | 2 | 1 | 2 | 21 | — | 21 | 21 | 4 | 2 | 19 |
| Presidio | 810 | 258 | 249 | 43 | — | 19 | — | 4 | 7 | 2 | 1 | 2 | 1 | 6 | 56 | 13 | — | — | — | — | 2 | 15 |
| Rains | 69 | 42 | 55 | — | 15 | 19 | — | 3 | — | 10 | 8 | 9 | — | 1 | — | 13 | — | 1 | 1 | 1 | 2 | 15 |
| Randall | 1,548 | 223 | 1,020 | 40 | — | 167 | — | 4 | 31 | 6 | 2 | 5 | 1 | 1 | 1 | 21 | — | 12 | — | 2 | 2 | 17 |
| Reagan | 1,134 | 406 | 133 | 11 | 130 | 39 | — | 1 | 1 | 1 | 1 | 1 | — | — | — | — | — | 12 | 266 | 2 | 2 | 15 |
| Real | 100 | 48 | 12 | 2 | — | 30 | — | 4 | 11 | — | — | — | 1 | 1 | 31 | 11 | — | — | — | 1 | 2 | 13 |
| Red River | 268 | 119 | 150 | 5 | 94 | 17 | — | 5 | 3 | 7 | 5 | 6 | 1 | 1 | 2 | 16 | — | 1 | 23 | — | 6 | 18 |
| Reeves | 890 | 467 | 434 | 109 | 239 | 39 | — | 3 | 2 | 11 | 4 | 6 | 2 | 5 | 15 | 13 | — | 13 | 701 | 3 | 6 | 19 |
| Refugio | 414 | 186 | 27 | 10 | 14 | 18 | — | 3 | 6 | 6 | 4 | 6 | 5 | 3 | 1 | 35 | — | 20 | 313 | 1 | 1 | 19 |
| Roberts | 339 | 106 | 159 | 33 | — | 32 | — | 1 | 2 | 1 | 1 | 1 | — | — | 2 | 1 | — | 4 | 39 | 1 | 1 | 16 |
| Robertson | 949 | 356 | 150 | 125 | 2 | 44 | 1 | 8 | 12 | 15 | 14 | 13 | 3 | 2 | 11 | 24 | 1 | 4 | 14 | 1 | 8 | 21 |
| Rockwall | 12 | 8 | 9 | 2 | — | — | — | 7 | — | 8 | 4 | 8 | 1 | — | — | 18 | — | 7 | — | — | 3 | 12 |
| Runnels | 387 | 268 | 59 | 36 | 7 | 19 | — | 4 | 1 | — | — | — | 2 | 2 | 2 | 34 | — | 12 | 63 | — | 1 | 15 |
| Rusk | 623 | 141 | 265 | 178 | 2 | 107 | — | 19 | 35 | 13 | 10 | 10 | 1 | 3 | 4 | 47 | 3 | 17 | 212 | 3 | 2 | 20 |
| Sabine | 212 | 146 | 8 | 4 | 3 | 23 | — | 4 | 10 | 13 | 9 | 13 | 2 | — | 6 | 19 | — | 1 | 4 | 3 | 4 | 18 |
| San Augustine | 196 | 152 | 12 | 3 | 1 | 27 | — | 6 | 12 | 6 | 3 | 5 | 1 | 2 | 9 | 23 | — | 1 | 19 | 3 | 3 | 19 |
| San Jacinto | 525 | 187 | 42 | 16 | 10 | 115 | 2 | 22 | 33 | 11 | 11 | 10 | 4 | 1 | 14 | 28 | — | 3 | 17 | — | 1 | 19 |
| San Patricio | 482 | 191 | 127 | 14 | 25 | 23 | 4 | 9 | 8 | 50 | 29 | 26 | 2 | 5 | 1 | 27 | — | 46 | 73 | — | 1 | 19 |
| San Saba | 507 | 228 | 221 | 9 | — | 22 | 1 | 4 | 8 | 1 | 1 | 1 | 1 | 1 | 83 | 12 | — | 1 | — | 2 | 3 | 18 |
| Schleicher | 1,222 | 554 | 69 | 6 | — | 6 | — | 1 | 3 | 1 | 1 | 1 | — | — | 1 | — | — | 1 | 60 | 1 | 2 | 15 |
| Scurry | 320 | 116 | 174 | 4 | 1 | 11 | — | 4 | 5 | 1 | 1 | 1 | 2 | 3 | 7 | 14 | 1 | 21 | 1,719 | — | 1 | 19 |
| Shackelford | 139 | 88 | 21 | — | — | 2 | — | 3 | — | 1 | 1 | 1 | 4 | 2 | 5 | 7 | — | 2 | 357 | — | — | 14 |
| Shelby | 147 | 106 | 77 | 33 | — | 57 | — | 8 | 16 | 11 | 10 | 9 | 3 | — | 2 | 17 | — | 7 | 68 | 3 | 1 | 17 |
| Sherman | 450 | 172 | 353 | 49 | — | 7 | — | 2 | 2 | — | — | — | — | — | 1 | 1 | — | — | 16 | 2 | 2 | 12 |
| Smith | 627 | 250 | 257 | 37 | — | 214 | — | 27 | 50 | 27 | 21 | 25 | — | — | 8 | 55 | 1 | 37 | 91 | 3 | 2 | 17 |
| Somervell | 148 | 42 | 100 | 7 | 8 | 30 | — | 2 | 23 | 16 | 9 | 16 | 2 | 3 | 3 | 19 | 1 | 2 | 5 | — | 1 | 19 |
| Starr | 567 | 209 | 435 | 16 | 530 | 15 | — | 4 | 2 | 4 | 4 | 4 | 1 | 4 | — | 23 | 1 | 18 | 65 | — | 3 | 18 |
| Stephens | 395 | 286 | 146 | — | — | 2 | — | 2 | — | 2 | 1 | 2 | 3 | 3 | 4 | 26 | 1 | 7 | 757 | — | — | 15 |
| Sterling | 551 | 299 | 14 | 22 | — | 4 | — | 1 | 2 | — | — | — | 2 | 1 | 10 | 3 | — | 3 | 111 | 1 | 3 | 15 |
| Stonewall | 76 | 44 | 26 | 4 | 25 | 2 | — | 3 | — | — | — | — | 2 | 2 | 4 | 7 | — | 5 | 385 | — | 2 | 14 |
| Sutton | 643 | 317 | 57 | 16 | — | 11 | — | 1 | 5 | 2 | 2 | 2 | — | — | 2 | 2 | — | 5 | 30 | 1 | 1 | 16 |
| Swisher | 1,409 | 137 | 489 | 26 | — | 17 | — | 1 | 2 | 1 | — | 1 | — | — | — | — | — | 11 | — | — | 2 | 11 |
| Tarrant | 987 | 535 | 199 | 33 | 67 | 402 | 1 | 42 | 92 | 26 | 19 | 18 | 12 | 10 | 2 | 332 | 5 | 238 | 15 | — | 2 | 20 |
| Taylor | 557 | 320 | 13 | 1 | — | 8 | — | 9 | 4 | 3 | 3 | 3 | 4 | 2 | 5 | 68 | 1 | 19 | 123 | 1 | 3 | 19 |
| Terrell | 154 | 87 | 25 | 6 | 2 | 21 | — | — | 1 | — | — | — | 2 | 2 | 13 | 26 | — | — | 2 | 1 | 1 | 14 |
| Terry | 452 | 225 | 102 | 29 | — | 29 | — | 2 | 3 | — | — | — | — | — | 3 | — | — | 5 | 589 | — | 2 | 11 |
| Throckmorton | 155 | 125 | 3 | — | — | — | — | — | — | 1 | 1 | 1 | 1 | — | 2 | 5 | — | 1 | 269 | — | 1 | 12 |
| Titus | 523 | 80 | 11 | 1 | 20 | 5 | — | 5 | 2 | 12 | 7 | 11 | 2 | 3 | 3 | 51 | 2 | 9 | 44 | 2 | 3 | 20 |
| Tom Green | 1,170 | 231 | 288 | 51 | 33 | 96 | — | 3 | 16 | 1 | — | 1 | 10 | 10 | 14 | 53 | 3 | 22 | 119 | — | 3 | 18 |
| Travis | 1,526 | 1,012 | 447 | 91 | 26 | 252 | 19 | 66 | 54 | 48 | 20 | 42 | 29 | 27 | 110 | 346 | 2 | 85 | 2 | 1 | 9 | 21 |
| Trinity | 106 | 44 | 53 | 11 | 6 | 68 | 1 | 10 | 16 | 12 | 11 | 11 | 1 | — | 1 | 15 | — | — | 3 | 3 | 5 | 18 |
| Tyler | 599 | 86 | 36 | 5 | 20 | 58 | — | 14 | 20 | 4 | 4 | 4 | 1 | 2 | 2 | 15 | 1 | 4 | 32 | — | 2 | 19 |
| Upshur | 221 | 106 | 92 | 22 | 9 | 97 | — | 5 | 13 | 10 | 9 | 9 | 2 | 2 | 1 | 36 | — | 8 | 46 | 3 | 2 | 19 |
| Upton | 688 | 223 | 133 | 56 | 3 | 23 | — | 1 | 3 | — | — | — | — | — | — | — | — | 10 | 689 | 1 | 3 | 12 |
| Uvalde | 660 | 218 | 346 | 22 | 28 | 67 | 2 | 7 | 19 | 7 | 3 | 4 | 12 | 11 | 27 | 38 | — | 1 | — | 2 | 7 | 19 |
| Val Verde | 674 | 327 | 243 | 17 | — | 50 | — | 5 | 34 | 4 | 2 | 4 | 4 | 13 | 28 | 69 | 1 | 3 | 11 | 1 | 1 | 19 |
| Van Zandt | 399 | 190 | 140 | 12 | 10 | 101 | — | 18 | 18 | 13 | 9 | 12 | 4 | — | 1 | 26 | 1 | 9 | 44 | 2 | 2 | 19 |
| Victoria | 404 | 133 | 254 | 28 | 16 | 88 | — | 3 | 37 | 24 | 20 | 21 | 6 | 6 | 1 | 28 | 1 | 22 | 127 | 1 | 1 | 20 |
| Walker | 209 | 113 | 68 | 8 | 34 | 89 | — | 11 | 31 | 20 | 12 | 18 | 8 | 3 | 1 | 16 | — | 8 | 11 | — | 7 | 18 |
| Waller | 429 | 129 | 42 | 25 | 10 | 116 | 4 | 11 | 49 | 68 | 20 | 53 | — | 2 | — | 11 | — | 6 | 49 | — | 2 | 17 |
| Ward | 816 | 491 | 441 | 33 | 19 | 138 | — | 3 | 6 | — | — | — | — | 1 | — | 2 | — | 17 | 1,198 | 4 | 4 | 14 |
| Washington | 504 | 250 | 63 | 29 | 29 | 44 | — | 10 | 20 | 6 | 3 | 6 | 4 | 2 | 5 | 19 | — | 5 | 7 | — | 6 | 18 |
| Webb | 340 | 129 | 142 | 30 | 98 | 29 | — | 3 | 10 | 18 | 7 | 15 | 5 | 9 | 6 | 61 | — | 17 | 86 | 1 | 5 | 19 |
| Wharton | 1,058 | 259 | 103 | 15 | 24 | 71 | — | 4 | 34 | 16 | 10 | 14 | 5 | 4 | — | 47 | — | 13 | 134 | 1 | 1 | 18 |
| Wheeler | 712 | 229 | 160 | 49 | 3 | 28 | — | 1 | 6 | 1 | 1 | 1 | 2 | 2 | 36 | 11 | — | 7 | 100 | 1 | 2 | 19 |
| Wichita | 175 | 37 | 41 | 6 | — | 134 | — | 6 | 1 | 7 | 7 | 6 | 4 | 6 | 3 | 35 | 1 | 34 | 1,426 | — | 1 | 18 |
| Wilbarger | 1,005 | 539 | 52 | 4 | — | 50 | — | 7 | 3 | 8 | 5 | 5 | 1 | 1 | 14 | 7 | — | 4 | 248 | — | 2 | 17 |
| Willacy | 87 | 61 | 64 | 12 | 175 | 7 | — | 4 | — | 6 | 4 | 6 | — | — | — | 23 | — | 4 | 39 | 1 | 1 | 15 |
| Williamson | 789 | 474 | 470 | 46 | 28 | 136 | 4 | 27 | 32 | 72 | 18 | 61 | 19 | 16 | 34 | 100 | 2 | 20 | 4 | 3 | 9 | 21 |
| Wilson | 529 | 193 | 297 | 63 | 206 | 73 | — | 14 | 19 | 8 | 5 | 6 | 2 | 2 | 15 | 31 | — | 2 | 67 | — | 4 | 18 |
| Winkler | 438 | 306 | 221 | 65 | 36 | 97 | — | 2 | 4 | — | — | — | — | — | 2 | — | — | 17 | 793 | 4 | 5 | 13 |
| Wise | 354 | 165 | 227 | 48 | 21 | 130 | 7 | 17 | 35 | 23 | 15 | 19 | 4 | 3 | — | 31 | 1 | 11 | 77 | — | 1 | 19 |
| Wood | 451 | 213 | 219 | 14 | 5 | 128 | 1 | 14 | 23 | 19 | 19 | 19 | 3 | 4 | 6 | 46 | 1 | 18 | 188 | 3 | 2 | 21 |
| Yoakum | 229 | 97 | 49 | 10 | — | 33 | — | 2 | 4 | — | — | — | — | — | — | — | — | 18 | 2,700 | — | 2 | 10 |
| Young | 482 | 466 | 407 | — | — | 3 | — | 6 | 1 | 4 | 4 | 4 | 2 | 2 | 2 | 13 | 1 | 2 | 523 | — | 1 | 17 |
| Zapata | 91 | 45 | 63 | 2 | 28 | 3 | — | 5 | — | 2 | 2 | 2 | — | — | 1 | 10 | — | 1 | 39 | — | 2 | 15 |
| Zavala | 764 | 237 | 470 | 24 | 49 | 14 | — | 3 | 4 | 2 | 2 | 2 | 1 | 1 | — | 11 | — | 1 | 39 | — | 2 | 17 |
