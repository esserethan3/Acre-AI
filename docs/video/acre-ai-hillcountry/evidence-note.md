# Acre AI: land for Hill Country subdivisions, eight tracts measured: evidence and selection note (2026-10-13)

This note records what the film's figures rest on and how the eight tracts were chosen. Every figure was
read from the running portal (`http://127.0.0.1:8320`) by `platform/video/showcase/build_facts.py` on
2026-10-13 and written to `properties.json`; the cards, the end table and this note are built
from that file. The index snapshot is `cad_local/index` (92,026 parcels in 252 counties, model dsl-2 of
2026-10-08 behind the screen); no score or ranking is shown in the film.

## 1. How the tracts were chosen

1. The ask "Hill Country, 500 acres or larger, develop and sell lots, show me the best" was run on the
   running portal on 2026-10-13: 92,026 tracts analysed, 3,010 in the Hill Country counties the portal
   understands by that name (Bandera, Blanco, Comal, Gillespie, Hays, Kendall, Kerr, Llano, Medina, Travis)
   meet the hard requirements and pass the eligibility gates, and the portal returned its 300
   highest-ranked. The same ask was run for Lampasas County (72 qualified) and Mills County (82), the
   counties west and north of Austin where the subdivisions this film is for are also built. Burnet County
   has no tracts in the index (its StratMap pull is not loaded), so it could not be screened.
2. For this film one more gate was applied by hand: no oil or gas well on the tract, on the Railroad
   Commission's map (a pipeline crossing was allowed). Comal, Hays, Travis and Medina were left out to keep
   the film on the counties named in the brief and on the far side of the Austin and San Antonio edges.
3. In each of the eight counties the first tract in the screen's order that measured clean was taken, with
   these calls (positions are the tract's place in the 300, or in the county list for Lampasas and Mills):
   - **Blanco.** #50 (2687015500016, 617 acres) and #62 (26870000002895001, 839 acres, shown) are two tracts
     of the same Mitchell Survey off RM 962, both clean; the larger one is shown, and it is the one with
     measured frontage on RM 962 (5,971 ft). #51 (4750020013, 743 acres) and #55 (800000017001, 539 acres)
     were measured and passed over because the district's outline covers 7 and 76 acres of them; #61
     (31303001) has no legal acreage on the roll.
   - **Llano.** #37 (20277-000-0020-0, 936 acres, Kingsland WSC certificate, 2% floodplain, no road at the
     boundary) is a sound tract; the one shown, #86 (20135-000-0020-S, 1,400 acres), is the larger ranch, with
     a county road at its boundary. Either would do; the larger was taken.
   - **Lampasas.** The ten tracts above the one shown (#11, 20598-010-000-00, 3,441 acres) are 556 to 732
     acres. #1 (20338-030-000-00) carries three plugged wells and sits inside Copperas Cove's ETJ; #2
     (20596-010-000-00) has an outline covering 150 of its 732 acres; #3 to #10 were not measured for this
     film. The 3,441-acre ranch was taken for its scale and its FM 580 frontage.
   - **Mills.** #1 (2018100000370, 939 acres) is shown.
   - **Gillespie.** The first Gillespie tract in the order, #109 (A0215-0033-000000-00, 575 acres), is shown.
     (A0511-0023-000000-00, 3,114 acres, considered first, was passed over: the district's outline covers
     666 acres of it.)
   - **Kendall.** #39 (1-5097-0000-2317, 926 acres) measures a mean grade of 27% with 291 developable acres
     in 338 pieces; the next, #76 (1-0003-0098-0051, 585 acres), is shown.
   - **Kerr.** #54 (0223-0686-000100, 606 acres) lies inside Kerrville's city limits beside I-10, and
     0216-0001-007010 carries two plugged wells; the first outside the city limits, #58 (0178-0147-014001,
     511 acres, in the ETJ), is shown.
   - **Bandera.** The first Bandera tract in the order, #95 (00250-05020-0004, 627 acres), is shown.
4. The ranking decided the order of consideration only. The film presents the tracts in a geographic
   order, north to south, and never states a score, a rank or the model's name. Nothing about slope, views
   or growth was used to choose; where the ground is steep the film says so in acres.

## 2. The tracts

