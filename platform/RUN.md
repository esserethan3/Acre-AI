# Running the unified stack (engine + platform)

The engine (repo root) produces free per-county parcel data; the platform (here)
stores it in PostGIS and shows it on the map. End to end:

```bash
# 1. Pull a county's parcels for free (repo root). Needs: pip install fiona
python3 txgio_pull.py Comal            # -> cad_local/Comal.json

# 2. Bring up PostGIS (engine schema) + the map (in platform/)
cd platform
docker compose up -d                   # DB on :5432, map on http://localhost:8080

# 3. Load the parcels into PostGIS. Needs: pip install psycopg2-binary
python3 etl/load_cad_local.py --county Comal      # or omit --county for all

# 4. Score every parcel in the county and write `parcel_scores`
python3 etl/score_to_db.py --county Comal --strategy develop_and_sell_lots

# 5. Export the best parcels to GeoJSON for the map
python3 etl/export_scored.py --county Comal --strategy develop_and_sell_lots

# verify
docker compose exec postgis psql -U postgres -d texas_land_gis \
  -c "SELECT county, count(*) FROM parcels GROUP BY county;"
```

## No Docker? Run it DB-free

The map can show real engine output with no database at all — score `cad_local`
directly and export straight to GeoJSON:

```bash
python3 txgio_pull.py Llano                              # repo root -> cad_local/Llano.json
cd platform
python3 etl/export_scored.py --county Llano --from-cad   # one county
python3 etl/export_scored.py --all --from-cad            # every county pulled so far
python3 -m http.server -d app 8080                       # then open localhost:8080
```

A deep-scan shortlist (from `kingsland_scan.py`) joins the same map:

```bash
python3 etl/import_deep_scan.py ../kingsland_top25.json \
    --key kingsland --county Llano --label "Kingsland / Lake LBJ — waterfront top 25"
```

- **Schema** (`db/schema.sql`) is applied automatically on first DB start —
  `parcels` (system of record, EPSG:4326) + `parcel_scores` (engine output).
- The loader is **idempotent** (upsert by APN) and streams in 5k batches, so a
  full county (100k+ parcels) loads without holding it all in memory. The
  twelve intake passes and the PUC CCN ride along as one `parcels.site` JSONB
  document (keys without the `parcel.` prefix; NULL until a pass has touched
  the parcel): the scorer reads `water_ccn` from it to pick the water strategy,
  and the exporter renders the popup's site rows from the rest — on the DB
  path and `--from-cad` alike.
- **Scoring** (`etl/score_to_db.py`) is the bulk/baseline pass: it scores every
  parcel from stored attributes + the county ordinance spec (no per-parcel network),
  so unknowns widen the confidence band honestly. The deep, live-connector path
  (`score_parcel.py`) stays the per-parcel route for shortlists.
- **Export** (`etl/export_scored.py`) joins `parcels ⨝ parcel_scores`, keeps only
  gate-clean, non-SENSITIVE parcels (distress signals never enter the ranked map),
  writes the best-first to `app/scored_<key>.geojson`, and upserts the dataset into
  `app/datasets.json` — the manifest the map's dropdown reads, so a new export
  shows up with no code edit. It also prints *why* parcels were excluded, so a
  thin or empty county reports a reason instead of looking broken.
- The ETL transforms are pure and unit-tested offline: `python3 etl/test_etl.py`.

## The deal-flow path: value leads

Separate from scoring, the value-leads pipeline finds parcels assessed 45–95%
below their own neighborhood inside the county's best areas, vets them through
the engine's gates, and puts them on the same map (score = % discount):

```bash
bash platform/bulk/refresh_leads.sh                # the whole chain, one command
bash platform/bulk/refresh_leads.sh Travis         # ... or one county

# or step by step:
python3 platform/bulk/value_screen.py --all        # mispricing screen
python3 platform/bulk/vet_leads.py --all           # engine gates, local-only
python3 platform/etl/export_leads.py --all         # -> app/leads_*.geojson
python3 platform/etl/digest_leads.py --top 25      # -> cad_local/digest.{csv,md}
python3 platform/etl/lead_delta.py                 # -> cad_local/delta.md (what changed)

# why is THIS parcel a lead — or why isn't it?
python3 platform/bulk/explain_parcel.py --county Llano --apn 20838-000-0020-1
```

A tract inside a PUC water CCN is screened and vetted on a public supply
(`parcel.water_ccn`, from `ccn_bulk`); everything else assumes a well. The
popup says which, and what the other assumption would yield.

## The intake passes and the industrial product

Twenty-five bulk passes stamp site data onto every parcel in `cad_local`, and one
driver runs them county by county, four counties at a time (`WORKERS`), with a
ledger so it can be stopped and restarted:

