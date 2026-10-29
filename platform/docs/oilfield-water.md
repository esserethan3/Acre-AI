# Oilfield water: what is built

The two plans this work follows are kept as written: `oilfield-water-from-held-data.md` (eight items from stores already
held) and `oilfield-water-new-sources.md` (twelve sources to acquire). This page records what each item became, where
it lives, and what is still open. It is the place to update; the plans are not.

Every row keeps the platform's rules: measured, estimated and confirm-only stay apart; permitted is not pumped; no
holder or operator is carried; Acre never promises water. Nothing here feeds the Readiness Water score.

## The rows a site now carries

| Row (`sitelines.LINES` key) | Reader | What it says | Silent when |
|---|---|---|---|
| oilfield supply wells (`oilfield_supply_wells`) | `platform/etl/oilfieldsupply.py` | drillers' reports filed for Rig Supply and Fracking Supply within 1, 2 and 5 mi: uses, years (first, last, peak, last ten), median borehole, plugging reports; the SDR technical tables joined by tracking number for depth to water while drilling and yield figures with their test kind; the county's total; the districts' own registers by their own word for the use; the district's charge on water taken out of it; what the district's own rules say about oilfield water — the rig-supply exemption, frac and production water, registration, metering, export and short-term permits — each answer with its rule (`districtoilfield.py`) | no report within 5 mi, none naming the county and no register listing an oilfield use there |
| oilfield demand (`oilfield_demand`) | `platform/etl/oilfielddemand.py` | TWDB's mining pumpage by aquifer (latest year, ten years earlier, peak), mining use split into groundwater, surface water and reuse with its share of the county's use, the 2027 plan's mining group demand and need, the MAG of the aquifers mining drew from | no driller's report filed for oilfield supply names the county (there TWDB's mining category is quarrying, and "oilfield" would misname it) |
| oilfield water quality (`oilfield_water_quality`) | `platform/etl/oilfieldquality.py` | groundwater contamination cases the Railroad Commission reported within 1 and 2 mi, counted by the brine and hydrocarbon words in what was found; TCEQ-mapped outfalls within 5 mi whose ICIS-NPDES record carries an oil and gas SIC code (1311, 1381, 1382, 1389) | neither is near and the county holds neither |
| brackish band (`brackish_band`) | `platform/etl/brackishband.py` | TWDB's slightly and moderately saline classes (1,000–9,999 mg/L): the band in the zone ladders within 5 mi with its depth and unit, the nearest laboratory analysis and log-interpreted TDS in it (kept apart by name), and a designated BGPZ under the centroid | BRACS holds nothing within 5 mi |
| disposal wells (`disposal_wells`, extended) | `platform/etl/uic.py` | the Commission's UIC records for the disposal wells within 5 mi: how many W-14 and H-1, how many active and reporting, the barrels reported in the H-10 window, and the nearest active well's permitted bbl/day, psi and interval beside what it reported — the ratio named a report against a permit, never spare capacity; and the pressure and fracture gradients those wells' latest bottom-hole pressure and step-rate tests measured | no disposal well within 5 mi |
| earthquakes (`seismicity`) | `platform/etl/seismicity.py` | earthquakes ComCat locates within 25 km (TexNet among its contributors): how many, how many since 2017, the largest and latest, how many of M3 or more, the nearest M3+ within 100 km; an absence is said | no point |
| oil and gas wellbores (`oil_gas_wellbores`) | `platform/etl/wellbores.py` | the Commission's mapped bottom spots within ½ and 1 mi, how many carry a W-3 plugging record, casing on file (and a top of cement) or neither, how many were mapped with no API number, and the nearest one's total depth | none within 1 mi |
| produced-water chemistry (`produced_water_chemistry`) | `platform/etl/producedwater.py` | the USGS produced-water samples within 10 mi by formation: count, median TDS and chloride as published, the sampled interval, the years sampled (mostly decades ago), how many fall in the 1,000–9,999 mg/L band; the nearest sample's formation, interval, TDS and how the TDS was obtained; the county's samples USGS placed only at its centroid, counted and not measured from | nothing measurable within 10 mi and none at the county's centroid |
| produced-water discharge applications (`produced_water_permits`) | `platform/etl/producedwaterpermits.py` | the pending TPDES applications to discharge treated produced water within 50 mi, nearest first, each with its status dates and the discharge route in the notice's words; one whose application states no coordinate is counted in its county | none within 50 mi and none in the county |
| seismic response area (`seismic_response_area`) | `platform/etl/seismicity.py` | inside which of RRC's three Seismic Response Areas and which ring, or how far outside the nearest one's outermost ring | more than 25 km outside every area |
| disposal-site screen (`swd_screen`) | `platform/etl/swdscreen.py` | what review a new disposal well here would meet under RRC's 2025 Permian guidelines (`data/water/rrc_swd_rules.yaml`): the county's RRC district, a Seismic Response Area ring, the earthquakes within 25 km against the guidelines' 9.08–25 km seismic-review band, what nearby disposal wells reported, and the half-mile and two-mile wellbore counts with the records each well has on file (`wellbores.py`), and that whether a well penetrates the injection interval is not answered | outside RRC Districts 7C, 8 and 8A |

Each reaches the map popup (`platform/app/index.html`), the leads export (`export_leads.py`) and the portal's water
section (`portal/app.py`). The developer presentation (`portal/present.py`) drops the oilfield rows — supply wells,
demand, water quality, produced-water chemistry — and the seismic response area and disposal-site screen, by key and
by sentence ("oilfield" is now an oil and gas word there), and keeps the brackish band and the earthquake catalogue,
which name no oil or gas subject; the band is also on the water desk and in the fact memo.

## The plan's items

| # | Item | Status |
|---|---|---|
| 1 | Oilfield supply wells | **built** — `data/water/oilfield_supply_wells.json.gz` (`build_oilfield_supply_wells.py`): 40,978 reports in 206 counties (35,147 rig, 5,831 frac; 3,844 with a plugging report). `SUPPLY_USES` left as it is. Middle Pecos's and every other published register's oilfield rows are counted by the district's own word (9,095 wells in 51 counties); the registers spell DeWitt two ways and the roll-up folds them |
| 2 | Frac-grade brackish band | **built** as its own row rather than a clause on `aquifer_geology` or `brackish_evidence`, which already run long; neutral wording so the presentation keeps it |
| 3 | Oilfield demand | **built**; shown for every county holding an oilfield supply report rather than first for RRC Districts 7C, 8 and 8A, because the report count is TWDB's own evidence of oilfield water and needs no district list |
| 4 | District rules: oilfield provisions | **built for 27 districts, reaching 90 counties.** `read_oilfield_rules.py` reads the document `fetch_district_rules.py` chose, with that script's own fetch and text extraction (a pass of its own, so the production pass is unchanged), for seven questions into `data/water/district_oilfield_passages.json` (75 districts, 72 readable), each passage with its page and the numbered heading above it. The `oilfield:` blocks in `district_rules.yaml` were then read by hand: each answer carries its rule number and the rule's own words, every quote was found verbatim in the document's text before it was written, and each block names the document's URL, sha256 and the date it was read. `districtoilfield.py` closes the supply row with them. The plan's priority list is read except Sandy Land (its rules return 403) and Gonzales County (a Dropbox page with no readable text); Jeff Davis was read from the rules bound into its 2024 plan, which name no rig-supply exemption, so the row names the statute's. Read beyond the list, by rig and frac supply reports since 2016: Santa Rita, Irion County, Mesa, Panola County, Post Oak Savannah, Pineywoods, Southeast Texas, Mid-East Texas, Brazos Valley, Pecan Valley, Rusk County, Neches and Trinity Valleys, Live Oak, Lost Pines and Fayette County. Three of those came from the district's own rules page, not the passages store: Brazos Valley's adopted rules of July 15, 2026 (the store holds its 8-8-24 hearing draft; they name no oil and gas rig-supply exemption, so the row names the statute's), Fayette County's full rules (the store holds a four-page summary for drillers) and Lost Pines' (the store holds none). Nine answer frac water in their own words: Reeves County counts fracturing as part of an active rig's work, so a frac-supply well sits inside the exemption (Rule 15.A.2.b); Starr (3.2(E)(4)), Post Oak Savannah (7.18), Live Oak (5(a)) and Brazos Valley (8.3(a)) put it under permit by name, McMullen (5(a), 15(b)(2)), Rusk County (9.3, 9.10(c)(2)) and Fayette County (9.1(a), 9.9(c)(2)) by permitting every well their exemptions do not name while treating a frac well apart from the rig-supply well; Panola only where the water leaves the district or the well is not the Railroad Commission permit holder's (3.5(b)). The other eighteen are SILENT, which is not NO. The second reading also corrected six first-pass short-term-permit answers that had been called SILENT where the rules provide one: the four-month temporary permit while a contested case is completed (Pineywoods, McMullen, Mesa), Jeff Davis County's temporary and emergency permits, Crockett County's one-time authorization and Southeast Texas' emergency authorizations. Two county-coverage columns count them (`district_oilfield_rules_read`, `district_frac_water_answered`). Permian Basin UWCD (Howard and Martin counties) is deferred |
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

## New sources built (oilfield-water-new-sources.md)

| § | Source | Status |
|---|---|---|
| 1 | RRC injection and wellbore datasets | **built for the UIC well location and H-10 tables** — `build_uic.py` → `data/water/uic_wells.json.gz` (126,780 UIC numbers; the H-10 window chosen from the data, August 2024 to July 2025 as read) — **and for the bottom-location, plugging and casing tables** — `build_rrc_wellbores.py` → `data/water/rrc_wellbores.json.gz` (1,380,544 mapped wellbores, 362,997 with no API number kept as such; 422,026 with a W-3, 646,250 with casing, 575,452 with neither), which gives the disposal-site screen its half-mile and two-mile counts and §7's wellbores within ½ and 1 mile. And for the pressure tests — `build_uic_tests.py` → `data/water/uic_tests.json` (581 bottom-hole pressure and 337 step-rate reports for 488 wells), which the disposal-wells row and the Permian screen read |
| 2 | TexNet Injection Volume Reporting Tool | **blocked here**: the host fails TLS verification from this environment and verification is not turned off; try from the `acre-work` VM |
| 3 | Earthquakes | **built** from USGS ComCat (TexNet's catalogue among its contributors) — `build_seismicity.py` → `data/water/seismicity.json.gz` (42,520 events within 25 km of Texas) |
| 4 | Seismic Response Areas | **built** from RRC's own shapefiles for all three areas — `build_sra.py` → `data/overlays/sra.geojson` — **with each area's response plan encoded** in `rrc_swd_rules.yaml` (`seismic_response_area_plans`, every value quoted, each plan hashed, no operator carried): Northern Culberson-Reeves (December 2022: no new deep well approved administratively; existing shallow wells capped by distance to the plan's 42 listed M3.5+ events, which the screen measures), Stanton (May 2022: deep disposal ended within 2 km of its seismogenic fault and capped beyond — the fault is only pictured, so no place is assigned a ring) and Gardendale (August 2023: all deep disposal shut in, the shallow curtailment lifted) |
| 5 | 2025 Permian disposal-well rules | **encoded** in `data/water/rrc_swd_rules.yaml` from the May 15, 2025 notice to operators and the Permian Basin Disposal Well Review page, each value quoted; the volume score table, the area response plans and the 2023 monitoring notices are listed as not read. The `swd_screen` row reads it; each county's RRC district comes from the Commission's own UIC records |
| 6 | FracFocus | **terms read, not pulled**: downloading is accepting FracFocus's Terms of Use, which are recorded in `data-rights.md` with the open question — its "may not be altered in any way" against the planned Texas subset and deduplication — for Ethan to decide |
| 7 | RRC wells, permits and completions (bulk) | **blocked here**: RRC's download server (mft.rrc.texas.gov) resets the connection from this environment; for the work VM |
| 8 | Produced-water chemistry (USGS PWGD v3.0) | **built** — `build_produced_water_chem.py` → `data/water/produced_water_chem.json.gz`: 18,844 Texas samples from the ScienceBase workbook (no query service). Each sample with its own coordinate is tested against the county USGS gives it, in EPSG:3083; 1,640 lie more than a mile outside it (a median 23.8 mi, nearly all marked approximate) and, like the 2,797 centroid placements, are kept and counted but never measured from — 14,402 are. The release carries no censoring flag in these columns, so values are kept as published. Rendered on the `produced_water_chemistry` row |
| 10 | Produced-water discharge and land-application permits | **built for pending discharge applications** — `build_produced_water_permits.py` → `data/water/produced_water_permits.json`: of TCEQ's 1,314 pending TPDES applications, the 91 industrial ones west of the 98th meridian or named with an oilfield word had their notice packages read, and 7 are confirmed as produced water by their own words: the four in Reeves the plan named, a second Solaris facility in Culberson (WQ0005474000) the plan did not, Pioneer Water Management's Hutt Ranch desalination plant in Midland County (WQ0005505000), and CMR Energy's Comanche Ranch in Maverick County (WQ0005372000, technically complete, its outfalls under 40 CFR 435 Subpart E). Harbor Island's desalination plant was a candidate and is not: its 'produced water' is desalinated seawater. No applicant or facility name is kept. Land application (moving to TCEQ under SB 1145, rules targeted for 2027) has no list to read yet; issued oil and gas discharge permits reach the water-quality row through the O&G-coded outfalls |

## Still to do

- **Held-data item 4, the next districts**: by rig and frac supply reports since 2016, among districts whose passages
  mention a rig or frac well: Bluebonnet, Lower Trinity, Duval County, Goliad County, Terrell County, Brazoria County,
  Coastal Bend, Brewster County, Colorado County and Coastal Plains; Lone Wolf once its rules are fetched; Permian Basin
  UWCD when it is taken up; a person opens Sandy Land's and Gonzales County's rules once.
- **New sources** (`oilfield-water-new-sources.md`): RRC's permits and spuds (§7) for the forward look at demand; FracFocus once Ethan decides on its
  terms (`data-rights.md`); RRC bulk wells and permits (RRC's download server resets the connection from here); TCEQ's land-application permits once its SB 1145 rules take
  effect. The large pulls suit the `acre-work` VM
  (`platform/docs/google-cloud.md`) once it is connected.
- **The oilfield lens** proposed at the end of the new-sources plan, which would combine these rows; it stays out of
  the Readiness Water score.

## What the new-sources routes look like (checked 2026-10-29; the UIC tables, earthquakes and SRAs since built, above)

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
