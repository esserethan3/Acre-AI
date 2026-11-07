# Texas data source catalog

Where Acre-AI's data comes from, and how reachable each source actually is.
This is the reference for planning connectors. It corrects some specifics that
were invented during AI-assisted planning — treat anything flagged
"⚠️ verify" as unconfirmed until someone opens the real site.

## Reachability tiers

### ✅ Free public APIs — do these first
- **FEMA NFHL** — flood zones. REST, no key. *(connector built — `landingest.FemaNfhlConnector`)*
- **Census** — tract + ACS demographics. Geocoder is keyless; the **ACS API now
  requires a free key** (verified 2026-08-07). *(connector built — `landingest.CensusAcsConnector`)*
- **TNRIS / TxGIO** — statewide parcels, aerial imagery. REST + bulk FTP.
- **TxDOT Open Data** — infrastructure/road projects. ArcGIS REST. The Roadway Inventory layer feeds `highway_bulk` (the state system) and `roads_bulk` (every public road, statewide).
- **USGS National Hydrography Dataset** — flowlines and waterbodies at 1:24,000 from The National Map (hydro.nationalmap.gov), ArcGIS REST, public domain; `streams_bulk` measures the nearest reach, the nearest perennial water and the pond or lake within 2 km per parcel.
- **USFWS National Wetlands Inventory** — the Texas state geodatabase (documentst.ecosphere.fws.gov, 2.2 GB, 2,233,914 polygons, public domain), fetched by `build_wetlands`; `wetlands_bulk` reads it per county with pyogrio. An inventory from imagery, not a jurisdictional determination.
- **MRLC National Land Cover Database (NLCD 2021)** — 30 m land-cover raster served by MRLC's geoserver WCS (www.mrlc.gov/geoserver), public domain; `landcover_bulk` pulls each county's box and reads a parcel-sized window per centroid.
- **USGS National Structures Dataset** — hospitals, fire/EMS stations, schools and cemeteries as points from The National Map's structures service (carto.nationalmap.gov), public domain; `build_structures` pulls Texas, `services_bulk` stamps the nearest per parcel. A compiled list, not a verification.
- **USACE National Inventory of Dams** — the national CSV (nid.sec.usace.army.mil/api/nation/csv), public domain; `build_dams` keeps Texas's 7,421 dams as points with hazard class, height, storage and condition; `services_bulk` stamps a dam within 2 km. A point, not an inundation map.
- **U.S. Wind Turbine Database** (USGS/LBNL/AWEA, eersc.usgs.gov/api/uswtdb) — every Texas turbine with its project, year, MW and hub height, public domain; `build_wind` pulls it, `services_bulk` stamps the nearest within 5 km and the count.
- **U.S. Large-Scale Solar Photovoltaic Database** (USGS/LBNL, eersc.usgs.gov/api/uspvdb) — Texas's utility-scale solar projects with year, MW and footprint, public domain; `build_solar`, stamped by `services_bulk` within 10 km.
- **FEMA OpenFEMA NFIP claims** (NfipClaims v3 since 2026-11-07; the v2 FimaNfipClaims endpoint answers 404) — every Texas flood-insurance claim with its census block group, year and payment, public domain; `build_nfip` aggregates per tract code as FEMA files it, 2010 or 2020, and keeps the 2010-only tracts covering each 2020 tract (Census Bureau relationship file); the flood zones row reads the parcel's tract and, apart, those 2010 tracts. A tract count, never the parcel's.
- **FEMA OpenFEMA NFIP policies** (NfipPolicies v3, added 2026-11-07) — every Texas policy in force on the day OpenFEMA last refreshed the file, with its census block group, rated zone and insured units, public domain; `build_nfip_policies` counts per 2020 tract the policies, the units and those rated in an A or V zone; the flood zones row gives the parcel's tract after its claims. The tract's insured buildings, never the parcel's insurance.
- **BTS NHS intermodal connectors** (National Transportation Atlas Database, 2024) — Texas's truck/rail, port/rail and port terminals with an NHS connector, public domain; `build_freight`, stamped by `services_bulk` within 100 miles; the rail row and the freight sub-score read them.
- **FEMA OpenFEMA disaster declarations** (DisasterDeclarationsSummaries v2) — federal declarations per Texas county since 2015 by incident type, public domain; `build_disasters`, read by the flood zones row per county.
- **FHWA National Bridge Inventory** (2025 Texas delimited file, www.fhwa.dot.gov/bridge/nbi) — the 3,594 Texas structures that constrain a truck: 2,332 posted for load, closed or otherwise restricted, and 1,262 more with a coded vertical clearance under 30 m, public domain; `build_bridges`, stamped by `services_bulk` within five miles. The other 53,000 Texas bridges are deliberately absent — "a bridge exists here" is not a fact a buyer can use. A point, not a route: a posted bridge near a tract is not proof its trucks must cross one, which is why `parcel.bridge_on_road` (the structure carries a road named as this parcel's own nearest mapped road is named) is reported separately from mere distance.

- **USFS Wildfire Hazard Potential 2023** (RDS-2015-0047-4, classified band) — the Forest Service's index of the relative potential for a fire that would be difficult to contain, public domain; `build_wildfire` clips the Texas window out of the 368 MB national archive and keeps it in the source's own CONUS Albers at 270 m (4 MB), and `wildfire_bulk` samples it locally with no network at all. 8.8% of Texas pixels are High or Very High. It RANKS places against each other and is not a probability, an insurance rating or a forecast — the row says so. Classes come from the raster's own attribute table; 6 (Non-burnable) and 7 (Water) are the ABSENCE of a hazard class and are deliberately off the 1-5 scale, so no numeric screen can rank a lake above a Very High hillside. It sits beside the LANDFIRE fuels pass rather than replacing it: the fuel model says what would burn, WHP whether a fire would be hard to fight.

- **TxDOT annual AADT stations** — 41,922 active stations with the latest count and its counts five, ten and nineteen years earlier (2006 is the oldest the service carries), TxDOT open data; `build_traffic`, stamped by `traffic_bulk`. **There is no projected AADT here or anywhere TxDOT publishes openly** — the service has twenty years of history and not one forward-looking field — so the pass reports the MEASURED change over each span and refuses to fit a rate. One Limestone station falls 15% over nineteen years and rises 22% over ten; a single fitted projection through that series would be wrong in one direction or the other while carrying TxDOT's name.

- **FAA Digital Obstacle File** (aeronav.faa.gov/Obst_Data, daily) — the 12,003 Texas structures standing 200 ft or more above ground, public domain; `build_obstacles`, stamped by `services_bulk` within five miles. The 200 ft cut is 14 CFR 77.9(a)'s own notice threshold rather than a round number; wind turbines and transmission towers (36,860 of the state's 68,477 obstacles) are excluded because ACRE stamps both from USWTDB and HIFLD with megawatts and kV attached. What is left is 10,165 communication and broadcast towers, 717 tall buildings, 519 stacks and 245 meteorological towers. Its extreme heights are REAL — tethered aerostats at El Sauz and Marfa, 2,000 ft broadcast masts — and are deliberately not capped.

