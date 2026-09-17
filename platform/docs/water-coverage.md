# Water data coverage — inventory and acquisition queue (2026-09-17)

Two ledgers, kept apart on purpose. **Dataset coverage** (this page) says
which water datasets ACRE holds, at what resolution, how many records, how
old, and how a parcel reaches them. **County research status** (the
delinquency registry, the county-rules ledger, the district call sheet)
says what has been read about a county; a county can be fully researched
and still have thin water data, or the reverse. A dataset TWDB copies from
TCEQ (or TCEQ from EPA) is counted once, under the agency whose copy is
read; the other agency's copy is named as the same thing, not a second
source.

Status words: **integrated** — a committed store or overlay a site line,
pass or export reads; **acquired** — on disk and verified but not yet on a
line; **partial** — integrated for part of the state or part of the
fields; **stale** — a vintage the source has since superseded (or a source
that updates and has not been re-read); **researched** — the source and
route are known, nothing acquired; **blocked** — a source this environment
cannot reach or operate; **request-only** — held by an office and not
published; **not applicable** — the source cannot exist for that area.

Resolution words: *statewide store* — one file the lookup reads for any
county (`data/water/*.json`, `data/overlays/*.geojson`); *parcel pass* — a
field stamped on each parcel by an intake pass, so coverage is the set of
counties the pass has run on; *county table* — one row per county.

## 1. Inventory

The per-county view — which of these stores hold records in each of the
254 counties, and which counties have the fewest — is generated into
`platform/docs/water-county-coverage.md` by `build_water_county_coverage.py`
(counts, not findings: a zero is an absence of records).

### Groundwater — observations, wells, aquifers

