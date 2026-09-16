# Data rights — every dataset, its terms, and the words to use

The position to defend: **public-domain data with no recurring vendor licence
fee**, not "no licence". Every layer the passes read is listed with the terms
it actually carries, what attribution it needs, whether a derived score may
leave the building, and what it costs. The parcel roll itself is the one
exception and has its own page (`docs/data-licensing.md`).

## The parcel roll

| Source | Terms | What that means for a derived score | Cost |
|---|---|---|---|
| Appraisal districts' own roll exports (the PACS certified export in its tab and fixed-width forms, TrueProdigy's Orion export and Property Data Export, the BIS web export, the certified appraisal roll CSV (the "Real-Personal - Excel" export sixty-odd districts post on their Data Records pages), HCAD's, DCAD's and TAD's own files, WCAD's and Collin's open-data portals — `data/taxroll/sources.yaml`) | The appraisal roll is a public record the district must make available (Tax Code 25.02, 25.025 for the confidential-address cases); each district publishes the export itself with no licence terms beyond attribution. | The exemption codes, the open-space appraisal and its two values are stamped on the parcel; owner names, mailing addresses, situs and legal descriptions in the exports are read past and never written. Say "the district's own roll". | none |
| TxGIO StratMap parcels (statewide download) | TxGIO states its downloadable data is public domain. The parcel *service* metadata names TxGIO, the counties and their vendors in the copyright field: the county appraisal rolls are the underlying public record, the vendor is the compiler. | A score computed from the attributes is ours to deliver; the raw roll rows are not resold, and the export redaction keeps owner-level values out of anything that leaves. Say "public-domain data with no recurring vendor licence fee" and keep this matrix current. | none |
| Regrid (Burnet, standing permission on file) | Data Store licence: attribution, no resale, no sublicensing, delete on expiry; AI-assisted development permitted, no AI training, no third-party sharing | derived output needs the enterprise rider before a product ships on it | licensed |
| TexasFile (records) | vendor terms, derivative works prohibited under standard terms | same: a derived-output rider first | licensed |

## Public-domain federal and state layers (no recurring fee, attribution as noted)