- **14 CFR 77.9** (derived, not downloaded) — the height above ground at which FAA notice becomes required, computed in `sitelines.faa_notice_height_ft` from `parcel.airport_m`, which `facilities_bulk` already stamps. 200 ft anywhere; nearer an airport, a 100:1 slope out to 20,000 ft. The airports layer carries no runway length, so the stricter 100:1 limb is assumed everywhere in range and the distance is to the airport POINT rather than the near end of its nearest runway — both said in the sentence. A screening figure, never a determination.

- **TCEQ Emergency Response** (data.texas.gov resource xagr-a3x2) — 46,378 incidents 2001-present, aggregated to a per-county call-out rate by `build_spills` and printed in the county brief, public domain. A COUNTY RATE and never a distance: TCEQ publishes these with a county, a ZIP and no coordinate, and a ZIP centroid would place every release in a ZIP at one invented point. An incident is a report the agency logged, not a finding of contamination.

- **EPA ECHO** (ECHO_EXPORTER.csv, echo.epa.gov/tools/data-downloads) — the 7,164 Texas facilities carrying a formal enforcement action, a penalty, or four or more quarters out of compliance, $598M in penalties between them, public domain; `build_enforcement`, stamped by `environment_bulk` within five kilometres. Distinct from the TCEQ registry layer by design: that one says a site is on a list, this one says an agency ACTED. Taken from the bulk exporter rather than the REST search because ECHO's search silently ignores `p_fea`, `p_qiv` and `p_pen` — each returns the same 345,594 unfiltered Texas rows. EPA's `FAC_SNC_FLG` is deliberately not carried: it reads 'N' on all 170,713 Texas rows.

- **FRA Crossing Inventory** (Form 71, datahub.transportation.gov) — the 13,986 Texas highway-rail crossings that are open AND at grade, public domain; `build_crossings`, stamped by `services_bulk` within three miles. Of them 7,554 are passive (crossbucks or nothing — the ones a development can be asked to signal) and 4,751 are private, which is a crossing by agreement with the railroad rather than a public right. Closed records (11,399) and grade-separated ones (2,151) are excluded. The position and type codes were derived by joining the coded feed to FRA's decoded feed over all 27,591 Texas records: type is 2=Private and 3=Public with no code 1, so guessing would have mislabelled every public crossing in the state.

- **USGS earthquake catalog** (ComCat, earthquake.usgs.gov/fdsnws) — M2.5+ events since 2015 in the Texas box, public domain; `build_quakes`, counted within 25 km by `services_bulk`. Induced seismicity, not a fault map.
- **OpenStreetMap** — highway=motorway_junction nodes (freeway exits) via Overpass, © OpenStreetMap contributors, ODbL 1.0; `build_interchanges` keeps Texas's 11,153 as points, `highway_bulk` stamps the nearest per parcel. Every sentence rendered from it carries the attribution.
- **Texas GLO (Energy Resources)** — oil & gas + mineral leases. ArcGIS REST,
  **no key**. *(per-parcel connector: `landingest.GloMineralConnector`; bulk layer
  downloads: `platform/bulk/glo_energy_bulk.py`)* See below.