| Dataset | Source (copy read) | Resolution | Records | Vintage · retrieved | Status | Reaches a parcel through |
|---|---|---|---|---|---|---|
| Groundwater Database (GWDB): wells, water levels, quality, pump tests | TWDB full download (nightly) | statewide store `data/gwdb/*.parquet` + parcel pass `gwdb_bulk` | wells 143,246; levels 2,244,098 (1895–2026); quality 2,908,930 rows, 688 parameters (1896–2026); tests 7,860 | nightly · 2026-09-15 | integrated; parcel pass **partial** (105 of 254 counties stamped by the rollout at the time of writing; the rollout takes counties as the intake chain releases them) | `groundwater_evidence` line, `parcel.gw_*` fields, index |
| GWDB well construction (casing strings by type, gravel pack, bore depth) | TWDB full download (same zip) | `data/water/gwdb_construction.json` | 45,365 wells with a construction record: 37,531 with a screened, perforated or open-hole interval, 1,840 with a gravel pack; 18,043 casing rows without depths dropped | nightly · zip of 2026-09-15 | integrated (read at render time; keyed by state well number; no owner or driller fields) | `groundwater_evidence` line (construction clause after each cited well) |
| GWDB drillers' lithology logs | TWDB full download (same zip) | `data/water/gwdb_lithology.json` | 7,159 wells, 95,964 intervals (151 rows without depths dropped) | nightly · zip of 2026-09-15 | integrated (read at render time; the measured well's log, six intervals shown, the rest counted) | `groundwater_evidence` line (log clause) |
| USGS-measured groundwater levels (USGS-agency sites, parameter 72019) | USGS Water Data OGC API, county by county | `data/water/usgs_gwlevels.json` (per-county summaries under `data/water/raw/usgs_gw/`, not committed) | 7,647 sites with readings in 144 counties, 199,525 readings (TWDB-submitted TX001 rows skipped, they are the GWDB's); 6,839 sites cross-referenced to GWDB wells | readings through 2026-09-10 · read 2026-09-16 | integrated (nearest site within 2 mi at render time; same-hole cross-reference so the two stores are never two witnesses) | `usgs_groundwater` line |
| Water Quality Portal station summaries (results on record by station, characteristic type and year; last submission) | waterqualitydata.us `summary/monitoringLocation`, per county | `data/water/wqp_stations.json` (per-county summaries under `data/water/raw/wqp/`, not committed) | 22,256 stations in 253 counties, 16,743,948 results on record (TCEQ SWQM, USGS and others) | submissions through 2026-09-09 · read 2026-09-16 | integrated (nearest station with results within 3 mi as a clause on the monitoring line; results themselves stay at the portal by station id) | `water_quality_monitoring` line (portal clause) |
| Water Quality Portal results for six screened characteristics | waterqualitydata.us `Result` search (narrowResult), statewide per characteristic | `data/water/wqp_results.json` (archives streamed, summarised and deleted; manifest under `data/water/raw/wqp_results/`) | 18,925 stations, 2,585,799 results kept — Total dissolved solids 408,072 at 13,107; Chloride 404,891 at 15,526; Sulfate 365,988 at 14,526; Nitrate 95,322 at 6,849; Specific conductance 1,279,213 at 16,305; Arsenic 32,313 at 3,862 | read 2026-09-16 | integrated (what the nearest station's samples found, on the monitoring line after its sampling record) | `water_quality_monitoring` line (results clause) |
| USGS day-of-year discharge statistics (stream gauges and springs) | USGS statistics service, `statReportType=daily`, parameter 00060, ten sites per request | `data/water/flow_stats.json` (per-batch rdb under `data/water/raw/flow_stats/`, not committed) | 564 sites of 719 targets (549 stream, 15 spring; most spring sites hold water level or quality rather than discharge) | periods of record through 2026 · read 2026-09-16 | integrated (low-flow clause on the gauge line; discharge record on the springs line) | `gauge`, `springs` lines |
| Driller reports (SDR) well points | TDLR via TWDB WellReports service | statewide store `data/wells/wells.json` + parcel pass `twdb_wells_bulk` | 804,780 wells (680,660 dated, 124,120 undated) | 2026-09-09 | integrated; pass on leads and priority counties (partial) | `groundwater` line, well status row |
| Plugging reports | TWDB PluggingReports service | parcel pass | see `twdb_wells_bulk` | 2026-09 | partial (with the well pass) | well status row |
| Major aquifers (outcrop/subcrop) | TWDB shapefile | overlay `aquifers` | 134 polygons | undated file · 2026-08-26 | integrated | `parcel.major_aquifer`, `parcel.aquifer_zone` |
| Minor aquifers | TWDB shapefile Minor_Aquifers_100417 | overlay `minor_aquifers` | 453 polygons | 2017-10 · 2026-09-15 | integrated | `parcel.minor_aquifer`, zone |
| Brackish aquifer extents (BRACS polygons) | TWDB BRACS | overlay `brackish_aquifers` | 174 polygons | 2024-08 · 2026-09-15 | integrated | `parcel.brackish_aquifer` |
| BRACS well inventory points (well id, depths, type, water-source code; no TDS in the layer) | TWDB BrackishGroundwater FeatureServer | — | 89,051 wells (service count) | live | researched (fields verified 2026-09-16: an inventory of logged wells, not salinity; the BRACS database downloads carry the TDS) | — |
| BRACS salinity records (samples beyond the GWDB, salinity zones by depth, Gulf Coast zone determinations, log-interpreted TDS) | TWDB BRACS public Access database | `data/water/bracs.json` (raw zip and extracted tables under `data/water/raw/bracs/`, not committed) | 8,269 wells in 182 counties: 2,554 sampled (3,610 samples), 3,037 with zones by depth, 2,893 Gulf Coast determinations, 77 log-interpreted | release 2025-01-27 · read 2026-09-16 | integrated (read in memory with the vendored pure-Python access_parser; no owner fields) | `brackish_evidence` line |
| Water districts TCEQ regulates (MUDs, WCIDs, FWSDs, SUDs, irrigation, navigation, drainage and levee districts, river and regional water authorities) | TCEQ Public/WaterDistricts MapServer (the Water Districts Viewer's own service) | `data/water/water_districts.json` | 2,764 districts from 2,809 features (the layer repeats some and splits others); 2 carry no district id and are listed apart; 179 of 254 counties have at least one, 162 have an active one | TCEQ service as read 2026-09-17 | acquired as a registry — **attributes only, no boundaries**, so it answers which districts exist and where TCEQ records them, not whether a parcel falls inside one | not yet parcel-facing; county tallies in `water-county-coverage.md` |
| Groundwater Management Areas | TWDB TWDB_GMAs_05212021 | overlay `gma` | 16 | 2021-05 · 2026-09-15 | integrated | `parcel.gma` (gwcontext pass, partial) |
| Groundwater conservation districts | TWDB GCD_Shapefiles | overlay `gcd` | 101 | 2019-12 (TWDB's current file, Last-Modified 2019-12-09; TCEQ's GCD layer also holds 101) · 2026-08-26 | integrated, current at the source | `parcel.gcd` |
| Priority groundwater management areas | TCEQ via TWDB | overlay `pgma` | 7 | 2009 | integrated | `parcel.pgma` |
| Edwards Aquifer zones | TCEQ EdwardsViewer | overlay `edwards_zones` | 24 | live · 2026-08-26 | integrated | `parcel.edwards_zone` |
| District rules documents, located and read | each district's own website | `data/water/district_rule_docs.json`, `data/water/district_rule_passages.json` | 86 authorities swept: 69 answering, 58 with a document that calls itself rules, 17 not answering. **Guadalupe County was recovered by fixing a real gap**: it links its adopted 71-page rulebook as a plain anchor to a Google Drive viewer, which carries no file extension, and the link branch of the crawler admitted documents by extension only — so the district read as publishing nothing. Drive links are now resolved on links as well as embeds. Its 'Proposed Rule Change' is held beside the adopted rules and never read as adopted. (Real-Edwards moved from answering to a redirect in the same sweep, unrelated to that fix — which is why 'not answering' rose by one) (7 list no website, 9 refused by the server). 55 of those documents read to text, 52 carrying a passage about production. The two that had no text layer (Red River, 66 pages; Red Sands, 62 pages) have since been read by OCR (tesseract at 300 dpi) and encoded, with every figure checked against the rendered page image rather than trusted from the OCR text; one more is published as a .docx, which the reader now handles. One district — Mesa — publishes its rulebook as a Google Drive viewer embedded on its own rules page and links no file at all, so it read as having published nothing until the crawler learned to look at embeds; that recovered one district, not a class of them. The PDFs and their text sit under `data/water/raw/district_rules/`, never in git | as each document is dated | acquired and read; encoding is by hand, a value at a time | none directly — leads for `district_rules.yaml` |
| District production rules (per-acre limits, spacing, permit thresholds, moratoria) | district rules read one by one | `data/water/district_rules.yaml` | 72 of the 101 groundwater authorities Texas has are **encoded** (they have an entry here); of those **73 count as rules held** — the entry answers whether the district sets a per-acre production limit — and **32 are VERIFIED** from the district's own rule text. The split is 32 VERIFIED, 2 PARTIAL, 35 NO_CAP, 4 REPORTED, 0 SOURCE_INCOMPLETE, leaving 29 unread. No entry currently sits in SOURCE_INCOMPLETE — encoded and read but still unable to answer the production question, and so counted as encoded and not as held; Comal Trinity held that status until its full eleven-chapter rule set was located and read, and an entry can return to it: 73 held + 28 unread + 0 incomplete = 101 — **98 groundwater conservation districts and 3 that are not** (the Edwards Aquifer Authority and the two subsidence districts), which `data/overlays/gcd.geojson` labels `SITETYPE=GCD` indiscriminately. The statewide backlog, district by district and topic by topic, is `platform/docs/groundwater-districts.md` | as cited per rule | partial (by district) | water readiness, groundwater line |
| Groundwater-authority directory (website, enabling act, management-plan history, counties covered) | TWDB's own district pages `gcdinfo1-3.asp` | `data/water/gcd_directory.json` | 101 of 101 authorities, 94 with a district website, covering 225 of the 254 counties | TWDB pages as retrieved 2026-09-16 | complete | rules research entry point; states no rule itself |
| Published groundwater-model evidence (every GAM's model files, geodatabases, grids, reports and other data, with TWDB's stated sizes) | TWDB GAM Downloads | `data/water/gam_models.json` | 32 models, 180 artifacts, 65.6 GB compressed / 278 GB uncompressed; 13 of the 15 mapped boundary polygons joined on TWDB's own model code | TWDB page as retrieved 2026-09-16 | integrated (as a register) | `groundwater_model` line names the published evidence and quotes TWDB's regional-scale-only disclaimer |
| Subsidence rate history, regional water authorities and cumulative contours (Harris-Galveston and Fort Bend districts) | the districts' own ArcGIS Online feature services | `data/water/subsidence.json` | 250 monuments with 1,157 readings across 7 published five-year windows; 7 water authorities; 21 cumulative contour lines | services as read 2026-09-16 | integrated (history on the subsidence line); authorities and contours acquired, not parcel-facing | `subsidence` line carries the earlier windows with the overlap and sign caveats |
| Modeled available groundwater (MAG) 2021 | TWDB per-GMA summaries | county × aquifer table `data/mag/mag_2021.csv` | 986 rows, 229 counties | 2021 cycle · 2026-09-15 | integrated (GMA 5 not applicable) | `groundwater_planning` line |
| Desired future conditions 2021 | TWDB per-GMA summaries | `data/water/dfc_2021.json` | 348 records: 282 adopted conditions, 66 non-relevant declarations, 15 GMAs | 2021 cycle (revisions 2022) · 2026-09-16 | integrated (GMA 5 not applicable) | `desired_future_conditions` line |
| DFC explanatory reports, resolutions, non-relevant documentation, technical memos (2021 joint planning) | TWDB joint-planning page (per-GMA PDFs) | `data/water/dfc_reports.json` (texts and manifest under `data/water/raw/dfc_reports/`, not committed) | 41 documents across GMAs 1–16: 1,311 verbatim DFC statements, 206 quantified rows, 617 table captions, 304 adoption-date mentions, every item with its page | TWDB postings 2021–2024 · read 2026-09-16 | integrated (structured only where the line states feet of drawdown, feet below baseline or percent of storage; 8 appendices/zip bundles listed, not fetched) | `desired_future_conditions` line (report clause) |
| GAM model areas | TWDB MajorGAMSBoundaries | overlay `gam_boundaries` | 15 | live · 2026-09-16 | integrated | `groundwater_model` line |
| GAM model files, runs, Hueco Bolson model (GMA 5) | TWDB gw-models S3 | — | per model | various | researched (download URLs recorded in `water-evidence.md`) | — |
| Total estimated recoverable storage (TERS) by county and district per aquifer | TWDB per-GMA reports (17 PDFs) | county table `data/water/ters.json` | 1,144 rows: 731 county rows (251 counties), 413 district rows | 2013–2016 · 2026-09-16 | integrated (county rows clean; 36 district names imperfect, listed in meta) | `recoverable_storage` line |
| Groundwater contamination cases | TGPC joint report via TCEQ GW_Contam_Viewer | `data/water/gw_contamination.json` | 2,869 active + 1,850 inactive (as of 2023) | 2023 · 2026-09-16 | integrated | `gw_contamination` line |
| Disposal wells (Class II) | RRC public viewer | `data/water/disposal_wells.json` | 48,790 | 2026-09-16 | integrated (location only) | `disposal_wells` line |
| USGS aquifer-code names | USGS Water Data OGC API `aquifer-codes` collection (8,856 codes) | `data/water/usgs_aquifer_codes.json` | 8,856 codes named; all 130 codes on the springs store named | read 2026-09-16 | integrated (the legacy rdb endpoint answered HTML; the springs line now names codes at render time from this table) | springs line |

### Public water supply, service, wastewater

| Dataset | Source | Resolution | Records | Vintage · retrieved | Status | Reaches a parcel through |
|---|---|---|---|---|---|---|
| Public water systems (inventory, population, connections, source, violations) | EPA SDWIS (federal copy of TCEQ's) | `data/pws/pws.json`, `data/pws/systems.json` | 16,594 systems | 2026-09-16 | integrated | `water_system` line |
| Water service boundaries | TWDB PWS service areas (provisional) | overlay `pws_areas` | 4,590 polygons; 31 served systems without geometry listed in the meta | 2026-09-16 | integrated (31 without geometry documented) | `water_system` line |
| PWS sources: wells and surface intakes | TCEQ SWAP/PWS service | `data/water/pws_sources.json` | 18,595 wells (17,932 with depth; 18,426 with a named aquifer), 527 intakes, 6,207 systems | 2026-09-16 | integrated | `pws_sources` line |
| Source-water capture zones (2-year, 5-year, half-mile fixed radius) | TCEQ SWAP viewer | overlay `capture_zones` | 23,450 polygons, 5,728 systems (10-year layer published empty) | 2026-09-16 | integrated (50 m simplification) | `source_water_protection` line |
| Groundwater district production and export fees — what the rules themselves say | the district rules documents already held | `data/water/district_fees.json` | 54 districts with a readable rules document (32 without), 132 of 254 counties. **A classification, not a price list**: **ADOPTED_IN_RULES 7**, **CEILING_ONLY 3** (Brewster, Kinney, Mid-East Texas — the figure is a maximum and the rate is set by separate board order), **DISCRETIONARY_RATE_IN_RULES 1** (Lipan-Kickapoo — the rules print the figure and say the district *may* assess it, which is neither a rate nor a ceiling), **FEE_ADDRESSED_NO_AMOUNT 32**, **NOT_ADDRESSED 11**. **A ceiling is not a fee**, and neither is a figure nobody has adopted; ceilings differ between districts and are not all the Water Code's. **READ THE FINDING WITH `charged_on`**: of the 7 adopted rates, three are charged on water **transported out of** the district (Bee and McMullen $0.025 per 1,000 gal with the quarterly transport report; Lipan-Kickapoo's discretionary figures likewise) and say nothing about what producing water costs there. `settles_a_production_rate` answers the production question and is true for **4** — Cow Creek $1/$10 per acre-foot by use class, Rusk $0.0425 per 1,000 gal, Neches & Trinity Valleys $0.03 per 1,000 gal, Guadalupe $1.00 per acre-foot (agricultural) and $0.10 per 1,000 gal (all other uses). The Edwards Aquifer Authority states $2.00 per acre-foot withdrawn but **for Block 2 agricultural users only** — Block 1 rates go to board resolution — so it does not settle the rate either. A **rules-violation penalty** is not a price: Central Texas's $10,000 per acre-foot is kept in its passage and excluded from every finding. The finding is decided by the words *leading into* the figure; which fee it is, by the whole passage; and every finding keeps its passage and its source document, with a hand reading recorded beside the classification it overturned | 2026-09-17 | integrated (county matrix) | county coverage matrix |
| Does the district publish its own fee schedule? (asked before any records request) | each district's own website | `data/water/district_fee_docs.json` | The 50 districts whose own rules do not settle a **production** rate, crawled at most 6 pages each: **FEE_DOCUMENT_PUBLISHED 20**, **REACHED_NO_FEE_DOCUMENT 30**, **SITE_UNREACHABLE 0**. So 20 records requests are unnecessary. The target set is **one field on the fee store**, not a list of findings — a list has to be revisited every time the vocabulary grows, and had already missed one new finding; a district whose rules state only an export rate is searched, and one whose rules settle its production rate is dropped and named as dropped. Every district was reached, but that is the **union of several resumed passes** one morning, not one clean sweep — five sites reset on some passes and served on others. **A candidate at a URL, not a fee** — nothing is downloaded, opened or parsed, and this store holds no charge. A name saying 'Proposed' is flagged (Kinney's `Proposed Fee Schedule.pdf`) and is not an adopted fee; 'Form' is flagged (Brazoria's 2018 billing form) and is not a schedule of rates; a year in a name is the name's year, not a verified effective date. Each document records whether the naming words sit in the link text (22) or only in the file name in the URL (2), because a link reading 'View Document >>' names nothing. **Unreachable is ours, refused is theirs**: a reset is retried once and refusals are left alone; a site we cannot reach keeps whatever an earlier run saw, dated, so a failed connection never reads as 'publishes nothing'. Bounded and variable — two full runs one morning differed on four districts | 2026-09-17 | research status, not county data — deliberately not in the county matrix | records-request queue |
| What still has to be ASKED about district production fees | derived from `district_fees.json` and `district_fee_docs.json`; nothing fetched, **nothing sent** | `data/water/district_fee_requests.json` | **30 requests prepared and NOT sent**, covering 99 counties; **20 districts need none** because they publish a fee document themselves. Asking is earned in three passes: the rules were read (rate not stated, or only a ceiling — Mid-East Texas), then the district's own site was read and showed no fee document. A district whose site could not be read is deliberately **not** in the prepared set: a failed fetch is this crawler's limitation, not evidence about the district. **The module has no mailer, no address book and no transport**, and stores no recipient, address or named officer — identifying who receives a request is part of sending it. The question preserves the distinctions: production fee and export fee are separate; the unit is asked for **as adopted** (per acre-foot vs per thousand gallons can differ between use classes in the same district); the adopting instrument, its adoption date and the effective date are asked for separately because they differ. **The first question fits what the rules already settle**, so no office is asked to repeat what it has published: a district whose stated rate is charged on exported water is told so and asked for its production fee separately; one whose rules print a figure it *may* assess is asked whether that figure is in force; one whose rate covers a single use class is asked only for the classes it does not cover; and one whose rules never mention a fee is asked *whether* it assesses one, with "we do not" allowed as a complete answer, so the question presupposes no fee. **The file holds no rate for any district** — not one dollar figure appears in it, and none of the 16 figures the fee store holds — it holds the question that would establish one | 2026-09-17 | prepared, awaiting a person | records-request queue |
| Sanitary sewer overflows reported to TCEQ — what the collection systems have actually done | TCEQ, Texas open data portal (8kc5-95uk) | `data/water/sso.json` | 55,164 incidents from 2010-09-02 to 2026-06-30, reported by 2,083 entities under their TCEQ RN numbers, **215 of 254 counties**. Rolled up per county and per operator. **An overflow is not a capacity figure** — nothing here states any system's permitted or available capacity. **Only one cause class is about capacity**: infiltration and inflow (6,793 incidents, 12.3%) is rainwater and groundwater filling the pipes; the majority — line and grease blockages (24,127), equipment and power failures (7,048), line breaks — are maintenance and asset failures, so `capacity_related_incidents` is counted apart and is always smaller than the total (99 of 254 counties have one). **Volumes are the reporter's estimate** and only the 53,860 incidents reported in gallons are summed; 1,297 carry no unit and a handful are in barrels, cubic yards, pounds or opacity — pounds and opacity are not volumes, none is converted, so a gallons total is a floor. An incident is a **report, not a violation established**. No coordinates: county and operator context, never a parcel finding. Reconciled against the source's own counts (55,164 rows; Harris 17,426 incidents, 1,356 infiltration-and-inflow, 112,750,321.24 gallons — all three match the API exactly) | 2026-09-17 | integrated (county matrix, utilities line) | county coverage matrix, utilities site line |
| PUC-rate-regulated water and sewer utilities (who has a filed tariff) | PUC of Texas, via the Texas open data portal | `data/water/puc_water_utilities.json` | 462 investor-owned utilities from 464 rows, 131 of 254 counties. Keyed by CCN number: **437 join a held CCN service-area polygon by number** (324 water, 113 sewer); the 25 that do not are listed and never matched by name. Says **who the PUC rate-regulates** — no rate, no tariff sheet, no connection or impact fee, no capacity. A city, district or WSC CCN is absent by definition because it sets its own rates, so absence is an answer about the holder, not missing data. No responsible-individual name, email, phone or address carried. The 12,787-row submetering register is deliberately not ingested | 2026-09-17 | integrated (county matrix) | county coverage matrix |
| Desalination plants | TWDB Operational map service | `data/water/desal_plants.json` | 59 plants in 43 of 254 counties (52 Operating, 7 Idle); 44 brackish groundwater, 14 surface water; 168.8 MGD published across all and 142.2 across the operating. **The service publishes no unit** — MGD is corroborated against TWDB's own facts page (53 municipal facilities at 157 MGD; 16 surface-water at 65 MGD, against the layer's 14 at 66.2) and its own MGD→acre-feet conversion, and recorded as corroborated with the evidence. TWDB calls the same figure both `PlantProduction` and *design capacity*; the store does not choose. Raw-water TDS is free text — single values, ranges kept as both ends, and 'No Data'. **Not spare capacity, not a commitment to serve, not an entitlement** | 2026-09-17 | integrated (county matrix) | county coverage matrix |
| Water conservation reporting: reported GPCD, the utilities' own goals, implemented BMPs, who must report | TWDB conservation dashboard source workbooks | `data/water/water_conservation.json` | **254 of 254 counties.** 4,179 systems with a TWDB reporting requirement (Water Use Survey, Water Loss Audit, Water Conservation Plan, WCP Annual Report — each with its statute and due date, and 'Not Required' recorded as the answer it is); 668 systems with total GPCD **as reported** in their own annual reports 2016–2024 (3,107 rows); 641 with current five- and ten-year GPCD goals **the utility set for itself**; 1,712 planning water user groups with TWDB's **separately calculated** planning GPCD 2016–2023 (13,122 rows); 1,950 entities with the regional planning groups' decade goals to 2080; 707 systems with implemented BMPs (18,037 rows, implemented-only); 3,244 recommended conservation strategies and projects. Four different GPCD quantities, never averaged; **none is a limit, a permit condition or an entitlement** | 2026-09-17 | integrated | `water_system` line |
| Watershed protection plans (Clean Water Act §319) | TCEQ nonpoint source program | `data/water/watershed_plans.json` + overlay `watershed_plans` | 55 plans, 45 EPA-accepted (2009-07-24 to 2024-11-08) and 10 without a published acceptance date; 104 of 254 counties, 98 with an accepted plan. Counties are the **measured** overlap of each plan's own polygon with the county boundary (≥ 640 acres), not a TCEQ field; every overlap below the threshold is kept on record. All 55 areas agree with TCEQ's own acreage within 0.4%. A plan is **voluntary and nonregulatory** — not a permit, not a restriction on a parcel, not a water-quality finding, and no entitlement to water | 2026-09-17 | integrated (20 m simplification) | `source_water_protection` line |
| Source-water assessment watersheds (truncated watersheds, areas of primary influence) | TCEQ SWAP viewer | overlay `swap_watersheds` | 374 watersheds, 370 influence areas; 216 watersheds with a reservoir name (id join to the PWS Reservoir layer) | 2026-09-16 | integrated (100 m simplification; unitless drainage figures not read); 20/50/100-year capture-zone layers (10,912–10,914 polygons each) researched, not pulled | `source_water_protection` line |
| Drinking Water Viewer per-system detail (facilities, sample points, capacity, compliance schedules) | TCEQ DWV | — | — | — | **blocked** (API answers 500 unauthenticated; reCAPTCHA-gated app); manual per-system Excel export documented below | — |
| Water and sewer CCNs | PUC | overlays `ccn_water` (3,993), `ccn_sewer` (1,474) + parcel pass | statewide | 2026-09-02 | integrated (100% of parcels stamped) | `parcel.ccn_*`, CCN lines |
| CCN release screening (§13.254, §13.2541) | statute + Census 2020 | county table `data/water/ccn_release.json` | 254 counties | 2026-09-15 | integrated | `ccn_release` line |
| Water districts (MUD/WCID/…) | TCEQ WaterDistricts | overlay `districts` | 2,800 | 2026-09-09 | integrated | district row |
| Wastewater outfalls | TCEQ outfalls viewer | `data/water/outfalls.json` | 4,626 outfalls, 3,631 permits | 2026-09-16 | integrated (permit, outfall, type code; the permit's design flow and FY2025 reported discharge join by id, rows below) | `outfalls` line |
| Wastewater permitted flows (design and actual average flow on the permit, status, POTW, dates, receiving water) | EPA ECHO ICIS-NPDES (Texas rows of npdes_downloads.zip) | `data/water/npdes_permits.json` | 6,428 individual permits, current version (3,603 with a design flow); 3,596 of the outfall layer's 3,622 ids join, 3,127 with a flow | weekly · 2026-09-16 | integrated | `outfalls` line |
| Wastewater reported discharges (DMR flow per permit and outfall: average-type mean/range/periods, limit, highest maximum, qualified values) | EPA ECHO ICIS-NPDES per-state fiscal-year DMR files | `data/water/dmr_flows.json` | FY2024, FY2025 and FY2026: 3,998 outfalls across the three years, 3,641 of 2,810 permits in the headline year FY2025 (FY2026 still open); 3,005 of the outfall layer's 4,606 permit-outfall pairs join | weekly · 2026-09-16 | integrated (three fiscal years; the headline is the newest closed one, further years are the same route with `--fy`) | `outfalls` line |
| Reuse volumes | TWDB water reuse survey | — | — | — | researched | — |
| Utility capacity, spare capacity, tap availability, will-serve | the utility | — | — | — | **request-only** (the verification workflow prepares the ask) | water readiness (needs-confirmation tier) |

### Surface water, climate, hazards

| Dataset | Source | Resolution | Records | Vintage · retrieved | Status | Reaches a parcel through |
|---|---|---|---|---|---|---|
| Surface-water rights (terms) | TCEQ wractive/wrinactive | `data/water/water_rights.json` + points stamped by `environment_bulk` | 6,529 rights | 2026-09-14 | integrated | `water_rights` line |
| Watermaster areas, final-determination watersheds | TCEQ Water Rights Viewer | overlays `watermaster` (4), `fd_watersheds` (56) | — | 2026-09-16 | integrated | `watermaster` line |
| Water Availability Models (unappropriated flow) | TCEQ WRAP zips per basin | — | 22 basins | 2023-09 status | researched (modelling step, not approximated) | — |
| Streams and waterbodies | USGS NHD | parcel pass `streams_bulk` | statewide | — | integrated | `streams` line |
| Unregulated contaminant monitoring (PFAS, lithium and earlier analyte lists) | EPA UCMR 5, 4 and 3 | `data/water/ucmr.json` | 405,020 Texas results at 1,154 systems in UCMR 5 alone | 2026-09-16 | integrated | `water_system` line |
| Driller's report technical records — levels, tests, strata, lithology, casing, injurious constituents | TWDB Submitted Drillers Reports (full database) | `data/water/sdr_tech.json` + 254 gzipped county shards | 364,351 levels, 327,576 tests, 249,892 strata, 5,116,077 lithology intervals, 1,389,946 casing runs at 680,653 located wells | 2026-09-16 (source refreshed nightly) | integrated | `drillers_reports` line |
| Well tests — documented yield, drawdown and test type | TWDB GWDB WellTest | `data/water/gwdb_welltest.json` | 7,749 tests at 7,291 wells; 1,715 with a specific capacity | None | integrated | `groundwater_evidence` line |
| Land subsidence — regulatory areas, measured GNSS rates, reported area use | Harris-Galveston and Fort Bend subsidence districts | `data/water/subsidence.json` | 5 regulatory areas, 184 GNSS monuments, 150 area-years of reported use | 2021–2025 rates · 2026-09-16 | integrated | `subsidence` line |
| Subbasins (HUC8) | USGS via TWDB | overlay `huc8` | 208 | 2026-09-15 | integrated | `watershed` line |
| Stream gauges, annual mean flow | USGS NWIS | `data/water/gauges.json` | 804 sites (549 with flow) | 2026-09-15 | integrated | `gauge` line |
| Flood categories and crests | NWS NWPS | `data/water/flood_stages.json` | 722 gauges | 2026-09-16 | integrated | `gauge` line |
| Reservoirs (current conditions) | TWDB Water Data for Texas | `data/water/reservoirs.json` | 122 (120 with % full) | 2026-09-15 (day read) | integrated; **stale by design** (a day's reading; rebuild refreshes) | `reservoir` line |
| Reservoir storage history (daily series) | TWDB Water Data for Texas | `data/water/reservoir_history.json` (raw series under `data/water/raw/wdft_reservoirs/`, not committed) | 122 reservoirs (120 with a percent-full record), 2,182,158 readings, 1915-03-21 to 2026-09-15 | 2026-09-16 | integrated: period of record, record low/high, median, last-ten-year shares, per-year rows | `reservoir` line (history clause) |
| Reservoir bands | TWDB Existing_Reservoirs | overlay `lake_bands` | 7 | 2026-09-02 | integrated | lake line |
| Springs | USGS NWIS sites (SP) | `data/water/springs.json` | 2,149 (1,315 with an aquifer code) | 2026-09-15 | integrated | `springs` line |
| Drought (weekly county) | US Drought Monitor | `data/water/drought.json` | 254 counties | map 2026-09-08 | integrated; refresh weekly | `drought` line |
| Water-use restrictions reported by systems | TCEQ list of PWSs limiting water use | `data/water/pws_restrictions.json` | 165 systems | self-reported since 2025-01-01 · 2026-09-16 | integrated (joined by SDWIS id; absence is not a finding) | `water_system` line |
| Impaired waters (303(d)) | TCEQ Integrated Report | `data/water/impaired.json` | 621 segments | 2026-09-15 | integrated | `impaired` line |
| SWQM monitoring stations | TCEQ Public/Surface_Water layer 0 | `data/water/swqm_stations.json` | 10,291 stations (2,860 active) | 2026-09-16 | integrated (no results, station inventory only) | `water_quality_monitoring` line |
| Precipitation normals | TWDB (NRCS/PRISM 1981–2010) | overlay `precip_normals` | 54 bands | 2014 file | integrated | `rainfall` line |
| Design storms (24-hour, 5 return periods) | NOAA Atlas 14 vol. 11 | `data/water/designstorm.npz` | 30-arc-second grid | 2018 · 2026-09-16 | integrated | `design_storm` line |
| Lake evaporation and rainfall by quad | TWDB | `data/water/evaporation.json` | 91 quads, through 2025-12 | 2026-09-16 | integrated | `evaporation` line |
| Flood zones, floodway, 0.2% | FEMA NFHL | parcel pass | statewide | — | integrated | flood line |
| Wetlands | USFWS NWI | parcel pass | statewide | — | integrated | wetlands line |
| Soil water table, infiltration, drainage class | SSURGO component/horizon tables | parcel pass (needs the map-unit key) | — | — | **partial**: the soil pass keeps the interpretation, not `mukey`; the water-table depth join waits for a soil pass that retains the key (blocked only by the running chain, not by the source) | soil line (not yet) |

### Planning

| Dataset | Source | Resolution | Records | Vintage · retrieved | Status | Reaches a parcel through |
|---|---|---|---|---|---|---|
| 2022 State Water Plan tables | TWDB texasstatewaterplan.org CSVs | county table `data/water/water_plan.json` | 254 counties, 3,341 WUGs | 2022 plan · 2026-09-16 | integrated | `water_plan` line |
| 2022 plan data summary workbook (v4, as amended) | TWDB rwp-database | `data/water/swp_2022.json` | 254 counties | v4 · 2026-09-16 | integrated (kept as its own cycle) | `waterplan.cycle("2022")` |
| 2027 plan data summary workbook (v1, from the 2026 adopted regional plans) | TWDB rwp-database | `data/water/swp_2027.json` | 254 counties; demand, supply, need, strategies, projects, sources | v1 · 2026-09-16 | integrated | `water_plan` line's 2027 clause |
| Regional water planning areas | TWDB | overlay `rwpa` | 16 | 2014 file | integrated | `rainfall.planning_area` |
| Historical water use estimates by county and category (2000–2024) with the adopted 2026 regional plan demand projections (2030–2080) | TWDB planning-data dashboard workbook `HistoricalUseAndProjections.xlsx` (TWDB data of 2026-09-01) | `data/water/water_use.json` | 254 counties × 6 categories, 71,850 WUS rows and 7,524 projection rows summed over region splits | annual · 2026-09-16 | integrated (county and category totals; the per-entity/WUG detail, reuse split and pre-2000 series remain in the WU_REP ReportViewer, manual) | `water_use` line |
| Water use by SOURCE — groundwater, surface water and reuse per county, category and year | TWDB Water Use Survey report `SumFinal_CountyReportWithReuse` (same report viewer, year dropdown) | `data/water/water_use_sources.json` (per-year CSVs under `data/water/raw/water_use_sources/`, not committed) | 254 counties × 6 categories × 25 years (2000–2024), with the population the survey counted; every year, category and the population reconcile exactly against the statewide totals the report repeats on each row | periodic refresh · read 2026-09-16 | integrated (source split clause on the water_use line) | `water_use` line |
| Per-entity pumpage (who pumped what, from which aquifer, self-supplied or purchased, with the seller and well count) | TWDB Water Use Survey report `SumFinal_CountyPumpage` (county dropdown, same report viewer) | `data/water/entity_pumpage.json` | 254 of 254 counties, 185,261 rows, 6,292 surveyed entities, 2000–2024; 60,372 further rows are the source's own NON-SURVEYED ESTIMATE and are flagged, never counted as an entity | retrieved 2026-09-16; the report stamps its own run time per county | **acquired, deliberately unlinked** — rows are keyed by TWDB's `SurveyNo`, which is not a TCEQ PWS number; no authoritative crosswalk is in hand (0 of 34 tested match a PWS id with or without the TX prefix), so nothing is attached to a water system, a service area or a parcel, and the linkage is recorded `pws_linkage: unresolved`. Attaching by name would be a name match, which this platform does not do | — (no parcel-facing line by design) |
| Historical groundwater pumpage estimates by county, aquifer and category (1980 onward) | TWDB Water Use Survey report `SumFinal_Groundwater_Pumpage` (Microsoft ReportViewer; the viewer's own Export → CSV, one request per year) | `data/water/gw_pumpage.json` (yearly CSVs and manifest under `data/water/raw/gw_pumpage/`, not committed) | 254 counties, 33 aquifer names, 42 years (the report holds no rows for 1981–1983; recorded in the manifest); a county-aquifer-year row per non-zero estimate | periodic refresh · report run 2026-09-16 | integrated (county line with the mapped aquifer's split and history; where pumped, kept apart from where used) | `groundwater_pumpage` line |
| Water loss audits (utility water balance: system input, purchased and wholesale volumes, connections, population, main miles, apparent and real losses, ILI, GPCD, costs, validity score) | TWDB historical water-loss audit workbook (2015–2024, a sheet per year) | `data/water/water_loss.json` | 2,706 systems, 9,744 audits; every PWS id joins SDWIS | 2026-09-16 (annual; TWDB re-posts the workbook) | integrated | `water_system` line |
| Water conservation annual reports | TWDB | — | — | annual | researched (the conservation dashboard's sources are per-report PDFs; no bulk table found 2026-09-16) | — |
| Interconnections between systems, expansion plans | TCEQ/TWDB | — | — | — | researched (no bulk source located) | — |

## 2. Manual downloads and requests for the user (nothing has been sent)

1. **Historical water use, entity-level detail.** The county-by-category
   totals 2000–2024 now come from the dashboard workbook (row above); what
   remains manual is the per-entity/WUG detail, the reuse split and the
   pre-2000 series. Open
   `https://www3.twdb.texas.gov/apps/reports/WU_REP/SumFinal_CountyReportWithReuse`
   (the page frames TWDB's SSRS viewer). For each Year 2000 through 2024:
   choose the year in the *Year* box, press *View Report*, then the export
   icon → *CSV*. Save each as `incoming/water_use/county_with_reuse_<year>.csv`.
   The same steps at `.../WU_REP/SumFinal_CountyPumpage` (groundwater and
   surface-water pumpage by county) and `.../WU_REP/Pre2000_County` (the
   1974–1999 series) give the two other series. 25 + 25 + 1 files.
   Verified 2026-09-16: the viewer needs no login or CAPTCHA and its
   Export → CSV link works from a script that does what the browser does
   (select the year, View Report, follow the export link), so
   `build_gw_pumpage.py` now fetches the groundwater pumpage report this
   way; the same route is open for the county-with-reuse and pre-2000
   reports (not yet fetched).
   Update 2026-09-16: the county-with-reuse report (2000–2024) is now
   fetched this way by `build_water_use_sources.py`. `Pre2000_County`
   (1974–1999) is NOT: it takes no parameters, so the viewer renders it
   through an asynchronous callback and a plain form post never yields
   an export link — the page returns with no `ExportUrlBase`. Driving
   that callback is the remaining blocker for the pre-2000 series;
   nothing was bypassed and no request was sent.
   `build_water_use.py` will read them (not yet written; the file layout is
   read from the first file the user drops in `incoming/water_use/`).
2. **Drinking Water Viewer per-system detail** for any system whose
   capacity matters to a site: `https://dwv.tceq.texas.gov/` → search the
   PWS id (the water-system line prints it) → *Export to Excel*. Save as
   `incoming/dwv/<PWSID>.xlsx`. Fields to keep: facilities (wells, plants,
   storage) with capacities, sample-point schedules, compliance.
   Verified 2026-09-16: the viewer is an Angular app keyed to reCAPTCHA; its
   own endpoints (`sdwis/DashMain`, `sdwis/FacilityList`,
   `api/Export/GetFromSDWIS/<page>`) answer 500 or 400 to direct requests
   without the app's token, and no bulk export is published. Nothing was
   bypassed; the per-system Excel export stays a person's step.
3. **SARA** (system-level water use and survey answers) requires a TWDB
   login; not public.
4. **Utility capacity and will-serve** stay requests to the utility (the
   verification workflow's prepared questions); no published dataset.

## 3. Acquisition queue (next, in order; all public routes verified reachable unless marked)

1. ~~SWAPV source-water capture zones~~ — done 2026-09-16 (2-year, 5-year,
   half-mile; the 10-year layer is empty at the service); the truncated
   watersheds for surface intakes and the areas of primary influence
   (layers 18 and 3, reservoir names from layer 2) — done 2026-09-16 as
   the `swap_watersheds` overlay. The 20-, 50- and 100-year capture zones
   (layers 14–16, about 10,900 polygons each) are reachable but not pulled:
   they would triple the overlay for a screening line that already names
   the well whose 5-year zone holds the point.
2. ~~SWQM stations~~ — done 2026-09-16 (station inventory; results remain
   in TCEQ's SWQM data by station id).
3. ~~BRACS salinity~~ — done 2026-09-16: the public Access database
   (`dbBracs_Public_01272025.zip`, 127 MB, 721 MB unzipped) parses in
   memory with the pure-Python access_parser (vendored; its setup fails on
   this setuptools), so no Access seat or CSV export was needed;
   `data/water/bracs.json` holds the salinity records and the
   `brackish_evidence` line reads them.
4. ~~GCD boundary refresh~~ — checked 2026-09-16: TWDB's file is still the
   2019-12 release and TCEQ's layer holds the same 101 districts; nothing
   newer to pull.
5. ~~TERS storage by aquifer and county~~ — done 2026-09-16.
6. ~~Wastewater permitted flows~~ — done 2026-09-16 (design flows from
   ICIS_PERMITS; reported discharges from the FY2025 per-state DMR file,
   `data/water/dmr_flows.json`, the same day).
7. Reservoir daily storage series → percent-full history on the reservoir
   line — done 2026-09-16 (122 series, `data/water/reservoir_history.json`).
8. ~~Drought contingency restrictions~~ — done 2026-09-16 (TCEQ's
   self-reported list on the water-system line).
9. Soil water-table depth and drainage class once the soil pass retains the
   map-unit key (after the chain is idle).
10. ~~DFC explanatory reports~~ — done 2026-09-16 (41 documents to text with
    pages; statements, quantified rows, adoption dates; `data/water/dfc_reports.json`).
    from the PDFs already on disk.
11. Water Availability Model outputs (unappropriated flow at control points)
    — a modelling step with its own assumptions; last.

Every acquisition follows the same pattern: a `build_*.py` that records
source URL, retrieval date, publication vintage, units and counts in the
store's `meta`; a lookup module in `platform/etl/`; a site line that says
what the data is and what it is not; a row on the popup and in the exports;
a test block; a line in `RUN.md`; a section in `water-evidence.md`; a row
in `data-rights.md`. No score reads a new layer until its meaning is
documented.
