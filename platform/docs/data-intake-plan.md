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
| Nearest mapped public road: name, TxDOT system code, centroid distance | statewide, post-chain — see the coverage block | TxDOT Roadway Inventory | `roads_bulk` |
| Boundary frontage on a mapped road | 0.2% | TxDOT Roadway Inventory | `frontage_bulk` |
| Nearest mapped stream: name, perennial/intermittent/ephemeral, distance; nearest perennial water; the pond, lake or reservoir within 2 km, with its acres, or the centroid in the water | statewide, post-chain — see the coverage block | USGS National Hydrography Dataset flowlines and waterbodies | `streams_bulk` |
| County lot rules (136 counties), 123 blocked with a question | — | county orders, TCEQ register | `county_rules.yaml` |
| Water and sewer CCN service area | 100% (12,121,440 parcels; 63.8% inside a water CCN, 42.7% a sewer CCN) | PUC CCN layers | `ccn_bulk` |
| State highway and interstate distance and class | statewide — see the coverage block | TxDOT Roadway Inventory | `highway_bulk` |
| City limits and statutory ETJ; nearest city of 50,000+ within 100 mi and town of 5,000+ within 50 mi | statewide — see the coverage block | TxDOT city boundaries (POP2022), LGC 212.001 | `city_bulk` |
| Nearest funded TxDOT project | statewide — see the coverage block | TxDOT Projects (UTP) | `projects_bulk` |
| County growth, tract jobs, growth score | statewide — see the coverage block | Census PEP, LEHD LODES | `growth_bulk` |
| SSURGO map unit, septic suitability, hydrologic group, restrictive depth, map-unit slope, drainage class | statewide — see the coverage block | USDA Soil Data Access | `soil_bulk` |
| Nearest active rail line (owner, class, subdivision), nearest airport (FAA code, customs), military and airport property | statewide — see the coverage block | FRA/BTS North American Rail Network, TxDOT airports and military boundaries | `build_facilities`, `facilities_bulk` |
| Nearest listed remediation/waste/contamination site and count within 1 km, petroleum tanks, wastewater outfall, water-right point | statewide — see the coverage block | TCEQ ArcGIS registries | `build_tceq`, `environment_bulk` |
| City zoning code, description and class | statewide (45 cities on file) — see the coverage block | each city's published zoning layer | `build_zoning`, `zoning_bulk` |
| Supply-well count, median depth, on-site well | statewide — see the coverage block | TWDB drillers' reports | `twdb_wells_bulk` |
| School district, TEA 2024-25 A-F rating and score, campus spread | statewide — see the coverage block | Census TIGERweb districts, data.texas.gov (TEA) | `build_schools`, `schools_bulk` |
| Geologic Atlas formation, period, lithology clause and class, nearest mapped fault, collapse structure | statewide, post-chain — see the coverage block | BEG/TxGIO Geologic Atlas of Texas 1:250,000 | `build_geology`, `geology_bulk` |
| Opportunity Zone, EPA nonattainment area, retail electric utility, PAD-US protected land (inside, or the park within 1 km), groundwater district, major aquifer, Edwards zone, PGMA, USFWS critical habitat | statewide, post-chain — see the coverage block | HUD, EPA Green Book county list, HIFLD territories | `build_incentives`, `build_air_quality`, `build_electric`, `designations_bulk` |
| Nearest pipeline and nearest gas pipeline, disposal well | statewide, post-chain (110 play counties first) — see the coverage block | RRC public viewer | `rrc_infra_bulk` |
| Regulatory floodway, 0.2% annual chance and coastal velocity-zone shares of the parcel | statewide, post-chain — see the coverage block | FEMA NFHL layer 28, inside the FIRM panels | `floodzones_bulk` |
| Nearest TxDOT annual count station: road, AADT, year, five-year change | statewide, post-chain — see the coverage block | TxDOT AADT Annuals | `build_traffic`, `traffic_bulk` |

Per-parcel connectors also exist for OSRM drive time, TEA school rating, broadband and Census ACS, but they run one parcel at a time and nothing has stamped them county-wide. The six new passes above were built and started on 2026-09-02; the CCN pass has finished and the rest are running in one chain (see section 4).

<!-- coverage:start -->
Intake ledger, 2026-09-02 — counties of 253 on disk (`python3 platform/bulk/plan_coverage.py` rewrites this block; `intake_chain.py --status` prints it live):

