# The public data layers (everything except water)

Every layer below is pulled **once** from its publisher by a builder in `platform/bulk/` into `data/`, with a
`.meta.json` sidecar recording the source, URL, retrieval date, vintage and what the layer does not hold. A stamping pass
then joins it to parcels locally (`07-intake-passes.md`), or a render-time reader in `platform/etl/` looks it up when a
site page or memo is drawn. Water has its own guide (`09-water.md`). Terms, attribution and cost for every dataset:
`ref-data-rights.md` (extended). The sidecars themselves: `extended/data-sources-meta.md`. The builders' own descriptions:
`extended/code-bulk-builders.md`.

**The data position**: public-domain data with **no recurring vendor licence fee** — not "no licence". Exceptions are
named: the parcel roll's raw values (kept private), Regrid (cancelled and purged 2026-10-09), TexasFile (vendor terms),
and share-alike open data (OpenStreetMap, Overture buildings — ODbL).

## Boundaries and overlays (`data/overlays/`, `data/boundaries/`)

`build_overlays.py` converts agency boundary shapefiles to GeoJSON; specialised builders do the rest. On disk (65
files, 156 MB): aquifers (major, minor, brackish), GCDs, GMAs, PGMAs, Edwards zones (TCEQ's regulatory map, 30 TAC ch.
213), CCN water and sewer (PUC), cities, school districts, electric territories, nonattainment areas, Opportunity
Zones, critical habitat, military and airport boundaries, lake bands (river-authority OSSF jurisdiction around
reservoirs), LCRA's Water Quality Zone (where it permits septic systems), HUC-8 watersheds, regional water planning
areas, 2027 water user groups, PWS service areas, capture zones and SWAP watersheds, watermaster areas and
final-determination watersheds, watershed protection plans, GAM boundaries, collapse structures, PRISM precipitation
normals. `landoverlay.py` answers "which district / zone / management area is THIS point in?" (pure stdlib, so it runs
where GDAL does not); the bulk passes share one STRtree lookup, `polytree.py`. `build_county_bounds.py` writes
`data/boundaries/tx_counties.geojson` at containment resolution (the county audit's reference). `precision_audit.py`
measures how much the simplified polygons change which parcels they claim, against each layer's own source geometry.
A hole in an area is no part of it. An ArcGIS server writes each hole of a shape in several pieces as a polygon of its
own, and `tx_geom.with_holes`, which every builder's `simplify_geometry` runs, sets it into the polygon round it. Until
2026-12-30 the layers kept 653 holes of 95 towns, 152 of three city utilities and 1,072 of mapped habitats as land.

## Hazards and environment

| Layer | Builder → store | Read by |
|---|---|---|
| FEMA flood (SFHA, floodway, 0.2%, velocity zones) | NFHL live per county (`terrain_bulk --flood`, `floodzones_bulk`) | gates, physical sub-score, geometry |
| NFIP claims per tract; disaster declarations per county since 2015 | `build_nfip`, `build_disasters` → `data/facilities/` | floodzones pass, site page |
| National Risk Index (Dec 2025), tracts and counties | `build_nri` → `data/hazards/nri_tx.json.gz` | `platform/etl/hazards.py` |
| SPC severe weather (tornado tracks 1950+, hail/wind 1955+) | `build_spc_severe` → `data/hazards/spc_severe.json.gz` | `hazards.py` ("reports, not footprints") |
| National Levee Database; TxDOT evacuation routes | `build_levees`, `build_evacuation` → `data/hazards/` | `platform/etl/levees.py` |
| NOAA sea-level-rise inundation (0–10 ft) | `build_slr` → `data/hazards/slr_tx.json.gz` | hazards ("screening, not a forecast") |
| EPA radon zones | `build_radon` → `data/hazards/radon_zones_tx.json.gz` | hazards |
| USFS Wildfire Hazard Potential 2023; LANDFIRE fuels | `build_wildfire` → `data/wildfire/whp_texas.tif`; `fuels_bulk` | wildfire and fuels passes |
| Earthquakes M2.5+ since 2015 | `build_quakes` → `data/facilities/earthquakes.geojson` | services pass |
| TCEQ registries (Superfund, brownfield, hazardous/solid waste, landfills, dry cleaners, groundwater contamination, petroleum tanks, outfalls, water rights) | `build_tceq` → `data/facilities/tceq_sites.geojson`, `tceq_water_rights.geojson` | environment pass, `platform/etl/envscreen.py` |
| EPA ECHO facilities a regulator has acted on | `build_enforcement` → `data/facilities/enforcement.geojson` | environment pass |
| TCEQ emergency-response call-outs (a county rate, no coordinates) | `build_spills` → `data/spills/spills.json` | county brief |
| RRC: wells, pipelines, disposal wells, cleanup sites | `rrc_wells_bulk`, `rrc_infra_bulk`, `rrc_cleanup_bulk` (RRC public viewer) | energy engine, pipelines pass, `platform/etl/oilgas.py` |
| USFWS critical habitat; PAD-US protected land; NWI wetlands | `build_habitat`, `build_protected`, `build_wetlands` | designations and wetlands passes |
| NRHP historic places (non-sensitive); USGS MRDS mineral records | `build_nrhp`, `build_mrds` → `data/heritage/` | `platform/etl/heritage.py` |
| Air quality (EPA Green Book nonattainment) | `build_air_quality` | designations pass |
| Soils (SSURGO) | Soil Data Access per county (`soil_bulk`) | septic suitability, buildable, dwellings rating |
| Geology (Geologic Atlas of Texas, faults, collapse structures) | `build_geology` → `data/facilities/rock_units.json`, `faults.geojson` | geology pass |
| Land cover (NLCD 2021); building footprints (Overture) | `landcover_bulk` (WCS); `build_buildings` | landcover and buildings passes |
| Terrain (USGS 3DEP: 30 m statewide screen; 10 m figures in the 253 priority counties since 2026-09-05; 10 m slope on measured outlines) | `slope_bulk`, `zonal_slope_bulk`, `terrain_bulk`, portal `geometry.py` | slope fields, physical sub-score, buildable ground (`ref-terrain-resolution.md`) |
| Cropland Data Layer (county clips: Comal, Kendall) | `build_cdl_county` → `data/agriculture/cdl/` | `platform/etl/cropland.py` |

The site page's environmental screen (`platform/etl/envscreen.py`, `platform/docs/environmental-screen.md`) says what
was searched, how far, what was found and what each registry is **not** (a registry is not a Phase I).

The oilfield-water stores (2026-10-29 on: the Railroad Commission's UIC records, Full Wellbore file, drilling permits,
W-10 and G-10 tests and inspection violations; FracFocus; TexNet; USGS ComCat, ShakeMap and produced-water samples;
University Lands' and the GLO's schedules) are described in 09-water.md, and each one's record is in
`platform/docs/oilfield-water.md`.

## Access and transportation

| Layer | Builder → store | Read by |
|---|---|---|
| TxDOT roadway inventory (state highways, all public roads) | cached per county by `highway_bulk`, `roads_bulk` | highway, roads, frontage passes |
| Freeway exits (OpenStreetMap junctions, ODbL) | `build_interchanges` → `data/facilities/interchanges.geojson` | highway pass ("the ramp a truck uses") |
| Routable road graph per county (OSM) | `build_roads_osm` | `drivetime_bulk` |
| TxDOT AADT count stations | `build_traffic` → `data/facilities/aadt.geojson` | traffic pass |
| TxDOT funded projects (UTP) | statewide cache | projects pass |
| Bridges that constrain a truck (FHWA NBI 2025) | `build_bridges` → `data/facilities/bridges.geojson` | services pass |
| At-grade rail crossings (FRA Form 71) | `build_crossings` → `data/facilities/rail_crossings.geojson` | services pass |
| Rail lines, airports, military land | `build_facilities` → `data/facilities/rail.geojson`, `airports.geojson`, overlays | facilities pass |
| Intermodal and port terminals | `build_freight` → `data/facilities/freight_terminals.geojson` | services pass |
| FAA obstacles (200 ft+) | `build_obstacles` → `data/facilities/obstacles.geojson` | services pass, aviation line (14 CFR 77.9) |
| Hospitals, fire/EMS, schools, cemeteries (USGS structures) | `build_structures` → `data/facilities/structures.geojson` | services pass |
| Dams (NID) | `build_dams` → `data/facilities/dams.geojson` | services pass |

## Power, energy and minerals

| Layer | Builder → store | Read by |
|---|---|---|
| Transmission lines and substations (HIFLD) | `grid_bulk` | grid pass, power readiness |
| Power plants (EIA-860 2024) | `build_generators` | energy pass |
| ERCOT generation interconnection queue (monthly GIS report) | `build_power_queue` | energy pass, power readiness |
| ERCOT TPIT planned transmission projects | `build_grid_upgrades` | energy pass |
| ERCOT load-zone real-time prices and generation mix | `build_power_prices` → `data/ercot/power_prices.json`, `power_economics.yaml` | `platform/etl/power_econ.py` (`ref-power-economics.md`) |
| The State's rule on large loads, ERCOT's batch calendar, two counties' rules on data centers | read by hand, each passage on file under `sources/` → `data/ercot/large_load.yaml` | `platform/etl/largeload.py` for the timeline, readiness, research plan and letters (`ref-timeline.md`) |
| Retail electric territories (who sells/delivers), drawn over whole counties | `build_electric` → `data/overlays/electric_territories.geojson` | designations pass, `platform/etl/elecprovider.py` |
| Who works in each county and town, by five companies' tariffs, the utilities' own words and the State's two directories | read by hand, each passage on file under `sources/electric/` → `build_electric --areas` → `data/facilities/electric_areas.json` | `platform/etl/elecprovider.py` for the power line, readiness, grid and load zone, letters, checklist and property report (`ref-electricity-feasibility.md`) |
| Utility-scale solar (USPVDB), wind turbines (USWTDB) | `build_solar`, `build_wind` → `data/facilities/` | services pass |
| GLO mineral leases (state-owned only) | `glo_energy_bulk`, `build_tx_map` (minerals map) | energy engine, `minerals.html` |
| Oil & gas plays, isopach thickness and depth, oil counties | `play_bulk`, `isopach_bulk`, `oil_counties` → `data/energy/oil_counties.csv` | energy engine |
| Fiber to the premises by census block (FCC 477, June 2021) | `build_fiber` | fiber pass |

## Market, economy and incentives

| Layer | Builder → store | Read by |
|---|---|---|
| ACS 2020–2024 5-year housing and income (tracts, counties; no API key) | `build_acs_housing` → `data/market/acs5_2024_tx.json.gz` | `platform/etl/market.py`; the lots score's location part |
| Census tracts of 2020: inner point and land area (Gazetteer) | `build_census_tracts` → `data/market/census_tracts_2020_tx.json.gz` | `platform/qa/location_fit.py` |
| FHFA House Price Index (tract, county; developmental) | `build_fhfa_hpi` → `data/market/fhfa_hpi_tx.json.gz` | `market.py` ("an area index, never a valuation") |
| HUD Fair Market Rents and Small Area FMRs FY2026 | `build_hud_fmr` → `data/market/hud_fmr_tx.json.gz` | `market.py` |
| USDA NASS Census of Agriculture and CDL county stats; USDA land values | `build_ag_county`, `build_land_values` | `market.py`, county brief |
| LEHD LODES jobs; Census population estimates; building permits | `growth_bulk`, `build_permits` → `data/facilities/permits.json`, `data/market/lodes_place_jobs_2022.json` | growth pass, location sub-score |
| IRS county-to-county migration: households in and out, and the income that moved with them | `build_migration` → `data/migration/migration.json` | county brief |
| County government debt, tax-supported kept apart from conduit issues | `build_debt` → `data/debt/debt.json` | county brief |
| Comptroller tax rates per taxing unit | `build_tax_rates` → `data/facilities/tax_rates.json` | `landtax.py` (MUD/ESD/hospital/water districts not counted, and said so) |
| HUD LIHTC QCT/DDA 2026; CDFI NMTC eligibility; USDA RD ineligible areas; Opportunity Zones | `build_hud_lihtc`, `build_nmtc`, `build_usda_rd`, `build_incentives` → `data/incentives/` | `platform/etl/programgeo.py`, `incentives.py` |
| Development cost allowances | hand-kept `data/costs/assumptions.yaml` | `platform/etl/costs.py` |
| Market facts from a licensed feed or a hand-kept sheet | `platform/etl/market_import.py` | the price card and value ledger (`ref-values.md`) |

## Places and communities

Cities and ETJs (`build_cities`), city zoning for 45 cities (`build_zoning` — Austin, Dallas, San Antonio, El Paso,
Frisco, Lubbock, Killeen, Laredo, …; Fort Worth, Houston-area suburbs, Plano, Arlington and others publish no
queryable layer that was found), school districts and TEA A–F ratings (`build_schools`,
`data/facilities/tea_accountability.json`: a row for each of the 1,016 districts on the map, by its State number, read
by `platform/etl/schoolratings.py`), special-purpose districts of fourteen kinds (`build_districts`).
`platform/etl/zoningauthority.py` says what a zoning read can and cannot tell you and how old it is.

## Freshness and integrity tooling

- `platform/bulk/fetchguard.py` — an HTTP 200 is not proof the page is the one asked for: it catches soft 404s (TWDB
  serves "Page Not Found" with status 200) and a proxy's error page standing in for the origin.
- `platform/bulk/restpull.py`, `arcgis_pull.py` — paged ArcGIS REST pulls with bounded retries, cached page by page.
- `platform/bulk/httpfile.py`, `zipremote.py`, `sdwa_archive.py` — read one member of a remote archive by HTTP range
  requests instead of downloading it.
- `platform/bulk/storeio.py` — publish a data store by replacing it atomically, never by truncating it.
- `platform/bulk/precision_audit.py` — simplification error per layer.
- `platform/bulk/water_freshness.py` — the age of every water store and when its source last published.
