# Site data intake plan

*2026-09-02. Maps the eighteen data categories on the target list, and the eight fields on the target site card, to what the platform already carries, what is free and reachable, and what costs money. Every source named here was probed from the build environment on the date above.*

## 1. Where the platform stands

254 counties, 12,122,482 parcels in `cad_local/`, each with a centroid, owner class, tenure and gross acres from TxGIO StratMap. Enrichment coverage is uneven, because most passes were run on leads rather than counties:

| Field | Parcels covered | Source | Pass |
|---|---:|---|---|
| Ownership, centroid, acres, tenure | 100% | TxGIO StratMap, county CADs | `statewide_pull`, `cad_service_pull` |
| Assessed land value | 72% | county appraisal rolls | `refine_cad`, `value_screen` |
| Transmission distance and kV, substation distance | 40% | HIFLD transmission lines and substations | `grid_bulk` |
| Gas and liquids pipelines, disposal wells, orphan wells | energy counties | RRC, GLO | `rrc_infra_bulk`, `rrc_wells_bulk`, `rrc_cleanup_bulk` |
| Aquifer, GCD, PGMA, Edwards zone, LCRA zone, reservoir band | 100% of enriched counties | TWDB, TCEQ, LCRA, TWDB reservoirs | `overlay_bulk`, `build_lake_bands` |
| Water-well evidence | leads | TWDB drillers' reports | `twdb_wells_bulk` |
| FEMA flood fraction | 0.1% | FEMA NFHL | `terrain_bulk --flood` |
| Slope | 0.2% | USGS 3DEP | `terrain_bulk --slope` |
| Distance to a public road, boundary frontage | 0.2% | TxDOT Roadway Inventory | `access_bulk`, `frontage_bulk` |
| County lot rules (136 counties), 123 blocked with a question | — | county orders, TCEQ register | `county_rules.yaml` |

Per-parcel connectors also exist for the PUC water CCN (`TceqCcnConnector`), OSRM drive time, TEA school rating, broadband and Census ACS, but they run one parcel at a time and nothing has stamped them county-wide.

## 2. The eighteen categories

| # | Category | Status | Today | Bring it in | Effort |
|---:|---|---|---|---|---|
| 1 | Ownership / parcel boundaries | **Have** | StratMap centroids and owners statewide; boundaries (`rings`) only where `rings_bulk` ran | Run `rings_bulk` for the counties the product targets; boundaries also unlock frontage, flood-by-polygon and slope-by-polygon | days |
| 2 | Asking price or assessed value | **Partial** | Assessed land value on 72% of parcels; the value screen ranks on local $/acre medians. No asking prices anywhere | Assessed is the free half. Asking prices are listing data (MLS, LandWatch, Crexi, LoopNet) under licence or terms of service; a decision, not a connector | decision |
| 3 | Water availability | **Have** | County lot rules, GCD overlay, drought feeds (EAA, HTGCD), well evidence on leads; water CCN per parcel only | Stamp the PUC water CCN county-wide (`ccn_bulk.py`); run `twdb_wells_bulk` beyond leads | days |
| 4 | Groundwater | **Have** | Aquifer overlay, GCD rules read for 20+ districts, PGMA, well depth and count on leads | Nothing new; keep reading district rules off the call sheet | — |
| 5 | Utilities | **Partial** | Electric (see 6), gas pipelines, broadband per parcel. No water or sewer service areas at bulk | `ccn_bulk.py` for water and sewer CCNs; broadband from the FCC layer county-wide | days |
| 6 | Transmission | **Have** | kV and distance to the nearest line and to the nearest 138 kV+ line, substation distance, on 40% of parcels | Run `grid_bulk` on the remaining counties. Hosting capacity and queue position are ERCOT questions the free layer cannot answer | days |
| 7 | Energy resources | **Have** | GLO leases, RRC wells, plays, isopach depth and thickness; `energyscore` and `solarscore` engines | Nothing new | — |
| 8 | Roads and highway access | **Partial** | Nearest-road distance and frontage on leads only; growth-corridor flag; OSRM drive time per parcel | Extend `access_bulk` to record the nearest state highway or interstate and its class from the same TxDOT inventory ("1.2 miles to a highway" is one extra field); run county-wide | days |
| 9 | Sewer | **Missing** | Every parcel is scored as septic | Stamp the PUC sewer CCN; TCEQ permitted wastewater plants as a second layer. Inside a sewer CCN the lot floor drops to the county's sewered figure | days |
| 10 | Zoning | **Missing** | Texas counties do not zone; the engine already carries each county's ETJ cities and the lakeshore zoning districts it found | Stamp city limits from TxDOT's 1,227-city layer and the statutory ETJ radius (LGC 212.001: half a mile to five miles by population). Municipal zoning polygons are per-city GIS; do the cities in the target counties, not the state | days for limits/ETJ; weeks for city zoning |
| 11 | Floodplain | **Partial** | NFHL connector and a county-wide flood pass exist; run on 0.1% of parcels | Run `terrain_bulk --flood` county-wide (minutes per county) | days |
| 12 | Topography | **Partial** | 3DEP slope pass exists; hours per county; 0.2% covered | Run it on shortlists, not counties; 12 million parcels at 10 points/sec is not a plan | weeks, shortlist-driven |
| 13 | Soil / geology | **Missing** | Nothing | USDA Soil Data Access answers a point query with the map unit and the Texas septic interpretations ("ENG - Septic Tank Absorption Fields (TX)": Very limited / Somewhat limited / Not limited), hydrologic group and depth to a restrictive layer. Geologic Atlas of Texas polygons from TNRIS for geology. New `soil_bulk.py` | weeks |
| 14 | Population growth | **Partial** | `census_growth_batch` computes county growth and tract income but needs geopandas and a Census key and writes a CSV nobody reads; `landlocation` weights job centers by hand | Rewrite the join with the stdlib overlay code, write `growth_score` and `area_income` into `cad_local`, and replace the hand weights with LEHD LODES workplace counts (a 4 MB free download) | days |
| 15 | Nearby developments | **Missing** | Nothing | TxDOT Projects layer: 19,120 project lines with estimated let date, construction cost, type of work and freight/energy flags. Distance to the nearest funded project is one pass. ERCOT's monthly generation-interconnection report adds planned plants | days |
| 16 | Entitlement potential | **Have** | Entitlement sub-score from platting, public process, fiscal surety and yield bound, for 136 counties | Keep encoding off the call sheet; add city ETJ subdivision rules for the cities stamped in 10 | ongoing |
| 17 | Land-use restrictions | **Partial** | Pipeline and transmission proximity, mineral leases, lake bands, LCRA zone | Deed restrictions and platted covenants are county-clerk records (TexasFile licence). Conservation easements: the national database was unreachable from here; GLO PSF land is already in hand. Airport and military zones are small polygon sets worth one pass | licence for deeds; days for polygons |
| 18 | Comparable transactions | **Missing** | Texas is non-disclosure; the platform uses assessed values and says so on every lead | Licensed: TexasFile deed index or Regrid sales, already scoped in `docs/data-licensing.md`. Free but thin: CAD sales lists where a CAD publishes one | licence |