- **TWDB** — water / aquifer boundaries. WFS / REST.

## Texas GLO Energy Resources — verified reference

Service (JSON endpoints work even though the browsable directory returns 403):
`https://gisweb.glo.texas.gov/arcgis/rest/services/Rebuild/EnergyResources/MapServer`

Authoritative layer map (read from the live service 2026-07-24). ★ = relevant to
oil & gas leases + mineral rights:

| id | layer | | id | layer |
|----|-------|-|----|-------|
| 0 | GLO Well Inventory | | 10 | Lease Sale Nominated Tracts |
| **1** | **Oil & Gas** ★ | | **11** | **Historical Oil & Gas Leases** ★ |
| 3 | Pooling Agreements | | **19** | **Patent Mineral Lands** ★ |
| **6** | **Hard Mineral Leases** ★ | | 20 | Renewable Energy Lease |
| 7 | Communitized Leases | | 22 | Historical Hard Mineral Leases |
| 8 / 9 | ODA / PSA | | 23 | Groundwater Lease |

Gotchas (so nobody rediscovers them):
- Page-size cap is **2000** rows — page with `resultOffset` or you silently get
  only the first 2000 features. (The "1000 cap" seen earlier was a script's own
  `resultRecordCount` setting, not the service limit.)
- The county field is literally `COUNTY` (string); filter with
  `UPPER(COUNTY) IN ('BURNET','LLANO')`.
- **Older AI-written scripts mislabeled the layers** (e.g. called layer 0 "Oil &
  Gas Leases" when 0 is the Well Inventory and 1 is Oil & Gas). Any GeoJSON files
  produced by those scripts may not match their filenames — re-pull with the
  connector, which has the correct map.

### 💲 Paid aggregators — deferred (zero-cost path chosen)
- **ATTOM** — national property/valuation/foreclosure. Per-call.
- **TaxNetUSA** — TX appraisal + tax delinquency. Subscription.
- **TexasFile** — deed/court document images. Subscription.

### 🔴 County-level (appraisal / clerk / court) — no clean API
This is the genuinely hard part, and where AI planning was least reliable.

## County data: how to actually approach it

The planning session produced scrapers for ~25 Hill Country counties, but the
URLs and endpoints were **fabricated**. Concrete examples not to trust:

- Hays County CAD given as `haystackcad.org` — not a real domain.
- "Bulk export" links like `https://blancocad.org/export/property_data.csv` —
  these endpoints were invented; most CADs don't publish open CSV dumps.
- Uniform `.../search.html` + `.../property_detail.html` structures across every
  county — real CAD sites are heterogeneous (many run vendor portals like
  True Automation / Trueprodigy, Tyler, etc.).

**A sound approach instead:**

1. **Start with one real county** end-to-end before fanning out. Travis is a
   good first pick (largest, best-documented data).
2. **Look for official bulk data first.** Many Texas CADs publish annual
   certified appraisal exports (often on request or via a data-request page).
   Bulk files beat scraping on every axis — legality, stability, completeness.
3. **Check TNRIS** — it aggregates a statewide parcel layer that may cover a
   county without touching the CAD site at all.
4. **Only scrape as a last resort,** and when you do: confirm the real URL,
   read the site's terms of use, identify yourself in the user-agent, rate-limit
   politely, and do **not** build in CAPTCHA circumvention. If a site uses
   CAPTCHA, that's a signal to seek official data access, not to defeat it.

## Rough county tiers (Hill Country focus)

These county *names* are correct; the *websites* still need verifying per county.

- **Major:** Travis, Bexar, Comal, Hays, Williamson
- **Medium:** Blanco, Burnet, Caldwell, Gillespie, Guadalupe, Kendall, Kerr
- **Rural:** Bandera, Edwards, Frio, Kimble, Kinney, Llano, Mason, Medina,
  Menard, Real, Schleicher, Sutton, Uvalde, Val Verde

## How this feeds the rest of the project

> **Updated after the engine/platform merge.** Per-parcel connectors now live in
> the engine (`landingest.py` at the repo root), each carrying provenance and a
> confidence score. The old `data/sql` + `data/etl` path was superseded and
> removed — see `docs/MERGE-PLAN.md`.

Current pipeline:

    txgio_pull.py → cad_local/*.json → platform/etl/load_cad_local.py → parcels
                          ↑                                              (parcels.site: the
        platform/bulk/intake_chain.py                                     twelve passes' fields
        stamps parcel.* site fields                                       as one JSONB document)
                                     → platform/etl/score_to_db.py   → parcel_scores
                                     → platform/etl/export_scored.py → the map

County-scale precompute (whole-layer downloads, tract joins) lives in
`platform/bulk/`, because the bulk scoring pass cannot make a network call per
parcel. See `platform/RUN.md` for the runnable steps.