| # | Tract | Market | Roll acres | Outline acres | Jurisdiction | Water CCN | Sewer CCN | 1% floodplain | Floodway | Over 15% | Easements | Developable (est.) | Frontage |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Blanco 26870000002895001 | Blanco County | 838.6 | 836.1 | unincorporated, outside every city's extraterritorial jurisdiction | none certificated (—) | none certificated | 0.0 (0%) | 0.0 | 14.8 | pipeline easements 1.6 | 819.6 (98%), largest piece 804.6 | 5,971 ft on RM 962 |
| 2 | Llano 20135-000-0020-S | Llano County | 1,399.5 | 1,319.3 | unincorporated, outside every city's extraterritorial jurisdiction | none certificated (—) | none certificated | 100.2 (8%) | 0.0 | 26.3 | none mapped | 1,194.8 (91%), largest piece 1,194.6 | 126 ft on Lula Haywood |
| 3 | Lampasas 20598-010-000-00 | Lampasas County | 3,441.1 | 3,459.4 | unincorporated, outside every city's extraterritorial jurisdiction | Corix Utilities Texas Inc. (100% of the parcel's polygon inside) | none certificated | 0.0 (0%) | 0.0 | 81.9 | none mapped | 3,377.5 (98%), largest piece 3,033.6 | 16,389 ft on FM 580; 1,344 ft on County Road 1139 |
| 4 | Mills 2018100000370 | Mills County | 939.1 | 928.4 | unincorporated, outside every city's extraterritorial jurisdiction | Corix Utilities Texas Inc. (97% of the parcel's polygon inside) | none certificated | 0.0 (0%) | 0.0 | 92.3 | none mapped | 836.0 (90%), largest piece 834.6 | 1,318 ft on County Road 427 |
| 5 | Gillespie A0215-0033-000000-00 | Gillespie County | 574.8 | 573.1 | unincorporated, outside every city's extraterritorial jurisdiction | none certificated (—) | none certificated | 0.0 (0%) | 0.0 | 69.0 | none mapped | 504.1 (88%), largest piece 441.3 | 1,830 ft on Feller-Hahn Rd |
| 6 | Kendall 1-0003-0098-0051 | Kendall County | 584.5 | 579.2 | unincorporated, outside every city's extraterritorial jurisdiction | none certificated (—) | none certificated | 24.3 (4%) | 0.0 | 81.2 | none mapped | 490.8 (85%), largest piece 476.7 | 683 ft on RM 474 |
| 7 | Kerr 0178-0147-014001 | Kerr County | 511.5 | 542.2 | unincorporated, inside Kerrville's extraterritorial jurisdiction | City of Kerrville (100% of the parcel's polygon inside) | none certificated | 0.0 (0%) | 0.0 | 215.1 | none mapped | 327.1 (60%), largest piece 162.4 | 1,010 ft on County Road 0918; 966 ft on Whisper Valley Rd; 103 ft on Robertson Rd; 96 ft on Valley Ridge Dr |
| 8 | Bandera 00250-05020-0004 | Bandera County | 627.4 | 579.4 | unincorporated, outside every city's extraterritorial jurisdiction | none certificated (—) | none certificated | 14.4 (2%) | 0.0 | 7.8 | none mapped | 557.5 (96%), largest piece 556.7 | 2,777 ft on English Crossing Rd |

Acres on the roll are the district's legal acreage (StratMap LEGAL_AREA, 2026). Outline acres are the
mapped polygon. Easements use typical grant widths (50 ft pipeline, 100 ft transmission). Developable
acres are the portal's screening estimate: the outline less floodway, 1% floodplain, ground over 15%
grade and easements, each acre counted once. Wetlands are not measured on this host.

### Groundwater and drive times

| # | Tract | Supply wells within 2 mi | On the tract | Median depth (ft) | Median yield (gpm) | Drive-time estimates |
|---|---|---|---|---|---|---|
| 1 | Blanco 26870000002895001 | 80 | 3 | 300.0 | 22.0 | Austin (823,259 jobs) ~73min, San Antonio (797,782 jobs) ~144min, Round Rock (79,769 jobs) ~82min |
| 2 | Llano 20135-000-0020-S | 434 | 2 | 112.5 | 20.0 | Austin (823,259 jobs) ~92min, San Antonio (797,782 jobs) ~157min, Marble Falls (6,996 jobs) ~20min |
| 3 | Lampasas 20598-010-000-00 | 38 | 0 | 250.0 | 4.0 | Austin (823,259 jobs) ~124min, San Antonio (797,782 jobs) ~222min, Killeen (30,658 jobs) ~63min |
| 4 | Mills 2018100000370 | 26 | 0 | 195.0 | 2.0 | Austin (823,259 jobs) ~167min, San Antonio (797,782 jobs) ~249min, Round Rock (79,769 jobs) ~152min |
| 5 | Gillespie A0215-0033-000000-00 | 153 | 1 | 340.0 | 29.5 | San Antonio (797,782 jobs) ~111min, Austin (823,259 jobs) ~142min, Fredericksburg (8,642 jobs) ~13min |
| 6 | Kendall 1-0003-0098-0051 | 30 | 3 | 220.0 | 11.0 | San Antonio (797,782 jobs) ~70min, Austin (823,259 jobs) ~131min, Boerne (11,802 jobs) ~25min |
| 7 | Kerr 0178-0147-014001 | 88 | 2 | 620.0 | 30.0 | San Antonio (797,782 jobs) ~103min, Kerrville (14,409 jobs) ~8min, Austin (823,259 jobs) ~172min |
| 8 | Bandera 00250-05020-0004 | 192 | 0 | 435.0 | 25.0 | San Antonio (797,782 jobs) ~76min, Austin (823,259 jobs) ~205min, Boerne (11,802 jobs) ~40min |