## 3. The target card, field by field

The card in the screenshot is an industrial-site score. The engine has four residential strategies; this is a fifth.

| Card field | Where it comes from | Ready today? |
|---|---|---|
| Development Score 94/100 | A new `industrial_site` strategy in `landscore.STRATEGIES` weighting power, highway, water and sewer service, flood, slope, soil and acquisition | after phases 1 and 2 |
| Industrial suitability | Composite of 6, 8, 9, 11, 12, 13 with the engine's measured / assumed / absent confidence carried through | after phase 2 |
| Water: Strong | Inside a water CCN, or well evidence plus a district with no tract floor | phase 1 |
| Power: 138-kV transmission nearby | `parcel.grid_hv_kv` and `parcel.grid_hv_m`, already on 40% of parcels | now, where `grid_bulk` ran |
| Highway access: 1.2 miles | `parcel.highway_m` and class, from the extended `access_bulk` | phase 1 |
| Flood risk: Low | `parcel.sfha_fraction` from the county-wide flood pass | phase 1 |
| Estimated acquisition: $4.2M | Assessed land value times the value screen's local discount band; labelled as an estimate from assessment, never as a price | now, where land value exists |
| Potential entitled value: $11.5M | Needs an industrial land price per acre by market. Without licensed comps this is a stated assumption table, and the card must say so | phase 3 or an assumption table |

## 4. Build order

**Phase 1, free and within days.** Four bulk passes, each writing into `cad_local` like every existing pass, each with a `.meta` sidecar and a test:

1. `ccn_bulk.py`: water and sewer CCN membership from the PUC service-area layers the per-parcel connector already uses. Adds `parcel.water_ccn`, `parcel.sewer_ccn`. Inside a sewer CCN, `value_screen` should score the sewered lot floor instead of septic.
2. `access_bulk.py` extension: nearest state highway or interstate distance and class from the TxDOT Roadway Inventory (1,027,891 segments). Adds `parcel.highway_m`, `parcel.highway_class`.
3. `city_bulk.py`: city limits from TxDOT's city layer and the statutory ETJ radius. Adds `parcel.in_city`, `parcel.etj_of`. The engine's county rules stop at the city limit and the ETJ list already exists per county.
4. `terrain_bulk --flood` for every county that scores.

**Phase 2, free, weeks.** `soil_bulk.py` against Soil Data Access (point query per parcel, batched by county; the Texas septic interpretation is the field that changes yield); Geologic Atlas overlay; the Census rewrite plus LODES; `projects_bulk.py` against TxDOT Projects; ERCOT planned generation. Then the `industrial_site` strategy and its card.

**Phase 3, money and decisions.** Asking prices, comparable sales and deed restrictions are licensed or scraped. `docs/data-licensing.md` already prices Regrid and TexasFile; a listing feed needs a partner or a terms-of-service review.

## 5. Decisions needed

- Which product the card serves first: the industrial lens, or the residential leads that already exist. The phase-1 passes help both.
- Whether to run phase 1 statewide or on the counties with encoded rules and leads (fastest payoff: the 136 encoded counties).
- Budget for licensed comps and listings, which is the only route to the two dollar figures on the card.
- Whether to scrape listing sites at all; the platform's licence line so far excludes it.
