# Water: the largest data stack in Acre AI

Water decides most Texas land deals — whether a lot can be platted on a well, whether a data center can get 1,500
acre-feet a year, whether a utility will serve. Acre AI holds the state's public water record from every agency that
publishes it, joins it to parcels, and keeps a strict line between **what is measured**, **what Acre estimates**, and
**what only an engineer, a district or a utility can confirm**. Sources: `platform/docs/water-coverage.md` (inventory
and acquisition queue, 2026-09-18), `water-county-coverage.md` (per county), `water-gaps.md` (what each coverage
number means, 2026-09-22), `water-evidence.md`, `water-freshness.md`, `groundwater-districts.md`,
`groundwater-permits.md`, `aquifer-geology.md`, `ccn-provider.md`, `pws-source-wells.md`, `wastewater-capacity.md`,
`wam-simulation.md`, `well-depth.md`, `precipitation-normals.md`, `reclaimed-water-request.md`, `oilfield-water.md`
(all copied into `extended/` as `ref-*.md`), `records_requests/water/REPLIES.md` and the builders and readers in
`extended/code-bulk-builders.md` and `code-etl.md`.

## How water data is organised

- **Stores**: `data/water/` (121 top-level stores plus `sdr_tech/<county>.json.gz`; 376 files, 465 MB with sidecars),
  `data/gwdb/*.parquet` (TWDB Groundwater Database, 144 MB), `data/pws/` (public water systems), `data/mag/`, and water
  polygons in `data/overlays/`.
- **Builders** (`platform/bulk/build_*.py`, ~100 of them for water) pull each source once; **parcel passes**
  (`gwdb_bulk`, `twdb_wells_bulk`, `ccn_bulk`, `gwcontext_bulk`, `wellstatus_bulk`, `districts_bulk`,
  `designations_bulk`) stamp the fields that screens need; **render-time readers** (`platform/etl/*.py`, one per store
  — `aquifercondition`, `gwdbchem`, `sdrwell`, `districtfees`, `pwscompliance`, `wwcapacity`, …) look the rest up
  when a site page or memo is drawn, through a shared bucket grid (`pointgrid.py`) for "nearest within a radius".
- **Status words** used throughout: *integrated* (a site line, pass or export reads it), *acquired* (on disk, not yet on
  a line), *partial*, *stale*, *researched*, *blocked*, *request-only*, *not applicable*.
- **A coverage number below 254 is not automatically a gap.** `build_water_gaps.py` makes every dataset declare what its
  absent counties mean: of 111 datasets, 39 are NOT_APPLICABLE (nothing there to record — 84 counties holding a reservoir
  row is the complete answer), 33 are MEASURE (the count is a finding, not coverage), 23 COMPLETE, and 16 PARTIAL where
  real work remains (district rainfall tables, district permit and production registers, district-run tests and
  sampling, district atlases, DFC tracking, fee rates, district water-level networks, …).