Wells are TWDB Submitted Drillers' Reports (supply uses only; the digitised record begins about 2000).
Drive times are the portal's straight-line estimates (miles × 1.45 at 44 mph), not routed.

### Open on every tract

- **1. Blanco 26870000002895001:** unknown inputs on the record: Blanco-Pedernales Groundwater Conservation District drought stage, active mineral lease, financial verdict, homestead exemption, owner mailed at the parcel address, road frontage, ft.
- **2. Llano 20135-000-0020-S:** unknown inputs on the record: active mineral lease, financial verdict, homestead exemption, owner mailed at the parcel address, road frontage, ft.
- **3. Lampasas 20598-010-000-00:** unknown inputs on the record: 1% floodplain share, active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, less 1% floodplain, less ground over 15% slope, line-extension distance and cost, mean slope inside the parcel, %, owner mailed at the parcel address, road frontage, ft, septic absorption-field rating, utility capacity for new connections.
- **4. Mills 2018100000370:** unknown inputs on the record: 1% floodplain share, active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, less 1% floodplain, less ground over 15% slope, line-extension distance and cost, mean slope inside the parcel, %, road frontage, ft, septic absorption-field rating, utility capacity for new connections.
- **5. Gillespie A0215-0033-000000-00:** unknown inputs on the record: Hill Country Underground Water Conservation District drought stage, active mineral lease, financial verdict, homestead exemption, road frontage, ft.
- **6. Kendall 1-0003-0098-0051:** unknown inputs on the record: Cow Creek Groundwater Conservation District drought stage, active mineral lease, financial verdict, homestead exemption, owner mailed at the parcel address, road frontage, ft.
- **7. Kerr 0178-0147-014001:** unknown inputs on the record: active mineral lease, confirmed service (will-serve letter), financial verdict, homestead exemption, line-extension distance and cost, road frontage, ft, utility capacity for new connections.
- **8. Bandera 00250-05020-0004:** unknown inputs on the record: Bandera County River Authority and Groundwater District drought stage, active mineral lease, financial verdict, homestead exemption, owner mailed at the parcel address, road frontage, ft.

## 3. Sources and dates

| Layer | Source | Date or vintage |
|---|---|---|
| Parcels, outlines, legal acres | TxGIO StratMap Land Parcels 2026; the appraisal districts' outlines | Roll 2026; outlines fetched by 2026-10-13 |
| Flood | FEMA NFHL | Measured on the outline 2026-10-13 |
| Grade | USGS 3DEP, 10 m (Horn slope) | Measured 2026-10-13 |
| Pipelines, surveys | Railroad Commission of Texas public map service; GLO surveys via the RRC Surveys layer | Cached 2026-10-13 |
| Transmission | HIFLD lines (no cache for any county of the film) | As held |
| Roads and frontage | TxDOT Roadway Inventory (county roads and the state system) and, where held, OpenStreetMap (measured in every county of the film) | As held |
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
- **The records desk runs on a labelled sample.** No county's deed index is loaded in the portal; the instruments shown are fictitious and watermarked. The counts on the status card are read from the clerk tracker (`records_requests/deeds/clerk_replies_tracker.csv`) on the film date: a county counts as replied unless its status is a resend, a no-reply, a bounce or a wrong address, and as quoted when its status says quoted, phone quote, partly quoted, purchased or ordered.
- **One line was taken off the screen.** The portal prints the develop-and-sell-lots score in the site hero and in the land-records header. The recorder keeps the hero out of view and removes the score fragment from the records header before each records shot; the title card discloses this. Nothing else in the portal was changed.

## 5. Limitations

- Wetlands are not measured on this host; transmission lines: no cache for any county of the film; roads: measured in every county of the film.
- Donley County is not in the state's parcel collection and Burnet's tracts are not loaded, so neither could appear.
- Owner names are never shown or served; the gates read them only to exclude non-development holders.
