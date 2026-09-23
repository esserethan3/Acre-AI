# Evidence register — every number the meeting may hear, with its definition and how to reproduce it

Prepared 2026-09-23 for the 2026-09-24 workshop. Every figure below was read from a store or measured on this
machine on 2026-09-23; the reproduction command is the source of truth, the number here is a copy. Where a
figure is a *count of records held* it is not a claim about the water, the parcel or the market — the
"limits" column says what the number is not.

## A. The index the product screens

| Claim | Definition and calculation | Source | Geography and period | Limits | Reproduce |
|---|---|---|---|---|---|
| **12,461,694 parcels** | rows across the county Parquet files of the criteria index (one row per appraisal-roll account with a centroid) | `cad_local/index/.meta.json`, written by the index builder | 253 of 254 Texas counties; rolls as loaded 2026-09-15 to 2026-09-22 (`latest` in the meta) | not a count of tracts of land: improvement-only accounts and condominium units are accounts too; 1,532 accounts carry acreage exactly 0.0 (half are improvement-only, the rest unevidenced) and 3,226 sit outside their filed county's boundary (provenance, not reassigned) — both listed by the launch gate as advisories | `curl -s http://127.0.0.1:8300/health` → `index.parcels`, `index.counties`, `index.fields` |
| **253 counties** | county files present in the index | same | **Donley County is absent**: its parcel geometry could not be obtained by either public route (task record 230) | a search naming Donley returns nothing qualified, not an error | `ls cad_local/index/*.parquet \| wc -l` |
| **401 fields per parcel** | columns in the index schema (power, water, development, transportation, commercial, ownership signals) | same | statewide | a field present in the schema is not a field measured on every parcel — each site page prints "% of inputs measured" | `python3 -c "import json;print(len(json.load(open('cad_local/index/.meta.json'))['fields']))"` |

## B. The water estate (the stores the water lines read)

| Claim | Definition | Source and build date | Coverage | Limits (what it is not) | Reproduce |
|---|---|---|---|---|---|
| **292,027 wells on district registers, 29 districts** | rows on the groundwater districts' OWN published well registers and monitoring inventories (`meta.wells`; the store's 292,050 rows include 23 rain gauges kept apart) | `data/water/district_well_registers.json.gz`, built and retrieved 2026-09-22 from public ArcGIS services and district files | 29 districts, 129 counties hold a register well | a register says which wells and what for — no permitted volume, no pumping, no yield; owners, addresses, parcel ids and district well ids are dropped at the row; ~70 authorities publish no register and four services have no public page (listed as not read) | `python3 -c "import gzip,json;m=json.load(gzip.open('data/water/district_well_registers.json.gz','rt'))['meta'];print(m['wells'],len(m['districts']),m['rows'])"` |
| **7,917 wells with district water-level histories, 38,255 readings, 16 districts** | measured depths to water at district monitor wells, year medians with every dated reading kept where the source gives it | `data/water/district_water_levels.json`, built 2026-09-22 from the districts' own layers, reports, workbooks and sheets | 16 districts | a level at one well on one day is not a yield, not pumping, not a permit; a change at a well is not a change at any parcel; a district with no readings here has NOT been shown to lack water | `python3 -c "import json;m=json.load(open('data/water/district_water_levels.json'))['meta'];print(m['wells'],m['readings'],len(m['districts']))"` |
| **1,233 district production observations, 12 districts, 40 restatements** | figures the districts print in their own annual and water-use reports (permitted totals, reported production, by district/zone/county/aquifer as printed), a year printed twice compared and both kept | `data/water/district_production.json`, built 2026-09-22 | 12 districts | reported production is not any parcel's share, not water available to a buyer, not sustainable yield; a permitted volume is not a pumped one; county rows are the district's part of the county, never the county's whole | `python3 -c "import json;m=json.load(open('data/water/district_production.json'))['meta'];print(m['districts'],m['observations'],m['restatements'])"` |
| **5 districts' own DFC tracking** | the district's year-by-year tracking of its desired future condition, as it publishes it (Headwaters, North Plains, Clearwater, Wintergarden, Panhandle) | `data/water/dfc_district_tracking.json`, built 2026-09-22 | 20 counties (Hutchinson under two districts) | a district's tracking is not a parcel-level compliance determination; adopted DFC, modeled available groundwater (MAG), reported production, permitted totals and the district's own "available" figure are kept apart and must not be compared across definitions or reference periods | `python3 -c "import json;m=json.load(open('data/water/dfc_district_tracking.json'))['meta'];print(m['districts'],m['publisher'])"` |
| **111 water datasets in the county matrix, 254 counties** | datasets with a per-county record count in the coverage matrix | `data/water/county_coverage.json`, built 2026-09-22; `platform/docs/water-gaps.md` | 254 counties | a zero is an absence of records, never a finding about water; a statewide dataset is statewide by construction, a district dataset covers the district's counties only — the matrix must not be read as "111 layers statewide" | `python3 -c "import json;m=json.load(open('data/water/county_coverage.json'))['meta'];print(m['counties'],len(m['datasets']))"` |
| **64 district request letters prepared, 0 sent** | one quote-first letter per authority whose permit register or volumes are not public, reconciled against what public services have since supplied (26 ready to send, 15 need a human look, 6 need a contact route, 17 narrowed) | `records_requests/water/DISPATCH_MANIFEST.md` and `records_requests/water/districts/` | 64 authorities | nothing has been sent; the portal has no mailer; a prepared letter is not a data source | `ls records_requests/water/districts \| wc -l` |
| **42 district fee requests prepared, 0 sent** | the question that would establish a production fee, for districts whose rules and site state none | `data/water/district_fee_requests.json` (prepared 2026-09-17) | 175 counties covered, 25 districts need none | holds no rate for any district | `python3 -c "import json;print(json.load(open('data/water/district_fee_requests.json'))['meta'])"` |