```bash
python3 platform/bulk/ccn_bulk.py --all             # water + sewer CCN (fast, local)
# local layers the passes read (each pulled once from its public source):
python3 platform/bulk/build_cities.py               # city limits
python3 platform/bulk/build_county_bounds.py        # county lines at containment resolution → data/boundaries/tx_counties.geojson (county_shapes, county_audit, county_repair and the launch gate read it; the display layer in app/tx cannot answer containment)
python3 platform/bulk/county_audit.py --classes      # which parcels are filed under a county that does not contain them, segmented by evidence (writes cad_local/county_audit.json)
python3 platform/bulk/county_repair.py --apply       # stamp the verdict onto the counties already loaded: parcel.county_offset_m, parcel.county_geom, and _quarantine on the geometry-only shells
python3 platform/bulk/roll_diff.py --all --recount   # re-derive the within-a-mile roll fields with the shells left out (no download)
python3 platform/bulk/build_overlays.py <src_dir>   # agency boundary shapefiles → data/overlays/*.geojson (the generic converter)
python3 platform/bulk/build_ccn.py <src_dir>        # PUC water and sewer CCN service areas → ccn_water/ccn_sewer.geojson (ccn_bulk stamps them)
python3 platform/bulk/build_districts.py            # every Texas water and utility district, fourteen kinds, as one overlay
python3 platform/bulk/build_lake_bands.py <src_dir> # the reservoir bands where a river authority, not the county, permits septic
python3 platform/bulk/build_facilities.py           # rail, airports, military land
python3 platform/bulk/build_tceq.py                 # TCEQ registries, water rights
python3 platform/bulk/build_zoning.py               # 45 cities' zoning districts
python3 platform/bulk/build_schools.py              # school districts + TEA ratings
python3 platform/bulk/build_geology.py              # Geologic Atlas: rock-unit table, faults, collapse structures
python3 platform/bulk/build_incentives.py           # Opportunity Zone tracts (HUD)
python3 platform/bulk/build_air_quality.py          # EPA nonattainment areas (Green Book)
python3 platform/bulk/build_electric.py             # retail electric service territories (HIFLD)
python3 platform/bulk/build_protected.py            # PAD-US 4.1: parks, refuges, WMAs, easements (USGS)
python3 platform/bulk/build_habitat.py              # USFWS critical habitat, final and proposed
python3 platform/bulk/build_traffic.py              # TxDOT annual traffic-count stations
python3 platform/bulk/build_tax_rates.py            # Comptroller statewide tax rates (needs openpyxl)
python3 platform/bulk/build_wetlands.py             # USFWS NWI state geodatabase, 2.2 GB (needs pyogrio)
python3 platform/bulk/build_structures.py           # USGS structures: hospitals, fire/EMS, schools, cemeteries
python3 platform/bulk/build_buildings.py            # Overture building footprints, 94 one-degree cells from the bucket (ODbL; resumable)
python3 platform/bulk/build_dams.py                 # USACE National Inventory of Dams, Texas
python3 platform/bulk/build_wind.py                 # U.S. Wind Turbine Database, Texas
python3 platform/bulk/build_solar.py                # U.S. Large-Scale Solar PV Database, Texas
python3 platform/bulk/build_quakes.py               # USGS earthquakes M2.5+ since 2015, Texas box
python3 platform/bulk/build_freight.py              # NHS intermodal rail and port terminals, Texas
python3 platform/bulk/build_bridges.py              # FHWA NBI: the Texas bridges that constrain a truck (posted, closed, low clearance)
python3 platform/bulk/build_crossings.py            # FRA Form 71: open at-grade highway-rail crossings (public/private, devices, trains a day)
python3 platform/bulk/build_enforcement.py          # EPA ECHO: Texas facilities a regulator has acted on (430 MB download, cached and gitignored)
python3 platform/bulk/build_spills.py               # TCEQ Emergency Response call-outs per county (a county rate; the source carries no coordinate)
python3 platform/bulk/build_obstacles.py            # FAA DOF: Texas structures 200 ft+ above ground (15 MB download, cached and gitignored)
python3 platform/bulk/build_wildfire.py             # USFS WHP 2023 clipped to Texas (368 MB download, cached and gitignored; result 4 MB)
python3 platform/bulk/build_land_values.py          # USDA Texas land values, the ag floor the price card quotes
python3 platform/bulk/field_dictionary.py           # regenerate platform/docs/site-fields.md after adding a pass
python3 platform/bulk/ordinance_requests.py --list  # the blocked counties to write to (100+ leads); --csv, then fill addresses; --draft; --send (SMTP env, see the docstring)
python3 platform/bulk/gate_table.py                 # regenerate platform/docs/gates.md after editing county_rules.yaml
python3 personas.py                                 # the three buyers' fit on a demo record; exports carry the fits
python3 platform/etl/industrial_sensitivity.py      # weight sensitivity of the industrial ranking (needs the exports)
python3 platform/etl/lead_clusters.py --county X    # Moran's I and Gi* on a county's value-screen discounts
python3 platform/etl/well_depth_surface.py --county X  # IDW well depth at the targets with leave-one-out CV
python3 platform/bulk/build_nfip.py                 # OpenFEMA NFIP claims per census tract, Texas
python3 platform/bulk/build_disasters.py            # OpenFEMA disaster declarations per county since 2015
python3 platform/bulk/build_interchanges.py         # OSM freeway exit nodes (Overpass; ODbL attribution)
python3 platform/bulk/build_permits.py              # Census Building Permits Survey, units per county 2022-24
python3 platform/bulk/build_migration.py            # IRS county-to-county migration and the AGI that moved with it
python3 platform/bulk/build_pws.py [--since 2021]   # SDWIS: how the public water systems serving each county are performing
python3 platform/bulk/build_debt.py                 # Bond Review Board: what each county owes, and what it merely issued for somebody else
python3 platform/bulk/build_wells.py [--county X]   # TWDB driller's reports and plugging reports (wells.json gitignored; .meta.json committed)
python3 platform/bulk/build_gwdb.py [--no-download]   # TWDB Groundwater Database: observation wells, water levels, chemistry, well tests (parquet gitignored; gwdb.meta.json committed)
python3 platform/bulk/build_gwdb_construction.py   # GWDB WellCasing/WellFilter/WellBoreHole from the same zip → data/water/gwdb_construction.json: screened, perforated and open-hole intervals, blank-casing depth, diameter, material, gravel pack, bore depth per state well number (no owner or driller fields); the groundwater_evidence line cites the construction of each well it names
python3 platform/bulk/build_gwdb_lithology.py   # GWDB WellLithology from the same zip → data/water/gwdb_lithology.json: the driller's interval descriptions, verbatim and in filed order, per state well number; the groundwater_evidence line shows the measured well's log
python3 platform/bulk/build_gwdb_chemistry.py   # GWDB WaterQuality → data/water/gwdb_chemistry.json: the full chemistry panel per state well number — hardness (54,660 wells) and sulfate (56,358), the two constituents TWDB measures MORE than any other and neither of which had a parcel field, plus specific conductance, sodium, sodium adsorption ratio, boron, iron, pH and alkalinity. 58,042 wells. A result TWDB flags '<' is stored as a reporting LIMIT with no value key at all and rendered as 'not found above a reporting limit of N' — never as N, never as zero; two thirds of everything GWDB holds on arsenic is of that kind. Read at render time by gwdbchem.py off parcel.gw_quality_well, so no county file is rewritten. Primary MCLs (health) and secondary standards (taste, appliances) are kept apart, and only a measured value can exceed one — a reporting limit above a standard means the laboratory could not have seen an exceedance, not that there was one. **A SECOND TIER of 19 more analytes from 32 more codes** (calcium, magnesium, potassium, bicarbonate, carbonate, silica, strontium, lithium, temperature, percent sodium; barium, selenium, chromium, manganese, nitrite, ammonia, lead, copper, vanadium) runs through the SAME aggregation and compaction, so the censored-result discipline applies to it unrestated. 58,079 wells. After both tiers each well still says how many of the database's 688 parameters it was sampled for that are NOT shown, so the list cannot be read as the sample. data/gwdb/parameters.json — which nothing read until now — is the control: the build REFUSES if a code it names is absent from the source's own dictionary, or if any unit string the parse carries for a code is one the dictionary does not publish for it. Lead's 15 µg/L and copper's 1,300 µg/L are ACTION LEVELS measured at a treated tap, never reported as exceedances of anything a raw well sample can exceed. Where a value is at least 100× off its own well's median of 5+ other results (379 records, concentrated in the trace metals) the published number is kept EXACTLY as TWDB gives it with that median printed beside it — never multiplied to the value it probably meant — and is never called an exceedance
python3 platform/bulk/build_usgs_gwlevels.py --fetch [--limit N] [--counties A,B]   # USGS Water Data API: USGS-measured groundwater sites and depth-to-water readings (parameter 72019) county by county, summarised per site and cached under data/water/raw/usgs_gw/<fips>.json (resumable; TWDB-submitted TX001 rows skipped, they live in the GWDB store)
python3 platform/bulk/build_usgs_gwlevels.py --build   # → data/water/usgs_gwlevels.json (per site: coordinates, aquifer codes, depth, count, first/last, latest reading, annual medians, in_gwdb cross-reference); the usgs_groundwater line reads the nearest site
python3 platform/bulk/build_usgs_aquifer_codes.py   # USGS aquifer-codes collection (8,856 codes → names) → data/water/usgs_aquifer_codes.json; the springs line names a code at render time
python3 platform/bulk/build_wqp_stations.py --fetch [--limit N] [--counties A,B]   # Water Quality Portal period-of-record summaries per Texas county (what each station has sampled, by characteristic type and year, and when last submitted), summarised per station and cached under data/water/raw/wqp/<fips>.json (resumable)
python3 platform/bulk/build_wqp_stations.py --build   # → data/water/wqp_stations.json; the water_quality_monitoring line reads the nearest station's record
python3 platform/bulk/build_wqp_results.py --fetch [--chars A,B] [--keep-archive]   # Water Quality Portal results statewide for the screened characteristics (TDS, chloride, sulfate, nitrate as N, specific conductance, arsenic): each zipped archive streamed, summarised per station and deleted, its bytes/sha256/rows kept in the manifest; resumable per characteristic
python3 platform/bulk/build_wqp_results.py --build   # → data/water/wqp_results.json (per station and characteristic: count, non-detects, date span, latest value with fraction, median, min, max); the water_quality_monitoring line reads the nearest station's
python3 platform/bulk/build_flow_stats.py --fetch [--limit N]   # USGS day-of-year discharge statistics (parameter 00060) for every gauge with a flow record and every Texas spring site holding data, in batches of ten (the service's cap), cached under data/water/raw/flow_stats/ (resumable)
python3 platform/bulk/build_flow_stats.py --build   # → data/water/flow_stats.json: period of record, lowest and highest day-of-year median, the median tenth percentile, days of the year that run dry, record minimum; the gauge and springs lines read it
python3 platform/bulk/gwdb_bulk.py --summarize; python3 platform/bulk/gwdb_bulk.py --counties A,B [--redo]   # nearest-well water level, trend, chemistry and yield per parcel — nearby evidence, ledger cad_local/.gwdb_done.json
python3 platform/bulk/build_overlays.py <dir of TWDB shapefiles>   # overlays incl. minor aquifers, GMAs, BRACS brackish extents (projected layers are reprojected)
python3 platform/bulk/gwcontext_bulk.py --county X   # aquifer outcrop/downdip, minor aquifer, GMA, brackish extent per parcel (chain pass gwcontext)
python3 platform/bulk/build_mag.py [--no-download]   # TWDB 2021 MAG summaries (per GMA, by county and aquifer) → data/mag/mag_2021.csv + mag.meta.json; read at render time by the groundwater_planning line, never stamped on a parcel
python3 platform/bulk/build_dfc.py [--no-download] [--dump]   # TWDB 2021 adopted desired future conditions per GMA (statements verbatim with county/district, aquifer, adoption and revision dates, page; one figure parsed only where plain) → data/water/dfc_2021.json; read at render time by the desired_future_conditions line
python3 platform/bulk/build_dfc_reports.py --fetch [--limit N]   # TWDB 2021 joint-planning explanatory reports, resolutions, non-relevant documentation and technical memos streamed to text with pdftotext (data/water/raw/dfc_reports/, never committed; manifest records url, bytes, sha256, Last-Modified, pages; PDFs deleted after conversion; appendices and zips listed, not fetched); resumable
python3 platform/bulk/build_dfc_reports.py --build   # parses the texts (build_dfc_reports_parse.py) → data/water/dfc_reports.json: captions, verbatim DFC statements, quantified rows with counties/aquifers/periods, adoption dates, horizons, all with pages; the desired_future_conditions line cites them
python3 platform/bulk/build_ters.py [--no-download] [--dump]   # TWDB total estimated recoverable storage by county and district per aquifer (17 per-GMA reports, 2013–2016; 25–75 percent recoverable range, acre-feet) → data/water/ters.json; read at render time by the recoverable_storage line
python3 platform/bulk/build_water_districts.py [--no-download]   # TCEQ's water district registry: every MUD, WCID, FWSD, SUD, irrigation, navigation, drainage and levee district and river/regional water authority TCEQ maps, keyed by its own DISTRICT_ID → data/water/water_districts.json. Attributes only, no boundaries: it answers which districts exist and where TCEQ records them, NOT whether a parcel falls inside one, and it carries no capacity figure of any kind
python3 platform/bulk/build_water_rights.py [--no-download]   # TCEQ water-rights workbooks (active + inactive, owner column dropped) → data/water/water_rights.json; the water_rights line joins the stamped diversion point's number to the right's terms at render time
python3 platform/bulk/build_ccn_release.py [--no-download]   # Water Code §13.254/§13.2541 CCN-release tests: 2020 census county and city counts (TIGERweb) + county adjacency → data/water/ccn_release.json; the ccn_release line screens a parcel at render time
python3 platform/bulk/build_gauges.py [--no-download] [--limit N]   # USGS NWIS: active Texas stream gauges and each one's annual-mean flow record (ten sites per statistics call, batches cached) → data/water/gauges.json; the gauge line finds the nearest at render time
python3 platform/bulk/build_reservoirs.py [--no-download]   # TWDB Water Data for Texas: monitored reservoirs, conservation storage and percent full on the reported day → data/water/reservoirs.json; the reservoir line finds the nearest at render time
python3 platform/bulk/build_reservoir_history.py [--no-download] [--refresh]   # TWDB Water Data for Texas: each monitored reservoir's daily storage series (raw CSVs under data/water/raw/wdft_reservoirs/, never committed) summarised to period of record, record low/high, median, last-ten-year shares and per-year rows → data/water/reservoir_history.json; the reservoir line appends the history clause
python3 platform/bulk/build_drought.py [--no-download] [--weeks N]   # US Drought Monitor county statistics for Texas, the latest 13 weekly maps → data/water/drought.json; the drought line reads the parcel's county at render time
python3 platform/bulk/build_drought_history.py   # the WHOLE US Drought Monitor record by county → data/water/drought_history.json; 254 counties x 1,394 weekly maps, 2000-2026 (yearly CSVs cached under data/water/raw/usdm_history/, ~32 MB, not committed). Per county: the share of weeks at each level or worse over the whole record and over the last 10 years, the longest unbroken spell at D2+ and D3+, and the deepest level reached with its date. Same half-the-county rule as build_drought.py, on purpose, so the history and this week's status are comparable numbers in one sentence. THE RECORD BEGINS IN 2000 and therefore excludes the 1950s drought of record Texas water planning is built on; every Texas county has touched D4 since 2000, so the SHARE of weeks is what distinguishes counties, not whether D4 was ever reached. The droughthistory clause appends it to the drought site line
python3 platform/bulk/build_soil_water.py   # SSURGO map-unit seasonal water table and drainage → data/water/soil_water.json; 253 counties, 14,548 map units, 2,891 with a water-table depth (1,667 within 60 cm). Reads NRCS's OWN aggregated muaggatt table, so the reduction from components is NRCS's and the store records which rule made each column: annual/April-June water table are component MINIMA in centimetres, drainage is the DOMINANT CONDITION with the WETTEST component beside it. A NULL depth is not zero and not unknown — it is the survey saying no water table occurs in the profile. Rendered as a clause on the SOIL site line (never the water section): mapped soil drainage, never a groundwater supply. Requires the cad_local/.soils_*.json caches the soil pass writes
python3 platform/bulk/build_impaired.py [--no-download]   # TCEQ Integrated Report impaired stream segments and reservoirs (303(d)) with simplified geometry → data/water/impaired.json; the impaired line finds the nearest at render time
python3 platform/bulk/build_springs.py [--no-download]   # USGS NWIS: every registered Texas spring with coordinates and local aquifer code → data/water/springs.json; the springs line finds the nearest at render time
python3 platform/bulk/build_designstorm.py [--no-download]   # NOAA Atlas 14 Vol. 11: 24-hour rainfall grids for the 2/10/25/100/500-year return periods → data/water/designstorm.npz; the design-storm line reads the centroid's cell at render time
python3 platform/bulk/build_floodstages.py [--no-download] [--pause 0.3]   # NOAA NWPS: every Texas NWS gauge's flood categories (action/minor/moderate/major stages) and record crests → data/water/flood_stages.json; the gauge line joins them by USGS site number at render time
python3 platform/bulk/build_disposal.py [--no-download]   # RRC public viewer: every mapped injection/disposal and commercial disposal well point (API number, location) → data/water/disposal_wells.json; the disposal-wells line finds the nearest at render time
python3 platform/bulk/build_pws_sources.py [--no-download]   # TCEQ SWAP source layer: every mapped public water system well (system, aquifer, depth, status) and surface intake → data/water/pws_sources.json; the public-water-sources line finds the nearest at render time
python3 platform/bulk/build_capture_zones.py [--no-download]   # TCEQ source-water capture zones (2-year, 5-year, half-mile fixed radius; 23,450 polygons of 5,728 systems) → data/overlays/capture_zones.geojson; read at render time by the source_water_protection line
python3 platform/bulk/build_watershed_plans.py [--no-download]   # TCEQ's Clean Water Act §319 watershed protection plans (55 plans, 45 EPA-accepted) → data/water/watershed_plans.json and data/overlays/watershed_plans.geojson; counties are the measured overlap of each plan's own polygon with the county boundary, not a TCEQ field. A plan is VOLUNTARY and NONREGULATORY: inside one is not a restriction on the parcel, not a finding about its water, and not an entitlement. Read at render time by the source_water_protection line
python3 platform/bulk/build_water_conservation.py [--no-download]   # TWDB's conservation reporting: total GPCD as reported in WCP annual reports 2016-2024, the utilities' own five/ten-year GPCD goals, TWDB's separately-calculated planning GPCD 2016-2023, the regional planning groups' decade goals, implemented BMPs, recommended conservation strategies, and who must file what and when under 31 TAC §363.15, §358.5 and §358.6 → data/water/water_conservation.json. All 254 counties. FOUR different GPCD quantities, never averaged together, and NONE of them is a limit, a permit condition or an entitlement
python3 platform/bulk/build_desal_plants.py [--no-download]   # TWDB's 59 desalination plants (43 counties, 52 operating and 7 idle) with water source, process, raw-water TDS and the production figure → data/water/desal_plants.json. The service publishes NO unit: MGD is corroborated against TWDB's own facts page and its subtotals, and recorded as corroborated. TWDB calls the same figure both PlantProduction and design capacity, and the store does not choose between them — it is not spare capacity and not a commitment to serve
python3 platform/bulk/build_puc_water_utilities.py [--no-download]   # the 462 water and sewer utilities the PUC RATE-REGULATES, keyed by CCN number → data/water/puc_water_utilities.json. 437 of them join a held CCN service-area polygon BY NUMBER (324 water, 113 sewer); the 25 that do not are reported, never matched by name. Says WHO has a PUC tariff, NOT what the tariff is: no rate, no fee, no capacity. A city or district CCN is absent by definition — it sets its own rates. No responsible-individual name, email, phone or street address is carried
python3 platform/bulk/build_district_fees.py   # what each groundwater district's OWN RULES say about production and export fees, from the rules documents already held → data/water/district_fees.json. A CLASSIFICATION, NOT A PRICE LIST: ADOPTED_IN_RULES (7) / CEILING_ONLY (7) / DISCRETIONARY_RATE_IN_RULES (1) / FEE_ADDRESSED_AMOUNT_UNCLASSIFIED (4) / FEE_ADDRESSED_NO_AMOUNT (39) / NOT_ADDRESSED (13), over 71 districts. A CEILING IS NOT A FEE, and neither is a figure the district merely MAY assess. READ THE FINDING WITH charged_on: three districts' stated rate is charged on water TRANSPORTED OUT of the district and says nothing about producing it. settles_a_production_rate is the field that answers the production question — true for 4 of 71. Fetches nothing
python3 platform/bulk/fetch_district_fee_docs.py [--limit N] [--pause 1.0] [--refresh]   # asked BEFORE anyone drafts a records request: does the district publish its fee schedule itself? → data/water/district_fee_docs.json. 20 of the 50 districts whose rules do not settle a PRODUCTION rate publish a fee schedule or fee order on their own site, so 20 requests are unnecessary. The target rule is one field — settles_a_production_rate on the fee store — not a list of findings, so a district whose rules state only an EXPORT rate is still searched. FEE_DOCUMENT_PUBLISHED means a CANDIDATE AT A URL — nothing is downloaded or read, a 'Proposed' label is flagged and is not an adopted fee. SITE_UNREACHABLE (our connection failed, transient) is kept apart from SITE_REFUSED (the site declined). Re-running RESUMES by default (a settled district is kept; only a refusal or an unreachable site is retried), so --refresh is required after any change to the shape of a record. Sends nothing, submits nothing, bypasses nothing
python3 platform/bulk/district_fee_requests.py   # what still has to be ASKED about district production fees, and the evidence it has to be asked → data/water/district_fee_requests.json. 30 requests PREPARED AND NOT SENT across 99 counties; 20 districts need none because they publish a fee document themselves. NOTHING IS SENT — this module has no mailer, no address book and no transport, and stores no recipient, address or officer. The question asks for the adopted amount, its unit AS ADOPTED, its use class, the adopting instrument and both the adoption and effective dates, because a production fee and an export fee differ, units differ by use class, and a ceiling is not a fee. A district whose site could not be read is deliberately NOT in the prepared set. THE FIRST QUESTION FITS WHAT THE RULES ALREADY SETTLE: a district whose stated rate is on exported water is told so and asked for the production fee separately; one whose rules print a figure it MAY assess is asked whether that figure is in force; one whose rate covers a single use class is asked only for the classes it does not cover
python3 platform/bulk/build_sso.py [--no-download]   # TCEQ's reported sanitary sewer overflows since Sept 2010 → data/water/sso.json. 55,164 incidents, 2,083 reporting operators keyed by TCEQ RN, 215 of 254 counties. AN OVERFLOW IS NOT A CAPACITY FIGURE and only INFILTRATION AND INFLOW (6,793, 12.3%) is about capacity at all — grease blockages, line breaks and power outages are not, so capacity_related_incidents is counted apart and is never the total. Volumes sum ONLY the 53,860 incidents reported in gallons; barrels, cubic yards, pounds and opacity are counted separately and never converted. No coordinates: county and operator context, never a tract finding. A county absent from the store has none REPORTED, which is not none
python3 platform/bulk/build_swap_watersheds.py [--no-download]   # TCEQ SWAP: truncated watersheds upstream of public surface-water sources and areas of primary influence, reservoir names by watershed id → data/overlays/swap_watersheds.geojson; the source-water-protection line reads it at render time
python3 platform/bulk/build_swqm_stations.py [--no-download]   # TCEQ surface water quality monitoring stations (10,291; id, water body, type, status, segment, USGS gauge) → data/water/swqm_stations.json; read at render time by the water_quality_monitoring line
python3 platform/bulk/build_pws_restrictions.py [--no-download]   # TCEQ's list of public water systems limiting water use (self-reported since 2025-01-01; stage, supply outlook, date) → data/water/pws_restrictions.json; the water-system line joins it by SDWIS id
python3 platform/bulk/build_water_loss.py [--no-download]   # TWDB water loss audits 2015 onward (one workbook, a sheet per year): system input, connections, population, losses, ILI, GPCD, validity score per PWS id and year → data/water/water_loss.json; the water-system line appends the latest audit
python3 platform/bulk/build_water_use.py [--no-download]   # TWDB planning dashboard workbook: Water Use Survey estimates by county and category 2000 onward and the adopted 2026 regional plan demand projections 2030–2080 (region splits summed) → data/water/water_use.json; the water_use line reads the county
python3 platform/bulk/build_water_use_sources.py --fetch [--limit N]   # TWDB water use survey county report WITH REUSE through the same report viewer (year dropdown 2000–2024, one year per request, resumable): each category's groundwater, surface-water and reuse split per county, cached under data/water/raw/water_use_sources/
python3 platform/bulk/build_water_use_sources.py --build   # → data/water/water_use_sources.json (county → year → {population, category: [total, groundwater, surface water, reuse]}), reconciled against the statewide totals the report repeats on every row; the water_use line carries the split
python3 platform/bulk/build_gw_pumpage.py --fetch [--years 2000-2024] [--limit N]   # TWDB historical groundwater pumpage estimates by county, aquifer and category, 1980 onward, through the public report viewer's own Export → CSV (no login or CAPTCHA; one year per request with a pause; resumable; data/water/raw/gw_pumpage/<year>.csv with a manifest of bytes, sha256, rows and the report's run time)
python3 platform/bulk/build_gw_pumpage.py --build   # → data/water/gw_pumpage.json (county → aquifer → year → six categories in acre-feet; all-zero rows dropped); the groundwater_pumpage line reads the county and the mapped aquifer
python3 platform/bulk/build_wam.py [--no-download] [--refresh] [--only SLUG]   # TCEQ's Water Availability Models, 21 basin decks (raw zips under data/water/raw/wam/, ~90 MB, never committed) → data/water/wam.json: each model's title lines verbatim, the run date found in whichever of them carries one, the period of record from the JD record, the control-point network with each point's downstream point, the water-right RECORD count (not a count of rights), and per-control-point annual statistics from the naturalized flow file. These are WRAP model INPUTS: unappropriated flow is what WRAP computes from them and this builder does not run it, so the store holds no availability figure and says so. Flow units are null because the decks state none. Periods of record differ by basin, so cross-basin flow comparisons are not like for like
python3 platform/bulk/water_freshness.py [--check]   # → data/water/freshness.json and platform/docs/water-freshness.md: every water store's source cadence, publication date, retrieval date, age and recheck interval, with closed archives marked one-off rather than stale and the sources whose cadence nobody has established listed as the backlog; --check exits 1 on anything past twice its interval. Declarations live in data/water/freshness.yaml
python3 platform/bulk/build_water_gaps.py   # → platform/docs/water-gaps.md and data/water/gaps.json: what every water coverage number MEANS. A dataset at 84/254 is not automatically 170 counties of missing work — Texas has 119 major reservoirs, so 84 is the complete answer. Each of the 62 datasets declares in data/water/gaps.yaml whether its absent counties are COMPLETE, NOT_APPLICABLE, PARTIAL (with a gap type and a next executable action), MEASURE (the number is a finding, not a deficiency), BLOCKED or UNRESEARCHED. **The builder writes nothing** if a dataset in the matrix has no declaration, if a declaration names a dataset the matrix no longer has, if a PARTIAL lacks a next action, or if a store on disk is read by no module and is not declared as deliberately unread. Whether a store is RENDERED is measured by looking for its filename in platform/etl and platform/portal, not asserted — and the name must START a filename rather than sit inside one, because "wells.json" is a substring of "disposal_wells.json" and the plain scan therefore credited disposal.py with reading a store it never opens. **The page covers the whole water estate, not one directory**: data/mag (the modelled available groundwater, a CSV), data/gwdb (the observation parquet), data/wells, data/pws and all 33 shared overlays are enumerated off disk beside the matrix, each declared or refused. Scoping it to the matrix alone is what let it publish a dataset count with the modelled available groundwater — acquired, parsed and rendered the whole time — in none of it
python3 platform/bulk/build_gcd_counties.py [--resolve-dfc]   # which counties each groundwater conservation district covers, from ITS OWN PUBLISHED BOUNDARY intersected with county boundaries — never from its name. 'Brewster County GCD' is the temptation: a district named for a county is not confined to it, and TWDB flags 33 of its 101 districts Delimitation rather than Coextensive precisely because their boundaries do not follow county lines. **TWDB checks the work**: every district carries CNTIESNUM, the publisher's own county count, and where our intersect disagrees the district is listed as a disagreement rather than quietly published — 79 of 101 agree. --resolve-dfc then gives the 53 adopted desired future conditions that name a district and no county their counties, ONLY on the agreeing set: 38 resolved, 15 left unresolved naming their district, counties with a DFC 126 → 138. The source's own naming is never overwritten — counties/county_keys stay as TWDB printed them and the resolution sits beside them
# (no builder) platform/etl/waterinfra.py   # RENDER-TIME, no store of its own: the four layers the gap inventory found unread. water_districts.json (2,765 districts, the MUD/WCID/supply-corporation ones beside the GCDs) and puc_water_utilities.json (879 rate-regulated IOUs) on the water-system line; desal_plants.json (59 plants, nearest by county then by straight-line distance) on the same line; gam_county_properties.json (modelled horizontal hydraulic conductivity and thickness) on the groundwater-model line. Each says what KIND of thing it is: a district is an AUTHORITY not a connection, rate regulation is who sets the TARIFF not who can serve, a plant is a REGIONAL FACILITY and never this parcel's supply, and a modelled conductivity is a MODEL INPUT — not a measurement, not a yield, not a permitted volume
python3 platform/bulk/build_entity_pumpage.py --fetch [--counties ANDERSON,...] [--limit N]   # TWDB per-entity county pumpage (report SumFinal_CountyPumpage) through the same report viewer's Export → CSV: who pumped, from which aquifer, self-supplied or purchased, with the seller named and the well count given, 2000 onward; one county per request with a pause, capped-backoff retry on a new session when the report server 504s, resumable, data/water/raw/entity_pumpage/<COUNTY>.csv with a manifest of bytes, sha256, rows and the report's run time
python3 platform/bulk/build_entity_pumpage.py --build --check   # → data/water/entity_pumpage.json, keyed by TWDB's own SurveyNo — which is NOT a TCEQ PWS number, so nothing here is attached to a public water system, a service area or a parcel and the linkage is recorded unresolved; rows stored verbatim in source order because the exported columns do not uniquely identify one; --check reconciles the entity gallons against data/water/gw_pumpage.json's acre-feet at 325,851 gal/AF, which is how the unit was established
python3 platform/bulk/build_gcd_directory.py --build   # TWDB's own groundwater-district pages (gcdinfo1-3.asp): every authority's website, enabling and amending legislation and management-plan history → data/water/gcd_directory.json, matched to data/overlays/gcd.geojson and to the counties each mapped boundary covers; the GCD overlay's GCD_HOME_1 column is empty for all 101 features, so this is where rules research starts. A directory, not a rules compilation — no limit, spacing, threshold or fee is stated here
python3 platform/bulk/build_gcd_directory.py --restamp # refresh each authority's rules_status from data/water/district_rules.yaml WITHOUT fetching anything, and report any rule encoded under a name no authority carries. Run it after encoding a district: the status is stamped at build time, so without this the directory — and every document generated from it — keeps reporting a district as NOT_RESEARCHED after its rules have been read. test_etl fails if the two disagree
python3 platform/bulk/build_district_rule_docs.py --build [--limit N] [--pause 1.0] [--all] [--recrawl]   # for every groundwater authority whose rules are unread, fetch its own site and the pages its navigation labels rules, regulations or regulatory, governing or government documents, ordinances, bylaws, a management plan, permitting, policies, legal or documents — rules-named pages first — and record the candidate documents with the link text that named them and each file's size by HTTP HEAD → data/water/district_rule_docs.json. Resumable: an authority already looked at is skipped. NOTHING IS DOWNLOADED and no rule is extracted — this turns "unresearched" into a named document to read or a recorded reason there is none. Same site only, one request at a time with a pause, at most six pages, and a page linked from three menus is fetched once; a site that refuses is recorded with its status and left alone. "No candidate" means no document this crawl could see, not that the district publishes no rules. A LINK WITH NO FILE EXTENSION IS NOT DISCARDED: where the district's own words already call it rules, an HTTP HEAD asks the server what it serves and a document content-type is admitted, which is how four districts on website builders that serve files from opaque paths were recovered. The label filters run first so the request is only spent on a link already named as rules; `admitted_by` on every candidate says whether an extension or a content type earned it. BOTH LABEL GATES BOUND ON LETTERS, NOT WORD CHARACTERS: an underscore is a word character, so `\b` never fires between `_` and the next letter and a rulebook filed as `..._District_Rules.doc` was invisible — Southern Trinity GCD read as publishing nothing for that reason alone. The skip gate got the same treatment in the same pass, because widening only the admitting one would let `Board_Minutes` through the gate meant to stop it. --recrawl is what makes a filter fix REACH the store, since a held record is otherwise skipped, and it takes a district back in scope on either of two tests: the last crawl found no document naming itself rules (the fix admits more), or a document it DID accept as rules would no longer survive the skip gate (the fix admits less). The second exists because "found nothing" cannot catch a record that is wrong in the other direction — Saratoga UWCD's rules-named document was a notice of a hearing ABOUT rules. --recrawl alone stays inside the unread set; pair it with --all to reach authorities whose rules were already read by another route
python3 platform/bulk/fetch_district_rules.py --build [--limit N] [--pause 1.0]   # read the documents the sweep located: one download at a time with a pause into data/water/raw/district_rules/ (not in git), pdftotext -layout, then up to four candidate passages per question (per-acre cap, spacing and tract size, exempt well, export, moratorium, adoption date) with the page and the nearest numbered heading above them → data/water/district_rule_passages.json. Contents lines and defined terms rank last, not dropped — a definition is sometimes where a district states its cap. A passage is a lead for a person to read: the rule number beside it is the nearest heading above it, not a citation, and NO value reaches data/water/district_rules.yaml from here automatically
python3 platform/bulk/build_gam_grids.py --build [--limit N] [--only CODE] [--refetch] [--max-mb 400]   # read every TWDB groundwater availability model's GRID and say which Texas counties it computes over → data/water/gam_grids.json. THE SIZE BLOCKER WAS A CATEGORY ERROR: data/water/gam_models.json registers 180 artifacts whose sizes differ by three orders of magnitude, and the 10.6 GB figure that stalled this is the 24 GAM **Properties** archives (hydraulic conductivity, storativity, layer structure). The 27 **grid** archives come to 798 MB in total and the largest single one is 287 MB, so separating the two families turned an impossible job into a bounded one. NOTHING IS EXTRACTED FROM A ZIP: GDAL opens the geodatabase or shapefile inside it through /vsizip/, so the only file on disk is the archive, and it is deleted the moment the grid has been reduced. TWO grids are published as **7-zip**, which /vsizip/ cannot open, and they were recorded as unread for exactly that reason until py7zr was installed — a missing DECODER on this side, like the Brotli case, not an access control being worked around. For those the archive is LISTED and only the dataset members are extracted: the northern Gulf Coast grid unpacks to a gigabyte, of which the geodatabase is 120 MB, and the model's own input and output files are never written to disk. That path refuses out loud, with the numbers, when even the dataset would not fit, and the extracted copy is deleted with the archive. THE FIRST POLYGON LAYER IS NOT ALWAYS THE GRID: the Cross Timbers geodatabase leads with a single-polygon ACTIVE FOOTPRINT, which read as one cell in one county for a model spanning several, so the layers are counted and the largest is taken, with every polygon layer considered recorded in the row — peak footprint is one archive, and the url, byte count and sha256 in every row are what make it fetchable again. Geometry is read in 20,000-cell chunks, so a 200,000-cell grid costs the same memory as a small one, and every model is checkpointed so a stopped run resumes. Per model it records the grid layer, its CRS, the cell count, how many cells are ACTIVE in each model layer (IBOUND/AQ_Active), the cell size the grid actually uses, the bounds, and the counties it covers with a cell count each — taken from TWDB's OWN CountyName stamp where the grid carries one, and otherwise by testing each cell's centre against the county boundaries, with which of the two was used recorded per model because they are not the same evidence. A county under a model means a regional-scale model computes there: NOT a measurement, NOT a permitted volume, and NOT a finding that water is available or legally producible on any parcel
python3 platform/bulk/fetch_district_mgmt_plans.py --build [--limit N] [--pause 1.0] [--refetch] [--only NAME] [--max-mb 60]   # read TWDB's OWN copy of every authority's approved groundwater management plan → data/water/district_mgmt_plans.json. Texas Water Code 36.1071 makes each district file a plan with TWDB, which approves and then publishes it under its own per-district path, so this route does not depend on the district having a working website — which is the point: TWDB lists a City of Corpus Christi parks URL as the Corpus Christi ASR district's website, and crawling it returned city documents, while TWDB's copy of that district's 2019 plan carries its full Rules and Regulations as Appendix C. Each plan is fetched once with a pause into data/water/raw/mgmt_plans/ (not in git), converted with pdftotext -layout, and reported at four stages that are counted SEPARATELY — LISTED (TWDB names a plan), FETCHED (the bytes arrived), READ (a text layer came out) and RULES_EMBEDDED (the plan carries the district's own adopted rules). The last one needs both halves of its evidence: a line that is ONLY a rules-document title, and at least twelve distinct numbered rules somewhere in the plan; the threshold is written into every row so the judgment can be argued with. A plan a district still owes TWDB is listed with no file and is never counted as held. THE NEWEST LISTED PLAN IS OFTEN NOT A TWDB COPY — TWDB links the district's own domain for the most recent cycle in several cases, and those are the links that fail — so the reader walks DOWN the list, newest first, up to four plans, records what each host said, and says in the row which plan it actually read and that a newer one exists unheld. It also names the host that answered: calling a 404 on rollingplainsgcd.gov "TWDB answered 404" accuses the wrong party and hides whose file is missing. Resumable: a district is skipped when the plan held IS the newest, or when the last run already asked the newest and recorded the refusal, so the budget is not spent re-asking a host that already said no; --refetch overrides, which is how a newly published plan is picked up. Disk is the binding constraint — the full set is over a gigabyte — so a PDF is kept while a retention budget and a free-space floor both allow and is otherwise released AFTER its text is written, with pdf_retained: false and the reason recorded, so the store never implies a file is on disk that is not. A plan above the per-plan ceiling is recorded with its size and the ceiling rather than silently skipped, and --max-mb raises it; the two above the 60 MB default are Lower Trinity's at 188 MB and Medina's at 65 MB. NOTHING here encodes a rule WHAT ARRIVES IS NOT ALWAYS A PDF, and the reader decides by the file's own MAGIC BYTES rather than by a content-type header: TWDB lists some districts' plan as a FILE and others' as the district's own landing PAGE, and a page saved under a .pdf name reads as a PDF with zero pages, which the reader used to explain as 'a scan; it needs OCR' — sending an OCR job after a document that was never an image. It happened twice, to Santa Rita and Southwestern Travis, each of which had its rulebook one link off that page. Now the row says 'not a PDF at all', takes ONE hop to the plan PDF that page links, and records the address it followed; where a page offers several PDFs and none names a plan it takes nothing and says so, because guessing between a district's rules, its fee schedule and its plan would be worse than stopping.
python3 platform/bulk/build_gam_properties.py --build [--limit N] [--only CODE] [--refetch] [--extract-mb 600] [--download [--max-mb 400]]   # read each TWDB groundwater availability model's FLOW PROPERTIES grid — what the model believes the rock does → data/water/gam_properties.json. THESE ARE MODEL INPUT PARAMETERS, NOT MEASUREMENTS: each figure is what a calibrated regional model USES for a cell, not a measurement of the aquifer, not a well's yield or specific capacity, not a permitted volume, and not a finding that water is available or legally producible on any parcel. TWDB's own readme says only ACTIVE cells (ibound = 1) appear in these files at all. The family is 11.12 GB compressed across 24 archives and every one is 7-zip, which GDAL cannot open — a missing DECODER on this side, like the Brotli case, not an access control being worked around. With py7zr the archive is LISTED first and only the *_flow_props.csv and the two text files documenting it are extracted; the geopackage beside each CSV carries the same rows with geometry at several times the size and is deliberately left alone, because the cell's layer, row and column are in the CSV and the grid geometry is already held in gam_grids.json. Llano Uplift is the shape of it: 86 MB taken out of a 2,125 MB archive. THE COLUMN NAMES ARE NOT ONE VOCABULARY and reading only one of them ships empty numbers — four models use MODFLOW-96's BCF names (hy, sf1, sf2, vcont), fourteen use LPF/UPW (hk, vka, ss, sy) and four use MODFLOW 6 (k, k33, ss, sy, idomain), and a cell's bottom is `bot` in some files and `botm` in others. Each recognised column is reduced under its own meaning and records WHICH column it came from, and quantities that are not the same are never pooled: vertical LEAKANCE (vcont, per day) is a conductivity divided by a distance and is not a vertical CONDUCTIVITY (vka/k33, feet per day); a storage COEFFICIENT (sf1, dimensionless) is not a SPECIFIC storage (ss, per foot). Per layer it records active cells, the min/p10/median/p90/max of each property, cell thickness from top - bot, and how many cells carried no value for a column — a blank is counted, never defaulted to zero. THE ARCHIVE IS NEVER WRITTEN HERE. It is read where it is published, over HTTP range requests (platform/bulk/httpfile.py), and only the flow-properties members are unpacked — which is what retired the two rows that used to say "too large": the northern Carrizo-Wilcox archive is 1,498 MB on the server and gave up its properties in 17 requests and 117 MB, the northern Trinity archive is 4,717 MB and took 85 requests and 688 MB. A 7-zip file cannot be piped (the reader seeks to the end for the header and back), so the seeking happens on the server instead of on disk; ranged GETs are an ordinary feature the host advertises and the bytes that arrive are the bytes a download would have written. Read in place there is no local copy to checksum, so the row carries a null sha256 and says why rather than leaving a field that looks verified, and it records the server's own byte count beside the registry's where they disagree — they do, for both of these. --download forces the old path, which writes the whole archive first and is the only thing --max-mb applies to. MOST OF THESE FILES ARE LONG (one row per cell with a lay column) AND THE NORTHERN TRINITY ONE IS WIDE: one row per vertical STACK with each layer in its own columns, k_1 ... k_8. Read the long way it reported one layer, no recognised columns and 602,501 "cells" that are stacks; the layout is now decided from the column names, and a layer of a stack counts as a cell only where its own idomain says the model computes there platform/bulk/httpfile.py IMPORTS `requests` LAZILY, inside HttpFile.__init__, and that is not style: CI installs requirements.txt, which does not carry requests, so a module-level import made every builder that reads this file unloadable on the runner — nine green steps locally and a red one there, for a dependency nothing in the tested surface needs. The ETL suite now loads httpfile, both GAM builders and the plan fetcher with `requests` BLOCKED by an import hook, which is what the runner looks like.
python3 platform/bulk/build_gam_county_properties.py --build [--limit N] [--only CODE] [--refetch] [--max-mb 800]   # (--max-mb covers the GRID only; the properties archive is read in place)  put each GAM's flow properties under a COUNTY NAME → data/water/gam_county_properties.json. gam_properties.json says what a model believes the rock does per LAYER; this says it per county, which is the form a site question can reach. The join is the model's OWN GRID, which carries both the cell's row and column and TWDB's own county stamp for that cell, so the county assignment is the PUBLISHER'S and not a reconstruction. NO GEOMETRY IS READ — every TWDB grid carries a county field, so the grid opens with read_geometry=False, columns only: no shapely, no spatial index, no polygon test, and peak disk is one archive at a time deleted as soon as it is reduced. A properties row whose (row, col) is not in its own model's grid is COUNTED and dropped, never guessed at, and any pair matching under 99% is named in the store's metadata — one is: the northern Edwards BFZ pair matches 81.8%. A TEXAS COUNTY IS MATCHED AS WRITTEN, NEVER CASE-FOLDED: TWDB writes a Texas county the way the boundary file does and an out-of-state place in ALL CAPS, so case-folding filed the High Plains model's COLORADO — the state, sitting beside KANSAS and NEW MEXICO — as Colorado County on the Gulf Coast. The properties archive is read WHERE IT IS PUBLISHED, through httpfile.HttpFile, so the only archive this pass writes to disk is the grid; the layout question is shared with build_gam_properties.column_plan so the two readers cannot disagree about whether a file is long or wide. GRIDS DO NOT AGREE ON WHAT A COLUMN IS CALLED — most write row/col, MODFLOW-USG writes prow/pcol, the northern Trinity grid writes column_ — and a grid whose column field is not recognised joins NOTHING and says so, which is how that one was found. A Texas county with nothing here is named in the metadata beside the models that publish a grid and no properties archive, so an absence at the source (El Paso, Presidio) is not reported as a file this pass failed to read. STILL MODEL INPUT PARAMETERS: a county name on a calibrated model parameter adds reach, not authority, and it is still not a measurement, not a well's yield, not a permitted volume and not a finding that water is available or legally producible on any parcel
python3 platform/bulk/district_table.py   # → platform/docs/groundwater-districts.md: every authority with the counties it covers, its rules status and which of the seven rule topics are held versus open — the statewide district research backlog
python3 platform/bulk/build_npdes_permits.py   # Texas NPDES permits with design flows from EPA ECHO's ICIS-NPDES extract (data/water/raw/echo/ICIS_PERMITS_TX.csv, cut from npdes_downloads.zip) → data/water/npdes_permits.json; the outfalls line joins it by NPDES id
python3 platform/bulk/build_dmr_flows.py [--fy 2024,2025,2026] [--no-download]   # EPA ECHO per-state fiscal-year DMR files, one or more years: reported flow per permit and outfall (average-type mean/range/periods, limit, highest maximum) → data/water/dmr_flows.json. The headline figures come from the newest CLOSED fiscal year, so they cover a whole year; every year asked for is kept under that outfall's `years`, a year still running named as such. The outfalls line appends the reported-discharge clause and then what each other year reported — years are listed, never differenced into a trend, because a year with more monitoring periods in it is not a year with more discharge
python3 platform/bulk/build_outfalls.py [--no-download]      # TCEQ outfalls viewer: every mapped TPDES wastewater outfall (permit, permittee, status, discharge type, segment) → data/water/outfalls.json; the wastewater-outfalls line finds the nearest at render time
python3 platform/bulk/build_gw_contamination.py [--no-download]   # TCEQ groundwater contamination viewer: the Groundwater Protection Committee's active (as of 2023) and inactive cases → data/water/gw_contamination.json; the groundwater-contamination line finds the nearest at render time
curl -sL -o data/sdr/raw/SDRDownload.zip https://www.twdb.texas.gov/groundwater/data/SDRDownload.zip   # the full Submitted Drillers Reports database, 151 MB zipped and refreshed nightly (0.82 GB unpacked — it is never extracted)
for u in 2023-08/ucmr5 2024-04/ucmr4 2024-04/ucmr3; do curl -sL -o data/water/raw/ucmr/$(basename $u)-by-state.zip "https://www.epa.gov/system/files/other-files/$u-occurrence-data-by-state.zip"; done   # EPA UCMR by-state archives
python3 platform/bulk/build_ucmr.py   # Texas rows only from EPA's Unregulated Contaminant Monitoring Rule: UCMR 5 (29 PFAS compounds and lithium, 225,524 results at 1,154 systems), UCMR 4 (88,514) and UCMR 3 (90,982) → data/water/ucmr.json, keyed by PWSID with detections and non-detections counted separately and the minimum reporting level beside them; cycles are never pooled; the water_system line carries the newest cycle
python3 platform/bulk/build_sdr_tech.py   # every SDR technical table the well-point inventory drops: 364,351 water levels (decimal feet below land surface, with date, method and artesian flow), 327,576 well tests with the test type beside every yield, 249,892 water-bearing strata, 5,116,077 lithology intervals, 1,389,946 casing runs (screen and perforation marked), 7,295 injurious-constituent rows, plus filter pack, borehole, annular seal, completion, packers, plug-back and drilling method → data/water/sdr_tech.json (index) + data/water/sdr_tech/<county>.json.gz (gzipped detail, so a render-time lookup reads one county in under a tenth of a second); joined on WellReportTrackingNumber to WELL REPORTS only, because 122,538 tracking numbers also name a plugging report; the drillers_reports line reads the centroid
python3 platform/bulk/build_gwdb_welltest.py   # TWDB GWDB WellTest: every recorded well test with the test type gwdb_bulk drops — Pump, Jetted, Bailer, Estimated, Other, Unknown — the yield's reported form (a number, an at-least, an approximate or a band), drawdown, duration, and specific capacity only where a Pump test reports both an exact yield and a positive drawdown → data/water/gwdb_welltest.json; per-county Pump-test distributions at n≥5; the groundwater-evidence line names the type instead of calling every test a pump test
python3 platform/bulk/build_gw_levels_county.py   # TWDB GWDB water levels summarised per county and aquifer → data/water/gw_levels_county.json; 2,186,929 usable measurements, 9,618 wells fitted over 1996-2026. The quantity is DEPTH BELOW LAND SURFACE, so a positive median is a FALLING level; water-level elevation is in the store and deliberately not trended because the land surface it is derived from is itself interpolated. Each well becomes one annual median before it earns an OLS slope (>= 5 years spanning >= 10), and the county figure is the median of WELL slopes, never a pooled fit — the same rule gwdb_bulk uses at the parcel, so the two figures stay comparable. Five coverage measures, not one: 254 counties with wells inventoried, 254 with a usable level, 254 measured in the last 10 years, 254 with a trendable well, 246 with the 3 a median is quoted from — the last is the rung a published median comes off and the only one short of 254; the aquifer_condition site line reads it
python3 platform/bulk/build_subsidence.py [--no-download]   # Harris-Galveston and Fort Bend subsidence districts' own feature services: the five regulatory-area polygons (HGSD Areas 1-3, FBSD Areas A and B), the 2021-2025 GNSS subsidence rates in cm/yr referenced to GOM25, and HGSD's reported groundwater use per area in MGD 1976 onward → data/water/subsidence.json; the build measures the rate's sign convention, the letter classes' bands, ring separability and area overlap rather than assuming them; the subsidence line reads the centroid; now also the districts' earlier rate windows (2016-2020 through 2020-2024 for Harris-Galveston, 2020-2024 and 2021-2025 for Fort Bend — 250 monuments, 1,157 readings), the seven regional water authorities the district maps, and the 21 cumulative-subsidence contour lines. The window comes from the layer's own name, never from StartYr/EndYr (those are the monument's period of record); overlapping windows are flagged as not independent; the 2018-2022 layer whose rate column is called Rate1721 is recorded as disputed rather than resolved; the authorities layer carries no fee column and the contours carry no unit, and neither is invented
python3 platform/bulk/build_gam_registry.py --build   # TWDB's GAM Downloads table → data/water/gam_models.json: all 32 published groundwater availability models with every artifact TWDB distributes (model files, geodatabases, model grids, reports, other data), each with the compressed and uncompressed size TWDB states — 65.6 GB compressed, 278 GB uncompressed in total, which is what makes an acquisition plan for model output real rather than aspirational. Joined to the boundary overlay on TWDB's own model code, or on the model page the boundary layer itself names; 13 of 15 polygons joined, the two unjoined recorded with the reason. Holds no model output; the groundwater_model line names the published evidence and quotes TWDB's regional-scale-only disclaimer
python3 platform/bulk/build_gam_registry.py --measure [--pause 0.15]   # asks every artifact's host how big the file actually is (HTTP HEAD, Content-Length only — nothing is downloaded) and records it beside the size TWDB's page states: 87.7 GB as served against 65.6 GB as published, with 11 artifacts where the page is out by more than a tenth in both directions. Neither figure is corrected
python3 platform/bulk/build_gam_boundaries.py [--no-download]     # TWDB major groundwater availability model boundaries → data/overlays/gam_boundaries.geojson; the groundwater-model line reads which model holds the centroid
python3 platform/bulk/build_bracs.py [--zip PATH] [--extract-only] [--no-extract]   # TWDB BRACS Access database (data/water/raw/bracs/, never committed) read in memory with the pure-Python access_parser (ACRE_ACCESS_PARSER points at a vendored copy): wells with samples, salinity zones by depth, Gulf Coast determinations, log-interpreted TDS → data/water/bracs.json; the brackish_evidence line finds the nearest at render time
python3 platform/bulk/build_water_county_coverage.py   # counts every water store's records per county (county field, point-in-county, or planning keys) → data/water/county_coverage.json and platform/docs/water-county-coverage.md; the gaps list is the acquisition queue's input
python3 platform/bulk/build_evaporation.py [--no-download] [--pause 0.3]   # TWDB Water Data for Texas: gross lake evaporation, precipitation and net per one-degree quad, 1954 to the latest year → data/water/evaporation.json; the evaporation line reads the centroid's quad at render time
python3 platform/bulk/build_pws_areas.py [--no-download]   # TWDB water service boundaries (4,621 provisional PWS service areas) → data/overlays/pws_areas.geojson, and SDWIS WATER_SYSTEM facts per PWS id → data/pws/systems.json; the water-system line reads the centroid's area at render time
python3 platform/bulk/build_water_plan.py [--no-download]   # TWDB 2022 State Water Plan statewide CSVs (needs, demands, existing supply, population by water user group) summed by county and type per decade → data/water/water_plan.json; the water-plan line reads the parcel's county at render time
python3 platform/bulk/build_swp_workbook.py --cycle 2027 [--no-download]   # TWDB's state water plan data summary workbook for one cycle (2027 v1 from the 2026 adopted regional plans; 2022 v4): population, demand, supply, need, recommended strategy supply by type, projects and capital cost, sources by county → data/water/swp_<cycle>.json; the water-plan line adds the cycle clause
python3 platform/bulk/build_watermaster.py [--no-download]   # TCEQ Water Rights Viewer: the four watermaster areas and the 56 final-determination watersheds → data/overlays/watermaster.geojson, fd_watersheds.geojson; the watermaster line reads the centroid at render time
python3 platform/bulk/build_fiber.py                # FCC Form 477 fiber-to-the-premises by 2010 census block (fiber_bulk stamps it)
python3 platform/bulk/roll_diff.py --county Llano [--vintage 2023]   # the roll against the earlier StratMap vintage: new, changed hands, turnover within a mile
python3 platform/bulk/roll_diff.py --tenure --counties Llano,Burnet --skip-done   # the tenure bracket against the 2019 and 2022 vintages (ownership.tenure_min/max_years)
#   a vintage that names no owners or holds under a fifth of today's parcels is skipped and the county says "incomparable";
#   one that matches by place rather than id leaves unmatched parcels without a bracket ("no bracket" in the summary line)
python3 platform/bulk/build_grid_upgrades.py [--refresh]   # ERCOT TPIT planned transmission projects placed at substations (energy_bulk stamps the nearest)
bash platform/bulk/resume_passes.sh --all             # after an interruption: tenure → highway → energy → index, one process at a time; run terrain10.sh after it, not beside it
python3 platform/bulk/build_power_queue.py --fetch  # ERCOT interconnection queue by county (energy_bulk stamps it with the plants)
python3 platform/bulk/build_generators.py --fetch 2024   # EIA-860 plants, operable and proposed
python3 platform/bulk/build_power_prices.py --years 2022 2023 2024 2025 2026   # ERCOT settlement prices, the ERCOT fuel mix and the EIA industrial rate
python3 platform/bulk/build_roads_osm.py --all --pbf data/osm/texas-latest.osm.pbf   # every county's road graph from a state extract (geo2day.com), six minutes
python3 platform/bulk/drivetime_bulk.py --county Llano   # minutes by road to the exit, hospital and town (the chain's drivetime pass)
python3 platform/bulk/roll_map.py && python3 platform/bulk/roll_page.py out.html   # "Where the Roll Is Moving": counts per two-kilometre cell, then the page
python3 platform/bulk/priority_counties.py --md platform/docs/priority-counties.md   # people added 2020-24 x pass status
bash platform/bulk/statewide.sh                     # the chain and then post_chain, as one resumable command
REDO=services,growth WORKERS=4 bash platform/bulk/post_chain.sh   # re-stamp named passes everywhere, then the products

**A long pass will be interrupted, so make the interruption cheap.** Three
statewide passes died part-way in one session: a `pkill` took a process group,
the memory cgroup killed a sweep running beside one, and the container was
reclaimed while the session idled between turns. Files survive all three;
processes survive none. Every pass is per-county and idempotent, so `--resume`
asks the data which counties are done and costs only the county in flight:

```bash
python3 platform/bulk/environment_bulk.py --all --resume   # skips counties carrying every marker this pass writes
python3 platform/bulk/wildfire_bulk.py --all --resume
```

It keys on EVERY marker the pass writes, not one. Keyed on
`parcel.env_checked_m` alone — which every county has carried since an older
run — the environment pass reported "253 of 253 already stamped, 0 to do" and
did none of the enforcement work the run existed for. `--resume` continues an
interrupted run; a deliberate re-run after a change to the pass must not use it.

The five real-data reads post_chain ends with, each runnable on its own. They
read what is on disk rather than what the code intends, which is the only way
to catch the failures that never raise:

```bash
python3 platform/bulk/spotcheck.py --n 3            # random finished parcels, read end to end
python3 platform/bulk/spotcheck.py --markers        # every absence marker against the layer it speaks for
python3 platform/bulk/spotcheck.py --redaction      # memos against the parcel's real owner, legal and situs
python3 platform/bulk/spotcheck.py --prose          # every sentence the product shows, scanned for defects
python3 platform/bulk/spotcheck.py --index          # every screening column, typed against the values it holds
python3 platform/bulk/spotcheck.py --ranges         # every numeric column against what its own name promises (2s statewide)
python3 platform/bulk/spotcheck.py --exports        # the built map products, index columns and tiles against the roll
```
#   or the two halves by hand:
python3 platform/bulk/intake_chain.py --workers 4   # highway, roads, traffic, city/ETJ, designations, wetlands, land cover,
                                                    # 3DEP slope, LANDFIRE fuels, zoning, schools, TxDOT projects, growth
                                                    # (+ permits), subdivision density, rail/airport, services,
                                                    # TCEQ environment, TWDB wells, grid, SSURGO soil, geology,
                                                    # RRC pipelines, NHD streams and ponds, FEMA flood, floodway / 0.2% zones,
                                                    # fiber blocks, ERCOT queue and EIA plants (energy), drive time, the roll diff (last)
                                                    # (--redo services: forget a pass ran and stamp it again everywhere)
python3 platform/bulk/slope_bulk.py --county Collin --res 10   # ten-metre terrain, tiled, for a priority county
platform/bulk/terrain10.sh --priority 20 --from 81      # ten-metre terrain over a run of the priority table, one county at a time,
#   gzipping each county behind it and exiting non-zero if any county was not stamped; a file of county names works too.
#   Sixty counties were read at 10 m on 2026-09-03; docs/terrain-resolution.md compares the two runs.
python3 platform/etl/market_import.py listings.csv --county Llano --source "Broker export" --licence "licensed:x"  # the price card's feed
python3 platform/etl/taxroll_import.py --district hcad --county Harris --fetch      # the district's own roll export → cad_local/Harris.taxroll.json (hcad, dcad, wcad adapters)
python3 platform/bulk/taxroll_bulk.py --county Harris                               # exemptions, the open-space (1-d-1) appraisal, its saving and the rollback estimate on every parcel
python3 platform/etl/taxroll_sweep.py --all                                        # every county in data/taxroll/sources.yaml: fetch the district's export, read it, stamp, drop the download; ledger cad_local/.taxroll.json

python3 platform/etl/taxroll_discover.py [--only Hill,Bell] [--adopt --min-score 14]   # read each unimported district's own site for a roll export; data/taxroll/discovery.json is the evidence, --adopt writes the best candidate into sources.yaml (district auto; the importer refuses what it cannot read)
python3 platform/bulk/deficit_repair.py --county Comanche | --all [--max-mb 150] | --status   # re-fetch a county's StratMap archive, convert to scratch with the counting converter, ADD only the parcels the enriched file lacks (never touching a stamped record); ledger cad_local/deficit_repair.json
python3 platform/etl/taxroll_sweep.py --status; python3 platform/etl/taxroll_sweep.py --report   # what each county did; platform/docs/taxroll-sweep.md, county by county
python3 platform/etl/taxroll_sweep.py --only Brazoria --redo                    # a registry url may be a pCloud public link (u.pcloud.link/publink/show?code=…): the sweep lists the share through pCloud's public-link API and takes the newest file its `pick` pattern names; an entry with `file:` pointing at a file already on disk is read where it lies
python3 platform/etl/taxroll_requests.py; python3 platform/etl/taxroll_requests.py --status   # a PIA request per district whose roll export is not published (records_requests/taxroll/, tracker data/taxroll/roll_requests.csv, dispatch manifest); READY_TO_SEND or NEEDS_MORE_RESEARCH; nothing is sent by this code
python3 platform/delinquency/cli.py update --county Williamson                     # the tax collector's delinquent file: fetch, reconcile, parse, match, QA → cad_local/Williamson.delinquency.json
python3 platform/bulk/delinquency_bulk.py --county Williamson [--dry-run]          # stamp parcel.tax_delinquent / _status / _years / _base_due / _deferred / _suit / _checked from the artifact (last pass in the chain)
python3 platform/delinquency/cli.py status                                         # the seven statewide counts, kept apart; `coverage` writes platform/docs/TEXAS_TAX_DELINQUENCY_COVERAGE.md
python3 platform/delinquency/cli.py sales [--county Dallas] [--dry-run]           # Linebarger's tax-sale list (taxsales.lgbs.com) → cad_local/<County>.delinquency.sales.json; a partial signal, counted apart from the seven, never a checked stamp
python3 platform/delinquency/cli.py sales --provider mvba [--county Hill]           # MVBA's monthly bid sheets and in-trust lists (mvbalaw.com, ten seconds between fetches) → cad_local/<County>.delinquency.mvba.json; a minimum bid is never a balance
python3 platform/delinquency/cli.py sales --provider pbfcm [--county Harris]       # PBFCM's county sale sheets (pbfcm.com/taxsale.html) read under each county's measured account rule; counties without one are fetched and not accepted
python3 platform/delinquency/crosswalk.py --from-taxroll Hill Bandera Midland      # EXACT prop_id → apn crosswalk from the district's own roll export (cad_local/<County>.taxroll.json); never narrows a roll's reach
python3 platform/delinquency/crosswalk.py Denton                                    # account → apn from the county's FULL roll (newest cad_local/raw/tax_delinquency/48121/*/TaxRoll_V1_*.zip holding an MM member; fetch it by hand from apps.dentoncounty.gov/website/taxfiles/ — the larger archive); EXACT per full key, HIGH per completed key; refuses on a wrong held-out answer
python3 platform/etl/site_memo.py --county Llano --from-leads industrial --top 10   # one buy memo per lead, contacts/memos/
python3 platform/etl/calibration_score.py --key contacts/Llano_calibration_key.json --answers answers.csv   # the broker's buckets vs the key
python3 platform/bulk/intake_chain.py --status      # per-pass counts and the failures
python3 platform/bulk/intake_chain.py --counties Wise --passes soil,flood   # one county
python3 platform/bulk/intake_chain.py --compress    # gzip every finished county in place
python3 platform/bulk/explain_parcel.py --county Llano --apn 20838-000-0020-1   # every row, one parcel
```