| pass | stamps | ok | failed | to run | |
|---|---|---:|---:|---:|---|
| `highway` | state highway / interstate distance | 248 | 0 | 5 |  |
| `traffic` | TxDOT count station | 0 | 0 | 253 |  |
| `city` | city limits / ETJ | 247 | 0 | 6 |  |
| `designations` | Opportunity Zone, nonattainment, electric utility | 0 | 0 | 253 |  |
| `zoning` | city zoning (where published) | 244 | 0 | 9 |  |
| `schools` | school district + TEA rating | 244 | 0 | 9 |  |
| `projects` | funded TxDOT project | 247 | 0 | 6 |  |
| `growth` | county growth, tract jobs | 246 | 0 | 7 |  |
| `facilities` | rail, airport, military | 245 | 0 | 8 |  |
| `environment` | TCEQ registries | 244 | 0 | 9 |  |
| `wells` | TWDB drillers' reports | 240 | 4 | 9 | failed: Bailey, McLennan, Travis, Yoakum |
| `grid` | transmission and substations | 249 | 0 | 4 |  |
| `soil` | SSURGO map unit, septic, slope | 244 | 0 | 9 |  |
| `geology` | Geologic Atlas formation, lithology, faults | 0 | 0 | 253 |  |
| `pipelines` | RRC pipelines, gas line, disposal wells | 109 | 0 | 144 |  |
| `flood` | FEMA SFHA share | 211 | 34 | 8 | failed: Anderson, Baylor, Bee, Briscoe, Brooks, Calhoun… |
<!-- coverage:end -->

## 2. The eighteen categories