## C. The three demonstration properties (scored for: master-planned residential, 10 MW, 800 acre-ft/yr, 100–600 acres)

The score is the engine's weighted mean of six component scores over the components it could measure, with the
weights of the stated use (residential: development 25%, commercial 25%, water 22%, transportation 15%,
power 8%, land 5%). "Inputs measured" is the weighted share of inputs the engine found a value for; it is
reported separately from the score and is not part of it. LIKELY GO / INVESTIGATE / LIKELY NO-GO is the
verdict rule in `readiness.py` (`verdict()`), printed with its reason on every page.

| Property | Acre score | Verdict | Inputs measured | Why it is in the demo | Reproduce |
|---|---|---|---|---|---|
| Comal County **740306006801** — 100.7 ac, New Braunfels ETJ, Crystal Clear SUD water CCN, Comal Trinity GCD / Edwards Aquifer Authority | 76 | LIKELY GO | 93% | strong coverage: every component measured at 45 or better; SFHA 2–3%, no floodway mapped; utility water certificated | `GET /api/site/Comal/740306006801?use=residential&load_mw=10&water_afy=800&acres_min=100&acres_max=600` |
| Comal County **740206013027** — 146.0 ac, Bulverde ETJ, SJWTX water CCN, Comal Trinity GCD | 48 | LIKELY NO-GO | 89% | a material, source-supported constraint: 100% of the parcel in the FEMA 1% floodplain and 69% in the regulatory floodway (NFHL), so development scores 0 | same route with `740206013027` |
| Kendall County **1-0576-0003-0020** — 150.4 ac, unincorporated, no water or sewer CCN, Cow Creek GCD | 54 | INVESTIGATE | 86% | one verified constraint and a meaningful evidence gap: Cow Creek GCD's rules cap production at 0.7 acre-ft per contiguous acre a year (VERIFIED, rules effective 2026-07-13) — 105 acre-ft/yr on 150 acres against the 800 asked; no certificated water provider, 0 supply wells on record within the search radius, no TWDB observation well within 2 mi ("not evidence about the water"), nearest mapped public road 2.0 mi from the centroid (legal access unverified) — the page says what is unknown instead of scoring it as absent | same route with `Kendall/1-0576-0003-0020` |

The scores above were read on 2026-09-23 from the running portal; the same figures appear on the site page,
the compare table, the CSV export and the acquisition memo (checked in the rehearsal, see `runbook.md`).

## D. The demonstration search

