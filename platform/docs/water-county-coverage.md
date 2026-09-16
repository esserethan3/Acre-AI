# Water data coverage by county

Generated 2026-09-16 by `platform/bulk/build_water_county_coverage.py` from the stores under `data/water/` (and the GWDB parquet). Counts are records held per county — by the store's county field, the county polygon a point falls in (Census TIGER boundaries), or the county keys a planning record names. A zero is an absence of records, never a finding about water. Statewide stores that cover every county by construction are listed, not counted.

## Datasets

| dataset | store | county by | counties with a record | records |
|---|---|---|---|---|
| GWDB observation wells | `gwdb/wells.parquet` | county field | 254 of 254 | 143,246 |
| GWDB wells with chemistry | `gwdb/wells.parquet` | county field | 254 of 254 | 58,650 |
| BRACS salinity records | `bracs.json` | county field, else point | 181 of 254 | 8,269 |
| PWS source wells and intakes | `pws_sources.json` | point | 252 of 254 | 19,119 |
| systems reporting restrictions | `pws_restrictions.json` | county field | 57 of 254 | 168 |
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

Statewide by construction: State water plan 2022 and 2027 (county tables); Drought Monitor (county shares, weekly); NOAA Atlas 14 design storms (grid); CCN release screening (county rules); Rainfall normals, evaporation quads, planning areas (overlays).

Not counted: water rights (no location in the store; joined by basin and watermaster area at render time), impaired segments (basin-scoped geometry), capture-zone and service-area polygons beyond the system count above.

## Reading the gaps

The counties with the fewest datasets are largely High Plains and Trans-Pecos counties with no gauged perennial stream, no monitored reservoir and few permitted dischargers: an absence of records that mostly reflects an absence of the thing recorded, not a gap in acquisition. The DFC column counts only statements that name the county; district-scoped and GMA-wide statements reach every county in the district or area at render time through `dfc.for_parcel`, so a dash there is not an absent DFC. Restrictions are a self-reported list. The acquisition queue in `water-coverage.md` is what remains to pull; this page is where a pull would land.

## Counties with the fewest datasets

| county | datasets with a record (of 18) | missing |
|---|---|---|
| Castro | 6 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Bailey | 7 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Cochran | 7 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Floyd | 7 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Lamb | 7 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Parmer | 7 | BRACS salinity records, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Yoakum | 7 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Dallam | 8 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells |
| Dickens | 8 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, groundwater contamination cases, adopted DFC records naming the county |
| Hockley | 8 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Lynn | 8 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Swisher | 8 | BRACS salinity records, systems reporting restrictions, outfalls with FY reported flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Terry | 8 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Glasscock | 9 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs |
| Martin | 9 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, TCEQ SWQM stations, monitored reservoirs, adopted DFC records naming the county |
| Oldham | 9 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, groundwater contamination cases |
| Rockwall | 9 | BRACS salinity records, PWS source wells and intakes, systems reporting restrictions, systems with a capture zone, NWS flood-stage gauges, USGS springs, monitored reservoirs, RRC disposal wells, adopted DFC records naming the county |
| Sherman | 9 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, groundwater contamination cases |
| Upton | 9 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs |
| Armstrong | 10 | BRACS salinity records, systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, monitored reservoirs, groundwater contamination cases, RRC disposal wells |
| Borden | 10 | BRACS salinity records, systems reporting restrictions, systems with a capture zone, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, monitored reservoirs, adopted DFC records naming the county |
| Brooks | 10 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, USGS springs, monitored reservoirs, adopted DFC records naming the county |
| Carson | 10 | BRACS salinity records, systems reporting restrictions, outfalls with FY reported flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, TCEQ SWQM stations, monitored reservoirs |
| Crane | 10 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, USGS springs, monitored reservoirs |
| Kent | 10 | systems reporting restrictions, TCEQ outfalls, outfalls with FY reported flow, outfalls with a design flow, USGS stream gauges, NWS flood-stage gauges, monitored reservoirs, adopted DFC records naming the county |

## Matrix (254 counties)