Every pass answers a county in seconds now (one bulk tree query per layer,
`platform/bulk/polytree.py` and friends), and every pass **streams its county
file** (`cadio.iter_records`, `read_lite`, `stamp`): a pass reads the
centroids and its own fields one record at a time and writes its fields back
through a temp file that replaces the original, so Bexar costs a gigabyte
resident rather than the eight that used to get it killed. The driver still
keeps a memory budget (`intake_chain.MEM_BUDGET_MB`, a third of the plain
megabytes per county), sweeps temp files a killed pass left behind, and logs
disk free and memory available every five minutes with a LOW warning.

County files are **compressed at rest** once their passes are done: the
passes add about 2.5 KB to each of 12 million records, and gzip takes a
county file to a twentieth of its size (Tarrant 3,374 MB → 169 MB). The file
keeps its name; `cadio.load()`, `cadio.read()` and `cadio.iter_records()`
sniff the first two bytes, so open a county file through them, never with a
bare `json.load`.

Product #4 scores those fields as an industrial site — freight, power,
utilities, buildable, momentum, cost — and exports the site card:

```bash
python3 platform/etl/export_industrial_leads.py --county Wise
python3 platform/etl/export_industrial_leads.py --all   # -> app/leads_industrial_*.geojson
```

The card's acquisition figure is the appraisal roll's land value and says so;
its entitled-value figure is an assumption table (`industrialscore.ENTITLED_PER_ACRE`)
and says ASSUMED on every rendering. What is built, running and left:
**docs/data-intake-plan.md**.