Text: *"100 to 600 acres in Comal County for a master-planned residential community, outside city limits,
water CCN, minimal floodplain"*. The parser's chips read: use master-planned residential · 100–600 acres ·
outside city limits · water service area (CCN) · Comal County. "Minimal floodplain" is not a parsed
criterion — it is neither applied nor listed as ignored; the floodplain share is scored, not filtered.
The funnel the page prints is: parcels analysed 12,461,694 → meet the hard requirements (the chips) →
qualified (readiness ≥ 55 and no NO-GO) → Tier 1. On 2026-09-23 this query read: analysed 12,461,694 ·
matched 296 · qualified 249 · Tier 1 24 (search 2.3 s first run, 0.2 s repeated). The counts are the funnel
at the moment of the search and change with the index. The API's `limit` (default 15,000) is the number of
matched parcels read against the engine, not the number of rows returned: a caller who passes a small limit
scores only that many matched parcels and the page says so in its note ("the hard requirements matched N
parcels and L were read"). The portal uses the default.

## E. Timings on this machine (sample sizes stated)

Definitions. **Cold start**: a new `python3 platform/portal/app.py` process on a host whose page cache already holds
the index files (this machine, 2026-09-23, load average 0.6–2.3 from other work). **Ready**: `/health` reports
`parcel_ready: true` — the index warm AND every site line's stores loaded (`stores_warm: warm`). **First look**: the
first request for a parcel in a county no request has touched in this process. **Repeat**: the same parcel again.
Times are the HTTP round trip of `GET /api/site/{county}/{apn}?use=residential&load_mw=10&water_afy=800&acres_min=100&acres_max=600`
from a local client (`scratchpad/bench_start.py`, `bench_flow.py`); they are single samples unless stated.

| Measurement | Before (38ba7a0) | After (this release) | Sample |
|---|---|---|---|
| Start to first `/health` answer | 1.5 s | 1.4–1.5 s | 3 cold starts |
| Start to index warm | 3.0 s | 3.0 s | 3 |
| Start to `parcel_ready` (stores loaded) | not reported — `/health` said ready while the stores were cold | 30.4–30.8 s | 3 |
| First Comal parcel (740306006801), after ready | 13.95 s (23.6 s in a fresh process before any warm-up) | 1.94–2.47 s | 2 |
| Comal 740206013027, first look | 1.04 s | 0.48–0.52 s | 2 |
| Kendall 1-0576-0003-0020, first look | 3.38 s | 0.61–0.63 s | 2 |
| Repeat look, any of the three | 0.3–4.9 s | 0.23–0.39 s | 5 |
| Other counties, first look with no search before it (Hays, Bexar, Bell, Travis, Guadalupe, Kerr, Williamson) | 3.4–6.5 s (Hays, Bexar) | 0.53–4.32 s (Travis 4.32, Bexar 3.39, Williamson 1.63, Bell 1.09, Hays 0.84, Guadalupe 0.84, Kerr 0.53) | 1 each |
| A search, then its top three results opened (Travis, Bexar, Williamson searches) | — | search 3.8–4.7 s; opened results 0.37–2.88 s (county stores warmed in the background by the search) | 3 searches, 9 opens |

What changed: county_rules.yaml parsed once per file version, not per county (was 7.3 s per new county); the
drillers'-report search reads the shards its 2-mile circle can reach (was 18 county files for one Comal parcel,
5.8 s); the index row is read from the county's own Parquet file (0.2–0.3 s, was 1.5–3.1 s); every site line's stores
and the rule files load before `/health` says `parcel_ready`; a search warms its result counties in the background.
Targets from the gap prompt: useful content ~3 s, full page ~8 s — met for every parcel measured after ready; not
met during the 30 s warm-up (the page shows "Reading … N s so far" and a report waits for the warm-up, capped at 180 s).
Not measured: the presenter's laptop; a host whose page cache does not hold the index (the first cold boot of this
container took 476 s to warm the index); browser paint times after this release (§ F).

Rule for the room: start the portal at least two minutes before the meeting and wait for `parcel_ready: true`
(`curl -s http://127.0.0.1:8300/health`), then open each demo property once.

## F. Release verification

The demonstrated build is the tip of branch `claude/real-estate-scoring-platform-ncahlg` at the time of
the meeting (`git log -1 --format=%H` on the demo machine; the handoff message names the commit and the CI
run). Gates run on that commit: `sh platform/checks.sh` (syntax, ETL suite, map-build suite, app smoke,
engine regression, tax-delinquency suite, portal suite, tenancy suite, portal browser smoke) and the remote
CI workflow on the pushed commit. The quick launch gate says NOT LAUNCH READY on this machine for one
reason — 0.5 GB of disk headroom on a fixed per-session allowance — and four advisories that do not block
(see `runbook.md`, "known limitations").
