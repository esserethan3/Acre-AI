# Acre AI showcase: evidence and selection note (2026-10-13)

This note records what the film's figures rest on and how the eight tracts were chosen. Every figure was
read from the running portal (`http://127.0.0.1:8320`) by `platform/video/showcase/build_facts.py` on
2026-10-13 and written to `properties.json`; the cards, the end table and this note are built
from that file. The index snapshot is `cad_local/index` (92,026 parcels in 252 counties, model dsl-2 of
2026-10-08 behind the screen); no score or ranking is shown in the film.

## 1. How the tracts were chosen

1. The statewide ask "Texas, 500 acres or larger, develop and sell lots, show me the best" was run on
   2026-10-13: 92,026 tracts analysed, 71,745 meet the hard requirements and pass the eligibility gates,
   and the portal returned its 300 highest-ranked.
2. Each of the 300 was assigned to its nearest metro (straight-line distance to the city centre).
3. In each of eight markets the highest-ranked tract was taken, with two judgment calls:
   - **Dallas.** The screen's first tract statewide (Dallas 65003826510010000, 551 acres, Sunnyvale) is
     left out: 32% of it lies in the 1% floodplain and 22% in a regulatory floodway. The south and east
     Dallas tracts shown (Ellis, Hunt) are the next in their markets.
   - **Houston.** The first Houston-area tract (Chambers 00022-07000-00000-220101, 740 acres) has 10% in
     the floodplain, a floodway, and eight pipeline crossings taking 24 acres. The tract shown (Chambers
     00023-00000-00800-350001) is the next with no floodplain; it carries four crossings taking 6 acres.
   - **Fort Worth.** The first Fort Worth tract (Tarrant A 4-3, 587 acres) carries an access penalty on its
     record (the nearest mapped public road is 1,129 m from its centroid); the one shown (Tarrant A 4-7B02)
     is the next, with measured frontage.
4. The ranking decided the order of consideration only. The film presents the tracts in a geographic
   order and never states a score, a rank or the model's name.

## 2. The eight tracts

| # | Tract | Market | Roll acres | Outline acres | Jurisdiction | Water CCN | Sewer CCN | 1% floodplain | Floodway | Over 15% | Easements | Developable (est.) | Frontage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Denton A0972A-000-0008-0000 | Fort Worth, north | 550.7 | 571.7 | inside the city limits of Fort Worth | City of Fort Worth (100% of the parcel's polygon inside) | none certificated | 0.5 (0%) | 0.1 | 0.0 | pipeline easements 19.5 | 551.9 (97%), largest piece 549.5 | not measured |
| 2 | Tarrant A 4-7B02 | Fort Worth | 688.9 | 687.3 | inside the city limits of Fort Worth | City of Fort Worth (57% of the parcel's polygon inside) | none certificated | 24.2 (4%) | 0.0 | 1.3 | pipeline easements 21.2 | 640.8 (93%), largest piece 411.1 | 593 ft on TL0038 |
| 3 | Ellis 72.0061.000.007.00.105 | Dallas, south | 748.9 | 748.4 | inside the city limits of Red Oak | Rockett SUD (100% of the parcel's polygon inside) | none certificated | 5.9 (1%) | 3.4 | 14.3 | none mapped | 731.6 (98%), largest piece 660.1 | not measured |
| 4 | Hunt 0647-B440-0000-00 | Dallas, east | 872.1 | 871.9 | unincorporated, outside every city's extraterritorial jurisdiction | Caddo Basin SUD (100% of the parcel's polygon inside) | City of Greenville | 16.6 (2%) | 0.0 | 0.1 | pipeline easements 8.9 | 846.3 (97%), largest piece 388.8 | not measured |
| 5 | Bexar 34910-000-0042 | San Antonio | 891.6 | 894.8 | inside the city limits of San Antonio | San Antonio Water System (100% of the parcel's polygon inside) | San Antonio Water System | 54.0 (6%) | 0.0 | 9.9 | pipeline easements 4.6 | 829.2 (93%), largest piece 415.2 | none mapped |
| 6 | Travis 0456180304 | Austin | 1,012.2 | 1,011.6 | unincorporated, inside Austin's extraterritorial jurisdiction | Creedmoor Maha WSC (100% of the parcel's polygon inside) | City of Austin | 87.8 (9%) | 0.0 | 3.8 | pipeline easements 5.3, transmission easements 7.7 | 910.0 (90%), largest piece 702.2 | 1,254 ft on SH 45 |
| 7 | Comal 780802000100 | Hill Country | 1,515.2 | 1,511.9 | unincorporated, outside every city's extraterritorial jurisdiction | SJWTX Inc. (100% of the parcel's polygon inside) | none certificated | 85.7 (6%) | 0.0 | 50.8 | pipeline easements 2.5 | 1,376.5 (91%), largest piece 1,053.8 | 1,754 ft on SH 46 |
| 8 | Chambers 00023-00000-00800-350001 | Houston, east | 1,017.5 | 1,043.3 | unincorporated, inside Baytown's extraterritorial jurisdiction | Baytown Area Water Authority (100% of the parcel's polygon inside) | Gulf Coast Authority | 0.0 (0%) | 0.0 | 0.1 | pipeline easements 6.0 | 1,037.2 (99%), largest piece 790.1 | none mapped |

