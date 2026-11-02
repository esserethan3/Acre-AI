# Water: the largest data stack in Acre AI

Water decides most Texas land deals — whether a lot can be platted on a well, whether a data center can get 1,500
acre-feet a year, whether a utility will serve. Acre AI holds the state's public water record from every agency that
publishes it, joins it to parcels, and keeps a strict line between **what is measured**, **what Acre estimates**, and
**what only an engineer, a district or a utility can confirm**. Sources: `platform/docs/water-coverage.md` (inventory
and acquisition queue, 2026-09-18), `water-county-coverage.md` (per county), `water-gaps.md` (what each coverage
number means, 2026-09-22), `water-evidence.md`, `water-freshness.md`, `groundwater-districts.md`,
`groundwater-permits.md`, `aquifer-geology.md`, `ccn-provider.md`, `pws-source-wells.md`, `wastewater-capacity.md`,
`wam-simulation.md`, `well-depth.md`, `precipitation-normals.md`, `reclaimed-water-request.md` (all copied into
`extended/` as `ref-*.md`) and the builders and readers in `extended/code-bulk-builders.md` and `code-etl.md`.

## How water data is organised

- **Stores**: `data/water/` (121 top-level stores plus `sdr_tech/<county>.json.gz`; 376 files, 465 MB with sidecars),
  `data/gwdb/*.parquet` (TWDB Groundwater Database, 144 MB), `data/pws/` (public water systems), `data/mag/`, and water
  polygons in `data/overlays/`.
- **Builders** (`platform/bulk/build_*.py`, ~100 of them for water) pull each source once; **parcel passes**
  (`gwdb_bulk`, `twdb_wells_bulk`, `ccn_bulk`, `gwcontext_bulk`, `wellstatus_bulk`, `districts_bulk`, `overlay_bulk`)
  stamp the fields that screens need; **render-time readers** (`platform/etl/*.py`, one per store — `aquifercondition`,
  `gwdbchem`, `sdrwell`, `districtfees`, `pwscompliance`, `wwcapacity`, …) look the rest up when a site page or memo is
  drawn, through a shared bucket grid (`pointgrid.py`) for "nearest within a radius".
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

## How water reaches a customer

- **Site Intelligence page and memo**: one sentence per finding from `platform/etl/sitelines.py`, each with its source
  and date (the `groundwater_evidence`, `water_system`, `gauge`, `rainfall`, `utilities` lines, …).
- **The water desk** (`platform/portal/waterdesk.py`): the wells drilled around a tract and what the drillers found,
  and the water available from a provider, an aquifer and the region's plan.
- **Readiness Water score** (`readiness.py`): verified facts (aquifer, district, wells, CCN, water rights, surface
  water), Acre's estimate (yield against the target volume) and what requires engineering confirmation (test well,
  district permit, State Water Plan) — **Acre never promises water**.
- **The engine's water sub-score** (`04-engine-and-scoring.md`): CCN, district, drought stage, well evidence.

## What is still a request (nothing has been sent)

`water-coverage.md` §2 lists the manual downloads and requests for a person: TWDB's pre-2000 county water use (an
asynchronous report viewer), the TCEQ Drinking Water Viewer per-system Excel export (reCAPTCHA app), SARA (login),
utility capacity and will-serve (the verification workflow prepares the questions), the sanitary-survey narratives.
Prepared letters under `records_requests/water/`: TCEQ SDWIS facility capacity, the TCEQ water utility database, the
PUCT CCN↔PWS identifiers, and **65 quote-first Public Information Act letters to groundwater districts** (`records_requests/water/districts/`)
for the permit registers and reported production no published record carries (`prepare_district_requests.py` —
"NEVER sent"; `district_fee_requests.py` lists what
still has to be asked about fees). None goes out without Ethan's go-ahead.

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