| # | Category | Status | Today | Bring it in | Effort |
|---:|---|---|---|---|---|
| 1 | Ownership / parcel boundaries | **Have** | StratMap centroids and owners statewide; boundaries (`rings`) only where `rings_bulk` ran | Run `rings_bulk` for the counties the product targets; boundaries also unlock frontage, flood-by-polygon and slope-by-polygon | days |
| 2 | Asking price or assessed value | **Partial** | Assessed land value on 72% of parcels; the value screen ranks on local $/acre medians. No asking prices anywhere | Assessed is the free half. Asking prices are listing data (MLS, LandWatch, Crexi, LoopNet) under licence or terms of service; a decision, not a connector | decision |
| 3 | Water availability | **Have** | County lot rules, GCD overlay, drought feeds (EAA, HTGCD), well evidence on leads; water CCN on every parcel (`ccn_bulk`, done 2026-09-02). `value_screen` and `vet_leads` now score a tract inside a water CCN on a public supply and say so on the map | Run `twdb_wells_bulk` beyond leads | days |
| 4 | Groundwater | **Have** | Aquifer overlay, GCD rules read for 20+ districts, PGMA, well depth and count on leads | Nothing new; keep reading district rules off the call sheet | — |
| 5 | Utilities | **Have** | Electric (see 6), gas pipelines, water and sewer CCN on every parcel (`ccn_bulk`), rendered as one `utilities` row on both lead maps | Broadband from the FCC layer county-wide | days |
| 6 | Transmission | **Have** | kV and distance to the nearest line and to the nearest 138 kV+ line, substation distance, on 40% of parcels | Run `grid_bulk` on the remaining counties. Hosting capacity and queue position are ERCOT questions the free layer cannot answer | days |
| 7 | Energy resources | **Have** | GLO leases, RRC wells, plays, isopach depth and thickness; `energyscore` and `solarscore` engines | Nothing new | — |
| 8 | Roads and highway access | **Have (running)** | `highway_bulk` writes the nearest state highway (IH/US/SH/loops/spurs, not FM/RM), its class and name, and the nearest interstate within 25 mi, from the TxDOT Roadway Inventory. `facilities_bulk` adds the nearest active rail line with its railroad, class and subdivision, and the nearest airport; statewide run in progress | Interchange distance rather than centreline distance; a rail spur is a switch agreement no layer carries | days |
| 9 | Sewer | **Have** | Sewer CCN on every parcel (`ccn_bulk`); the popup names the certificated provider or says none. `environment_bulk` adds the nearest TCEQ-permitted wastewater outfall and its permittee (a plant, not a tap) | Score the sewered lot floor where a county writes one | days |
| 10 | Zoning | **Have (45 cities)** | `city_bulk` stamps city limits and the statutory ETJ statewide. `build_zoning` reads 45 cities' published zoning layers (Austin, Dallas, San Antonio, El Paso, Frisco, Lubbock, Killeen, Laredo, Edinburg, Harlingen, Brownsville, Beaumont, Abilene, ... ) into one dissolved overlay with a seven-class reading aid; `zoning_bulk` stamps the code verbatim. A city not on file reads "unread", never "unzoned" | Fort Worth, Houston-area suburbs, Plano, Arlington, Denton, McKinney, Waco, Corpus Christi and Amarillo publish no queryable layer that the search found; add them as they appear | ongoing |
| 11 | Floodplain | **Partial** | NFHL connector and a county-wide flood pass exist; run on 0.1% of parcels | Run `terrain_bulk --flood` county-wide (minutes per county; NFHL was intermittently 504 on 2026-09-02) | days |
| 12 | Topography | **Partial (proxy running)** | 3DEP slope pass exists; hours per county; 0.2% covered. `soil_bulk` now carries SSURGO's representative slope for the map unit on every parcel it maps — a proxy, labelled as one, used by the industrial engine at lower confidence where 3DEP has not sampled | Run 3DEP on shortlists, not counties; 12 million parcels at 10 points/sec is not a plan | weeks, shortlist-driven |
| 13 | Soil / geology | **Have (running)** | `soil_bulk` pulls each county's SSURGO map-unit polygons from Soil Data Access and stamps the map unit, the Texas septic interpretation, hydrologic group and restrictive depth (dominant component); statewide run in progress | **Have (built)**: `geology_bulk` pulls the county's 1:250,000 Geologic Atlas rock-unit polygons from TxGIO per county, stamps the formation, period, the sheet's lithology clause and a lithology class (limestone, shale or clay, sandstone, sand and gravel, alluvium, hard rock, evaporite), the nearest mapped fault within 5 km and any collapse structure; the industrial buildable sub-score moves single digits on it at lower confidence | weeks |
| 14 | Population growth | **Have (running)** | `growth_bulk` writes county 2020–24 growth (Census PEP), tract jobs per square mile (LEHD LODES) and a 0–100 growth score; tract income needs `CENSUS_API_KEY` | Set the key for ACS income | — |
| 15 | Nearby developments | **Have (running)** | `projects_bulk` stamps the nearest funded TxDOT project (highway, work type, phase, let month, cost) within 10 mi; statewide run in progress | ERCOT's monthly generation-interconnection report for planned plants | days |
| 16 | Entitlement potential | **Have** | Entitlement sub-score from platting, public process, fiscal surety and yield bound, for 136 counties | Keep encoding off the call sheet; add city ETJ subdivision rules for the cities stamped in 10 | ongoing |
| 17 | Land-use restrictions | **Partial** | Pipeline and transmission proximity, mineral leases, lake bands, LCRA zone; military installations and airport property as overlays (`facilities_bulk` stamps membership, and the industrial export drops parcels inside either). `environment_bulk` stamps TCEQ's registries: nearest Superfund, brownfield, hazardous-waste, solid-waste, landfill, dry-cleaner or open groundwater-contamination site (and how many within 1 km), nearest petroleum storage tanks, nearest surface-water right — a registry, not a Phase I, and the popup says so | Deed restrictions and platted covenants are county-clerk records (TexasFile licence). Conservation easements: the national database was unreachable from here; GLO PSF land is already in hand. Installation noise and accident-potential zones are per-base JLUS documents | licence for deeds |
| 18 | Comparable transactions | **Missing** | Texas is non-disclosure; the platform uses assessed values and says so on every lead | Licensed: TexasFile deed index or Regrid sales, already scoped in `docs/data-licensing.md`. Free but thin: CAD sales lists where a CAD publishes one | licence |

## 3. The target card, field by field

The card in the screenshot is an industrial-site score. It is built: `industrialscore.py` is a fourth engine beside landscore, energyscore and solarscore (six sub-scores: freight, power, utilities, buildable, momentum, cost; freight is required, the rest widen the band when unmeasured), `platform/etl/export_industrial_leads.py` ranks the top 300 sites of 10+ acres per county on the low end of the band, and the map's popup shows the card rows. `industrialscore.card()` renders the card itself.

| Card field | Where it comes from | Status |
|---|---|---|
| Development Score 94/100 | `industrialscore.score()` composite, with the band and confidence | built |
| Industrial suitability | Size class (FLEX 10–25 ac, SITE 25–100, CAMPUS 100+) with a note, and the six sub-score bars | built |
| Water: Strong | `parcel.water_ccn`: the certificated utility by name, or "no certificated provider" | built, statewide |
| Power: 138-kV transmission nearby | `parcel.grid_hv_kv` and `parcel.grid_hv_m`; on the 109 play counties today, "unmeasured" elsewhere | built; extend `grid_bulk` |
| Highway access: 1.2 miles | `parcel.highway_m`, name and class, and interstate distance | built; statewide run in progress |
| Flood risk: Low | `parcel.sfha_fraction`: Low / Moderate / High, or "unmeasured" | built; flood pass pending |
| Estimated acquisition: $4.2M | The appraisal roll's land value, labelled "not asking, not market" on every rendering | built |
| Potential entitled value: $11.5M | `ENTITLED_PER_ACRE` by size class times a location factor (interstate, highway, CCNs). Every rendering says ASSUMED and that comps replace it | built as an assumption table |