| Layer | Publisher | Terms | Attribution to carry |
|---|---|---|---|
| FEMA NFHL flood zones, floodway, 0.2% | FEMA | public domain | "FEMA NFHL" and the effective date |
| OpenFEMA NFIP claims, disaster declarations | FEMA | public domain (OpenFEMA terms of use) | "OpenFEMA" |
| SSURGO soils, interpretations, farmland class | USDA NRCS Soil Data Access | public domain | "USDA NRCS SSURGO" |
| NLCD 2021 land cover | USGS / MRLC | public domain | "MRLC NLCD 2021" |
| NAIP aerial imagery (the newest scene at a site's centroid, read as one window from the cloud-optimised GeoTIFF through the Microsoft Planetary Computer's STAC and SAS token) | USDA Farm Service Agency; Microsoft Planetary Computer as the host | public domain (U.S. Government work); the Planetary Computer's terms allow use without a key; the windows are cached per parcel under `cad_local/aerials` and never in git | "USDA NAIP via the Microsoft Planetary Computer" printed on the image and in its caption |
| StratMap land parcels, most recent (one parcel's polygon at a time by identify at the centroid, from TxGIO's feature service) | TxGIO (the appraisal districts' own parcel layers, statewide) | public information under the Texas Public Information Act; the service is open; the record's owner name and addresses are read past and never written — the outline cache keeps the id, the areas, the tax year, the source district and the rings | "TxGIO StratMap" in the outline's facts and on the aerial's caption |
| Overture Maps building footprints (the buildings theme: Microsoft ML Buildings, Google Open Buildings, Esri Community Maps and OpenStreetMap, conflated) | Overture Maps Foundation and its sources | ODbL 1.0 — attribution required, share-alike on a derived database; the per-cell parquet is a derivative database kept with its licence in its meta and not redistributed; the per-parcel counts and areas are facts stated with attribution | "© Overture Maps Foundation, © OpenStreetMap contributors" on the structures row |
| National Hydrography Dataset flowlines, waterbodies | USGS | public domain | "USGS NHD" |
| National Structures Dataset (hospitals, fire, schools, cemeteries) | USGS | public domain | "USGS NSD" |
| 3DEP elevation samples and the 3DEP DEM (image service, 30 m per county) | USGS | public domain | "USGS 3DEP" |
| LANDFIRE LF2024 fuel models (FBFM40, image service, 30 m per county) | USGS / USFS LANDFIRE | public domain | "LANDFIRE" |
| Earthquake catalog | USGS ComCat | public domain | "USGS" |
| National Wetlands Inventory (state geodatabase) | USFWS | public domain; NWI asks that its data be cited and not represented as a jurisdictional determination | "USFWS NWI" and the caveat |
| Critical habitat | USFWS | public domain | "USFWS" |
| PAD-US 4.1 protected areas | USGS | public domain (some contributed polygons carry their contributor's terms; PAD-US is redistributable) | "USGS PAD-US 4.1" |
| National Inventory of Dams | USACE | public domain | "USACE NID" |
| U.S. Wind Turbine Database, Large-Scale Solar PV Database | USGS / LBNL | public domain | "USGS USWTDB / USPVDB" |
| Form 477 fixed broadband deployment (June 2021, fiber by census block); TIGER/Line 2010 blocks | FCC / Census Bureau | public domain | "FCC Form 477, June 2021" |
| Generator Interconnection Status (GIS) report, monthly | ERCOT | public market information; ERCOT's disclaimer applies (a queue is not a commitment) | "ERCOT GIS Report, <month>" |
| EIA-860 annual generator survey (plant coordinates, nameplate, dates) | U.S. Energy Information Administration | public domain | "EIA-860 2024" |
| Transmission Project and Information Tracking (TPIT) report, quarterly | ERCOT | public planning information posted on ercot.com; a project is the TSP's plan, not a commitment, and the layer places it by substation name | "ERCOT TPIT, <date>" |
| Groundwater district rules (production caps, exemptions, export) | each district's adopted rules, `data/water/district_rules.yaml` | public rules; every entry carries its rule number, date and verification status; a cap is the ceiling the rules state, never a permit | the district's rules, by name and date |
| OpenStreetMap drivable roads from a state extract (geo2day.com's texas.pbf; the Overpass mirrors as the fallback), the drive-time graph | OpenStreetMap contributors | ODbL 1.0 — attribution required, share-alike on derived databases; the graph is not redistributed | "© OpenStreetMap contributors" |
| NHS intermodal connectors, rail network, airports | BTS / FRA / FAA | public domain | "BTS NTAD" |
| National Bridge Inventory (posted, closed and low-clearance structures) | Federal Highway Administration | public domain (US DOT); the inventory year is stamped in the layer's meta and the operating rating is the rating engineer's figure, not a warranty | "FHWA National Bridge Inventory, <year>" |
| Highway-Rail Crossing Inventory (Form 71) | Federal Railroad Administration | public domain (US DOT); a crossing record's own last revision can be decades old and the layer carries no warranty that a private crossing is still in use | "FRA Crossing Inventory" |
| ECHO enforcement and compliance history | U.S. Environmental Protection Agency | public domain; a compliance record describes the FACILITY, EPA's coordinate is often its mailing address, and nothing here is a finding about neighbouring land | "EPA ECHO" |
| Emergency Response incident record | Texas Commission on Environmental Quality (data.texas.gov) | public domain; county-grain only — TCEQ publishes no coordinate, and an incident is a report logged rather than a finding | "TCEQ Emergency Response" |
| Digital Obstacle File | Federal Aviation Administration | public domain; a record of a structure at the accuracy code the record carries, not a lease, an easement or a statement about guy wires | "FAA Digital Obstacle File, <currency date>" |
| Wildfire Hazard Potential 2023 | USDA Forest Service, Rocky Mountain Research Station | public domain; a RELATIVE ranking of containment difficulty, not a probability, an insurance rating or a forecast | "USFS Wildfire Hazard Potential 2023" |
| Census PEP, ACS, TIGERweb tracts and districts, LEHD LODES, Building Permits Survey county files | U.S. Census Bureau | public domain; ACS API needs a free key (no fee) | "U.S. Census Bureau" |
| Opportunity Zones | HUD / Treasury | public domain | "HUD" |
| Nonattainment areas (Green Book) | EPA | public domain | "EPA Green Book" |
| HIFLD electric territories, transmission, substations | DHS HIFLD Open (mirrored by NBAM for territories) | HIFLD Open layers are public; the territory layer's licence is the contributor's (open); AEP Texas absent | "HIFLD Open" |
| TxDOT Roadway Inventory, city boundaries, AADT, projects, airports, military | TxDOT Open Data Portal | TxDOT open data, free use with attribution | "TxDOT" |
| Geologic Atlas of Texas | BEG / TxGIO | public domain | "BEG Geologic Atlas of Texas, TxGIO" |
| TWDB aquifers (major and minor, with outcrop/subcrop coding), GCDs, GMAs, PGMAs, BRACS brackish-aquifer extents, wells, reservoirs | TWDB | public domain | "TWDB" |
| TWDB Groundwater Database (observation wells, water levels, water quality, well tests; nightly download) | TWDB | public domain; TWDB disclaims accuracy and says most well locations are unverified — the platform repeats that on every line it writes; owner and driller columns are never read | "TWDB Groundwater Database" |
| TWDB modeled available groundwater and desired future conditions (2021 joint-planning summaries per GMA: MAG by county and aquifer; every adopted DFC statement verbatim with its county or district, aquifer, adoption and revision dates and page, `data/water/dfc_2021.json`) | TWDB | public domain; a planning target for an aquifer across a county or district, presented as such and never as a measurement, an allocation or a permit ceiling; GMA 5 has no districts and so no joint planning | "TWDB, 2021 joint planning (GAM Run 21-0nn MAG)" |
| TCEQ water-rights database (wractive.xlsx, wrinactive.xlsx: every surface-water right's instrument, issue date, authorization lines with diversion, consumptive and storage amounts, uses, priority, basin, watermaster area) | TCEQ | public records; TCEQ asks for attribution; the owner column is read past and never written; a nearby right is presented as its holder's at its own point, never as the parcel's | "TCEQ water-rights database" |
| Water Code §13.254 and §13.2541 text (statute mirror texas.public.law, copy of statutes.capitol.texas.gov accessed 2025-05-26; amended through 2023) and the 2020 decennial county and place counts (Census Bureau TIGERweb Census 2020 layers) behind the CCN-release screen | Texas Legislature / US Census Bureau | public domain; the screen is presented as a screening of the statute's tests, never as an entitlement; verify the statute at statutes.capitol.texas.gov before reliance | "Texas Water Code; US Census Bureau 2020" |
| USGS NWIS stream gauges (active Texas stations; annual mean discharge by water year from the statistics service) | USGS | public domain; presented as the river's measured flow at the gauge, never as water available to a parcel | "USGS National Water Information System" |
| TWDB Water Data for Texas reservoir conditions (monitored reservoirs: conservation storage, capacity, percent full, purpose tags, the supplied city TWDB names) | TWDB | public domain; presented as the reservoir's condition on the reported day, never as water available to a parcel | "TWDB Water Data for Texas" |
| US Drought Monitor county statistics (NDMC / USDA / NOAA; weekly shares of each county's area by drought category) | National Drought Mitigation Center | public; NDMC asks that the Drought Monitor be credited; presented as a county-scale weekly map, never as a measurement at a parcel | "U.S. Drought Monitor" |
| TCEQ Integrated Report impaired segments (303(d) stream segments and reservoirs with the uses they fail, from TCEQ's Segments map services) | TCEQ | public records; TCEQ asks for attribution; presented as nearness to a listed segment, never as a finding about a parcel | "TCEQ Texas Integrated Report" |
| TWDB precipitation normals (NRCS/PRISM 1981–2010 annual normals in one-inch bands) and regional water planning areas (TWDB RWPA shapefile) | TWDB | public domain; a normal is presented as a 30-year band average, never as a measurement at a parcel | "TWDB; NRCS/PRISM 1981–2010 normals" |
| USGS NWIS registered springs (site type SP: site number, name, coordinates, local aquifer code) | USGS | public domain; presented as a registered point at its recorded coordinates, never as a flowing spring or as water under a parcel | "USGS National Water Information System" |
| NOAA Atlas 14 Volume 11 precipitation-frequency grids (Texas, 2018; 24-hour depths for the 2/10/25/100/500-year return periods, 30 arc-seconds) | NOAA/NWS Office of Water Prediction, HDSC | public domain; NOAA asks for acknowledgement; carried as hundredths of an inch per grid cell and presented as an estimate for the cell, never as a drainage design or a flood finding | "NOAA Atlas 14 Volume 11, Hydrometeorological Design Studies Center" |
| NOAA National Water Prediction Service gauge records (Texas NWS gauges: USGS site number, flood categories in feet, historic crests, service status) | NOAA/NWS Office of Water Prediction | public domain; presented beside the same USGS gauge only, as the forecast office's impact stages and one day's crest at that gauge, never as a finding about a parcel | "NOAA National Water Prediction Service" |
| RRC public GIS viewer injection/disposal and commercial disposal well points (API number and mapped location) | Railroad Commission of Texas | public record; presented as a mapped permitted-well point by API number and distance, never as status, interval, volume or a finding about a parcel | "Railroad Commission of Texas, Public GIS Viewer" |
| TCEQ Source Water Assessment and Protection (SWAP) public water system source points: wells (system, aquifer code, depth, drill date, status) and surface intakes | Texas Commission on Environmental Quality | public record; presented as where a system draws water, never as a yield, spare capacity or water under a parcel | "TCEQ, Public Water System source layer (SWAP)" |
| TCEQ SWAP capture zones (2-year and 5-year time of travel to a public supply well, half-mile fixed radius; `data/overlays/capture_zones.geojson`) | Texas Commission on Environmental Quality | public record; presented as TCEQ's protection-planning delineation around a system's well, never as a restriction on a parcel, a finding about its water, or service; boundaries simplified to about 50 m | "TCEQ, Source Water Assessment viewer (capture zones)" |
| TCEQ TPDES wastewater outfall points (permit, outfall and NPDES numbers, permittee, status, discharge type, receiving segment) | Texas Commission on Environmental Quality | public record; presented as a permitted discharge point by distance, never as a permitted flow, a reported discharge, plant capacity or a sewer connection | "TCEQ, Outfalls Viewer" |
| Texas Groundwater Protection Committee groundwater contamination cases as TCEQ maps them (agency, site, file, contamination described, status, date; active as of 2023 and inactive) | TCEQ for the Texas Groundwater Protection Committee | public record; presented as an agency file about a site on a date by distance, never as a measurement under a parcel; the operator field is not carried | "Texas Groundwater Protection Committee, Joint Groundwater Monitoring and Contamination Report, via TCEQ" |
| TWDB major groundwater availability model (GAM) boundaries (model name, code, report and download pages) | Texas Water Development Board | public record; presented as which regional model exists here, never as a parcel-scale number | "Texas Water Development Board, Groundwater Availability Models" |
| TWDB lake evaporation and precipitation by one-degree quadrangle (Water Data for Texas application routes; gross, precipitation, net; 1954–latest) | Texas Water Development Board | public data; presented as a quad average for open water surfaces, never as a measurement at a parcel | "Texas Water Development Board, Water Data for Texas" |
| TWDB Water Service Boundary Viewer public water system service areas (provisional polygons submitted by the systems: PWS id, name, active flag, source, dates) with SDWIS WATER_SYSTEM inventory facts per PWS id (type, activity, source, population, connections; contact columns never read) | Texas Water Development Board; EPA SDWIS | public data; presented as where a utility reports serving on the date it drew the boundary, never as a will-serve, a capacity figure or a tap | "Texas Water Development Board, Water Service Boundary Viewer; EPA SDWIS" |
| TWDB 2022 State Water Plan statewide tables (water user group demands, existing supply, identified needs and population by decade, with county and region; from the plan viewer's CSV downloads) | Texas Water Development Board | public data; presented as planning projections summed by county, never as a permit, a supply available to a parcel or a finding about it | "Texas Water Development Board, 2022 State Water Plan" |
| TWDB Regional Water Planning Database data summary workbooks (2027 v1, 2022 v4): water user group population, demand, supply, need, strategies, projects, sponsors, capital costs, sources by county | Texas Water Development Board | public record; presented as the plan's planning figures and estimates summed by county, never as a permit, a supply available to a parcel or a commitment | "Texas Water Development Board, Regional Water Planning Database, <cycle> State Water Plan Data Summary Workbook" |
| TCEQ Water Rights Viewer watermaster areas (4) and final-determination watersheds (56) | Texas Commission on Environmental Quality | public data; presented as how diversions are administered where the centroid lies, never as a right, permit or water attached to a parcel | "Texas Commission on Environmental Quality, Water Rights Viewer" |
| USGS Watershed Boundary Dataset 8-digit subbasins (TWDB's copy) | USGS / TWDB | public domain; presented as the drainage unit a point lies in, never a permit boundary | "USGS WBD via TWDB" |
| TCEQ registries, water rights, Edwards zones, CCNs (via PUC) | TCEQ / PUC | public records; TCEQ asks for attribution | "TCEQ" / "PUC of Texas" |
| Railroad Commission pipelines, wells | RRC | public records; the public viewer's terms allow use with attribution | "RRC" |
| Comptroller property tax rates | Texas Comptroller | public record | "Texas Comptroller" |
| TEA accountability ratings | TEA (data.texas.gov) | public record, ODbL-like open data terms on the portal | "TEA" |
| GLO energy leases | GLO | public record | "Texas GLO" |
| County subdivision regulations, GCD rules (archived PDFs) | counties, districts | public documents; archived copies kept under `sources/` with retrieval dates | cite the order and its date |

## Public notices published by a private party (read, attributed, never re-hosted)

| Layer | Publisher | Terms | Attribution to carry |
|---|---|---|---|
| Tax-sale list: properties scheduled for tax sale or resale, struck off and held for resale, or listed for a future sale, with the collector's account number, the cause number and a point (`platform/delinquency/salelist.py`) | Linebarger Goggan Blair & Sampson, LLP at taxsales.lgbs.com, for the taxing units it represents | The site's Terms of Use (rev. 2018-12-19): "strictly for informational purposes only"; "properties may be removed from the list at any time, for any reason"; "street addresses and geocoding information, in particular, are not reliable and are subject to change". No reuse or redistribution clause is published. ACRE reads the list through its public API under a per-host throttle, keeps the pages as dated snapshots under the licensed tree, carries only the listing's stage and standing to a parcel, uses the point only to *check* a match (never to place one), and never re-hosts the list, its addresses or its bid figures | "Linebarger Goggan Blair & Sampson tax-sale list (taxsales.lgbs.com), read <date>" on every parcel it reaches; the stage in the list's own words |
| Monthly tax-sale bid sheets and in-trust property lists: one PDF per county sold in person each month and per county holding struck-off land, each tract with the suit number, the collector's account number(s), the judgment year and a minimum bid (`platform/delinquency/mvba.py`) | McCreary, Veselka, Bragg & Allen, P.C. at mvbalaw.com/tax-sales/, for the taxing units it represents | Site footer: "Copyright by McCreary, Veselka, Bragg & Allen, P.C. Attorneys at Law. All Rights Reserved."; robots.txt allows the pages and states `Crawl-delay: 10`, which the fetcher honours. The sheets are public notices of court-ordered sales (Tax Code 34.01) read for the facts they state. ACRE keeps each PDF as a dated snapshot under the licensed tree, carries only the tract's stage and standing to a parcel, never writes the defendant, legal description, address or minimum bid anywhere else, and never re-hosts a sheet | "McCreary, Veselka, Bragg & Allen, P.C. tax-sale list (mvbalaw.com), read <date>" on every parcel it reaches; the stage in the sheet's own words |

## Open data with share-alike terms

| Layer | Publisher | Terms | Obligation |
|---|---|---|---|
| Freeway exit nodes | OpenStreetMap | ODbL 1.0 | "© OpenStreetMap contributors" on every rendering (the highway row carries it); the extracted node file is a derivative database and is kept with its attribution and licence in its meta |

## Sources that are not on the shelf (and why)

| Wanted | Source | Status |
|---|---|---|
| Closed sale prices, asking prices | MLS, CoStar, LandWatch and peers | Texas is a non-disclosure state: no public record of sale prices. A licensed feed is the only route; the price card defines the interface and says "assessed comps, not sales" until one exists |
| Regional rural land price series | Texas A&M Real Estate Research Center | published, but the site refuses this environment; usable by a person as a benchmark |
| Wildfire risk | USFS Wildfire Risk to Communities | services refuse this environment |
| Broadband / fiber | FCC BDC | requires a login; not bulk-downloadable without one |
| ERCOT interconnection queue | ERCOT | endpoint unreachable from here |
| Sewer plant capacity | TCEQ wastewater permits | the outfall layer carries the permit number, not the design flow; the flow is in the permit documents |

## How to say it

- "Built on public-domain federal and state data with no recurring vendor licence fee; the parcel roll is TxGIO's public-domain StratMap release, whose service metadata credits the counties and their compilers."
- Never "no licence": every layer above has terms, and the ones with obligations (OSM, USFWS's caveat, TxDOT's attribution) are met in the sentences the product renders.
- Keep this matrix beside `source-catalog.md`; a new pass adds a row here before it ships.