| county | GWDB observation wells | GWDB wells with chemistry | BRACS salinity records | PWS source wells and intakes | systems reporting restrictions | systems with a capture zone | TCEQ outfalls | outfalls with FY reported flow | outfalls with a design flow | USGS stream gauges | NWS flood-stage gauges | USGS springs | TCEQ SWQM stations | monitored reservoirs | groundwater contamination cases | RRC disposal wells | adopted DFC records naming the county | TERS county rows | datasets |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Anderson | 503 | 238 | — | 86 | — | 25 | 13 | 11 | 12 | 3 | 1 | 3 | 50 | 1 | 8 | 166 | 3 | 3 | 16 |
| Andrews | 287 | 183 | 20 | 47 | — | 4 | 5 | 1 | 5 | — | — | 1 | — | — | 18 | 2,920 | — | 4 | 12 |
| Angelina | 385 | 220 | 6 | 111 | — | 27 | 18 | 12 | 12 | 3 | 4 | 2 | 74 | — | 24 | 4 | 3 | 5 | 16 |
| Aransas | 269 | 105 | 7 | 22 | 3 | 11 | 6 | 3 | 4 | — | 2 | — | 141 | — | 8 | 8 | 1 | 1 | 15 |
| Archer | 223 | 206 | — | 8 | — | — | 7 | 5 | 6 | 2 | 4 | 2 | 7 | 1 | 3 | 570 | — | 1 | 14 |
| Armstrong | 507 | 101 | — | 13 | — | 3 | — | — | — | 1 | 1 | 1 | 1 | — | — | — | 4 | 2 | 10 |
| Atascosa | 1,139 | 378 | 131 | 53 | — | 9 | 19 | 10 | 14 | 2 | 2 | — | 22 | — | 7 | 111 | — | 6 | 14 |
| Austin | 324 | 107 | 18 | 73 | — | 30 | 21 | 6 | 17 | 3 | 3 | 1 | 27 | — | 8 | 27 | — | 3 | 15 |
| Bailey | 604 | 242 | — | 169 | — | 4 | — | — | — | — | — | 1 | — | — | 1 | — | — | 2 | 7 |
| Bandera | 510 | 141 | 8 | 111 | 1 | 55 | 2 | 1 | 2 | 7 | 7 | 33 | 19 | — | — | — | 1 | 2 | 15 |
| Bastrop | 862 | 279 | 142 | 81 | — | 11 | 32 | 13 | 31 | 2 | 4 | 2 | 43 | — | 2 | 18 | — | 9 | 15 |
| Baylor | 559 | 215 | 1 | 45 | — | 2 | 1 | 1 | 1 | 3 | 5 | 4 | 14 | 2 | 2 | 63 | 2 | 1 | 17 |
| Bee | 638 | 247 | 28 | 25 | 1 | 8 | 5 | 4 | 5 | 6 | 2 | — | 21 | — | 13 | 49 | 1 | 4 | 16 |
| Bell | 530 | 174 | 46 | 40 | 1 | 13 | 42 | 24 | 37 | 9 | 4 | 35 | 124 | 2 | 10 | — | 1 | 2 | 17 |
| Bexar | 1,699 | 629 | 42 | 467 | 4 | 88 | 60 | 38 | 55 | 28 | 21 | 62 | 358 | — | 121 | 7 | — | 7 | 16 |
| Blanco | 986 | 710 | 7 | 32 | 2 | 8 | 3 | 1 | 3 | 4 | 4 | 43 | 42 | — | 2 | — | — | 5 | 15 |
| Borden | 66 | 39 | — | 1 | — | — | — | — | — | 1 | 1 | 1 | 1 | — | 4 | 376 | — | 3 | 10 |
| Bosque | 270 | 148 | 31 | 80 | — | 33 | 12 | 11 | 12 | 3 | 4 | 5 | 38 | 1 | — | — | — | 2 | 14 |
| Bowie | 327 | 118 | 31 | 12 | — | 7 | 12 | 11 | 11 | 2 | 2 | 4 | 82 | — | 21 | 5 | 1 | 4 | 16 |
| Brazoria | 1,435 | 515 | 16 | 578 | — | 245 | 187 | 128 | 155 | 19 | 7 | 1 | 210 | — | 72 | 245 | — | 1 | 15 |
| Brazos | 730 | 229 | 24 | 60 | 1 | 13 | 28 | 19 | 28 | 5 | 3 | 2 | 60 | — | 33 | 40 | 1 | 10 | 17 |
| Brewster | 613 | 221 | 4 | 43 | 1 | 11 | 5 | 3 | 4 | 2 | 4 | 27 | 43 | — | — | — | — | 5 | 14 |
| Briscoe | 1,241 | 136 | 1 | 21 | — | 4 | — | — | — | — | 1 | 38 | 5 | 1 | — | — | 1 | 3 | 11 |
| Brooks | 478 | 125 | 22 | 16 | — | 4 | — | — | — | — | 1 | — | 1 | — | 23 | 42 | — | 2 | 10 |
| Brown | 1,674 | 851 | — | 13 | — | 2 | 4 | 4 | 4 | 2 | 4 | 42 | 31 | 1 | 12 | 101 | 3 | 3 | 16 |
| Burleson | 1,074 | 301 | 13 | 78 | — | 26 | 3 | 3 | 3 | 4 | 4 | 28 | 31 | 1 | 5 | 17 | 1 | 9 | 17 |
| Burnet | 535 | 193 | 4 | 145 | 6 | 53 | 5 | 1 | 4 | 2 | 6 | 22 | 57 | 3 | 4 | — | 3 | 4 | 17 |
| Caldwell | 615 | 280 | 68 | 39 | 1 | 8 | 33 | 5 | 30 | 5 | 4 | 8 | 49 | — | 7 | 118 | — | 4 | 16 |
| Calhoun | 204 | 95 | 12 | 31 | — | 11 | 54 | 44 | 47 | 2 | 5 | 2 | 217 | — | 9 | 24 | 1 | 1 | 16 |
| Callahan | 557 | 279 | 3 | 22 | — | 2 | 2 | 1 | 2 | — | — | 5 | 4 | — | 1 | 133 | — | 1 | 13 |
| Cameron | 554 | 336 | 633 | 54 | — | 5 | 51 | 34 | 34 | 9 | 4 | — | 205 | — | 36 | — | 1 | 1 | 14 |
| Camp | 145 | 51 | 1 | 31 | — | 7 | 3 | 3 | 2 | 1 | — | — | 28 | — | 2 | 49 | 2 | 2 | 14 |
| Carson | 959 | 246 | — | 93 | — | 10 | 2 | — | 1 | — | — | — | — | — | 3 | 67 | 2 | 2 | 10 |
| Cass | 307 | 137 | 17 | 42 | — | 11 | 10 | 9 | 9 | 1 | — | 1 | 50 | 1 | 5 | 35 | 3 | 2 | 16 |
| Castro | 375 | 175 | — | 32 | — | 3 | — | — | — | — | — | — | — | — | 11 | — | — | 2 | 6 |
| Chambers | 699 | 455 | 14 | 101 | — | 40 | 90 | 58 | 57 | 7 | — | — | 182 | — | 11 | 145 | — | 1 | 13 |
| Cherokee | 704 | 408 | — | 66 | — | 24 | 18 | 12 | 11 | 4 | 6 | 3 | 31 | 1 | 7 | 25 | 3 | 3 | 16 |
| Childress | 370 | 231 | 1 | 1 | 1 | — | 1 | 1 | 1 | 1 | 2 | 1 | 10 | — | 9 | 2 | 4 | 2 | 16 |
| Clay | 348 | 284 | — | 51 | — | 7 | 8 | 7 | 8 | 3 | 4 | 3 | 19 | 1 | 4 | 221 | — | 1 | 15 |
| Cochran | 275 | 134 | — | 12 | — | 5 | — | — | — | — | — | — | — | — | 9 | 1,117 | — | 2 | 7 |
| Coke | 697 | 193 | — | 27 | 2 | 5 | 1 | 1 | 1 | 2 | 4 | 12 | 29 | 2 | 6 | 142 | 1 | 3 | 17 |
| Coleman | 541 | 398 | — | 5 | — | — | 5 | 2 | 5 | 3 | 4 | 12 | 9 | 3 | 1 | 146 | — | 2 | 14 |
| Collin | 160 | 101 | 33 | 53 | 3 | 13 | 64 | 19 | 55 | 6 | 3 | — | 140 | 1 | 49 | — | — | 2 | 15 |
| Collingsworth | 1,483 | 456 | 4 | 13 | — | 4 | — | — | — | 1 | 1 | 77 | 8 | — | 4 | 3 | 2 | 3 | 13 |
| Colorado | 579 | 164 | 28 | 85 | — | 38 | 11 | 10 | 11 | 5 | 3 | — | 26 | — | 7 | 28 | 2 | 1 | 15 |
| Comal | 732 | 280 | 21 | 259 | 5 | 92 | 26 | 15 | 24 | 11 | 11 | 49 | 94 | 1 | 7 | — | — | 4 | 16 |
| Comanche | 1,221 | 337 | 8 | 8 | — | 1 | 5 | 5 | 5 | 4 | 3 | 1 | 41 | 1 | 6 | 8 | — | 1 | 16 |
| Concho | 373 | 137 | 4 | 14 | — | 4 | 1 | 1 | 1 | 1 | 1 | — | 16 | — | 2 | 70 | 1 | 4 | 15 |
| Cooke | 247 | 86 | 25 | 82 | — | 24 | 13 | 9 | 11 | 3 | 2 | 1 | 30 | 1 | 12 | 545 | — | 2 | 16 |
| Coryell | 173 | 96 | 32 | 28 | 3 | 6 | 9 | 8 | 7 | 10 | 2 | 2 | 13 | — | 3 | — | — | 1 | 15 |
| Cottle | 59 | 33 | 9 | 3 | — | 1 | — | — | — | 1 | 1 | 5 | 5 | — | — | 9 | 1 | 1 | 12 |
| Crane | 204 | 83 | 34 | 59 | — | 2 | — | — | — | — | — | — | 1 | — | 11 | 1,304 | 2 | 3 | 10 |
| Crockett | 1,665 | 820 | 104 | 13 | — | 2 | 2 | — | 2 | 1 | 1 | 5 | 6 | — | 6 | 348 | 1 | 3 | 15 |
| Crosby | 305 | 106 | — | 37 | — | 7 | 1 | — | 1 | — | 1 | 1 | 8 | 1 | 3 | 393 | — | 2 | 13 |
| Culberson | 722 | 312 | 11 | 15 | — | 8 | 1 | — | — | 1 | — | 13 | 2 | — | 2 | 163 | — | 7 | 12 |
| Dallam | 521 | 207 | — | 22 | — | 3 | — | — | — | — | — | 1 | — | — | 8 | — | 2 | 3 | 8 |
| Dallas | 501 | 256 | 43 | 70 | — | 15 | 26 | 20 | 18 | 19 | 7 | 3 | 282 | 2 | 459 | — | — | 2 | 15 |
| Dawson | 603 | 251 | — | 22 | 1 | 4 | 1 | 1 | 1 | — | — | 1 | — | — | 13 | 734 | — | 2 | 12 |
| DeWitt | 583 | 248 | 85 | 33 | — | 10 | 3 | 3 | 3 | 4 | 3 | 1 | 11 | — | 10 | 45 | 1 | 2 | 16 |
| Deaf Smith | 1,057 | 279 | — | 100 | — | 5 | 1 | 1 | 1 | 1 | 1 | 1 | 8 | — | 12 | — | — | 2 | 13 |
| Delta | 30 | 14 | 11 | 9 | — | 3 | 2 | 2 | 2 | 1 | 2 | — | 21 | — | 1 | — | — | 2 | 13 |
| Denton | 616 | 251 | 74 | 313 | 11 | 98 | 69 | 33 | 59 | 10 | 4 | 1 | 120 | 2 | 55 | 8 | — | 2 | 17 |
| Dickens | 612 | 133 | 16 | 14 | — | 3 | — | — | — | — | — | 10 | — | — | — | 73 | — | 3 | 8 |
| Dimmit | 553 | 207 | 45 | 26 | — | 9 | 5 | 4 | 5 | 1 | 1 | 1 | 2 | — | — | 250 | — | 1 | 14 |
| Donley | 992 | 288 | — | 22 | — | 5 | — | — | — | 1 | 2 | 53 | 15 | 1 | — | — | 1 | 2 | 11 |
| Duval | 702 | 253 | 34 | 29 | — | 8 | 3 | 2 | 3 | — | — | 1 | — | — | 1 | 219 | — | 3 | 12 |
| Eastland | 993 | 300 | 1 | 27 | — | 3 | 8 | 5 | 8 | — | 2 | 4 | 9 | 2 | 13 | 192 | — | 1 | 15 |
| Ector | 931 | 418 | 14 | 77 | — | 15 | 1 | 1 | 1 | — | — | — | — | — | 62 | 3,394 | 1 | 4 | 12 |
| Edwards | 613 | 75 | — | 4 | — | 2 | 1 | 1 | 1 | 1 | 1 | 36 | 9 | — | 1 | 18 | 1 | 1 | 15 |
| El Paso | 1,950 | 794 | 27 | 379 | 1 | 34 | 18 | 12 | 15 | 1 | 3 | — | 24 | — | 38 | — | — | — | 13 |
| Ellis | 384 | 210 | 40 | 95 | 1 | 27 | 42 | 19 | 30 | 5 | 3 | 1 | 42 | 2 | 13 | 4 | — | 3 | 17 |
| Erath | 570 | 214 | 15 | 92 | 1 | 26 | 6 | 5 | 6 | — | — | — | 74 | — | 6 | 10 | — | 1 | 13 |
| Falls | 243 | 64 | 11 | 21 | — | 8 | 5 | 3 | 5 | 4 | 1 | 1 | 19 | — | 2 | — | 2 | 8 | 15 |
| Fannin | 146 | 75 | 25 | 64 | — | 22 | 18 | 11 | 18 | 4 | 1 | — | 21 | 2 | 4 | — | — | 2 | 14 |
| Fayette | 899 | 348 | 155 | 59 | — | 15 | 16 | 11 | 16 | 3 | 1 | 1 | 27 | — | 5 | 34 | 1 | 12 | 16 |
| Fisher | 68 | 51 | 18 | 5 | — | 1 | — | — | — | 1 | 1 | — | 5 | — | 1 | 208 | 3 | 3 | 12 |
| Floyd | 496 | 209 | — | 19 | — | 4 | — | — | — | — | — | 45 | — | — | 3 | — | — | 3 | 7 |
| Foard | 104 | 25 | — | 2 | 1 | 1 | 1 | 1 | 1 | 1 | — | 2 | 2 | — | 1 | 34 | 2 | 2 | 15 |
| Fort Bend | 1,025 | 452 | 16 | 442 | 5 | 206 | 188 | 116 | 168 | 8 | 3 | — | 99 | — | 67 | 98 | — | 2 | 15 |
| Franklin | 147 | 48 | 14 | 13 | — | 3 | 2 | 2 | 2 | 1 | — | 4 | 29 | 1 | 2 | 39 | 1 | 2 | 16 |
| Freestone | 534 | 340 | 19 | 86 | — | 26 | 14 | 10 | 13 | 2 | — | 5 | 10 | — | 11 | 53 | — | 6 | 14 |
| Frio | 772 | 247 | 125 | 22 | — | 6 | 6 | 5 | 5 | 1 | 1 | — | 9 | — | 5 | 184 | — | 5 | 14 |
| Gaines | 1,866 | 874 | 1 | 104 | 2 | 7 | 7 | 6 | 7 | — | — | 3 | — | — | 14 | 2,667 | — | 3 | 13 |
| Galveston | 355 | 213 | 9 | 116 | — | 48 | 97 | 66 | 80 | 2 | 9 | 1 | 469 | — | 77 | 36 | — | 1 | 15 |
| Garza | 181 | 85 | — | 18 | — | 5 | 2 | — | — | 1 | 2 | — | 7 | 1 | 4 | 892 | — | 3 | 12 |
| Gillespie | 811 | 310 | 1 | 99 | — | 29 | 3 | 1 | 2 | 1 | 2 | 33 | 24 | — | 6 | — | 3 | 4 | 15 |
| Glasscock | 1,299 | 410 | 1 | 6 | — | 2 | — | — | — | — | — | — | — | — | 4 | 329 | 2 | 4 | 9 |
| Goliad | 559 | 186 | 16 | 10 | — | 6 | 2 | 2 | 2 | 3 | 5 | 1 | 21 | — | 4 | 28 | 4 | 1 | 16 |
| Gonzales | 736 | 305 | 300 | 56 | — | 7 | 13 | 6 | 12 | 7 | 5 | 5 | 31 | — | 2 | 47 | 1 | 5 | 16 |
| Gray | 547 | 176 | 1 | 44 | — | 12 | 2 | 2 | 2 | — | — | — | 2 | — | 12 | 219 | 1 | 1 | 13 |
| Grayson | 383 | 243 | 52 | 230 | 5 | 47 | 34 | 17 | 31 | 2 | 2 | 2 | 58 | 1 | 19 | 131 | — | 2 | 17 |
| Gregg | 148 | 94 | 2 | 41 | — | 9 | 19 | 14 | 13 | 4 | 3 | — | 62 | — | 52 | 80 | 2 | 2 | 15 |
| Grimes | 366 | 231 | 32 | 72 | 1 | 26 | 23 | 13 | 20 | 1 | 2 | 7 | 25 | 1 | 6 | 14 | — | 7 | 17 |
| Guadalupe | 664 | 178 | 122 | 25 | — | 8 | 21 | 7 | 17 | 5 | 4 | 15 | 53 | — | 7 | 63 | — | 4 | 15 |
| Hale | 822 | 157 | — | 75 | — | 20 | 2 | 2 | 2 | 1 | 1 | — | 5 | — | 23 | 126 | — | 3 | 13 |
| Hall | 679 | 200 | 2 | 5 | — | 2 | 2 | — | 2 | 1 | 1 | 19 | 1 | — | 2 | — | 3 | 2 | 14 |
| Hamilton | 216 | 100 | 19 | 11 | — | 6 | 3 | 3 | 3 | 2 | 2 | — | 16 | — | 1 | — | — | 1 | 13 |
| Hansford | 393 | 172 | — | 13 | — | 5 | 2 | 1 | 2 | 1 | 2 | 1 | 4 | 1 | — | 13 | 1 | 1 | 15 |
| Hardeman | 450 | 118 | 1 | 8 | — | 2 | 2 | 1 | 2 | 1 | 1 | 8 | 4 | — | 5 | 34 | 2 | 2 | 16 |
| Hardin | 599 | 183 | 9 | 63 | — | 24 | 12 | 12 | 12 | 3 | 9 | 1 | 31 | — | 9 | 155 | — | 1 | 15 |
| Harris | 3,419 | 1,197 | 25 | 2,648 | 6 | 1,118 | 935 | 733 | 737 | 54 | 30 | 1 | 703 | 3 | 1,001 | 122 | — | 1 | 17 |
| Harrison | 381 | 184 | 3 | 91 | — | 36 | 32 | 25 | 30 | — | 1 | 4 | 92 | — | 22 | 109 | 2 | 2 | 15 |
| Hartley | 268 | 144 | — | 19 | — | 2 | 1 | 1 | 1 | — | 1 | 1 | 3 | — | — | 12 | 2 | 3 | 13 |
| Haskell | 1,000 | 620 | — | 20 | — | 5 | 2 | 1 | 2 | 1 | 1 | 7 | 5 | 1 | 4 | 119 | 1 | 1 | 16 |
| Hays | 1,074 | 538 | 18 | 191 | 11 | 87 | 30 | 12 | 27 | 12 | 9 | 61 | 121 | — | 12 | — | — | 6 | 15 |
| Hemphill | 638 | 228 | — | 8 | — | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 4 | — | 5 | 65 | 1 | 1 | 15 |
| Henderson | 789 | 413 | 9 | 185 | 1 | 66 | 23 | 17 | 23 | 2 | 3 | 26 | 64 | 2 | 14 | 24 | 2 | 4 | 18 |
| Hidalgo | 1,069 | 549 | 1,562 | 74 | 1 | 11 | 38 | 31 | 35 | 5 | 8 | — | 128 | — | 49 | 67 | 1 | 2 | 16 |
| Hill | 254 | 126 | 36 | 89 | — | 34 | 19 | 16 | 19 | 5 | 2 | 1 | 43 | 1 | 2 | 4 | — | 3 | 16 |
| Hockley | 404 | 208 | — | 51 | — | 13 | — | — | — | — | — | 1 | — | — | 18 | 2,525 | — | 2 | 8 |
| Hood | 329 | 155 | 26 | 247 | — | 63 | 21 | 16 | 19 | 2 | 1 | 6 | 97 | 1 | 9 | 12 | — | 1 | 16 |
| Hopkins | 81 | 56 | 40 | 52 | — | 9 | 5 | 5 | 5 | — | — | 1 | 40 | 2 | 5 | 22 | 1 | 2 | 15 |
| Houston | 404 | 98 | 14 | 25 | — | 16 | 10 | 9 | 9 | 4 | 4 | 4 | 14 | 1 | 7 | 55 | 3 | 4 | 17 |
| Howard | 753 | 499 | — | 8 | — | 1 | 8 | 5 | 7 | — | 2 | 3 | 6 | — | 32 | 1,284 | — | 3 | 13 |
| Hudspeth | 828 | 378 | 71 | 38 | — | 4 | 4 | 2 | 3 | — | 1 | 11 | 8 | — | — | — | — | 3 | 12 |
| Hunt | 162 | 59 | 23 | 76 | — | 16 | 39 | 18 | 33 | 5 | 2 | — | 47 | — | 17 | 2 | — | 3 | 14 |
| Hutchinson | 291 | 130 | — | 61 | — | 6 | 30 | 18 | 3 | — | 1 | 1 | 33 | 1 | 18 | 265 | 1 | 1 | 15 |
| Irion | 601 | 255 | 1 | 16 | — | 3 | — | — | — | 1 | — | 4 | 7 | — | 4 | 174 | 1 | 3 | 12 |
| Jack | 449 | 264 | — | 16 | — | 4 | 2 | 2 | 2 | 3 | 2 | 5 | 15 | 1 | 4 | 288 | — | 1 | 15 |
| Jackson | 559 | 218 | 19 | 43 | — | 19 | 17 | 14 | 15 | 5 | 6 | 3 | 58 | 1 | 7 | 251 | 1 | 1 | 17 |
| Jasper | 490 | 251 | 11 | 80 | — | 26 | 12 | 10 | 9 | 1 | 5 | 1 | 23 | 1 | 12 | 31 | — | 2 | 16 |
| Jeff Davis | 530 | 198 | 1 | 27 | — | 14 | 3 | 2 | 3 | — | — | 37 | 3 | — | 1 | — | — | 6 | 12 |
| Jefferson | 428 | 325 | 16 | 29 | — | 7 | 178 | 111 | 101 | 8 | 18 | 1 | 119 | — | 82 | 115 | — | 1 | 15 |
| Jim Hogg | 83 | 36 | 28 | 8 | — | 1 | 1 | 1 | 1 | — | — | — | — | — | 1 | 9 | — | 3 | 11 |
| Jim Wells | 611 | 153 | 11 | 42 | — | 12 | 4 | 4 | 4 | 3 | 2 | — | 6 | 1 | 19 | 30 | — | 2 | 15 |
| Johnson | 604 | 261 | 58 | 258 | 2 | 61 | 49 | 19 | 46 | 2 | 1 | 2 | 43 | 1 | 11 | 39 | — | 2 | 17 |
| Jones | 1,465 | 874 | — | 3 | — | — | 5 | 5 | 5 | 4 | 4 | — | 43 | 1 | 15 | 242 | — | 2 | 13 |
| Karnes | 434 | 361 | 209 | 25 | 1 | 6 | 4 | 3 | 4 | 5 | 3 | 1 | 26 | — | 6 | 77 | 2 | 5 | 17 |
| Kaufman | 99 | 31 | 20 | 4 | — | 1 | 36 | 14 | 31 | 5 | 3 | — | 41 | 2 | 6 | 10 | — | 3 | 15 |
| Kendall | 594 | 234 | 4 | 103 | 3 | 38 | 8 | 2 | 6 | 3 | 4 | 64 | 39 | — | 2 | — | 3 | 4 | 16 |
| Kenedy | 391 | 130 | 31 | 9 | — | 3 | 1 | — | 1 | — | — | 1 | 60 | — | 10 | 23 | — | 1 | 12 |
| Kent | 159 | 71 | 10 | 5 | — | 2 | — | — | — | — | — | 2 | 3 | — | 1 | 307 | — | 3 | 10 |
| Kerr | 578 | 140 | 8 | 195 | 1 | 104 | 3 | 1 | 2 | 9 | 7 | 71 | 57 | — | 7 | — | — | 4 | 15 |
| Kimble | 808 | 121 | — | 10 | — | 4 | 2 | 2 | 2 | 3 | 2 | 62 | 30 | — | — | — | 3 | 4 | 13 |
| King | 55 | 21 | 15 | 3 | — | 1 | — | — | — | 1 | 2 | 4 | 5 | — | — | 179 | 1 | 1 | 12 |
| Kinney | 308 | 168 | 5 | 7 | — | 3 | 1 | — | 1 | 2 | 3 | 10 | 11 | — | — | — | 1 | 2 | 13 |
| Kleberg | 407 | 142 | 13 | 34 | — | 13 | 7 | 5 | 7 | 1 | 3 | 1 | 119 | — | 46 | 14 | — | 1 | 15 |
| Knox | 1,228 | 707 | — | 18 | — | 2 | 3 | 1 | 3 | 1 | 3 | 17 | 20 | — | 19 | 53 | 2 | 2 | 15 |
| La Salle | 374 | 127 | 55 | 13 | — | 6 | 2 | 1 | 1 | 1 | 1 | 1 | 4 | — | 2 | 74 | — | 4 | 15 |
| Lamar | 149 | 47 | 27 | 5 | — | 2 | 18 | 13 | 15 | 1 | 2 | 1 | 25 | 2 | 8 | — | — | 4 | 15 |
| Lamb | 669 | 330 | — | 113 | — | 11 | — | — | — | — | — | — | — | — | 6 | 50 | — | 2 | 7 |
| Lampasas | 206 | 83 | 4 | 7 | 1 | 1 | 3 | 3 | 3 | 3 | 2 | 5 | 22 | — | — | — | 3 | 4 | 15 |
| Lavaca | 392 | 118 | 37 | 30 | — | 7 | 5 | 4 | 4 | 6 | 5 | 2 | 23 | — | 5 | 37 | 1 | 3 | 16 |
| Lee | 533 | 151 | 47 | 41 | — | 8 | 11 | 8 | 10 | 1 | 1 | 4 | 14 | — | 2 | 10 | — | 9 | 15 |
| Leon | 341 | 82 | 1 | 80 | — | 22 | 11 | 8 | 10 | 5 | 1 | 19 | 21 | — | 9 | 85 | — | 8 | 15 |
| Liberty | 584 | 225 | 14 | 182 | 2 | 78 | 43 | 16 | 31 | 9 | 6 | 6 | 25 | — | 17 | 105 | — | 1 | 16 |
| Limestone | 351 | 125 | 11 | 38 | — | 12 | 19 | 10 | 15 | 2 | 2 | 5 | 24 | — | 4 | 26 | 3 | 6 | 16 |
| Lipscomb | 154 | 79 | — | 11 | — | 4 | 1 | — | 1 | 1 | 1 | 1 | 3 | — | 1 | 40 | 1 | 1 | 14 |
| Live Oak | 545 | 115 | 67 | 22 | 1 | 6 | 7 | 7 | 7 | 4 | 6 | — | 24 | 1 | 9 | 69 | — | 4 | 16 |
| Llano | 333 | 108 | — | 60 | — | 17 | 3 | 2 | 3 | 3 | 4 | 14 | 30 | 1 | 4 | — | — | 3 | 14 |
| Loving | 113 | 64 | 10 | 8 | — | 1 | 1 | — | — | 1 | — | 3 | 4 | 1 | 2 | 561 | 3 | 3 | 14 |
| Lubbock | 900 | 343 | — | 234 | — | 70 | 7 | 6 | 6 | 1 | 1 | 7 | 34 | — | 62 | 224 | — | 2 | 14 |
| Lynn | 429 | 277 | — | 25 | — | 6 | — | — | — | — | — | 1 | — | — | 9 | 34 | — | 2 | 8 |
| Madison | 103 | 43 | 35 | 22 | — | 8 | 9 | 8 | 9 | 4 | 1 | — | 4 | — | 2 | 53 | — | 8 | 14 |
| Marion | 138 | 43 | 5 | 32 | — | 17 | 10 | 5 | 7 | 4 | 3 | 1 | 53 | 1 | 2 | 36 | 3 | 2 | 17 |
| Martin | 340 | 145 | 10 | 63 | — | 6 | — | — | — | — | — | 3 | — | — | 15 | 422 | — | 3 | 9 |
| Mason | 697 | 216 | — | 8 | — | 3 | 1 | 1 | 1 | 2 | 2 | 29 | 10 | — | — | — | 2 | 4 | 13 |
| Matagorda | 577 | 276 | 30 | 80 | — | 44 | 41 | 24 | 39 | 7 | 7 | — | 144 | — | 12 | 63 | 1 | 1 | 15 |
| Maverick | 185 | 72 | 4 | 2 | — | — | 14 | 7 | 12 | — | 2 | — | 19 | — | 2 | 338 | — | 1 | 12 |
| McCulloch | 510 | 163 | — | 33 | — | 9 | 1 | 1 | 1 | 1 | 3 | 14 | 23 | 1 | 3 | 22 | 2 | 4 | 16 |
| McLennan | 483 | 216 | 61 | 149 | 2 | 64 | 18 | 10 | 14 | 4 | 4 | 1 | 96 | 1 | 33 | — | — | 3 | 16 |
| McMullen | 370 | 70 | 53 | 7 | — | 3 | 3 | 2 | 2 | 3 | 3 | — | 13 | — | 2 | 77 | — | 7 | 14 |
| Medina | 1,506 | 351 | 20 | 75 | — | 38 | 10 | 7 | 9 | 6 | 7 | 53 | 29 | 1 | 3 | 43 | — | 8 | 16 |
| Menard | 1,009 | 503 | — | 11 | — | 4 | 2 | 2 | 2 | 3 | 1 | 13 | 3 | — | — | 29 | 3 | 3 | 14 |
| Midland | 766 | 346 | 3 | 162 | — | 36 | 6 | 1 | 5 | — | — | 2 | — | — | 73 | 460 | 1 | 3 | 13 |
| Milam | 483 | 196 | 5 | 36 | — | 7 | 10 | 3 | 9 | 5 | 3 | 10 | 32 | — | 7 | 170 | 1 | 9 | 16 |
| Mills | 94 | 57 | 2 | 16 | — | 5 | 3 | 2 | 2 | 1 | 1 | — | 5 | — | 1 | — | 3 | 3 | 14 |
| Mitchell | 808 | 218 | — | 35 | — | 2 | 3 | 2 | 1 | 2 | 4 | 3 | 10 | 2 | 5 | 1,246 | — | 1 | 15 |
| Montague | 631 | 409 | 7 | 43 | 1 | 13 | 5 | 4 | 5 | — | 2 | 9 | 6 | 2 | 7 | 370 | — | 1 | 16 |
| Montgomery | 1,101 | 251 | 41 | 913 | 13 | 322 | 247 | 160 | 221 | 21 | 10 | — | 141 | 1 | 68 | 89 | — | 1 | 16 |
| Moore | 609 | 255 | — | 61 | 1 | 11 | 15 | 5 | 15 | 1 | 1 | — | 6 | — | 13 | 47 | 2 | 2 | 15 |
| Morris | 171 | 67 | 12 | 14 | — | 3 | 8 | 6 | 8 | 2 | 1 | 2 | 36 | — | 6 | 1 | 2 | 3 | 16 |
| Motley | 513 | 234 | 11 | 13 | — | 3 | — | — | — | — | — | 18 | 1 | — | — | 9 | 3 | 4 | 10 |
| Nacogdoches | 498 | 350 | — | 98 | — | 15 | 9 | 7 | 7 | 4 | 1 | 8 | 42 | 1 | 11 | 20 | 3 | 4 | 16 |
| Navarro | 268 | 166 | 48 | 22 | — | 2 | 15 | 13 | 14 | 3 | 3 | — | 97 | 3 | 9 | 93 | 3 | 8 | 16 |
| Newton | 371 | 152 | 10 | 28 | — | 10 | 6 | 5 | 5 | 7 | 9 | 2 | 27 | — | 1 | 43 | — | 2 | 15 |
| Nolan | 514 | 96 | — | 67 | — | 3 | 3 | 1 | 3 | — | 1 | — | 2 | 1 | 9 | 264 | — | 3 | 13 |
| Nueces | 371 | 93 | 23 | 16 | 1 | 3 | 106 | 75 | 75 | 5 | 11 | 1 | 328 | — | 104 | 53 | 1 | 1 | 17 |
| Ochiltree | 234 | 132 | — | 21 | — | 6 | — | — | — | — | — | 1 | 1 | — | 4 | 111 | 1 | 1 | 10 |
| Oldham | 340 | 85 | — | 10 | — | 5 | — | — | — | — | — | 4 | 3 | — | — | 21 | 2 | 2 | 9 |
| Orange | 530 | 334 | 5 | 86 | — | 45 | 49 | 38 | 24 | 13 | 11 | — | 112 | — | 24 | 29 | — | 1 | 14 |
| Palo Pinto | 83 | 50 | — | 25 | 1 | 4 | 22 | 12 | 9 | 4 | 3 | — | 36 | 2 | 13 | 125 | — | 1 | 15 |
| Panola | 171 | 100 | 3 | 53 | — | 21 | 8 | 7 | 6 | 2 | 2 | — | 18 | 1 | 18 | 165 | 1 | 1 | 16 |
| Parker | 765 | 300 | 33 | 314 | 6 | 78 | 31 | 18 | 28 | 5 | 4 | 4 | 44 | 2 | 31 | 29 | — | 1 | 17 |
| Parmer | 412 | 257 | — | 63 | 1 | 6 | — | — | — | — | — | — | — | — | 5 | — | — | 2 | 7 |
| Pecos | 899 | 416 | 145 | 35 | — | 11 | — | — | — | 2 | 2 | 24 | 15 | — | 12 | 899 | 8 | 10 | 13 |
| Polk | 878 | 275 | 11 | 178 | 1 | 75 | 35 | 29 | 31 | 4 | 3 | 9 | 38 | 1 | 6 | 50 | — | 2 | 17 |
| Potter | 364 | 113 | 1 | 46 | — | 14 | 16 | 2 | 14 | 2 | 1 | 2 | 21 | — | 21 | 21 | 4 | 2 | 16 |
| Presidio | 810 | 258 | — | 19 | — | 7 | 2 | 1 | 2 | 1 | 6 | 56 | 13 | — | — | — | — | 2 | 12 |
| Rains | 69 | 42 | 15 | 19 | — | — | 10 | 8 | 9 | — | 1 | — | 13 | — | 1 | 1 | 1 | 2 | 13 |
| Randall | 1,548 | 223 | — | 167 | — | 31 | 6 | 2 | 5 | 1 | 1 | 1 | 21 | — | 12 | — | 2 | 2 | 14 |
| Reagan | 1,134 | 406 | 130 | 39 | — | 1 | 1 | 1 | 1 | — | — | — | — | — | 12 | 266 | 2 | 2 | 12 |
| Real | 100 | 48 | — | 30 | — | 11 | — | — | — | 1 | 1 | 31 | 11 | — | — | — | 1 | 2 | 10 |
| Red River | 268 | 119 | 94 | 17 | — | 3 | 7 | 5 | 6 | 1 | 1 | 2 | 16 | — | 1 | 23 | — | 6 | 15 |
| Reeves | 890 | 467 | 239 | 39 | — | 2 | 11 | 4 | 6 | 2 | 5 | 15 | 13 | — | 13 | 701 | 3 | 6 | 16 |
| Refugio | 414 | 186 | 14 | 18 | — | 6 | 6 | 4 | 6 | 5 | 3 | 1 | 35 | — | 20 | 313 | 1 | 1 | 16 |
| Roberts | 339 | 106 | — | 32 | — | 2 | 1 | 1 | 1 | — | — | 2 | 1 | — | 4 | 39 | 1 | 1 | 13 |
| Robertson | 949 | 356 | 2 | 44 | 1 | 12 | 15 | 14 | 13 | 3 | 2 | 11 | 24 | 1 | 4 | 14 | 1 | 8 | 18 |
| Rockwall | 12 | 8 | — | — | — | — | 8 | 4 | 8 | 1 | — | — | 18 | — | 7 | — | — | 3 | 9 |
| Runnels | 387 | 268 | 7 | 19 | — | 1 | — | — | — | 2 | 2 | 2 | 34 | — | 12 | 63 | — | 1 | 12 |
| Rusk | 623 | 141 | 2 | 107 | — | 35 | 13 | 10 | 10 | 1 | 3 | 4 | 47 | 3 | 17 | 212 | 3 | 2 | 17 |
| Sabine | 212 | 146 | 3 | 23 | — | 10 | 13 | 9 | 13 | 2 | — | 6 | 19 | — | 1 | 4 | 3 | 4 | 15 |
| San Augustine | 196 | 152 | 1 | 27 | — | 12 | 6 | 3 | 5 | 1 | 2 | 9 | 23 | — | 1 | 19 | 3 | 3 | 16 |
| San Jacinto | 525 | 187 | 10 | 115 | 2 | 33 | 11 | 11 | 10 | 4 | 1 | 14 | 28 | — | 3 | 17 | — | 1 | 16 |
| San Patricio | 482 | 191 | 25 | 23 | 4 | 8 | 50 | 29 | 26 | 2 | 5 | 1 | 27 | — | 46 | 73 | — | 1 | 16 |
| San Saba | 507 | 228 | — | 22 | 1 | 8 | 1 | 1 | 1 | 1 | 1 | 83 | 12 | — | 1 | — | 2 | 3 | 15 |
| Schleicher | 1,222 | 554 | — | 6 | — | 3 | 1 | 1 | 1 | — | — | 1 | — | — | 1 | 60 | 1 | 2 | 12 |
| Scurry | 320 | 116 | 1 | 11 | — | 5 | 1 | 1 | 1 | 2 | 3 | 7 | 14 | 1 | 21 | 1,719 | — | 1 | 16 |
| Shackelford | 139 | 88 | — | 2 | — | — | 1 | 1 | 1 | 4 | 2 | 5 | 7 | — | 2 | 357 | — | — | 12 |
| Shelby | 147 | 106 | — | 57 | — | 16 | 11 | 10 | 9 | 3 | — | 2 | 17 | — | 7 | 68 | 3 | 1 | 14 |
| Sherman | 450 | 172 | — | 7 | — | 2 | — | — | — | — | — | 1 | 1 | — | — | 16 | 2 | 2 | 9 |
| Smith | 627 | 250 | — | 214 | — | 50 | 27 | 21 | 25 | — | — | 8 | 55 | 1 | 37 | 91 | 3 | 2 | 14 |
| Somervell | 148 | 42 | 8 | 30 | — | 23 | 16 | 9 | 16 | 2 | 3 | 3 | 19 | 1 | 2 | 5 | — | 1 | 16 |
| Starr | 567 | 209 | 530 | 15 | — | 2 | 4 | 4 | 4 | 1 | 4 | — | 23 | 1 | 18 | 65 | — | 3 | 15 |
| Stephens | 395 | 286 | — | 2 | — | — | 2 | 1 | 2 | 3 | 3 | 4 | 26 | 1 | 7 | 757 | — | — | 13 |
| Sterling | 551 | 299 | — | 4 | — | 2 | — | — | — | 2 | 1 | 10 | 3 | — | 3 | 111 | 1 | 3 | 12 |
| Stonewall | 76 | 44 | 25 | 2 | — | — | — | — | — | 2 | 2 | 4 | 7 | — | 5 | 385 | — | 2 | 11 |
| Sutton | 643 | 317 | — | 11 | — | 5 | 2 | 2 | 2 | — | — | 2 | 2 | — | 5 | 30 | 1 | 1 | 13 |
| Swisher | 1,409 | 137 | — | 17 | — | 2 | 1 | — | 1 | — | — | — | — | — | 11 | — | — | 2 | 8 |
| Tarrant | 987 | 535 | 67 | 402 | 1 | 92 | 26 | 19 | 18 | 12 | 10 | 2 | 332 | 5 | 238 | 15 | — | 2 | 17 |
| Taylor | 557 | 320 | — | 8 | — | 4 | 3 | 3 | 3 | 4 | 2 | 5 | 68 | 1 | 19 | 123 | 1 | 3 | 16 |
| Terrell | 154 | 87 | 2 | 21 | — | 1 | — | — | — | 2 | 2 | 13 | 26 | — | — | 2 | 1 | 1 | 12 |
| Terry | 452 | 225 | — | 29 | — | 3 | — | — | — | — | — | 3 | — | — | 5 | 589 | — | 2 | 8 |
| Throckmorton | 155 | 125 | — | — | — | — | 1 | 1 | 1 | 1 | — | 2 | 5 | — | 1 | 269 | — | 1 | 11 |
| Titus | 523 | 80 | 20 | 5 | — | 2 | 12 | 7 | 11 | 2 | 3 | 3 | 51 | 2 | 9 | 44 | 2 | 3 | 17 |
| Tom Green | 1,170 | 231 | 33 | 96 | — | 16 | 1 | — | 1 | 10 | 10 | 14 | 53 | 3 | 22 | 119 | — | 3 | 15 |
| Travis | 1,526 | 1,012 | 26 | 252 | 19 | 54 | 48 | 20 | 42 | 29 | 27 | 110 | 346 | 2 | 85 | 2 | 1 | 9 | 18 |
| Trinity | 106 | 44 | 6 | 68 | 1 | 16 | 12 | 11 | 11 | 1 | — | 1 | 15 | — | — | 3 | 3 | 5 | 15 |
| Tyler | 599 | 86 | 20 | 58 | — | 20 | 4 | 4 | 4 | 1 | 2 | 2 | 15 | 1 | 4 | 32 | — | 2 | 16 |
| Upshur | 221 | 106 | 9 | 97 | — | 13 | 10 | 9 | 9 | 2 | 2 | 1 | 36 | — | 8 | 46 | 3 | 2 | 16 |
| Upton | 688 | 223 | 3 | 23 | — | 3 | — | — | — | — | — | — | — | — | 10 | 689 | 1 | 3 | 9 |
| Uvalde | 660 | 218 | 28 | 67 | 2 | 19 | 7 | 3 | 4 | 12 | 11 | 27 | 38 | — | 1 | — | 2 | 7 | 16 |
| Val Verde | 674 | 327 | — | 50 | — | 34 | 4 | 2 | 4 | 4 | 13 | 28 | 69 | 1 | 3 | 11 | 1 | 1 | 16 |
| Van Zandt | 399 | 190 | 10 | 101 | — | 18 | 13 | 9 | 12 | 4 | — | 1 | 26 | 1 | 9 | 44 | 2 | 2 | 16 |
| Victoria | 404 | 133 | 16 | 88 | — | 37 | 24 | 20 | 21 | 6 | 6 | 1 | 28 | 1 | 22 | 127 | 1 | 1 | 17 |
| Walker | 209 | 113 | 34 | 89 | — | 31 | 20 | 12 | 18 | 8 | 3 | 1 | 16 | — | 8 | 11 | — | 7 | 15 |
| Waller | 429 | 129 | 10 | 116 | 4 | 49 | 68 | 20 | 53 | — | 2 | — | 11 | — | 6 | 49 | — | 2 | 14 |
| Ward | 816 | 491 | 19 | 138 | — | 6 | — | — | — | — | 1 | — | 2 | — | 17 | 1,198 | 4 | 4 | 11 |
| Washington | 504 | 250 | 29 | 44 | — | 20 | 6 | 3 | 6 | 4 | 2 | 5 | 19 | — | 5 | 7 | — | 6 | 15 |
| Webb | 340 | 129 | 98 | 29 | — | 10 | 18 | 7 | 15 | 5 | 9 | 6 | 61 | — | 17 | 86 | 1 | 5 | 16 |
| Wharton | 1,058 | 259 | 24 | 71 | — | 34 | 16 | 10 | 14 | 5 | 4 | — | 47 | — | 13 | 134 | 1 | 1 | 15 |
| Wheeler | 712 | 229 | 3 | 28 | — | 6 | 1 | 1 | 1 | 2 | 2 | 36 | 11 | — | 7 | 100 | 1 | 2 | 16 |
| Wichita | 175 | 37 | — | 134 | — | 1 | 7 | 7 | 6 | 4 | 6 | 3 | 35 | 1 | 34 | 1,426 | — | 1 | 15 |
| Wilbarger | 1,005 | 539 | — | 50 | — | 3 | 8 | 5 | 5 | 1 | 1 | 14 | 7 | — | 4 | 248 | — | 2 | 14 |
| Willacy | 87 | 61 | 175 | 7 | — | — | 6 | 4 | 6 | — | — | — | 23 | — | 4 | 39 | 1 | 1 | 12 |
| Williamson | 789 | 474 | 28 | 136 | 4 | 32 | 72 | 18 | 61 | 19 | 16 | 34 | 100 | 2 | 20 | 4 | 3 | 9 | 18 |
| Wilson | 529 | 193 | 206 | 73 | — | 19 | 8 | 5 | 6 | 2 | 2 | 15 | 31 | — | 2 | 67 | — | 4 | 15 |
| Winkler | 438 | 306 | 36 | 97 | — | 4 | — | — | — | — | — | 2 | — | — | 17 | 793 | 4 | 5 | 10 |
| Wise | 354 | 165 | 21 | 130 | 7 | 35 | 23 | 15 | 19 | 4 | 3 | — | 31 | 1 | 11 | 77 | — | 1 | 16 |
| Wood | 451 | 213 | 5 | 128 | 1 | 23 | 19 | 19 | 19 | 3 | 4 | 6 | 46 | 1 | 18 | 188 | 3 | 2 | 18 |
| Yoakum | 229 | 97 | — | 33 | — | 4 | — | — | — | — | — | — | — | — | 18 | 2,700 | — | 2 | 7 |
| Young | 482 | 466 | — | 3 | — | 1 | 4 | 4 | 4 | 2 | 2 | 2 | 13 | 1 | 2 | 523 | — | 1 | 15 |
| Zapata | 91 | 45 | 28 | 3 | — | — | 2 | 2 | 2 | — | — | 1 | 10 | — | 1 | 39 | — | 2 | 12 |
| Zavala | 764 | 237 | 49 | 14 | — | 4 | 2 | 2 | 2 | 1 | 1 | — | 11 | — | 1 | 39 | — | 2 | 14 |