## 4. Build order

**Phase 1, free and within days — built 2026-09-02.** Six bulk passes, each writing into `cad_local` through `cadio` like every existing pass, each with a test in `test_etl`:

1. `ccn_bulk.py`: water and sewer CCN membership from the PUC service-area layers (`build_ccn.py` writes the overlays). Adds `parcel.water_ccn`, `parcel.sewer_ccn`. Done statewide. `value_screen` and `vet_leads` score a tract inside a water CCN on a public supply.
2. `highway_bulk.py`: nearest state highway and interstate from the TxDOT Roadway Inventory. Adds `parcel.highway_m`, `parcel.highway_class`, `parcel.highway_name`, `parcel.interstate_m`.
3. `city_bulk.py`: city limits and the statutory ETJ. Adds `parcel.in_city`, `parcel.etj_of`, `parcel.etj_city_m`.
4. `projects_bulk.py`: nearest funded TxDOT project. Adds `parcel.txdot_project_m`, `parcel.txdot_project`, `parcel.txdot_project_phase`.
5. `growth_bulk.py`: Census PEP county growth, LODES tract jobs, growth score. Adds `parcel.growth_score`, `parcel.county_growth_5yr_pct`, `parcel.tract_jobs_per_sqmi` and more.
6. `soil_bulk.py`: SSURGO map unit and the Texas septic interpretation. Adds `parcel.soil_unit`, `parcel.septic_suitability`, `parcel.hydrologic_group`, `parcel.restrictive_depth_cm`.

All nineteen passes (the six above plus the nearest public road, the nearest stream, rail/airports/military, TCEQ registries, city zoning, school ratings, TWDB wells, `grid_bulk` on the 144 counties outside the play list, `terrain_bulk --flood` everywhere, and the later five — Geologic Atlas, designations (Opportunity Zone, nonattainment, electric utility, protected land), RRC pipelines, TxDOT traffic and FEMA flood zones) run through `platform/bulk/intake_chain.py`, county by county, three at a time, with a ledger; `platform/bulk/post_chain.sh` is the one command that follows a statewide run — retries, cache purge, the industrial export, the value-lead refresh and the test suites.

**Storage.** The passes add about 1.6 KB to each of 12 million records — the field names, repeated on every record, are most of it — which outgrew the machine's disk mid-run. County files are now gzipped in place once their passes are done (a twentieth of the size; `cadio` sniffs on read, writers write plain JSON), and the passes stop stamping constants, copies and distances nobody would act on. A pass that gives up prints why and the driver records it as a failure rather than a completion.