Before shipping a change to `app/index.html`, load it for real:

```bash
python3 platform/bulk/smoke_app.py    # headless Chromium: does the map render?
```

Full walkthrough — the screen's comps logic, the three-valued vet, the live
TCAD refinement for Travis, and the license line: **docs/value-leads.md**.

### Verified spec vs. provisional

Counties fall into two tiers, and the map labels which one you're looking at:

| Tier | Basis | Bands |
|---|---|---|
| **verified county spec** | the real ordinance rules, provenance-checked | tight |
| **provisional** | statutory floors only — no spec, or a stub spec | wide |

Only a county whose spec passes `recompute_readiness` scores on the real rules.
A **stub** spec (unverified lot minimums) degrades to the provisional basis for
this triage pass — otherwise `SPEC_INCOMPLETE` would zero out the whole county
while a county with *no* spec still returned results, an inversion that hides
inventory. Degrading keeps every **verified** constraint: a live groundwater
permit moratorium still gates parcels out. `SPEC_INCOMPLETE` is untouched on the
underwriting path — provisional scores are triage, never bid-grade.

Connection defaults match `docker-compose` (localhost / postgres / texas_land_gis);
override with `DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD` env vars.

## The customer portal (app.acreai.com)

The private web app a customer signs into, on the statewide index and the
readiness engine. One process serves the single-page front end, the JSON API
it calls, the report share links and the bearer-key API (search, a site's payload,
readiness on a record the caller holds, the projects, a list into a pipeline, the
pipeline and comparison memos, the re-score and a bulk stage move — 300 requests in five minutes per key).
The routes, their bodies and their answers are in `platform/docs/api.md`.
Alerts can be pushed as well as read: an admin registers webhook endpoints under
Settings and every alert is posted there as signed JSON (`platform/docs/webhooks.md`):

