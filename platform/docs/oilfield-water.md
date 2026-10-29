# Oilfield water: what is built

The two plans this work follows are kept as written: `oilfield-water-from-held-data.md` (eight items from stores already
held) and `oilfield-water-new-sources.md` (twelve sources to acquire). This page records what each item became, where
it lives, and what is still open. It is the place to update; the plans are not.

Every row keeps the platform's rules: measured, estimated and confirm-only stay apart; permitted is not pumped; no
holder or operator is carried; Acre never promises water. Nothing here feeds the Readiness Water score.

## The rows a site now carries

| Row (`sitelines.LINES` key) | Reader | What it says | Silent when |
|---|---|---|---|
| oilfield supply wells (`oilfield_supply_wells`) | `platform/etl/oilfieldsupply.py` | drillers' reports filed for Rig Supply and Fracking Supply within 1, 2 and 5 mi: uses, years (first, last, peak, last ten), median borehole, plugging reports; the SDR technical tables joined by tracking number for depth to water while drilling and yield figures with their test kind; the county's total; the districts' own registers by their own word for the use; the district's charge on water taken out of it | no report within 5 mi, none naming the county and no register listing an oilfield use there |
| oilfield demand (`oilfield_demand`) | `platform/etl/oilfielddemand.py` | TWDB's mining pumpage by aquifer (latest year, ten years earlier, peak), mining use split into groundwater, surface water and reuse with its share of the county's use, the 2027 plan's mining group demand and need, the MAG of the aquifers mining drew from | no driller's report filed for oilfield supply names the county (there TWDB's mining category is quarrying, and "oilfield" would misname it) |
| oilfield water quality (`oilfield_water_quality`) | `platform/etl/oilfieldquality.py` | groundwater contamination cases the Railroad Commission reported within 1 and 2 mi, counted by the brine and hydrocarbon words in what was found; TCEQ-mapped outfalls within 5 mi whose ICIS-NPDES record carries an oil and gas SIC code (1311, 1381, 1382, 1389) | neither is near and the county holds neither |
| brackish band (`brackish_band`) | `platform/etl/brackishband.py` | TWDB's slightly and moderately saline classes (1,000–9,999 mg/L): the band in the zone ladders within 5 mi with its depth and unit, the nearest laboratory analysis and log-interpreted TDS in it (kept apart by name), and a designated BGPZ under the centroid | BRACS holds nothing within 5 mi |

Each reaches the map popup (`platform/app/index.html`), the leads export (`export_leads.py`) and the portal's water
section (`portal/app.py`). The developer presentation (`portal/present.py`) drops the three oilfield rows by key and
by sentence ("oilfield" is now an oil and gas word there) and keeps the brackish band, which names no oil or gas
subject; the band is also on the water desk and in the fact memo.

## The plan's items

| # | Item | Status |
|---|---|---|
| 1 | Oilfield supply wells | **built** — `data/water/oilfield_supply_wells.json.gz` (`build_oilfield_supply_wells.py`): 40,978 reports in 206 counties (35,147 rig, 5,831 frac; 3,844 with a plugging report). `SUPPLY_USES` left as it is. Middle Pecos's and every other published register's oilfield rows are counted by the district's own word (9,095 wells in 51 counties); the registers spell DeWitt two ways and the roll-up folds them |
| 2 | Frac-grade brackish band | **built** as its own row rather than a clause on `aquifer_geology` or `brackish_evidence`, which already run long; neutral wording so the presentation keeps it |
| 3 | Oilfield demand | **built**; shown for every county holding an oilfield supply report rather than first for RRC Districts 7C, 8 and 8A, because the report count is TWDB's own evidence of oilfield water and needs no district list |
| 4 | District rules: oilfield provisions | **open** — new questions for `fetch_district_rules.py` and hand-encoded `oilfield:` blocks for the priority districts; SILENT is not NO |
| 5 | Export charges | **built** on the supply row: a published schedule's export rate first (`districtfees.export_rates`), else the rules' own finding from `district_fees.json` — its first render-time reader — with ADOPTED / DISCRETIONARY (the rules' own MAY) / CEILING kept apart and an unclassified figure never printed. Bee and McMullen read $0.025 per thousand gallons on transported water; Panola's schedule $0.20 per 1,000 gallons |
| 6 | Oilfield contamination cases | **built** on the water-quality row, not as a clause on `gw_contamination`: a Railroad Commission clause there would make the presentation drop the TCEQ cases with it |
| 7 | Oil and gas discharge permits | **built** — the extract held no SIC code, so `build_npdes_sics.py` reads ECHO's `NPDES_SICS.csv` by HTTP range from the same zip: 774 Texas permits carry an oil and gas code; 38 TCEQ-mapped outfalls under 14 of them, in 9 counties. Feeds the permit watch list (new sources §10) once that exists |
| 8 | Bookkeeping | **done** — `gaps.yaml` declarations for seven new coverage columns, `freshness.yaml` cadences for both stores, `RUN.md` lines for both builders, rows in `water-coverage.md`, and the "Reading the gaps" paragraph of `water-county-coverage.md` now says from the matrix which of the thinnest counties hold oilfield water records (7 of the 10) |

## A fix found on the way

A parcel carries the GCD layer's short district name (`parcel.gcd` = "McMullen GCD"); the fee, board-order and
provider-cost stores are keyed by the district's own name ("McMullen Groundwater Conservation District"). The three
readers compared the two and matched nothing for a real parcel, so the groundwater row never showed a district's fee
schedule or Barton Springs/Edwards Aquifer CD's interim permitting order. `platform/etl/gcdnames.py` pairs the names
by the layer's own row (SHORTNAM and DISTNAME) and by writing out the suffixes SHORTNAM abbreviates; all 71 rules
districts, all 25 schedule districts and the one recorded order now resolve, one to one. No partial match was added.

## Still to do

- **Held-data item 4**: the district rules' oilfield provisions (above).
- **New sources** (`oilfield-water-new-sources.md`): RRC UIC, H-10, casing and plugging through the Texas Open Data
  Portal; TexNet seismicity and the Seismic Response Areas; the 2025 Permian disposal rules as a screen; FracFocus
  (its terms read and recorded first); RRC bulk wells and permits; USGS produced-water chemistry; the TCEQ
  produced-water permit watch list. The large pulls suit the `acre-work` VM (`platform/docs/google-cloud.md`) once it
  is connected.
- **The oilfield lens** proposed at the end of the new-sources plan, which would combine these rows; it stays out of
  the Readiness Water score.

## What the new-sources routes look like (checked 2026-10-29, nothing pulled yet)

- **RRC datasets: the host is data.texas.gov.** The ids in data.gov's harvest answer there (`/api/views/<id>.json`, SODA
  at `/resource/<id>.json`, no login); data.austintexas.gov only redirects. The older copies (`t9ai-tqhm`,
  `8nns-qz94`) answer 404 on both hosts, so there is no choice to make. Rows and last update: UIC well location `givw-z9t4` 126,780
  (2026-10-27, permit parameters and NAD83 coordinates); H-10 monitoring `qq2j-f2zm` 21,143,785 (2026-10-20 — pull
  the last months by SoQL aggregation per UIC number, not the whole table); wellbore casing `u9m4-xnh6` 2,414,224;
  wellbore plugging `wfzn-9fje` 1,680,718; well bottom location `uumf-5r4y` 1,397,402. The UIC location table carries
  `operator_number` and `lease_name`; the contamination store's precedent is to drop operators, so those two are not
  kept. The casing table has no casing-type column, so the surface string has to be identified another way before
  any usable-water bound is printed.
- **Seismic Response Areas: RRC publishes shapefiles for all three**, not only Northern Culberson-Reeves. The
  Seismicity Response page links `shapefiles-of-the-ncr-sra-dec-2022.zip` (4.5, 9, 15 and 25 km revised boundaries),
  `shapefiles-gardendale-sra-12-18-2022.zip` (the same four rings) and `stanton-sra-shapefiles.zip` (4.5 and 9 km
  only, older than the 2024 Stanton plan update, whose map is a PDF). Nothing needs digitising; Stanton's age is
  stated with it.
- **Earthquakes: use USGS ComCat.** TexNet's own hosts (`catalog.texnet.beg.utexas.edu`,
  `injection.texnet.beg.utexas.edu`) fail TLS verification from this environment, and verification is not turned
  off. ComCat carries TexNet's catalog as `catalog=tx`: 41,134 events since 2017 inside a Texas bounding box, 38,175
  of them below M2.5, so the small events are there. A query returns at most 20,000 events, so the pull pages by
  time. The TexNet injection tool's export stays unverified for the same reason.