**Phase 2, done in part.** The industrial engine and its export are built (section 3). The popup shows the intake rows on value leads too, through `platform/etl/sitelines.py`, so both products say the same sentence about the same parcel. The DB path carries the same fields: `load_cad_local` writes every intake field as one `parcels.site` JSONB document, `score_to_db` picks the water strategy from its `water_ccn`, and `export_scored` renders the popup rows from it on the database and `--from-cad` paths alike, so a scored dataset and a lead say the same twelve sentences. The RRC pipeline pass (`rrc_infra_bulk`, built for the energy product) runs statewide in the chain now, so the industrial utilities sub-score's gas term and the popup's "utilities" row carry the nearest gas line — or a measured "no gas pipeline within 25 km" — in every county, not just the 110 play counties. Flood zones are in: `floodzones_bulk` stamps the regulatory floodway share (ground that cannot be filled, 44 CFR 60.3(d)), the 0.2% annual chance share and any coastal velocity-zone share beside the SFHA share, inside FEMA's mapped area only; the popup's "flood zones" row says which is a ban and which is insurance, and the industrial buildable sub-score treats a floodway as the ban it is, and the engine's new FLOODWAY_DOMINANT gate (more than half the tract) excludes a value lead outright — starved, never cleared, where the pass has not run. The property-tax rate is in without a pass: `build_tax_rates` reads the Comptroller's statewide report (every taxing unit's total rate, 2025), `landtax` sums the units a parcel is known to sit in — county, school district, city — and the popup's "property tax" row and the industrial card's `property_tax` state the rate, the dollars on the assessed land value, and that MUD/ESD/hospital/college/water districts are not counted. Critical habitat is in: `build_habitat` pulls USFWS's final and proposed critical-habitat units touching Texas, `designations_bulk` stamps the species over the parcel, the popup's "critical habitat" row says Section 7 with a federal nexus and Section 9 without, and the industrial momentum sub-score counts the consultation as time. Protected land is in: `build_protected` pulls PAD-US 4.1 over Texas (23,422 polygons: fee-owned parks, refuges and WMAs, conservation easements, designations, proclamation boundaries; gitignored, meta committed) and `designations_bulk` stamps the area a parcel is inside — fee land blocks the vet and the industrial export as public ground not for sale, an easement stays a lead with the restriction said, a proclamation boundary says nothing — or the fee/designation land within 1 km as the park next door. The electric utility is in: `designations_bulk` stamps the HIFLD retail service territory over the parcel (both names where Texas dual-certificates the ground), the popup's "power" row leads with it, and the industrial power sub-score names it without scoring it — the mirror of HIFLD's layer omits AEP Texas, and the row says so where nothing is mapped. Traffic is in: `traffic_bulk` stamps the nearest TxDOT annual count station within 3 km — the road, the count, its year and the five-year change — the popup's "traffic" row says it is the station's count and not the frontage, and the industrial momentum sub-score moves three points on a strong five-year change. EPA nonattainment is in as well: `build_air_quality` reads the Green Book's county list (archived under `sources/epa/`; the Green Book map service cannot serve the DFW and Houston polygons) onto our county boundaries, `designations_bulk` stamps the worst-classified area over the parcel or "NONE", the popup's "air quality" row says a new major source needs offsets and LAER and that attainment is attainment, and the industrial momentum sub-score moves single digits. Place-based incentives are in too: `designations_bulk` stamps the Opportunity Zone designation from HUD's tract boundaries (628 Texas tracts, a point-in-polygon test rather than a 2010-to-2020 tract-id join), the popup's "incentives" row says it is a capital-gains deferral and not a grant, and the industrial cost sub-score credits it. SSURGO's farmland class is in (`parcel.farmland_class`: prime farmland, farmland of statewide importance, prime if irrigated — on the soil row; post_chain re-pulls the soil caches that predate it). The nearest public road is in: `roads_bulk` measures every parcel centroid against every segment of the TxDOT Roadway Inventory — county roads and local streets, not only the state system — and stamps the road's name, its system code and the distance; the popup's "nearest road" row and the industrial card's `road_access` call it a centroid-to-centreline distance and never frontage, the vet's NO_LEGAL_ACCESS stays unknown, and a centroid more than a kilometre from any mapped road is said out loud as very probably landlocked. Streams are in: `streams_bulk` pulls the county's NHD flowlines — perennial, intermittent and ephemeral reaches and the named paths that carry a river through its polygon — and stamps the nearest reach with its GNIS name and kind, plus the nearest perennial water when the nearest reach is a dry draw; the popup's "streams" row says a creek is a floodplain and a drainage setback as much as an amenity, and that a 1:24,000 centreline is not a survey; the same pass stamps the NHD waterbody within 2 km — a stock tank is a pond, ten acres and up is a lake, a reservoir, playa or marsh is named as such, and a centroid inside the polygon is said to be water or shoreline. Market distance is in: `city_bulk` also stamps the nearest city of 50,000 or more people within 100 miles and the nearest town of 5,000 or more within 50, by boundary distance from TxDOT's city polygons and their POP2022 estimate — the city row says "nearest 50,000+ city Leander 45 mi · nearest 5,000+ town Granite Shoals 20 mi", the industrial momentum sub-score reads it as the labour shed, and `post_chain` re-runs the city pass everywhere. Left: ERCOT planned generation (the queue endpoint is not reachable from here); USFWS National Wetlands Inventory (the map service serves a Hill Country county's box at 9,000 polygons but times out on a coastal one — a per-county pass needs the state download, deferred); state and local programs (Chapter 380/381 agreements, enterprise zones, freeport exemptions) are per-jurisdiction documents, not a layer.

**Phase 3, money and decisions.** Asking prices, comparable sales and deed restrictions are licensed or scraped. `docs/data-licensing.md` already prices Regrid and TexasFile; a listing feed needs a partner or a terms-of-service review.

## 5. Decisions needed

- Which product the card serves first: the industrial lens, or the residential leads that already exist. The phase-1 passes help both.
- Whether to run phase 1 statewide or on the counties with encoded rules and leads (fastest payoff: the 136 encoded counties).
- Budget for licensed comps and listings, which is the only route to the two dollar figures on the card.
- Whether to scrape listing sites at all; the platform's licence line so far excludes it.