- **A dataset copied between agencies is counted once**, under the copy read.
- **Freshness** (`water_freshness.py` → `platform/docs/water-freshness.md`): three dates kept apart — *published* (the
  source's own vintage), *retrieved*, *refreshed* — and `--check` exits 1 if anything is stale.
- **Scheduled refreshes** (`.github/workflows/oilfield-refresh.yml`, on main since 2026-10-30): each source's builders
  run on its own schedule through `platform/refresh.sh` (earthquakes daily, TCEQ's pending discharge applications
  weekly, TexNet injection, RRC's open-data sets and TWDB pumpage monthly, BRACS quarterly, among others), then two
  checks: the source's own stores and the golden parcels. A change opens one pull request per source, naming the
  golden rows to re-read by hand. Nothing merges by itself: the open refresh pull requests reach main together in the
  Tuesday batch.

## Groundwater

| Area | What is held (selected figures from water-coverage.md, Sept 2026) |
|---|---|
| **TWDB Groundwater Database (GWDB)** | 143,249 wells; 2,387,050 water-level measurements (1895–2026), 2,186,929 usable, 9,618 wells with a fitted trend 1996–2026; 2,908,930 quality rows across 688 parameters; 7,860 well tests; construction (45,365 wells), drillers' lithology logs (7,185 wells), the full chemistry panel (58,042 wells; censored results kept as reporting limits — a nondetect is never a zero). Parcel pass `gwdb_bulk` complete in the 253 counties with parcel data. |
| **Submitted Drillers' Reports (SDR)** | every well Texas has a driller's report for (`build_wells`), with plugging status; technical tables per county in `data/water/sdr_tech/` (depth to water while drilling, yield test, water-bearing strata in the driller's words, casing); the `wells` pass stamps supply-well count, median depth and an on-site well. Owner and street fields are never requested. |
| **USGS** | groundwater levels at 7,647 USGS-agency sites (cross-referenced to GWDB so one hole is never two witnesses); springs, spring discharge measurements back to 1894, gauged springflow at the 15 gauged springs. |
| **Other groundwater records** | TWDB recorder wells; the Water Quality Portal (22,256 stations; 2.59 M results for TDS, chloride, sulfate, nitrate, conductance, arsenic); BRACS brackish salinity records and geology; Brackish Groundwater Production Zones (with designation dates); groundwater contamination cases. |
| **Aquifers and models** | major, minor and brackish aquifers; GMAs, GCDs, PGMAs, Edwards zones; GAM boundaries, grids and modelled flow properties put under county names; Modeled Available Groundwater 2021 (`data/mag/mag_2021.csv`); Total Estimated Recoverable Storage; adopted Desired Future Conditions (145 counties carry one) and the explanatory reports behind them. `platform/etl/well_depth_surface.py` interpolates an expected borehole depth with cross-validated error (`ref-well-depth.md`). |
| **Groundwater districts** — the research no one else has done | the directory of all 101 groundwater authorities (website, enabling act, counties actually covered by their own boundary); their **rules** located and read for the production-rule passages (`build_district_rule_docs`, `fetch_district_rules`); **fees** — what the rules say and what published fee schedules charge (`build_district_fees`, `read_district_fee_docs`; 85 counties reached by a published schedule); **management plans** (99 TWDB-approved plans fetched, 91 read from text, the scans OCR'd and counted separately); **production** reported by the districts beside what they permit; **well registers** published as public layers (286,067 wells across 28 districts in 129 counties); district water-level and quality networks; allocation units and drilling permits (North Plains); the Edwards Aquifer Authority's own program, permit register (aggregates only), withdrawals and monitoring wells; subsidence-district registers (Harris-Galveston, Fort Bend). |

## Public water supply, service and wastewater

- **Public water systems** (EPA SDWIS / TCEQ): inventory, population, connections, sources (wells and intakes),
  service-area boundaries (TWDB), capture zones; what each system **operates** (wells, plants, storage, who it buys
  from); who it **already serves** by customer class; how peaked its year is (monthly intake); lead and copper at the
  tap; **sanitary surveys** graded by category (69,890 Texas site visits, read from EPA's ECHO archive by range request);
  **violations** with status and **enforcement** actions; water-use restrictions; water-loss audits; conservation
  reporting; UCMR results (PFAS, lithium); TCEQ plan reviews for the pilot systems; documented charges each provider
  publishes (`build_provider_costs` — re-checked against the page or PDF it was read from).
- **CCNs** (PUC): water and sewer CCN on 100% of parcels (63.8% inside a water CCN); CCN-release screening under Water
  Code §13.254 and §13.2541; the provider relationship table linking a CCN, a public water system and a 2027-plan water
  user group (`build_provider_links`); PUC rate-regulated utilities. **A CCN is an obligation to serve, not a pipe**:
  capacity, line extension and a will-serve letter are always *confirm* items.
- **Wastewater**: TCEQ outfalls, NPDES/TPDES permits with design flows, EPA discharge monitoring reports (three fiscal
  years), sanitary sewer overflows, reclaimed-water (Chapter 210) authorisations (an import path built before TCEQ's
  answer exists). `wwcapacity.py` keeps **five capacity concepts in separate fields and never averages them**
  (`ref-wastewater-capacity.md`).
- **Water districts** TCEQ regulates (MUDs, WCIDs, SUDs, …) as a registry, and the special-district overlay.

## Surface water, climate and planning

- Water rights (terms) and **what each holder reported diverting** ("authorized is not used"); watermaster areas;
  Water Availability Models (WRAP inputs for all 21 basins; the simulation itself is a modelling step, not approximated
  — `ref-wam-simulation.md`).
- USGS gauges with flow statistics, current conditions and trend; NWS flood categories and crests; reservoirs (current
  conditions, stale by design, plus daily storage history); springs; impaired waters (303(d)); SWQM stations;
  watershed protection plans; source-water assessment watersheds; HUC-8.
- Climate: PRISM 1991–2020 normals (year and months), the districts' own rainfall tables, NOAA nClimDiv county series
  (precipitation and Palmer indices since 1895), GHCN-Daily stations, Drought Monitor (current and whole record), lake
  evaporation by quadrangle, NOAA Atlas 14 design storms, land subsidence.
- Planning: the 2022 State Water Plan (demand, supply, need by water-use type), the 2022 and 2027 plan data workbooks,
  TWDB historical water use (by category and by source) and per-entity pumpage.

## Oilfield water (2026-10-29 on)

The water an oil and gas operation draws, uses and disposes of, read from the Railroad Commission, TWDB, TCEQ, USGS,
FracFocus, TexNet and the groundwater districts themselves. What was built, round by round, is recorded in
`platform/docs/oilfield-water.md` (`ref-oilfield-water.md`). The water stack's rules hold here too: measured,
estimated and confirm-only stay apart, permitted is not pumped, no holder's or operator's name is carried (the
Railroad Commission's lease and operator numbers may be), and nothing of it feeds the Readiness Water score.

- **Site rows** (`sitelines.LINES`): oilfield supply wells (drillers' reports filed for rig and frac supply), oilfield
  demand (TWDB's mining pumpage), frac jobs (FracFocus), oilfield water quality (the Commission's contamination
  cases), the brackish band (BRACS), disposal wells (the Commission's UIC records and their H-10 volumes), daily
  injection (TexNet), earthquakes (USGS ComCat), the seismic response area and the disposal-site screen (the
  Commission's 2025 Permian guidelines), oil and gas wellbores and the depths their records give for usable water (the
  Commission's Full Wellbore file: protection letters, W-3 plugging records, H-15s), orphan wells, the usable-water
  bound (surface casing), produced-water chemistry (USGS) and produced-water discharge applications (TCEQ).
- **The districts' own rules on oilfield water**: `data/water/district_rules.yaml` holds 96 districts, 91 of them with
  an `oilfield:` block read by hand from the adopted rules (whether rig supply is exempt, whether frac supply or
  production water needs a permit, oilfield well registration, export permits, metering or reporting, term or
  temporary permits), each with its source, sha256 and the date it was read; 12 carry the district's own answers under
  `responses:` (counted 2026-11-16).
- **The oilfield lens** (`platform/etl/oilfieldlens.py`) puts a parcel's rows in three parts, supply, demand and
  disposal, and the oilfield presentation (`ACRE_PRESENTATION=oilfield`) opens on it.
- **Golden parcels** (`platform/etl/golden/oilfield_parcels.json`): eight parcel records whose 37 oilfield rows each
  (296 in all) were read by hand against their sources. While a row's stores are unchanged the row must be the text
  checked; once a store is refreshed the row is reported for a person to re-read. CI's smoke job and the ETL suite
  both run the check.

## How water reaches a customer

- **Site Intelligence page and memo**: one sentence per finding from `platform/etl/sitelines.py`, each with its source
  and date (the `groundwater_evidence`, `water_system`, `gauge`, `rainfall`, `utilities` lines, …).
- **The water desk** (`platform/portal/waterdesk.py`): the wells drilled around a tract and what the drillers found,
  and the water available from a provider, an aquifer and the region's plan.
- **Readiness Water score** (`readiness.py`): verified facts (aquifer, district, wells, CCN, water rights, surface
  water), Acre's estimate (yield against the target volume) and what requires engineering confirmation (test well,
  district permit, State Water Plan) — **Acre never promises water**.
- **The engine's water sub-score** (`04-engine-and-scoring.md`): CCN, district, drought stage, well evidence.

## Records requests: what went and what came back

**Sent at Ethan's instruction, from Ethan's Gmail** (`records_requests/water/DISPATCH_MANIFEST.md`; the texts as
sent are in `records_requests/water/sent/`):
- **2026-10-31, 34 e-mails**: 33 to groundwater districts, carrying the frac-water question to 32 of them, 21
  permit-register letters and Duval County GCD's question on its rules as adopted, and TCEQ's request for its
  reclaimed-water (Chapter 210) authorisations. The replies were due 2026-11-17.
- **2026-11-04, 37 e-mails**: 36 more permit-register letters (due 2026-11-19), and a question to TCEQ on what the
  status codes in its public water system map service mean; `build_pws_sources.py` waits on the answer.

**What came back by 2026-11-16** (four logs, `oil_set_reply_log.csv`, `frac24_reply_log.csv`,
`registers_reply_log.csv` and `tceq_reclaimed_request_log.csv`; each attachment's name, size and sha256 in
`reply_attachments.csv`; the records themselves stay in Gmail): answers from 16 of the 34 of 2026-10-31 and 14 of the
36 letters of 2026-11-04, and four more acknowledgements. The answers are records, partial records, no-records
answers, questions and estimates. Four charges are quoted, each Ethan's to pay: TCEQ's estimate of $72.00, Colorado
County GCD's $50.00, Jeff Davis County UWCD's $36.00 and Hemphill County UWCD's $15.00.

**What came back by 2026-12-12:** six more districts' records (Southwestern Travis County, Prairielands, Presidio
County, Blanco-Pedernales, Saratoga and Lone Star), so 16 of the 34 and 20 of the 36 have answered. Presidio County
UWCD's $40.00 is Ethan's to pay, and Jeff Davis County UWCD asked for its $36.00 again. A follow-up is drafted for
each of the 32 requests past due and delivered. No check-in read the mail from 2026-11-18 to 12-11.

**Where the records went** (`records_requests/water/REPLIES.md` names each route):
- thirteen districts' permit registers, under `data/water/district_permit_registers/`, on the groundwater line under
  a floor of three: no holder, permit number or per-permit volume is carried (four of them read on 2026-12-12:
  Prairielands, Southwestern Travis County, Blanco-Pedernales and Lone Star);
- ten districts' own production records: printed reports a person reads into
  `data/water/district_reply_production.yaml`, and four districts' own figures summed by year under
  `data/water/district_reply_production/` (Hemphill County UWCD's meter readings, Prairielands GCD's by well and
  month, Lone Star GCD's and Southwestern Travis County GCD's by permit and year);
- Lost Pines GCD's water levels, in the district water-level store (rebuilt for them on 2026-11-04);
- the districts' answers on oilfield water, quoted under `responses:` in `district_rules.yaml`.

**Follow-ups** are drafts in each office's own thread, never a request sent again: from 2026-11-18 for the requests of
2026-10-31, and from 2026-11-20 for the letters of 2026-11-04. Nothing goes out without Ethan's word.

**Not sent**: TCEQ's SDWIS facility-capacity extract and the PUCT CCN↔PWS identifiers (the TCEQ water utility database
letter was withdrawn on 2026-09-29: the utility programs moved to the PUC in 2014); the eight permit-register letters
to districts whose registers are read from a public layer, which would ask only for permitted volumes and production;
Kinney County GCD's hand-written letter; and the fee questions `district_fee_requests.py` lists. `water-coverage.md`
§2 lists the manual downloads and requests for a person: TWDB's pre-2000 county water use (an asynchronous report
viewer), the TCEQ Drinking Water Viewer per-system Excel export (reCAPTCHA app), SARA (login), utility capacity and
will-serve (the verification workflow prepares the questions), the sanitary-survey narratives.

## Commands

```bash
python3 platform/bulk/build_water_county_coverage.py   # the per-county matrix + platform/docs/water-county-coverage.md
python3 platform/bulk/build_water_gaps.py              # platform/docs/water-gaps.md
python3 platform/bulk/water_freshness.py --check       # exit 1 if any store is stale
python3 platform/bulk/build_gwdb.py                    # TWDB GWDB → data/gwdb/*.parquet (then gwdb_bulk per county)
python3 platform/etl/well_depth_surface.py --county Llano
python3 platform/bulk/prepare_district_requests.py     # refresh the district letters (never sends)
```

Per-county counts of the main water records (GWDB wells, SDR wells, PWS sources, springs) are in
`30-county-status-matrix.md`; the full per-county matrix is `ref-water-county-coverage.md`.