```bash
pip install -r requirements-optional.txt        # duckdb, pyarrow, fastapi, uvicorn (osmium is optional)
python3 platform/bulk/build_index.py --all       # cad_local/index: 12.1M parcels, 248 fields, ~2.0 GB (35 min on two cores)
python3 platform/bulk/build_index.py --stale     # after any pass: the counties whose file is newer than their index entry OR whose schema fingerprint has moved (post_chain runs it)
python3 platform/bulk/build_index.py --status     # rows and bytes, and the counties still on an older schema — a half-rebuilt index reads as the old one, because DuckDB widens on union
python3 platform/bulk/build_tiles.py --tippecanoe ~/tippecanoe/tippecanoe   # every 1+ acre parcel from the index → cad_local/tiles/parcels.pmtiles; the portal serves it at /tiles by byte range (pmtiles.js, BSD-3, vendored beside maplibre-gl.js)
python3 platform/portal/app.py --port 8300       # first run prints the demo workspace's sign-in
python3 platform/portal/app.py --create-workspace "Acme Data Centers" --admin cto@acme.com --admin-name "A. Chen"
```

What is where:

| Page | What it does |
|---|---|
| Home | "What are you trying to find?" — the plain-language criteria, examples, the pipeline and alerts at a glance; the sites assigned to you |
| AI Search | the funnel: 12.1M parcels analysed → meet the hard requirements → qualified → Tier 1, in about a second (`criteria.py`); a checkbox per result to add just the ticked parcels to a project or export them, beside Add Tier 1 to a project |
| AI Search | the funnel, the chips, Tier 1 and the qualified rows, the scenario panel, the map area as a chip, *Shortlist memo* and *Where they are* — the parcels that meet the hard requirements county by county, each county's median acreage and miles to high-voltage transmission, and a chip that re-runs the ask in that county alone |
| Map | the last search's sites by verdict and any project's pipeline, county outlines, popups into the site page, every parcel of an acre or more from the tiles, and *Search this view* — the last ask run again screened to the box on the screen, which the results page shows as a chip you can clear and a saved search keeps and re-runs inside |
| Site Intelligence | a note box on any parcel already in a pipeline (@ a colleague to tell them; the site's followers hear about it); ACRE SCORE, the verdict and reasons, six readiness sections with fact / estimate / confirm tiers, AI analysis, buyer fits, price, the county's gates; Generate Report, Save Site, Compare, Add to Project, Export GIS, Share |
| Projects | the pipelines as one funnel across the live projects (sites by stage, the stale ones, closed and rejected with the win rate, the median days a site spends at each stage, the top rejection reasons, a month of moves); the pipeline board — identified → viewed → contacted → interested → LOI → diligence → rejected / closed — with the reason on the way out, notes, contacts, memos, the project's criteria and activity; *Copy* makes the project again under a new name — the criteria, the target, the consultants and, if wanted, the pipeline at Identified or where each site stands — as a template for the next region; *Import a list* takes a broker's CSV (county, account, note) into the pipeline, each account scored against the project's target and every line answered; *Pipeline memo* writes the whole pipeline on one page for the committee — the table, each live site's verdict, reasons, offer, research and next action, the sites set aside, the deadlines, and how the pipeline has moved (live, stale, closed and rejected, the median days at each stage, the rejection reasons) — with a share link, PDF and markdown; *Re-score now* runs the monitor's pass for the one project on demand; tick several cards on the board and the bar below it moves them together, with the reason on the way out; an archived project sits under *Archived* on the Projects page with its pipeline and memos kept, and *Reopen* brings it back; the Compare page's *Comparison memo* puts the tray's sites in the same form; each site assigned to a person from its card, said on the board |
| Saved Searches | criteria kept with their last counts; Run opens the results with what entered and left Tier 1 since the last run, the new rows marked; Monitor on/off |
| Why not this parcel? | a card on the results page: name a county and an account and the screen answers requirement by requirement — what the ask requires, what this parcel is, and which requirement it fails — with a link to that parcel's own page; a parcel that meets every requirement is told it was ranked below the cut rather than screened out |
| The edge of the ask | *The edge of the ask* on the results page: the parcels that meet every hard requirement but one, grouped by the one they miss — how many sit there, how many are within a quarter of the figure the ask named, the median miss in that requirement's own unit and the nearest few by name, so widening a number is a decision made on figures rather than by running the search again and again; it is asked once, when the card is opened, because it reads every requirement against every parcel rather than screening on them |
| The packet | *Packet* on a project page: the live sites ticked in a drawer, a line for the cover, and one document with one link — a cover, a contents, and each site's full acquisition memo bound behind it, as a PDF or markdown. Twelve sites at most, which is what a person reads in one sitting |
| Counties compared | tick two to four counties in the results page's *Where they are* roll-up and *Compare the ticked counties* puts them side by side on one shareable page — the land by size, what the ask finds in each, the grid, the roll, the rules each has encoded and what Acre knows there, with nothing scored or ranked |
| Where the ask is | *Paint the ask by county* on the Map page shades every Texas county on the parcels that meet the last search's hard requirements — the count, or the rate per 1,000 parcels that county has indexed — in fixed classes so one ask can be compared with another, a county with none in its own neutral class, a legend under the map, the same figures as a table for anyone not reading the colours, and a click on a county to run that ask there alone |
| Find a parcel | a street address ("1100 Congress Ave, Austin, TX") or a pair of coordinates in the search box, or `GET /api/locate?q=`: the nearest parcel centroids of the index with their distances, each a link to its site page; an address is one request to the Census Bureau's geocoder, coordinates none |
| Data / Exports | the exports, the licensed-feed importer, the monitor's health, the API listing — and *What Acre knows about a county*: pick any county the index holds and every read says the share of its parcels it stamped, the terrain resolution the county carries, what a blank means for that read, and whether the county's lot minimums are read from its own order or sit at the 30 TAC 285.4 state floor with the county's document still unread — with *Follow this county* beside the picker — a followed county's own rules being read at last reaches the follower as an alert of their own, whether or not the workspace holds a site there — and *County brief*: the county on one shareable page, its land by size band, the median and largest tract, what the roll says about value, exemptions and tenure, the grid and the queue, the county's own encoded rules, and (when an ask is on the screen) what that ask finds there |
| Sites, Tasks, Digest, Reports, Alerts | every site in the live pipelines (an archived project's are set aside with it and come back when it is reopened), with who is working it and how many days it has sat at its stage (a live site past thirty days is marked stale, on the board too), an Assigned-to-me filter and a Following one (*Follow* on a card's drawer makes the site's stage moves, notes, offers and verified answers alerts of your own), a word that filters the list, a sort, an export of what is shown (CSV, GeoJSON, KML, Excel) and a checkbox per row to hand several sites to one person at once; every deadline across the sites — open, overdue, this week, done, assigned to me — ticked off from the list, or several at once marked done, reopened, handed to a person or given one date; what changed in the last 7, 14 or 30 days (sites that joined, stage moves, offers, documents, answers, deadlines, the sites sitting still, memos, alerts) with a markdown copy for the weekly email; every memo — site, pipeline, comparison and the search's own **shortlist memo** (*Shortlist memo* on the results page: Tier 1 on one page with the funnel and the ask as read) — with its share link, PDF and markdown, a kind filter and Revoke to take a link back; what the monitor found — including a county whose own rules were read at last, which reaches everyone holding a live site there — and what was addressed to you (a site assigned to you, a note that @-named you) — filtered by kind, to unread only, or by a word on the site, the search or the text, fifty at a time, each marked read on its own or all at once (read marks are each person's own; `#/alerts/{kind}[/unread]`) — and the same alerts posted to any webhook an admin registered; a project's own week on its page and under `#/digest/{days}/{project}`; an alert on a site turned into a task from its card (the alert's words as the title, a date a week out, a kind, the person) |
| Data / Exports | index and pass coverage, CSV / GeoJSON / KML / Excel, the monitor's last pass (and whether it is stale), whether the index is warm — a statewide screen costs about two minutes cold on a fresh process and under a second warm, so the portal reads the screen's own columns once on a background thread at start-up; `ACRE_INDEX_WARM=0` turns that off, the API and its reference, and the workspace export — every table the workspace owns as CSV in a zip or one JSON document, for admins |
| Team, Settings | invites and roles (admin, analyst, viewer, external consultant), what each person carries (their sites in the live pipelines, their open deadlines and the overdue ones), workspace defaults, API keys (read-and-write or read-only), password, two-factor sign-in (a TOTP code after the password; an admin can require it of the whole workspace), where you are signed in — every device with its address and last request, one ended or every other one, and an admin signing a colleague out everywhere from Team; a calendar feed of the open deadlines for Outlook, Google Calendar or Apple Calendar (a private link shown once, the workspace's deadlines or your own, replaced or removed at will); the audit log on the Team page — every line the portal wrote, by day, person and word, as CSV for an admin |

The memo (`platform/portal/memo.py`) is generated in under a second from
the site payload: seventeen sections, the tiers kept visible, `/r/<token>`
to share, `/r/<token>.pdf` (headless Chromium) and `/r/<token>.md`.

Monitoring and outcomes run beside the app on the same SQLite file:

```bash
python3 platform/portal/monitor.py --once        # re-run monitored searches, re-score live sites, write alerts
python3 platform/portal/monitor.py --every 6h    # or a cron line:  0 */6 * * *  cd /path/to/Acre-AI && python3 platform/portal/monitor.py --once >> cad_local/monitor.log 2>&1
python3 platform/portal/outcomes.py --status     # recorded outcomes by use and result, and why sites died
python3 platform/portal/outcomes.py --csv outcomes.csv
python3 platform/portal/outcomes.py --fit        # → cad_local/.outcomes_model.json once 200 outcomes exist
python3 platform/portal/test_portal.py           # the portal end to end on a throwaway database
python3 platform/portal/smoke_portal.py          # the portal's pages in headless Chromium, on the same two-parcel index
```

Deploying it on a VM with HTTPS and backups: **docs/deploy.md** and `deploy/`
(Dockerfile, compose, Caddyfile, backup script).

Environment: `ACRE_PORTAL_DB` (default `cad_local/portal.sqlite`),
`ACRE_REPORTS` (default `cad_local/portal_reports`), `ACRE_INDEX` (default
`cad_local/index`), `ACRE_DEMO_PASSWORD` (the demo workspace's password on
first run; generated and printed otherwise), `ACRE_SEARCH_LIMIT` (how many
matched parcels a search reads against the engine; 15,000),
`ACRE_COOKIE_SECURE=1` (the session cookie is `Secure` even when the proxy
does not send `X-Forwarded-Proto`), `ACRE_HOOK_ALLOW_LOCAL=1` (a webhook
endpoint on localhost, over plain http, is accepted — development only), `ACRE_CHROME_SANDBOX=1` (keep Chromium's
sandbox for the memo PDF where the host allows user namespaces). Everything the
portal stores lives under `cad_local/` and is gitignored with the roll.
Owner names, mailing addresses, situs and legal descriptions are not in the
index and are never served. The company plan, products and pricing:
**docs/company-plan.md**; the public page: `platform/site/index.html`.