Acres on the roll are the district's legal acreage (StratMap LEGAL_AREA, 2026). Outline acres are the
mapped polygon. Easements use typical grant widths (50 ft pipeline, 100 ft transmission). Developable
acres are the portal's screening estimate: the outline less floodway, 1% floodplain, ground over 15%
grade and easements, each acre counted once. Wetlands are not measured on this host.

### Groundwater and drive times

| # | Tract | Supply wells within 2 mi | On the tract | Median depth (ft) | Median yield (gpm) | Drive-time estimates |
|---|---|---|---|---|---|---|
| 1 | Denton A0972A-000-0008-0000 | 83 | 1 | 400.0 | 14.0 | Fort Worth (468,159 jobs) ~32min, Dallas (961,049 jobs) ~69min, Irving (253,600 jobs) ~49min |
| 2 | Tarrant A 4-7B02 | 95 | 2 | 520.0 | 17.5 | Fort Worth (468,159 jobs) ~29min, Dallas (961,049 jobs) ~78min, Arlington (183,978 jobs) ~41min |
| 3 | Ellis 72.0061.000.007.00.105 | 6 | 0 | 1080.0 | 27.5 | Dallas (961,049 jobs) ~48min, Fort Worth (468,159 jobs) ~77min, Irving (253,600 jobs) ~60min |
| 4 | Hunt 0647-B440-0000-00 | 0 | 0 | — | — | Dallas (961,049 jobs) ~80min, Plano (258,108 jobs) ~65min, Greenville (16,899 jobs) ~15min |
| 5 | Bexar 34910-000-0042 | 11 | 1 | 650.0 | 70.0 | San Antonio (797,782 jobs) ~21min, Austin (823,259 jobs) ~124min, Schertz (19,981 jobs) ~19min |
| 6 | Travis 0456180304 | 13 | 3 | 520.0 | 20.0 | Austin (823,259 jobs) ~29min, San Antonio (797,782 jobs) ~120min, Buda (10,169 jobs) ~6min |
| 7 | Comal 780802000100 | 177 | 8 | 820.0 | 12.75 | San Antonio (797,782 jobs) ~44min, Austin (823,259 jobs) ~101min, New Braunfels (42,559 jobs) ~24min |
| 8 | Chambers 00023-00000-00800-350001 | 92 | 5 | 210.0 | 72.5 | Houston (1,851,257 jobs) ~69min, Baytown (32,127 jobs) ~17min, Pasadena (68,658 jobs) ~35min |

Wells are TWDB Submitted Drillers' Reports (supply uses only; the digitised record begins about 2000).
Drive times are the portal's straight-line estimates (miles × 1.45 at 44 mph), not routed.

### Open on every tract

- **1. Denton A0972A-000-0008-0000:** unknown inputs on the record: active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, line-extension distance and cost, owner mailed at the parcel address, road frontage, ft, utility capacity for new connections.
- **2. Tarrant A 4-7B02:** unknown inputs on the record: active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, line-extension distance and cost, road frontage, ft, utility capacity for new connections.
- **3. Ellis 72.0061.000.007.00.105:** unknown inputs on the record: active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, line-extension distance and cost, road frontage, ft, utility capacity for new connections.
- **4. Hunt 0647-B440-0000-00:** unknown inputs on the record: active mineral lease, assessed land value, confirmed service (will-serve letter), homestead exemption, line-extension distance and cost, road frontage, ft, utility capacity for new connections.
- **5. Bexar 34910-000-0042:** unknown inputs on the record: active mineral lease, assessed land value, confirmed service (will-serve letter), homestead exemption, line-extension distance and cost, owner mailed at the parcel address, road frontage, ft, utility capacity for new connections.
- **6. Travis 0456180304:** unknown inputs on the record: active mineral lease, confirmed service (will-serve letter), homestead exemption, line-extension distance and cost, owner mailed at the parcel address, utility capacity for new connections.
- **7. Comal 780802000100:** unknown inputs on the record: active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, line-extension distance and cost, utility capacity for new connections.
- **8. Chambers 00023-00000-00800-350001:** unknown inputs on the record: active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, line-extension distance and cost, owner mailed at the parcel address, road frontage, ft, utility capacity for new connections.

## 3. Sources and dates

| Layer | Source | Date or vintage |
|---|---|---|
| Parcels, outlines, legal acres | TxGIO StratMap Land Parcels 2026; the appraisal districts' outlines | Roll 2026; outlines fetched 2026-10-08 (Travis, Comal) and 2026-10-13 (the rest) |
| Flood | FEMA NFHL | Measured on the outline 2026-10-13 |
| Grade | USGS 3DEP, 10 m (Horn slope) | Measured 2026-10-13 |
| Pipelines, surveys | Railroad Commission of Texas public map service; GLO surveys via the RRC Surveys layer | Cached 2026-10-13 |
| Transmission | HIFLD lines (Travis only; no grid cache for the other counties) | As held |
| Roads and frontage | TxDOT roadway inventory and OpenStreetMap (Tarrant, Travis, Comal; no road cache for the other counties) | As held |
| Water and sewer CCNs | PUC CCN service areas | As held in the index |
| Water wells | TWDB Submitted Drillers' Reports | Cached 2026-10-13 |
| Aerial | USDA NAIP, 0.6 m | 2022 |
| Soils | USDA SSURGO, dominant component at the centroid | As held |
| Employment | Census LODES | As held |

## 4. What the film does not claim

- **No score, rank or grade.** The tracts are presented as what they are; the screen's ranking chose the order of consideration and is not shown.
- **A service area is not service.** A CCN is a duty to serve on request, not a connection, capacity or a will-serve letter. A city needs no CCN inside its own limits, so "no certificated sewer provider" inside a city means the city decides, not that there is no sewer.
- **Developable acres are an estimate** on the mapped outline, not a survey, a delineation, a flood study or an engineering determination.
- **Frontage is not access.** Where roads were not measured, access is a title question; where they were, frontage on a mapped road is still not legal access.
- **Drive times are straight-line estimates.**
- **Wells are context.** Depths and yields are the drillers' own reports, not a forecast of a new well.
- **No prices.** Assessed values are on the portal and are not prices; the film shows none.
- **One line was taken off the screen.** The portal prints the develop-and-sell-lots score in the site hero and in the land-records header. The recorder keeps the hero out of view and removes the score fragment from the records header before each records shot; the title card discloses this. Nothing else in the portal was changed.

## 5. Limitations

- Wetlands are not measured on this host; transmission lines only where a grid cache exists (Travis); roads only where a road cache exists (Tarrant, Travis, Comal).
- Donley County is not in the state's parcel collection and Burnet's tracts are not loaded, so neither could appear.
- Owner names are never shown or served; the gates read them only to exclude non-development holders.
