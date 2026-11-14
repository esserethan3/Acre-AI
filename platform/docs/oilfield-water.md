# Oilfield water: what is built

The two plans this work follows are kept as written: `oilfield-water-from-held-data.md` (eight items from stores already
held) and `oilfield-water-new-sources.md` (twelve sources to acquire). This page records what each item became, where
it lives, and what is still open. It is the place to update; the plans are not.

Every row keeps the platform's rules: measured, estimated and confirm-only stay apart; permitted is not pumped; no
holder or operator is carried; Acre never promises water. Nothing here feeds the Readiness Water score.

## Decisions (Ethan, 2026-10-29)

The four decisions the next-steps plan asked for (its section 4), as answered:

| Question | Decision | Where it shows |
|---|---|---|
| FracFocus's "may not be altered" terms | **Option A: accept the terms.** The download is kept byte for byte with its sha256 as the source of record, and Texas-only, de-duplicated figures are built from it as a separate dataset credited to FracFocus; no filtered row is presented as FracFocus's own | `data-rights.md`; `build_fracfocus.py`; new sources §6 below |
| CI minutes | **Trim the workflows now, a self-hosted runner on the `acre-work` VM later.** The trimmed workflows were committed after their diff was shown. The runner was dropped in round 3 (2026-10-30): CI runs on GitHub's runners within Ethan's Actions budget | next-steps step 2 |
| The oilfield lens | **Build it after steps 5–8**, kept out of the Readiness Water score | the lens section below |
| Martin County | **Resumed for the step 8 golden-parcel test at Stanton only.** All other Martin County work, Permian Basin UWCD's rules and the title tracer stay paused. *Later:* the rest resumed for the proof of concept on 2026-11-11, once the statewide layers were on `main` (#112); the title tracer stays paused | the golden parcels and §12 below |

## Decisions, round 2 (Ethan, 2026-10-30)

The calls the round-2 plan (`oilfield-water-next-steps-2`, its section 3) asked for, as answered:

| Question | Decision | Where it shows |
|---|---|---|
| The FracFocus download | **Ethan downloaded it** in a browser, which accepts FracFocus's terms (option A above): `FracFocusCSV.zip`, the SQL Server copy `fracfocusdata.zip`, and the two non-oil-and-gas zips, which hold only their readmes. He put them in his Google Drive and **turns on link sharing for `FracFocusCSV.zip` alone** so this session can fetch it, then sets it back to Restricted. The SQL Server copy is not needed | §6 below |
| The 32 frac letters and Duval's | **Reword every letter to ask only for existing records, and ready the oil set**: a send checklist for the eight districts with the most frac-supply reports (Santa Rita, Glasscock, Mesa, Wintergarden, Middle Pecos, Evergreen, Irion County, Pecan Valley) and Duval. The other 24 are held. Nothing is sent until Ethan says so | `records_requests/water/DISPATCH_MANIFEST.md`, the oil set |
| CI | **Add a payment method and a small Actions budget** (Ethan, in GitHub's billing settings), so jobs run again now. Until a run is green, the full local run (`platform/checks.sh`) is the gate | `.github/workflows/tests.yml` |
| Stanton's daily-injection row | **Hand-check it** under the Stanton golden-parcel exception | the golden parcels below |
| Martin County otherwise | **Stays paused**: Permian Basin UWCD's rules and the title tracer. *Later:* Martin County's work resumed for the proof of concept on 2026-11-11 (#112), and Permian Basin UWCD's rules were read on 2026-11-13; the title tracer stays paused | §12 below |

## Round 3: no Google Cloud, no Google Drive (2026-10-30)

The round-3 plan (`oilfield-water-next-steps-3`) takes Google out of this work. As of 2026-10-30:

- **Nothing in the oilfield work runs on or reads from Google.**
  - The `acre-work` VM's tasks move to Claude Code on Ethan's own computer, in a clone of the repo. That covers RRC's
    bulk files (step 27): §7's drilling permits and spud dates, §9's Full Wellbore protection depths and the W-10/G-10
    test water. It also covers the monthly FracFocus download (step 28). RRC's bulk server drops this environment's
    connection, and FracFocus's file host refuses it.
  - Refreshes run as GitHub Actions (step 26), not on a VM.
  - The self-hosted runner is dropped. CI runs on GitHub's runners within Ethan's Actions budget, and
    `.github/workflows/tests.yml` no longer reads a runner variable.
- **FracFocus's source of record is the zip on Ethan's computer**, by its sha256. For the download of 2026-10-29 that is
  443,443,982 bytes, `ce944d6e…74095c`. The copy this session read is temporary, and no Drive copy or link is a source.
- **Drive links and file ids.** None of Ethan's is in the repo. Every tracked file was searched for `drive.google.com`,
  `drive.usercontent.google.com`, `docs.google.com` and the shared file's id, compressed stores included. The FracFocus
  store's meta never carried a link; its provenance is the sha256. The search does find three districts' own documents,
  which the districts publish on Google Drive:

  | District | Documents | Where the links are |
  |---|---|---|
  | Mesa UWCD | its rules, the document its oilfield block was read from (sha256 `e03c7a19…`) | `district_rules.yaml` (twice), `district_rule_docs.json`, `district_rule_passages.json`, `district_oilfield_passages.json`, `district_request_queue.json`, `groundwater-districts.md` |
  | Guadalupe County GCD | its rules, its management plan and a proposed rule change | `district_rules.yaml`, `district_fees.json`, `district_rule_docs.json`, `district_rule_passages.json`, `district_oilfield_passages.json`, `groundwater-districts.md` |
  | North Plains GCD | its 2023 and 2024 annual reports and its management plan | `npgcd_reports.py`, `district_production.json` (13), `dfc_district_tracking.json` (2), `district_rule_docs.json` |

  `build_district_rule_docs.py` and `fetch_district_fee_docs.py` resolve a Drive viewer link to its file, and the ETL
  suite tests that with made-up ids. **These links are left in place for Ethan's decision.** They are the addresses those
  districts publish at, each beside the document's sha256, in stores other parts of the platform read. Removing them
  loses where the documents live. And the round-3 rule against fetching from Drive links would stop a re-read of Mesa's
  rules, and of Guadalupe County's, which is on the next-districts list, unless those documents come another way.
- **Other Google Cloud in the repo, listed and left alone:**
  - `platform/docs/google-cloud.md`: the project and the `acre-work` machine, meant for the county files, the long jobs
    and backups. Its self-hosted-runner item is marked dropped.
  - `deploy/workbox_setup.sh`: that machine's setup.
  - `platform/etl/gcp_startup.sh` with `platform/docs/martin-archive.md`: the Martin archive's OCR run, paused with
    Martin County.

## The rows a site now carries

| Row (`sitelines.LINES` key) | Reader | What it says | Silent when |
|---|---|---|---|
| oilfield supply wells (`oilfield_supply_wells`) | `platform/etl/oilfieldsupply.py` | drillers' reports filed for Rig Supply and Fracking Supply within 1, 2 and 5 mi: uses, years (first, last, peak, last ten), median borehole, plugging reports; the SDR technical tables joined by tracking number for depth to water while drilling and yield figures with their test kind; the county's total; the districts' own registers by their own word for the use; the district's charge on water taken out of it; what the district's own rules say about oilfield water — the rig-supply exemption, frac and production water, registration, metering, export and short-term permits — each answer with its rule (`districtoilfield.py`) | no report within 5 mi, none naming the county and no register listing an oilfield use there |
| oilfield demand (`oilfield_demand`) | `platform/etl/oilfielddemand.py` | TWDB's mining pumpage by aquifer (latest year, ten years earlier, peak), mining use split into groundwater, surface water and reuse with its share of the county's use, the 2027 plan's mining group demand and need, the MAG of the aquifers mining drew from | no driller's report filed for oilfield supply names the county (there TWDB's mining category is quarrying, and "oilfield" would misname it) |
| frac jobs (`frac_activity`) | `platform/etl/fracfocus.py` | the hydraulic fracturing jobs disclosed to FracFocus within 5 and 10 mi, by year of the job's end, the base water they disclosed in acre-feet and the median a job, how many state no volume (so the acre-feet are a floor), the jobs whose copies disagree on the volume, where the water came from as the jobs on FracFocus's 4.0 form state it (each category's share by volume), the latest job, and the county's jobs not measured from (more than a mile outside both the county filed and the county the API number codes); credited to FracFocus and dated by the download (`data/water/fracfocus_tx.json.gz`, built by `build_fracfocus.py` from the zip kept unaltered as the source of record) | no job within 10 mi |
| oilfield water quality (`oilfield_water_quality`) | `platform/etl/oilfieldquality.py` | groundwater contamination cases the Railroad Commission reported within 1 and 2 mi, counted by the brine and hydrocarbon words in what was found; TCEQ-mapped outfalls within 5 mi whose ICIS-NPDES record carries an oil and gas SIC code (1311, 1381, 1382, 1389) | neither is near and the county holds neither |
| brackish band (`brackish_band`) | `platform/etl/brackishband.py` | TWDB's slightly and moderately saline classes (1,000–9,999 mg/L): the band in the zone ladders within 5 mi with its depth and unit, the nearest laboratory analysis and log-interpreted TDS in it (kept apart by name), and a designated BGPZ under the centroid | BRACS holds nothing within 5 mi |
| disposal wells (`disposal_wells`, extended) | `platform/etl/uic.py` | the Commission's UIC records for the disposal wells within 5 mi: how many W-14 and H-1, how many active and reporting, the barrels reported in the H-10 window, and the nearest active well's permitted bbl/day, psi and interval beside what it reported — the ratio named a report against a permit, never spare capacity; and the pressure and fracture gradients those wells' latest bottom-hole pressure and step-rate tests measured | no disposal well within 5 mi |
| daily injection (`daily_injection`) | `platform/etl/texnetinjection.py` | the disposal wells within 5 mi that report daily volume and pressure to the Railroad Commission through TexNet (`data/water/texnet_injection.json.gz`, `build_texnet_injection.py`): how many reported in the last twelve full months and with a volume, the barrels in all; the nearest one's days, barrels, median and largest daily volume, its daily maximum pressure and how that median moved between the window's halves; then those figures set against the well's UIC permit in the Commission's records (`uic.permit`, by UIC number, else API number): the median and largest daily volume against the daily volume it allows, the median and largest daily maximum pressure against the surface pressure it allows — what operators reported, which TexNet does not verify, a ratio to a permitted limit and never spare capacity, and only the wells RRC's December 2023 notice brings in; a day at 32,767, 32,768 or 65,535 bbl is named apart as a possible capped entry, never counted over the permit | no TexNet well within 5 mi |
| earthquakes (`seismicity`) | `platform/etl/seismicity.py` | earthquakes ComCat locates within 25 km (TexNet among its contributors): how many, how many since 2017, the largest and latest, how many of M3 or more, the nearest M3+ within 100 km; an absence is said | no point |
| oil and gas wellbores (`oil_gas_wellbores`) | `platform/etl/wellbores.py` | the Commission's mapped bottom spots within ½ and 1 mi, how many carry a W-3 plugging record, casing on file (and a top of cement) or neither, how many were mapped with no API number, and the nearest one's total depth | none within 1 mi |
| orphan wells (`orphan_wells`) | `platform/etl/orphanwells.py` | the wells on the Railroad Commission's monthly orphan list (`data/water/orphan_wells.json.gz`, `build_orphan_wells.py`, round 4): the nearest by API number with RRC's count of months and any W-3 plugging report on file for it, how many lie within 1, 2 and 5 mi, how many the list places in the county, and the list's own definition; a listed well is not one found leaking or scheduled for plugging | never: an absence within 5 mi is said as one, so only without a point or the store |
| usable-water bound (`usable_water_bound`) | `platform/etl/surfacecasing.py` | the surface-casing shoes of the oil and gas wells completed since 2014 within 2 mi (`data/water/surface_casing.json.gz`): how many and when, the median shoe with the middle 80% and the range, the nearest, and Statewide Rule 13's reading — the protection depth between shoe − 200 ft and the shoe for the median well, no deeper than the shallowest shoe where it stands, and a note when the shoes span more than the rule's 200 ft; worded as "a bound from Statewide Rule 13, not a Groundwater Advisory Unit determination" | no well completed since 2014 with a readable surface string lies within 2 mi |
| produced-water chemistry (`produced_water_chemistry`) | `platform/etl/producedwater.py` | the USGS produced-water samples within 10 mi by formation: count, median TDS and chloride as published, the sampled interval, the years sampled (mostly decades ago), how many fall in the 1,000–9,999 mg/L band; the nearest sample's formation, interval, TDS and how the TDS was obtained; the county's samples USGS placed only at its centroid, counted and not measured from | nothing measurable within 10 mi and none at the county's centroid |
| produced-water discharge applications (`produced_water_permits`) | `platform/etl/producedwaterpermits.py` | the pending TPDES applications to discharge treated produced water within 50 mi, nearest first, each with its status dates and the discharge route in the notice's words; one whose application states no coordinate is counted in its county | none within 50 mi and none in the county |
| seismic response area (`seismic_response_area`) | `platform/etl/seismicity.py` | inside which of RRC's three Seismic Response Areas and which ring, or how far outside the nearest one's outermost ring | more than 25 km outside every area |
| disposal-site screen (`swd_screen`) | `platform/etl/swdscreen.py` | what review a new disposal well here would meet under RRC's 2025 Permian guidelines (`data/water/rrc_swd_rules.yaml`): the county's RRC district, a Seismic Response Area ring, the earthquakes within 25 km against the guidelines' 9.08–25 km seismic-review band, what nearby disposal wells reported, and the half-mile and two-mile wellbore counts with the records each well has on file (`wellbores.py`), and that whether a well penetrates the injection interval is not answered | outside RRC Districts 7C, 8 and 8A |

Each reaches the map popup (`platform/app/index.html`), the leads export (`export_leads.py`) and the portal's water
section (`portal/app.py`). The developer presentation (`portal/present.py`) drops the oilfield rows — supply wells,
demand, frac jobs, daily injection, water quality, produced-water chemistry, produced-water discharge applications, oil and gas wellbores, orphan wells, the
usable-water bound — and the seismic response area and disposal-site screen, by key and by sentence ("oilfield" is now an oil and gas word
there), and keeps the brackish band and the earthquake catalogue, which name no oil or gas subject; the band is also
on the water desk and in the fact memo.

## The plan's items

| # | Item | Status |
|---|---|---|
| 1 | Oilfield supply wells | **built** — `data/water/oilfield_supply_wells.json.gz` (`build_oilfield_supply_wells.py`): 40,978 reports in 206 counties (35,147 rig, 5,831 frac; 3,844 with a plugging report). `SUPPLY_USES` left as it is. Middle Pecos's and every other published register's oilfield rows are counted by the district's own word (9,095 wells in 51 counties); the registers spell DeWitt two ways and the roll-up folds them |
| 2 | Frac-grade brackish band | **built** as its own row rather than a clause on `aquifer_geology` or `brackish_evidence`, which already run long; neutral wording so the presentation keeps it |
| 3 | Oilfield demand | **built**; shown for every county holding an oilfield supply report rather than first for RRC Districts 7C, 8 and 8A, because the report count is TWDB's own evidence of oilfield water and needs no district list |
| 4 | District rules: oilfield provisions | **built for 91 districts, reaching 169 counties** since Comal Trinity GCD was read on 2026-11-14, its county reached already, after Southwestern Travis County GCD, whose county was reached already, Trinity Glen Rose GCD, whose three counties were reached already, Blanco-Pedernales GCD's Blanco County, Hill Country UWCD's Gillespie County, Cow Creek GCD's Kendall County, Central Texas GCD's Burnet County, Hudspeth County UWCD No. 1, whose county was reached already, Headwaters GCD's Kerr County, Barton Springs/Edwards Aquifer CD's Travis County, Kinney County GCD, whose county was reached already, Clearwater UWCD's Bell County, Uvalde County UWCD, whose Uvalde and Zavala counties were reached already, Saratoga UWCD's Lampasas County, Southern Trinity GCD's McLennan County, Presidio County UWCD's Presidio County, Mesquite GCD's Collingsworth and Hall counties, Hickory UWCD No. 1's Kimble, Mason, McCulloch and San Saba counties, Menard County UWD's Menard County, Calhoun County GCD's Calhoun County, Corpus Christi ASRCD's Aransas County, Red River GCD's Fannin and Grayson counties, Real-Edwards C and R District's Edwards and Real counties, with an edge of Kinney in TCEQ's layer, Middle Trinity GCD's Bosque, Comanche, Coryell and Erath counties, Coke County UWCD's Coke County, Plateau UWC&SD's Schleicher County, Clear Fork GCD's Fisher County, Sterling County UWCD's Sterling County, Wes-Tex GCD's Nolan County, Medina County GCD's block, its Frio and Medina counties already reached, and Hemphill County UWCD's Hemphill County the same day, and Garza County UWCD's Garza County, read on 2026-11-13, Prairielands GCD's four, Kenedy County GCD's seven, Refugio GCD's Refugio County and San Patricio County GCD's San Patricio County the same day, Guadalupe County GCD's, its county already reached under the Edwards Aquifer Authority's block, Northern Trinity GCD's Tarrant, Victoria County GCD's Victoria County, Texana GCD's Jackson, Gateway GCD's six and Permian Basin UWCD's Howard and Martin the same day (the first 49 reached 110: 173 by the GCD directory's old floor of a tenth of a square mile; counted by `gcd_counties.json`'s rule since 2026-11-10, and 112 until an edge the district's enabling law and TCEQ's count both leave out was set aside the same day, in the sections at the end). `read_oilfield_rules.py` reads the document `fetch_district_rules.py` chose, with that script's own fetch and text extraction (a pass of its own, so the production pass is unchanged), for seven questions into `data/water/district_oilfield_passages.json` (75 districts, 72 readable), each passage with its page and the numbered heading above it. The `oilfield:` blocks in `district_rules.yaml` were then read by hand: each answer carries its rule number and the rule's own words, every quote was found verbatim in the document's text before it was written, and each block names the document's URL, sha256 and the date it was read. `districtoilfield.py` closes the supply row with them. The plan's priority list is read in full: Sandy Land at the address its resources page links since the District moved its files (the old address redirects to a 404), Gonzales County from its Dropbox share by the share's direct-download form; Jeff Davis was read from the rules bound into its 2024 plan, which name no rig-supply exemption, so the row names the statute's. Read beyond the list, by rig and frac supply reports since 2016: Santa Rita, Irion County, Mesa, Panola County, Post Oak Savannah, Pineywoods, Southeast Texas, Mid-East Texas, Brazos Valley, Pecan Valley, Rusk County, Neches and Trinity Valleys, Live Oak, Lost Pines, Fayette County, Bluebonnet, Lower Trinity, Goliad County, Terrell County, Brazoria County, Coastal Bend, Brewster County, Colorado County and Coastal Plains. Then, by RRC wellbores and active disposal wells inside each boundary (next-steps step 7), the next readable districts after Permian Basin UWCD (read on 2026-11-13, once Martin County work resumed) and Duval County (asked, below): Upper Trinity, Panhandle, the Edwards Aquifer Authority, North Plains, High Plains, North Texas, Rolling Plains, Lipan-Kickapoo, Llano Estacado and Sutton County, with Lone Wolf read by local OCR from its scanned rules. Some came from somewhere other than the passages store, and each block says where: Brazos Valley's adopted rules of July 15, 2026 (the store holds its 8-8-24 hearing draft; they name no oil and gas rig-supply exemption, so the row names the statute's), Kenedy County's rules effective July 25, 2012, which its site posts as Adopted Rule Amendments (the store holds its rules of 2009, and the site's Revised District Rules link serves its bylaws), Garza County's 1998 rules from the county's scan by local OCR of all eighteen pages (the store passed the scan over for want of a text layer), Clear Fork's 2017 rules from the scan of its 2022 management plan at TWDB by local OCR of all 149 pages, Bluebonnet's of September 11, 2025 (the store holds its 2018 rules), Fayette County's full rules (the store holds a four-page summary for drillers), Lost Pines' (the store holds none) and Rolling Plains' rules as revised June 25, 2024, which its 2025 management plan names now that the District's site answers (the store holds the older copy inside TWDB's 2020 plan). Rolling Plains' production entry was re-read from the same rules: the 3 acre-feet an acre now attaches to a Groundwater Production Parcel of at most 1,280 acres (Rules 4.5, 6.4), and the 2020 copy's section-line rule, septic setbacks and fee ceilings are gone. Twenty answer frac water in their own words: Reeves County and Kenedy County count fracturing as part of an active rig's work, so a frac-supply well sits inside the exemption (Rules 15.A.2.b and 13.3.A(2)); Starr (3.2(E)(4)), Goliad County (12.8(E)), Post Oak Savannah (7.18), Live Oak (5(a)), Brazos Valley (8.3(a)) and Bluebonnet (8.3(B)(3), with a one-year general permit by rule for a frac well, 8.19(B)) put it under permit by name; Sandy Land (3.1(b)), Upper Trinity (3.2(b)), Prairielands (2.3(b)) and Hill Country (5.2.C(1)) keep a frac-supply well out of the rig-supply exemption, and Rolling Plains' 2024 definitions say a well used for petroleum formation stimulation is not exempt (3.40(17)(A)); Brazoria County ends the rig-supply exemption once any of the water goes to fracturing (§3.4(b)); Gonzales County exempts one only on the lease or field it serves, and in the Yegua-Jackson only below 350 ft (5.C, 5.D); McMullen (5(a), 15(b)(2)), Rusk County (9.3, 9.10(c)(2)) and Fayette County (9.1(a), 9.9(c)(2)) by permitting every well their exemptions do not name while treating a frac well apart from the rig-supply well; the Edwards Aquifer Authority by asking a withdrawal permit of every well outside its closed list, whatever the water is for (§ 711.224(a)); Panola only where the water leaves the district or the well is not the Railroad Commission permit holder's (3.5(b)). The Authority also forbids export outright (§ 711.220(a)), a new answer, PROHIBITED, and its closed list answers the rig-supply question, so the row pins no statutory exemption on it. The other seventy-one are SILENT, which is not NO; each is asked for its records on a frac-supply well in a letter prepared and not sent, inside its permit-register letter as item 3 where it has one (22) and in a short letter of its own otherwise (49, Gateway's, Guadalupe County's, San Patricio County's, Garza County's, Hemphill County's, Medina County's, Wes-Tex's, Clear Fork's, Plateau's, Coke County's, Real-Edwards', Red River's, Menard County's, Mesquite's, Presidio County's, Southern Trinity's, Saratoga's, Uvalde County's, Hudspeth County's, Central Texas', Blanco-Pedernales', Southwestern Travis County's and Comal Trinity's second letters after their permit-register letters went without the question) (`prepare_district_requests.py`, `oilfield_questions` in the queue). Brewster County's rules exempt the rig-supply well from the drilling permit only (§ 6.201(a)(2)): their list of wells exempt from a production permit does not name it. Duval County is not encoded: its posted 2026 rules leave the effective date blank under a file named proposed and stop at printed page 75, partway through Rule 11 and before Rule 13 on water wells associated with oil, gas and mining activities, and the held 2018 text predates its 2025 and 2026 amendments; its permit-register letter now asks for the rules as adopted (item 3, `rules_questions` in the queue). The second reading also corrected six first-pass short-term-permit answers that had been called SILENT where the rules provide one: the four-month temporary permit while a contested case is completed (Pineywoods, McMullen, Mesa), Jeff Davis County's temporary and emergency permits, Crockett County's one-time authorization and Southeast Texas' emergency authorizations. Two county-coverage columns count them (`district_oilfield_rules_read`, `district_frac_water_answered`). Permian Basin UWCD (Howard and Martin counties), held while Martin County work was paused, was read on 2026-11-13 ("Permian Basin UWCD's rules on oilfield water", below), Gateway GCD after it ("Gateway GCD's rules on oilfield water", below), Texana GCD after that ("Texana GCD's rules on oilfield water", below), Victoria County GCD after Texana ("Victoria County GCD's rules on oilfield water", below), Northern Trinity GCD after Victoria County ("Northern Trinity GCD's rules on oilfield water", below), Guadalupe County GCD after Northern Trinity ("Guadalupe County GCD's rules on oilfield water", below), San Patricio County GCD after Guadalupe County ("San Patricio County GCD's rules on oilfield water", below), Refugio GCD after San Patricio County ("Refugio GCD's rules on oilfield water", below), Kenedy County GCD after Refugio ("Kenedy County GCD's rules on oilfield water", below), Prairielands GCD after Kenedy County ("Prairielands GCD's rules on oilfield water", below), Garza County UWCD after Prairielands ("Garza County UWCD's rules on oilfield water", below), Hemphill County UWCD after Garza County ("Hemphill County UWCD's rules on oilfield water", below), Medina County GCD after Hemphill County ("Medina County GCD's rules on oilfield water", below), Wes-Tex GCD after Medina County ("Wes-Tex GCD's rules on oilfield water", below), Sterling County UWCD after Wes-Tex ("Sterling County UWCD's rules on oilfield water", below), Clear Fork GCD after Sterling County ("Clear Fork GCD's rules on oilfield water", below), Plateau UWC&SD after Clear Fork ("Plateau UWC&SD's rules on oilfield water", below), Coke County UWCD after Plateau ("Coke County UWCD's rules on oilfield water", below), Middle Trinity GCD after Coke County ("Middle Trinity GCD's rules on oilfield water", below), Real-Edwards C and R District after Red River ("Real-Edwards C and R District's rules on oilfield water", below), Red River GCD once its scan was read whole ("Red River GCD's rules on oilfield water", below), Corpus Christi ASRCD after Red River ("Corpus Christi ASRCD's rules on oilfield water", below), Calhoun County GCD after Corpus Christi ASRCD ("Calhoun County GCD's rules on oilfield water", below), Menard County UWD after Calhoun County ("Menard County UWD's rules on oilfield water", below), Hickory UWCD No. 1 after Menard County ("Hickory UWCD No. 1's rules on oilfield water", below), Mesquite GCD after Hickory ("Mesquite GCD's rules on oilfield water", below), Presidio County UWCD after Mesquite ("Presidio County UWCD's rules on oilfield water", below), Southern Trinity GCD after Presidio County ("Southern Trinity GCD's rules on oilfield water", below), Saratoga UWCD after Southern Trinity ("Saratoga UWCD's rules on oilfield water", below), Uvalde County UWCD after Saratoga ("Uvalde County UWCD's rules on oilfield water", below), Clearwater UWCD after Uvalde County ("Clearwater UWCD's rules on oilfield water", below), Kinney County GCD after Clearwater ("Kinney County GCD's rules on oilfield water", below), Barton Springs/Edwards Aquifer CD after Kinney County ("Barton Springs/Edwards Aquifer CD's rules on oilfield water", below), Headwaters GCD after Barton Springs/Edwards Aquifer ("Headwaters GCD's rules on oilfield water", below), Hudspeth County UWCD No. 1 after Headwaters ("Hudspeth County UWCD No. 1's rules on oilfield water", below), Central Texas GCD after Hudspeth County ("Central Texas GCD's rules on oilfield water", below), Cow Creek GCD after Central Texas ("Cow Creek GCD's rules on oilfield water", below), Hill Country UWCD after Cow Creek ("Hill Country UWCD's rules on oilfield water", below), Blanco-Pedernales GCD after Hill Country ("Blanco-Pedernales GCD's rules on oilfield water", below), Trinity Glen Rose GCD after Blanco-Pedernales ("Trinity Glen Rose GCD's rules on oilfield water", below), Southwestern Travis County GCD after Trinity Glen Rose ("Southwestern Travis County GCD's rules on oilfield water", below), and Comal Trinity GCD after Southwestern Travis County ("Comal Trinity GCD's rules on oilfield water", below) |
| 5 | Export charges | **built** on the supply row: a published schedule's export rate first (`districtfees.export_rates`), else the rules' own finding from `district_fees.json` — its first render-time reader — with ADOPTED / DISCRETIONARY (the rules' own MAY) / CEILING kept apart and an unclassified figure never printed. Bee and McMullen read $0.025 per thousand gallons on transported water; Panola's schedule $0.20 per 1,000 gallons |
| 6 | Oilfield contamination cases | **built** on the water-quality row, not as a clause on `gw_contamination`: a Railroad Commission clause there would make the presentation drop the TCEQ cases with it |
| 7 | Oil and gas discharge permits | **built** — the extract held no SIC code, so `build_npdes_sics.py` reads ECHO's `NPDES_SICS.csv` by HTTP range from the same zip: 774 Texas permits carry an oil and gas code; 38 TCEQ-mapped outfalls under 14 of them, in 9 counties. Feeds the permit watch list (new sources §10) once that exists |
| 8 | Bookkeeping | **done** — `gaps.yaml` declarations for seven new coverage columns, `freshness.yaml` cadences for both stores, `RUN.md` lines for both builders, rows in `water-coverage.md`, and the "Reading the gaps" paragraph of `water-county-coverage.md` says from the matrix which of the thinnest counties are oil counties. Redone for every oilfield store on 2026-10-29 (next-steps step 5): `field_dictionary.py` now writes a site-lines section into `site-fields.md` (and so `ref-site-fields.md`) from each line function's own docstring, which gives every oilfield row its entry; `npdes_sics.json` and `npdes_permits.json` carry ECHO's stated weekly cadence; `data-rights.md` names the drillers' reports filed for oilfield water, ECHO's SIC table and TexNet within the ComCat row; the paragraph counts a thin county as an oil county from its casing shoes, disposal wells and supply reports (25 or more of any). Produced-water samples stay MEASURE, not the NOT_APPLICABLE the plan suggested: a producing county with no compiled sample still has produced water, so the absence is a finding about sampling, not "nothing to record" |

## A fix found on the way

A parcel carries the GCD layer's short district name (`parcel.gcd` = "McMullen GCD"); the fee, board-order and
provider-cost stores are keyed by the district's own name ("McMullen Groundwater Conservation District"). The three
readers compared the two and matched nothing for a real parcel, so the groundwater row never showed a district's fee
schedule or Barton Springs/Edwards Aquifer CD's interim permitting order. `platform/etl/gcdnames.py` pairs the names
by the layer's own row (SHORTNAM and DISTNAME) and by writing out the suffixes SHORTNAM abbreviates; all 71 rules
districts, all 25 schedule districts and the one recorded order now resolve, one to one. No partial match was added.

Three more, found while working the next steps:

- **A note on the wrong districts.** A September correction meant to tell Coastal Bend's entry that the rules bound
  into its management plan are a superseded 2019 copy; it wrote the same two notes into 33 entries, so 32 districts
  claimed an appendix, adoption dates and a 14 November 2023 amendment that are Coastal Bend's alone. The notes now
  sit on Coastal Bend only, and a test holds them there.
- **A store re-dated by a partial refresh.** Re-reading Middle Pecos's register alone stamped the whole registers
  store as read that day; the store is now dated by its oldest district's read, and `water_freshness.py` dates a
  store by the pull it states, with the build date only as the refresh.
- **A rulebook superseded.** Rolling Plains' entry was read from the rules inside TWDB's copy of the 2020 plan
  because the District's site refused the crawler; the site now answers, its 2025 plan names rules revised June 25,
  2024, and the entry is re-read from them (above, item 4).

## New sources built (oilfield-water-new-sources.md)

| § | Source | Status |
|---|---|---|
| 1 | RRC injection and wellbore datasets | **built for the UIC well location and H-10 tables** — `build_uic.py` → `data/water/uic_wells.json.gz` (126,780 UIC numbers; the H-10 window chosen from the data, August 2024 to July 2025 as read) — **and for the bottom-location, plugging and casing tables** — `build_rrc_wellbores.py` → `data/water/rrc_wellbores.json.gz` (1,380,544 mapped wellbores, 362,997 with no API number kept as such; 422,026 with a W-3, 646,250 with casing, 575,452 with neither), which gives the disposal-site screen its half-mile and two-mile counts and §7's wellbores within ½ and 1 mile. And for the pressure tests — `build_uic_tests.py` → `data/water/uic_tests.json` (581 bottom-hole pressure and 337 step-rate reports for 488 wells), which the disposal-wells row and the Permian screen read |
| 2 | TexNet Injection Volume Reporting Tool | **built** — `build_texnet_injection.py` → `data/water/texnet_injection.json.gz` (64 KB), read by `texnetinjection.py` on the `daily_injection` row. The export is public with no account, as the plan asked to confirm: the tool says it exists "for stakeholders, including scientists, regulators and the public, to get access to those data", from operators' reports it cannot verify, "as is". The build reads the tool's public map service rather than its daily export: the wells layer, and the daily table summarized per well on TexNet's server (counts, sums, medians and maxima), so no daily row is downloaded. Read 2026-10-29 for October 2025 to September 2026: 1,097 wells, 833 reporting, 739 with a volume, 1,772,422,675 bbl. The TLS failure diagnosed earlier was this image's trust store: TexNet's certificates chain to emSign Root CA - G1, in Mozilla's roots (certifi) but not the image's, so the build verifies against the proxy's CA bundle joined to certifi's roots, and never turns verification off. The server's figures were recomputed for three golden parcels' nearest wells from the tool's own export of the daily rows, and agree to the barrel and the psig. The server answers a statistics column named `max` with a bare 400, so every output is named. No operator, lease or well name is read |
| 3 | Earthquakes | **built** from USGS ComCat (TexNet's catalogue among its contributors) — `build_seismicity.py` → `data/water/seismicity.json.gz` (42,520 events within 25 km of Texas) |
| 4 | Seismic Response Areas | **built** from RRC's own shapefiles for all three areas — `build_sra.py` → `data/overlays/sra.geojson` — **with each area's response plan encoded** in `rrc_swd_rules.yaml` (`seismic_response_area_plans`, every value quoted, each plan hashed, no operator carried): Northern Culberson-Reeves (December 2022: no new deep well approved administratively; existing shallow wells capped by distance to the plan's 42 listed M3.5+ events, which the screen measures), Stanton (May 2022: deep disposal ended within 2 km of its seismogenic fault and capped beyond — the fault is only pictured, so no place is assigned a ring) and Gardendale (August 2023: all deep disposal shut in, the shallow curtailment lifted) |
| 5 | 2025 Permian disposal-well rules | **encoded** in `data/water/rrc_swd_rules.yaml` from the May 15, 2025 notice to operators and the Permian Basin Disposal Well Review page, each value quoted; the volume score table, the area response plans and the 2023 monitoring notices are listed as not read. The `swd_screen` row reads it; each county's RRC district comes from the Commission's own UIC records |
| 6 | FracFocus | **built 2026-10-30 from the download of 2026-10-29** (see "FracFocus from the real download" below); what follows is the build as first written, before the download: Ethan accepted FracFocus's terms on 2026-10-29 (option A): the original is kept byte for byte with its hash as the source of record, and Texas-only, de-duplicated figures are built from it as a separate dataset credited to FracFocus. `build_fracfocus.py` reads FracFocusCSV.zip from `data/water/raw/fracfocus/` and never alters it; its sha256, bytes and download date go in the store's meta. It keeps one row a job (the well's 10-digit API and the job dates; an amended or re-uploaded disclosure keeps the copy modified last and counts the rest), the base water in gallons with a zero or blank kept as None, NAD27 points moved to NAD83, and a job more than a mile outside its county flagged and not measured from. A disclosure table missing a column it reads is refused by name; any other table in the zip, FracFocus 4.0's water-source fields among them, is listed by its columns and not read. No operator, well name, supplier or ingredient is read. `fracfocus.py` puts the jobs on the `frac_activity` row (within 5 and 10 mi, by year; base water in acre-feet and the median a job). The row is silent until the download is placed. The builder, row and refusals are tested on a zip written in FracFocus's layout. The file host `www.fracfocusdata.org` completes TLS but closes every plain request, its front page included, without an HTTP response (HTTP/1.1: empty reply; HTTP/2: stream cancelled), and the proxy logs no relay failure. A retry presenting a browser's headers was refused by this session's safety check as bot-check circumvention, so nothing further was tried. The zip needs downloading in a browser, where clicking the link is the acceptance, or from the `acre-work` VM, then placing under `data/water/raw/fracfocus/` and running the builder. FracFocus's page states the download is "updated 5 days a week"; `freshness.yaml` declares the store, so until then it reads MISSING. County-coverage columns wait for the store |
| 7 | RRC wells, permits and completions (bulk) | **wellbores built** from the open-data portal (§1); **permits, spud dates and the bulk files reachable, not yet built** (diagnosed 2026-10-29): `mft.rrc.texas.gov` is not refused by the proxy. A session's first connection can reset during the TLS handshake, and a retry connects with a valid Entrust certificate. Each "link" is a GoAnywhere web client (JSF/PrimeFaces) that lists files 250 to a page, oldest first, and opens a file by a form post, not a plain URL, so a build has to drive that client; headless Chromium renders the listing |
| 8 | Produced-water chemistry (USGS PWGD v3.0) | **built** — `build_produced_water_chem.py` → `data/water/produced_water_chem.json.gz`: 18,844 Texas samples from the ScienceBase workbook (no query service). Each sample with its own coordinate is tested against the county USGS gives it, in EPSG:3083; 1,640 lie more than a mile outside it (a median 23.8 mi, nearly all marked approximate) and, like the 2,797 centroid placements, are kept and counted but never measured from — 14,402 are. The release carries no censoring flag in these columns, so values are kept as published. Rendered on the `produced_water_chemistry` row |
| 9 | Groundwater protection depths | **built** (2026-11-08): RRC's own protection depth for 456,974 wells from the Full Wellbore file, `build_protection_depths.py` → `data/water/protection_depths.json.gz`, read by `protectiondepths.py` first on the `usable_water_bound` row ("The protection depths from RRC's Full Wellbore file", below); and the bound from casing after it — `build_surface_casing.py` → `data/water/surface_casing.json.gz`, read by `surfacecasing.py` on the `usable_water_bound` row. 16 TAC §3.13, read 2026-10-29 as Cornell LII publishes it: surface casing must "protect all usable-quality water strata, as defined by the Groundwater Advisory Unit", and "In no case, however, is surface casing to be set deeper than 200 feet below the specified depth without prior approval from the district director" ((b)(1)(B)(i)). **The rule names no 25-ft margin**: the plan's 25 ft is cited to a Natural Gas Intelligence article, not the rule, so a shoe puts the protection depth between shoe − 200 ft and the shoe, not shoe − 25 ft. The district director can approve more casing for well control by field or area and less only well by well ((b)(1)(H)(i)), and the protection depth "may include zones that contain brackish or saltwater" tied to usable-quality water ((a)(2)(C)); the line says so and calls itself a bound. The casing table names no string's purpose, so the surface string is read as the shallowest string set 100 ft or deeper that is wider than the next, not reported with cement topping out more than 50 ft down, above total depth and no deeper than 5,000 ft; wells completed since 2014 stand in for wells spudded since then (the rule's start), since the table holds no spud date. Each well left out is counted by reason in the store's meta, and each shoe is placed at the surface hole from layer 9 of the RRC GIS viewer (horizontal and directional wells) or at a vertical well's bottom spot. Near Stanton and Gardendale the shoes fall in two groups (about 300–550 ft and 1,300–1,800 ft), which the line reports as a spread wider than the rule's 200 ft rather than as one depth. **The determination is read** since 2026-11-08: segment 11 of the Full Wellbore file, WBFRESH, "Well Bore Usable Quality Water Protection" (WBA091, last updated May 20, 2019), gives each well's protection depth and the date of the letter that set it, and the line now leads with it. The bound stays after it, tested well by well against those depths: it holds at 54 percent of the 119,440 wells with both. The plugging and H-15 segments' base of usable water are not read. The Surface Casing Estimator is interactive only |
| 10 | Produced-water discharge and land-application permits | **built for pending discharge applications** — `build_produced_water_permits.py` → `data/water/produced_water_permits.json`: of TCEQ's 1,314 pending TPDES applications, the 91 industrial ones west of the 98th meridian or named with an oilfield word had their notice packages read, and 7 are confirmed as produced water by their own words: the four in Reeves the plan named, one in Culberson County the plan did not (WQ0005474000), a desalination plant in Midland County (WQ0005505000), and one in Maverick County (WQ0005372000, technically complete, its outfalls under 40 CFR 435 Subpart E). A desalination plant on Harbor Island was a candidate and is not: its 'produced water' is desalinated seawater. No applicant or facility name is kept, here or in the store. Land application (moving to TCEQ under SB 1145, rules targeted for 2027) has no list to read yet; issued oil and gas discharge permits reach the water-quality row through the O&G-coded outfalls |
| 11 | Regional context | **written** as a memo, never a parcel row — `produced-water-context.md`, read 2026-10-29 at the sources themselves where they answered: the consortium's 2024 report to the Legislature (12 million bbl a day from horizontal wells in the Texas Permian, split roughly 50/50 between the basins; 15 million in 2042 in its base case), GWPC's 2021 volumes (8,107,645,550 bbl for Texas, approximated from injection reports because RRC requires no produced-water reporting), and the BEG paper's abstract as the publisher deposited it with Crossref (about 5 billion bbl from unconventional wells in 2022, 70% Delaware; Delaware water 3.6 times its frac demand, the Midland's about equal to it). One correction to the plan: the 8.1 million bbl a day it calls current oil and gas water use, taken from Texas Tech's newsletter, matches to the digit the report's forecast peak for fracturing (381,000 acre-feet a year), and the report's text gives no current figure of that size; the two 8.1s in §11 (a day there, a year from GWPC) are unrelated. Frac water is reported job by job under Statewide Rule 29 (16 TAC §3.29(c)(2)(A)(viii)), which is what FracFocus holds |
| 12 | Produced-water ownership: join to the title tracer | **paused, not built**: the title tracer is paused until Ethan says otherwise (Martin County's other work resumed for the proof of concept on 2026-11-11), and the plan names Martin and Midland County records first. The flags stay as the plan lists them; *Cactus Water Services v. COG Operating* is cited in the memo's closing section only as why a basin's produced water is not a supply on offer |

## Reconciliations (checked 2026-10-29)

1. **Supply wells: 40,978 here against the plan's 46,771.** The plan summed the drillers' reports in the 185 per-county
   caches (`cad_local/.twdb_wells_<County>.json`, 39,591 Rig Supply and 7,180 Fracking Supply). `twdb_wells_bulk.py`
   pulls each cache by the county's bounding box, which is wider than the county and overlaps its neighbours' boxes, so
   a report near a county line sits in every cache whose box holds it and the sum counts it more than once. The store is
   one statewide pull of TWDB's Public/WellReports layer with the two uses as its only filter: 40,978 reports, the
   layer's own count, each once (35,147 rig supply, 5,831 fracking supply; every one located and dated). Martin shows
   the effect: its box cache holds 2,608 Rig Supply and 576 Fracking Supply reports, while the store places 2,360 and
   541 inside the county. Only six caches are in this working copy, so the full split by county set cannot be
   recomputed here, and the caches carry no county or tracking number to de-duplicate them by; the snapshot dates differ
   too. 40,978 stands: it is the layer's own count, not a sum of overlapping boxes.
2. **TCEQ produced-water applications: 7 confirmed, 5 of them in the Pecos watershed.** From TCEQ's pending list as
   published 2026-10-21, by permit number: WQ0005445000 (Reeves, to Red Bluff Reservoir), WQ0005454000 (Reeves, Salt
   Creek to the Upper Pecos), WQ0005471000 (Reeves, Red Bluff), WQ0005474000 (Culberson, Red Bluff), WQ0005495000
   (Reeves, Salt Creek to the Upper Pecos); outside the watershed, WQ0005505000 (Midland, Johnson Draw to Beals Creek
   and the Colorado) and WQ0005372000 (Maverick, Comanche Creek to the Nueces above Holland Dam). The Sierra Club's
   letter of 2026-09-02 says "TCEQ is currently reviewing eight permit applications for discharges of treated produced
   water in this watershed" and names none. Every pending industrial application west of 98°W had its notice package
   read; the two that name the Pecos and did not confirm are a regional municipal treatment plant in Ector County
   (WQ0003776000) and a waste-disposal facility in Andrews County discharging toward Monument Draw (WQ0004857000),
   neither produced water. The other three are not on the list read: an application not yet declared administratively
   complete, or one issued or withdrawn since September, would not appear there. **Eagle Ford**: the issued Atascosa
   permit the plan names (TCEQ 05400-000, NPDES TX0140153, SIC 1311) is not a pending application, so the applications
   store does not hold it; its six outfalls reach the oilfield water-quality row as oil-and-gas-coded outfalls (6 of the
   38 statewide). The Maverick County application (WQ0005372000) is pending and in the store.
3. **Open-data host and dataset copies.** The host is data.texas.gov; data.austintexas.gov, where data.gov's harvest
   lists the items, only redirects. The older unprefixed copies the plan mentions (`t9ai-tqhm`, `8nns-qz94`) answer
   404 on both hosts, so the "RRC-" prefixed copies are the only ones and each store records the ids it read with the
   portal's rows-updated date: `uic_wells` givw-z9t4 (2026-10-27) and qq2j-f2zm (2026-10-20); `uic_tests` qxfy-wcfs
   (2026-10-20) and h54t-xnbi (2026-10-01); `rrc_wellbores` uumf-5r4y (2026-10-22), wfzn-9fje (2026-10-20) and
   u9m4-xnh6 (2026-10-20); `surface_casing` u9m4-xnh6 (2026-10-20).
4. **Gardendale and Stanton boundaries: RRC's own shapefiles**, linked from the Seismicity Response page — Northern
   Culberson-Reeves and Gardendale of December 2022 (4.5, 9, 15 and 25 km rings), Stanton of January 2022 (4.5 and 9 km
   only, older than its 2024 plan update, whose map is a PDF). Nothing was digitised.
5. **The ½-mile review and the two-mile list.** `rrc_swd_rules.yaml` records both review areas as the Permian Basin
   Disposal Well Review page states them (½ mile: zonal isolation of every penetrating well; 2 miles: unknown or
   orphaned wells, a 0.05 psi/ft deduction if unremedied). It now also records the template's two-mile well list: the
   UIC Permian Pressure Review V1.3 workbook's AOR Template, where "All wells within the 2-mile AOR should be identified
   and listed in order of distance (nearest to furthest) from the proposed disposal well", columns A–AD for the
   ½-mile wells and A–O for the two-mile ones.
6. **Middle Pecos's confidential rows.** The register store counted the 547 rows the District flags Confidential and
   carried none, but did not count them by use. They are now counted by county and by the District's own use word
   (`confidential_by_county_and_use` in the store's meta, carried into the county roll-up as `confidential_by_use`):
   all 547 fall in Pecos County, 16 by the row's county code and the rest by its point, which is used for the count and
   not kept. Among them are 66 Rig Supply and 11 Fracking Supply wells, and the supply row now says so beside the 2 Rig
   Supply wells the carried rows hold. No confidential row, id or position is carried.

## Golden parcels (checked 2026-10-29; three controls added 2026-10-30)

Eight parcel records hold the thirteen oilfield rows as they were read by hand against their source records: the five below,
from round 1's step 8, and three controls from round 2's step 19 (below). Each record is a
point with the county and groundwater district a parcel there carries, and nothing of an owner. They live in
`platform/etl/golden/oilfield_parcels.json` with `platform/etl/goldenparcels.py`. The ETL suite renders them in a process of
their own. While a row's stores are byte for byte the ones it was checked against, it must be the checked text exactly. Once
a store is refreshed the row is reported stale, to be re-read and rewritten with `--write`. The rings, RRC districts, the
districts' own rules and the export fee are held whatever a refresh brings.

| Parcel | Stands for | Checked against |
|---|---|---|
| Reeves County, Orla (31.82, −103.93) | inside the Northern Culberson-Reeves area's 15 km ring; nearest the pending TCEQ produced-water applications | UIC 000118458 and its twelve zero H-10 months; API 42-389-00102 (bottom spot, W-3 of 2020-02-20) and 42-389-34347 (871 ft surface string, 2014-08-12); TWDB report 513920; WQ0005495000's own package (31.864160 N, −103.930667 W) and TCEQ's page for its date and its two neighbours'; ComCat's M5.4 of 2022-11-16; BRACS wells 55958 and 64971; USGS sample 84633; the area's rings closed by a separate reader |
| Ector County, Gardendale (32.02, −102.37) | inside the Gardendale area's 9 km ring, under no groundwater district | UIC 000126970 (six H-10 months, 460,459 bbl); API 42-135-42608; TWDB report 222978; WQ0005505000 (29.5 mi, administratively complete 2026-01-26); ComCat; USGS sample 196 |
| Pecos County, Fort Stockton (30.89, −102.88) | under Middle Pecos GCD, beyond every area's reach | UIC 000108268 (119,745 bbl in twelve months); TWDB report 365847; ComCat's two events; USGS sample 101041 |
| McMullen County, Tilden (28.46, −98.55) | the export fee McMullen GCD's rules state | Rule 20(l): $0.025 per thousand gallons transported; UIC 000104698; APIs 42-311-35240 and 42-311-35782; TWDB report 286703; USGS sample 93801 |
| Martin County, Stanton (32.13, −101.79) | between the Gardendale and Stanton areas, under Permian Basin UWCD, whose rules were read on 2026-11-13 once Martin County's work resumed | UIC 000102607 (519,336 bbl); APIs 42-317-32597 and 42-317-40011; TWDB report 250378; WQ0005505000 (25.7 mi); ComCat's M4.6 of 2021-12-28; USGS samples 95253, 95496, 95590 and 191; both areas' rings |
| Kendall County, Hill Country (29.95, −98.85) | the control where no oilfield works: under Cow Creek GCD, outside the Permian review | BRACS well 24056's four slightly saline picks; the one unnumbered bottom spot within 1 mi; ComCat's nearest M3, 1982-03-28; the one outfall within 5 mi, a sewerage plant (SIC 4952) |
| Yoakum County, Wasson field (33.05, −102.75) | under Sandy Land UWCD, whose Rule 3.1(b) with Rule 5.0(a) requires a permit for a frac-supply well; District 8A | UIC 000057425 and its twelve zero months; TexNet's UIC 000054994 against its 25,000 bbl/day permit; APIs 42-501-01254 and 42-501-33548; TWDB report 358948; the District's register, counted live; GMA 2's MAG report; USGS sample 95822 |
| Reagan County, Midland Basin (31.30, −101.55) | outside Martin County, under Santa Rita UWCD; District 7C; 40.9 mi from WQ0005505000 | UIC 000104695 (400,283 bbl) and 000111637's 2015 pressure test; TexNet's UIC 000125910; APIs 42-383-37781 and 42-383-35931; TWDB report 281298; GMA 7's MAG report; USGS sample 95290; Santa Rita's Rule 1B |

The thirteenth row, daily injection, came with TexNet's store. At Orla, Gardendale and Tilden it was checked against TexNet's own export of the daily rows for the nearest reporting well (UIC 000124914, 000126970 and 000097720), recomputed apart from the summary TexNet's server returns. Days, barrels, medians, maxima, both half-window pressure medians and the last day all agree. At Stanton it was checked the same way on 2026-10-30 (UIC 000117418), under the Stanton golden-parcel exception Ethan confirmed in round 2; at Fort Stockton no TexNet well lies within 5 mi, and the row is held silent there.

The sources were the Railroad Commission's UIC, H-10, wellbore, plugging and casing tables on the Texas Open Data Portal,
TWDB's well-report service, TCEQ's pending-applications page (unchanged since the store's read, by its hash) and the
applications' packages, USGS ComCat, RRC's ring shapefiles, McMullen's rulebook, TWDB's BRACS GIS layers and the USGS
produced-water release. ComCat's totals today ran one to four events above the store's morning pull; every largest,
latest and nearest event matched. Four defects were found and fixed:

- **The area row named only the nearest area.** Stanton lies 4.0 km outside Gardendale's 25 km ring and 6.6 km outside
  its own area's 9 km ring, and the row named Gardendale alone. It now names every area within 25 km, nearest first.
- **A formation's depth range dropped single-depth samples.** The base came only from samples with an interval, so the
  Spraberry near Stanton read 7,178–7,247 ft while its nearest sample sat at 8,160 ft. The range is now 7,178–8,160 ft.
- **Applicant names in the produced-water store.** TCEQ names each package file after its applicant and facility, and the
  store kept the URLs. It now keeps each package's kind, bytes and sha256, which find it again beside its authorization
  number on TCEQ's page.
- **An undated sample.** Fort Stockton's nearest USGS sample has no date in the database. The row left the date out
  silently; it now says the sample is undated.

The three row types read only against the held store in round 1 (oilfield demand, oilfield water quality, and the
brackish band at Fort Stockton and Tilden) were read against their sources in round 2 (step 16, below). Every one of
the thirteen rows has now been checked against its source at all eight parcels, 104 rows in all.

## The oilfield lens and the oilfield presentation (next-steps step 12)

The proposal at the end of `oilfield-water-new-sources.md` is built. `platform/etl/oilfieldlens.py` gathers the oilfield
rows into three parts. Each part is a set of dated facts with their reach.

| Part | What it holds | Rows |
|---|---|---|
| Supply | water an oilfield draws near here, and the rules on drawing it | oilfield supply wells (with the district's own rules and export charge), the brackish band; the groundwater district itself where the supply row does not say it, or that there is none |
| Demand | water oilfield work takes near here | frac jobs (FracFocus), drilling permits and spuds (RRC's Drilling Permit Master), oilfield demand (TWDB's mining water for the county) |
| Disposal | where produced water goes near here, and what bounds putting it there | produced water on test (the W-10s and G-10s), disposal wells, commercial waste sites, daily injection (TexNet), the disposal-site screen, the Seismic Response Areas, earthquakes, oil and gas wellbores, orphan wells, the usable-water bound, produced-water chemistry, produced-water discharge applications, inspection violations at wells (Oil/ICE), oilfield water quality |

**What a fact is.** Each fact is the row's own sentence, so the lens and the rows never say different things. It carries:
- the reach the row measures over;
- the date each store under it was read, from `freshness.json` or the overlay's or rules file's own date;
- the span from the oldest store's date to the newest.

A silent row is said as an absence within its reach. A row whose store is not built yet says so: today that is the frac
row, until FracFocus is downloaded. A part also named what it would hold and did not yet: the protection depth well by
well (§9) until RRC's Full Wellbore file was read, and drilling permits and spud dates (§7) until its Drilling Permit
Master was, both on 2026-11-08; none does now.

The lens's only facts of its own are about the groundwater district:
- which district the parcel's point lies in, from TWDB's district map where the record carries no stamp;
- that district's own rules, where the supply row is silent.

**Rendered at the five golden parcels.** The lens has three parts and 71 facts across the five parcels (66 before the daily-injection row joined it). Every golden row
still as checked by hand reads the same in the lens. Each row is dated by every store its golden trace read. At
Gardendale, whose record carries no district, the centroid is tested against TWDB's map and the absence is said.

**None of it touches the Readiness Water score.** The ETL suite holds this three ways:
- no key of the scoring model appears anywhere in the lens;
- the lens leaves the record it reads unchanged;
- the readiness engines' own imports never reach the lens or any oilfield reader. `readiness.py` and `landscore.py` are
  followed through every module they import in the repository.

**The oilfield presentation** (`ACRE_PRESENTATION=oilfield`) is the developer presentation's counterpart. It keeps the
same fact-only screens, and the scoring model leaves every response as before. The differences:
- **Oil and gas subjects stay.** An oilfield row's own sentence is kept whole. The disposal-site screen's "the review
  scores a new well's daily volume" is the Commission's review, not Acre's model, so it stays.
- **The tract page leads with the lens.** It opens on the lens card, and the water section lists the oilfield rows
  first. The lot-scenario and subdivision-rule cards, which are written for a lot developer, are left out.
- **The fact memo opens on the lens.** It no longer says oil and gas subjects are left out.
- **The records desk** serves its wells and pay-zone pages.
- **The default region** is the Permian Basin's Texas counties: Reeves, Loving, Ward, Winkler, Culberson, Pecos, Crane,
  Ector, Andrews, Midland, Upton, Reagan, Glasscock and Howard. Martin County stays out until Ethan says it joins. The
  smallest tract defaults to a section, 640 acres. `ACRE_PRESENT_REGION`, `ACRE_PRESENT_LABEL` and
  `ACRE_PRESENT_MIN_ACRES` set them as before.

No part, reach, silence or label promises water, a permit or a buyer, and a test holds the lens's own words to that.
The presentation suite boots the app in the mode on a one-parcel index at Orla and checks four things: /api/me, the
absence of score keys, the lead with the lens, and the memo.

## Round 2, step 15: confirm and tidy (2026-10-30)

The round-2 plan asked for seven points to be confirmed or fixed.

1. **Where the daily-injection and frac rows reach.** TexNet's commit (`dbe65ab1`) put `daily_injection` on the lens's
   disposal part, the map popup, the leads export and the portal's water section, and into `OILGAS_KEYS`, so the
   developer presentation drops it by key and by sentence (both tested). The oilfield presentation lists it in the lens's
   order. `frac_activity` reaches the same places. **One gap, fixed:** the lens card on the tract page had no name for
   the daily-injection row and fell back to its key. It now reads "Daily injection (TexNet)", and the presentation suite
   fails if any lens row lacks a name. Re-rendered at the five golden parcels, the lens holds **71 facts**: fourteen rows
   at each parcel, plus Gardendale's absent district. **56** of them have a sentence; the frac row is silent until the
   download, and Fort Stockton has no TexNet well within 5 mi. The 71 already counted the daily-injection row (66
   before it), as the lens section above says.
2. **The golden check in the suites.** It ran in the full local suites through the ETL suite. It now also runs as its own
   step in CI's smoke job and in `platform/checks.sh`. Every store it reads is committed. On a clean export of
   `platform/`, the root modules and its 37 traced stores, it found **65 rows as checked**.
3. **§11 of `oilfield-water-new-sources.md`.** It is replaced by Ethan's corrected copy (sha256 `3f7be1d61ad638c8…`). The
   "8.1 million bbl/day current use" line is now a dated correction: the figure is the consortium's forecast peak for frac
   water. The consortium's 12 million and 15 million a day are added.
4. **Round-1 steps 4 and 6.** Both were done on 2026-10-29.
   - Step 4, the usable-water bound from casing, is new §9 "partly built (bound)" above (the `usable_water_bound` row,
     `build_surface_casing.py`). It is one of the golden rows, so round-2 step 17 is not needed.
   - Step 6 is the Reconciliations section above (commit `74099f4d`).
5. **The four bookkeeping entries for both stores.**
   - In place for both stores: the freshness cadence (TexNet monthly, rechecked every 30 days; FracFocus five days a
     week, every 90), the site-fields entry, and the data-rights entry. TexNet's data-rights row names its public map
     service.
   - Missing for both: a `gaps.yaml` meaning. TexNet now has two county columns, declared NOT_APPLICABLE:
     `texnet_injection_wells` (1,097 wells in 37 counties; 31 outside Districts 7C, 8 and 8A) and
     `texnet_injection_reporting` (833 in 36). A county with none has no well under RRC's December 2023 notice, which is
     not a county without disposal. The gaps inventory now counts 133 datasets.
   - FracFocus's column comes with its build (§6).
6. **The districts' reach.** The 49 districts read for oilfield water reach **173 of 254 counties**
   (`district_oilfield_rules_read`). The 17 that answer frac water reach 80.
7. **The CI trim.** It has been in `tests.yml` since round-1 step 2, and now carries the golden check:
   - the smoke job runs on pull requests;
   - the full suites run on pushes to main, nightly at 09:23 UTC, and on demand;
   - a push to main touching only Markdown or `docs/` starts nothing. A pull request is filtered on its whole diff from
     `main`, so every push to PR #2 starts the smoke job, a docs-only push included (step 24, below);
   - the runner came from the repository variable `TESTS_RUNNER` (dropped in round 3, with the self-hosted runner: both jobs run on GitHub's ubuntu-24.04).

   Jobs still cannot start until the account's Actions budget is set (the round-2 decision above).

**The full local run** (`platform/checks.sh`, now sixteen steps) passed on 2026-10-30:

| Suite | Checks |
|---|---:|
| ETL transform | 7,458 |
| Golden parcels | 65 rows as checked |
| Map build | 428 |
| Presentation | 80 |
| Engine regression | 177 of 177 |
| Develop-score dsl-2 | 50 |
| The three deed suites | 97 |
| Tax delinquency | 469 |
| Portal | 633 |
| Tenancy | 40 |
| Land records | 71 |
| Portal browser smoke | 92 |

The first run stopped on two pieces of bookkeeping, both fixed and recorded here:
- The freshness report had to be regenerated after the queue and coverage stores changed.
- The gaps inventory had to be rebuilt with `--carry-absent-from` the last full build. This machine lacks the 191 MB
  well register (`data/wells/wells.json`, gitignored), and a plain rebuild drops its row.

## Round 2, step 16: BRACS refreshed, and every golden row read against its source (2026-10-30)

**The BRACS Access database is current.** TWDB's database page says "the date of the last update is embedded in the
filename", so the release is 2025-01-27, the date in `dbBracs_Public_01272025.zip`. The served file is 126,941,515 bytes
with sha256 `8d7b20fc4d2c56b6…`. Its server date (Last-Modified), its `.accdb` member and its ETag carry 2026-01-27,
the date read in September. Rebuilt from today's file, `bracs.json` is identical to the store held, all 8,269 wells, so
it is unchanged. No earlier hash was kept to compare. This one is recorded in `freshness.yaml` for the next read.

**The GIS layers, re-issued 2026-10-28, were re-read** into `bracs_geology.json`. Against the 2026-07-29 release (Texas
rows):

| Layer | July 2026 | October 2026 |
|---|---:|---:|
| Wells | 86,582 | 86,724 |
| Stratigraphic picks (on wells) | 106,707 (31,524) | 106,959 (31,638) |
| Lithologic picks (on wells) | 453,858 (21,674) | 456,126 (21,737) |
| Log-interpreted TDS | 49,101 | 49,101 |
| Laboratory analyses (on wells) | 4,153 (2,678) | 4,173 (2,681) |
| Wells with a geophysical log | 86,437 | 51,142 |

- **The drop in logs is not a loss.** In July, 35,399 wells, mostly water wells, had only a link to TWDB's "no log"
  notice (`TWDB_NoLogMessage.pdf`), and the store counted them as wells with a log. October drops all but one. Real log
  references rose from 51,038 to 51,141. The builder now refuses a link to that notice and counts the refusals. No row
  reads the log references.
- **No new production zones.** The zone file TWDB serves today rebuilds to the same 35 zones as `bgpz.json`. The four
  Southern Trinity zones designated 2026-09-10 are still the newest. That file is no longer nested in the stratigraphic
  picks zip. TWDB serves it at `doc/BGPZ_20260910_GIS.zip`, but the GIS page does not link it.

**The refresh flagged the five brackish-band rows.** Each changed only its read date. They were then read against TWDB's
own records with a reader written apart from the builders:
- zones by depth from the Access tables (`tblWell_Geology` with `tblWell_Location`);
- laboratory analyses and log-interpreted TDS from the October layers' own attribute tables.

| Parcel | Checked against TWDB's records |
|---|---|
| Orla | zone well 64971 at 1.08 mi, slightly saline 735–743 ft (Rustler); 12 of 12 analyses within 5 mi in the band, nearest 6,580 mg/L at 0.68 mi; the one log figure, 2,690 mg/L at 739 ft |
| Fort Stockton | zone wells 64962 (1.33 mi, 1,339–1,346 ft) and 64987 (4.33 mi, 1,387–1,450 ft), median top 1,363 ft; 65 of 65 log figures in the band, nearest 4,574 mg/L at 1,342 ft; no analysis within 5 mi |
| Tilden | four zone wells, nearest 59160 at 2.58 mi (4,195–4,284 ft), median top 3,897 ft (1,872–4,195); the one analysis, 974 mg/L, outside the band; 1 of 5 log figures in it, 2,198 mg/L at 5,025 ft |
| Gardendale, Stanton | nothing within 5 mi, so the row is silent, and held silent |

**Oilfield demand at all five parcels**, against TWDB's own products:
- **The pumpage report,** exported for every year from 1980 and 1984 to 2024. Each 2024 and 2014 mining figure matches
  by aquifer, and each peak named is the largest year: Ector 1991, Pecos 1984, McMullen 2014, Martin 2019. Reeves peaked
  in 2024 itself, so its row names none.
- **The 2027 State Water Plan workbook** matches every mining demand and need. Ector's is two basin splits that sum to
  the row's 2,061 and 687; Martin's needs are 144 and 259 acre-ft.
- **The 2024 water use survey** matches at four counties. At Ector it did not: TWDB's report gives mining 3,638 acre-ft
  with 2,655 reuse, where the store's September read gave 5,495 and 4,508. TWDB revised 79 county-years of the survey
  between the two reads (2015–2024, Midland's 2024 mining among them) and 25 county-aquifer-years of pumpage (none in
  the five counties). Both stores were re-read, and Ector's row now gives the revised figure.
- **The planning dashboard's workbook** behind `water_use.json` is unchanged since 2026-09-01. TWDB's two products now
  differ for the revised counties, and each line names its own source.

**Oilfield water quality at all five parcels**, against TCEQ's contamination viewer (active and inactive cases as of
2023) and outfall layer, and EPA ECHO's facility reports:
- The Railroad Commission's cases per county are 1, 11, 9 and 9 in Reeves, Ector, Pecos and Martin, and none in McMullen.
  The nearest is 7.3 to 36.8 mi away, so "none within 2 mi" holds at every parcel.
- Six TCEQ-mapped outfalls lie within 5 mi, five near Orla and one near Tilden. Three carry SIC 4952 (sewerage). The
  other three are the pending produced-water applications near Orla, which carry no SIC code at all. None carries an oil
  and gas code.
- The pending applications cannot show on this row. The produced-water permits row is where they appear.
- The plan named "the USGS produced-water samples" for this row, but they belong to the produced-water chemistry row,
  checked in round 1.

**Stanton's daily-injection row** matches TexNet's export for UIC 000117418 on every figure, under the Stanton exception:
- 304 days to 2026-07-31, 271 with a volume, 1,227,339 bbl;
- median 3,367 and largest 13,865 bbl a day;
- pressure 1,470 and 2,162 psig, with half medians 955 → 1,594;
- distance 1.07 mi.

Each fact is in `golden/oilfield_parcels.json` with the source it was checked against. Four silences are held:
- the brackish band at Gardendale and Stanton;
- daily injection at Fort Stockton;
- oilfield water quality at Tilden.

## Round 2, step 18: daily injection against the permit (2026-10-30)

When `build_texnet_injection.py` builds the store, it joins TexNet's wells to the Railroad Commission's UIC records
(`uic.permit` over `uic_wells.json.gz`):
- **1,096 of 1,097 by UIC number**, and TexNet and RRC agree on every one's API number. TexNet's own `TotalBPDMax` equals
  the permit's daily volume for all 1,096.
- **The last by API number.** TexNet gives its UIC number as `00012607`, a digit short of RRC's `000126073`. The
  zero-padded `000012607` is a different well, plugged in 1986 in Andrews County, so numbers are never padded, and a test
  holds to that.

For the nearest reporting well, the row now sets two of its reported figures against its permit:
- the median and largest daily volume against the daily volume the permit allows;
- the median and largest daily maximum pressure against the surface pressure it allows (just one figure where every day
  reported the same).

The row words these as "a reported figure against a permitted limit, never spare capacity", and credits the permit to the
Commission's UIC records. A share never rounds to the limit when it is not the limit: 29,948 of 30,000 bbl reads 99.8%,
not 100%.

**Why the row counts the days above a limit.** Across the store:
- 106 of the 739 wells with a volume have a largest day above their permitted daily volume (105 since round 3 counts a
  day at a possible capped value apart, below). Some are twenty times over, and one has a median above it.
- 93 have a largest daily maximum pressure above the permitted surface pressure.

Some of that is injection, but much looks like entry error. One Yoakum County well's only day over is exactly 32,768 bbl
(2¹⁵, the number a capped 16-bit field produces). Every other day it reported 12,911 bbl or less.

So for each well whose largest figure went above a limit, the builder has TexNet's server count the days that did, and the
row says so: "the largest day's 131%, the only day of 295 above it". Of the 106, 35 have exactly one such day and the most
has 53 of 204. The row states the count, never a verdict; TexNet does not verify what operators report.

At the golden parcels, each permit was checked against RRC's own dataset on the Texas Open Data Portal (`givw-z9t4`, rows
updated 2026-10-27), and each figure against TexNet's export:

| Parcel | Permit | Volume, median / largest | Pressure, median / largest |
|---|---|---|---|
| Orla, UIC 000124914 | 30,000 bbl/day, 2,450 psi | 82% / 99.8% | 100% on every day reported |
| Gardendale, UIC 000126970 | 20,000 bbl/day, 2,455 psi | 7% / 11% | 41% / 48% |
| Tilden, UIC 000097720 | 1,640 bbl/day, 2,925 psi | zero volume on all 365 days | 90% / 124%, the only day of 363 above it |
| Stanton, UIC 000117418 | 30,000 bbl/day, 5,525 psi | 11% / 46% | 27% / 39% |

**Tilden's 124% is one day.** On 2026-02-06 the well reported 3,638 psig. Every other day it reported 2,712 psig or less,
93% of the permitted pressure. Nothing here is a finding of a violation.

The store was rebuilt on 2026-10-30 for the join. Every field it held before is unchanged, so every figure checked on
2026-10-29 still stands.

## Round 2, step 19: three control parcels (2026-10-30)

The plan asked for three parcels unlike the first five, every row checked against its source by hand as in step 8:
- **Kendall County, in the Hill Country** (29.95, −98.85, Cow Creek GCD). Every oilfield row should be silent or say an
  absence. Nine of the thirteen are silent, and the lens says "nothing on record" for each. Four speak, and each is borne
  out by its source: no disposal well within 5 mi; BRACS well 24056, an oil or gas hole the BEG logged, 4.4 mi away;
  one bottom spot 0.59 mi away that the Commission maps with only the county code where the API number goes; and the
  nearest M3 earthquake, 38.8 km away in 1982.
- **Yoakum County, under Sandy Land UWCD** (33.05, −102.75). This is one of the 14 districts whose rules require a permit
  for a frac-supply well (`frac_supply_requires_permit: YES` in `district_rules.yaml`, read from the rulebook whose sha256
  it records). Rule 3.1(b) puts a frac-supply well outside the rig-supply exemption, and Rule 5.0(a) asks a permit of
  every well that is not exempt. Tilden's McMullen GCD is another of the 14, so the set held one already; Yoakum adds a
  Permian one. The parcel sits on the Wasson field, with 400 bottom spots within a mile.
- **Reagan County, in the Midland Basin** (31.30, −101.55, Santa Rita UWCD), outside Martin County. It has 180 rig and
  frac supply reports within 5 mi, and 79% of the county's mining water in 2024 was reuse.

Each row's counts and nearest records were re-queried from:
- the Railroad Commission's tables (UIC, H-10, bottom-hole tests, bottom spots, W-3s, casing) and its GIS viewer;
- TWDB's well reports, BRACS Access tables and October layers, pumpage report, 2024 water use survey, 2027 plan workbook,
  and the GMA 2 and GMA 7 MAG reports (byte for byte the files `mag.meta.json` hashes);
- USGS ComCat and the produced-water database;
- TCEQ's contamination viewer, outfall layer and pending-applications page, and EPA ECHO;
- TexNet's own export, Sandy Land's register (counted live) and the two districts' rulebooks.

Every distance was measured here, from an envelope query, not by a service's buffer. That matters at the edge: Yoakum's
third TexNet well lies at 5.00 mi, and a point-and-radius query left it out.

**Six defects found and fixed.**
- **A merged salinity zone carried only its top unit.** BRACS well 24056's slightly saline 122–695 ft is four picks
  (Upper Glen Rose, Lower Glen Rose, Hensell Sand, Cow Creek Limestone), and the row named all of it the Upper Glen
  Rose. The store now keeps a merged interval's bottom unit beside its top one, and the row reads "from the Glen Rose
  Formation, Upper to the Cow Creek Limestone". Of the store's 20,106 zones, 2,141 merge pieces that name more than one
  unit, 948 of them in the band. In 29 of those, the top piece names none and the row used to borrow the name of the
  piece below. `bracs.json` was rebuilt from the same file (sha256 `8d7b20fc…`), and nothing else in it changed.
- **"Marked commercial" stood with the wrong clause.** "14 reported on Form H-10 …, 4 marked commercial" reads as 4 of the
  14. But the count is of all the disposal wells within 5 mi, on any H-10 they have filed: at Reagan, 4 of the 31,
  and only 2 of the 14 reporters. It now reads "11 with an active permit, 4 marked commercial on at least one H-10
  report". All five earlier parcels' counts were checked the same way: 56, 2, 4, 3 and 25.
- **A daily average was a barrel short.** Twelve months were averaged over twelve average months (365.25 days), so
  400,283 bbl read 1,096 a day where the window's 365 days give 1,097. A well that reported every month of the window
  is now averaged over the window's own days. Stanton's 1,422 became 1,423.
- **A tied peak year was named alone.** "Most in 2019 (22)" at Orla hid 2016's 22; it now reads "most in 2016 and 2019
  (22 each)". Yoakum's two reports, one in 2008 and one in 2014, no longer read "most in 2014 (1)".
- **A waterflood's supply wells were not counted as oilfield.** Sandy Land lists nine Yoakum County wells as "Water
  Flooding", supply for the secondary recovery of oil. They are now among the register's oilfield uses (9,095 wells
  became 9,104). A bare "Injection" or "Mining" is still not counted, because its label does not say the well is an
  oilfield one.
- **"1 of the disposal wells within 5 mi have measured theirs"** now reads "has measured it … at that well".

**What the checks found that is not a defect.**
- **Reagan's analyses: 24 of 26 in the band.** That count is on the store's coordinates, rounded to four decimals. At
  TWDB's own precision, BRACS 56353 lies 5.002 mi out, not 4.999, which would make it 23 of 25.
- **Yoakum's produced-water samples.** Four of the San Andres samples lie 2.1–2.9 mi outside the county USGS gives
  them, so the store's one-mile rule does not measure from them; that leaves 106 of 110.
- **Yoakum's injection points.** RRC's viewer shows 442 within 2 mi today against the store's 440 of September 16.
- **The register itself** has 5,581 rows today against the store's 5,575, with the oilfield counts unchanged.

**Not re-read** in step 19, and re-read at all eight parcels in round 3's step 24 (below):
- The SDR technical tables' depths to water and yields, which come from TWDB's SDR download.
- The usable-water bound's counts and percentiles. Its nearest well was read at source at both parcels: API
  42-501-33548's 520 ft and 42-383-35931's 597 ft.

All 104 golden rows read as checked. The five parcels' rows that these fixes changed were re-read before the fixture
was rewritten. Across the eight parcels the lens holds 113 facts, 82 of them a sentence. At Kendall, 4 of its 14 are a
sentence, and the rest are its absences.

## FracFocus from the real download (2026-10-30)

**The download.** Ethan downloaded `FracFocusCSV.zip` from FracFocus in a browser on 2026-10-29, which accepts its terms
(option A), and shared it from his Drive by link, because FracFocus's file host refuses this environment. The copy here is
443,443,982 bytes, the size Drive reports, with every member's CRC checked and sha256 `ce944d6e733f26be…`. It sits
unaltered under `data/water/raw/fracfocus/`, which git ignores. Its 18 members hold 3.5 GB of CSV, dated 2026-10-29,
FracFocus's export. Since round 3 (2026-10-30) the source of record is that zip as Ethan keeps it on his own computer, by its sha256; the copy this session read is temporary, and no Drive copy or link is a source.

**The columns against the readme.** The zip's own readme ("FRACFOCUS DATA DICTIONARY - Last updated: November 2023")
names three tables, and the files match it column for column:
- `DisclosureList_1.csv`: one row per disclosure, 251,907 of them.
- `FracFocusRegistry_1…15.csv`: one row per ingredient, each repeating its disclosure's header.
- `WaterSource_1.csv`: the water sources a disclosure states, FracFocus 4.0's addition of December 1, 2023.

The builder, written before the download, had guessed a different layout, and it would have misread this one:
- It read every table carrying the disclosure header, which here includes the 3.4 GB ingredient registry.
- It keyed copies on DisclosureKey and DTMOD. The real key is DisclosureId, a random GUID, and the download carries no
  modification time at all, so "keep the copy modified last" cannot be done.

It now reads DisclosureList and WaterSource, lists the registry by its columns, and never reads it. A build takes nine
seconds.

**Settling the copies.** In Texas, 123,795 disclosures make 122,084 jobs (on the well's 10-digit API and the job dates).
1,578 jobs have more than one disclosure:
- Where the copies agree on the volume, or only one copy states one, that volume stands.
- Where they differ, the copies filed on the latest form version (FFVersion) decide.
- Where those disagree too (254 jobs), the job is kept with no volume and counted as a conflict, never guessed or summed.
  At Orla, API 42-389-38256 has two disclosures of its February 2020 job, 19,657,827 and 15,741,166 gallons, and
  FracFocus's own registry shows both.
- 95 jobs are placed more than a mile apart by their own copies (40 by 5 mi or more). They are kept and flagged and,
  like a job more than a mile outside the county it names (1,333), never measured from. Since round 3 a job is measured
  from where it lies within a mile of either the county it names or the county its API number codes, which leaves
  1,067 out (step 24, below).
- One disclosure is dated 3012. A job dated after the export is left out and counted.

**Water sources.** 11,935 jobs state where their water came from, in FracFocus's own seven categories: produced water,
then groundwater, surface water and "other", each under or over 1,000 TDS. The row gives each category's share of the
nearby jobs' base water, by volume:
- at Orla, produced water 51%;
- at Stanton, 67%;
- at Tilden, in the Eagle Ford, 3%, the rest groundwater and surface water.

These are the operators' own categories on FracFocus's form, not measured qualities, and the row says so.

**A fix found on the way.** `county_shapes.distance_m` measured a point's distance from a county against the edges its
containment test uses, and that test drops horizontal edges, which never cross its ray. So the distance ignored every
county line that runs due east-west, and Permian county lines are full of them. A job 0.67 mi south of Martin County's
straight south line read 1.61 mi out and was flagged as filed in the wrong county. Distance now uses every edge, and a
test holds it to Martin's south line.
- In this store it moved four jobs, two across the one-mile line.
- It moved none of TexNet's 1,097 wells.
- The parcel pipeline's misfiled-parcel test (`beyond_uncertainty`) shares the function. That test runs where the
  parcel index is converted, which is not in this checkout, so the next conversion picks the fix up.

**Checked at the golden parcels.** `frac_activity` is now the fourteenth golden row, 112 rows in all.
- At all eight parcels, a reader written apart from the builder recounted, from DisclosureList and WaterSource, the jobs
  within 5 and 10 mi, those stating a volume, the acre-feet, the median and the water-source shares. Every figure
  matches the row.
- FracFocus's own well registry (`fracfocus.org/api/api/FracFocus/WellByApiNumber`, the well search's own data call)
  returns the same disclosure, end date and gallons for each parcel's nearest and latest job.
- At Kendall no job lies within 10 mi, and the row is held silent.

| Parcel | Within 5 / 10 mi | Base water within 10 mi | Water sources by volume (form 4) |
|---|---:|---|---|
| Orla | 452 / 1,700 | 82,771 acre-ft, median 17.1 million gal a job | produced 51%, groundwater under 1,000 TDS 20%, over 17% |
| Gardendale | 500 / 1,653 | 38,093 acre-ft, median 2.1 million gal | produced 49%, surface water 25%, groundwater 24% |
| Fort Stockton | 4 / 93 | 4,802 acre-ft, median 21.6 million gal | groundwater under 1,000 TDS 51%, produced 49% |
| Tilden | 333 / 1,224 | 31,139 acre-ft, median 7.0 million gal | groundwater 35% and 30%, surface water 32%, produced 3% |
| Stanton | 520 / 2,524 | 123,877 acre-ft, median 18.7 million gal | produced 67%, groundwater under 1,000 TDS 22% |
| Yoakum | 304 / 819 | 1,304 acre-ft, median 69,078 gal | groundwater over 1,000 TDS 41%, under 39%, produced 20% |
| Reagan | 325 / 1,132 | 58,454 acre-ft, median 18.1 million gal | produced 38%, groundwater 26% and 20% |

The county coverage gains two columns, `frac_jobs` (197 counties) and `frac_jobs_with_water_sources` (137), declared in
`gaps.yaml`.

## Round 3, step 24: round 2's open checks (2026-10-30)

### 1. The golden rows, every figure re-read at source

Round 2 left three figures as the stores' readings. All three are now re-read at all eight parcels, and `golden/oilfield_parcels.json` says so.

**RRC's injection points.** The store was refreshed first: 48,664 points on 2026-10-30 (46,772 Injection/Disposal and
1,892 Commercial Disposal), against 48,790 on 2026-09-16. Then RRC's viewer was queried at each parcel by envelope,
with every distance measured apart from the builder. That found a defect: **the row counted points, not wells.**
- RRC maps 1,891 of its 1,892 commercial disposal facilities on both layers at the same spot.
- It maps 417 wells at more than one spot on the injection layer: 931 points, a median 305 m apart.
- So Orla's "22 within 1 mi, 46 within 2 mi" were 15 and 32 wells. Tilden's 2 points are 1 well, Stanton's 10 are 6,
  and Yoakum's 139 and 442 are 138 and 440 wells. Yoakum's September count of 440 was points too.

`disposal.nearby` now counts wells by API number, and a well on both layers at the nearest spot is named as the
commercial facility it is. The row says "N wells within 1 mi", and a test holds it. All eight parcels now match the
viewer: the nearest point, the counts, and the nearest commercial facility. Yoakum's nearest reads 112 m on the store's
five-decimal coordinates and 113 m at the viewer's precision.

**The usable-water bound.** It was recomputed at all eight parcels from RRC's casing table (`u9m4-xnh6`, by API number
for every well within 2 mi). Each well sits at its surface hole: layer 9 for a horizontal or directional well,
searched 8 mi out, and layer 1 for the rest. The surface string was chosen by the builder's stated rule, in a reader
written apart from it.
- Every count, year span, median, middle 80%, range and nearest well matches.
- Fort Stockton and Kendall stay silent: 3 and 0 wells located within 2 mi, none completed since 2014 with a readable
  surface string.
- A first pass placed every well by layer 1 and disagreed at four parcels: Orla 93 against 59, Tilden 12 against 11,
  Stanton 169 against 126, Reagan 55 against 39. Layer 1 marks a horizontal well away from its surface hole, toward
  the lateral, while surface casing is set at the surface hole. So the store's placement is the right one, and the first
  pass was the error.

**The SDR technical tables.** Recomputed from TWDB's `SDRDownload.zip`, read 2026-10-30: 152,178,501 bytes, sha256
`a346a1a6…`, its tables exported 2026-10-28.
- The reader streamed `WellLevels.txt` and `WellTest.txt` (never `WellData`, which carries names). It joined them by
  tracking number to the Rig Supply and Fracking Supply reports within 5 mi on TWDB's Public/WellReports.
- Orla, Gardendale, Fort Stockton and Tilden match exactly: reports, depths to water and their median, yield figures by
  kind, the median yield and the bands.
- Stanton and Reagan match over every report the tables of 2026-09-16 hold. The export of 2026-10-28 is newer:
  - at Stanton, one report (731158, completed 2026-05-14, a depth to water of 60 ft and no test) and one bailed test,
    given as a band, on a report the tables hold;
  - at Reagan, three reports (706212, 706216 and 729982: depths of 280, 285 and 220 ft, estimated yields of 15, 50 and
    35+ gpm).
- The row now names the tables' own read date: "the SDR technical tables (read 2026-09-16) hold 98 of them".
- The tables were not rebuilt on 2026-10-30. Their recheck is 90 days (due 2026-12-15), and a rebuild rewrites 77 MB of county
  shards after the 837,503-point well store is rebuilt first.

### 2. Step 15's points, answered

- **Round 1's step-6 reconciliations** were all done on 2026-10-29. They are recorded in "Reconciliations" above,
  items 1–6:
  - 40,978 against 46,771 supply reports: the plan summed overlapping county boxes;
  - 7 TCEQ applications confirmed against the Sierra Club's 8;
  - the open-data host is data.texas.gov, using the "RRC-" prefixed copies with their rows-updated dates;
  - Gardendale's and Stanton's boundaries are RRC's own shapefiles;
  - the ½-mile review and the two-mile list are as RRC's page and template state them;
  - Middle Pecos's 547 confidential rows are counted by use: 66 Rig Supply, 11 Fracking Supply.
- **The bookkeeping for `daily_injection` and `frac_activity`** is all in place.
  - freshness: TexNet monthly, rechecked every 30 days; FracFocus five days a week, rechecked every 30 days by hand on
    Ethan's computer (step 28; it was 90 until round 3).
  - `site-fields.md`: an entry each, generated from the row's docstring and regenerated on 2026-10-30.
  - `data-rights.md`: a row each.
  - `gaps.yaml`: two NOT_APPLICABLE county columns each. `frac_jobs`'s note is updated for the county rule below.
- **The 49 districts with oilfield blocks reach 173 of 254 counties** (`district_oilfield_rules_read`), and 80 counties
  have a district's frac-water answer (`district_frac_water_answered`).
- **The lens** holds 113 facts at the eight golden parcels, 89 of them a sentence (82 before FracFocus was built).
  - `frac_activity` sits in its demand part, labelled "Frac jobs (FracFocus)". `daily_injection` sits in the disposal
    part.
  - Both reach the oilfield presentation through the lens card, the map's popups through the leads export, and the
    portal's water section.
  - The developer presentation drops both, by key (`OILGAS_KEYS`) and by sentence, and the suite holds that.
- **CI.** On PR #2's branch, `tests.yml` runs only the smoke job for a pull request: runs 3156–3159 took 2.6, 3.4, 3.5
  and 3.6 minutes. The full suites are set to run on a push to main, nightly and on demand.
  - But the default branch, `main`, holds only its initial README. So no nightly run has ever fired (none is recorded),
    and "Run workflow" is not offered.
  - Until PR #2 merges, the full suites run only locally, in `platform/checks.sh` before each push.
  - Every push to PR #2 starts the smoke job, a docs-only push included: GitHub filters a pull request on its whole
    diff from `main`, not on the latest push. Round 3's first three pushes ran it in 3.0, 3.3 and 3.4 minutes (runs
    3160–3162, all passed), the third on a commit that changed only this file.

### 3. FracFocus: the county key, WGS84, and the jobs with no volume

**The county key.** A job names its county twice: the county filed with the disclosure (`CountyName`, typed by the
operator) and the county its API number codes (digits 3–5, the Railroad Commission's; Texas's API county codes are its
FIPS codes). The 1,333 were measured against the filed county alone. 414 jobs name a county other than their API
county. Measured each way:

| Rule | Jobs more than a mile outside |
|---|---:|
| the filed county | 1,333 |
| the API county | 1,111 |
| both | 1,067 |
| either | 1,377 |

- 266 jobs are out of the filed county only. A neighbouring county was typed (Hidalgo for Starr 15, Midland for Ector
  14, Martin for Andrews 11), and the point sits a median 5.4 mi outside the filed county, inside the API county.
- 42 are out of the API county only. The API number codes a county far off, a median 32 mi (Gonzales filed, Deaf Smith
  coded), while the point sits in the filed county.

So a job is now measured from where its point lies within a mile of either county. 1,067 jobs in 97 counties are left
out. The store is `fracfocus-tx-3`, and its `meta.placement` counts each kind. The change moved the golden parcels'
jobs:
- Gardendale: 500 within 5 mi and 1,653 within 10 became 509 and 1,664, and 38,093 acre-ft became 38,105.
- Stanton: 520 and 2,524 became 522 and 2,530; 123,877 acre-ft became 123,887.
- Yoakum: 304 and 819 became 306 and 823; 1,304 acre-ft became 1,305.
- Reagan: 1,132 within 10 mi became 1,134.
- Orla, Fort Stockton and Tilden are unchanged.

A reader written apart from the builder recounted every figure at all eight parcels under the new rule, and each
matches. The county's unplaced count matches once the one job each at Orla, Fort Stockton and Yoakum filed with no
position is added.

The jobs more than a mile outside, by filed county, as the filed-county rule counted them → as the two-county rule
counts them: Martin 132→100; Midland 113→71; La Salle 103→92; Reeves 90→89; Karnes 59→54; Gonzales 50→46; Irion 43→39; Andrews 41→35; Upton 41→24; Ector 38→31; Ward 36→27; Glasscock 33→24; Gaines 30→27; Webb 28→24; Hemphill 23→20; Howard 22→19; Culberson 21→20; Hidalgo 17→2; DeWitt 16→15; Dimmit 15→12; Reagan 15→11; Montague 14→7; Freestone 14→3; Atascosa 13→11; McMullen 12→7; Burleson 11→11; Roberts 11→11; Loving 11→10; Madison 11→10; Winkler 11→9; Dawson 10→10; Brazos 10→9; Wise 10→9; Pecos 10→7; Crane 9→9; Ochiltree 9→9; Crockett 9→8; San Augustine 9→7; Denton 8→7; Tarrant 8→3; Borden 7→7; Starr 7→5; Frio 7→4; Wilson 6→6; Rusk 6→4; Robertson 6→3; Fayette 5→5; Leon 5→5; Houston 5→4; Wheeler 5→4; San Patricio 5→1; Live Oak 4→4; Milam 4→4; Panola 4→4; Lee 4→3; Nacogdoches 4→3; Wichita 4→1; Grimes 3→3; Haskell 3→3; Lavaca 3→3; Moore 3→3; Parker 3→3; Limestone 3→2; Shelby 3→2; Stephens 3→2; Maverick 3→1; Mitchell 3→0; Yoakum 3→0; Archer 2→2; Grayson 2→2; Kenedy 2→2; Kent 2→2; Palo Pinto 2→2; Polk 2→2; Sterling 2→2; Zavala 2→2; Harrison 2→1; Kleberg 2→1; Harris 2→0; Angelina 1→1; Aransas 1→1; Austin 1→1; Brooks 1→1; Cherokee 1→1; Colorado 1→1; Cooke 1→1; Edwards 1→1; Fisher 1→1; Hockley 1→1; Hood 1→1; Jack 1→1; Johnson 1→1; Jones 1→1; Lubbock 1→1; Navarro 1→1; Nolan 1→1; San Jacinto 1→1; Terry 1→1; Throckmorton 1→1; Zapata 1→1; Bee 1→0; Cochran 1→0; Hutchinson 1→0.

**WGS84.** The Texas disclosures file their positions as follows:
- NAD27: 89,441, plus 5 spelled "Nad27". These are moved by pyproj's EPSG:4267 to 4269 transform.
- NAD83: 32,205, taken as filed.
- WGS84: 2,144, also taken as filed, as NAD83. In Texas WGS84 sits within about 1–1.5 m of NAD83, the size of the
  five-decimal rounding.

The store's `datum_rule` says so.

**The jobs with no volume.** 14,520 of the 122,084 jobs state no base-water volume.
- 13,890 of them are on FracFocus's first form, which most often left it blank: 13,890 of that form's 20,851 jobs, 5,427
  of them ending in 2011 and 8,411 in 2012.
- On the later forms: 232 of 35,308 on form 2, 397 of 46,188 on form 3, and 1 of 19,737 on form 4.
- 254 are the copies that disagree.

The row now says how many of its own jobs state none, so the acre-feet read as a floor: "1,670 that state a volume (a
median 17.1 million gallons a job); the other 30 state none, so the total leaves them out" at Orla.

### 4. Water quality and the USGS samples

The oilfield water-quality row does not read the USGS produced-water samples. `oilfieldquality.py` imports only TCEQ's
contamination cases (`gw_contamination.json`), TCEQ's outfalls (`outfalls.json`) and EPA's SIC table
(`npdes_sics.json`), the three stores the golden check traces at all eight parcels. The samples are the produced-water
chemistry row's store (`produced_water_chem.json.gz`). That row was checked at USGS's database in round 1 and at the
controls in step 19 (Yoakum's 106 of 110), and is held silent at Kendall.

### 5. The water-use survey's recheck

The survey's county report with reuse (`water_use_sources.json`), the product TWDB revised without notice, has been
rechecked every 45 days since round 2 (2026-10-30). The same survey's planning workbook (`water_use.json`) moved from
90 days to 45 on 2026-10-30, beside the pumpage report.

The freshness check shows seven stores due and one missing, none of them oilfield:
- due: precipitation (`ghcn_precip`), climate divisions (`nclimdiv_county`), `npdes_permits`, `reservoir_history` and
  `twdb_recorder_wells`;
- missing: `reclaimed_auth.json`.

They are left to their own refreshes.

### 6. The county-distance fix and the parcel pipeline

The parcel pipeline's wrong-county test (`county_shapes.beyond_uncertainty`) was re-run over the county files this
checkout holds. These are Blanco, Burnet, Gillespie, Real and Travis, 983 placed parcels; Martin is skipped. The test
ran with `county_shapes` as it stood before the fix and as it is now.
- It flags the same 3 parcels both times (Blanco 2, Travis 1).
- Nothing moves, and no offset changes by more than a metre.
- Those files are small subsets. The full county files are not in this checkout, so the full re-run is `python3
  platform/bulk/county_audit.py` wherever they are kept, and it already uses the fixed function.

### 7. TexNet's possible capped values

A day reported at 32,767, 32,768 or 65,535 bbl, at the edge of a 16-bit field's range, is now counted apart:
- on TexNet's server, grouped by well and value;
- never as a day over the permit;
- left out of the largest day set against the permit.

The day stays in the days, the barrels and the median as reported. The store is `texnet-injection-2`.

The rebuild of 2026-10-30 has the same window and the same 1,097 wells, 833 reporting, 739 with a volume and
1,772,422,675 bbl. It finds one such day statewide: UIC 000054994 in Yoakum County, 2025-12-23, at exactly 32,768.
Wells with a day over their permitted volume fall from 106 to 105, and that well's count is the only figure that
changed.

That well is the Yoakum golden parcel's nearest, and its row now reads "at most 12,911 (leaving out 1 day reported at
32,768 bbl …)" and "the largest day's 52%, leaving out the 1 day at a possible capped value", where it read 131%, the
only day of 295 above it. TexNet's daily table, read row by row, bears that out: 365 rows, 295 above zero, one day above
25,000 bbl, and the next largest 12,911 on 2025-10-05.

## Round 3, step 26: scheduled refreshes on GitHub Actions (drafted 2026-10-30, awaiting Ethan)

These are drafted, not committed, as the plan asks: Ethan sees the files and the minutes first.
- The workflow is `.github/workflows/oilfield-refresh.yml`, with its driver `platform/refresh.sh`, a change check,
  `platform/bulk/source_check.py`, and the change check's record, `data/water/source_checks.json`, declared in
  `freshness.yaml` as derived.
- Each job runs one source's builders and regenerates freshness and county coverage. Then come two checks:
  - the source's own stores refreshed: one still MISSING or STALE fails the run, and other sources' STALE stores are
    listed, never fatal;
  - the golden parcels: a row whose store moved is listed to re-read, and a row that differs with its stores unchanged,
    loses a lasting fact or stops being silent fails the run.
- When the source's stores changed, the job opens a pull request against the working branch from `refresh/<source>`,
  or rebuilds that branch and updates the one already open. The pull request names the golden rows left to re-read by
  hand, and is opened before a failed check fails the run. A refresh branch carrying anyone else's commits is left
  alone until its pull request merges. Nothing merges by itself.
- A failed run opens an issue, "Oilfield refresh failing: SOURCE", or comments on the open one.

**Where the schedules can run from.** GitHub fires a schedule only from the default branch, and `main` holds only its
first README. So Ethan chooses one of two routes:
- a small pull request to `main` holding the workflow file alone (the jobs check out the working branch, where the
  driver lives); or
- schedules that start when PR #2 merges, with refreshes run by hand (`sh platform/refresh.sh SOURCE`) until then.

Either way:
- "Allow GitHub Actions to create and approve pull requests" has to be on, under Settings → Actions → General.
- A pull request opened with the workflow's own token starts no other workflow, so the refresh job itself carries the
  two checks a store needs.

| Source | Cadence | Runs on | Builders |
|---|---|---|---|
| Earthquakes (USGS ComCat, TexNet's events as its catalog `tx`) | daily | Actions | `build_seismicity.py` |
| TexNet daily injection (rolls the twelve-month window) | monthly | Actions | `build_texnet_injection.py` |
| RRC's open-data UIC, wellbore and casing sets, and the injection points | monthly | Actions | `build_uic.py`, `build_uic_tests.py`, `build_rrc_wellbores.py`, `build_surface_casing.py`, `build_disposal.py` |
| TCEQ pending TPDES applications | weekly | Actions | `build_produced_water_permits.py` |
| TWDB pumpage and water-use survey | monthly, inside their 45-day recheck | Actions | `build_gw_pumpage.py`, `build_water_use_sources.py` |
| BRACS database and map layers | quarterly | Actions | `build_bracs.py`, `build_bracs_gis.py` |
| Seismic Response Areas and RRC's disposal documents | monthly change check | Actions | `build_sra.py`, `source_check.py rrc` |
| District rulebooks | quarterly change check | Actions | `source_check.py rulebooks` |
| RRC Oil/ICE violations | weekly at RRC; by hand with the files below | a cloud session since 2026-11-08 | `build_violations.py --fetch`, after the Full Wellbore's |
| RRC drilling permits, Full Wellbore, W-10/G-10 | monthly, by hand | Ethan's computer (step 27); all three from a cloud session since 2026-11-08 | `build_protection_depths.py --fetch`, `build_drilling_permits.py --fetch`, then `build_well_tests.py --fetch`, which joins through the Full Wellbore download |
| RRC Production Data Query dump and horizontal permits (the wells store, then the design read); RRC H-8 workbooks | monthly, by hand; the H-8 workbooks quarterly | a cloud session since 2026-11-09 | `build_oil_wells.py --fetch` after the three above and FracFocus, then `build_oil_design.py` (scikit-learn 1.5.2) and `build_h8_spills.py --fetch` |
| FracFocus | monthly, by hand | Ethan's computer (step 28) | `build_fracfocus.py` |
| Mesa UWCD's rulebook (published on Google Drive) | quarterly, by hand | a person | the change check lists it |

**The change check was run on 2026-10-30 against the real sources.**
- Rulebooks: 48 of the 49 oilfield blocks' documents still hash to the sha256 recorded beside them, and Mesa's is listed
  for a person. Gonzales County's Dropbox share is fetched in its direct-download form; the share page itself is HTML
  that differs on every load.
- RRC: 5 documents are unchanged. The 2025-05-15 notice has no hash recorded, so the check records today's. The two
  pages' linked documents are recorded as the baseline.

**Reviewed after the first drafts were shown (2026-10-30), and fixed in them:**
1. *Every job would have failed from 2026-11-13.* The freshness check failed the run when any store anywhere was
   STALE. `drought.json`, the gauge conditions and `reservoirs.json` (7-day rechecks, refreshed outside this workflow)
   turn STALE on 2026-11-13, and FracFocus, refreshed by hand, once more than 60 days pass after a read. Now only the
   source's own stores can fail its job.
2. *A failed golden check passed.* It ran behind `| tee`, and plain `sh` has no `pipefail`. Its status is now kept.
3. *Each job's second run would have failed.* A shallow, single-branch checkout tracks no `refresh/` branch, so a bare
   `--force-with-lease` refuses to replace one that exists ("stale info", reproduced). The lease now names the tip read
   just before the push.
4. *A re-read pushed to a refresh branch would have been overwritten* by the next run. Such a branch is now left alone,
   and a failed GitHub API call stops the run instead of reading as "no one else's commits".
5. *The failure email depended on authorship.* GitHub mails a scheduled run's failure to whoever it counts as the
   schedule's author, and the commits made in these sessions are authored "Claude". The issue reaches Ethan as the
   repository's owner.
6. *The change check's record* needed a freshness declaration, without which `water_freshness.py` refuses to write.
   Its dates are now `changed_on`, since the file is written only when a result moves. A document with no recorded
   hash is compared with the hash first seen, and a host that does not answer keeps its last result instead of reading
   as a change.
7. *One bad answer from a host read as a revised rulebook.* On a re-run, Llano Estacado UWCD's host answered 7 KB once,
   with HTTP 200, between full fetches of its 131 KB rulebook. A document now reads as changed only when it opens as
   its kind (a PDF as a PDF) and two fetches agree on its new hash, and a page's list of documents only when two
   fetches agree on it. A server built to answer badly on purpose holds the check to that, in eight cases.

The baseline was re-run with all of this: 48 rulebooks the same and Mesa's by hand, and the RRC documents the same. Two
runs in a row then wrote nothing, so the first scheduled run opens no pull request over a status word.

Tested in a stand-in repository: the real driver with stub builders and checks, a stand-in for `gh`, and shallow
single-branch clones as `actions/checkout` makes them. Eight cases behaved as intended: a first run, a second, a
re-read on the branch, after a merge, a failed golden check, the source's own store stale, nothing changed, and the
GitHub API down.

**Minutes.** About 180 a month for the refresh jobs, about 120 of them the daily earthquake job; about 75 with
earthquakes run weekly instead. Merging their pull requests adds about 40: about 220 in all, or 115.
- Each job spends about 3 minutes on checkout, Python and the checks around its builder, and GitHub bills a job by the
  whole minute.
- Measured on 2026-10-30: the earthquake builder 29 s, TCEQ's 6 s, TexNet's 2 min 45 s, the injection points 1 min 31 s.
- RRC's larger sets, TWDB's and BRACS's are estimates until their first runs.
- Merging a refresh pull request into the working branch is a push to PR #2, so it starts PR #2's smoke job: about 3.5
  minutes, billed as 4. About ten merges a month (the earthquake pull request weekly, the rest as they come) make the
  40.

**Done when** Ethan approves the files and the route to `main`, each job has run once and passed, and this table is
the schedule.

## Close the phase (round 3, step 29)

| Condition | Status |
|---|---|
| FracFocus built from the real download and hand-checked | Done in round 2; its county rule and no-volume wording re-checked at all eight parcels in round 3 |
| §7's permits in, or declined with a reason | Step 27, on Ethan's computer |
| §9 has a bound or per-well depths | Met by the casing bound, re-read at all eight parcels in step 24. The Full Wellbore file carries per-well depths (`WBFRESH`) and their builder is written (Part B); the store comes in step 27, and came from the cloud on 2026-11-08 ("The protection depths from RRC's Full Wellbore file", below) |
| BRACS current, and every golden row checked at source | Done (step 24): 112 rows, every figure re-read; the SDR technical tables' next read is due 2026-12-15 |
| Refreshes scheduled; freshness and golden checks green | Drafted (step 26) and revised after review, awaiting Ethan's approval and the route to `main`; both checks green |
| CI green on PR #2 | Green: runs 3160–3163 passed on this round's pushes |
| §12 recorded as paused | Done |

## Round 3, Part B: what RRC's manuals already answer (read 2026-10-30)

RRC's download server (`mft.rrc.texas.gov`) refuses this environment, but the data-sets page and the manuals on
`rrc.texas.gov` answer here. So step 27's questions about what the files carry are answered from the manuals; the files
themselves wait for Claude Code on Ethan's computer. (On 2026-11-08 the server answered the cloud session, and §9's
checklist below was done here: "The protection depths from RRC's Full Wellbore file", near the end of this file.)

- **§9, protection depths per well: the segment is there.** The Full Wellbore manual (`wba091`, "Last updated May 20,
  2019", sha256 `71891d48…`) has segment 11, `WBFRESH`, "Well Bore Usable Quality Water Protection". It recurs per well,
  in 30 bytes:
  - a counter;
  - `WB-TWDB-DATE`, the "date of letter from Texas Department of Water Resources which indicates depths at which water
    needs to be protected";
  - a code saying field rules are in effect;
  - `WB-UQWP-FROM` and `WB-UQWP-TO`, the top and bottom of the usable-quality water interval, in four digits.

  The same file also carries the plugging segment's usable-water depths (`WB-PLUG-FRESH-WATER-DEPTH`, with the zone's
  top and bottom) and the H-15 report's `WB-H15-BASE-USABLE-WATER`. The letter dates will show how much of it is the
  old Department of Water Resources' work rather than the Groundwater Advisory Unit's. The file is ASCII or EBCDIC,
  weekly, and the manual mentions COMP fields in segments other than these two, so the first real file is checked
  before the store is trusted.

  **Built ahead, from the manual (2026-10-30):** `platform/bulk/build_protection_depths.py` reads the root and `WBFRESH`
  records into `data/water/protection_depths.json.gz`.
  - It handles ASCII or EBCDIC, one record a line or fixed 247-byte records, and a .zip or .gz as is.
  - It places each well at its surface hole from the casing store, else its bottom spot.
  - It refuses a file that does not open on a root record, or whose intervals are not digits.

  `platform/etl/protectiondepths.py` puts the wells within 2 mi first on the usable-water line: how many, the depth to
  which usable-quality water must be protected there (each well's deepest bottom, the median and range), and the
  letters' dates. The casing bound follows. The ETL suite holds both to records built to the manual's layout, and
  without the store the line reads as it does today.

  **Step 27's checklist for §9**, on Ethan's computer:
  1. Download the Full Wellbore file (ASCII) into `data/water/raw/rrc_wellbore/` and run the builder.
  2. Read its counts: roots, `WBFRESH` records, unreadable intervals and letter dates. Check three wells' intervals
     against RRC's own well records.
  3. Add `data/water/protection_depths.json.gz` to the usable-water row's stores in `oilfieldlens.PARTS` (the suite's
     lens check asks for it).
  4. Re-read the golden parcels' usable-water rows at source and run `goldenparcels.py --write`.
  5. Add a `data-rights.md` row, then commit the store.
- **W-10/G-10: the files carry test water.**
  - The Oil Well Status file (OLA001: 26 months of W-10s, 110-byte fixed records, EBCDIC, zoned decimals) has
    `W10-DAILY-WATER`, "the barrels of water produced by the well" on the potential test. It sits beside the test date,
    the test's type (initial, retest or survey) and the daily oil.
  - The Gas Well Status file (GSA018) has `G10-DLY-WTR`, the daily water during the G-10 test.
  - Step 27 builds per-well test-day water rates by area, labelled as test-day rates and never annual volumes.
  - A W-10 record is keyed by district, lease and well number, with no API number. Placing it needs the Full Wellbore
    file's well-ID segment (21, `WBWELLID`: oil district at positions 4–5, lease at 6–10, well number at 11–16, under
    each root's API number), so the W-10 build follows the Full Wellbore read.
  - Built 2026-11-08 ("Produced water on test", below). Segment 21 holds 81 percent of the W-10s' keys; the completion
    segment (02) holds them all.
- **§7, drilling permits.** The Master and Trailer with latitudes and longitudes (OGA049M, sha256 `760a2536…`) carries
  the surface location in NAD27 (`DA-SURF-LOC-LONGITUDE`, `DA-SURF-LOC-LATITUDE`) and `DA-PERMIT-SPUD-DATE`, which the
  build moves to NAD83. It comes as an end-of-month file and a nightly file. The pending permits (with latitudes and
  longitudes, twice daily) and the horizontal permits (monthly) are separate files. The layout, for step 27's reader:
  - 510-byte records keyed by their first two bytes.
  - Record 02, `DAPERMIT`: the permit number at positions 5–11, the issue date at 132–139 and the spud date at 156–163
    (CCYYMMDD).
  - Record 14, `DAW999A1`: the surface point from RRC's GIS, two 12-column values with seven decimals. They are NAD27
    and unsigned, so longitude needs its sign checked on the first real record.
  - The root (01) and permit segments carry operator and lease names, which the reader steps over and never keeps.
- **Optional:** the Production Data Query Dump (CSV, the last Saturday of each month) and the Oil/ICE inspections file
  (weekly) are listed on the same page.

Each dataset's download link is an `mft.rrc.texas.gov/link/…` address on that page. Steps 27 and 28 are written for
Claude Code on Ethan's computer, in a clone of the repo on the working branch, with the builders' Python requirements
and Playwright's Chromium.

## Round 3, section 6: what answers from here (probed 2026-10-30)

The later additions come after step 29. Their sources were tried once from the cloud session, to say which can be
built here:

| Addition | Address tried | Answer |
|---|---|---|
| USGS FracFocus release, as a de-duplication cross-check | ScienceBase item `5f628a3682ce38aaa236459f` | 200. It is "FracFocus Fluid Data for the Permian Basin, New Mexico and Texas, 2009-2019" (published 2020-09-30), so it checks the Permian jobs only, not the state |
| Basin label (Delaware vs Midland) | EIA's `PermianBasin_Boundary_Structure_EIA.zip`, and its map-layer page | 404 for the file at that address, 503 for the page: not settled. The boundary files' current address is to be found |
| TexNet High Resolution Catalog | `hirescatalog.texnet.beg.utexas.edu` | no connection |
| Haul distance to commercial disposal | OpenStreetMap's Overpass API (`overpass-api.de`) | no connection |
| New Mexico side of the Delaware Basin | the Oil Conservation Division's `ocdimage.emnrd.nm.gov` | 403, refused; not retried |

So only the USGS release can be built from here as things stand. The others wait for another route, or for Ethan's
computer.

## Round 4, step 30: the freshness check past 2026-11-13 (2026-10-30)

`water_freshness.py --as-of YYYY-MM-DD` now gives the statuses as they will stand on that date, with the stores as they
are. It writes nothing, since both of its outputs describe today. With `--check` it exits 1 when a store will be STALE
by then, which is past twice its recheck.

**Before today's refreshes.**
- As of 2026-11-13, 4 stores would have been STALE: `drought.json`, `reservoirs.json` and the two gauge-condition
  files, all rechecked every 7 days.
- As of 2026-12-31, 19 would have been.

**After them,** as of 2026-11-13 none is STALE: 10 are DUE, past their recheck but not twice it. 2 are MISSING:
`protection_depths.json.gz`, not yet built (step 36; built from the cloud on 2026-11-08), and `reclaimed_auth.json`,
which is not an oilfield store and was missing before this round. So the first date is met once these stores are committed.

As of 2026-12-31, 18 are STALE:
- rechecked every 7 days: `drought.json`, `reservoirs.json`, and the gauge conditions with their rows;
- every 14 days: `pws_restrictions.json`;
- every 30 days: `plan_reviews.json`, `reservoir_history.json`, `texnet_injection.json.gz`, `seismicity.json.gz`,
  `produced_water_permits.json`, `fracfocus_tx.json.gz`, `npdes_sics.json`, `npdes_permits.json`,
  `twdb_recorder_wells.json.gz`, and the GHCN precipitation series with their rows;
- every 35 days: the climate-division county series with its rows.

A refresh made today would hold only the climate divisions to 2026-12-31, since a store rechecked every 35 days is STALE
70 days after its read. It cannot hold the rest:
- a store rechecked every 7 days is STALE 14 days after its read;
- one rechecked every 14 days, 28 days after;
- one rechecked every 30 days, 60 days after, so a read of 2026-10-30 is STALE on 2026-12-29.

They need the schedule (step 31) or a person, by the dates below.

**Which checks fail when a store goes STALE.**
- Neither `platform/checks.sh` nor CI's smoke job runs `water_freshness.py --check`, so neither fails on a STALE store.
- The golden check does not read the date: with the clock moved to 2026-11-13, 2026-12-31 and 2027-06-30 it passed, 120
  rows as checked.
- The ETL suite does read it. It checks that `platform/docs/water-freshness.md` re-renders at its own build date and is
  at most 45 days old. With the clock moved, the whole suite passed as of 2026-11-13. As of 2026-12-31 exactly one
  check failed: this one, on a page 62 days old. No other check in the suite reads the date. So the page has to be
  regenerated and committed by 2026-12-14, and again within every 45 days. Every refresh does that, and so does each
  pull request the refresh workflow opens.
- The clock was moved for the checks by a `sitecustomize.py` in the scratchpad that offsets `time.time`, which is what
  `date.today()` reads. It is not in the repository.

**Refreshed today in the cloud session:**
- `drought.json`, `reservoirs.json`, and the gauge conditions with their rows;
- `water_use.json`, `pws_restrictions.json` and `plan_reviews.json`;
- `reservoir_history.json`: TWDB's site answered HTTP 500 for Conroe's series on the first run, and the builder wrote
  121 of its 122 reservoirs without failing; a re-run fetched it. A missing series leaves its reservoir out rather than
  stopping the build, which is worth changing;
- the well-point store (`wells.json`, gitignored, and its committed meta), the SDR technical tables and the oilfield
  supply-well store (step 31). The supply-well store came out byte for byte the same.

Three stores were left as they were: `twdb_recorder_wells.json.gz`, the GHCN precipitation series and the
climate-division county series (`nclimdiv_county.json.gz` with its rows). The ETL suite pins dozens of their values, so
keeping a refresh means first re-reading every one of those at TWDB and NOAA:
- for the recorder wells, the well counts and one Dallam well's whole series;
- for GHCN, Kerrville's and Thorndale's station records;
- for the climate divisions, Kerr County's PDSI and SPI for the latest month, and the counties in each drought class.

The recorder wells and the climate divisions were refreshed, and the refreshes are set aside in the scratchpad. The
climate-division refresh added September 2026 and failed eight checks pinned to August. The GHCN run was stopped
partway, after 1,709 of its 2,805 stations, and wrote nothing. (This record first said all three were refreshed.)

All three were read on 2026-09-22. As of 2026-11-13 they are DUE, not STALE. They turn STALE on 2026-11-21 (the
recorder wells and GHCN) and on 2026-12-01 (the climate divisions, rechecked every 35 days). Today's recorder run found
410 inventoried wells, 408 read and 305 active. One well, 5747310, has a first reading that differs from TWDB's
download table; it is kept in the scratchpad for that re-read. (It was this run's own cut-off download; see round 5, step 42.)

Two of the kept refreshes needed more than a rebuild:
- *The gauge refresh moved figures the ETL suite pins.* The class counts, Kerrville's and Austin's flows and their
  percentiles were re-read at USGS's daily-values and statistics services, and the pins were updated to them (Kerrville
  85.2 cfs on 29 October 2026, between its 25th and 75th percentiles; Austin 287 cfs). A weekly refresh by hand means
  that re-read every week, about a quarter of an hour, until those pins move to a fixture. Moving them is a change to
  the suite, so it waits for Ethan.
- *One TCEQ plan-review document (368958) dropped its connection.* The store recorded it under `problems`, and a re-run
  that read every other page from its cache fetched it: 920 documents in 858 chains, no problems.

**What still needs a person, and by when.** Until the refresh workflow runs (step 32), the oilfield stores on its
schedule are refreshed by hand from the cloud session, each before its STALE date in `water-freshness.md`. The driver,
`platform/refresh.sh`, is one of step 26's drafts and is not in the repository until step 32, so a session without the
drafts attached runs each store's builder as `platform/RUN.md` lists it. The stores outside the workflow:

| Store | Recheck | STALE from | Refresh by, to stay clear through 2026-12-31 | Who, where |
|---|---|---|---|---|
| `drought.json`, `reservoirs.json`, `gauge_conditions.json.gz` and its rows | 7 days | 2026-11-13 | weekly, the last on or after 2026-12-17; the gauge pins re-read each time | a Claude Code cloud session |
| `pws_restrictions.json` | 14 days | 2026-11-27 | every two weeks, the last on or after 2026-12-03 | a cloud session |
| `plan_reviews.json`, `reservoir_history.json` | 30 days | 2026-12-29 | once on or after 2026-11-01, then monthly | a cloud session |
| `twdb_recorder_wells.json.gz`, `ghcn_precip.json.gz` and its rows | 30 days | 2026-11-21 | by 2026-11-21, then monthly, with the ETL suite's pins for them re-read at TWDB and NOAA | a cloud session |
| `nclimdiv_county.json.gz` and its rows | 35 days | 2026-12-01 | by 2026-12-01 (a read after 2026-10-22 holds to 2026-12-31), with the suite's eight pinned checks re-read at NOAA's nClimDiv files | a cloud session |
| `npdes_permits.json` | 30 days | 2026-11-15 | by 2026-11-15, then monthly | a session with room for EPA's 358 MB national zip, which has no Texas extract: a fresh cloud container, or Ethan's computer |
| `fracfocus_tx.json.gz` | 30 days | 2026-12-28 | monthly, the first by 2026-11-29 (step 37) | Ethan downloads it in a browser; Claude Code on his computer builds |
| `protection_depths.json.gz` | 35 days | missing (not yet built); read 2026-11-08, due 2026-12-13 | step 36; weekly from a cloud session since 2026-11-08 (`--fetch`) | Claude Code on Ethan's computer; a cloud session since 2026-11-08 |
| `platform/docs/water-freshness.md` | the ETL suite's 45 days | 2026-12-15 | regenerated and committed by 2026-12-14, and with every refresh | whoever refreshes |

`reclaimed_auth.json` is also missing. It is not an oilfield store, and it was missing before this round.

## Round 4, step 31: every oilfield input on the schedule (2026-10-30)

**Every store an oilfield row reads now has a place.** The 33 paths below, grouped by job, come from the golden rows'
traced stores and the oilfield lens's declared ones. The drafts carry the new jobs; they stay uncommitted until
Ethan's OK (step 32).

| Store | Place | Cadence | Job or person |
|---|---|---|---|
| `seismicity.json.gz` | schedule | daily, or weekly (Ethan's choice) | `earthquakes` |
| `texnet_injection.json.gz` | schedule | monthly | `texnet` |
| `uic_wells.json.gz`, `uic_tests.json`, `rrc_wellbores.json.gz`, `surface_casing.json.gz`, `disposal_wells.json`, `orphan_wells.json.gz` | schedule | monthly | `rrc` (the orphan list after the bottom spots its datum check reads) |
| `produced_water_permits.json` | schedule | weekly | `tceq` |
| `gw_pumpage.json`, `water_use_sources.json` | schedule | monthly | `twdb` |
| `bracs.json`, `bracs_geology.json`, `bgpz.json` | schedule | quarterly | `bracs` |
| `sra.geojson` with its meta; `rrc_swd_rules.yaml` | schedule (rebuild; change check) | monthly | `sra`: the rings rebuilt, RRC's documents checked; a changed document is re-read by a person |
| `district_rules.yaml` (the oilfield blocks) | schedule (change check) | quarterly | `rulebooks`; a changed rulebook is re-read by a person, and Mesa's, on Google Drive, by a person each quarter |
| `gcd.geojson` | schedule (change check) | quarterly | `rulebooks` watches TWDB's district shapefiles by their hash; a new edition is rebuilt by hand |
| `sdr_tech.json`, `sdr_tech/`, `oilfield_supply_wells.json.gz` | schedule | quarterly | `sdr` (new): the well store first, then TWDB's export, the tables and the supply wells |
| `npdes_sics.json` | schedule | monthly | `epa` (new): one member of ECHO's zip, read by range requests |
| `gw_contamination.json`, `outfalls.json` | schedule | quarterly | `tceq-quality` (new) |
| `swp_2027.json` | schedule | every four months | `swp` (new) |
| `fracfocus_tx.json.gz` | by hand | monthly | Ethan's computer (step 37) |
| `produced_water_chem.json.gz` | by hand | yearly, the next check by 2027-10-29 | a cloud session: USGS publishes a new version every one to five years |
| `district_fees.json`, `district_fee_schedules.json` | by hand | yearly | a cloud session; several districts post their fee documents on Google Drive, which is cited and not fetched |
| `data/mag/` (the 2021 MAG table and its meta) | static | — | the 2021 joint-planning cycle is closed; the next cycle's MAGs replace it when TWDB adopts them |
| protection depths per API (§9) | by hand | monthly | Ethan's computer (step 36), when built; built 2026-11-08 from a cloud session, which `--fetch` serves weekly |

**The SDR technical tables, refreshed from TWDB's current export** (152,195,241 bytes, sha256 `ce363b17…`, its tables
exported 2026-10-29):
- First the well-point store, which places each report: 841,060 reports (590,970 reported, 122,693 plugged, 127,397
  plugging reports alone), completions to 2026-10-28, in 916 s.
- Then the tables (204 s) and the supply-well store (15 s), which came out byte for byte the same.
- The four newer reports are in: Stanton's 731158, and Reagan's 706212, 706216 and 729982. Stanton's row now reads
  "hold 233 of them", with a depth to water on 127. Reagan's reads "hold 180", with depths on 176 and 172 yield figures,
  127 of them estimated.
- **The golden rows were re-read.** Round 3's reader, written apart from the builder, ran again against today's export.
  It agreed with every figure in the six rows that carry the tables, but one at Stanton (below). The seventh stale row,
  Yoakum's, holds no report the tables carry. The facts and their sources are rewritten, and the golden check reads all
  120 rows as checked.

**A correction to round 3.** Round 3 put one bailed test at Stanton down to the export being newer than the tables.
It is not newer:
- it is report 268609's bailed yield, written "80-40", on a report completed 2011-10-11;
- `build_sdr_tech.py` reads a band only from low to high, so it refused this one in September's tables and refuses it
  in today's;
- the separate reader takes a band either way, so it counts 73 figures and 7 bands where the row says 72 and 6.

The row keeps the builder's reading. "80-40" may be a band written backwards, or two figures, and the builder does not
guess between them.

**Setup, cut and measured.** CI's smoke job on run 3164 took 1 s to set up, 46 s to check out, 7 s for Python, 12 s to
install and 12 s for the golden check: about 66 s before any builder, not the 3 minutes estimated in round 3. The drafts
now cut it three ways:
- *a sparse checkout* of the code and the stores a refresh reads: about 738 MB of the repository's 2.38 GB, leaving out
  `sources/` and `data/records/`;
- *the installed packages cached* (`actions/cache` on the Python location), so a hit skips the install;
- *the golden check only when a store changed.*

A job's overhead still comes to about a minute on a cache hit:
- the sparse checkout, about 15 s (estimated from the full checkout's 46 s for 2.38 GB);
- Python, 7 s, and the cache's restore;
- regenerating freshness (12 s, measured) and county coverage (14 s, measured);
- the golden check, 12 s more when a store changed.

So most jobs bill two minutes, and the SDR chain about 21.

**Minutes, updated.**
- Daily earthquakes: about 60 a month (30 runs, each 29 s of builder and the overhead, two billed minutes).
- The other jobs: about 45 a month. The measured builders are earthquakes 29 s, TCEQ 6 s, TexNet 2 min 45 s,
  the injection points 1 min 31 s, the orphan list 7 s and the SDR chain about 19 minutes a quarter. The RRC open-data
  sets, TWDB's, BRACS's, EPA's, TCEQ's water-quality stores and the State Water Plan stay estimates until their first
  runs (step 32).
- Merging the refresh pull requests starts PR #2's smoke job, about 4 billed minutes each: about 40 a month.
- So about 145 a month with daily earthquakes, or 95 with weekly ones, against round 3's 220 or 115.

The SDR job runs longest, so the drafts raise the job's timeout from 45 to 60 minutes. A timeout costs nothing unless a
run hangs.

Round 3's eight stand-in cases were re-run with the updated driver, and each behaved as before. They use a scratch
repository, stub builders, a stand-in for `gh`, and shallow single-branch clones. The cases: a first run, a second, a
re-read left alone, after a merge, a failed golden check, the source's own store stale, nothing changed, and the GitHub
API down.

## Round 4, step 33: small fixes and records (2026-10-30)

1. **Which of a well's spots sets its distance.** The nearest one. A well mapped at more than one spot counts within a
   mile, or two, when any of its spots does, and the nearest well is measured to its nearest spot (`disposal.nearby`'s
   docstring). The ETL suite holds it with a well mapped at two spots, one inside a mile and one outside, beside a well
   whose two spots both lie between one and two miles: one well within a mile, two within two, the nearest at the near
   spot.
2. **The three parcels the wrong-county test flags** are flagged rightly. In each, nearly all the land lies in the
   neighbouring county, which the pipeline's `county_geom` already names:
   - Blanco …1001: 92% of its 895-acre polygon is in Gillespie County, 226 m past the allowance (offset 223.2 m);
   - Blanco …7401: 98% of 687 acres is in Kendall County, 110 m past (141.1 m);
   - Travis …0111: 99% of 534 acres is in Hays County, 107 m past (827.4 m).
3. **`[skip ci]`** goes in the message of a docs-only commit to save a smoke run. GitHub honours it on a pull request
   when it is in the head commit, and the skipped check then stays "Pending". So it is never used on a commit that needs
   CI, or on the one right before a merge.

   GitHub finds the marker anywhere in the message, body included, so a message that only names it skips the run as
   well. `aae6c42e`, this round's code commit, named it in the line recording this item, and GitHub started no run for
   it. The next commit's message leaves it out, so the smoke job runs again on PR #2's head. A message that mentions the
   marker calls it "the skip marker" and never spells it out.
4. **Run 3164 passed.** The smoke job ran 17:49:56–17:53:34 on 2026-10-30. It got a runner, so the Actions budget was
   not the question.
5. **The full suites run only locally until `main` holds the code.** CI runs the smoke job on PR #2;
   `platform/checks.sh` runs every suite before each push.

## Round 4, step 34: additions from the cloud (2026-10-30)

**1. FracFocus jobs placed by API number: built.**
- *What moved.* place() leaves 1,156 jobs unmeasured: 1,067 more than a mile outside both counties they name, and 95
  whose copies lie more than a mile apart, 6 of them both. 426 of those are now measured from the Railroad Commission's
  location for their API number, which lies inside or within a mile of a county they name:
  - 345 at RRC's surface hole for a horizontal or directional well;
  - 81 at a vertical well's bottom spot.

  Both come from `surface_casing.json.gz`.
- *What stays out.* The other 730 have no location held: that store holds wells completed since 2014 with a readable
  surface string.
- *The record.* Each job so placed is marked `placed_by: "rrc_api"`. FracFocus's own point is kept as `ff_lat` and
  `ff_lon`, and its distance outside its counties stays FracFocus's. The zip is untouched.
- *By county.* Midland 55, Reeves 34, Irion 31, Martin 30, Webb 20, Glasscock 16, Upton 15, Ward 14, Burleson and
  Culberson 13, DeWitt and Gonzales 12. Martin's come from the statewide rule; no Martin County work was done.
- *The row.* The frac row now says how many of its jobs are placed this way. At the eight parcels:
  - jobs within 10 mi rose by 4 at Orla, 9 at Gardendale, 1 at Tilden, 19 at Stanton and 3 at Reagan;
  - Fort Stockton and Yoakum are unchanged within 10 mi;
  - each county's unmeasured count fell: Reeves 93 to 59, Ector 35 to 24, Pecos 8 to 4, McMullen 8 to 7, Martin 109
    to 79, Reagan 12 to 4.
- *The re-read.* Round 3's reader, written apart from the builder, was extended to place jobs the same way and agreed
  with every figure. Each of the 36 jobs placed so within 10 mi of a golden parcel was looked up at RRC itself: 26 on
  the GIS viewer's surface location (layer 9) and 10 on RRC-Well Bottom Location, each within 0.7 m of the store's
  position. The golden facts are rewritten, and the check reads 120 rows as checked.

**2. USGS's 2009–2019 Permian release: cross-checked.** This is Ball and others (2020), the FracFocus fluid data behind
USGS's Scientific Investigations Report 2021-5090 (2,762,390 bytes, sha256 `079c97ef…`). Its columns are API number,
state, county, position, year, mean base water and depth, with no names. USGS kept every disclosure that states a
volume,
and gives one row per well and year: 34,929 Texas rows over 34,922 well-years, in 51 counties. This store keeps one row
per well and job dates, its copies settled. Matched by the job's end year:
- 34,696 of USGS's well-years are this store's too (99.4%). Of the 226 left:
  - 149 are jobs whose copies disagree on the volume, which this store keeps with none where USGS averaged them;
  - 70 have no volume on any copy in today's download;
  - 1 is a well held here in another year or county;
  - 6 are wells not held here.
- Where both hold one job and one row (33,848), the volumes agree within 0.5% in 33,201 (98.1%). Of the 647 that differ,
  19 are jobs disclosed more than once and none is a volume conflict. USGS read FracFocus in 2020, so disclosures
  amended
  since are the likely cause (median ratio 0.98).
- 847 well-years hold two or more jobs here, each with its own dates. USGS's one row equals their mean in 389, so USGS
  folds a well's jobs in a year into one row where this store keeps each.
- 1,431 well-years with a volume are this store's alone. USGS filtered its rows further before modelling, and its read
  predates later filings; which explains each is not settled here.

Nothing in the de-duplication changes as a result. This is an internal check, not a parcel row.

**3. The Eagle Ford region: built.**
- `ACRE_PRESENT_BASIN=eagle-ford` gives the oilfield presentation the 27 counties RRC's Eagle Ford Shale page lists as
  affected (read 2026-10-30), labelled "Eagle Ford", with a 640-acre smallest tract. McMullen, and so Tilden, is among
  them. RRC's "De Witt" and "Dimmitt" are the Census boundaries' DeWitt and Dimmit.
- Without the setting, the oilfield presentation keeps the Permian Basin, and the developer presentation keeps Central
  Texas either way.
- The presentation suite holds the list, its names and the setting.

**4. The basin label: built from USGS's assessment units.** ScienceBase answered where data.gov's catalog addresses had
not. It holds two releases, NAD83, kept as published in `data/overlays/permian_aus.geojson`:
- the Midland Basin's Wolfcamp Shale units (2016, doi:10.5066/F72B8W5Q), six;
- the Delaware Basin's Wolfcamp Shale and Bone Spring units (2018, doi:10.5066/P9WOUJD3), eleven.

The lens card now carries the label beside the groundwater district, for example "Basin: inside 10 of the 11
assessment units USGS drew for the Delaware Basin's Wolfcamp Shale and Bone Spring (2018): outlines of the formations it
assessed, not the structural basin". Outside every unit it says so, and that this does not place the parcel outside
either basin. At the golden parcels:
- Orla lies inside 10 of the Delaware Basin's 11 units;
- Gardendale and Stanton inside 4 of the Midland Basin's 6, and Reagan inside 5;
- Fort Stockton, Tilden, the Hill Country and Yoakum inside none.

GDAL's reading of the raw shapefiles agrees at all eight. The overlay is registered in `gaps.yaml` (overlays),
`freshness.yaml` (one-off releases), data-rights and `RUN.md`. It is not a row, so it has no golden row; the lens test
holds the labels.

**5. Orphaned wells: built.** RRC's page "Orphan Wells with Delinquent P-5 Greater Than 12 Months" answered. It was
updated 2026-10-01 and links `orphanwells-09-26.zip` (813,313 bytes), holding "Orphan Well List August.xlsx".
- *The list.* 12,317 wells, each API number once, in 203 counties and RRC's offshore areas. 11,808 carry a position
  and 509 do not. RRC counts between 12 and 517 months (median 29).
- *Names.* The list also names each well's operator, lease, operator and lease numbers, well number and field. Those six
  columns are located by their headers and stepped over: each kept column is read on its own, so no cell of the others
  is read. The store holds the API number, district, county, months and position, nothing more. A test puts a probe
  string in every name cell and finds none in the store.
- *Datum.* The list's positions are NAD27. Matched by API number to the Commission's NAD83 bottom spots (11,676 wells),
  they sit a median 39.7 m away as listed and 2.6 m once moved to NAD83. The offset grows westward, 41 m east in the far
  west against 20 m in East Texas, which is the NAD27 shift. Each build repeats this check, and refuses to write if the
  moved positions sit no nearer than the listed ones.
- *Internal checks.*
  - Every one of the 12,228 county names agrees with the county code in its API number; the other 89 are offshore.
  - 11,702 placed wells lie inside the county listed, 16 within a mile of it, and one 24.8 mi outside.
  - 469 of the 11,988 that match a bottom spot have a W-3 plugging report on file, 193 of them filed in 2026, so the
    list trails the Commission's own plugging.
- *The row,* `orphan_wells`, reads `orphanwells.py`. It gives:
  - the nearest listed well by API number, with RRC's count of months and any W-3 on file for it;
  - how many lie within 1, 2 and 5 mi (2 mi is the ring RRC's 2025 Permian review searches for orphaned wells);
  - how many the list places in the county.

  It quotes RRC's definition, and says the list gives no plugging date and that nearness is not a finding about the
  parcel's groundwater. An absence within 5 mi is said as one.
- *Where it reaches.* The oilfield lens's disposal part, the map popup, the lead export and the oilfield presentation.
  It is out of the developer presentation and the Readiness Water score.
- *Registers.* `freshness.yaml` (monthly, recheck 45 days), `gaps.yaml` (MEASURE: a county with none has no well
  listed this month, which is not a county without old wells), the county coverage, site-fields, data-rights and
  water-coverage.
- *Golden checks.* The row is the fifteenth, 120 rows in all, and was read at all eight parcels against the list itself.
  That reader parses the sheet's XML and never touches the name columns. It measures on the GRS80 ellipsoid, and queries
  the W-3 records and bottom spots apart on the Texas Open Data Portal. Every figure agreed, with one note: at Orla a
  23rd well lies 8,042 m away on the ellipsoid and 8,052 m on the sphere the rows measure on. That is 5 m either side of
  the 5-mi line (8,047 m), so the row's 22 is right by its own measure.
- *Refresh.* The `rrc` job's draft builds it after the bottom spots.

**5. Inactive wells: moved to Part B.** RRC publishes the inactive-well list only as its EWA Inactive Well Query, an
interactive form on `webapps2.rrc.state.tx.us`. Tried once from the cloud session on 2026-10-30:
- https failed at connect (`SSL_ERROR_SYSCALL`);
- the http link RRC's page publishes gave no answer in 60 s.

Not retried. It goes to Ethan's computer with the other RRC queries (step 36).

*2026-11-08:* the query's page answered the cloud session at `webapps2.rrc.texas.gov`. That server offers only TLS 1.2
with RSA key exchange (AES256-GCM-SHA384), which Python's default cipher list leaves out; curl reaches it, with the
certificate verified. A search for a county with no operator answers "(Ewa_1028) Operator(s) required.", so the query
lists a named operator's inactive wells and no county's or the state's. No list can be drawn from it here or on Ethan's
computer, and item 7 of his download list (below) says so.

## Round 4, step 39: close the phase (status on 2026-10-30)

| Condition | Status |
|---|---|
| FracFocus built from the real download and hand-checked | Done. In step 34, 426 more jobs were placed by RRC's location for their API number and re-read at source |
| §7's permits in, or declined with a reason | Step 36, on Ethan's computer |
| §9 has a bound or per-well depths | Met by the casing bound. The per-well store comes in step 36; it came from the cloud on 2026-11-08 (below) |
| BRACS current, and every golden row checked at source | Done. The SDR tables are rebuilt from TWDB's export of 2026-10-29 with the four newer reports in (step 31); 120 rows as checked |
| Refreshes scheduled; freshness and golden checks green | Not yet. The drafts wait for Ethan's route, cadence and approval (step 32). No store is STALE as of 2026-11-13, and step 30's table gives the by-hand rest. The golden check is green |
| CI green on PR #2 | Run 3164 passed (step 33). `aae6c42e` started no run (step 33, item 3). The commit recording this runs the smoke job again |
| §12 recorded as paused | Done |

The phase stays open until step 32 and Part B are done. Then Ethan decides whether to merge PR #2.

## Round 5, step 40: the refresh workflow committed (2026-10-30)

Ethan approved round 5's plan on 2026-10-30 (`oilfield-water-next-steps-5.md`, section 2):
- route (a);
- daily earthquakes;
- the step-31 drafts and their minutes, with Claude Code merging the workflow-only pull request into `main`;
- refresh pull requests merged into the working branch once their flagged golden rows are re-read at source and
  `platform/checks.sh` passes, batched about weekly.

**The driver files are on the working branch:**
- `platform/refresh.sh`, the driver;
- `platform/bulk/source_check.py`, the change check;
- its record, `data/water/source_checks.json` (both results as of 2026-10-30);
- the record's entry in `freshness.yaml`, as a derived store.

They are step 31's drafts, with only their comments brought up to date: 120 golden rows, and round 5's step numbers.

**The workflow goes to `main` alone,** as `.github/workflows/oilfield-refresh.yml`. Each run checks out the working
branch, runs `platform/refresh.sh SOURCE` from there, and opens its pull request against the working branch. Once PR #2
merges, the workflow's `WORKING_BRANCH` becomes `main`. Earthquakes were already daily in the drafts.

**The sparse checkout, checked before the first run.** Every repository file the three scripts each refresh runs
open was logged under Python's audit hook: the golden check, the freshness page and the county coverage. All three
passed as usual.
- One tracked file lay outside the drafts' sparse paths: `data/market/lodes_place_jobs_2022.json`. `landlocation.py`
  reads it for the location rows, which the golden check renders. So `data/market` (3.8 MB) joins the sparse list.
- Every store `freshness.yaml` declares lies inside the paths. The coverage build opens nothing outside them.

**Committed and merged.** The driver files went in as `6071b108` (CI smoke passed). The workflow went to `main` alone
as PR #4, merged as `4b2785eb`, and GitHub lists it as active.

**Run 1: earthquakes, dispatched by hand on 2026-10-30, ran until the pull request.**
- What worked:
  - the builder read 42,565 earthquakes in 28 s;
  - freshness and the county coverage were regenerated;
  - the golden check passed, listing 14 rows to re-read (seismicity and the disposal screen at the eight parcels);
  - the run pushed `refresh/earthquakes`.
- What didn't: GitHub refused the pull request with "GitHub Actions is not permitted to create or approve pull
  requests". Ethan's Actions setting is still off, so the run failed as designed and opened issue #5.
- Timing: the job took 2 min 15 s:
  - setup 1 s, the sparse checkout 40 s and Python 1 s;
  - the package cache missed, so the install took 14 s;
  - the refresh step took 74 s.

The other jobs run once the setting is on. `refresh/earthquakes` and issue #5 stay until then: the next run rebuilds the
branch and opens the pull request, and the issue is closed once a run passes.

## Round 5, step 41: the by-hand stores on the schedule (2026-10-30)

**The ETL suite no longer pins a refreshable store's live figures.**
- *Finding the pins.* Each store the workflow rewrites was swapped for its previous committed version, or for one of
  round 4's refreshes set aside. Then the suites that read stores were run: the ETL suite, the presentation suite and
  the map build. A check that fails is a pin a refresh would break.
  - Five stand-ins carried an older schema (TexNet injection, the produced-water permits, BRACS geology, the State
    Water Plan and GHCN). A refresh writes the current schema, so these weren't used.
  - Those five, and the stores with one committed version, were read check by check.
- *What pinned.*
  - Found by the swaps:
    - the TWDB recorder wells (4 checks);
    - the climate-division series, with the divisions' SPI (8);
    - the gauge conditions (3, then a crash on the gauge line's text);
    - GHCN, whose checks pin the station accounting and Kerrville's and Thorndale's records.
  - Found by reading:
    - the produced-water applications (one named application on TCEQ's pending list);
    - the brackish zones (TWDB's 2026 release against 2019's);
    - the SRA rings (a point's distance outside Gardendale's).
  - The presentation and map suites pinned nothing.
- *The fix.* Frozen copies in `platform/etl/frozen/`: byte for byte the stores as committed on 2026-10-30, 25 MB in the
  checkout, with no new objects in git.
  - The suite's `_frozen(name, module)` opens a copy and points the store's reader module at it.
  - `_thaw()` points the module back when the pinned block ends. So the checks after it, and the golden check in its
    own process, read the live stores.
  - The State Water Plan check pinned the workbook's version as 1. It now checks that the store names a version.
- *Checked.* With 19 stores swapped and the copies in place, the ETL suite runs to its end. The only failures are the
  freshness page's check that it matches the stores. A refresh passes that check by regenerating the page with the
  stores, which `refresh.sh` does. The remaining stores' checks are structural: counts above a floor, versions and
  fields.

**Six new sources in `refresh.sh` and the workflow:**

| Source | Stores | Cadence |
|---|---|---|
| `conditions` | drought, reservoirs, gauge conditions | weekly, Friday, after the Thursday drought map |
| `pws` | PWS restrictions | the 1st and the 15th |
| `plan-reviews` | TCEQ's plan reviews | monthly, the 2nd (about 37 minutes, every document fetched again; incremental since round 6, step 53, below) |
| `levels` | the recorder wells and reservoir history | monthly, the 4th |
| `climate` | the climate-division series and GHCN | monthly, the 10th |
| `npdes` | `npdes_permits.json` | monthly, the 24th |

`water_use.json` joins the monthly `twdb` job: it has a 45-day recheck and was on no schedule.

The six schedules went to `main` alone, as PR #6, merged as `59931ca2` on 2026-10-30. The workflow now holds 18.

**`npdes_permits.json` needed a fetch.** Its builder read a Texas extract cut by hand from EPA's 358 MB zip.
- *What `--fetch` does.*
  - It streams `ICIS_PERMITS.csv` (101.6 MB compressed) by range requests.
  - It keeps the header and every Texas row as served, and a quoted field that runs over a line stays one row.
  - If the member ends mid-row, it leaves the extract on hand untouched.
  - A test holds this on fixture bytes.
- *Run here.*
  - The fetch took 21 s: 166,977 Texas rows of 1,780,954.
  - The store holds 6,440 permits (3,618 with a design flow, 1,901 POTWs), against September's 6,428. None was lost, 12
    were added, and 220 changed, mostly in status and reissue dates.
  - So the by-hand refresh due by 11-15 is done.
- *A bookkeeping fix.* `freshness.yaml` declared this store, and the SIC table, twice. YAML keeps the last of a
  duplicate key, so the first two entries (undeclared, 180 days) were dead. They are removed, and nothing parsed
  changes but this store's builder line.

**Minutes, re-estimated from run 1.** The sparse checkout took 40 s, not the 15 s round 4 estimated. So a job's
overhead is about 93 s on a cache hit, and a daily earthquake run bills 3 minutes, not 2. The total is about 255
minutes a month:
- the first 12 sources, about 134 (earthquakes 90);
- the six new ones, about 105 (plan reviews 39, levels 25, conditions 17, climate 15, npdes 5, PWS 4);
- the weekly merges' smoke runs on PR #2, about 17.

**The merge rule, as a weekly scheduled task.** "Weekly oilfield refresh merge" (created 2026-10-31) runs Mondays at
18:23 UTC, first on 2026-11-02, each time in a fresh session in this environment.
- It merges the open `refresh/*` pull requests into the working branch once their stale golden rows are re-read at
  source (by `platform/qa/` or the golden file's queries) and `checks.sh` passes. Then it pushes once, and records the
  batch at the end of this file under "Weekly refresh merges".
- It never touches `main` or PR #2, and posts nothing.
- *Its approval setting:* its sessions run in auto permission mode, so no tool call waits for Ethan.
- *Two limits, seen on a test firing:* it carries no connectors (scheduled tasks in this organization can't be given a
  connector list), and its sessions start with no repository attached, so each run attaches and clones the repository
  itself.
  - The test ran 26 s, and its answer can't be read from here. Ethan can open it in claude.ai, as "Weekly oilfield
    refresh merge".
  - If a run can't reach the repository, the task can be made again from claude.ai's routines page with the repository
    attached.

**Until the jobs run, the by-hand dates stand:**
- the weekly stores before 2026-11-13;
- the recorder wells and GHCN by 12-30 (refreshed on 2026-10-31 in step 42; 11-21 before);
- the climate divisions by 12-01;
- `water-freshness.md` by 12-14.

## Round 5, step 42: builders that fail loudly (2026-10-30)

**The audit.** The 33 builders the refresh workflow runs were read for a fetch that fails, or is passed over, without
failing the build. Three patterns showed, in ten of them. The first reading found two patterns in six builders. The GHCN
refresh then showed a third, and a second reading found five more caches of the second kind.
- *A failed fetch passed over.*
  - `build_water_use.py` and `build_reservoirs.py` printed "download failed; using the copy on disk if any" and rebuilt
    the old copy under today's date.
  - `build_reservoir_history.py` did the same for each reservoir, and left out a reservoir with no copy (Conroe, on
    2026-10-30).
  - `build_plan_reviews.py` listed a failed page under the store's `problems` and wrote the rest.
    `build_twdb_recorder_wells.py` and `build_ghcn_precip.py` listed a refused well or station and wrote the rest.
  - In each case the store said so, but nothing above it did: not the freshness page, and not a refresh run.
- *An old cache read as a refresh.* Run again on a machine that holds their caches, eight builders read the cache
  instead of the source:
  - the plan reviews' listing pages;
  - each reservoir's series, unless `--refresh` was given, and the statewide page that lists the reservoirs;
  - the recorder wells' and GHCN's per-item folds, unless `--refetch` was given, and their list files (the well list,
    download table and recent conditions; the station list, inventory and readme);
  - RRC's disposal-layer pages;
  - NCEI's climate-division index, which names the latest county files, so an old copy kept a refresh on an old release;
  - the years of TWDB's two annual reports, pumpage and water-use sources. A year once fetched was kept for good, and a
    year found empty was never asked for again.

  The caches live under `data/water/raw/`, which git ignores. GitHub's runners and a fresh clone start without them, so
  only a refresh by hand, in a session that had already fetched, was affected. The plan reviews' read date also stayed
  at the day the cache was first made. A cache keyed by its source's period or release is reused, rightly: the drought
  maps, the climate-division files, the SWP workbook.
- *A cut-off download read as whole.*
  - The recorder wells and GHCN read each CSV with `r.read(n)` in a loop. When a server closes early, Python's
    `http.client` ends that read with an empty chunk rather than an error. So a cut-off body was folded as if whole, on
    GitHub's runners as much as here.
  - The other builders read a body whole with `r.read()`, which raises on a short body, or through `requests`, whose
    urllib3 2 checks the Content-Length.

The other 23 retry and then raise, or skip only a single unreadable value. The produced-water permits builder lists any
package it cannot read, in its store and its row, by design.

**The fixes,** each held by a test in the ETL suite, with the fetches stubbed so nothing downloads:
- *A failed download fails the build, and the store on disk is kept:*
  - water use and reservoir conditions (`--no-download` still builds from the copy on disk);
  - each reservoir's series, after three tries;
  - each plan-review page, after three tries;
  - each recorder well and GHCN station, after their four.
- *A cache is reused only within three days,* so a stopped run resumes and a later run reads the source again. This
  covers:
  - the plan reviews' listing and report pages (a document page, fixed by its id, is still reused);
  - the reservoir series and the reservoir list;
  - the recorder wells' and GHCN's folds and list files;
  - the disposal pages, the climate-division index, and the two reports' years, empty ones included.

  The plan reviews' read date is now the day a build read the listings.
- *A body short of its Content-Length is an error,* so it is retried, and after four tries the build fails. This
  covers the recorder wells and GHCN.

**GHCN, refreshed, and the cut-off downloads it showed.**
- *The run resumed.* Round 4's stopped run had fetched 1,710 stations on 2026-10-30, from 20:19 UTC. This one reused
  them and fetched the other 1,095 in 591 s, from 23:47 to 23:57 UTC. All 2,805 selected stations were read, and none
  was refused.
- *Two came back cut off,* and were folded as if whole:
  - Oak Creek Lake (Coke County, `USC00416495`) got 38,818 of its 2,721,590 bytes, in this run. Its 59-year record read
    as 258 days of 1962.
  - Wimberley 3.6 N (Hays County, `US1TXHYS250`) got 38,820 of 108,400 bytes, in round 4's run.
- *How it showed.* Against September's store, Oak Creek Lake's 39 complete years had dropped to none.
  - Every fold was then checked against NCEI's Content-Length, by 2,805 HEAD requests in 278 s, at 00:03 UTC on
    2026-10-31. NCEI's files had last changed between 13:08 and 14:43 UTC on 2026-10-30, before every fetch. Only those
    two differed.
  - Their folds were set aside in the scratchpad and fetched again under the new check. Both came back whole, and the
    rebuild took 18 s.
- *The store* holds 2,805 stations in 254 counties. Three CoCoRaHS stations newly qualify, in Bexar, Guadalupe and Hays.
  - It has 23,878,427 days with a value, from 1877-11-01 to 2026-10-28 (September's ran to 2026-09-20), and 34,872
    complete years (September's had 34,865).
  - Four stations hold slightly fewer bytes than in September. Their files match NCEI's current sizes, so these are
    NOAA's own revisions.
  - No golden row reads GHCN, and the golden check stays green.

**Where the cuts came from.** The agent proxy this environment's traffic passes through logs its relay failures. It
records a tunnel to `www.ncei.noaa.gov` "closed (code 1012, server_draining) after 1s; 810 B sent, 44747 B received,
client reading" at 23:54:35 UTC on 2026-10-30. That is Oak Creek Lake's fold, at the minute it was written: its 38,818
bytes of body, with the response's headers.
- The same relay closed a tunnel to `waterdatafortexas.org` at 00:21:00 UTC on 2026-10-31, after 4,365 bytes, during the
  recorder refresh. The new check retried it: that refresh shows no cut well against September's store.
- GitHub's runners do not use this proxy, but any network can close a transfer early, and the check covers both.

**Recorder well 5747310, re-read.** TWDB's Water Data for Texas had answered 503 (temporarily unavailable) at 23:42 and
23:48 UTC on 2026-10-30, and answered again at 00:03 UTC on 2026-10-31.
- The well's CSV is 698,024 bytes, with the same SHA-256 as September's copy (`124a8cbf…`). It holds 14,415 readings,
  newest first, from 2017-11-07 to 2019-07-09. That is the download table's period.
- So the difference round 4 recorded was round 4's own cut-off download: 196,708 of the 698,024 bytes. The file runs
  newest first, so the cut kept the latest readings and lost the oldest. That read as a later first reading, 2019-01-13.
- Round 4's refresh stays set aside. Two other wells in it also start later than in September: 5801202 (2013, not 2012)
  and 6820110 (2003, not 2001). Those are TWDB's own changes, not cuts. TWDB serves both files at exactly those sizes
  (5,802,873 and 7,202,599 bytes), 5801202's ends on a whole row, and the checked refresh below read the same bytes.

**The recorder wells, refreshed under the new check.** Every well was fetched again (`--refetch`), so none of round 4's
folds was reused. The run took 752 s, from 00:10 to 00:23 UTC on 2026-10-31.
- *The store:* 410 inventoried wells (September's 408), 408 read (406) and 305 active (303), none refused. The readings
  run from 1978-01-15 to 2026-10-30. The two new wells are 4657503 and 6742503.
- *Against September's store:*
  - No well's first reading is earlier now. A cut in September's copy would show that way, since the files run newest
    first.
  - Two start later (5801202 and 6820110, above).
  - Two hold slightly fewer bytes, from TWDB's revisions: 5512134 (343 bytes) and 6913802, whose last reading is now
    2026-09-16, not 09-21.
- The ETL suite reads its frozen copy, and no golden row reads this store.

**The refresh driver's derived steps ran in the wrong order.** `refresh.sh` wrote the freshness page, then rebuilt the
county coverage. The page dates every store, the coverage store among them, so it kept the coverage store's previous
date. The ETL suite's check that the page matches the stores then failed: it did here, on this step's first run of
`checks.sh`. Every refresh pull request would have failed it too, and the weekly merge with it.
- The driver now rebuilds the coverage first, then the freshness page.
- Case 9 of `platform/qa/driver_cases.sh` holds the order, and fails on the old one.
- The workflow on `main` runs the working branch's `refresh.sh`, so `main` needs no change.

**`reclaimed_auth.json` stays missing, by design.** It is built from TCEQ's answer to a records request
(`platform/docs/reclaimed-water-request.md`) that has not been sent. Sending it is Ethan's decision: round 5 approves only
the oil-set letters. The import path is built and tested, so the answer drops in when it comes.

## Round 5, step 43: the QA tools in the repository (2026-10-30)

`platform/qa/` holds the separate readers from rounds 3 and 4, apart from the builders. Its `README.md` says what each one
reads and how to run it.
- *The golden re-reads, for five of the fifteen rows:* `sdr_check.py`, `casing_check.py`, `viewer_check.py`,
  `fracfocus_check.py` with `rrc_loc_check.py`, and `orphan_golden_check.py`.
- *Seven internal checks behind recorded results:* the orphan store, its datum, USGS's Permian release, the Stanton
  test, FracFocus's county key, the wrong-county audit, and GHCN's file sizes against NCEI's (step 42).
- Three of them carried this machine's own paths; they now resolve from the repository.

The other ten golden rows were re-read by hand in rounds 2 to 4, by the queries the golden file names in each fact's
`source`. They have no reader script yet, and the README lists them.

`driver_cases.sh` runs `platform/refresh.sh` through round 3's eight cases on a stand-in repository, and a ninth, the
derived steps' order (step 42):
- it builds the stand-in in a temporary folder, so it needs nothing outside the checkout;
- it now judges each case itself, and exits 1 on any that comes out otherwise;
- all nine came out as expected on the committed driver, and case 9 fails on the old order.

`as_of.sh DATE COMMAND...` runs a command as of a later date, through the clock shim (`clock/sitecustomize.py`), as round
4 did by hand. `water_freshness.py --as-of` is still the way to ask about freshness alone.

## Round 5, step 44: more locations and labels (2026-10-31)

**1–2. FracFocus's unmeasured jobs and the orphaned wells, placed by API number: built.** A new store,
`data/water/rrc_api_locations.json` (`build_rrc_api_locations.py`), holds RRC's position for the wells these two leave
unplaced.
- *Looked up:* 1,218 wells, read in 25 s.
  - They are 709 wells for FracFocus's 730 unmeasured jobs whose wells the casing store does not hold, and the orphan
    list's 509 with no position.
  - RRC's GIS viewer answered for 412 at layer 9 (a horizontal or directional well's surface hole) and 585 at layer 1
    (a well's location). A held bottom spot placed one more.
  - RRC's map gives no position for the other 220. Its own orphan layer (layer 2, 12,238 wells) holds none of the 197
    orphans among them.
  - Only the API number, the NAD83 position and the layer's location-source code are read: never a well number,
    symbol, operator or lease.
- *What was found:* exactly the wells whose bottom spots RRC's digital files already hold (686 of the FracFocus wells,
  312 of the orphans). So for the 23 jobs and 197 wells left, the public map has nothing. Step 47.5 on Ethan's computer
  may reach them.
- *FracFocus:* 707 of the 730 jobs are now measured from RRC's position, none of it outside the job's counties. With
  round 4's 426 from the casing store, 1,133 of the 1,156 unmeasured jobs are placed by API number; 23 are not.
  - Martin 109, La Salle 93, Reeves 90, Midland 83 and Karnes 54 lead.
  - The download is the same one, read again, byte for byte: only the placement changed.
- *Orphans:* 312 placed (255 at layer 1, 56 at layer 9, one at a bottom spot), none outside its counties, and 197 still
  without a position.
  - The store gains a `placed_by` column.
  - The datum check reads the listed positions only, and is unchanged: 11,676 matched, a median 39.7 m as listed and
    2.6 m moved.
  - *A re-dating, caught:* rebuilt from the list held, the store first said it was read on 2026-10-31, the rebuild's
    day. It now takes the date the list was fetched (2026-10-30), from the list's own record. That is step 42's second
    pattern in one more builder.
- *The rows:*
  - The frac row's counts within 5 and 10 mi rose at six parcels, and so did the jobs it says are placed by RRC's
    location: Orla 4 to 9, Gardendale 9 to 21, Fort Stockton 0 to 2, Tilden 1 to 5, Stanton 19 to 42, Reagan 3 to 4.
  - The jobs it names as unmeasured in the parcel's county fell: Reeves 59 to 3, Pecos 4 to 1, and Ector, McMullen,
    Martin and Reagan to none, so the row no longer names any there.
  - The orphan row says which wells are placed by API number, in the county's count and when the nearest is one:
    Reeves 7 of its 7 unplaced, Pecos 9 of 17, McMullen 9 of 11, Reagan all 12. Orla's count within 5 mi rose from 22
    to 23.
- *Golden re-reads.* Both readers now place the same jobs and wells themselves, reading RRC's viewer and bottom
  locations live, apart from the new store.
  - `fracfocus_check.py` with `rrc_loc_check.py`: the 78 jobs placed so within 10 mi of a golden parcel were found at
    RRC itself (33 on layer 9, 45 on RRC-Well Bottom Location), within 0.68 m of the store's positions.
  - `orphan_golden_check.py` placed the same 312 wells.
  - Every figure agreed, with two notes. At Orla, round 4's boundary well (8,042 m on the ellipsoid, 8,052 m on the
    sphere the rows measure on) still makes the reader's count one higher, 24 against 23. And the FracFocus reader now
    counts the jobs with no position at all, as the row does: one each in Reeves, Pecos and Yoakum.
  - The 30 checked facts that moved were rewritten, with these re-reads as their source. The golden check is green: 120
    rows.
- *Refresh:* the `rrc` job now builds the orphans, then this store, then the orphans again from the same list.
  FracFocus is built on Ethan's computer. After a new download, run this builder and build FracFocus again
  (`RUN.md`), so the new jobs' wells are looked up.
- *Registered:* `freshness.yaml` (recheck 45 days), `gaps.yaml` (a store no row reads), data-rights and `RUN.md`. The
  ETL suite holds the lookup order, the fields asked for, the refusal on a 403, and both placements.
  - The frac and orphan rows' entries in `site-fields.md` now name the store and the placement. Step 44's commit left
    them out; they were added on 2026-10-31, after it, from the two rows' docstrings.

**3–4. The basin label, over the whole Permian and the Eagle Ford: built.**
- *The province.* `permian_aus.geojson` adds USGS's 2008 assessment of the Permian Basin Province (doi:10.5066/P19COBRF):
  33 units in 34 shapes across the province, the Central Basin Platform and the shelves included.
  - USGS's type field gives 26 conventional, 3 continuous gas and 1 continuous oil, and none for three.
  - The records' resource estimates are not read. The overlay now holds 50 units.
- *The Eagle Ford.* A new overlay, `eagleford_aus.geojson` (`build_eagleford_aus.py`), holds USGS's seven units for the
  Eagle Ford Group and associated Cenomanian-Turonian strata (2018; Whidden 2019, doi:10.5066/P9KAMXET). One unit's name
  is given twice over in the file, and is kept so.
- *The label.* A shale release (2016 or 2018) that holds the point is said first, unchanged. Otherwise the province's
  2008 units are said, then the Eagle Ford's, each naming the smallest unit that holds the point by USGS's own name. At
  the golden parcels:
  - Orla, Gardendale, Stanton and Reagan read as in round 4;
  - Fort Stockton: inside 11 of the 33 province units, "the smallest of them its Delaware/Pecos Basins Woodford
    Continuous Shale Gas unit";
  - Yoakum: inside 7 of the 33, the smallest its Abo Shelf/Shelf Edge Carbonates unit;
  - Tilden: inside 1 of the 7 Eagle Ford units, its Eagle Ford Marl Continuous Oil unit;
  - the Hill Country: outside every unit, which "does not place the parcel outside any basin".

  Every label still says the units are outlines of the formations USGS assessed, not the structural basin.
- *Checked.* GDAL, through pyogrio and apart from shapely, agrees at all eight on which units hold each centroid.
- *Registered:* `freshness.yaml` (one-off releases), `gaps.yaml` (water overlays), data-rights and `RUN.md`.
  - The gaps inventory was rebuilt with `--carry-absent-from` the committed full build, so the three gitignored
    overlays' rows are kept.
  - The label is not a row, so it has no golden row: the lens test holds the labels.

**5. Produced-water recycling facilities: not built.** RRC was tried once, three ways, on 2026-10-31.
- *Its GIS viewer.* Layer 36, "Commercial Waste Disposal Sites", holds 88 commercial sites.
  - Their permit types are only "RECLAMATION_PLANT" (46) and "STATIONARY TREATMENT FACILITY" (42), with no discharge
    type on any.
  - Nothing says which treat or recycle produced water. The query read the type fields alone, never a name.
- *Its Recycling page* describes the permits: off-lease and stationary fluid recycling (16 TAC Chapter 4, Subchapter B,
  Divisions 5 and 6), and on-lease fluid recycling, authorized by rule. It lists no facility.
- *Its list of commercial facility permits* is two PDFs, updated monthly (2026-09-08): the active commercial surface
  waste disposal facilities, and the active mobile solids recycling permits.
  - Neither is marked as fluid or produced-water recycling.
  - Reading them would mean reading the operators' and facilities' names, which this work does not do.

So RRC publishes no list of commercial produced-water recycling facilities that can be read without names. The lens's
supply part gets no recycling row.

## Round 5, step 45: the oil set's send packet (2026-10-31)

**Nothing has been sent.** Ethan sends the nine letters from his own e-mail: the eight districts with the most frac-supply
reports, and Duval.

**The packet,** `records_requests/water/OIL_SET_SEND_PACKET.md`, gives for each letter:
- the District's office contact, as its own website published it on 2026-10-31, with its TWDB directory entry and
  TCEQ's contact list;
- a subject line;
- the letter as ready-to-send text, the requester's name filled in, and the address Ethan sends from left for him.

`make_oil_set_packet.py` writes it from the letter files, so the two cannot differ. It keeps no officer's name or
personal address, as the manifest requires.

**The contacts:**
- *Seven sites answered.*
  - Wintergarden, Middle Pecos, Evergreen and Mesa publish a general e-mail address.
  - Santa Rita publishes none, but its contact form takes a message with an attachment.
  - Glasscock's address sits behind an obfuscated link, so a browser shows it.
  - Irion publishes only a staff member's, which is not kept.
- *Two districts have their own request forms:* Mesa (its Public Information Act notice) and Irion (an open-records
  form). The packet's first step says to send to the address a district designates, as Gov't Code § 552.234 requires.
- *Two sites did not answer this reader.* Pecan Valley served a "request is being verified" page, which was not worked
  around. Duval answered 503 over http and https. For those two, TWDB's directory, TCEQ's list or a browser is the
  route.

**Checked first:** Ethan's Gmail, again on 2026-10-31, holds no thread with any of the nine. The threads their names turn
up belong to the county clerks' deed-records campaign, a different office. So none of the nine would be asked twice.

**The reply log,** `records_requests/water/oil_set_reply_log.csv`, is one row a letter, kept apart from rule text. Its
columns are sent, reply_due, reply_received, reply_kind, fee_quoted and notes.
- `pia_due.py --log` sets reply_due to the tenth business day after the send. By then the Public Information Act expects
  the records, or a written date for them (§ 552.221(d)).
- Business days are counted as § 552.0031 counts them: weekends, and § 662.003's national and state holidays from
  November 2026 to December 2027, are skipped. A letter sent on 2026-11-02 is due on 2026-11-17, and one sent on 11-16 is
  due on 12-02, after Thanksgiving.

**Next:** Ethan tells Claude Code the dates he sends, and they go in the log and the request queue. On or after
2026-11-20, if the first replies raise no problem, the other 24 frac questions are readied the same way.

*Since then:* at Ethan's instruction, Claude Code sent the oil set, TCEQ's request and the other 24 from his Gmail on
2026-10-31. The logs are the record of what went, not the queue (round 6, step 55).

## Round 6, step 51: the refreshes, waiting on the Actions setting (2026-10-31)

**The setting is off, as of 2026-10-31.**
- Run 1, dispatched by hand on 2026-10-30, failed at its pull request ("GitHub Actions is not permitted to create or
  approve pull requests").
- Run 2, the first scheduled run, failed the same way. It is the earthquakes job due at 11:17 UTC on 2026-10-31, and
  GitHub started it at 16:07 UTC, 4 h 50 min late. (At 15:46 UTC it had listed no run but run 1. GitHub says a scheduled
  run can be delayed, and dropped under heavy load.)
  - It did everything up to the pull request: the build, the derived steps, the checks and the push of
    `refresh/earthquakes`. The golden check flagged the 14 earthquake and disposal-screen rows to re-read, as run 1 did.
  - Then GitHub refused the pull request, and the workflow added "Failed again" to issue #5.
- So each run spends its minutes and stops at the same step, until Ethan turns the setting on.

**If it is not on by 2026-11-01** (round 6's decision), the schedules are paused with a workflow-only pull request to
`main` that keeps `workflow_dispatch`, so failing runs stop billing. They are restored the same way once Ethan says the
setting is on. The daily check-in does this on 2026-11-01, and records it here.

**Not paused (2026-11-01).** That day Ethan said "i dont care what it cost". The pause existed only so that failing runs
stop billing, so the schedules keep running until the setting is on. Each run still refreshes, checks and pushes its
branch before GitHub refuses the pull request, so step 53's push times keep coming, and the first run after the setting
goes on opens its pull request with nothing to restore. Each failing run also adds "Failed again" to issue #5, and
GitHub e-mails Ethan that it failed. If he wants them paused after all, it is the same workflow-only pull request.

**Waiting on the setting until 2026-11-01, and done that day:** each of the 18 jobs has run once, with its minutes; issue
#5 is closed; the first batch of refresh pull requests is re-read and merged (under "Weekly refresh merges" at the end
of this file).

**The setting is on (the check-in of 2026-11-01).** That day's check-in, due at 17:47 UTC, ran at about 20:05 and found
it on.
- *Run 3*, the earthquake job due at 11:17 UTC, started at 17:08 (5 h 51 min late) and opened pull request #8. So the
  setting was on by 17:10. *Run 4*, PWS (due 13:19 UTC, started 18:27), opened #9.
- *Issue #5* is closed: a run passed.
- *The 16 jobs that had never run* were dispatched on `main` at 20:09 UTC (runs 5 to 20). Fourteen passed and opened
  pull requests #12 to #25. Two failed in their first seconds:
  - twdb (issue #10): `requests`, which TWDB's SSRS viewer needs, was not in the runner's stack;
  - bracs (issue #11): neither was `access_parser`, the Access reader.
  Both are now in `requirements.txt`, with access-parser's two needs (610fb917). Re-dispatched on that commit at 20:35
  UTC, both passed: twdb (run 21) opened #27 and bracs (run 22) #26, and issues #10 and #11 are closed.
- *Every refresh pull request zeroed two rows of the county coverage*: the GWDB wells and the GWDB quality samples. The
  GWDB parquet is gitignored, so the runner's checkout lacks it. `build_water_county_coverage.py` now carries those two
  rows from the coverage file when the parquet is absent, and says so in each row's note (610fb917). The first batch's
  coverage was rebuilt here, where the parquet is on disk.

**The minutes, each job's first run.** GitHub bills a job by the minute, rounded up. The 16 started within 45 s of each
other; their checkouts took 11 to 52 s, against 40 s for run 1 alone. Runs 21 and 22 missed the package cache, since
`requirements.txt` had changed: each installed the stack (21 and 19 s) and saved it afterwards (49 s).

| Job | Run | The job | Its refresh step | Billed |
|---|---|---|---|---|
| texnet | 5 | 2 min 44 s | 1 min 36 s | 3 |
| rrc | 6 | 9 min 2 s | 7 min 55 s | 10 |
| tceq | 7 | 3 min 33 s | 2 min 54 s | 4 |
| twdb | 8 | 1 min 2 s | failed at 1 s | 2 |
| bracs | 9 | 1 min 1 s | failed at 4 s | 2 |
| sra | 10 | 1 min 27 s | 53 s | 2 |
| rulebooks | 11 | 2 min 9 s | 1 min 14 s | 3 |
| sdr | 12 | 10 min 39 s | 9 min 49 s | 11 |
| epa | 13 | 1 min 24 s | 50 s | 2 |
| tceq-quality | 14 | 1 min 17 s | 45 s | 2 |
| swp | 15 | 1 min 33 s | 52 s | 2 |
| conditions | 16 | 1 min 28 s | 53 s | 2 |
| plan-reviews | 17 | 9 min 50 s | 9 min 11 s | 10 |
| levels | 18 | 21 min 12 s | 20 min 41 s | 22 |
| climate | 19 | 13 min 43 s | 13 min 16 s | 14 |
| npdes | 20 | 1 min 34 s | 1 min 8 s | 2 |
| twdb, again | 21 | 12 min 10 s | 10 min 12 s | 13 |
| bracs, again | 22 | 5 min 53 s | 3 min 55 s | 6 |
| tceq, again | 23 | 7 min 28 s | 6 min 24 s | 8 |
| bracs, a third time | 24 | 4 min 51 s | 3 min 46 s | 5 |
| earthquakes | 3 | 2 min 43 s | | 3 |
| pws | 4 | 1 min 58 s | | 2 |

The day's 18 dispatched runs billed 112 minutes, and the two re-runs on the batch's fixes (runs 23 and 24) 13 more. At
their schedules the jobs come to about 206 minutes a month: the daily earthquake run 91, levels 22, TCEQ's weekly
pending applications 17, climate 14, twdb 12, plan reviews 10, RRC 10, the weekly conditions 9, and the rest 21. With
the weekly merges' smoke runs (about 17), that is about 223 a month against round 5's estimate of 255. Round 5 estimated
the levels job at 25 a month and the plan reviews at 39 (they are incremental since step 53).


**Round 5's by-hand dates hold meanwhile** (step 41). With no refresh, drought and reservoirs go STALE on 2026-11-14,
gauge conditions by 11-20 and the PWS restrictions by 12-01. So until a refresh run passes, the daily check-in refreshes
the weekly stores by hand on the working branch on 2026-11-12 and every 7 days after, the PWS restrictions on 11-26, and
the nClimDiv county series (already DUE: read 2026-09-22, rechecked every 35 days) by 12-01, and records each here.

**The weekly merge task** ("Weekly oilfield refresh merge") is enabled: Mondays at 18:23 UTC, first on 2026-11-02. With
no refresh pull request open it does nothing, so it can show that it merges only once a refresh opens one. The check-in
on the Tuesday after confirms its batch here, or asks Ethan to recreate the task with the repository attached.

**"Re-check PR #2 state", from hourly to daily.**
- On 2026-10-31 the hourly check became a daily one at 11:47 UTC, half an hour after the earthquake schedule.
- It was a one-time check, set again after each firing. Its first daily firing, at 11:48 UTC, could not set the next
  one: the scheduling tools are not offered inside a check-in's turn. A daily schedule on the same task was refused
  (`missing_worker_target`: it named no environment).
- So a new task, "Re-check PR #2 state (daily)", runs every day at 11:47 UTC from 2026-11-01. The old one has fired its
  last and is off. Once PR #2 merges or closes, the check-in asks Ethan to delete the new one.

## Round 6, step 52: off USGS WaterServices (2026-10-31)

**Why.** USGS retires its legacy WaterServices (`waterservices.usgs.gov`: the site, statistics and daily-values services)
in the first quarter of 2027, and slows them and takes them down for planned outages from November 2026. That is USGS's
notice as a search found it on 2026-10-31; its blog page refused this reader with a 403, which was not retried.

**What moved.** Four builders now read USGS's Water Data APIs through one client, `platform/bulk/usgs_waterdata.py`:
- the OGC API (`api.waterdata.usgs.gov/ogcapi/v1`): monitoring-locations, latest-continuous, latest-daily,
  time-series-metadata and daily;
- the Statistics API (`api.waterdata.usgs.gov/statistics/v0`, in beta): observationIntervals for water-year means. Its
  observationNormals (the day-of-year statistics) are in the client for the stores still to move.

The client keeps round 6's network rule. A reset, a timeout, a 429 or a server error is retried three times at most. A
403 or 407 is raised at once and never retried. A body short of its length, or one that is not JSON, fails the request.
A statistics request names ten sites or series: one naming fifty (a 2.6 kB address) was refused with a 403 on
2026-10-31 and not retried, while ten answer in about three seconds.

| Builder | Store | Read until 2026-10-31 | Reads now |
|---|---|---|---|
| `build_springs.py` | `springs.json` (springs-2) | NWIS site service, type SP | monitoring-locations, type SP |
| `build_spring_flow.py` | `spring_flow.json.gz` (spring-flow-2) | NWIS site and daily-values services | latest-daily, time-series-metadata, daily |
| `build_gauges.py` | `gauges.json` (gauges-2) | NWIS site service (type ST, active) and the statistics service's annual report | latest-continuous and monitoring-locations (stream, canal, ditch and tidal-stream sites with a continuous value in the last 183 days), and the Statistics API's water-year means |
| `build_gauge_conditions.py` | `gauge_conditions*.json.gz` (gauge-conditions-2) | the OGC API's daily collection, and the statistics service's percentiles | the same collection on the API's v1 path (same schema), and the statistics service's percentiles, still (below) |

New: `build_usgs_statistics_periods.py` → `data/water/usgs_statistics_periods.json`.

**Two findings.**
1. *The annual means were calendar years.* The retired annual report, asked without `statYearType`, returns calendar
   years, and `build_gauges.py` stored them as water years. They are water years now.
   - At the Guadalupe at Comfort (08167000), 1940–2025, the median is 175.3 cfs by calendar year, as the old store held
     it, and 164.0 by water year.
   - Across the 540 gauges both builds give a flow record, the median moved by a median 6.7% (90th percentile 29.4%);
     13 did not move.
2. *The service's statistics stand on a statistics period, not on the whole record.* At a regulated river USGS starts
   the period once the dam closed:
   - water year 1965 on the Canadian near Canadian (07228000), below Lake Meredith;
   - 1992 on the South Sulphur near Cooper (07342500), below Cooper Lake;
   - 1960 on the Red near Burkburnett (07308500).

   The Statistics API computes over a site's whole approved record and publishes no period: time-series-metadata's
   `statistics_begin` is empty, and the normals' start and end dates are days of the year. So:
   - `usgs_statistics_periods.json` keeps the period for 564 sites, from `flow_stats.json` as the service built it on
     2026-09-16; its builder refuses any other source. `build_gauges.py` counts a gauge's water years from it, in the
     series running latest, as the service did;
   - the day-of-year statistics (`flow_stats.json`, and gauge_conditions' percentiles) would change at every regulated
     river if they moved now, so they stay on the service (below).

**Each moved store against its last build.**
- *`springs.json`* (2026-09-15 → 2026-10-31): the same 2,149 springs, with the same site numbers, names, county codes,
  aquifer codes and altitudes.
  - Coordinates agree within a ten-millionth of a degree: the API gives full precision where the service rounded.
  - The hydrologic unit: the service gave 36 sites a 12-digit unit. The store now keeps the 8-digit unit for every
    site, with the 12-digit one beside it (2,088 sites).
- *`spring_flow.json.gz`* (2026-09-22 → 2026-10-31): the same 17 sites; 158,571 days before, 158,877 now.
  - On the 158,538 days both hold: 158,155 identical in value and qualifier; 335 the same value, with USGS's approval
    moved on (P→A 166, eP→eA 167, eP→P 2); 48 values revised by USGS.
  - 33 days only the old build holds: Comal 16, San Marcos 9, Giffin 6, San Solomon 2 (21 estimated and approved, 6
    approved, 6 estimated and provisional). The API's daily collection does not serve them. Asked for directly, it gives
    Comal's 2018-07-06 and 07-10 but not the days between, and San Solomon's 2026-04-05 and 04-08 but not 04-06 or
    04-07.
  - 339 days only the new build holds: 336 after the old build's last day; Comal and San Marcos on 2026-09-21; and San
    Solomon on 1965-09-30.
- *`gauges.json`* (2026-09-18 → 2026-10-31): 804 sites → 793; 549 with flow → 545.
  - *11 left the active list.* 8 have no continuous value in the last 183 days, USGS's own test (07311600's last is
    from 2010). The other 3 are the LCRA-named Colorado River sites 08161400, 08161500 and 08161950, which
    monitoring-locations does not hold as USGS sites. Six of the 11 had a flow record: 07312700, 08061750, 08080505,
    08098300, 08178700 and 08184050.
  - *3 lost their flow record:* 08061480, 08105872 and 08097000. The service's annual report holds 8, 11 and 16 years
    for them (re-read 2026-10-31); the Statistics API holds no water-year mean.
  - *5 gained one:* 08061551, 07344210, 08106350, 08020450 and 08074000. The Statistics API holds their water-year
    means; the service's annual report holds none (re-read 2026-10-31).
  - *Years per gauge:* 374 more, 153 the same, 13 fewer.
    - 10 of the 13 lost one year at the record's start: a calendar year that is not a complete water year.
    - 2 are fixes. The old build pooled a site's series, so a year counted once for each series. The GBRA Calhoun
      Canal (08188590), with three series, had 25 "years" over 2017–2025 and has 9. Buffalo Bayou near Addicks
      (08073500) had 82 over 1946–2025 and has 78.
    - 1 is an API gap: San Miguel Creek near Tilden (08206700). Its daily mean series runs 1964–2026, but the
      Statistics API holds that series' water-year means for 1965 and 2026 only, and 2026 is not complete. The site's
      daily maximum and minimum series hold 23 complete water years, and the service held 33 calendar years.
      `build_gauges.py` now marks a gauge whose maximum and minimum hold more than twice the mean's complete water years
      (`api_intervals_incomplete`). It fits no trend there, and the gauge line gives no annual-mean figure, saying the
      gap is the API's. San Miguel Creek is the only one.
  - *Trend:* fitted at 341 gauges over 1996–2026 (345 over 1995–2025 before), 15 of them detectable, 13 falling and 2
    rising (19 before: 17 and 2). The window moves with the latest complete water year.
- *gauge_conditions* (2026-10-30 → 2026-10-31, read live): it follows the gauge store, so 549 sites → 545.
  - Daily means on the days both builds hold: 14,578 identical, 83 revised by USGS; 2 days only in each build.
  - The percentile tables came from the same service both times. They are identical on 197,291 site-days. 347 differ,
    at five sites (08084000, 08157560, 08154700, 08041700, 08159105), where USGS recomputed between the two reads with
    one more year behind the day (96 to 97 at 08084000).
  - The five gauges new to the flow set got their tables by the same series rule: none is missing, and 540 match
    `flow_stats.json`'s series. 510 are classed (509 before).

**What still calls WaterServices, and when it moves.**
- `build_flow_stats.py`: the site service (Texas spring sites holding data) and the statistics service (day-of-year
  statistics). They move together, because the site list only feeds the statistics call.
- `build_gauge_conditions.py`: the statistics service's day-of-year percentiles.

Both move to the Statistics API's observationNormals **by 2027-01-15**, or sooner if that API publishes the statistics
period, with a comparison like this one. Until then:
- `flow_stats.json` (built 2026-09-16, rechecked yearly) needs no rebuild before USGS takes the service down;
- the weekly conditions refresh asks the service for the percentiles. When the service does not answer, the refresh
  carries the previous build's tables and says so in the store's meta (`percentiles`), rather than failing the run or
  dropping the classes;
- `gaugeconditions.py` can now name a 90th percentile, which the Statistics API publishes and the service does not.

Nothing else in the repository calls WaterServices or NWISWeb. The springs line already named its aquifer codes from
the OGC API's aquifer-codes collection (`usgs_aquifer_codes.json`). `test_etl.py` and `build_usgs_statistics_periods.py`
name the service only as a fixture's source address and as the address a check looks for.

**Frozen copies.** None was changed and two were added. The ETL suite pinned figures in `gauges.json` and
`spring_flow.json.gz`, which the move rewrote, so those checks read copies of the stores as committed before the move:
`platform/etl/frozen/gauges.json` and `spring_flow.json.gz`. gauge_conditions' format did not change, so its copy
stands.

**Golden rows.** None changed. The golden set's fifteen oilfield rows read none of the moved stores, and
`goldenparcels.py --check` holds all 120 rows as checked by hand. The gauge, springs and spring-flow lines are not golden
rows. Their source labels now name what they read: "USGS Water Data", "USGS site list" and "USGS daily values" in place
of "NWIS".

**Bookkeeping.**
- `freshness.yaml`: the four sources, `usgs_statistics_periods.json` as a one-off, and `flow_stats.json`'s move date.
- `gaps.yaml`: the new store, and gauge_conditions' and the trend's counts.
- `data-rights.md`: five rows updated and one added. `RUN.md`: the five builders, and the new one.
- `site-fields.md`: the gauge line's docstring names the periods' builder.
- `water-coverage.md` and `water-evidence.md`: dated notes.
- The frac and orphan lines' docstrings now name `build_rrc_api_locations.py` rather than its store. The gaps page counts
  a file named anywhere in a render module as read, so it had dropped that store from "stores no module reads" when
  step 44 named it there; both builder-only stores are listed again.

## Round 6, step 53: fewer minutes (2026-10-31)

**Plan reviews, read incrementally.**
- *Before.* A runner holds no raw cache, so each monthly run fetched every document page again: about 950 requests and
  37 minutes on 2026-10-30.
- *Why a narrower read is safe.* Between the 2026-09-30 and 2026-10-30 builds, which read every document, 7 documents
  were added. The only 4 that changed were open ones getting their final action; none of the 909 closed ones changed.
- *Now* (`build_plan_reviews.py`):
  - every listing page (27) and the pending report are read, because they are the only places a new or changed
    document shows;
  - a document page is fetched only when the document is new, its listing row (site, received date, final action)
    differs from the store's, it is still open, or its id falls in this month's twelfth of a yearly re-read;
  - every other document is carried from the store, with the day its page was read (`read`, new on each document);
  - `--full` reads them all.
  - Tests: `settled` on fixture rows, and a fixture build that fetches only the new document and carries the other.
- *Re-measured on 2026-10-31, with an empty cache as a runner has it:* 114 requests (27 listing pages, the report, and 86
  documents: the 11 open ones and this month's twelfth) and 834 documents carried, in 644 s.
  - TCEQ answered slowly today, 5.6 s a request against 2.3 s in the 37-minute run. At that speed this run takes about
    4.4 minutes.
  - The one document that had changed since 2026-10-30 (503889, closed that day) was among those read.
  - The store holds the same 920 documents, and 10 pending for these systems (11 before).

**The checkout was already blobless.** Run 1's log shows actions/checkout@v4 fetching with `--filter=blob:none
--depth=1`: it applies the blobless filter whenever sparse-checkout is set.
- So the checkout step's 37 s are the blobs of the 1,387 files under the sparse paths, 775 MB: `data/water` 490,
  `data/overlays` 158 and `platform` 106 (42 of it `platform/app`, which no refresh reads).
- Narrowing the paths would save 6% at most. The freshness page, the county coverage and the golden check read nearly
  every store under `data/water` and the overlays. Not changed.
- The next lever, not tried: restoring a cached copy of the repository's objects before the checkout, so a run fetches
  only what changed. It costs a cache save, so it pays only if the cache is saved weekly, not on every run.
- Run 1 also missed the Python cache (14 s of installing), and could not save it: the cache is saved only when a job
  passes. The first passing run saves it.

**The daily earthquake run, re-measured from run 2** (the first scheduled one, 2026-10-31; step 51): 4 min 56 s, which
GitHub bills as 5 minutes, since it rounds each job up to the minute. Run 1 took 2 min 15 s and billed 3. GitHub's usage
API reports no billable time for either run, so these are the jobs' own durations.
- The checkout took 43 s, and the install 15 s: the package cache still misses, because it is saved only when a job
  passes.
- The build took 36 s, the county coverage and freshness 30 s, and the checks 13 s.
- The push of `refresh/earthquakes` took 2 min 30 s, a forced update of the branch run 1 created. Run 1's whole refresh
  step, its push included, took 74 s. Why this push was slow isn't known yet; the next runs will show whether it
  repeats, and it is the next thing to cut if it does.

**The monthly estimate.** The plan-review job now bills about 6 minutes at the earlier speed and 13 at today's, against
39. With the daily earthquakes at run 1's 3 billed minutes (90 a month), that makes about 222 to 229 minutes a month in
all, against 255. At run 2's 5 minutes they are 150 a month, and the total about 282 to 289.

## Round 6, step 54: a reader for every golden row, and a second completeness check (2026-10-31)

**Ten new readers** (`platform/qa/`), one for each oilfield golden row that had none:
- seismicity, oil_gas_wellbores, swd_screen, seismic_response_area, daily_injection;
- oilfield_demand, oilfield_water_quality, produced_water_chemistry, produced_water_permits, brackish_band.

Each reads the row's sources live, or the raw download where the row is built from one. None of them imports the
platform's code. Each writes the row's figures as the row phrases them, and says for each parcel whether the rendered
row carries every figure. They share `qa_common.py` (the parcel records, the network rule, distances, the comparison)
and `qa_wells.py` (RRC's wellbores, for the wellbore and disposal-screen rows). `platform/qa/README.md` lists each one
with its run command.
- *Not re-read:* brackish_band's zones by depth. They are in the BRACS Access database, and no Access reader is
  installed here (one is not installed for this). The golden file's sources still stand for them.
- *Shared parts:* swd_screen's earthquakes and response area are the seismicity and SRA readers' work, not read twice.

**All fifteen, run against the golden set on 2026-10-31**, from the repository root. The five older readers print what
they read rather than compare it, so their figures were set against the golden rows by hand.

| Row | Reader | Rows that agree | The difference, and its cause |
|---|---|---|---|
| seismicity | `seismicity_check.py` | 7 of 8 | Stanton: an event ComCat published after the store's read (below) |
| oil_gas_wellbores | `wellbores_check.py` | 8 of 8 | |
| swd_screen | `swd_screen_check.py` | 8 of 8 | |
| seismic_response_area | `sra_check.py` | 8 of 8 | |
| daily_injection | `daily_injection_check.py` | 8 of 8 | |
| oilfield_demand | `demand_check.py` | 8 of 8 | |
| oilfield_water_quality | `water_quality_check.py` | 8 of 8 | |
| produced_water_chemistry | `pw_chemistry_check.py` | 8 of 8 | 14,407 Texas samples measured from |
| produced_water_permits | `pw_permits_check.py` | 8 of 8 | 33 candidate applications read, 6 confirmed as produced water |
| brackish_band | `brackish_check.py` | 7 of 8, on the GIS part | Reagan: a well at the 5-mile line (below) |
| disposal_wells | `viewer_check.py` | 8 of 8 | Yoakum's nearest point prints 113 m against the row's 112 m: 112.62 m from RRC's position, 112.50 m from the store's five decimals, which rounds half to even |
| usable_water_bound | `casing_check.py` | 8 of 8 | |
| oilfield_supply_wells | `sdr_check.py` | 7 of 8 | Stanton: round 4's "80-40" (report 268609), which the reader takes as a band and the builder refuses, so 73 figures and 7 bands against 72 and 6 |
| frac_activity | `fracfocus_check.py`, `rrc_loc_check.py` | 8 of 8 | Every figure the reader prints. The 78 jobs placed by API number lie within 0.68 m of RRC's own positions |
| orphan_wells | `orphan_golden_check.py` | 7 of 8 | Reeves: a well at the 5-mile line (below) |

**Stanton's earthquake count.**
- The row counts 2,382 earthquakes within 25 km; ComCat now answers 2,383.
- The one more is tx2026ungobm, M1.8 on 2026-10-18, 24.3 km away. ComCat last updated it at 2026-10-29 21:12 UTC,
  after the store was read that day, and the store does not hold it.
- So the source moved on. The next daily build takes it in, and the golden check will then flag the row for
  re-reading.

**Two wells at the 5-mile line: the platform measures on a sphere.**
- *How each side measures.* The platform takes its distances on a sphere of the mean radius, 6,371,008.8 m
  (`pointgrid.haversine_m`, and copies of it in other modules: 18 modules in `platform/etl` measure this way). Every
  reader but one takes its distances on the same sphere. `orphan_golden_check.py` measures on the GRS80 ellipsoid, the
  truer ground distance.
- *What the sphere does here.* In Texas it makes north–south distances 0.20–0.37% too long and east–west ones about
  0.2% too short: up to about 30 m at 5 mi. A point within about 30 m of a ring can fall on the wrong side of it.
- *Reeves's orphan row.*
  - Well 38932117 is 5.003 mi from the centroid on the sphere, so the row counts 23 within 5 mi.
  - It is 4.997 mi on the ellipsoid, so the reader counts 24.
  - The reader is right on the ground; the row is one short.
- *Reagan's brackish row.*
  - BRACS well 56353 is 4.987 mi from the centroid on the ellipsoid, at any precision.
  - On the sphere, TWDB's own position (five decimals) puts it 5.002 mi away, and the reader, measuring on that
    sphere, counts 23 of 25 analyses within 5 mi in the band.
  - The store keeps four decimals, which put it 4.999 mi away on the sphere, so the row counts 24 of 26.
  - The row is right on the ground, by a rounding that happens to offset the sphere. Keeping five decimals alone
    would make it wrong, so the builders were left at four; the two belong together.
- *Not changed here.* The fix is to measure on the ellipsoid (or with the local radii of curvature, which is as good
  over 10 mi), in `pointgrid.py` and in the readers. It moves ring counts in every water layer that uses
  `pointgrid`, not only the oilfield rows, so it waits for Ethan's go-ahead. If approved, the BRACS builders keep
  five decimals in the same change, and every golden row it moves is re-read.

**The network rule in the older readers.**
- `casing_check.py` and `sdr_check.py` tried five times on any error, a 403 included. They now try four times at most
  (three retries) and stop at once on a 403 or 407.
- `viewer_check.py` and `ghcn_size_check.py` retried a refusal. They now stop on one.
- `orphan_golden_check.py` and `rrc_loc_check.py` did not retry at all, and the orphan reader stopped on a reset from
  RRC's GIS viewer in today's run. Both now keep the rule; the orphan reader then ran through.
- `fracfocus_check.py` already kept the rule.

**The rule in the refresh's other clients** (step 54, continued). An audit of every network loop the refresh runs found
eight clients that retried a refusal, most of them five times:
- the shared ArcGIS pager `arcgis_pull.py` (TCEQ's contamination cases and outfalls) and `restpull.py` (the supply
  wells);
- `build_disposal.py`, `build_ghcn_precip.py` (two loops), `build_twdb_recorder_wells.py` (two loops),
  `build_plan_reviews.py`, `build_reservoir_history.py` and `build_texnet_injection.py`.

Each now stops at the first 403 or 407, whether HTTP's or in an ArcGIS error body, and tries a reset at most three more
times. A test drives all eight into a 403 (one call each) and into a reset (four calls at most). The other clients the
refresh runs already kept the rule: `usgs_waterdata.py`, `build_rrc_api_locations.py`, `source_check.py` and
`netrule.py`'s users.
- *A note on names, not changed.* `arcgis_pull.py` asks a layer for every field unless told otherwise, and the outfall
  and contamination builders take its default. Those layers carry permittees' and sites' names, which the general
  outfall and contamination rows have named since 2026-09-16. The oilfield rows never print them: the oilfield
  water-quality row leaves the permittee to the outfall row.

**The second completeness check.**
- *Why.* Since round 5, step 42, a body short of its stated Content-Length fails the build. The survey on 2026-10-31,
  one request each to every host a builder reads, found which hosts state no length at all:
  - The Texas Open Data Portal and USGS's ComCat send every answer chunked.
  - So do NCEI's climate-division listing, RRC's orphan-well page and RRC's Seismicity Response page.
  - The rest state one: RRC's GIS viewer, TexNet's map service, TCEQ's ArcGIS queries, TCEQ's plan-review listing,
    TWDB's pages and well CSVs, NCEI's GHCN files, and every zip.
- *The risk.* A dropped connection still raises. But a stream the server ends early, and cleanly, does not. A CSV cut
  at a line reads as whole, and so does a listing cut before its last entry.
  - JSON cannot be cut that way: a cut page does not parse.
  - A zip cannot either: its directory is at the end, and each member carries a CRC.
- *Now* (`platform/bulk/netrule.py`, new):
  - **The portal** (`build_uic.py`, `build_uic_tests.py`, `build_rrc_wellbores.py`, `build_surface_casing.py`). The
    rows a paged read collects are held to the count the portal publishes for the same query. That is `count(*)`, or
    for a grouped query its distinct keys, plus one where some rows carry no key. Each page parses whole, so this is
    the check that catches a read that ends early, or skips rows.
  - **ComCat** (`build_seismicity.py`). Each window's CSV rows are held to ComCat's count method for the same query.
    A disagreement is asked again, up to four times, before the build fails, because ComCat changes by the minute.
  - **NCEI's listing** (`build_nclimdiv_county.py`). It is fetched twice, and the two must name the same latest files.
  - **RRC's orphan page** (`build_orphan_wells.py`). It is fetched twice, and the two must give the same zip link and
    the same "last updated" date. A cut page would lose the date without a word.
  - **RRC's Seismicity Response page** is not read by `build_sra.py`, which fetches its three zips by their own
    addresses.
- *One more fix found on the way.* `build_nclimdiv_county.py` reads NCEI's file line by line, and `http.client` ends a
  cut body quietly when read that way, whatever length was stated. Its bytes are now counted against the length.
- *Tested.*
  - The rule: a 403 stops at the first call; a reset is tried three more times; a fourth failure is raised.
  - The portal's count queries.
  - A paged read of five rows against a count of six fails, and writes nothing.
  - A ComCat window of two rows against a count of three fails.
  - Two fetches that disagree fail. RRC's orphan page cut before its date fails before anything is downloaded.
- *Run live once, on 2026-10-31:*
  - every UIC well (126,780 rows over 127 pages) held to `count(*)`;
  - a grouped H-10 read for June 2026 (6,310 permits) held to its distinct keys;
  - ComCat's September 2026 window over the Texas box (1,029 events) held to its count;
  - NCEI's listing, whose two fetches agreed on the twelve latest files;
  - RRC's orphan page, whose two fetches agreed on the September list (`orphanwells-09-26.zip`, page updated
    2026-10-01).

**A slip, recorded.**
- While probing TCEQ's outfalls layer for its field names, a filter for columns containing "PERMIT" also matched
  PERMITTEE, and permittees' names were printed to this session's console.
- Nothing was written to a file or committed.
- The water-quality reader asks that layer for named fields only, and never for every field.

## Round 6, step 55: more data, and the requests (2026-10-31)

**1. RRC's commercial waste sites, by type only.**
- *Source.* RRC's GIS viewer, layer 36, "Commercial Waste Disposal Sites": 88 sites on 2026-10-31, in 43 counties. RRC
  gives each one of two permit types: "RECLAMATION_PLANT" (46) or "STATIONARY TREATMENT FACILITY" (42). Its discharge-type
  and permit-expiration columns are empty on every site.
- *Read by type only* (`build_rrc_waste_sites.py` → `data/water/rrc_waste_sites.json`). The query names its fields: the
  permit type, county, district office and point. The operator, facility-name, permit-number and permit-URL columns are
  never asked for. The read is held to the layer's own count.
- *The row* (`commercial_waste_sites`, `wastesites.py`) gives:
  - the nearest site on RRC's map, however far, as RRC's type;
  - the counts within 5 and 10 mi, by type;
  - the statewide count.

  It says the map gives each site's type and position only: not what a site takes, treats or holds, its capacity, or
  whether it is operating. No site is worded as recycling, and a test holds the row to that.
- *Placed* in the lens's disposal part, after the disposal wells. It stays out of the developer presentation, like the
  other oilfield rows.
- *Scheduled* monthly with the other RRC stores (the `rrc` refresh), recheck 45 days.
- *Golden rows:* all eight re-read at source by `waste_sites_check.py` on 2026-10-31, and every figure agreed (64 facts across both new rows recorded as checked). Reeves lies 1.1 mi from a stationary treatment facility, with 3 sites within 5 mi and 4 within 10. Martin's nearest is 2.3 mi off, with 2 and 7. Pecos, Yoakum and Kendall have none within 10 mi (21.3, 25.1 and 51.0 mi to the nearest).

**2. TWDB's MAGs: a quarterly change check.**
- *Why.* `data/mag/mag_2021.csv` is parsed from the 2021 joint-planning cycle's summaries of modeled available groundwater
  by county, one per groundwater management area. The oilfield demand row reads it.
- *What TWDB shows now.* Its 2026 joint-planning page, read 2026-10-31, still lists the 2021 cycle's adopted DFCs (13
  adopted in 2021, 2 in 2022), and links 56 MAG documents, every one from the 2021 cycle:
  - the GR21 GAM runs and the `_2021` summaries by county and by district;
  - eleven model-file archives.
- *The check* (`source_check.py mag`):
  - each of the 15 summaries the table was parsed from is hashed against the sha256 `mag.meta.json` records (GMA 5 has
    none);
  - the 2026 page's MAG documents are compared with the list the last check saw.

  A MAG document added there is the next cycle's MAGs appearing, the cue to rebuild `data/mag/` (`build_mag.py`) and
  re-read the demand row.
- *Scheduled* with the rulebooks' quarterly check (the 18th of February, May, August and November), in the same
  refresh job, so the workflow on `main` is unchanged.
- *First run, 2026-10-31:* all 15 summaries the same; the page's 56 documents recorded.

**3. TWDB's desalination plants.**
- *Does TWDB's desal app serve its list?* The Desalination Plant Database (https://www3.twdb.texas.gov/apps/desal/)
  is an ASP.NET application driven by postbacks, with no list to fetch. Its list is served as TWDB's Operational map
  service, Desalination Plants: 59 plants on 2026-10-31, the count the application gives.
- *A name-free store* (`build_desal_supply.py` → `data/water/desal_supply.json`):
  - The platform already held these plants in `desal_plants.json` (2026-09-17), for the water-system line, which names
    each plant. Rebuilding that store would read the names.
  - Its positions are the layer's point geometry, rounded to 0.01 degrees (about a kilometre). The layer's own Latitude
    and Longitude fields carry six decimals.
  - So the oilfield row reads its own copy: the county, source water, status, process, raw-water TDS as published, the
    PlantProduction figure, and the six-decimal position (kept to five). PlantName is never asked for, and none of the
    59 names held in `desal_plants.json` appears in it.
- *The row* (`desal_plant`, `desalsupply.py`, in the lens's supply part) gives the nearest plant, however far:
  - its county where it is not the parcel's, its status, the water it treats and by what process, and its raw water's
    TDS;
  - TWDB's figure in MGD, with its acre-feet a year. TWDB calls that figure both production and design capacity, and
    the row says so.

  It says the plant serves its own system, under its own permits: not water available to the parcel, spare capacity or
  a buyer. (The ETL suite holds every exported line free of the word "owner", so the row never uses it.)
- *Scheduled* every four months with the State Water Plan workbook (the `swp` refresh), recheck 180 days.
- *Golden rows:* all eight re-read at source by `desal_check.py`, and every figure agreed. Fort Stockton lies 2.1 mi from an operating 7 MGD groundwater plant. Gardendale's nearest, 16.1 mi off in Midland County, is idle. The farthest is Reagan's, 53.6 mi. The golden check reads all 136 rows as checked.

**4. The oil set: sent on 2026-10-31.** On 2026-10-31 Ethan asked Claude Code to send the requests itself ("gather the
drafts and send the emails ... I want them to provide everything"). All nine went that afternoon from his Gmail
(esserethan3@gmail.com), one e-mail each.
- *Checked first:* his Gmail held no thread with any of the nine, or with TCEQ, since 2026-10-20, and none about a
  public information request but the county clerks'. So none was asked twice.
- *The addresses:* each district's own published address, cross-checked against TCEQ's GCD contact list. Santa Rita's
  site publishes no e-mail and Pecan Valley's served a verification page (not worked around), so those two went to the
  address in TCEQ's list. Irion's went to the address its own request form names, Glasscock's to the new address its
  home page gives, and Duval's, whose site answered again, to the addresses it lists. No officer's name is kept.
- *The texts* are the packet's letters, with the sign-off filled in, and asking for copies of the records themselves as
  e-mail attachments, even where posted online, so nothing is left to fetch. Each is kept exactly as sent, with its
  recipients and Gmail id, in `records_requests/water/sent/2026-10-31/`.
- *Replies are due 2026-11-17* (`oil_set_reply_log.csv`; `pia_due.py` now counts a request sent on a weekend from the
  next business day). An estimate above $40 comes to Ethan, and none is accepted without him.
- `data/water/district_request_queue.json` still shows none sent: its tests hold the prepared queue to that, and the
  logs are the record of what went.

**5. TCEQ's reclaimed-water request: sent on 2026-10-31**, by e-mail to openrecs@tceq.texas.gov, with the oil set and at
the same instruction (`records_requests/water/TCEQ_RECLAIMED_WATER_PACKET.md`; the text sent is in
`records_requests/water/sent/2026-10-31/`). The reply is due 2026-11-17.
- *Not asked before.* Ethan's Gmail holds no thread with TCEQ's public information office, and none about Chapter 210
  or reclaimed water, in the last 180 days.
- *The channel* is TCEQ's own designation, read 2026-10-31: its online form, or a written request by e-mail to
  openrecs@tceq.texas.gov, fax, mail or hand delivery. Under § 552.234(d) TCEQ need not answer a request sent any other
  way. The packet suggests e-mail, so the whole exchange stays in one thread.
- *TCEQ's charges:* free under $15, invoiced from $15 to $40, an estimate to accept in writing at $40 or more, and a
  50% deposit at $100. So the letter asks for an itemized estimate before any charge at all, and only Ethan accepts one.
- *The letter* asks for TCEQ's list of Chapter 210 authorizations, as an export where one is kept. So that TCEQ
  provides everything, the text sent also asks:
  - for the authorizations themselves, if no list is kept;
  - for the reclaimed-water volume reports that providers and producers file under 30 TAC § 210.36 (monthly, by its
    text as found on 2026-10-31): five years as an export, or the last twelve months of reports;
  - for the reclaimed water production facility authorizations under 30 TAC Chapter 321, Subchapter P.

  It never asks for the reuse contracts, which would bring third-party notices and a ruling. It asks for an itemized
  estimate before any charge, and which part drives the cost.
- *Logged in* `tceq_reclaimed_request_log.csv`: sent 2026-10-31, reply due 2026-11-17. `pia_due.py --log <file>` takes
  any log.
- *Why not the clerk tracker.* `EMAIL_RULES.md`'s sending rules are kept: draft only, no portal submission, no charge.
  But its tracker, `clerk_replies_tracker.csv`, is the county campaign's, and the portal's records status reads it
  county by county. So this request is logged with the other water requests, as the oil set's letters are.

**6. The other 24 letters: sent on 2026-10-31**, that evening (about 19:00 Central), when Ethan said "yes send the
other 24 now too". They went from his Gmail the same way as the oil set.
- *The letters:* 16 permit-register letters carrying the frac question as item 3, and 8 short frac-water letters, from
  their files under `records_requests/water/districts/`, with the same changes. Gmail held no thread with any of the
  24, sent or received.
- *The addresses:* each district's own published address, cross-checked against TCEQ's GCD contact list.
  - Sutton County's went to the address its own Open Records Request page names.
  - South Plains' site refused this reader with a 403 (not retried), so its request went to the address in TCEQ's list.
  - Six districts publish only a named staff member's mailbox: Colorado County, High Plains, Jeff Davis, Lone Wolf,
    Mid-East Texas and Southeast Texas. Their requests went there, and the repository records only each mailbox's
    domain, keeping no officer's name or address.
  - Llano Estacado's general address bounced (its own mail server refused it). The two Gmail addresses for it, as its
    site and TCEQ's list spell them, were copied. One of them bounced too (no such account), which the check-in of
    2026-11-01 found, so the request reached the District at the other Gmail address only.
- *Logged* in `records_requests/water/frac24_reply_log.csv`, each text as sent in
  `records_requests/water/sent/2026-10-31/`. The replies are due 2026-11-17, as are the oil set's: 33 district requests
  and TCEQ's, all out.
- *Watching for replies:* the daily check-in (step 51) searches Ethan's Gmail each day for replies and bounces to all 34.
  It records each reply in its log and here, and brings Ethan anything that needs him. It sends nothing: an acceptance
  of a quoted charge is drafted for Ethan (below). From 2026-11-18 it lists any request still unanswered.
- *The check-in of 2026-11-01:* no office has replied. The 34 threads hold only the requests, and the inbox holds
  nothing from any of the offices. One record was wrong: Llano Estacado's thread holds a second bounce, from one of the
  two Gmail addresses (no such account), so the request reached the District at the other only. Its log row and sent
  file now say so. The other address did not bounce, so the request stands, and nothing is sent again.
- *The mail check of 2026-11-02 (in the session):* two offices replied, both on 2026-11-02. Each answer is drafted in
  the office's own thread for Ethan, and nothing was sent.
  - *Southeast Texas GCD* (`frac24` n=32, logged `partial`). It sent three documents as the only ones that govern a
    well used for fracking: its rules as amended 2023-11-09 (the edition already read), its exempt well registration
    form (revised 2026-02) and Water Code chapter 36. It asked what the request's § 36.117(b)(2) portion means. The
    form registers a well for "Oil and Gas" use, notes exceptions for wells associated with oil and gas, and asks "Will
    well be used for Fracking?" and the estimated amount to be pumped. The draft explains the portion in two sentences.
  - *Not yet in the `oilfield:` block, and why:* the District asked its question about the very point the block
    records, whether the exemption reaches a frac-supply well. The form goes into the block's `responses:`, with
    `districtoilfield.py`'s clause and its test, when the District answers, so the block takes the whole reply once.
  - *North Texas GCD* (`frac24` n=28, logged `clarification`) sent its open records request form, to be completed and
    returned before it starts. The form says the District accepts a written request in any legible format. The draft
    gives the form's fields and points to the request quoted below it.
  - The other 31 district requests and TCEQ's have no reply. Llano Estacado's thread holds only the two bounces
    already recorded.
  - The four attachments are in `reply_attachments.csv` with their sizes and sha256, and the files are in the
    git-ignored `replies/`. `log_reply.py` now keeps each log's own line ending (the frac24 log is CRLF), so a reply
    changes only its own row; its self-test checks that.
- *The check-in of 2026-11-02:* four more offices answered, all on 2026-11-02. Nothing was sent, and no draft was
  needed: none named a charge or asked a question.
  - *Lost Pines GCD* (`frac24` n=23, logged `records`) sent a zip of the District's own data: one workbook a year for
    2021-2025 of its producers' permit totals and monthly production, its registered wells list (dated 2026-04-13) and
    its water-level measurements. On frac-supply wells it wrote: "Apart from the LPGCD Rules, there are no other
    documents referring to Oil/Gas wells, to my knowledge."
    - That answer is the first in an `oilfield:` block's `responses:` list. `districtoilfield.py`'s clause now quotes it,
      dated, after the rules, with a test. The rule values do not change: frac water stays SILENT. No golden parcel lies
      in the District, so no golden row moves.
    - The producer sheets came in through the importer's new `--producer-sheets` reader as each year's totals
      (`groundwater-permits.md` has the table). In 2025 the permits total 156,790 acre-feet a year, and the sheet's
      own pumped total is 34,445 acre-feet. That total adds 21 of the 25 producer rows; all 25 rows come to 35,828.
      Both figures are kept, and no row reads the store yet.
    - The registered wells list and the water levels are held, not imported. The register already read from the
      District's public layer is newer (5,239 wells against the list's 5,106). The water levels have no route yet,
      so a plan round decides.
  - *Coastal Bend GCD* (`frac24` n=13), *Irion County WCD* (`oil_set` n=7) and *TCEQ* (n=1) acknowledged the requests.
    These are logged under a new kind, `acknowledged`. An acknowledgement is not an answer: `reply_received` stays
    empty, so each request still gets its follow-up if nothing more comes by 2026-11-17.
    - Coastal Bend's office passed the request to its general manager.
    - Irion's office said it will begin processing the request.
    - TCEQ assigned PIR 27-122177, in a new thread, and said it would respond within ten business days. Its intake
      record gives the due date as 2026-11-17, the same as the log's. TCEQ invoices a charge of $40 or less. Above $40
      it sends an estimate to accept in writing, and above $100 it asks a 50% deposit.
  - The other 28 district requests have had no reply. The two new attachments (the zip and TCEQ's intake record) are
    in `reply_attachments.csv`, and the files are in the git-ignored `replies/`.
- *The check-in of 2026-11-03:* seven more offices answered, two on 11-02 after that day's check-in and five on 11-03,
  and North Texas GCD wrote again. None named a charge. Four need a reply, each drafted in the office's own thread for
  Ethan; nothing was sent.
  - *How the mail was read:* the search previews showed North Texas GCD's thread with its 11-02 message, not its newest,
    so the first pass missed the newer one. Every one of the 35 threads was then read by its id, which found it, and
    Panhandle GCD's answer, which came at 18:07 UTC during the check-in.
  - *North Texas GCD* (n=28, `clarification` again, 11-03): Ethan had sent the form's details by e-mail on 11-02; the
    office wants them on its form. The form, a fillable PDF with no signature line, is filled with the details he sent
    and kept outside the repository; the reply is drafted with a note to attach it before sending.
  - *Panhandle GCD* (n=29, `no_records`, 11-03): "No record outside of the rules exists. Water Code 36.117(b)(2) would
    not apply to the well you're describing, and our rules reflect that."
  - *Southeast Texas GCD* (`frac24` n=32): Ethan sent the answer to its question himself on 11-02 (23:20 UTC). On 11-03
    the office wrote that the three documents of 11-02 "are all of the docs we have related to your request", so the
    request is complete (logged `no_records` after the `partial`). Its block does not take the answer yet: the office's
    own words point to its attachments, and the record that speaks to frac-supply wells is its exempt well registration
    form, which asks "Will well be used for Fracking?". Quoting a form needs the clause to name a document an office
    sends ("Still to do"); the form is held, its sha256 in `reply_attachments.csv`.
  - *Coastal Bend GCD* (n=13, `no_records`, 11-02, after its acknowledgement): "The Coastal Bend GCD of Wharton County,
    TX has had no such record of any water wells used for hydraulic fracturing of an oil or gas well."
  - *Sutton County UWCD* (n=33, `no_records`, 11-03): it holds nothing responsive. It has issued no permit for
    hydraulic fracturing as such, but has permitted production for the sale of water, which may go to oil and gas
    drilling.
  - *South Plains UWCD* (n=31, `no_records`, 11-03): Terry County has no frac-supply wells, so the District has no data
    to provide. It said nothing of the permit list or the production, so a two-line question about them is drafted.
  - *High Plains UWCD No. 1* (n=18, `no_records`, 11-02): it answered item by item. It has no historic-use or transport
    permits; its permits carry no expiration and no volume, so no total permitted is kept; permittees record their
    production but needn't report it; and its database holds no frac-supply record. It invited a call. A reply saying
    the answers complete the request is drafted; whether to call instead is Ethan's.
  - *Colorado County GCD* (n=15, `partial`, 11-02, in a new thread): its 2025 summary and one sample permit sheet, the
    permittees blacked out by the District. The summary, as of 2026-05-14: 363 permits (158 Class A, 66 Class B, 139
    Class C); what it calls the "3 Year Total Permitted Amount", 295,129.3 acre-feet (6,350.2, 27,925.9 and 260,853.2),
    set out by the permits' expiration years, without saying whether that is a year's permitted volume or three
    years'; 28,011.9 acre-feet reported produced in 2025 (1,167.1, 2,566.0 and 24,278.8); and 6,420 registered wells. It offered the
    sheets for five years, about 45, and asked whether that is what is wanted; a "yes, as they are" is drafted. It has
    no such summary before 2025, and one frac water well, under permit.
    - The summary is the District's own totals, not a register, so neither of the importer's routes reads it. Both
      files are held in `replies/frac24_15/` and logged; the figures above are as the workbook gives them, and a plan
      round decides whether a district's own summary becomes a store.
  - Six answers are the first entries in their blocks' `responses:` lists (Coastal Bend, Colorado County, High Plains,
    Panhandle, South Plains and Sutton County), each the office's own words with its date. No golden parcel lies in any
    of the six districts; the seven supply-well rows that read the rules file went stale by its hash and render word
    for word as before.
  - The request queue (`district_request_queue.json`) is regenerated from the logs. Of the 33 district requests, 9 are
    answered, Irion County WCD's is acknowledged only, and 23 have had no reply; TCEQ's is acknowledged.
- *The check-in of 2026-11-04:* three offices wrote, one late on 11-03 and two on 11-04. One answer asks a question and
  one comes with an invoice. Two replies are drafted in the offices' own threads for Ethan; nothing was sent.
  - *How the mail was read:* each of the 34 request threads by its Gmail id, and the two replies that came in new
    threads (Colorado County GCD's and TCEQ's PIR); then the recipients' domains, four to a search, from 11-03 on,
    which found no thread beyond those. No new bounce: Llano Estacado's two are the ones of 2026-11-01.
  - *Irion County WCD* (`oil_set` n=7, `clarification`, 11-03 at 21:50 UTC, after its acknowledgement): "The Irion
    County Water Conservation District does not have any existing rule, order, resolution, or written policy
    pertaining specifically to water wells supplying water for hydraulic fracturing." It pointed to its rules on its
    site, and added that "The District has issued production permits for industrial use, which includes off-lease oil
    and gas use for hydraulic fracturing", asking whether the request is for copies of those. A reply asking for them,
    as the District keeps them, is drafted. Both sentences are the first entry in its block's `responses:`, and frac
    water stays SILENT in its rules.
  - *Jeff Davis County UWCD* (`frac24` n=19, `records`, 11-04): its list of all production wells, its production
    meter-reading workbooks for 2021 to 2025, and "The district does not have any fracking wells", now the first entry
    in its block's `responses:`.
    - *An invoice for $36.00* came with it: two hours at $15.00 and a 20% overhead charge of $6.00, dated 2026-11-04,
      payable by check to the Jeff Davis County Underground Water Conservation District, P.O. Box 1203, Fort Davis,
      Texas 79734. It names no due date. Paying is Ethan's, so nothing is drafted.
    - The well list: 59 production wells, 13 marked not active, with the date each term starts; no volume, use,
      county or aquifer.
    - The workbooks are the District's billing sheets, a row per meter with gallons, acre-feet and the bill, and a
      total at each sheet's foot: 1,455.46 acre-feet billed for 2021, 1,653.35 for 2022, 1,567.70 for 2023, 1,634.50
      for 2024 and 1,347.36 for 2025. Within a sheet the gallons and the acre-feet don't always agree row by row, so
      these are the District's own totals as billed.
  - *Neches and Trinity Valleys GCD* (`frac24` n=26, `partial`, 11-04): its register of operating permits issued and its
    production workbooks for 2022 to 2026, sent as "the responsive information".
    - The register: 610 permits, issued from 2019 and expiring from 2024 to 2031 (14 before 11-04), 73,466.0
      acre-feet a year in all. That is the sheet's own total at its foot and the sum of its rows, whose gallons and
      acre-feet agree. It gives no use, county or aquifer.
    - The production workbooks: a row per well with its quarters and its year, and a totals row. They report
      7,950,243,298 gallons produced in 2022 (24,398.4 acre-feet), 7,489,199,423 in 2023 (22,983.5), 7,345,001,012
      in 2024 (22,541.0), 7,469,956,709 in 2025 (22,924.5) and 5,703,482,638 in 2026's first three quarters
      (17,503.3). The same rows total what the wells are permitted: 16,465,960,000 gallons in 2022 (50,532.2
      acre-feet) and 17,534,190,000 in 2026 (53,810.5).
    - It said nothing of records on frac-supply wells, so a two-line question is drafted in its thread.
  - *Nothing of these records is imported.* The register importer (REPLIES.md, section 3) reads a header in the first
    row and counts every row that has a volume. Neches and Trinity Valleys' register puts a title above its header and
    its total at the foot, which the importer would count as a 611th permit; Jeff Davis's list carries no volume. The
    two districts' production and billing sheets fit neither of its routes. All thirteen files are hashed in
    `reply_attachments.csv` and held in the git-ignored `replies/`; the figures above are the workbooks' own; the
    readers are in "Still to do".
  - No golden parcel lies in any of the three districts: the seven supply-well rows that read the rules file went stale
    by its hash and render word for word as before, and were written again. The request queue is regenerated from the
    logs. Of the 33 district requests, 12 are answered and 21 have had no reply; TCEQ's is acknowledged.
- *The check-in of 2026-11-05:* eleven offices wrote between 18:28 UTC on 11-04 and 17:20 on 11-05, three on the
  requests of 10-31 and eight on the permit-register letters of 11-04. Nothing was sent; one reply is drafted for Ethan.
  - *How the mail was read:* each request thread by its Gmail id (the 34 of 10-31, the 36 of 11-04 and the three
    replies in new threads), as metadata first, then every new message in full. No new bounce.
  - *Culberson County GCD* (`frac24` n=17, `clarification`): an acknowledgement promising an itemized estimate, then a
    question, "Can you please verify who you are with or that this is not an AI Bot." A reply is drafted for Ethan in
    its thread, saying the request is Ethan's and that an AI assistant helps prepare it; the organization is Ethan's to
    add.
  - *Neches and Trinity Valleys GCD* (`frac24` n=26, now `records`): "For #3, please refer to our District Rules
    adopted October 19, 2026". The rules read on 10-29 were the July 2024 amendment; the October 2026 rules were read
    for its entry and block on 2026-11-05 ("Neches and Trinity Valleys GCD's rules of 15 October 2026", below).
  - *South Plains UWCD* (`frac24` n=31, `no_records`): "We do not maintain a permit list with permitted volumes and/or
    reported production." With its answer of 11-03 the request is complete.
  - *San Patricio County GCD* (`registers` n=46, `records`): its permitted wells and the approximate use by the
    district, in two messages. The second message's sheet is saved and hashed; the first message's (Water_Used.xlsx) is
    not yet, as its raw read came back inline rather than to a file, and is for the next check-in.
  - *Southern Trinity GCD* (`registers` n=48, `partial`): its permits are on its website one by one, and "The district's
    MAG is 20,649 acre-feet". Its production as the reply states it, in gallons: 4,497,502,000 in 2025 (13,802.3
    acre-feet), 4,680,076,000 in 2024, 7,794,746,000 in 2023 (23,921.2 acre-feet, above the MAG), 4,908,251,000 in 2022,
    4,095,218,000 in 2021 and 3,886,573,000 in 2026 to October, with 4,287,059,000 under a second "2022" where 2020
    would fall. It also sent its list of Non-Historic Use Production Permits issued this year, a scan.
  - *Hays Trinity GCD* (`registers` n=60, `partial`): points to the Use table of its 2025 Annual Report, production by
    group and not by permit, in place of the records; no permit register.
  - *Lone Star GCD* (`registers` n=62): acknowledged.
  - *McMullen GCD* (`registers` n=63, `no_records`): "The District does not have a permit register or any other form
    of information about the wells other than the paper copy of the wells that were drilled. The district does not
    require pumping …"
  - *Red River GCD* (`registers` n=66, `clarification`): asks for its open records request form, filled in and
    returned. The form is saved; filling it in is Ethan's.
  - *Rolling Plains GCD* (`registers` n=68, `records`): its meter database ("groundwater production data") and no
    other responsive record.
  - *Upper Trinity GCD* (`registers` n=70, `clarification`): will start on the request and asks for a phone call to
    confirm what is wanted. The call is Ethan's.
  - *Nothing is imported yet.* The four saved files are hashed in `reply_attachments.csv` and held in the git-ignored
    `replies/`. No rules file changed, so no golden row moved. The request queue is regenerated from the logs: of the 33
    frac-water and oil-set requests 13 are answered, and of the 36 register letters 7 are answered and one acknowledged.
- *The check-in of 2026-11-06:* five messages came between 17:20 UTC on 11-05 and 17:48 on 11-06, one on a request of
  10-31 and four on the letters of 11-04. Nothing was sent; two answers are drafted for Ethan.
  - *How the mail was read:* each request thread by its Gmail id (the 34 of 10-31, the 36 of 11-04 and the three
    replies in new threads), as metadata first, then every new message in full, and then the mail since 11-05 for a
    reply from an office in a new thread (none came).
  - *Colorado County GCD* (`frac24` n=15, now `partial; clarification`): asks in writing whether the request wants "the
    most recent five years or for the years the District has them", as the reply of 11-04 put it, since the answer
    changes the time and the cost. It points to its published fee schedule; for open records the District's fees page
    (read 2026-11-06) gives $0.10 a page, $25 an hour to locate, compile and reproduce, billed in quarter hours, and
    postage at cost. It asked for an answer before noon Central the same day. The answer drafted in its thread: the
    most recent five reporting years, as the request asked, any charge under the schedule accepted.
  - *Mesquite GCD* (`registers` n=64, `clarification`): asks what the information will be used for, or the specific
    scope wanted, saying an answer is voluntary and will not change its response. A two-sentence answer is drafted in
    its thread.
  - *Blanco-Pedernales GCD* (n=51) and *Presidio County UWCD* (n=44): acknowledged. Presidio's office begins next week
    and will send an itemized estimate if the charges are to exceed $40.
  - *Hudspeth County UWCD No. 1* (n=56): no reply, and not yet a bounce. Gmail's delay notice of 11-05, 19:09 UTC,
    says the receiving host for `dellcity.com` refused connections, and it retries until 11-07, 18:20 UTC. The
    District's own contact page (`hcuwcd1.org`, read 2026-11-06) gives a second address, on its own domain, now in
    the log; it is for Ethan, and nothing goes to it unless the delivery fails for good and he says so. The same site
    lists the District's permitted wells with a well-location download (`wells.hcuwcd1.org`), naming each well's
    holder. Only its first page was read, and nothing of it is kept; a plan round decides whether its counts become a
    store.
  - *Real-Edwards C&RD* (n=45): its thread counts a second message that the Gmail tools cannot read (it is not in the
    inbox, sent mail, drafts or trash as they see them). It may be in Spam; that is Ethan's to look at.
  - *Nothing is imported.* No file came. San Patricio County GCD's first sheet (Water_Used.xlsx) is still not saved:
    the tools return that message's raw form inline rather than to a file, so it stays in Gmail. The request queue is
    regenerated from the logs: of the 33 frac-water and oil-set requests 13 are answered, and of the 36 register
    letters 8 are answered and three acknowledged. Regenerating it also rewrote Neches and Trinity Valleys GCD's
    letter file to cite the rules read on 11-05; the copy as sent, under `sent/2026-10-31/`, is unchanged.
- *The check-in of 2026-11-07:* two offices wrote after 17:48 UTC on 11-06, where the check-in of 11-06 stopped
  reading, both later that day, and Gmail gave up on one delivery. Nothing was sent; one acceptance is drafted for
  Ethan.
  - *How the mail was read:* each request thread by its Gmail id (the 34 of 10-31, the 36 of 11-04 and the three
    replies in new threads), as metadata, then every new message in full; then the 74 recipient addresses and
    domains, four to a search, for mail since 11-06, and the delivery notices since 11-06. The search found Colorado
    County GCD's second new thread, and Southwestern Travis County GCD's acknowledgement, which the thread-by-thread
    pass had listed but the check-in had passed over.
  - *Colorado County GCD* (`frac24` n=15, now `partial; clarification; estimate`, fee 50.00): at 18:36 UTC on 11-06,
    36 minutes after the noon (Central) by which it had asked for an answer, the District's office sent, in a second
    new thread, an invoice dated 2026-11-06 for "the two hours of document retrieval": $50.00, by check payable to
    the District at the address the invoice gives. It asks to be told when Ethan is ready for it to proceed. That is a
    quoted charge, so an acceptance is drafted in that thread: Ethan accepts the $50.00 and asks it to go ahead. It is
    due within ten business days of the estimate, by 2026-11-23 (§ 552.2615(b); Veterans Day is not counted). The
    invoice does not say which years it covers; the answer to the office's question of 11-06 (the most recent five
    years, as the request asked) is still a draft in the first thread. The invoice is saved and hashed.
  - *Southwestern Travis County GCD* (`registers` n=69): acknowledged on 11-06; the District will provide responsive
    information under the Act.
  - *Hudspeth County UWCD No. 1* (n=56): the delivery failed for good. After a further delay notice (11-06, 22:14
    UTC), Gmail's notice of 11-07, 20:34 UTC ("Message not delivered", status 4.4.1) says the mail host for
    `dellcity.com` still refused connections. The District's second address, from its own contact page (`hcuwcd1.org`,
    read 2026-11-06), is in the log; nothing goes to it until Ethan says so.
  - *Nothing is imported:* an invoice is not a record the request asked for. The request queue is regenerated from
    the logs: of the 33 frac-water and oil-set requests 13 are answered, and of the 36 register letters 8 are answered
    and four acknowledged.
- *The check-in of 2026-11-08:* no office wrote after 17:48 UTC on 11-07, and nothing bounced; nothing was logged or
  drafted.
- *The check-in of 2026-11-09:* one office wrote after 17:48 UTC on 11-08, and nothing bounced. Nothing was sent; one
  answer is drafted for Ethan.
  - *How the mail was read:* every thread with mail on 11-08 or 11-09, the promotions and social tabs among them, by
    its newest message, and the request's own thread in full; and the delivery notices since 11-08. The only other
    office that wrote is a county clerk's, on the deed-records campaign, which this check-in does not cover.
  - *Upper Trinity GCD* (`registers` n=70, now `clarification; clarification`): at 14:39 UTC on 11-09 the District's
    office asked, in the request's own thread, whether the summary in its annual reports would do or the raw data was
    wanted. An answer is drafted in that thread for Ethan: the annual reports' summary is fine for the reported
    production, for the most recent five reporting years; for the permit register, the permit list itself as the
    District's system keeps it, since the request needs each permit's use class, aquifer and permitted volume, which a
    summary would not show.
  - *Nothing is imported:* no file came. The request queue is regenerated from the logs: of the 33 frac-water and
    oil-set requests 13 are answered, and of the 36 register letters 8 are answered and four acknowledged.
- *The check-in of 2026-11-10:* one office wrote after the check-in of 11-09, and nothing bounced. Nothing was sent or
  drafted; the files that came wait for Ethan.
  - *How the mail was read:* the 74 request threads by Gmail id, each by its newest message, none newer than Upper
    Trinity GCD's of 14:39 UTC on 11-09; then every inbox thread with mail on 11-09 or 11-10, both pages of it, and the
    delivery notices since 11-08 (none). The only other offices that wrote are four county clerks', on the
    deed-records campaign, which this check-in does not cover.
  - *Plum Creek Conservation District* (`registers` n=65, `records`): at 12:57 UTC on 11-10, in a new thread rather
    than the request's own, the District's office sent the records asked for: its permitted wells workbook for 2026, a
    draft 2025 water use report and a zip of water use files. It wrote that all its permits are 30-year permits, each
    reviewed every five years. The message is 20.8 MB, more than the Gmail connector carries (its raw fetch failed),
    so, as with a Drive link, the files go to Ethan to save; they are hashed into `reply_attachments.csv` and read by
    the register importer once he has.
  - *Nothing is imported:* no file could be read yet. The request queue is regenerated from the logs: of the 33
    frac-water and oil-set requests 13 are answered, and of the 36 register letters 9 are answered and four
    acknowledged.
- *The check-in of 2026-11-11:* five offices wrote after the check-in of 11-10, two of them with records, and nothing
  bounced. Nothing was sent; three replies are drafted for Ethan, and one office's files wait for him to save.
  - *How the mail was read:* each of the 73 request threads and Plum Creek's new one by its Gmail id, the four with
    new mail in full and the rest as metadata, none of the rest holding a message newer than the check-in of 11-10
    recorded; every inbox thread with mail on 11-10 or 11-11, both pages of it; all mail since 11-10 that Ethan did
    not send, as ids, which gave the same threads and one more that returns no message; and the delivery notices since
    11-10 and Spam (none). Duval County GCD's message came in a thread of its own, found in the inbox pass. The only
    other offices that wrote are three county clerks', on the deed-records campaign, which this check-in does not
    cover.
  - *Duval County GCD* (`oil_set` n=9, `clarification`): at 20:59 UTC on 11-10, in a new thread rather than the
    request's own, the District's office wrote that its production permits from prior years "have expired and have
    been renewed by owners", that they are for a five-year period, that a letter went to the landowners with
    production permits and "no renewals were forward to the Duval GCD office", and that "Most production permits have
    new land owners with no interest in the production permits, up to November 2026". It asks: "Please give Duval
    County Groundwater information about yourself and who you represent." It says nothing of reported production or of
    the rules as adopted, the letter's second and third items, so its block takes nothing. A reply is drafted in that
    thread: who Ethan is, the organization he gave North Texas GCD on 11-02, and the purpose as the letter stated it.
    Whether the permits were renewed is not clear from the message; the office gives its telephone number for
    questions.
  - *Brewster County GCD* (`frac24` n=12, acknowledged): at 20:39 UTC on 11-10 the District's office wrote that it has
    the request and is processing it, its general manager being new to the role, and that "there are currently no fees
    associated with this request". Its follow-up still comes after 11-17 if nothing more does.
  - *Central Texas GCD* (`registers` n=35, `records`): at 19:50 UTC on 11-10, "Pursuant to your public information
    request on 11-4-26, please find the attached files." Nine files: three CSV exports dated 11-10 (permits,
    production volumes and a search result) and six PDF and image files named for 2025's total production by aquifer
    and its permit production by aquifer. The message is 11.8 MB, more than the Gmail connector carries (its raw fetch
    failed on 11-11), so, as with Plum Creek's, the files go to Ethan to save; they are hashed into
    `reply_attachments.csv` and read once he has.
  - *Comal Trinity GCD* (`registers` n=52, `clarification`): at 18:14 UTC on 11-11, "Please use the attached form to
    submit your request." The form is the Texas Public Information Act request form (rev. 10/1/2019), a fillable PDF
    with no signature line. It is completed outside the repository with the details Ethan sent North Texas GCD on
    11-02 and a description of the two records, by e-mail, as electronic copies; its two questions on agreeing to
    redactions keep the form's own answer, No, and are his to change. A reply is drafted in the thread, with a note to
    attach the form: the Gmail connector attaches a local file only to a new message, not to a reply in a thread.
  - *Menard County UWD* (`registers` n=57, `partial`): at 18:03 UTC on 11-11 the District's office sent a report from
    its database, made "to include the fields identified in your public information request": 43 non-exempt wells, all
    in Menard County, each with its use, aquifer, estimated depth, status and how its use is determined (38 by meter,
    5 by observation); 7 carry a permitted annual production, 1,292 acre-feet a year in all. It holds nothing on
    reported production and the message says nothing of it, so a two-line question is drafted in the thread.
  - *Nothing is imported.* Menard's list gives a permitted volume for 7 wells, and the register importer keeps a sum
    for every use and aquifer however few permits it adds: four of its sums here (one use and three aquifers) would be
    one well's own figure, which the letter said would not be published. The importer gets a floor of three, as the
    producer sheets' route has, before a register this small goes in ("Still to do"). The request queue is regenerated
    from the logs: of the 33 frac-water and oil-set requests 14 are answered and one acknowledged, and of the 36
    register letters 12 are answered and four acknowledged.
  - *Imported the same day, after the check-in:* the importer was rewritten under a floor of three first ("The
    register importer under a floor of three", below), and three held registers went in as aggregates. San Patricio
    County GCD's: 70 permits, 54 with a volume, 58,741 acre-feet a year, where the sheet's own total, 48,201, is a sum
    over its first 44 rows; and the metered use of 17 rows, kept apart. Neches and Trinity Valleys GCD's: 610 permits,
    604 with a volume, 73,466 acre-feet a year, the sheet's own total the same. Menard County UWD's: 43 wells, 7 with
    a permitted volume, 1,292 acre-feet a year, its four sums that were one well's own not stated. No row reads the
    stores yet.
- *The check-in of 2026-11-12:* no office wrote after the check-in of 11-11, and nothing bounced. Nothing was sent,
  and nothing is imported; the nine drafts made before it wait for Ethan, among them Colorado County's acceptance of
  its $50.00 estimate (due 11-23), and Central Texas GCD's and Plum Creek CD's files still wait for him to save.
  - *How the mail was read:* each of the 75 request threads by its Gmail id, and the three offices' threads of their
    own (Duval County GCD's, Plum Creek CD's and Colorado County's second), as metadata, none holding a message newer
    than the check-in of 11-11 recorded; 20 searches by sender and by domain from 11-10, four senders at a time, which
    found no thread outside those; and the delivery notices since 11-10 (none).
- *2026-11-13, San Patricio County GCD's first sheet* (`registers` n=46): the attachment of its first reply of 11-04,
  which the Gmail tools had returned inline, came as a file through the attachment tool and is saved and hashed
  (`Water_Used.xlsx`, 9,617 bytes, sha256 `6674feaf…`, under `replies/registers_46/`, its row in
  `reply_attachments.csv`). It is the District's approximate use in acre-feet by use and year, 2019 to 2025:
  Agriculture, Municipal, Industrial and their Total, which is 2,623.0 in 2019, 2,335.3 in 2020, 2,883.7 in 2021,
  4,048.2 in 2022, 2,891.1 in 2023, 3,173.0 in 2024 and 3,186.3 in 2025, each the sum of its uses within 0.1. Like
  Colorado County's summary, it has no import route; a plan round decides. Nothing was sent, and the request's row in
  its log is as it was, the reply having been logged on 11-04.
- *2026-11-13, Central Texas GCD's and Plum Creek CD's files* (`registers` n=35 and n=65): the attachment tool, which
  takes a file of up to 12 MB, brought each attachment of their replies of 11-10, which the connector's raw fetch could
  not carry: Central Texas GCD's nine files and Plum Creek CD's three (the logo in its signature is not a record and is
  not kept), saved and hashed under `replies/registers_35/` and `replies/registers_65/`, each with its row in
  `reply_attachments.csv`. Their permit registers are imported, after the importer was made to add nothing for a zero
  ("Two more registers, and a zero adds nothing", below). Central Texas GCD's monthly production by well and Plum
  Creek CD's annual water use reports, 2011 to 2025, are described there; they have no import route yet, and a plan
  round decides. Ethan no longer needs to save either message's files. Nothing was sent, and the requests' rows in
  their log are as they were, the replies having been logged on 11-11.
- *The check-in of 2026-11-13:* two offices wrote after the check-in of 11-12, one with records and one with an
  estimate, and nothing bounced. Nothing was sent; two replies are drafted for Ethan.
  - *How the mail was read:* each of the 73 request threads by its Gmail id, and the three offices' threads of their
    own (Duval County GCD's, Plum Creek CD's and Colorado County's second), as metadata, Hemphill County UWCD's the
    only one holding a message newer than the check-in of 11-12 recorded. The list's two other ids, which return no
    thread, are messages inside two of those threads: Menard County UWD's and Comal Trinity GCD's replies of 11-11.
    Then 15 searches by sender and by domain from 11-12, four senders at a time, which found one thread outside those,
    TCEQ's; and the delivery notices since 11-12 (none).
  - *Hemphill County UWCD* (`registers` n=39, `records`): at 18:18 UTC on 11-12, in the request's own thread and after
    the check-in of 11-12 had read the mail, the District's office sent "the requested information": its list of
    permits (`Permits.xlsx`), its metered production readings by well (`Production.xlsx`) and its statement of actual
    charges for the request, dated 11-10: $15.00 of staff time, at $15.00 an hour, and nothing for copies. It wrote
    that the District "all falls in Hemphill County and only Hemphill County and all our wells are in the Ogallala
    Aquifer". The statement gives no way to pay and no date, so a draft in the thread asks how the District would like
    it paid. The three files are saved under `replies/registers_39/`, and the register is imported under the importer's
    fourth version, which withholds any sum that would give one permit's volume back with the others ("Hemphill County
    UWCD's register, and no permit given back across splits", at the end).
  - *TCEQ* (`tceq` n=1, `estimate`): at 16:05 UTC on 11-13, in a thread of its own, TCEQ's public information office
    wrote that information responsive to the request of 10-31 (PIR 122177, received 11-02) was located, and sent its
    Itemized Estimate of Charges (no. 252896): $72.00, for 240 minutes of non-programming labor at $0.25 a minute and
    20% overhead, delivered electronically. No deposit is asked, the estimate being under $100.00, and the invoiced
    charges may exceed it by up to 20% (§ 552.2615(c)), so $86.40 at most. A written acceptance is due by the tenth
    business day after the letter of 11-13, or the request is withdrawn: 2026-12-01 with Thanksgiving and the day
    after not counted, 11-27 if they were, so the draft is best sent by 11-25. An acceptance is drafted in that thread:
    it accepts the charges, agrees to pay the amount in the itemized statement and asks for the records by e-mail.
    Both files are saved under `replies/tceq_1/`. The records come within ten business days of the acceptance; what
    TCEQ located is not said.
  - *The request queue* is regenerated from the logs: of the 33 frac-water and oil-set requests 14 are answered and one
    acknowledged, as before, and of the 36 register letters 13 are answered and four acknowledged.
- *The check-in of 2026-11-14:* two offices wrote after the check-in of 11-13, both with records, and nothing bounced.
  Nothing was sent and nothing is drafted: neither reply states a charge or asks anything back.
  - *How the mail was read:* the 78 ids of 11-13's list, each by its Gmail id, then 19 searches by sender and by
    domain from 11-13, four senders at a time, TCEQ's and the delivery notices among them. Brewster County GCD's
    thread held a message newer than the check-in of 11-13, and Medina County GCD's one sent after that check-in read
    the mail. That message refers to an earlier one sent "from the Gmail account the district uses for fallback", and
    a search by the District's name found it in a thread of its own, sent at 04:39 UTC on 11-13: before the check-in
    of 11-13 read the mail, which searched the District's own domain and its other address, not that account. TCEQ's
    thread holds nothing new since its estimate of 11-13.
  - *Brewster County GCD* (`frac24` n=12, `records`): at 15:19 UTC on 11-14, in the request's own thread, the
    District's office sent "the information responsive to your request numbers 1 and 2", a workbook of its permits and
    groundwater production, and wrote: "because we share aquifers with neighboring counties and Groundwater
    Conservation Districts (GCDs), total figures specific to our local area do not exist". On item 3, "there is
    currently no oil and gas drilling or production in Brewster County, so we have no records responsive to this
    request", which the District's oilfield block now quotes, dated, under `responses:`. Its rules stay SILENT on frac
    water. No charge is stated. The workbook is saved under `replies/frac24_12/`, and its permit sheet is imported
    under the importer's fifth version ("Brewster County GCD's and Medina County GCD's registers, and what follows a
    list's total", at the end).
  - *Medina County GCD* (`registers` n=42, `records`): the District's office sent its permit register and its usage
    data, writing "2024 is the most recent record that is not in draft form, and the data is provided for that year
    and the preceding four years in the usage data" and "If the data provided suffices for your request, no additional
    charge will be incurred". It sent them twice on 11-13, the same two files byte for byte: at 04:39 UTC from the
    Gmail account it uses while its own mail is down, and at 19:22 UTC from its own address, in the request's thread.
    Both files are saved under `replies/registers_42/` from the second, the register is imported, and the usage data
    is described with it at the end. The records answer the request, so nothing is asked back.
  - *The request queue* is regenerated from the logs: of the 33 frac-water and oil-set requests 15 are answered and
    none is only acknowledged, and of the 36 register letters 14 are answered and four acknowledged.

**Fees, from 2026-11-01.** Asked for a limit under which a quoted charge need not come to him first, Ethan said "i dont
care what it cost". So for these 34 requests no quote waits on a question to him:
- *An estimate or a quoted charge* gets an acceptance the same day, as a Gmail draft in that office's own thread: a
  short reply saying he accepts the estimated charges and asking it to go ahead, repeating nothing of the request. The
  daily check-in drafts it, logs it (`fee_quoted`, `notes`), and tells Ethan the amount and the date it is due: ten
  business days after the estimate, or the request is withdrawn (§ 552.2615(b)).
- *Sending it stays with Ethan.* Claude Code's permission check would not let an unattended check-in commit his money,
  so the check-in drafts and does not send. Ethan sends the draft, or tells Claude Code in the session to send it.
- *Paying is Ethan's.* An invoice, a deposit request or payment instructions go to him with the amount, how to pay and
  the date due: TCEQ asks a 50% deposit on an estimate of $100 or more, payable within 10 business days or the request
  is withdrawn. No card or bank details are entered anywhere, and no form or portal is submitted.
- *Anything else a reply needs*, such as a clarification or a narrowing, is drafted in Gmail for Ethan, as before.
- The county clerks' deed-records campaign is not changed: it stays in its quoting phase (`EMAIL_RULES.md`).

**A size, corrected later.** This step's commit wrote `freshness.json` before the gaps inventory's last rebuild, so it
gave `gaps.json` as 187,519 bytes; the file is 187,857. No check reads that figure. It was regenerated with the round-6
account.

## Round 7, step 61: keeping the refreshes moving (2026-11-01)

Round 7's plan (`oilfield-water-next-steps-7.md`, written 2026-11-01 from round 6's account) approves, among the rest: the
check-in dispatches any scheduled run that hasn't started within 6 hours of its slot, and the slow push is found and cut.
The Actions setting is still off, so every run still stops at its pull request.

**The slow push, found.** Run 2's push of `refresh/earthquakes` took 2 min 30 s; run 1's took 1.8 s. Run 1 made the
branch; run 2 replaced it.
- To replace a branch, `git push` reads the branch's old tip. The job's checkout is one commit deep and blobless (a sparse
  `actions/checkout`), so that tip isn't in it, and git fetched it on demand from GitHub, with its whole history of
  commits and trees.
- Reproduced in a clone made the same way (blobless, one commit deep, sparse), pushing to a local copy of the
  repository, with git's defaults (no `push.negotiate`):
  - replacing a branch whose tip the clone lacked, git fetched 13,871 objects in the middle of the push;
  - with the old tip fetched first, one commit deep, that fetch was 6 objects, and the push fetched only 5 more: the old
    copies of the five files it replaced, which it deltas against.

  Locally both pushes take under a second, since the "remote" is on the same disk. On the runner, the full-history
  fetch is the 2 min 30 s.
- **Cut:** `platform/refresh.sh` now fetches an existing refresh branch's tip, one commit deep, before it pushes, and
  prints the push's time ("pushed refresh/SOURCE in N s, replacing TIP" or "new branch"). If that fetch fails it says so,
  and the push fetches the tip itself, slowly, as before.
- The minutes: run 3, the earthquake run of 2026-11-01 (started 17:08 UTC), replaced `refresh/earthquakes`, and its
  push took 3 s, against run 2's 2 min 30 s. The job billed 3 minutes (2 min 43 s). The day's other first runs made new
  branches. The next two that replaced one were tceq's and bracs's re-runs on their fixes, the same evening: tceq's
  push took 1 s and bracs's 6 s. So the three pushes since the cut that replaced a branch took 1 to 6 s.

**Dropped runs.** GitHub started run 2 4 h 50 min after its slot, and says scheduled runs may be dropped under heavy
load. So the daily check-in moves from 11:47 to 17:47 UTC, six and a half hours after the earthquake slot (11:17). Each
day it looks at every slot from 11:47 UTC the day before to 11:47 UTC that day. Where no run of the slot's source has
started since the slot, it dispatches that source on `main` (`workflow_dispatch`) and records it here. A slot later than
11:47 UTC is looked at the next day.
- *2026-11-02:* the earthquake slot of 11:17 UTC had no run when the check-in looked (17:57). The check-in dispatched it
  on `main` at 18:02 as run 31 (id 41496752102), which replaced `refresh/earthquakes` (#8 updated at 18:05). Every other
  slot since 11:47 the day before had a run, the PWS slot by the push to `refresh/pws` at 18:29 on 11-01.
- *2026-11-02, later:* GitHub ran the 11:17 earthquake slot itself at 20:47 UTC (run 32), 9 h 30 min late, and the
  13:31 plan-reviews slot (the 2nd) at 22:24 (run 33), 8 h 53 min late, which opened #35.
- *2026-11-03:* no refresh had run since 22:24 the day before when the check-in looked (17:51). It dispatched the 11:17
  earthquake slot on `main` at 17:52 as run 34 (id 41688434759). The tceq slot of 14:53 falls after 11:47, so by this
  rule it is the next day's to look at; it was dispatched with it (run 35, id 41688440135) because step 78.4 and
  Tuesday's merge needed its rebuild. A second earthquake run (36, id 41690022897) followed at 18:02 for the merge's
  re-read ("Weekly refresh merges", 2026-11-03). GitHub's schedules ran hours late that day: the tests workflow's
  nightly run, due at 09:23, started at 17:10.
- *2026-11-04:* GitHub ran both of 11-03's slots late: the 11:17 earthquake slot at 18:27 UTC (run 37, 7 h 10 min
  late), which updated #8, and the 14:53 tceq slot at 20:40 (run 38, 5 h 47 min late), which opened #37 (run 35 had
  rebuilt it at 17:52 as well). The 11:17 earthquake slot of 11-04 had no run when the check-in looked (17:48); the
  check-in dispatched it on `main` at 17:48 as run 39 (id 41880718734), which finished at 17:51 and updated #8. No
  other slot falls between 11:47 on 11-03 and 11:47 on 11-04 (the 13:43 levels slot of the 4th is tomorrow's to look
  at). The tests workflow's nightly run, due at 09:23, started at 17:21. `water_freshness.py --check --as-of
  2026-11-11` finds nothing STALE: drought, the reservoirs and the two gauge-conditions stores fall due, and Friday's
  conditions run (11-06) refreshes them.
- *2026-11-05:* GitHub ran 11-04's two slots late: the 11:17 earthquake slot at 18:39 UTC (run 40, 7 h 22 min late,
  after the check-in's run 39), which updated #8, and the 13:43 levels slot of the 4th at 20:32 (run 41, 6 h 49 min
  late), which opened #39. The 11:17 earthquake slot of 11-05 had no run when the check-in looked (18:03); the check-in
  dispatched it on `main` as run 42 (id 42080570701), 18:03 to 18:06 on `938aad36`, which updated #8: its store is
  the first built since round 10's read time reached `main`. No other slot falls between 11:47 on 11-04 and 11:47 on
  11-05. The tests workflow's nightly run, due at 09:23, started at 17:29. `water_freshness.py --check --as-of
  2026-11-12` finds nothing STALE; four stores fall due within the week.
- *2026-11-06:* GitHub ran 11-05's 11:17 earthquake slot late, at 18:45 UTC (run 43, 7 h 28 min late, after the
  check-in's run 42), which updated #8. The 11:17 earthquake slot of 11-06 had no run when the check-in looked
  (17:48); the check-in dispatched it on `main` as run 44 (id 42265395842), 17:51 to 17:53 on `0cafd0a4`, which
  updated #8. GitHub then ran the slot itself at 17:59 (run 45, 6 h 42 min late), which updated #8 again. No other
  slot falls between 11:47 on 11-05 and 11:47 on 11-06: Friday's 13:07 conditions slot is tomorrow's to look at. The
  tests workflow's nightly run, due at 09:23, started at 16:49. `water_freshness.py --check --as-of 2026-11-13` finds
  nothing STALE: drought, the reservoirs and the two gauge-conditions stores fall due, and Friday's conditions run
  refreshes them.
- *2026-11-07:* GitHub ran 11-06's two later slots late: Friday's 13:07 conditions slot at 19:55 UTC (run 46, 6 h 48
  min late), which opened #43, and the 6th's 13:29 rrc slot at 20:00 (run 47, 6 h 31 min late), which opened #44. It
  ran the 11:17 earthquake slot of 11-07 at 16:50 (run 48, 5 h 33 min late), before the check-in looked, which updated
  #8. So every slot between 11:47 on 11-06 and 11:47 on 11-07 had a run, and nothing was dispatched. The tests
  workflow's nightly run, due at 09:23, started at 15:45 (run 3289). `water_freshness.py --check --as-of 2026-11-14`
  finds nothing STALE: drought, the reservoirs and the two gauge-conditions stores fall due, and run 46's rebuild of
  them, in #43, goes into `main` with Tuesday's batch.
- *2026-11-08:* GitHub ran both of 11-08's slots late, before the check-in looked (17:48 UTC): Sunday's 09:37 gwdb
  slot at 16:16 (run 49, 6 h 39 min late), which opened #87, and the 11:17 earthquake slot at 17:05 (run 50, 5 h 48 min
  late), which updated #8. So nothing was dispatched. The tests workflow's nightly run, due at 09:23, started at 16:05
  (run 3322) and passed. `water_freshness.py --check --as-of 2026-11-15` finds nothing STALE. That check-in had nothing
  to record; this entry is the next one's, from the runs as GitHub lists them.
- *2026-11-09:* The 11:17 earthquake slot of 11-09 had no run when the check-in looked (17:48 UTC); the check-in
  dispatched it on `main` as run 51 (id 42669572448), 17:57 to 18:00 on `4031894f`, which updated #8. No other slot
  falls between 11:47 on 11-08 and 11:47 on 11-09: the 9th's 15:11 twdb slot is the next check-in's to look at. That
  job reads TWDB's `www3.twdb.texas.gov`, whose certificate (issued 2026-10-13) has come without the intermediate that
  links it to a trusted root since at least 11-08 (the runner parity run of 11-04 still passed), so on `main` it fails
  until the fix of 2026-11-09 (`platform/bulk/tlsextra.py`) is merged there; a run that failed before then is
  dispatched again. The tests workflow's nightly run, due at 09:23, had not
  started by 18:50. `water_freshness.py --check --as-of 2026-11-16` finds drought and the reservoirs STALE on the record
  as committed (retrieved 11-01): run 46's rebuild of them (11-06), in #43, goes into `main` with Tuesday's batch,
  which leaves them due, not STALE, on 11-16, and Friday's 13:07 conditions slot (11-13) refreshes them again.
  After #88 merged (19:11 UTC) the 9th's twdb slot still had no run, so it was dispatched on `main` as run 52 (id
  42681184134), 19:12 to 19:25 on `d6cea00c`, through the verified session; it passed and opened #89, whose seven
  `oilfield_demand` rows, one at each oilfield golden parcel, are stale until re-read by hand.
- *2026-11-10:* GitHub ran the 9th's 15:11 twdb slot late, at 23:45 UTC (run 54, 8 h 34 min late, after the
  dispatched run 52), which updated #89. The 11:17 earthquake slot of 11-10 had no run when the check-in looked (16:17
  UTC); the check-in dispatched it on `main` as run 55 (id 42860401400), 17:00 to 17:04 on `f51b2a36`, which updated #8.
  Tuesday's 14:53 tceq slot had no run either, so tceq was dispatched as run 56 (id 42861430090, 17:06 to 17:15), and
  rrc with it as run 57 (id 42861438382, 17:06 to 17:21), so that #37's and #44's stores were built the day their rows
  were re-read; both passed and updated their pull requests. The tests workflow's nightly run of 11-09 started at 19:54
  (run 3325) and passed; 11-10's, due at 09:23, started at 17:08 (run 3354) and passed. `water_freshness.py --check
  --as-of 2026-11-17` finds nothing STALE after Tuesday's merge (below): drought, the reservoirs, the two
  gauge-conditions stores and the PWS restrictions fall due, and `reclaimed_auth.json` waits on TCEQ's answer (due
  11-17). The 11:17 earthquake slot's own run came at 18:41 (run 58, id 42877708625, 7 h 24 min late, on
  `1553f3db`), after Tuesday's merge had taken run 55's store; it updated #8 again, which stays open for the next
  Tuesday.
- *2026-11-11:* GitHub ran two of the 10th's slots late, after that day's check-in: the monthly 14:13 climate slot at
  20:47 UTC (run 59, id 42898729389, 6 h 34 min late, on `c03d9ab2`), which passed and opened #107, and Tuesday's
  14:53 tceq slot at 21:03 (run 60, id 42901277571, 6 h 10 min late), which failed. Its step "Refresh tceq" stopped
  sixteen seconds in (21:04:59 to 21:05:15) on `ConnectionRefusedError: [Errno 111] Connection refused`: TCEQ's site
  refused the connection for the pending-applications page, which `build_produced_water_permits.py` fetched once,
  outside the network rule. The run opened issue #108. No store was lost by it: the check-in's own run 56 had rebuilt
  the store at 17:06 the same day, and Tuesday's merge took it. The builder now fetches under `netrule.retry` ("The
  applications builder under the network rule", below); once that is on `main`, tceq is dispatched there and #108
  closed when the run passes. GitHub ran the 11:17 earthquake slot of 11-11 at 18:43 (run 61, id 43080439228, 7 h 26
  min late, on `a6627217`), before the check-in read the runs, which updated #8. So every slot between 11:47 on 11-10
  and 11:47 on 11-11 had a run, and nothing was dispatched. The tests workflow's nightly run, due at 09:23, started at
  17:16 (run 3385) and passed, the first full job to pass since #119 merged (#121's record, below).
  `water_freshness.py --check --as-of 2026-11-18` finds nothing STALE: drought, the reservoirs and the two
  gauge-conditions stores fall due, and Friday's 13:07 conditions slot (11-13) refreshes them; the PWS restrictions
  fall due, and the 15th's 13:19 slot refreshes them; the districts' board orders (`district_orders.json`, read by
  hand on 09-18) come due on 11-18, a re-read by hand; and `reclaimed_auth.json` waits on TCEQ's answer (due 11-17).
  Open pull requests into `main`: #107 and #8, for Tuesday's merge of 11-17, and #1.
- *2026-11-11, the board orders re-read:* `district_orders.json` was re-read a week before its sixty days ran out. The
  one order it holds, Barton Springs/EACD's interim permitting order of 2026-09-10, ended on 2026-10-16 by its own
  first test: the Board adopted the amendments it waited for by Resolution No. 101626, which "take effect upon their
  adoption on October 16, 2026". The reader now says an ended order as ended. The District's entry in
  `district_rules.yaml` is re-read from the Rules & Bylaws Volume 1 effective that day, which set a production
  allowable per acre for new Trinity permits where the entry had said no per-acre figure (`water-evidence.md`,
  "District board orders"). The store is FRESH until 2027-01-10.
- *2026-11-11, Barton Springs/EACD's fees:* the District's fee schedule for fiscal year 2027, effective 2026-09-01, is
  read into the three stores that held FY25's. A Trinity Production Permit's fee is $0.51 per 1,000 gallons, where it
  was $0.37. The locator had not seen the schedule: its file name is written with hyphens, and the pattern's words
  were separated by whitespace (`water-evidence.md`, "Documented charges").
- *2026-11-11, the fee-document locator's second look:* all 67 districts' sites looked at again, each asked for its
  robots.txt first. Four documents not read before are read, among them Blanco-Pedernales GCD's export fee of
  $0.206/1,000 gallons, effective 2026-11-01; two notices of hearings on export fees are set apart; Brazoria County
  GCD's site now bars crawlers and South Plains UWCD's refused, and what September read of them is kept. 46 documents
  across 26 districts; 40 requests prepared, none sent (`water-evidence.md`, "Documented charges").
- *2026-11-11, the day a fee schedule takes effect:* the clause on a district's schedule is dated by the day it takes
  effect, the latest it prints where it prints several, and by its adoption only where it prints no effective day. Six
  districts' clauses change; Northern Trinity GCD's had said "adopted December 17, 2018" of a rate effective January
  1, 2026 (`water-evidence.md`, "Documented charges").
- *2026-11-12, robots.txt in the scheduled change check:* one rule for every crawler, in `robotsrule.py`;
  `source_check.py` asks each host before any document of it. A trial run found 7 of the 50 rulebooks on hosts whose
  robots.txt bars or refuses the fetch; they join Mesa UWCD's as rulebooks a person looks at (the section at the end).
- *2026-11-12, robots.txt in the district crawlers a person runs:* the two locators and the four readers of district
  sites keep the rule, through their own sessions, whose redirects are held to it; the rules reader keeps a reading it
  cannot fetch again (the section at the end).
- *2026-11-12, a rate the schedule itself ends:* Trinity Glen Rose GCD's rate charged through December 31, 2023 leaves
  its clause, which says so; no other district's clause moves (the section at the end).
- *2026-11-12, the rainfall and DFC tracking builders:* each asks a host's robots.txt first and fetches under the
  network rule, a 403 never tried again (the section at the end).
- *2026-11-12:* the one slot between 11:47 on 11-11 and 11:47 on 11-12, the 11:17 earthquake slot of 11-12, had no
  run when the check-in looked (17:58 UTC). The check-in dispatched it on `main` as run 63 (id 43275062507, 17:58 to
  18:02, on `e2b0a962`), which passed and updated #8. GitHub ran the slot itself later, at 18:57 (run 64, id
  43285160227, 7 h 40 min late, on `e2b0a962`), which passed and updated #8 again. The tests workflow's nightly run,
  due at 09:23, started at 17:38 (run 3406) and passed at 18:07. `water_freshness.py --check --as-of 2026-11-19` finds
  nothing STALE: drought, the reservoirs and the two gauge-conditions stores fall due, and Friday's 13:07 conditions
  slot (11-13) refreshes them; the PWS restrictions fall due, and the 15th's 13:19 slot refreshes them; and
  `reclaimed_auth.json` waits on TCEQ's answer (due 11-17). Open pull requests into `main`: #124, #107 and #8, for
  Tuesday's merge of 11-17, and #1.
- *2026-11-13:* the one slot between 11:47 on 11-12 and 11:47 on 11-13, the 11:17 earthquake slot of 11-13, ran on
  time: GitHub started it at 11:21 (run 65, id 43416356355, 11:21 to 11:25, on `96fc8d24`), which passed and updated
  #8. So nothing was dispatched. Friday's 13:07 conditions slot had no run by 18:19 UTC; it is the next check-in's to
  look at. The tests workflow's nightly run, due at 09:23, started at 09:26 (run 3425, id 43401382171) and passed at
  09:44. `water_freshness.py --check --as-of 2026-11-20` finds nothing STALE: drought, the reservoirs and the two
  gauge-conditions stores fall due, and Friday's conditions slot refreshes them; the PWS restrictions fall due, and the
  15th's 13:19 slot refreshes them; and `reclaimed_auth.json` waits on TCEQ's records, which its estimate of 11-13
  prices at $72.00 (step 55). Open pull requests into `main`: #124, #107 and #8, for Tuesday's merge of 11-17, and #1.
- *2026-11-13, the reclaimed-water record:* the record of how TCEQ was searched for a register of Chapter 210
  authorisations (`wateruse.py`) said its records request "HAS NOT BEEN SENT", and the request page's title said "not
  sent". The request went on 2026-10-31 and TCEQ estimated its charges on 11-13 (step 55). The record now says it went,
  and points to the request's log for where it stands rather than saying it; the page's title says it was sent. No
  parcel's line moves: that part of the record is kept out of the rendered clause.

**No store goes STALE meanwhile.** `water_freshness.py --check --as-of` on the record as it stands:
- 2026-11-14: drought and reservoirs;
- 2026-11-15: the gauge conditions and their rows;
- 2026-11-28: the PWS restrictions;
- 2026-12-02: the nClimDiv county series and its rows.

That is the seven STALE by 2026-12-08. The by-hand dates cover each before its day: the conditions group on 2026-11-12
and every 7 days after, the PWS restrictions on 11-26, and the nClimDiv series by 12-01. The other eleven of the year's 18 go
STALE from 2026-12-28, and the check-in refreshes each by hand the week before, while no refresh pull request can open:
- the recorder wells and GHCN precipitation (by 12-30);
- the NPDES SIC table, the produced-water permits and the earthquakes;
- the NPDES permits, the reservoir history and TexNet's injection;
- the plan reviews.

FracFocus, also due 12-31, is Part B's (step 68).

## Round 7, step 62: distances on the ellipsoid (2026-11-01)

Approved in round 7's plan: every water layer and every reader measures along the GRS80 ellipsoid; the BRACS builders
keep five decimals; every golden row the change moves is re-read at its source.

**The one distance.** `platform/etl/pointgrid.py` now measures metres along GRS80 with pyproj's `Geod` (Karney's
algorithm). Until now the water layers measured on a sphere of the mean radius. In Texas that sphere makes north-south
distances 0.21–0.37% too long and east-west ones 0.18–0.23% too short: up to about 30 m at 5 mi. The positions are NAD83
or WGS84, whose ellipsoids differ by a tenth of a millimetre, so GRS80 serves both.
- **Moved onto it:** the 27 layer modules that measure a distance:
  - `desalsupply`, `wastesites` and `producedwaterpermits`, which called pointgrid's old sphere;
  - the seven that kept points in radians: `gauges`, `ghcnprecip`, `reservoirs`, `springflow`, `springmeasure`,
    `springs`, `twdbrecorders`;
  - `disposal`, `impaired`, `swdscreen`, `waterinfra`, `reclaimedauth`, `protectiondepths`;
  - `wellbores` and `surfacecasing`, which measure numpy arrays at once;
  - the seven district modules (`districtatlas`, `districtlevels`, `districtquality`, `districtregisters`,
    `districtunits`, `eaawells`, `subsidencewells`);
  - `waterplan` and `subsidence`, which measure to a boundary on a flat frame, now scaled by GRS80's radii of curvature
    at the point, as `districtatlas` measures to a line: within a fraction of a metre of the geodesic a few miles out.
    (`subsidence` moved in step 64's commit, found by a last search.)
- **Also moved:** two builders' distances (`build_fracfocus.py`'s copies-apart test, `build_orphan_wells.py`'s check
  against RRC's bottom spots), and the readers (`qa_common.hav`, and the five readers that measured for themselves).
- **The search boxes.** Before measuring, several layers cut a box sized at 111,320 m to a degree of latitude. In Texas
  a degree of latitude measures 110,793–110,978 m on the ellipsoid, so those boxes stopped 0.3–0.5% short of the ring
  north and south, and could miss a point inside it (0.1% short even on the sphere). Each box is now sized by the
  smallest meridian degree, `pointgrid.M_PER_DEG_LAT_MIN` (110,574 m), which no ellipsoidal distance undercuts.
- **Not moved:** the statewide parcel pipeline (`platform/bulk/*_bulk.py`, `county_shapes.py`), the non-water layers
  (`hazards`, `programgeo`, `power_econ`, the portal's `locate`, the tax-sale list) and the planar tools
  (`assembly`, `lead_clusters`, `regrid_pull`, `well_depth_surface`). Their figures aren't golden rows, and moving the
  pipeline would re-score every parcel: not part of this step.
- **Time:** the same 300-point render (the eight golden parcels and 292 points drawn inside Texas, every row) took 240 s
  before and 211 s after; the processor time was the same (3 min 32 s), so the ellipsoid costs nothing measurable.

**What moved, over those 300 points.** 32 of the 101 row types changed somewhere. Most moves are a tenth of a mile in a
distance printed to a tenth (commercial waste sites at 183 points, desalination plants at 179, earthquakes at 161,
driller's reports at 131) or a few metres where a row prints metres (planning-area boundaries at 69). The rest are a
point at a ring's edge crossing it, or one of two near-equal "nearest" items taking the other's place: two gauges both
5.0 mi away, two springs 28.5 and 28.6 mi away, a 203-interval BRACS well at the 5-mi edge. I read the large moves in
context, with names masked; each had one of those causes.

**BRACS, five decimals.** Both builders round positions to five decimals (TWDB's own) instead of four. Rebuilt from the
held release: 8,000 of the 8,269 wells and 84,376 of the 86,724 geology rows moved, each by at most 0.00005°, and
nothing else changed. Two more fixes came out of the rebuild:
- **Fails loudly.** A rebuild pointed at the wrong folder wrote 0 wells over `bracs.json`. The store was restored from
  the commit at once, and `build_bracs.py` now stops at a missing table instead of writing an empty store (test added).
- **Dated by the download.** `retrieved` is the downloaded zips' date, not the day of the rebuild.

The eight brackish rows read the same text from the rebuilt stores, and the brackish reader agrees at all eight.

**The earthquake store, rebuilt.** At the golden parcels the earthquake reader found two disagreements of one event
each:
- **Reeves.** Event tx2023mdzj lies 4.5 m inside the 25 km ring at ComCat's position, but the store rounded positions to
  four decimals (about 11 m), which put it 1.7 m outside. `build_seismicity.py` now keeps ComCat's position as published
  (test added).
- **Martin.** Event tx2026ungobm (2026-10-18) was added to ComCat at 21:12 UTC on 10-29, after the store's read at 00:32
  that morning.

The store was rebuilt by the refresh driver's by-hand path (`sh platform/refresh.sh earthquakes`), which also rewrote
the county coverage and freshness files: 42,568 events of 83,672 read, 0.8 MB, retrieved 2026-11-01. The earthquake
reader then agreed at all eight parcels. The rebuild moves the store's STALE date from 2026-12-29 to 2027-01-01.

**The golden rows, re-read.** After the change `goldenparcels.py --check` found 25 rows differing with their stores
unchanged and 22 stale (the brackish, earthquake and disposal-screen rows, whose stores were rebuilt). The rows carried
41 hand-checked facts that no longer read the same. Each was re-read at its source on the ellipsoid:
- **Reader runs.** All 18 readers ran against the new rows (the three that take their window from the row's text, on a
  copy of the golden file carrying the new rows).
- **Direct reads.** The moved figures no reader prints whole: a driller's report's distance, a UIC well's position on
  `givw-z9t4`, TWDB's report counts by kind and year around Reagan, and FracFocus's water-source counts.

38 of the 41 agree. Some of the moves:
- Reeves's orphan row counts 24 wells within 5 mi, where round 4 found it one short on the ground. The 24th lies 8,042 m
  out, inside the 8,047 m line.
- Yoakum's disposal row loses one W-14 well, 7.8 m outside 5 mi at RRC's position. With it go 1,955,889 bbl from the
  H-10 total, which falls to 3,889,260. TexNet's daily row loses the same well.
- Pecos's nearest supply report moves from 3.5 to 3.6 mi (3.553 mi).

Each fact's source now ends with a dated note of the re-read. `goldenparcels.py --write`, then `--check`: 136 rows as
checked, none stale, none different.

**Three differ by one at a ring's edge,** each because a store keeps positions to five decimals (about 1 m) where its
source gives eight:

| Row | The row | The source | Why |
|---|---|---|---|
| Pecos, oil and gas wellbores | the nearest 0.79 mi away | 0.80 | the nearest spot is 1,279.19 m away at the store's position and 1,279.61 m at RRC's, either side of 0.795 mi |
| Yoakum, disposal screen | the 2-mile ring holds 1,272 | 1,273 | API 42-501-00720 lies 0.06 m inside at RRC's position, 0.19 m outside at the store's |
| Martin, frac activity | 539 jobs within 5 mi | 538 | job 42-329-45427 lies 0.03 m inside at the store's position, 0.31 m outside at FracFocus's own |

They are written as the rows give them, with the difference in each fact's new `differs` note, and the readers'
README says when that's allowed. Five decimals is the precision the plan set for BRACS, and FracFocus's WGS84 points
are filed as NAD83, 1–1.5 m apart, so the rows are as right as their data. Keeping the sources' eight digits would
settle all three:
- **FracFocus:** a rounding removed in `build_fracfocus.py`, free at the next build from Ethan's download (step 68).
- **The wellbore store:** its positions are integers in units of 0.00001°, read in that unit by the layer, four
  builders and a QA script, so its scale and all six change together, and the store grows about 3 MB a copy.

Recommended, not done here: for Ethan, with the round-7 account.

## Round 7, step 63: the last two USGS statistics, computed (2026-11-01)

**Why.** WaterServices' statistics service was the repository's last WaterServices call: `build_flow_stats.py` and the
gauge conditions' percentiles read it. USGS retires it in the first quarter of 2027. The Water Data Statistics API that
replaces it computes over a site's whole approved record and publishes no statistics period, while the service's period
starts once a dam closed at a regulated river (round 6, step 52). So the statistics are now computed from USGS's daily
values by the service's own method, over its periods.

**The method** (`platform/bulk/build_usgs_doy_stats.py` → `data/water/usgs_doy_stats.json.gz`, 566 sites, 4.6 MB):
- *The values.* Every daily mean of discharge (00060, statistic 00003) at the sites in `usgs_statistics_periods.json`,
  from the Water Data OGC API's daily collection: 562 sites in 2,799 s, about 5 s a site, none failed. They are cached
  under `data/water/raw/usgs_daily/` (git-ignored, 54 MB).
- *Which values.* Approved values only, from the period's first water year, grouped by month and day (29 February is
  its own day), by water year.
- *One series per site:* the one with the most approved days in the period.
  - Counted over the whole record, a discontinued series can win. At 07342470 the 1979–1991 series has 4,382 approved
    days against the current one's 2,961, and the period starts in 2018.
  - Four sites hold more than one series in the period. At three, the rule picks the service's. At the GBRA Calhoun
    Canal near Long Mott (08188590), three velocity-meter series run side by side and the service used the left
    meter's. The builder names it: it reproduces all 1,824 of the service's figures there, against 359 for the series
    with the most approved days.
- *The statistics.*
  - Percentiles at the Weibull rank p(n+1), read between ranks, and published only where the rank falls inside the
    record (a 5th needs 19 years, a 10th 9, a 25th 3).
  - The mean, the minimum and maximum with their water years (a tie goes to the earliest), and the count of years.
- *USGS's rounding:* two decimals under 1 cfs, two significant figures under 100, three from 100 up. The binary value
  is rounded as computed; of the rules tried, that settles the most half-ties the service's way.
- *Three sites are left out*, each named in the store's meta: the new API holds no approved daily mean in their
  periods.
  - 08105872 (Brushy Creek at Cedar Park) holds daily means only from 2026-07-16, and 08061480 (Squabble Creek near
    Rockwall) from 2026-07-04. The service's statistics stood on 12 and 9 years.
  - 08097000 (Cow Bayou near Mooreville, 1958–1976) holds none.
  - The Statistics API holds no daily-mean statistics for them either, only 08105872's daily maximum and minimum.
  - None is a flow gauge or a spring in the current stores, so no line read them. A yearly rebuild picks them up if USGS
    fills them in.

**The periods.** Five gauges new to the flow set in round 6 (07344210, 08020450, 08061551, 08074000, 08106350) had no
period: `usgs_statistics_periods.json` was built from September's flow statistics, which lacked them.
- `build_usgs_statistics_periods.py --conditions` takes theirs from the last conditions build on the service's tables
  (2026-10-31): each table's first and last year and its series. It refuses a conditions store on computed tables.
- The 564 earlier periods are unchanged.
- Buffalo Bayou at Houston (08074000) runs from 1988 to 2023 on the service's tables. That end is where approval
  stands (to 2023-05-26), not a period end, so only the first year is used.
- At its next build by hand, `build_gauges.py` counts these five gauges' annual means from their periods.

**Against WaterServices' tables** (`platform/qa/usgs_doy_compare.py`, run before either store was rebuilt):
- *The 366-day tables* at all 545 gauges, as the service gave them on 2026-10-31, hold 1,285,474 figures (5th to 95th
  percentiles and the mean).
  - 1,249,645 (97.2%) are equal.
  - 35,775 lie one unit in the last place. Each is a half at the rounding place (35.5 published as 35 or as 36), which
    the service settles by digits it holds and does not publish.
  - 40 are on days that stand on one more approved year here, and 14 on two days that stand on one fewer.
  - None differs otherwise.
- *The years behind each day*:
  - The same at 199,423 of 199,467 site-days.
  - One more here at 42: a year approved since.
  - One fewer at 2: a day at the edge of a gap in the record, which the service counted and the daily collection does
    not hold (08088000 on 6 April, 08158860 on 27 July).
- *The first runs found two faults*, both fixed above. Before the series rule counted the period and the canal's series
  was named, 1,447 figures differed at 08188590 and three gauges had no table.
- *The summaries* in `flow_stats.json`, as the service gave them on 2026-09-16, at 561 sites. The first year of the
  span agrees at all 561, and the record low at all 561. Every other difference has one of five causes, each named in
  the comparison's output:
  - *309 record-low years: ties.* The record low, mostly no flow, was reached in more than one water year. The service
    picks one by digits it does not publish; the store takes the earliest.
  - *132 figures: the service itself moved* between its readings of 2026-09-16 and 2026-10-31. Its own October tables
    give the computed figure: 58 highest medians, 22 lowest, 8 dry-year medians, 22 and 21 counts of zero-median and
    zero-tenth days. Comfort's (08167000) last year, 2026 in September and 2025 in October, is the 132nd.
  - *15 last years one later:* a water year approved since.
  - *2 zero-day counts* (08087300, 08158600): on three days the tenth percentile is 0.01 here and 0.00 at the service,
    one unit in the last place.
  - *4 figures at two springs*, which have no table in the conditions reading: Hueco Springs (08168000) and Jacob's Well
    (08170990). The frozen spring-flow copy (2026-09-22) gives the service's figures exactly.
    - Hueco's 29 August median was 12.0 over 23 approved years then, and is 14.0 over 24 now.
    - Jacob's Well's 12 June median was 6.91 over 21 years then (6.9 at the service). It is 5.2 over 22 now, because
      2026's value of 1.3 cfs has been approved since.
  - Nothing is unexplained.

**The switch.**
- *`build_flow_stats.py --build`* reads the computed store (flow-stats-2): 566 sites, 551 streams and 15 springs.
  - Names and positions come from the gauge store and the spring-flow store. Six sites neither lists any longer (gauges
    discontinued since) keep the previous build's, counted in `positions_carried`.
  - Its statistics and site-service calls and its RDB parser are gone.
  - Austin's clause is unchanged but for one figure: 2,120 cfs around June 11, against the service's 2,130.
- *`build_gauge_conditions.py`* sets each gauge's latest day against the computed tables (`doy_tables`). Without the
  store the build fails, and the stores on disk are kept.
  - Gone: the statistics-service call, its RDB parser, the table reader, and the carry-forward for a service that does
    not answer.
  - Rebuilt from the 2026-10-31 daily pull (`--no-download`), so that only the tables changed.
  - 510 gauges classed, 51, 108, 308 and 43 by class, exactly as on the service's tables. No gauge's class, bounds or
    5th and 95th marks moved.
  - 78 latest-day percentile figures moved one unit in the last place, at 63 gauges.
  - The 30-day typical figure moved at 157 gauges, by a median 0.085% and at most 1.12%. The days below the 10th moved
    at one gauge.
- *The lines say what the figures are.*
  - The gauge line: "day-of-year discharge statistics computed from USGS's approved daily flows for the gauge".
  - The conditions clause: "the percentiles of USGS's approved daily means for 29 October over 40 years", cited as
    "(USGS daily values, read …; day-of-year statistics computed from its approved daily means)".
  - A day without a 10th percentile says that too few years stand behind it.
- *The frozen copy.* `platform/etl/frozen/flow_stats.json` freezes September's flow statistics, because the frozen
  conditions copy's series are theirs.

**Nothing in the repository calls WaterServices.** `waterservices.usgs.gov` appears only as history:
- `build_usgs_statistics_periods.py`'s check that a source was the service's;
- a test fixture's source address;
- the docstrings and pages that say what was read before.

**Left for Ethan.** The computed store also holds the 20th, 80th and 90th percentiles, which the service never published
for these sites. So the gauge conditions could now assign WaterWatch's top class, "much above normal" above the 90th,
and count the window's days above the 90th. Neither is switched on, so a class still means what it meant.

**Bookkeeping.**
- *freshness:* `usgs_doy_stats.json.gz`, rechecked yearly; `flow_stats.json`'s source.
- *gaps:* the new store; the conditions row's words.
- *data-rights:* two rows.
- *RUN.md, the QA README, water-coverage and water-evidence.*
- *Regenerated:* the freshness, gaps, county-coverage and site-fields pages. The gaps page carries the three gitignored
  overlays from the last full build, and its earthquake count catches up with step 62's rebuild (41,441 → 41,484).
- *County coverage:* the flow-statistics row holds 563 sites, in 179 counties as before. Rockwall loses its only one
  (Squabble Creek, above).
- *Golden rows:* none reads these stores; `goldenparcels.py --check` holds 136 rows as checked.
- *The check-in's by-hand list* says the conditions build reads the committed store.

## Round 7, step 64: the request queue as sent, and an Access reader for the QA (2026-11-01)

**The queue says what went.** The send logs record 33 district letters sent on 2026-10-31, but
`data/water/district_request_queue.json` counted none sent, and every letter under
`records_requests/water/districts/` said NOT SENT. `prepare_district_requests.py` now reads the two logs,
`oil_set_reply_log.csv` and `frac24_reply_log.csv`:
- **The rows.** A request or question whose letter a log records as sent carries:
  - the date it went and the date its reply is due;
  - any reply and quoted fee;
  - its copy as sent, under `records_requests/water/sent/2026-10-31/`.

  The rest stay `sent: false`.
- **The letters.** A sent letter's header says "SENT 2026-10-31", with its copy as sent and the reply's due date, where
  it said NOT SENT. The copy as sent stays the record. The file under `districts/` is still the draft, rebuilt from the
  stores.
- **The counts.** The meta counts what went: 21 of the 64 permit-register letters, all 32 frac-water questions (20
  inside a permit-register letter, 12 on their own) and Duval's rules question. Its `nothing_sent` note becomes
  `sending`: the builder sends nothing, and what went is what the logs record, each sent at Ethan's instruction.
- **The tests.** The suite holds the queue to the logs:
  - each row's sent date is its log's, and no other row is sent;
  - each sent letter's copy as sent exists, and its header says SENT;
  - an unsent letter still says NOT SENT.

Nothing was sent, accepted or changed in Gmail for this.

**An Access reader for the QA.** mdbtools 1.0 is installed (`apt-get install mdbtools`) for `platform/qa` only. The
builder keeps its own reader, access_parser.
- **The reader.** `platform/qa/brackish_zones_check.py` reads `tblWell_Location` (position and state) and
  `tblWell_Geology` (the salinity-zone picks) through `mdb-sql`.
  - It names the columns it asks for, so the owner, address, directions and remarks columns are never read.
  - Each read is held to the table's own row count (`mdb-count`): 94,493 location rows and 547,636 geology rows.
  - The database is unzipped to a temporary folder (721 MB) and deleted after. A run takes about 9 s.
- **The method.** It merges each well's picks by itself, measures on GRS80, and writes the row's zone figures as the row
  phrases them.
- **The result.** At the eight golden parcels it agrees with every zone figure. Four have wells with zones within 5 mi:
  Reeves 1, Pecos 2, McMullen 4 and Kendall 1. At the other four, the row rightly says nothing of zones.

So the brackish row's zones by depth are re-read at their source by a reader of their own. Until now they rested on the
golden file's notes.

## Round 7, step 65: the replies, from Gmail to the stores (2026-11-01)

The replies to the 34 requests are due 2026-11-17. The routine for them is ready before the first one comes:
- **The routine.** `records_requests/water/REPLIES.md` covers each step:
  - saving a reply: its records stay in Gmail, and in the git-ignored `records_requests/water/replies/` while worked
    on;
  - logging it;
  - what it needs back: an acceptance, an answer to a question, or nothing. Each goes in a draft for Ethan to send;
  - which store its records go into, and by which tool;
  - the follow-through: golden rows, `gaps.yaml`, step 55's section, the checks.

  A reply that comes as a Google Drive link goes to Ethan to download.
- **The logger.** `records_requests/water/log_reply.py` writes a reply's date, kind and any fee into its request's log,
  and each attachment's name, size and sha256 into `reply_attachments.csv`.
  - The kinds are records, partial, estimate, clarification, no records, or a request for an Attorney General ruling.
  - A second reply goes after the first, never over it.
  - It refuses an e-mail address in a note or a file name, so no personal address is stored, and a file outside the
    git-ignored folder.
  - Its self-test runs in the ETL suite, on copies of the logs.
- **The ingest routes**, each an existing tool:
  - rules and frac answers are read by hand into the district's `oilfield:` block. An answer that isn't rule text
    goes under the block's `responses`, apart from the rule values;
  - a permit register goes through `import_district_permit_register.py`, which keeps aggregates only;
  - TCEQ's list goes through `import_reclaimed_auth.py`.

  TCEQ's volume reports and Chapter 321 facilities get a store of their own when they come.
- **The check-in.** Its item 6 follows `REPLIES.md`. From 2026-11-18 it drafts a follow-up in each unanswered request's
  own thread, for Ethan to send. It still sends nothing.

## Round 7, step 66: Part B's second route, tested (2026-11-01)

**Route B works.** Ethan downloads the files in his browser, attaches them to a private draft release, and the cloud
session builds from them. Tested on 2026-11-01:
- `.github/workflows/partb-handoff.yml` (PR #7, workflow-only, merged into `main` under round 7's rule) is run by hand.
  Its first run (41325864134, 14 s, `mode=test`):
  - made the draft release `raw-downloads`. A draft is seen only by people with write access, and nothing on it
    enters git;
  - attached a 1 MiB file of random bytes;
  - downloaded the release's assets on the runner, with each one's size and sha256;
  - handed them on as a workflow artifact kept 7 days.
- The cloud session fetched the artifact through its GitHub tools, which give a short-lived signed link to GitHub's
  artifact storage (`*.blob.core.windows.net`, reachable here). The zip's sha256 matched GitHub's digest (`2323a437…`).
  The file's matched the hash taken when it was made, before the upload: `1abb710c…`.
- *Why not straight from the release.* GitHub's release-asset hosts answer from here. But a private draft's asset is
  reached only through GitHub's API with a token, which this session's GitHub tools don't offer. The workflow's own
  token does that part, on the runner.

**Limits.**
- An artifact counts against the account's Actions storage until it expires: 500 MB on GitHub's free plan for private
  repositories. A file larger than what is left won't hand on. Then either Ethan raises the limit, or the build runs on
  the runner and only the built store comes back.
- This session had 1.4 GB of disk free on 2026-11-01: enough for the FracFocus zip and RRC's files one at a time. The
  PDQ dump stays with route A, as the plan says.
- The test file stays on the draft (`roundtrip-test.bin`). A handoff run's `pattern` input leaves it out.

**Ethan's download list.** Download each in a browser, keeping its name, then attach it to the draft release "Raw
downloads (Part B)": the repository's Releases page, the draft's Edit button, then attach. RRC's links open its
GoAnywhere file pages. Their file names couldn't be read from here, since RRC's download server refuses this
environment, so the session records each file's name, size and sha256 when it is handed on.
1. FracFocus, monthly, first by 2026-11-29: https://www.fracfocus.org/data-download, `FracFocusCSV.zip`. Clicking the
   link accepts FracFocus's terms.
2. RRC Full Wellbore, the ASCII file: https://mft.rrc.texas.gov/link/b070ce28-5c58-4fe2-9eb7-8b70befb7af9 (manual
   `wba091`; weekly).
3. RRC Oil Well Status, the 26-month W-10 (EBCDIC):
   https://mft.rrc.texas.gov/link/af355cae-e78b-4337-aba8-7ce57073dba3 (`ola001k`; monthly).
4. RRC Gas Well Status, the 26-month G-10 (EBCDIC):
   https://mft.rrc.texas.gov/link/1363c373-fe71-4044-aa23-3c90cd162ff9 (`gsa018k`; monthly).
5. RRC Drilling Permit Master and Trailer, the end-of-month file with latitudes and longitudes (ASCII):
   https://mft.rrc.texas.gov/link/f5dfea9c-bb39-4a5e-a44e-fb522e088cba (`oga049m`). Also the horizontal permits:
   https://mft.rrc.texas.gov/link/c725637f-6748-47b9-ad74-e0396879d88b.
6. RRC Oil/ICE inspections (TXT, weekly): https://mft.rrc.texas.gov/link/c7c28dc9-b218-4f0a-8278-bf15d009def1.
   *2026-11-08:* not needed. The cloud session downloads `VIOLATIONS.txt` itself (`build_violations.py --fetch`,
   "Inspection violations at wells", below).
7. RRC inactive wells: the EWA Inactive Well Query, https://webapps2.rrc.texas.gov/EWA/inactiveWellAllQueryAction.do.
   Run it statewide and save the results in the download format the form offers. If it offers none, say so, and the
   session plans another way. *2026-11-08:* not needed. The form will not run statewide or by county, since every search
   needs an operator number (above, "5. Inactive wells").

For step 69 (added 2026-11-01, after step 63):
8. TexNet's earthquake catalog for one month, to compare with ComCat: https://catalog.texnet.beg.utexas.edu/. Choose
   October 2026 and every magnitude, and export the results as CSV.
9. TexNet's High Resolution Catalog: https://hirescatalog.texnet.beg.utexas.edu/, its catalog download.
10. An OpenStreetMap extract of Texas, for the haul distance to commercial disposal:
    https://download.geofabrik.de/north-america/us/texas-latest.osm.pbf. It is likely larger than the 500 MB of
    artifact storage the free plan leaves, so its build would run on the runner (step 66's limits).
11. New Mexico's side of the Delaware Basin: the Oil Conservation Division's statewide well data (API number,
    location, type and status), from its data pages on emnrd.nm.gov.
12. The county parcel files for the county audit: all 253 `cad_local/*.json` files. This session holds 24. A file
    over 2 GiB can't go on a release; it waits for route A.

None of items 8 to 11 answers from here. On 2026-11-01, TexNet's two hosts gave no response, and Geofabrik's and
Overpass's tunnels closed within 3 s; none was tried again. Round 3 had found the same on 2026-10-30, with TexNet's
catalog host failing certificate checks then. The OCD's image server refused with a 403 on 2026-10-30, not retried.

Then the session runs `part B handoff` with `mode=handoff` and builds (steps 67 and 68). Under route A, the same files
go into `data/water/raw/` on Ethan's computer instead.

## Round 8, step 72: TexNet's window, complete months (2026-11-02)

**Why.** The job ran on the 3rd, before operators had reported the month just past. So each nearby well read 334 days,
and the window's statewide total read about a twelfth low (the check-in of 2026-11-01, "Weekly refresh merges" below).

**The months, from TexNet's own data.** Table 1 of TexNet's map service, read 2026-11-02: the wells with any daily row
in each month, and the share of the month before's wells that reported again.

| Month | Wells reporting | Of the month before's wells |
|---|---:|---:|
| 2025-06 | 772 |  |
| 2025-07 | 740 | 93.8% |
| 2025-08 | 737 | 97.4% |
| 2025-09 | 726 | 97.4% |
| 2025-10 | 746 | 99.6% |
| 2025-11 | 742 | 97.6% |
| 2025-12 | 746 | 99.2% |
| 2026-01 | 762 | 98.1% |
| 2026-02 | 756 | 98.2% |
| 2026-03 | 766 | 98.9% |
| 2026-04 | 768 | 98.0% |
| 2026-05 | 770 | 99.2% |
| 2026-06 | 749 | 96.4% |
| 2026-07 | 753 | 98.7% |
| 2026-08 | 719 | 94.0% |
| 2026-09 | 678 | 91.8% |
| 2026-10 | 18 | 2.7% |

By volume, July to September look nearly in (5.03, 5.07 and 4.90 million bbl a day statewide, against 4.75 to 5.19 in
the six months before), and October does not (0.29 million). The wells August and September lack inject little.

**The rule** (`build_texnet_injection.py`, `last_complete()`):
- A month is complete when at least 95% of the wells that reported in the month before it have reported in it, counted
  on TexNet's server.
- The window is the twelve months ending with the last complete month, read back at most six months. With none
  complete, the build stops and the store on disk is kept.
- The store records the rule, the share, the last complete month and every month read (`window_rule`), and says that
  "complete" is the rule's word, not TexNet's (`not_final`, below).
- Read 2026-11-02: October 2.7%, September 91.8%, August 94.0%, July 98.7%. So the window is August 2025 to July 2026:
  1,097 wells, 841 reporting, 741 with a volume, 1,729,395,545 bbl (the old window read 1,639 million).

**What the rule is worth, measured on TexNet's own row dates.** TexNet dates each row it adds (`DateRowAdded`). Read
back that way, the rule was applied as of 28 past build days, the 3rd and the 20th of each month from September 2025 to
October 2026. Only the first 18, to 2026-05-20, have had five months since, so the figures below are theirs:
- The rule ended the window two to five months before the build.
- The month it ended on then held a median 95.1% of the wells it holds now, among the wells TexNet already held then.
  The lowest was 85.9%. Seven builds, from 2026-02-20 to 2026-05-20, ended on December 2025 or February 2026 below 90%.
- The window's volume as built was 93.2 to 95.7% of what TexNet holds for it now (median 94.4%).
- *Why.* Two things keep adding to a month for six months and more. Of the 45 wells whose June 2025 rows came after
  2026-01-01 (1,295 rows, 5.6% of the month's), none was a correction (no `OriginalInjId`):
  - 28 had no row in TexNet before 2026, and their rows reach back to 1 January 2023, 2024 or 2025: wells that joined
    TexNet late and loaded their back months. No rule at build time can see them.
  - 17 were wells TexNet already held, reporting months late. Some operators send several months at once, and the
    same wells missing from two months running is what a month-to-month rule cannot see.
- *The alternatives, on the same data:*
  - A 96% share left the lowest unchanged. At 97%, 7 of the 18 builds found no month to end on.
  - A fixed lag of three or four months did worse at the lowest: 81% and 84%, against the rule's 87% counted the same
    way (from the rows of July 2024 on). Five or six months raised it to about 91%, by holding the window that far
    behind.
  - Counting, of the wells active in the six months before a month, those that have reported it or a later one does
    not separate a late well from a stopped one. Settled months reach only 89 to 93% that way, because 7 to 11% of wells
    stop reporting for good.
  - Grouping wells by operator would separate them, but no operator is read.
- *So the rule stands, and says what it is.* The store's `not_final` says a window's totals grow after it is built. The
  line's source clause now reads "the twelve months to the last that holds 95% of the month before's wells, though
  later reports can still add to them".

**The schedule.** The monthly TexNet run moved from the 3rd to the 20th, by PR #28 into `main`.
- The pull request was workflow-only: the cron, `41 12 3 * *` → `41 12 20 * *`, and its `case` line. There are still
  18 schedules, none repeated.
- It was squash-merged as `b056e8e9`, and `main`'s copy is byte for byte the one prepared (blob `74bea657`).
- On the 20th the rule still decides; the later day gives operators three more weeks.
- No TexNet run comes on 2026-11-03, so there was nothing to hold back (step 72.6). The next is 2026-11-20.

**The row** names its months ("for August 2025 to July 2026"), and a well that reported every day reads 365 days.
- A well that starts or stops inside the window says so: "reported 120 days from 2026-01-01 to 2026-04-30". Of the 841
  reporting wells, 97 begin inside the window and 101 stop before its end.
- The QA reader (`daily_injection_check.py`) phrases the same way. It also gained the volume's "on N of M days above
  it", which it had only for the pressure.

**Golden rows.**
- The window moved 16 daily-injection facts. Each was re-read at source and rewritten with a dated note.
- The six lines were then re-rendered for the source clause's new words, with no figure moved.
- The reader agreed at all eight parcels both times. `goldenparcels.py --check`: 136 rows as checked by hand, none
  stale.

**Tests** (`test_etl.py`):
- With October at 1 of 92 wells and September at 92 of 100, the window ends with August.
- With no complete month in six, the build stops and keeps the store.
- The store carries its rule.

**Bookkeeping.** Coverage and freshness rebuilt: 92 FRESH. The freshness entry is unchanged, still monthly.

## Round 8, step 76: the tests workflow, on pull requests into main only (2026-11-02)

**Why.** Each refresh pull request is opened by the workflow's own token, into the working branch. Each one queued a
`tests` run that GitHub held for an approval nobody gave (`action_required`).
- The run never started.
- Once the pull request merged, GitHub showed it as a failure.
- On 2026-11-01 there were 20 such runs, 3182 to 3208, and none started. The 15 whose pull requests merged at 21:18
  UTC read "failure". The five on the three still open (#8, #20, #26) read `action_required`.

**The change.** `tests.yml`'s `pull_request` trigger takes `branches: [main]`.
- PR #2's runs, from the working branch into `main`, go on as before.
- The push trigger (main only) and the daily schedule are unchanged.
- A refresh pull request's stores are checked when its batch merges: by `checks.sh` before the push, and by PR #2's own
  run on that push.

**Confirmed** 2026-11-02:
- PR #31 (refresh/gwdb), opened by the dispatched gwdb run at 04:25 UTC, started no `tests` run.
- The last refresh pull request to queue one was #20 (refresh/tceq): run 3208, at 21:25 UTC on 2026-11-01.
- PR #2's runs go on: 3210 to 3213, one for each push since, all green.

## Round 8, step 73: the sources' full precision (2026-11-02)

**Why.** Three golden rows read one off their sources at a ring's edge, all from positions rounded to five decimals
(about 1 m):
- Pecos's nearest bottom spot read 0.79 mi, against RRC's 0.80. It lay 0.42 m across the rounding line.
- Yoakum's 2-mile ring held 1,272, against RRC's 1,273. One bottom spot lay 0.06 m inside the ring.
- Stanton's 5-mile ring held 539 frac jobs, against FracFocus's own 538. One job lay 0.03 m inside at five decimals
  and 0.31 m outside at its own point.

**The wellbore store** (`build_rrc_wellbores.py` → `rrc_wellbores.json.gz`, version 2):
- Each bottom spot is kept as RRC publishes it, read from the decimal string itself with no binary rounding between.
  It is stored in degrees × 10⁸ (`position_scale` in the meta); a ninth decimal, which none had, would round half to
  even.
- RRC publishes eight decimals for 1,239,692 of the 1,380,544 latitudes (89.8%), seven for 123,778, and fewer for the
  rest. The store counts them (`decimals_published`).
- Rebuilt 2026-11-02 from the same table versions as the runner's build of 11-01: no record changed. 1,017,434 API
  wells keep the same five-decimal position, and 113 move by a rounding unit. The store grew from 13.0 MB to 17.7 MB.
- Its readers take the scale from the meta, and 10⁵ where a store predates it:
  - `wellbores.py`, now in float64 (float32 would round a Texas longitude to about 0.7 m again);
  - the casing, API-location, protection-depth and orphan builders;
  - the QA tools `orphan_datum_check.py`, `fracfocus_check.py` and `orphan_cross.py`.
  The other position stores keep their own 10⁵ unit, and their readers take it the same way.

**FracFocus** (`build_fracfocus.py` → `fracfocus_tx.json.gz`, version 5):
- Each job's own point is kept to eight decimals (a NAD27 point after its move), rebuilt from the same download (sha256
  `ce944d6e…`, downloaded 2026-10-29).
- All 122,084 jobs are as before but for their positions. No position moved more than half a unit at the fifth decimal,
  and 18 jobs' distance outside their county moved with the finer point.
- A job placed by API number keeps its RRC store's precision: five decimals in the casing and API-location stores. The
  store says so (`precision_rule`).

**The golden rows.** Ten moved:
- Pecos's nearest spot now reads 0.80 mi, Yoakum's 2-mile ring 1,273, and Stanton's 5-mile ring 538. Each agrees with
  its source, and each fact is rewritten with a dated note, its recorded difference gone.
- The wellbore rows at the eight parcels changed their read date only.

Every stale row was re-read at source:
- `wellbores_check.py`: 8 of 8 agree.
- `swd_screen_check.py`: 8 of 8 agree.
- `fracfocus_check.py`: every count and figure agrees at the seven parcels with jobs, and Kendall has none.
- `orphan_golden_check.py`: Yoakum's and Reagan's rows agree.

`goldenparcels.py --check`: 136 rows as checked by hand, none stale. No golden fact now carries a recorded difference.

**Tests:**
- The builder keeps RRC's digits exactly.
- With eight decimals, a spot 5 cm inside a ring counts and one 5 cm outside does not.
- The casing, location and protection-depth builders read the store's scale.
- FracFocus's NAD27 point keeps eight decimals.

## Round 8, step 74: the gauge conditions' top class (2026-11-02)

**What WaterServices publishes.** Round 7 read WaterServices' daily 90th percentile as blank at every site. That is a
quirk of the request:
- Asked for `p90` by name, as the old conditions build asked for each percentile, the service returns the column
  blank.
- Asked for every statistic (`statTypeCd=all`), it fills it. Checked 2026-11-02 at six gauges both ways.

**The comparison** (`platform/qa/usgs_p90_compare.py`, new). WaterServices' full daily statistics at the conditions'
545 gauges, read 2026-11-02, ten sites a request. They are cached under `data/water/raw/waterservices_stats/`
(git-ignored). Each site is paired with the series the computed store reproduces; eight have more than one.
- *The 90th:* 179,289 figures equal and 5,067 one unit apart in the last place (a half at the rounding place). 18 stand
  on one more approved year here, and 2 on one fewer. None is further apart.
- *The 20th and 80th* match as closely: 777 and 938 at the last place, and nothing else beyond a year's difference.
- *The six percentiles and the mean round 7 compared* match as they did then.
- *By site:* the 90th matches at 543 of the 545. At 08088000 (6 April: 531 here, 530 at WaterServices) and 08158860
  (27 July: 1.5 against 1.3), one day stands on one fewer year here. These are the same two gap-edge days round 7
  found for every percentile.

**The switch** (`build_gauge_conditions.py`):
- WaterWatch's five classes: above normal from the 75th to the 90th, and much above normal beyond. A day with no 90th
  (fewer than 9 years behind it) above the 75th is "above normal" and says so.
- The 90th is the computed one at 543 gauges.
- At the two others it is WaterServices' own, as read: `data/water/usgs_waterservices_p90.json`, written by the
  comparison's `--keep`, 15.5 KB. Each site says so (`p90_from`), and the line credits WaterServices with the date.
  Nothing on the refresh schedule calls WaterServices; the comparison is run by hand while the service answers.
- The window counts its days above the 90th as well as below the 10th.
- Rebuilt 2026-11-02 from a fresh daily pull. 510 gauges are classed: 40 much below normal, 93 below, 318 normal, 40
  above and 19 much above. The four classes before would have put 59 in "above normal". Three latest days have no 90th,
  and six are above the 95th. The window holds 792 days above the 90th and 1,147 below the 10th, of 14,237 compared.

**The labels.**
- The conditions clause cites "day-of-year statistics computed from its approved daily means over USGS's statistics
  period", adding "the 90th percentile as WaterServices published it, read 2026-11-02" at the two gauges.
- The flow-statistics clause says its span is USGS's statistics period.
- The store's meta says the same.

**Tests:**
- WaterWatch's top split, and a day without a 90th.
- The kept table at a listed site against the computed one elsewhere.
- The clause's words for each case.

**Bookkeeping.**
- The new store has its freshness (one-off), gaps, data-rights and site-fields entries.
- RUN.md, the QA README and the coverage page are updated.
- The frozen conditions copy that the ETL suite pins is unchanged.

**Done.** The gauge conditions need WaterServices at two gauges only, recorded with the date read.

## Round 8, step 75: runner parity, and the GWDB tables on the runner (2026-11-02)

**Why.** Four of the five faults in the first scheduled runs came from inputs GitHub's runner lacks (the check-in of
2026-11-01):
- git-ignored files: the GWDB parquet and the SDR occupied-cell index;
- a system tool: `pdftotext`;
- Python packages: `requests` and `access-parser`, added to `requirements.txt` after their jobs failed.

A builder that looks for a file, does not find it and carries on writes a store that reads as complete. Nothing
checked every builder for this.

**The audit** (`platform/refresh_audit/sitecustomize.py`, new). `refresh.sh` puts its folder first on `PYTHONPATH`
around the builders and the derived step. Every Python they start then logs, one JSON line each:
- each file opened under the repository, with whether it was there;
- each path looked for and not found (`os.stat` and `os.lstat` are wrapped, since no audit event fires for a stat);
- each directory listed that is not there;
- each file written, renamed into place or removed;
- each program started, with whether it is on `PATH`;
- each module the repository's own code imports that Python lacks (a finder placed last on `sys.meta_path`);
- pyarrow's parquet reads and writes, which open files in C++, where no audit event fires.

It does nothing without `REFRESH_AUDIT_LOG`, never raises, and runs the `sitecustomize` it shadows (the clock shim of
`as_of.sh` among them).

**The inputs record** (`platform/bulk/refresh_inputs.py`, new) → `data/water/inputs/SOURCE.json`, per builder:
- the files it read, classed: tracked (the checkout's own), made in the run (a download, or a store an earlier
  builder wrote; a file the shell's `curl` wrote counts when it changed after the run began), untracked (present and
  never written: on a runner, only a restored cache), and missing;
- each program, and each module lacked;
- what it wrote, and each store with the builders that wrote it.

A missing input not declared optional fails the run. `refresh.sh` then puts the source's stores and the derived files
back as the checkout held them, and stops before any commit or pull request. The optional ones are declared in the
file, each with what its builder does without it. The record goes into the refresh pull request with the stores it
describes. The freshness page walks past `data/water/inputs/`, which holds records, not stores.

**System tools.** Each source names the programs the runner lacks (`TOOLS="program:package"`), and `refresh.sh`
installs them there first. Only `tceq`'s `pdftotext` (poppler-utils) is needed. GitHub's published Ubuntu 24.04 image
list (image 20261026.354.1) has no poppler-utils, mdbtools or strace.

**Python packages.** `pyarrow` was missing from `requirements.txt`. On the runner:
- the recorder wells wrote "not read: No module named 'pyarrow'" in place of their GWDB count (the store merged on
  2026-11-01 still holds that string);
- BRACS would have dropped every GWDB mark had the parquet been there, since it caught the import error;
- `build_gwdb.py` could not run at all.

It is pinned at 25.0.1.

**The test** (`platform/qa/runner_parity.py`, new). Each source runs the way the runner runs it:
- in a fresh worktree, sparse in cone mode to the workflow's folders, so no git-ignored file is in it. Cone mode, as
  actions/checkout uses, also holds the root's files: the first try used plain patterns, and the golden check failed
  on `import landtax`, which the runner has;
- on a virtualenv of `requirements.txt` alone;
- with `GITHUB_ACTIONS` unset, so `refresh.sh` stops before any commit.

It reads back the inputs record, checks each program against the runner image, and traces every process with strace
for files looked for that the record does not name.

**Results.** The first run over all 19 sources started at 03:13 UTC on 2026-11-02, on the commit before this one,
two sources at a time, with strace. At this commit seven had finished:
- *Passed:* plan reviews (6.9 min), TWDB (10.5), BRACS (4.0), the State Water Plan (1.1), conditions (1.2) and PWS
  (0.9), each built without a git-ignored file. BRACS carried its GWDB marks, as the parquet was absent.
- *Missing everywhere:* each run found only the GWDB parquet missing, at the county coverage, which carries its two
  rows, and the two declared stores that exist nowhere yet, at the freshness page, which marks them MISSING.
- *The trace:* it found one kind of lookup the audit had missed, glob's `lstat` of a fetcher's manifest. The hook now
  wraps `lstat` too, and the manifests are declared optional.
- *SDR failed:* its 23.5 minutes of builders reproduced the committed stores byte for byte, and then the inputs check
  failed the run. Its fetchers write under `data/sdr/raw`, so no `data/water/raw` exists in its run, and the
  freshness page's scan of that folder for manifests counted as a missing input. The folder is now declared optional,
  with what the page does without it: it carries each store's recorded failures from `freshness.json`. A job whose
  fetchers write nowhere under `data/water/raw` would have failed the same way on the runner, so this went in before
  the push.

- *RRC passed* (12.6 min): its nine builders read 13 tracked files and 54 they downloaded themselves, and no
  git-ignored input. *TCEQ's quality stores passed.*
- *Rulebooks failed* the same way as SDR, before that fix.
- *Levels failed upstream:* Water Data for Texas answered 503 for one reservoir series (Graham). The reservoir builder
  stops and keeps its store, as built to, so the run ended before the inputs check. It is re-run below.
- *Climate failed on a real gap, the kind this step is for.* The ten climate divisions' names come from
  `data/water/raw/nclimdiv/texas_divisions.json`: the Texas rows of NCEI's climate-division shapefile table. That file
  is git-ignored, and no builder fetched it. Without it the builder carried on and named no division.
  - The build of 2026-09-22 named all ten.
  - The runner's refresh of 2026-11-01 (383bffaf, merged in the first batch) named none, and the committed store still
    names none.
  - `build_nclimdiv_county.py` now fetches the table where the file is absent: NCEI's 35.5 MB zip, under the network
    rule, keeping the ten Texas rows and no geometry. The names come back as they were, from HIGH PLAINS to LOWER
    VALLEY.

**The first gwdb run on the runner** (run 25, dispatched 03:57 UTC after the workflow merged into `main` as #29):
- It built the four tables in 70 s: 143,291 wells, 2,395,671 levels, 2,911,371 quality results and 7,863 well tests.
- It rebuilt the coverage's GWDB rows: 143,291 wells, and 58,655 with chemistry, in all 254 counties.
- Then the inputs check failed it, on "module: pandas" at `build_gwdb.py`. That was the hook's error, not the builder's:
  - pyarrow's compiled code imports pandas lazily, and leaves no Python frame of its own;
  - so the finder pinned the import on the builder line that called pyarrow;
  - no builder imports pandas.
- The finder now counts a missing module only where its line imports it. The test holds both cases, and a builder
  that writes parquet through pyarrow.
- The run failed before saving the cache. Its failure step opened issue #30, which stays open until a gwdb run passes.

**The cache, read by the other jobs** (dispatched 04:26 UTC on 21da81ff):
- *BRACS (run 27) passed.* It restored `gwdb-tables-41388071688-1`, and its marks were rebuilt rather than carried:
  "the GWDB wells table built from TWDB's download of Sat, 31 Oct 2026 02:02:49 GMT (retrieved 2026-11-02T04:23Z)".
  That gives 1,435 sample wells also in the GWDB, the full build's count, against the 1,428 the runner had carried.
- *Its inputs record* (`data/water/inputs/bracs.json`, in PR #26 with the stores):
  - BRACS and the coverage each read the restored wells table as untracked, with its sha256;
  - nothing required is missing;
  - the freshness page lacks only the declared optional files.
- *The golden check* lists the eight brackish-band rows to re-read when #26 merges, since the store changed.
- *The record found one more gap.* `bgpz.json` was one of the job's stores, and no builder wrote it: `build_bgpz.py`
  read two named TWDB releases from the git-ignored raw folder and fetched nothing. So the job had never refreshed the
  production zones.
  - `build_bgpz.py --fetch` now downloads both releases from TWDB's `doc/` folder under the network rule. It dates the
    store by that read, and records any release the page links that it does not read.
  - The job runs it. Rebuilt so here, the 35 zones are identical and only `retrieved` moves.

- *Levels (run 28) passed.* The recorder wells count 408 of their wells in the GWDB, from the same cached table and
  naming it, where the store merged on 2026-11-01 reads "not read: No module named 'pyarrow'".
- *Climate (run 29) passed, on the names fix.* The runner's store names all ten divisions again (`divisions_named` 10),
  its builder having fetched NCEI's table. Its record lists every GHCN station file it read. Those are some 2,800
  downloads in 14,476 lines, so a folder of more than 25 files is now one entry: the folder, its count and a digest
  over its files.
- PRs #26 (bracs), #31 (gwdb), #32 (climate) and #33 (levels) wait for the weekly merge task, with #8 and #20. None
  started a `tests` run.

**The test's result: every source passes.** The first pass ran on the commit before 506dee49, starting at 03:13 UTC.
The eight sources it failed were run again on 21da81ff, from 04:23, after the fixes above. Each source ran in a fresh
cone-mode worktree, on a virtualenv of `requirements.txt` alone, with strace. The minutes are this machine's, with
strace.

| Source | Result | Minutes | Files read: tracked / made in the run | Git-ignored inputs looked for | Programs |
|---|---|---:|---:|---|---|
| earthquakes | pass (2nd) | 1.5 | 1 / 0 | none | none |
| texnet | pass (2nd) | 4.0 | 3 / 0 | none | none |
| rrc | pass | 12.6 | 13 / 54 | none | none |
| tceq | pass | 12.1 | 1 / 92 | none | `pdftotext`, installed on the runner |
| twdb | pass | 10.5 | 3 / 72 | none | none |
| bracs | pass | 4.0 | 1 / 15 | the GWDB wells table (optional) | none |
| sra | pass | 1.0 | 2 / 3 | none | none |
| rulebooks | pass (2nd) | 1.3 | 4 / 0 | none | none |
| sdr | pass (2nd) | 24.0 | 256 / 2 | none | none |
| epa | pass (2nd) | 0.9 | 2 / 0 | none | none |
| tceq-quality | pass | 1.0 | 0 / 8 | none | none |
| swp | pass | 1.1 | 0 / 1 | none | none |
| conditions | pass | 1.2 | 4 / 7 | none | none |
| pws | pass | 0.9 | 0 / 0 | none | none |
| plan-reviews | pass | 6.9 | 3 / 120 | none | none |
| levels | pass (2nd) | 28.1 | 5 / 536 | the GWDB wells table (optional) | none |
| climate | pass (2nd) | 11.7 | 2 / 2,825 | none (the division names fetched) | none |
| npdes | pass | 1.2 | 0 / 1 | none | none |
| gwdb | pass (2nd) | 2.6 | 0 / 1 | none | none |

How to read the table:
- The source's own builders only. The derived step read some 86 stores (coverage) and 142 (freshness) in each run.
- *Held here, not on the runner:* only the GWDB tables, which the runner restores from the cache (declared optional,
  and read from the cache by BRACS, levels and the coverage since #29), and the raw folder itself (declared optional).
- *What the trace saw beyond the record:*
  - fetchers' manifests looked for by glob in the first pass, before the hook wrapped `lstat`; none in the second;
  - TCEQ's package PDFs, each downloaded, read and deleted once its text and digest were kept. The harness now counts a
    file the run removed as the run's own.

**Done.** Every builder passes the test, and no store is built from an input the runner lacks:
- *The GWDB tables* reach the runner through the cache.
- *The climate divisions' names and the production-zone releases* are fetched.
- *`pdftotext`* is installed.
- *The two declared stores no checkout holds* are marked MISSING on the freshness page, as everywhere.

Each refresh records its inputs, and fails, keeping its stores, when a required one is missing.

**GWDB on the runner** (`refresh.sh`'s `gwdb` source; the workflow's part, `.github/workflows/oilfield-refresh.yml`, in the
workflow-only #29, merged into `main` as a966dfdf):
- a `gwdb` job, weekly on Sundays at 09:37 UTC, runs `build_gwdb.py`: TWDB's 83 MB download into the four parquet
  tables, then the county coverage, whose two GWDB rows it rebuilds;
- it saves the tables to the workflow's cache, under a key of its own each run;
- every other job restores the newest copy before it builds, so the coverage rows, BRACS's marks and the recorder
  wells' count are rebuilt rather than carried.

Caches belong to `main`, where schedules and dispatches both run. One unused for seven days is evicted, and the daily
earthquakes job reads it.

**Each store names the GWDB it read.**
- Each table records the download it came from in its parquet metadata (`gwdb_built_from`: retrieved, Last-Modified,
  sha256, version).
- The coverage's two GWDB notes, BRACS's `gwdb_marks` and the recorder wells' `gwdb_read` name the table by that
  download.
- Without the table, or when it cannot be read, each carries from the store as built and says so, naming the table that
  build read:
  - BRACS used to drop every mark when pyarrow was missing;
  - the recorder wells wrote "not read: ...";
  - the coverage carried already.

**Tests.**
- The ETL suite: the hook and the record on a fixture builder that catches every lack. The tracked file it read, the
  store it made, the optional index and GWDB table, and the required module and program are each recorded. A required
  input exits 2. No log is written without the variable.
- The GWDB stamp's round trip, and the three readers' carries.
- The freshness walk skips the records.
- The driver commits the record.
- The harness reads `refresh.sh`'s stores and tools.
- Every committed inputs record names no required input missing.
- `driver_cases.sh` gains case 10: a builder that lacks an input and carries on fails the run before anything is pushed,
  its store is kept as the checkout held it, and the record names the input. Its seed carries the real hook and check.
  The driver cases now run in `checks.sh`.

**Bookkeeping.**
- The freshness declaration of the GWDB says it is re-pulled weekly on the runner.
- `reclaimed_auth.json`'s said TCEQ's request had not been sent. It was sent on 2026-10-31, due 2026-11-17.
- RUN.md and the QA README are updated.

## Round 9, step 78: Monday's merge, done here (2026-11-02)

The weekly task ("Weekly oilfield refresh merge") fired at 18:30 UTC. Its session ended 26 seconds later with no
repository attached, and it pushed nothing: the working branch was still at e05e31e3 and the six refresh pull requests
were open. Its only earlier run, on 2026-10-31, also ended within 20 seconds; the task's stored configuration names no
repository, so each run had to attach one itself. Step 78.5's fallback applied, and this session merged the batch the
same evening by the weekly task's procedure (the entry under "Weekly refresh merges", at the end of this file).
- **78.1, the merge:** four of the six merged (#26 bracs, #31 gwdb, #32 climate, #33 levels), and the derived files
  were rebuilt after the last merge. Two were held back: #20 tceq, whose store lacked a note the checks require, and #8
  earthquakes, one of whose rows ComCat had moved past after the run's read.
- **78.2, the climate store:** it names all ten climate divisions (`divisions_named` 10, none unnamed), the first
  refresh to carry the fix.
- **78.3, #26's eight brackish rows:** re-read at source on step 80's eight-decimal rebuild; both readers agree 8 of 8.
- **78.4, the TCEQ run:** confirmed 2026-11-03. The scheduled run (14:53 UTC) had not started by 17:52, GitHub running
  the day's schedules hours late, so the check-in dispatched tceq on `main` (run 35, 17:52 to 18:00 UTC). On the runner,
  with `pdftotext`, it read all 92 application packages, found the same seven applications and wrote the package note
  itself; its store differs from `main`'s in its read date and the page's sha256 alone. #20 merged with Tuesday's batch.
- **78.5, from now on:** the daily check-in does Monday's merge every Tuesday, and the weekly task is retired: disabled,
  not deleted, so its record stays. Nothing needs recreating.

## Round 9, step 79: PR #2 merged into main (2026-11-02)

**The guard (79.1).** After the merge `main` has three workflows, and none deploys or publishes:
- `tests.yml` runs the smoke job on a pull request into `main` and the full suites on a push to `main`, nightly at
  09:23 UTC and by dispatch;
- `oilfield-refresh.yml` runs on its schedules and by dispatch; it pushes `refresh/*` branches and opens pull requests;
- `partb-handoff.yml` runs by dispatch only, on a private draft release.

No workflow builds Pages or deploys to an environment.

**The conditions (79.2).** On the head, `ad7da7b8`:
- `checks.sh` passed, with the tceq source's runner-parity run;
- CI's smoke job was green (run 41510999512, 19:33 to 19:37 UTC);
- no refresh pull request was mid-merge: the weekly batch was pushed at 19:33, and #8 and #20 were held back.

**The merge (79.3).** PR #2 merged with a merge commit at 19:38 UTC as `a9a2e1d5`: 2,219 commits, so every commit this
record cites by hash is on `main`.

**Then (79.4):**
- *Refresh pull requests go into `main`:* the refresh workflow's `WORKING_BRANCH` is `main` (the pull request
  that carries this record). #8 and #20, held back on 11-02, were retargeted to `main`, so their next runs update them
  rather than open a second pull request for the same branch.
- *They queue no `tests` runs:* `tests.yml`, on `main` now, skips a pull request whose changes are only `data/`,
  `docs/` and Markdown, which is all a refresh pull request changes (its stores, its inputs record, the freshness and
  coverage pages). A pull request the workflow opens with its own token starts no workflow anyway. Merging one into
  `main` is a push, which runs the full suites.
- *The instructions:* the daily check-in's prompt now names `main`. The weekly task is retired (step 78): the check-in
  merges each Tuesday.
- *Carrying on:* the session's branch was moved up to `main`'s head and carries on from there, with pull requests into
  `main`.

**The suites on main (79.5).** The merge's own push ran the full suites on `main` (run 41511887828):
- Every suite passed. The Pyright step failed on one type error: the oilfield lens passed a site payload's APN, which
  can be missing, to `index_row`, whose `apn` is a `str` (`platform/portal/app.py`, from the lens's first commit,
  dc2ab711). The suites had never run on the branch's code, since they run on `main` only.
- The lens now skips a missing APN, which found no row before either. Pyright 1.1.408 over the step's files gives
  0 errors; the five warnings are the optional PDF packages, as on the runner.
- *Confirmed 2026-11-03:* the push that merged the fix (#34) ran the full suites (run 3222, id 41518041527, 20:18 to
  20:34 UTC on 11-02), and every suite and Pyright passed. The first nightly run (run 3223, id 41681560904), due at
  09:23 UTC, started at 17:10, 7 h 47 min late, and passed every suite and Pyright (17:10 to 17:38). Step 79 is done.
- *2026-11-04:* the nightly run (run 3227, id 41876890046) started at 17:21, 7 h 58 min late, and passed every suite
  and Pyright (17:21 to 17:47), on `3faf9a34`.
- *2026-11-05:* the push that merged #38 ran the full suites (run 3229, 18:48 to 19:04 UTC on 11-04) and passed every
  suite and Pyright. The nightly run (run 3230, id 42075041067) started at 17:29, 8 h 6 min late, and passed every
  suite and Pyright (17:29 to 17:44), on `938aad36`.
- *A push before its checks passed (2026-11-05):* the session branch's push of `fb675c13` (the flood stores, the
  check-in's records and the map suite's two fixes) went out while that `checks.sh` run had failed. The ETL suite
  found `water-freshness.md` older than the stores, because the check-in regenerated the request queue after the page
  was written. The push was chained to the run without reading its exit status. Coverage, gaps and freshness were
  rebuilt in that order (`ac524776`, a second pass changing nothing), and `checks.sh` passed in full before the next
  push. Nothing reached `main` in between.
- *2026-11-05, #40:* the pull request took the flood stores and the check-in of 2026-11-05 into `main`: seven
  commits, ending at `d3f065b1`. Its smoke job, tests run 3231 (id 42088633649), passed every step from 18:53 to 18:57
  UTC, the golden check and Pyright among them. #40 merged with a merge commit, `0cafd0a4`, at 19:00 UTC, and the
  session's branch restarted from it. The push that merged it ran the full job on `main`, run 3232 (id 42089780308),
  which passed every suite and Pyright (19:00 to 19:18 UTC).
- *2026-11-06:* the nightly run (run 3233, id 42255997702) started at 16:49, 7 h 26 min late, and passed every suite
  and Pyright (16:49 to 17:03), on `0cafd0a4`.
- *2026-11-06, #41:* the pull request took the water data added since #40 and the check-in of 2026-11-06 into `main`:
  twelve commits, ending at `497b454e`. Its smoke job, tests run 3234 (id 42270949344), passed every step from 18:28 to
  18:31 UTC, the golden check and Pyright among them. #41 merged with a merge commit, `38d79d16`, at 18:31 UTC, and the
  session's branch restarted from it. The push that merged it ran the full job on `main`, run 3235 (id 42271534522),
  which passed every suite and Pyright (18:31 to 18:50 UTC).
- *2026-11-06, #42:* the pull request took the district boundary refresh into `main`: one commit, `77c8c38e`. Its smoke
  job, tests run 3236 (id 42282586211), passed every step from 19:46 to 19:50 UTC, the golden check and Pyright among
  them. #42 merged with a merge commit, `c2db723c`, at 19:52 UTC, and the session's branch restarted from it. The push
  that merged it ran the full job on `main`, run 3237 (id 42283509910), which passed every suite and Pyright (19:52 to
  20:07 UTC).
- *2026-11-06, #45:* the pull request took the floodplain management practices into `main`: one commit, `06429584`.
  Its smoke job, tests run 3238 (id 42307473829), passed every step from 22:48 to 22:52 UTC, the golden check and
  Pyright among them. #45 merged with a merge commit, `3c4be0b0`, at 22:53 UTC, and the session's branch restarted
  from it. The push that merged it ran the full job on `main`, run 3239 (id 42308016569), which passed every suite and
  Pyright (22:53 to 23:09 UTC).
- *2026-11-06, #46:* the pull request took the low water crossings into `main`: one commit, `577d8564`. Its smoke job,
  tests run 3240 (id 42313920588), passed every step from 23:44 to 23:48 UTC, the golden check and Pyright among them.
  #46 merged with a merge commit, `814a742a`, at 23:49 UTC, and the session's branch restarted from it. The push that
  merged it ran the full job on `main`, run 3241 (id 42314415288), which **failed** in the portal suite at 00:00:55 UTC
  on 2026-11-07, on one check: "a window of days bounds the log and a bad date is refused". The check counted the audit
  log's lines from the day the check ran. The suite had begun at 23:59:34 the day before, so the lines it wrote before
  midnight fell outside the window and the totals differed. Every suite before the portal suite passed. The suites after
  it, and Pyright, were skipped. The tree is the one `checks.sh` passed in full before the push, so it fails only when the
  suite crosses UTC midnight. The check now takes its day from the suite's start (`SUITE_T0` in `test_portal.py`), in
  the pull request that follows.
- *2026-11-07, #47:* the pull request took the unique reservoir sites and stream segments into `main`, with the portal
  suite's midnight fix and #46's record: one commit, `4144e9bb`. Its smoke job, tests run 3242 (id 42321148896), passed
  every step from 00:55 to 00:59 UTC, the golden check and Pyright among them. #47 merged with a merge commit,
  `d0e452d3`, at 01:00 UTC, and the session's branch restarted from it. The push that merged it ran the full job on
  `main`, run 3243 (id 42321622164), which passed every suite and Pyright (01:00 to 01:13 UTC), the portal suite with
  its window check among them.
- *2026-11-07, #48:* the pull request took FEMA's letters of map change into `main`: one commit, `639035f4`. Its smoke
  job, tests run 3244 (id 42324661376), passed every step from 01:33 to 01:37 UTC, the golden check and Pyright among
  them. #48 merged with a merge commit, `101bc008`, at 01:38 UTC, and the session's branch restarted from it. The push
  that merged it ran the full job on `main`, run 3245 (id 42325187223), which passed every suite and Pyright (01:38 to
  01:57 UTC).
- *2026-11-07, #49:* the pull request took FEMA's flood map status into `main`, with #47's and #48's records: one
  commit, `2bf66feb`. Its smoke job, tests run 3246 (id 42329419513), passed every step from 02:28 to 02:31 UTC, the
  golden check and Pyright among them. #49 merged with a merge commit, `250f9c9b`, at 02:32 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3247 (id 42329732861), which passed every
  suite and Pyright (02:32 to 02:49 UTC).
- *2026-11-07, #50:* the pull request took FEMA's base flood elevations into `main`, with #49's record: one commit,
  `6bc272ac`. Its smoke job, tests run 3248 (id 42333559631), passed every step from 03:20 to 03:24 UTC, the golden
  check and Pyright among them. #50 merged with a merge commit, `1a04c352`, at 03:24 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3249 (id 42333862067), which passed every
  suite and Pyright (03:24 to 03:42 UTC).
- *2026-11-07, #51:* the pull request took the NWS impact statements on the gauge line, and the gauge builder under the
  network rule, into `main`, with #50's record: one commit, `2f2f9496`. Its smoke job, tests run 3250 (id 42336924476),
  passed every step from 04:06 to 04:09 UTC, the golden check and Pyright among them. #51 merged with a merge commit,
  `6f803798`, at 04:10 UTC, and the session's branch restarted from it. The push that merged it ran the full job on
  `main`, run 3251 (id 42337294432), which passed every suite and Pyright (04:10 to 04:28 UTC). (#52's record, written
  while the run was in its portal suite, said only that its first ten suites had passed.)
- *2026-11-07, #52:* the pull request took FEMA's Limit of Moderate Wave Action into `main`, with #51's record: one
  commit, `284d6f77`. Its smoke job, tests run 3252 (id 42340240492), passed every step from 04:51 to 04:55 UTC, the
  golden check and Pyright among them. #52 merged with a merge commit, `f77d0239`, at 04:57 UTC, and the session's
  branch restarted from it. The push that merged it ran the full job on `main`, run 3253 (id 42340632270), which passed
  every suite and Pyright (04:57 to 05:16 UTC).
- *2026-11-07, #53:* the pull request took NOAA's tide stations into `main`, with #51's main result and #52's record:
  one commit, `d0bb3ff4`. Its smoke job, tests run 3254 (id 42342905214), passed every step from 05:29 to 05:32 UTC, the
  golden check and Pyright among them. #53 merged with a merge commit, `f7084f54`, at 05:33 UTC, and the session's
  branch restarted from it. The push that merged it ran the full job on `main`, run 3255 (id 42343210645), which passed
  every suite and Pyright (05:33 to 05:52 UTC).
- *2026-11-07, #54:* the pull request took NOAA's storm surge risk maps into `main`, with #52's main result and #53's
  record: one commit, `94650ed9`. Its smoke job, tests run 3256 (id 42345838242), passed every step from 06:10 to 06:14
  UTC, the golden check and Pyright among them. #54 merged with a merge commit, `4bcaab4e`, at 06:15 UTC, and the
  session's branch restarted from it. The push that merged it ran the full job on `main`, run 3257 (id 42346204508), which
  passed every suite and Pyright (06:15 to 06:31 UTC).
- *2026-11-07, #55:* the pull request took NOAA's 2022 sea level rise scenarios onto the tide station line, with #53's
  main result and #54's record: one commit, `b885a7ad`. Its smoke job, tests run 3258 (id 42347859016), passed every
  step from 06:37 to 06:41 UTC, the golden check and Pyright among them. #55 merged with a merge commit, `4289717b`, at
  06:43 UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3259
  (id 42348228899), which passed every suite and Pyright (06:43 to 07:02 UTC).
- *2026-11-07, #56:* the pull request took NOAA's projected high tide flooding days onto the tide station line, with
  #54's main result and #55's record: one commit, `9cd8e4ee`. Its smoke job, tests run 3260 (id 42349426173), passed
  every step from 07:00 to 07:04 UTC, the golden check and Pyright among them. #56 merged with a merge commit,
  `758f3cd3`, at 07:11 UTC, and the session's branch restarted from it. The push that merged it ran the full job on
  `main`, run 3261 (id 42350226963), which passed every suite and Pyright (07:11 to 07:30 UTC).
- *2026-11-07, #57:* the pull request took FEMA's disaster assistance registrations with flood damage onto the flood
  history line, with #55's main result and #56's record: one commit, `7bd02e19`. Its smoke job, tests run 3262 (id
  42352758084), passed every step from 07:47 to 07:51 UTC, the golden check and Pyright among them. #57 merged with a
  merge commit, `f5f4bbd3`, at 07:51 UTC, and the session's branch restarted from it. The push that merged it ran the
  full job on `main`, run 3263 (id 42353027471), which passed every suite and Pyright (07:51 to 08:10 UTC).
- *2026-11-07, #58:* the pull request moved the NFIP claims builder to OpenFEMA's v3 file and gave a 2020 tract's claims
  filed under the 2010 tracts that covered it, with #56's main result and #57's record: one commit, `48b9af57`. Its
  smoke job, tests run 3264 (id 42354106336), passed every step from 08:07 to 08:10 UTC, the golden check and Pyright
  among them. #58 merged with a merge commit, `cd740f83`, at 08:12 UTC, and the session's branch restarted from it. The
  push that merged it ran the full job on `main`, run 3265 (id 42354470575), which passed every suite and Pyright (08:12
  to 08:30 UTC).
- *2026-11-07, #59:* the pull request gave the flood history line FEMA's multiple-loss structures filed under the 2010
  tracts that covered a parcel's 2020 tract, with #57's main result and #58's record: one commit, `9affc4ad`. Its smoke
  job, tests run 3266 (id 42359238068), passed every step from 09:19 to 09:23 UTC, the golden check and Pyright among
  them. #59 merged with a merge commit, `049180a8`, at 09:24 UTC, and the session's branch restarted from it. The push
  that merged it ran the full job on `main`, run 3267 (id 42359571520), which passed every suite and Pyright (09:24 to
  09:44 UTC).
- *2026-11-07, #60:* the pull request put the NFIP policies in force per census tract on the flood zones row, with #58's
  main result and #59's record: one commit, `9243e36a`. Its smoke job, tests run 3268 (id 42360935443), passed every
  step from 09:43 to 09:47 UTC, the golden check and Pyright among them. #60 merged with a merge commit, `c262b26c`, at
  09:50 UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3269
  (id 42361425946), which passed every suite and Pyright (09:50 to 10:06 UTC).
- *2026-11-07, #61:* the pull request dated the flash flood risk and FMA stores for the freshness page and made the
  suite fail on a new undated store, with #59's main result and #60's record: one commit, `42fbe4ac`. Its smoke job,
  tests run 3270 (id 42362361307), passed every step from 10:04 to 10:07 UTC, the golden check and Pyright among them.
  #61 merged with a merge commit, `719c03c0`, at 10:08 UTC, and the session's branch restarted from it. The push that
  merged it ran the full job on `main`, run 3271 (id 42362682602), which passed every suite and Pyright (10:08 to 10:26
  UTC).
- *2026-11-07, #62:* the pull request took the flood work FEMA's Hazard Mitigation Assistance funded naming the county
  onto the flood plan line, with #60's main result and #61's record: one commit, `0ca07ed5`. Its smoke job, tests run
  3272 (id 42364876955), passed every step from 10:39 to 10:43 UTC, the golden check and Pyright among them. #62 merged
  with a merge commit, `d75fe3b0`, at 10:45 UTC, and the session's branch restarted from it. The push that merged it
  ran the full job on `main`, run 3273 (id 42365308223), which passed every suite and Pyright (10:45 to 11:04 UTC).
- *2026-11-07, #63:* the pull request gave the tract's NFIP claims sentence the years of loss its claims came from, with
  #61's main result and #62's record: one commit, `efea3a86`. Its smoke job, tests run 3274 (id 42366671096), passed
  every step from 11:05 to 11:09 UTC, the golden check and Pyright among them. #63 merged with a merge commit,
  `df153c1b`, at 11:13 UTC, and the session's branch restarted from it. The push that merged it ran the full job on
  `main`, run 3275 (id 42367263071), which passed every suite and Pyright (11:13 to 11:32 UTC).
- *2026-11-07, #64:* the pull request named the tropical storm behind a tract's worst year of NFIP claims, with #62's
  main result and #63's record: one commit, `3f48b953`. Its smoke job, tests run 3276 (id 42368426744), passed every
  step from 11:30 to 11:33 UTC, the golden check and Pyright among them. #64 merged with a merge commit, `9e25a253`, at
  11:34 UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3277
  (id 42368730704), which passed every suite and Pyright (11:34 to 11:53 UTC).
- *2026-11-07, #65:* the pull request set the tract's NFIP policies in force against its housing units, with #63's main
  result and #64's record: one commit, `fcff3d62`. Its smoke job, tests run 3278 (id 42370083199), passed every step
  from 11:53 to 11:57 UTC, the golden check and Pyright among them. #65 merged with a merge commit, `884b3083`, at 11:57
  UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3279 (id
  42370360247), which passed every suite and Pyright (11:57 to 12:13 UTC).
- *2026-11-07, #66:* the pull request recorded the Edwards Aquifer Authority's rain gauges, as found on 2026-11-07, in
  the rainfall tables gap, with #64's main result and #65's record: one commit, `1d78f2c3`. Its whole diff is data and
  Markdown, so `tests.yml` started no smoke job, as its `paths-ignore` intends; `platform/checks.sh` had passed in full
  on the commit before the push. #66 merged with a merge commit, `d5c9d2c6`, at 12:13 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3280 (id 42371546793), which passed
  every suite and Pyright (12:13 to 12:31 UTC).
- *2026-11-07, #67:* the pull request established sixteen more sources' cadences from the sources themselves and
  followed TWDB's moved groundwater data page, with #65's main result and #66's record: one commit, `753baba3`.
  Its smoke job, tests run 3281 (id 42377253729), passed every step from 13:30 to 13:34 UTC, the golden check and
  Pyright among them. #67 merged with a merge commit, `8429f5ab`, at 13:34 UTC, and the session's branch restarted
  from it. The push that merged it ran the full job on `main`, run 3282 (id 42377604532), which passed every suite
  and Pyright (13:34 to 13:54 UTC).
- *2026-11-07, #68:* the pull request read TCEQ's water rights and the Edwards Aquifer Authority's permit register
  again where their sources had republished, with #66's main result and #67's record: one commit, `6ea87bfb`. Its
  smoke job, tests run 3283 (id 42378854484), passed every step from 13:51 to 13:54 UTC, the golden check and
  Pyright among them. #68 merged with a merge commit, `9cef5bf6`, at 13:55 UTC, and the session's branch restarted
  from it. The push that merged it ran the full job on `main`, run 3284 (id 42379154339), which did not finish: its ETL
  suite was still running at the job's 30-minute limit, and GitHub cancelled it at 14:30 UTC, keeping no log. The suite
  had passed on the same tree in `platform/checks.sh` before #68's push, in under six minutes. Run 3286, queued behind
  it by #69's merge, tests a tree that contains #68's.
- *2026-11-07, #69:* the pull request read TCEQ's water districts again, with the county coverage, the freshness page
  and the gap inventory rebuilt, and #67's main result and #68's record: one commit, `da64a9cc`. Its smoke job, tests
  run 3285 (id 42380495395), passed every step from 14:12 to 14:18 UTC, the golden check and Pyright among them. #69
  merged with a merge commit, `7964d974`, at 14:18 UTC, and the session's branch restarted from it. The push that merged
  it queued the full job on `main`, run 3286 (id 42381018730), at 14:19 UTC; it started at 14:30 UTC, when run 3284
  ended, and passed every suite and Pyright (14:30 to 14:48 UTC). Its ETL suite ran for 9 minutes, against 9½ on run
  3282, so run 3284's stall did not recur on a tree that holds #68's change.
- *2026-11-07, #70:* the pull request let a store whose source cadence is undeclared come due by age like any other,
  with #68's main result and #69's record: one commit, `b9aaffc4`. Its smoke job, tests run 3287 (id 42384694090),
  passed every step from 15:05 to 15:09 UTC, the golden check and Pyright among them. #70 merged with a merge commit,
  `18289e4e`, at 15:13 UTC, and the session's branch restarted from it. The push that merged it started the full job on
  `main`, run 3288 (id 42385374689), at 15:14 UTC, and lost its runner 4 minutes 40 seconds into the ETL suite: GitHub
  marked the step cancelled at 15:20 UTC and the run cancelled at 15:49 UTC, keeping no log. Run 3286's log puts the
  suite's freshness checks at that point, from 2 minutes 40 seconds to 5 minutes 35 seconds in. It was the second run on
  `main` that day whose ETL suite did not finish, after run 3284's. The nightly run, 3289, which GitHub started late at
  15:45 UTC on the same tree, passed every suite and Pyright (15:45 to 16:05 UTC), its ETL suite in 10 minutes.
- *2026-11-07, #71:* the pull request named the water district types as TCEQ's own viewer names them, with #69's main
  result and #70's record: one commit, `0a9c24ca`. Its smoke job, tests run 3290 (id 42388002223), passed every step
  from 15:46 to 15:50 UTC, the golden check and Pyright among them. #71 merged with a merge commit, `0dc99bae`, at 15:51
  UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3291 (id
  42388442680), which passed every suite and Pyright (15:52 to 16:11 UTC), its ETL suite in 9 minutes.
- *2026-11-07, #72:* the pull request cut the ETL suite's memory, its peak from 9.2 GB to 4.3 GB on this machine, with
  #70's main results and #71's record: one commit, `3a9d6b1d`. Its smoke job, tests run 3292 (id 42391571114), passed
  every step from 16:29 to 16:34 UTC, the golden check and Pyright among them. #72 merged with a merge commit,
  `4d1b0f0c`, at 16:34 UTC, and the session's branch restarted from it. The push that merged it ran the full job on
  `main`, run 3293 (id 42391979409), which passed every suite and Pyright (16:34 to 16:50 UTC). Its ETL suite ran in 6
  minutes (16:36 to 16:42 UTC), against 9 on runs 3286 and 3291 and 10 on the nightly run 3289.
- *2026-11-07, #73:* the pull request drew TCEQ's water district boundaries as an overlay, on a `water_district` line
  at the parcel, with each district's status from TCEQ's Water Districts Database, and #72's record and main result:
  one commit, `c1c28424`. Its smoke job, tests run 3294 (id 42397370870), passed every step from 17:39 to 17:43 UTC,
  the golden check and Pyright among them. #73 merged with a merge commit, `0be663da`, at 17:44 UTC, and the session's
  branch restarted from it. The push that merged it ran the full job on `main`, run 3295 (id 42397797235), which
  passed every suite and Pyright (17:44 to 18:00 UTC), its ETL suite in 6 minutes (17:46 to 17:52 UTC) with the
  overlay's eighteen checks in it.
- *2026-11-07, #74:* the pull request put TCEQ's water quality individual permits, active and pending, on the outfalls
  line, naming the ones no mapped outfall carries, with #73's record and main result: one commit, `8c9a96a0`. Its
  smoke job, tests run 3296 (id 42401204358), passed every step from 18:25 to 18:31 UTC, the golden check and Pyright
  among them. #74 merged with a merge commit, `d173e158`, at 18:32 UTC, and the session's branch restarted from it.
  The push that merged it started the full job on `main`, run 3297 (id 42401826270), at 18:32 UTC. It was still
  running when #75's commit was made, and passed every suite and Pyright (18:32 to 18:50 UTC), its ETL suite in 6
  minutes (18:35 to 18:42 UTC).
- *2026-11-07, #75:* the pull request put TCEQ's water quality general permits on a `general_permits` line and
  measured both permit lists only from points inside their own county, with #74's record: one commit, `9cbfcd27`. Its
  smoke job, tests run 3298 (id 42404474382), passed every step from 19:05 to 19:08 UTC, the golden check and Pyright
  among them. #75 merged with a merge commit, `d96a07b0`, at 19:12 UTC, and the session's branch restarted from it.
  The push that merged it started the full job on `main`, run 3299 (id 42405079929), at 19:12 UTC. It passed every
  suite and Pyright (19:12 to 19:26 UTC), its ETL suite in 5 minutes (19:14 to 19:19 UTC).
- *2026-11-07, #76:* the pull request put TCEQ's leaking petroleum storage tank releases on a `leaking_tanks` line,
  placed by regulated-entity number through the held sites, and made the environment line's tank row say what it
  cannot see, with #75's record: one commit, `2d552ab1`. Its smoke job, tests run 3300 (id 42408552753), passed every
  step from 19:55 to 20:00 UTC, the golden check and Pyright among them. #76 merged with a merge commit, `59d687a6`,
  at 20:02 UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run
  3301 (id 42409065934), which passed every suite and Pyright (20:02 to 20:16 UTC), its ETL suite in 6 minutes (20:04
  to 20:10 UTC).
- *2026-11-07, #77:* the pull request placed each leaking-tank release at TCEQ's own LPST map point, with how TCEQ
  obtained it, and measured none from where its county or the site's registered tank disagrees, with #76's record:
  one commit, `46cce868`. Its smoke job, tests run 3302 (id 42412513051), passed every step from 20:44 to 20:48 UTC,
  the golden check and Pyright among them. #77 merged with a merge commit, `1f453e56`, at 20:48 UTC, and the
  session's branch restarted from it. The push that merged it ran the full job on `main`, run 3303 (id
  42412851327), which passed every suite and Pyright (20:49 to 21:05 UTC), its ETL suite in 6 minutes (20:50 to 20:57
  UTC).
- *2026-11-07, #78:* the pull request took the check-in of 2026-11-07 into `main`, with #77's record: one commit,
  `526756ad`. Its smoke job, tests run 3304 (id 42414481867), passed every step from 21:09 to 21:13 UTC, the golden
  check and Pyright among them. #78 merged with a merge commit, `8bbca38f`, at 21:14 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3305 (id 42414873598), which passed
  every suite and Pyright (21:14 to 21:30 UTC), its ETL suite in 6 minutes (21:15 to 21:21 UTC).
- *2026-11-07, #79:* the pull request put TCEQ's municipal setting designations on a `municipal_setting` line,
  each boundary with the status TCEQ's certificate list gives it, with #77's main result and #78's record: one
  commit, `8311266a`. Its smoke job, tests run 3306 (id 42416406168), passed every step from 21:33 to 21:37 UTC,
  the golden check and Pyright among them. #79 merged with a merge commit, `c2bf2e6e`, at 21:38 UTC, and the
  session's branch restarted from it. The push that merged it ran the full job on `main`, run 3307 (id
  42416861350), which passed every suite and Pyright (21:39 to 21:55 UTC), its ETL suite in 6 minutes (21:40 to
  21:47 UTC).
- *2026-11-07, #80:* the pull request put TCEQ's Voluntary Cleanup, Corrective Action and Innocent Owner/Operator
  program sites on a `cleanup_programs` line, with #78's main result and #79's record: one commit, `ab605348`. Its
  smoke job, tests run 3308 (id 42421458622), passed every step from 22:37 to 22:41 UTC, the golden check and
  Pyright among them. #80 merged with a merge commit, `800392fc`, at 22:42 UTC, and the session's branch restarted
  from it. The push that merged it ran the full job on `main`, run 3309 (id 42421879904), which passed every suite
  and Pyright (22:42 to 23:01 UTC), its ETL suite in 6 minutes (22:44 to 22:50 UTC).
- *2026-11-07, #81:* the pull request put EPA's aquifer exemptions in Texas on an `aquifer_exemption` line, with
  #80's record: one commit, `ce68835d`. Its smoke job, tests run 3310 (id 42424143332), passed every step from 23:12
  to 23:16 UTC, the golden check and Pyright among them. #81 merged with a merge commit, `a5f2ce53`, at 23:22 UTC,
  and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3311 (id
  42424993523), which passed every suite and Pyright (23:22 to 23:37 UTC), its ETL suite in 5½ minutes (23:24 to
  23:30 UTC).
- *2026-11-07, #82:* the pull request put EPA's Superfund NPL site boundaries in Texas on a `superfund_site` line,
  with #80's main result and #81's record: one commit, `0796e466`. Its smoke job, tests run 3312 (id 42427232148),
  passed every step from 23:53 to 23:56 UTC, the golden check and Pyright among them. #82 merged with a merge
  commit, `034748f7`, at 23:58 UTC, and the session's branch restarted from it. The push that merged it ran the full
  job on `main`, run 3313 (id 42427649891), which passed every suite and Pyright (23:58 to 00:13 UTC on 2026-11-08),
  its ETL suite in 5½ minutes (00:00 to 00:06 UTC).
- *2026-11-08, #83:* the pull request put EPA's Toxics Release Inventory in Texas on a `tri_releases` line, with
  #81's main result and #82's record: one commit, `16cbd17f`. Its smoke job, tests run 3314 (id 42431070566), passed
  every step from 00:43 to 00:47 UTC, the golden check and Pyright among them. #83 merged with a merge commit,
  `707eb9fd`, at 00:47 UTC, and the session's branch restarted from it. The push that merged it ran the full job on
  `main`, run 3315 (id 42431404418), which passed every suite and Pyright (00:48 to 01:05 UTC), its ETL suite in 7
  minutes (00:49 to 00:56 UTC).
- *2026-11-08, #84:* the pull request put TCEQ's TMDL watersheds on a `tmdl_watershed` line, with #83's record: one
  commit, `aeca8654`. Its smoke job, tests run 3316 (id 42433425741), passed every step from 01:15 to 01:18 UTC, the
  golden check and Pyright among them. #84 merged with a merge commit, `a28e44d7`, at 01:19 UTC, and the session's
  branch restarted from it. The push that merged it ran the full job on `main`, run 3317 (id 42433717840), which passed
  every suite and Pyright (01:19 to 01:34 UTC), its ETL suite in 5½ minutes (01:21 to 01:26 UTC).
- *2026-11-08, #85:* the pull request put USACE's National Inventory of Dams in Texas on a `dams` line, with #83's main
  result and #84's record: one commit, `d844b1a4`. Its smoke job, tests run 3318 (id 42437133682), passed every step
  from 02:07 to 02:11 UTC, the golden check and Pyright among them. #85 merged with a merge commit, `7b36297b`, at
  02:13 UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3319
  (id 42437560319), which passed every suite and Pyright (02:13 to 02:28 UTC), its ETL suite in 6 minutes (02:15 to
  02:21 UTC).
- *2026-11-08, #86:* the pull request built the map's dams layer from the NID store, a dam's name only where every
  owner is public, with #84's main result and #85's record: one commit, `9b44734c`. Its smoke job, tests run 3320 (id
  42438899806), passed every step from 02:31 to 02:38 UTC, the golden check and Pyright among them. #86 merged with a
  merge commit, `4031894f`, at 02:39 UTC, and the session's branch restarted from it. The push that merged it ran the
  full job on `main`, run 3321 (id 42439418991), which passed every suite and Pyright (02:39 to 02:56 UTC), its ETL
  suite in 7 minutes (02:40 to 02:47 UTC).
- *2026-11-09, #88:* the pull request read RRC's own protection depths for 456,974 wells from the Full Wellbore file,
  first on the usable-water line; supplied the intermediate certificate TWDB's report viewer leaves out, with
  verification on; and took the check-in of 2026-11-09 into `main`, with #85's main result and #86's record: three
  commits, `aa5daade`, `e520a8f3` and `c9cc1a72`. `checks.sh` ran five times before the pushes. On 11-08 the first run
  was stopped by the session's two-hour limit for background work in its last section, after `levels` had failed there
  on HTTP 503 from TWDB's `waterdatafortexas.org`; the second kept the twelve sources that had passed with the same
  files, passed `levels`, and failed `twdb` in its first second, on the intermediate `www3.twdb.texas.gov` leaves out.
  On 11-09 the run on the fix's first version (`2611f24f`, never pushed) failed in the twdb job 12½ minutes in, where
  `build_water_use_sources.py` still opened a plain session; `e520a8f3` passed in full in 25 minutes and the check-in
  commit in 13. Its smoke job, tests run 3323 (id 42680148029), passed every step from 19:06 to 19:10 UTC, the
  golden check and Pyright among them. #88 merged with a merge commit, `d6cea00c`, at 19:11 UTC, and the
  session's branch restarted from it. The push that merged it ran the full job on `main`, run 3324 (id 42681039986),
  which passed every suite and Pyright (19:12 to 19:28 UTC), its ETL suite in 7 minutes (19:13 to 19:20 UTC).
- *2026-11-09, #90:* the pull request read three more of RRC's files from the cloud session (the drilling permits,
  the W-10/G-10 well tests and the Oil/ICE violations), took FEMA's mapped area from its zones rather than its panel
  rectangles, read FEMA's Base Level Engineering estimate where it has no digital map, and recorded #88: six commits,
  ending `2292fba1`. `checks.sh` ran four times before the push. The first three failed and nothing was pushed from
  them: the ETL suite's geometry fixture passed FEMA's zones without their mapped area; the map popup had no row for the
  three RRC lines; and the land-records suite's OCR test ran out of time while other heavy jobs shared the machine. The
  fourth passed in full in 14 minutes, and Pyright 1.1.408 gave 0 errors. Its smoke job, tests run 3326 (id
  42695982501), passed every step from 20:45 to 20:49 UTC, the golden check and Pyright among them. #90 merged with a
  merge commit, `20140111`, at 20:51 UTC, and the session's branch restarted from it. The push that merged it ran the
  full job on `main`, run 3327 (id 42697000857), which passed every suite and Pyright (20:52 to 21:08 UTC), its ETL
  suite in 7 minutes (20:54 to 21:01 UTC).
- *2026-11-09, #91:* the oil package (the wells store, the offset designs, RRC's H-8 losses and the salinity trends)
  and #90's record, one commit, `648b52d8`. `checks.sh` ran twice before the push. The first stopped in the ETL suite
  at the lens's check, which then also counted the sixteen development-section rows the lens does not show, and
  nothing was pushed from it; the second passed in full in 15 minutes, and Pyright 1.1.408 gave 0 errors. Its smoke
  job, tests run 3328 (id 42706876733), passed every step from 21:54 to 21:59 UTC, the golden check and Pyright among
  them. #91 merged with a merge commit, `7d28606a`, at 22:00 UTC, and the session's branch restarted from it, pushed
  once `checks.sh` had passed on it (13 minutes). The push that merged it ran the full job on `main`, run 3329 (id
  42707840853), which passed every suite and Pyright (22:00 to 22:17 UTC), its ETL suite in 7 minutes (22:02 to 22:09
  UTC).
- *2026-11-09, #92:* USGS's water and proppant estimates by assessment unit (the `unit_water` row), the Haynesville
  Formation's assessment units, the county coverage rows for #91's stores, and #91's record: one commit, `65341c0c`.
  `checks.sh` ran twice before the push. The first, on `64866a25`, stopped in the ETL suite on three checks, and nothing
  was pushed from it: two found the freshness page generated before the coverage matrix and the gap inventory were
  rebuilt, and the third found the inventory rebuilt without `--carry-absent-from`, so that it listed the three
  git-ignored overlays as declared but absent. The second passed in full in 24 minutes, runner parity for the one source
  the change reached (climate) among it, and Pyright 1.1.408 gave 0 errors. Its smoke job, tests run 3330 (id
  42718074277), passed every step from 23:09 to 23:13 UTC, the golden check and Pyright among them. #92 merged with a
  merge commit, `e5d327f4`, at 23:14 UTC, and the session's branch restarted from it. The push that merged it ran the
  full job on `main`, run 3331 (id 42718797831), which passed every suite and Pyright (23:14 to 23:32 UTC), its ETL suite
  in 7 minutes (23:16 to 23:23 UTC).
- *2026-11-10, #93:* the weekly gwdb refresh rebuilds the salinity trends after the GWDB tables they read; the runner's
  checkout holds `data/oil` and `data/facilities`, and refresh jobs take their freshness rows by path; #92's record: two
  commits, `56ef09eb` and `97f8e44d`. `checks.sh` ran four times before the push, and nothing was pushed from the first
  three:
  - on `56ef09eb`, it stopped in runner parity: the sdr job failed its own freshness check on stores its runner does not
    check out, which the second commit fixes;
  - on that fix's first form, `ab0cc0a4`, it stopped in the ETL suite on the fix's own new test, which read the YAML
    module under a name a later block rebinds; the commit was amended;
  - on `97f8e44d`, a container restart cut it short part-way through runner parity.
  The fourth passed in full in 114 minutes. Runner parity reached all 19 sources: the six that had passed on the same
  files before the restart kept their passes, and the rest passed. Pyright 1.1.408 gave 0 errors on the changed files.
  Its smoke job, tests run 3332 (id 42752648245), passed every step from 03:56 to 04:00 UTC, the golden check and
  Pyright among them. #93 merged with a merge commit, `838f2f1a`, at 04:01 UTC, and the session's branch restarted
  from it. The push that merged it ran the full job on `main`, run 3333 (id 42753150060), which passed every suite and
  Pyright (04:01 to 04:17 UTC), its ETL suite in 6 minutes (04:03 to 04:09 UTC).
- *2026-11-10, #94:* University Lands' charges for water and for an operator's use of its surface, the GLO's lease
  sales of state minerals and its schedule for a right-of-way across state land, USGS ShakeMap's shaking at the
  parcel, TCEQ's register of quarries and pits, `sitelines.py` and `present.py` under Pyright, and #93's record: eight
  commits, `d998c681` to `3ae2ec60`. `checks.sh` passed in full on `3ae2ec60`, its first run, in 25 minutes, runner
  parity for the one source the changes reached (climate, 653 s) among it, and Pyright 1.1.408 gave 0 errors over
  `pyright.sh`'s list and on every new module. Its smoke job, tests run 3334 (id 42759367866), passed every step from
  05:00 to 05:05 UTC, the golden check and Pyright among them. #94 merged with a merge commit, `4ca8a99e`, at 05:06
  UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3335 (id
  42760056149), which passed every suite and Pyright (05:06 to 05:27 UTC), its ETL suite in 7 minutes (05:08 to 05:16
  UTC).
- *2026-11-10, #95:* every module under Pyright, held to a list of the files not yet clean that only shrinks, the
  docstring reads, the site lines' readers and the scoring engines fixed first, and #94's record: five commits,
  `6c48f2ae` to `77f5f06e`. `checks.sh` passed in full on `77f5f06e` on its second run, 25 minutes: the first stopped
  at runner parity, where TCEQ's plan-review report timed out for plan-reviews (the builder kept its store and failed,
  as built to); the other 13 sources the changes reached passed then and were not run again, and plan-reviews passed
  on the second. The type check passed on CI's packages, 563 files held clean and 188 listed with 1,285 errors among
  them. Its smoke job, tests run 3336 (id 42776262194), passed every step from 07:34 to 07:39 UTC, the golden check
  and the new Pyright step among them. #95 merged with a merge commit, `93652ab0`, at 07:40 UTC, and the session's
  branch restarted from it. The push that merged it ran the full job on `main`, run 3337 (id 42776917323), which
  passed every suite and the type check over every module (07:40 to 07:59 UTC), its ETL suite in 8 minutes (07:41 to
  07:49 UTC).
- *2026-11-10, #96:* the 30 modules the refresh jobs run under the type check (22 builders and 8 modules they import,
  141 errors fixed with no store changed), the road pull's tolerance on every page (since 2026-08-27 every road past a
  county box's first 2,000 segments had come back as a straight chord), and runner parity running once more a source
  that did not answer: three commits, `7bd61eac` to `50d58a3b`. `checks.sh` passed in full on `50d58a3b` on its second
  run, 130 minutes: the container restarted during the first, in runner parity, after five sources had passed, and the
  second kept those and ran the other 12. Its smoke job, tests run 3338 (id 42799838415), passed every step from 10:31
  to 10:37 UTC, the road block among them. #96 merged with a merge commit, `d28389d8`, at 10:37 UTC, and the session's
  branch restarted from it. The push that merged it ran the full job on `main`, run 3339 (id 42800763371), which
  passed every suite and the type check over every module (10:37 to 10:55 UTC), its ETL suite in 7 minutes (10:39 to
  10:46 UTC).
- *2026-11-10, #97:* #95's CI record, the test day's oil in barrels (the oil wells store had read the W-10 and G-10
  tenths of a barrel as barrels, so a test day said ten times its oil), the formation each horizontal landed in (in
  the design read and the `offset_design` and `oil_wells` lines), and the freshness page and manifest brought up to
  the two stores rebuilt: four commits, `9732d256` to `9d149fe7`. `checks.sh` passed in full on `9d149fe7`, 21
  minutes; its first run, on `e66d1ccc`, stopped after 9 minutes at the freshness page, a day behind the design read
  rebuilt that morning. Its smoke job, tests run 3340 (id 42807333536), passed every step from 11:25 to 11:30 UTC, the
  landing block among them. #97 merged with a merge commit, `79fecbc5`, at 11:31 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3341 (id 42808149573), which passed every
  suite and the type check over every module (11:31 to 11:54 UTC), its ETL suite in 8 minutes (11:33 to 11:41 UTC).
- *2026-11-10, #98:* #96's CI record, the test day's gas kept (the well tests store had read a W-10's or G-10's gas
  only to tell a producing test from an empty one, so a gas well's water was said against its condensate), the water a
  new well makes (the design read's water/oil and water/gas ratios on test by play, landing formation and age, and the
  `offset_design` line's water phrase), and two of the ETL suite's W-10 checks brought up to the tests store: four
  commits, `16078485` to `a6f2b8a3`. `checks.sh` passed in full on `a6f2b8a3`, 21 minutes; its first run, on
  `967775d4`, stopped after 9 minutes at those two checks, which still held the store to its columns and version
  before its gas was kept. Its smoke job, tests run 3342 (id 42813640837), passed every step from 12:11 to 12:17 UTC,
  the gas and water blocks among them. #98 merged with a merge commit, `2757ca47`, at 12:19 UTC, and the session's
  branch restarted from it. The push that merged it ran the full job on `main`, run 3343 (id 42814711107), which
  passed every suite and the type check over every module (12:19 to 12:38 UTC), its ETL suite in 8 minutes (12:21 to
  12:28 UTC).
- *2026-11-10, #99:* #97's CI record, the frac water ahead line (the horizontal wells permitted near the parcel in the
  24 months to the permit file's date that no frac job has reached, and what they would take at the play's median job)
  in the oilfield lens's demand part, the golden rows, the lead export and the portal, and the line named in the
  statewide map's popup and on the tract page's lens card: three commits, `3cb603b5` to `14d987c9`. `checks.sh` passed
  in full on `14d987c9`, 19 minutes; its first run, on `9a05e05e`, stopped after 12 minutes at the map build suite,
  whose popup did not yet read the line. Its smoke job, tests run 3344 (id 42821897201), passed every step from 13:09
  to 13:13 UTC, the frac water ahead block among them. #99 merged with a merge commit, `b3bbf144`, at 13:14 UTC, and
  the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3345 (id
  42822754420), which passed every suite and the type check over every module (13:14 to 13:33 UTC), its ETL suite in 8
  minutes (13:16 to 13:24 UTC).
- *2026-11-10, #100:* #98's CI record and the enhanced recovery injection line (the wells the Railroad Commission's
  UIC records permit to inject for secondary or tertiary recovery near the parcel, and the liquid they reported on
  Form H-10 beside the disposal wells') in the oilfield lens's disposal part, the golden rows, the lead export, the
  portal, the statewide map's popup and the tract page's lens card: two commits, `2a036ba9` to `b5512441`. `checks.sh`
  passed in full on `b5512441`, 24 minutes. Its smoke job, tests run 3346 (id 42828817063), passed every step from
  13:54 to 13:59 UTC, the enhanced recovery block among them. #100 merged with a merge commit, `88d8970f`, at 13:59
  UTC, and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3347 (id
  42829627449), which passed every suite and the type check over every module (13:59 to 14:19 UTC), its ETL suite in 8
  minutes (14:01 to 14:09 UTC).
- *2026-11-10, #101:* #99's CI record, the tests rows' store hashes in the golden parcels as #98 rebuilt the store,
  and the oil and water builders and the QA readers under the type check, with the Water Quality Portal's two builders
  under the network rule: three commits, `66ef5e1f` to `20e7a428`. `checks.sh` passed in full on `20e7a428`, 21
  minutes; its first run, on the same commit, stopped after 21 minutes at the land records suite, whose OCR checks ran
  out of time while a scratch run loaded the machine (the suite passes in 3 seconds alone). Its smoke job, tests run
  3348 (id 42838316448), passed every step from 14:51 to 14:57 UTC, the network-rule block among them. #101 merged
  with a merge commit, `1e544edb`, at 14:58 UTC, and the session's branch restarted from it. The push that merged it
  ran the full job on `main`, run 3349 (id 42839526321), which passed every suite and the type check over every module
  (14:58 to 15:18 UTC), its ETL suite in 6 minutes (15:00 to 15:06 UTC).
- *2026-11-10, #102:* #100's CI record and the carbon storage line with its store, two commits, `4d3cfffa` to
  `63a63a13`. `checks.sh` passed in full on `63a63a13`, 22 minutes, runner parity running the earthquakes probe. Its
  smoke job, tests run 3350 (id 42847850144), passed every step from 15:46 to 15:52 UTC. #102 merged with a merge
  commit, `690131a6`, at 15:53 UTC, and the session's branch restarted from it. The push that merged it ran the full
  job on `main`, run 3351 (id 42848965721), which passed every suite and the type check over every module (15:53 to
  16:12 UTC), its ETL suite in 8 minutes (15:55 to 16:02 UTC).
- *2026-11-10, #103:* #101's CI record, the storage and brine mining line, and the line linter with the three wordings
  it found, three commits, `b431081c` to `ec9e9be5`. `checks.sh` passed in full on `ec9e9be5`, 23 minutes, runner
  parity running the texnet probe. Its smoke job, tests run 3352 (id 42857872371), passed every step from 16:46 to
  16:51 UTC. #103 merged with a merge commit, `f51b2a36`, at 16:53 UTC, and the session's branch restarted from it.
  The push that merged it ran the full job on `main`, run 3353 (id 42859090502), which passed every suite and the type
  check over every module (16:53 to 17:13 UTC), its ETL suite in 8 minutes (16:55 to 17:03 UTC).
- *2026-11-10, #104:* #102's CI record and the line linter over every line, with the eight wordings it found across
  Texas, two commits, `6c67b153` to `ecdaa2e1`. `checks.sh` passed in full on `ecdaa2e1`, 23 minutes, runner parity
  running earthquakes. Its smoke job, tests run 3355 (id 42866639981), passed every step from 17:36 to 17:43 UTC. #104
  merged with a merge commit, `1553f3db`, at 17:43 UTC, and the session's branch restarted from it. The push that
  merged it ran the full job on `main`, run 3356 (id 42867742415), which passed every suite and the type check over
  every module (17:43 to 18:01 UTC), its ETL suite in 7 minutes (17:44 to 17:52 UTC).
- *2026-11-10, #105:* the check-in of 11-10, Tuesday's seven refresh merges, `f84dc0c3` to `2d3aae76`, then #103's CI
  record and the check-in itself, `36d8ec5e` and `103899f3`. `checks.sh` passed in full on `103899f3`, 16 minutes,
  runner parity with nothing to run. Its smoke job, tests run 3357 (id 42879723563), passed every step from 18:53 to
  18:59 UTC. #105 merged with a merge commit, `5ef04c8e`, at 18:59 UTC, and the session's branch restarted from it.
  The push that merged it ran the full job on `main`, run 3358 (id 42880704891), which passed every suite and the type
  check over every module (18:59 to 19:20 UTC), its ETL suite in 9 minutes (19:01 to 19:09 UTC).
- *2026-11-10, #106:* the GLO's easement schedule for fiscal year 2027 and a district's counties by one rule, with
  #104's CI record and the earthquake slot's note, `6037054b` to `62cb251a`. `checks.sh` passed in full on `62cb251a`,
  16 minutes. Its smoke job, tests run 3359 (id 42890461958), passed every step from 19:57 to 20:02 UTC. #106 merged
  with a merge commit, `c03d9ab2`, at 20:06 UTC, and the session's branch restarted from it. The push that merged it
  ran the full job on `main`, run 3360 (id 42891908012), which passed every suite and the type check over every module
  (20:06 to 20:24 UTC), its ETL suite in 8 minutes (20:07 to 20:15 UTC).
- *2026-11-10, #109:* the districts' enabling laws on the groundwater line, with #105's CI record, `c03d9ab2` to
  `ca68b43d`. `checks.sh` passed in full on `ca68b43d`, 21 minutes. Its smoke job, tests run 3361 (id 42907525354),
  passed every step from 21:41 to 21:47 UTC. #109 merged with a merge commit, `0f82fb88`, at 22:00 UTC, and the
  session's branch restarted from it. The push that merged it ran the full job on `main`, run 3362 (id 42910398121),
  which passed every suite and the type check over every module (22:00 to 22:21 UTC), its ETL suite in 8 minutes
  (22:02 to 22:10 UTC).
- *2026-11-11, #110:* production by reporting entity month by month, the wells store counting a lease once and the
  enabling law settling a district's edge, with #106's CI record, `0f82fb88` to `bb241b5c`. `checks.sh` passed in full
  on `bb241b5c`, 21 minutes. Its smoke job, tests run 3363 (id 42933000548), passed every step from 00:39 to 00:44
  UTC. #110 merged with a merge commit, `313b49e7`, at 00:46 UTC, and the session's branch restarted from it. The push
  that merged it ran the full job on `main`, run 3364 (id 42933987836), which passed every suite and the type check
  over every module (00:46 to 01:06 UTC), its ETL suite in 8 minutes (00:48 to 00:56 UTC).
- *2026-11-11, #111:* where each month's oil and gas went, the operators by P-5 number and EIA's prices for context,
  with #109's and #110's CI records and two sentences of the operators' account made exact, `e4a4e926` to `8bf04e21`.
  `checks.sh` passed in full on `8bf04e21`, 21 minutes. Its smoke job, tests run 3365 (id 42942968518), passed every
  step from 02:00 to 02:05 UTC. #111 merged with a merge commit, `9cae1467`, at 02:08 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3366 (id 42943960336), which passed every
  suite and the type check over every module (02:08 to 02:26 UTC), its ETL suite in seven and a half minutes (02:10 to
  02:17 UTC).
- *2026-11-11, #112:* production by county, the county or counties a lease's wells are in and its split between them
  as RRC's estimate, with #111's CI record, `6eb2a5c1` to `976a2b97`. `checks.sh` passed in full on `976a2b97`, 21
  minutes. Its smoke job, tests run 3367 (id 42951278356), passed every step from 03:13 to 03:20 UTC. #112 merged with
  a merge commit, `2a516403`, at 03:20 UTC, and the session's branch restarted from it. With it the statewide layers
  Ethan set as the bar for the Martin County proof of concept are on `main`. The push that merged it ran the full job
  on `main`, run 3368 (id 42952149205), which passed every suite and the type check over every module (03:20 to 03:40
  UTC), its ETL suite in eight and a quarter minutes (03:22 to 03:30 UTC).
- *2026-11-11, #113:* Santa Rita's creating act of 1989, read by hand from its bill file, with #112's CI record,
  `d3e5aac6` to `fd698f6c`. `checks.sh` passed in full on `fd698f6c`, 20 minutes. Its smoke job, tests run 3369 (id
  42959159210), passed every step from 04:25 to 04:31 UTC. #113 merged with a merge commit, `e676760e`, at 04:33 UTC,
  and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3370 (id
  42960042457), which passed every suite and the type check over every module (04:33 to 04:50 UTC), its ETL suite in
  just under seven minutes (04:35 to 04:42 UTC).
- *2026-11-11, #114:* a reporting entity's dossier under the roadmap's ten questions, and Martin County's five cases
  held to RRC's rows a second time, with nothing else in it, `01adb754`. `checks.sh` passed in full on `01adb754`, 24
  minutes. Its smoke job, tests run 3371 (id 42964515643), passed every step from 05:15 to 05:20 UTC. #114 merged with
  a merge commit, `b00e0c44`, at 05:21 UTC, and the session's branch restarted from it. With it the first piece of the
  Martin County proof of concept is on `main`. The push that merged it ran the full job on `main`, run 3372 (id
  42965185687), which passed every suite and the type check over every module (05:21 to 05:39 UTC), its ETL suite in
  just over seven and a half minutes (05:22 to 05:30 UTC).
- *2026-11-11, #115:* from a tract's polygon to the well bores that touch it and one dossier for each entity, and a
  row with nothing on record said as a finding, with #113's and #114's CI records, `65ef026c` to `e926457d`.
  `checks.sh` passed in full on `e926457d`, 22 minutes. Its smoke job, tests run 3373 (id 42971516002), passed every
  step from 06:18 to 06:24 UTC. #115 merged with a merge commit, `2021f988`, at 06:24 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3374 (id 42972218968), which passed every
  suite and the type check over every module (06:24 to 06:43 UTC), its ETL suite in just over eight minutes (06:26 to
  06:34 UTC).
- *2026-11-11, #116:* an entity's own drilling permits in its dossier, by API number, `317f74e1`. `checks.sh` passed
  in full on `317f74e1`, 26 minutes. Its smoke job, tests run 3375 (id 42977262197), passed every step from 07:08 to
  07:13 UTC. #116 merged with a merge commit, `98d49a58`, at 07:15 UTC, and the session's branch restarted from it.
  The push that merged it ran the full job on `main`, run 3376 (id 42978235809), which passed every suite and the type
  check over every module (07:16 to 07:37 UTC), its ETL suite in just over nine minutes (07:17 to 07:26 UTC).
- *2026-11-11, #117:* each well bore's dates in date order and the twelve months to an entity's last filed month
  against the twelve before, in its dossier, with #115's CI record, `59c16fe9` to `132f3fed`. `checks.sh` passed in
  full on `132f3fed`, 23 minutes. Its smoke job, tests run 3377 (id 42985313358), passed every step from 08:13 to
  08:20 UTC. #117 merged with a merge commit, `f5504f2d`, at 08:20 UTC, and the session's branch restarted from it.
  The push that merged it ran the full job on `main`, run 3378 (id 42986230748), which passed every suite and the type
  check over every module (08:20 to 08:43 UTC), its ETL suite in ten and a half minutes (08:22 to 08:32 UTC).
- *2026-11-11, #118:* the wells store rebuilt as `oil-wells-5`, a lease's wells counted from both records and a well
  bore's own records kept, the dossier reading them, with #116's and #117's CI records, `c8b405f6` and `672bd488`.
  `checks.sh` passed in full on `672bd488`, 28 minutes. Its smoke job, tests run 3379 (id 43011993964), passed every
  step from 11:26 to 11:32 UTC. #118 merged with a merge commit, `3c6da2cd`, at 11:36 UTC, and the session's branch
  restarted from it. The push that merged it ran the full job on `main`, run 3380 (id 43013336187), which passed every
  suite and the type check over every module (11:36 to 11:57 UTC), its ETL suite in just under ten minutes (11:38 to
  11:48 UTC).
- *2026-11-11, #119:* the design read rebuilt as `design-read-4`, with a first year on file as a year, folds a block
  keeps, a fit of fixed length and curves with their band, the `offset_design` line reading it, with #118's CI record,
  `5a45aad3` and `fbf8800e`. `checks.sh` passed in full on `fbf8800e`, 32 minutes. Its smoke job, tests run 3381 (id
  43037801842), passed every step from 14:22 to 14:27 UTC. #119 merged with a merge commit, `4e20b8d3`, at 14:27 UTC,
  and the session's branch restarted from it. The push that merged it ran the full job on `main`, run 3382 (id
  43038716295), which failed twice at one step, in no suite: the step that installs tesseract and poppler for the
  delivered-archive suite could not resolve Ubuntu's package host on the runner (`azure.archive.ubuntu.com`). Every
  suite before that step passed both times: from 14:27 to 14:54 UTC, its ETL suite in just over nine minutes (14:30 to
  14:39 UTC), and run again from 14:59 to 15:27 UTC, its ETL suite in just under eleven (15:01 to 15:12 UTC). The
  delivered-archive suite did not start, and the tenancy suite, the portal browser smoke and the type check after it
  did not run. `checks.sh` had run the tenancy suite and the browser smoke on `fbf8800e`, and the smoke job the type
  check.
- *2026-11-11, #120:* the dossier's like-for-like comparison asking the design read's first-year test of the well and
  of each of its like, each count said, `774b59e3`. `checks.sh` passed in full on `774b59e3`, 30 minutes. Its smoke
  job, tests run 3383 (id 43052956676), passed every step from 15:54 to 16:00 UTC. #120 merged with a merge commit,
  `c3a2f780`, at 16:02 UTC, and the session's branch restarted from it. The push that merged it ran the full job on
  `main`, run 3384 (id 43054335024), which failed at the step #119's had, the runner still unable to resolve Ubuntu's
  package host, and passed every suite before it (16:02 to 16:30 UTC, its ETL suite in just over ten minutes, 16:04 to
  16:14 UTC). GitHub's status page showed no incident at 15:30 UTC, and Ubuntu's Azure mirror answered one request
  from this session with a 503 at 16:32 UTC. The delivered-archive suite passes here on the tree #120 merged, with
  tesseract 5.3.4 and poppler 24.02.0, the versions the runner's install names. `checks.sh` had run the tenancy suite
  and the browser smoke on `774b59e3`, and the smoke job the type check. The full job on `main` is to be run again
  once the mirror answers.
- *2026-11-11, #121:* the wells store rebuilt as `oil-wells-6`, summing only the months RRC flags as filed and keeping
  how many of a first twelve months are filed and produced, the `oil_wells` line saying them, with #119's and #120's
  CI records, `2dd3dd2d` and `99c3a932`. `checks.sh` passed in full on `99c3a932`, 31 minutes. Its smoke job, tests
  run 3386 (id 43071430385), passed every step from 17:46 to 17:53 UTC. #121 merged with a merge commit, `a6627217`,
  at 17:54 UTC, and the session's branch restarted from it. The full job had passed by then: the nightly run of 11-11,
  due at 09:23 UTC, started at 17:16 on #120's merge, `c3a2f780` (run 3385, id 43066461721), and passed every suite
  and the type check by 17:39, its ETL suite in just over eleven minutes (17:17 to 17:28 UTC). It is the first full
  job to pass since #119 merged: the step that had failed three times installed its packages and ran the
  delivered-archive suite in 21 seconds, and the tenancy suite, the browser smoke and the type check ran after it, so
  the full job has run on the tree #120 merged, as its record said it would. The push that merged #121 ran the full
  job again, run 3387 (id 43072648393), which passed every suite and the type check (17:54 to 18:17 UTC), its ETL
  suite in just under eleven minutes (17:56 to 18:06 UTC), on a tree that holds #119's and #120's changes with #121's.
  Ubuntu's Azure mirror answered a request from this session with a 200 at 17:54 UTC, where a 503 at 16:32.
- *2026-11-11, #122:* the oilfield lens says what a district's enabling law says of oilfield water, a fact of the
  district in the part it bears on, for 31 of the 82 districts with a chapter, with #121's CI record, `f5e64498` and
  `f46db1a7`. `checks.sh` passed in full on `f46db1a7`, 28 minutes. Its smoke job, tests run 3388 (id 43088635874),
  passed every step from 19:35 to 19:43 UTC, its checkout taking over three minutes (19:35:39 to 19:38:52). #122
  merged with a merge commit, `04074702`, at 19:45 UTC, and the session's branch restarted from it. The push that
  merged it ran the full job, run 3389 (id 43090188770), which passed every suite and the type check (19:45 to 20:07
  UTC), its ETL suite in just under eleven minutes (19:47 to 19:58 UTC).
- *2026-11-11, #123:* the check-in of 2026-11-11 and every scheduled builder under the network rule, with #122's CI
  record, `2c8b3595`, `0a0aea2c` and `ab57a735`. `checks.sh` passed in full on `ab57a735`, 26 minutes, its parity
  stage finding all 19 refresh sources passed against their live servers that day. Its smoke job, tests run 3390 (id
  43120807714), passed every step from 23:34 to 23:39 UTC. #123 merged with a merge commit, `8fa8543b`, at 23:40 UTC,
  and the session's branch went on from it. The push that merged it ran the full job, run 3391 (id 43121573336), which
  passed every suite and the type check (23:40 UTC to 00:03 UTC on 2026-11-12), its ETL suite in just under eleven
  minutes (23:41 to 23:52 UTC). tceq was dispatched on `main` at the merge: refresh run 62 (id 43121589729) passed,
  its refresh step from 23:42 to 23:48 UTC, and opened #124. Issue #108, which run 60's failure had opened, was
  closed.
- *2026-11-12, #125:* the register importer under a floor of three, Barton Springs/EACD's order, rules and fees for
  fiscal year 2027, the dossier at its wells' point, every district's fee site looked at again, a fee schedule dated
  by the day it takes effect, #123's CI record and the highway builder's line in the run guide: `7a4816f8`,
  `881aa217`, `909b7b8e`, `a8d8ef7d`, `b34d5787`, `d4c5d150`, `3e2f1fe4` and `cb42e95d`. A first run of `checks.sh`,
  on `3e2f1fe4`, passed its runner-parity stage, which ran earthquakes, the one source the changes reach, against its
  live server; the map build suite after it stopped the run, because `build_highways.py` had no line in
  `platform/RUN.md`, which `cb42e95d` adds. `checks.sh` then passed in full on `cb42e95d`, 25 minutes, its parity
  stage finding that pass kept. Its smoke job, tests run 3392 (id 43146513180), passed every step from 03:11 to 03:17
  UTC. #125 merged with a merge commit, `37d606fc`, at 03:18 UTC, and the session's branch went on from it. The push
  that merged it ran the full job, run 3393 (id 43147292719), which passed every suite and the type check (03:18 to
  03:40 UTC), its ETL suite in just over eleven minutes (03:20 to 03:31 UTC).
- *2026-11-12, #126:* one robots.txt rule for every crawler, read the standard's way, with the scheduled change check
  asking first, and #125's CI record: `69a6ce5c` and `829d1b5e`. `checks.sh` passed in full on `829d1b5e`, 31 minutes,
  its runner-parity stage running the two sources the change reaches against their live servers: rulebooks in 207
  seconds and sra in 126, both passing. Its smoke job, tests run 3394 (id 43155108444), passed every step from 04:29
  to 04:36 UTC. #126 merged with a merge commit, `286ad82e`, at 04:36 UTC, and the session's branch went on from it.
  The push that merged it ran the full job, run 3395 (id 43155920397), which passed every suite and the type check
  (04:36 to 05:00 UTC), its ETL suite from 04:38 to 04:50 UTC.
- *2026-11-12, #127:* the district crawlers a person runs on the robots.txt rule, a rate its schedule ends left out of
  the clause, the rainfall and DFC tracking builders under both rules, the Markdown exporter in the repository, and
  #126's CI record: `5c09f797`, `5a8e8eca`, `631988a3`, `9ebbf357` and `a79de7d6`. `checks.sh` passed in full on
  `a79de7d6`, 30 minutes, its runner-parity stage running the two sources the changes reach against their live
  servers: rulebooks in 250 seconds and sra in 112, both passing. Its smoke job, tests run 3396 (id 43162293635),
  passed every step from 05:34 to 05:40 UTC. #127 merged with a merge commit, `80cbffe4`, at 05:40 UTC, and the
  session's branch went on from it. The push that merged it ran the full job, run 3397 (id 43162990577), which passed
  every suite and the type check (05:40 to 06:03 UTC), its ETL suite from 05:42 to 05:54 UTC.
- *2026-11-12, #128:* one bore's own by its lease's other bores' plugging, in both stores; a dossier's elevations; and
  #127's CI record: `e83d6873`, `927e61a8` and `cbedf5f8`. `checks.sh` passed in full on `cbedf5f8`, 35 minutes, its
  runner-parity stage running the one source the changes reach against its live server: earthquakes in 175 seconds,
  passing. Its smoke job, tests run 3398 (id 43186422914), passed every step from 08:51 to 08:57 UTC. #128 merged with
  a merge commit, `91646bb7`, at 09:00 UTC, and the session's branch went on from it. The push that merged it ran the
  full job, run 3399 (id 43187719459), which passed every suite and the type check (09:01 to 09:26 UTC), its ETL suite
  from 09:02 to 09:15 UTC.
- *2026-11-12, #129:* one bore's own from a month in both stores, neither rule past the bore's own plugging, and
  #128's CI record: `f072b5a0` and `d227f399`. `checks.sh` passed in full on `d227f399`, 35 minutes, its runner-parity
  stage running the one source the changes reach against its live server: earthquakes in 175 seconds, passing. Its
  smoke job, tests run 3400 (id 43213236315), passed every step from 11:55 to 12:01 UTC. #129 merged with a merge
  commit, `5deeecb9`, at 12:01 UTC, and the session's branch went on from it. The push that merged it ran the full
  job, run 3401 (id 43214203226), which passed every suite and the type check (12:01 to 12:21 UTC), its ETL suite from
  12:03 to 12:13 UTC.
- *2026-11-12, #130:* the plugs on file against the usable-water depth, in the protection-depths store and the
  usable-water row, #129's CI record and a correction of the store's size: `d7360850`, `e92dd829` and `7d8412fa`.
  `checks.sh` passed in full on `7d8412fa`, 40 minutes, its runner-parity stage running the one source the changes
  reach against its live server: earthquakes in 190 seconds, passing. Its smoke job, tests run 3402 (id 43235285863),
  passed every step from 14:15 to 14:21 UTC. #130 merged with a merge commit, `0f2901bd`, at 14:24 UTC, and the
  session's branch went on from it. The push that merged it ran the full job, run 3403 (id 43236881340), which passed
  every suite and the type check (14:24 to 14:52 UTC), its ETL suite from 14:26 to 14:41 UTC.
- *2026-11-12, #131:* plugged bores by their own records in the protection-depths store, a dossier's plugs against the
  usable-water depth, and #130's CI record: `1a5d0a0b` and `409bf743`. `checks.sh` passed in full on `409bf743`, 46
  minutes, its runner-parity stage running the one source the changes reach against its live server: earthquakes in
  201 seconds, passing. A first run of the land had been stopped by the session's limit on a background command,
  before it committed, and was run again in full. Its smoke job, tests run 3404 (id 43263533183), passed every step
  from 16:53 to 17:02 UTC. #131 merged with a merge commit, `e2b0a962`, at 17:03 UTC, and the session's branch went on
  from it. The push that merged it ran the full job, run 3405 (id 43265307309), which passed every suite and the type
  check (17:03 to 17:30 UTC), its ETL suite from 17:05 to 17:20 UTC.
- *2026-11-12, #132:* two of the W-3's flags, a state-funded plugging number and non-drillable material left in the
  hole, in the plugs table, the plugs clause and the dossier, and #131's CI record: `77da2583` and `169786b1`.
  `checks.sh` passed in full on `169786b1`, 37 minutes; its runner-parity stage found that the one source the changes
  reach, earthquakes, had passed against its live server at 18:46 UTC with the same files, in the run before it (148
  seconds), and did not run it again. Two runs had stopped short before it: the first at the parity stage, for lack of
  disk space, after which scratch copies were removed, and the second, after its parity stage had passed, when the
  session's container restarted. Its smoke job, tests run 3407 (id 43291358951), passed every step from 19:33 to 19:40
  UTC. #132 merged with a merge commit, `e5f67069`, at 19:49 UTC, and the session's branch went on from it. The push
  that merged it ran the full job, run 3408 (id 43294155871), from 19:49 to 20:20 UTC: every suite passed, its ETL
  suite from 19:51 to 20:08 UTC, and the type check, the job's last step, was cancelled at 20:20 when the job reached
  the workflow's limit of 30 minutes. The same tree's type check had passed in the smoke job and in `checks.sh`.
  Raising the limit is Ethan's ("Still to do").
- *2026-11-12, #133:* each plugged bore's plugs against the protection letters' depth too, beside its W-3's own, with
  the line linter's reading of "1 reports"; the combined CA file removed when its process ends; and #132's CI record
  with the check-in of 2026-11-12: `94e6cb92`, `b5cd8d08` and `5de0fc92`. `checks.sh` passed in full on `5de0fc92`, 63
  minutes; its runner-parity stage ran the one source the changes reach, TWDB, whose builders load the changed module,
  against TWDB's live servers: it passed in 1,225 seconds (638 to 687 at the four earlier runs whose logs are kept),
  with no required file missing and the same three optional files missing as at each of them. Its smoke job, tests run
  3409 (id 43312403902), passed every step from 21:39 to 21:45 UTC. #133 merged with a merge commit, `e12adabd`, at
  21:48 UTC, and the session's branch went on from it. The push that merged it ran the full job, run 3410 (id
  43313796879), from 21:48 to 22:17 UTC: every suite and the type check passed, its ETL suite from 21:49 to 22:06 UTC.
  The job took 29.2 minutes of the workflow's 30 ("Still to do").
- *2026-11-12, #134:* each bore with no surface hole placed at its own position in the Full Wellbore file, before its
  bottom spot, and #133's CI record: `1bbafc8f` and `1b3f2ff4`. `checks.sh` passed in full on `1b3f2ff4`, 41 minutes;
  its runner-parity stage found that the changes reach only the refresh's derived step, which every source runs alike,
  and ran earthquakes, the source it runs to exercise that step, against its live server: it passed in 177 seconds.
  Its smoke job, tests run 3411 (id 43331942006), passed every step from 23:48 to 23:54 UTC. #134 merged with a merge
  commit, `8bf03426`, at 23:54 UTC, and the session's branch went on from it. The push that merged it ran the full
  job, run 3412 (id 43332782584), from 23:54 to 00:25 UTC on 2026-11-13: every suite passed, its ETL suite from 23:57
  to 00:14 UTC after a checkout of 2 minutes 13 seconds, and the type check, the job's last step, was cancelled at
  00:25 when the job reached the workflow's limit of 30 minutes, as on #132's merge. The same tree's type check had
  passed in the smoke job and in `checks.sh` ("Still to do").
- *2026-11-13, #135:* the ETL suite in less time (the collector's thresholds raised at its head, the protection-depths
  store read a table at a time, the funnel's place lists read once a process) and #134's CI record: `f538bb64` and
  `3959fe4d`. `checks.sh` passed in full on `3959fe4d`, 27 minutes against 41 on #134's head; its runner-parity stage
  found that the changes reach only the refresh's derived step and ran earthquakes against its live server: it passed
  in 191 seconds. Its smoke job, tests run 3413 (id 43348830443), passed every step from 01:59 to 02:08 UTC. #135
  merged with a merge commit, `962aca0a`, at 02:11 UTC, and the session's branch went on from it. The push that merged
  it ran the full job, run 3414 (id 43350357422), from 02:11 to 02:32 UTC: every suite and the type check passed, in
  21.4 minutes of the workflow's 30, against 27.6 to 30 on the runs of 2026-11-12. Its ETL suite took 10.1 minutes,
  against 16.7 to 17.0, and its portal suite 2.5 against about 4, the funnel's place lists now read once.
- *2026-11-13, #136:* the collector's thresholds raised in the portal, presentation and tenancy suites, and #135's CI
  record: `3671df37` and `bd1ffc65`. `checks.sh` passed in full on `bd1ffc65`, 24 minutes; its runner-parity stage
  found no builder, builder module, refresh driver or requirements change, and had nothing to run. Its smoke job,
  tests run 3415 (id 43356210374), passed every step from 03:02 to 03:08 UTC. #136 merged with a merge commit,
  `fc843a4f`, at 03:09 UTC, and the session's branch went on from it. The push that merged it ran the full job, run
  3416 (id 43357092821), from 03:09 to 03:32 UTC: every suite and the type check passed, in 22.4 minutes; its ETL
  suite took 11.0 minutes, its portal suite 2.4 against 2.5 in run 3414, its tenancy suite 0.7 against 0.9 and its
  presentation suite 1.0 against 1.1. The job ran a minute longer than run 3414's all the same: on this runner the ETL
  suite, which #136 does not touch, took 0.9 minutes more and the app smoke 41 seconds more.
- *2026-11-13, #137:* San Patricio County GCD's first sheet, saved and hashed, and #136's CI record: `217bd999` and
  `a074af8d`. `checks.sh` passed in full on `a074af8d`, 21 minutes; its runner-parity stage found no builder, builder
  module, refresh driver or requirements change, and had nothing to run. Its smoke job, tests run 3417 (id
  43362580073), passed every step from 03:59 to 04:06 UTC. #137 merged with a merge commit, `6c51f18a`, at 04:06 UTC,
  and the session's branch went on from it. The push that merged it ran the full job, run 3418 (id 43363345260), from
  04:06 to 04:26 UTC: every suite and the type check passed, in 19.5 minutes, 2.9 fewer than run 3416's though #137
  changed no code. On this runner its ETL suite took 9.6 minutes against 11.0, its portal suite 2.0 against 2.4, its
  presentation suite 0.9 against 1.0 and its tenancy suite 39 seconds; the checkout took 1.7 minutes.
- *2026-11-13, #138:* Central Texas GCD's and Plum Creek CD's registers, a zero adding nothing to a used sum, and
  #137's CI record: `17d01c3d` and `b9d601ba`. `checks.sh` passed in full on `b9d601ba`, 22 minutes; its runner-parity
  stage found no builder, builder module, refresh driver or requirements change, and had nothing to run. Its smoke
  job, tests run 3419 (id 43370724226), passed every step from 05:14 to 05:19 UTC. #138 merged with a merge commit,
  `6fd961b5`, at 05:22 UTC, and the session's branch went on from it. The push that merged it ran the full job, run
  3420 (id 43371632939), from 05:22 to 05:38 UTC: every suite and the type check passed, in 15.9 minutes against 19.5
  in run 3418; its ETL suite took 8.0 minutes against 9.6, its portal suite 1.6 against 2.0, its presentation suite
  0.7 against 0.9 and its tenancy suite 31 seconds against 39; the checkout took 1.1 minutes.
- *2026-11-13, #139:* the W-3's usable-water zones, read against the plugs at each zone's base, and #138's CI record:
  `494149a4` and `db8397d2`. `checks.sh` passed in full on `db8397d2`, 29 minutes; its runner-parity stage found one
  refresh source the changes reach, earthquakes, whose refresh runs the protection-depths builder, and ran it as the
  runner would: it passed in 199 seconds. Its smoke job, tests run 3421 (id 43381697130), passed every step from 06:52
  to 06:57 UTC. #139 merged with a merge commit, `b7a56a7c`, at 07:00 UTC, and the session's branch went on from it.
  The push that merged it ran the full job, run 3422 (id 43382600051), from 07:00 to 07:19 UTC: every suite and the
  type check passed, in 19.2 minutes against 15.9 in run 3420; its ETL suite, which gained #139's block, took 10.0
  minutes against 8.0, its portal suite 2.0 against 1.6, its presentation suite 0.8 against 0.7 and its tenancy suite
  37 seconds against 31; the checkout took 1.2 minutes.
- *2026-11-13, #140:* each bore's H-15 base of usable water, on the usable-water row and in the dossier, and #139's CI
  record: `36d63b81` and `da49f233`. `checks.sh` passed in full on `da49f233`, 23 minutes; its runner-parity stage
  found one refresh source the changes reach, earthquakes, whose refresh runs the protection-depths builder, and ran
  it as the runner would: it passed in 158 seconds. Its smoke job, tests run 3423 (id 43396268862), passed every step
  from 08:49 to 08:55 UTC. #140 merged with a merge commit, `96fc8d24`, at 08:59 UTC, and the session's branch went on
  from it. The push that merged it ran the full job, run 3424 (id 43397571457), from 08:59 to 09:24 UTC: every suite
  and the type check passed, in 24.9 minutes against 19.2 in run 3422, 5.1 of the workflow's 30 to spare. Every step
  ran slower on this runner: the checkout took 2.4 minutes against 1.2, the ETL suite, which gained #140's block, 12.5
  against 10.0, the portal suite 2.5 against 2.0, the presentation suite 1.0 against 0.8, the tenancy suite 47 seconds
  against 37 and the type check 1.8 minutes against 1.4.
- *2026-11-13, #141:* the inactive bores near a parcel by their H-15 status, the gap inventory's last full build,
  Permian Basin UWCD's rules on oilfield water, and #140's CI record: `7be268b6`, `85544d30`, `17d23f4e` and
  `03e2ea04`. `checks.sh` passed in full on `03e2ea04` at its second run, 20 minutes (16:57 to 17:17 UTC). The first
  (16:29 to 16:55) failed four OCR checks in the land-records suite on the reader's per-page time limit while heavy
  scratch work ran beside it; its runner-parity stage had run the one refresh source the changes reach, earthquakes,
  as the runner would, and it passed at 16:46, so the second run took that pass, its files the same. Its smoke job,
  tests run 3426 (id 43471401960), passed every step from 17:18 to 17:25 UTC. #141 merged with a merge commit,
  `e9517197`, at 17:26 UTC, and the session's branch went on from it. The push that merged it ran the full job, run
  3427 (id 43472760674), from 17:26 to 17:46 UTC: every suite and the type check passed, in 19.9 minutes against 24.9
  in run 3424. Every step ran faster on this runner: the checkout took 1.2 minutes against 2.4, the ETL suite, which
  gained #141's blocks, 10.8 against 12.5, the portal suite 2.0 against 2.5, the presentation suite 0.8 against 1.0,
  the tenancy suite 38 seconds against 47 and the type check 1.3 minutes against 1.8.
- *2026-11-13, #142:* the catalogue probe with no user name, the crawlers' page labels, the request queue's guard on a
  sent letter, Gateway GCD's rules on oilfield water, the check-in of 2026-11-13, the register importer's fourth version
  with Hemphill County UWCD's register, and #141's CI record: `65eace06`, `10dfdff2`, `1e129061`, `c9879356`,
  `2c4351a7`, `07634783` and `f2f00285`. `checks.sh` passed in full on `f2f00285`, 23 minutes (19:05 to 19:29 UTC); its
  runner-parity stage found no refresh builder, builder module, refresh driver or requirements change, and ran nothing.
  Its smoke job, tests run 3428 (id 43492894044), passed every step from 19:30 to 19:36 UTC. #142 merged with a merge
  commit, `4819a0be`, at 19:37 UTC, and the session's branch went on from it. The push that merged it ran the full job,
  run 3429 (id 43494016248), from 19:37 to 20:02 UTC: every suite and the type check passed, in 24.8 minutes against
  19.9 in run 3427. The checkout took 1.1 minutes against 1.2, and every other step ran slower on this runner, as run
  3424's did at 24.9: the ETL suite, which gained six blocks, 12.3 against 10.8, the portal suite 2.4 against 2.0, the
  presentation suite 0.9 against 0.8, the tenancy suite 42 seconds against 38 and the type check 1.6 minutes against
  1.3.
- *2026-11-13, #144:* the reclaimed-water record as sent, Texana GCD's rules on oilfield water, Brazos Valley GCD's site
  the day after its export-fee hearing, and #142's CI record: `92ec3ec0`, `175311e6`, `23b66caf` and `a297ee95`.
  `checks.sh` passed in full on `a297ee95`, 27 minutes (20:25 to 20:53 UTC); its runner-parity stage ran the one refresh
  source the changes reach, earthquakes, as the runner would, and it passed. Its smoke job, tests run 3430 (id
  43505746421), passed every step from 20:53 to 21:00 UTC. #144 merged with a merge commit, `10c1d31a`, at 21:00 UTC,
  and the session's branch went on from it. The push that merged it ran the full job, run 3431 (id 43506756678), from
  21:00 to 21:22 UTC: every suite and the type check passed, in 21.7 minutes against 24.8 in run 3429. The checkout took
  1.6 minutes against 1.1, and the rest ran faster or level on this runner: the ETL suite, which gained one block, 11.9
  against 12.3, the portal suite 2.0 against 2.4, the presentation suite 0.9 as before, the tenancy suite 38 seconds
  against 42 and the type check 1.4 minutes against 1.6.
- *2026-11-13, #145:* Victoria County GCD's rules on oilfield water, production water read again across the blocks,
  Northern Trinity GCD's rules on oilfield water, and #144's CI record: `6ea2b424`, `96a1f9fa`, `cf1163c7` and
  `5f649e49`. `checks.sh` passed in full on `5f649e49`, 20 minutes (21:46 to 22:07 UTC); its runner-parity stage found
  no refresh builder, builder module, refresh driver or requirements change, and ran nothing. Its smoke job, tests run
  3432 (id 43516710276), passed every step from 22:08 to 22:13 UTC. #145 merged with a merge commit, `e1b22560`, at
  22:13 UTC, and the session's branch went on from it. The push that merged it ran the full job, run 3433 (id
  43517497897), from 22:13 to 22:33 UTC: every suite and the type check passed, in 19.4 minutes against 21.7 in run
  3431. Every step ran faster on this runner: the checkout 1.1 minutes against 1.6, the ETL suite, which gained three
  blocks, 10.7 against 11.9, the portal suite 1.6 against 2.0, the presentation suite 0.7 against 0.9, the tenancy
  suite 35 seconds against 38 and the type check 1.1 minutes against 1.4.
- *2026-11-13, #146:* Guadalupe County GCD's rules on oilfield water, San Patricio County GCD's rules on oilfield
  water, and #145's CI record: `c496a8df`, `e9d7dcb8` and `f1839873`. `checks.sh` passed in full on `f1839873`, 19
  minutes (23:05 to 23:25 UTC); its runner-parity stage found no refresh builder, builder module, refresh driver or
  requirements change, and ran nothing. Its smoke job, tests run 3434 (id 43527131259), passed every step from 23:26
  to 23:33 UTC. #146 merged with a merge commit, `72f7cb4f`, at 23:36 UTC, and the session's branch went on from it.
  The push that merged it ran the full job, run 3435 (id 43528326798), from 23:36 to 23:55 UTC: every suite and the
  type check passed, in 19.3 minutes against 19.4 in run 3433. The checkout took 1.4 minutes against 1.1, and the ETL
  suite, which gained two blocks, 10.2 against 10.7. The presentation suite held at 44 seconds, the portal suite at 99
  against 98, the tenancy suite at 34 against 35 and the type check at 69 against 68.
- *2026-11-14, #147:* Refugio GCD's, Kenedy County GCD's, Prairielands GCD's, Garza County UWCD's and Hemphill County
  UWCD's rules on oilfield water, and #146's CI record: `363c8758`, `cfd7a69d`, `fdd9eab5`, `5a6152bf`, `89ff18d3` and
  `97d3349a`. `checks.sh` passed in full on `97d3349a`, 18 minutes (01:24 to 01:42 UTC); its runner-parity stage found
  no refresh builder, builder module, refresh driver or requirements change, and ran nothing. Its smoke job, tests run
  3436 (id 43542386517), passed every step from 01:44 to 01:50 UTC. #147 merged with a merge commit, `31df53f3`, at
  01:58 UTC, and the session's branch went on from it. The push that merged it ran the full job, run 3437 (id
  43543629115), from 01:58 to 02:22 UTC: every suite and the type check passed, in 23.9 minutes against 19.3 in run
  3435. The checkout took 1.3 minutes against 1.4, while the suites and the type check the record follows all ran
  slower on this runner: the ETL suite, which gained five blocks, 13.3 against 10.2, the presentation suite 57 seconds
  against 44, the portal suite 138 against 99, the tenancy suite 44 against 34 and the type check 90 against 69. The
  job ended 6.1 minutes inside its 30-minute limit.
- *2026-11-14, #148:* Medina County GCD's, Wes-Tex GCD's, Sterling County UWCD's, Clear Fork GCD's and Plateau
  UWC&SD's rules on oilfield water, Duval County's rules question as sent and answered, and #147's CI record:
  `2844d5e5`, `eec41cfe`, `ff781386`, `cbe38371`, `05261a36`, `458772a9` and `f434b55b`. `checks.sh` passed in full on
  `f434b55b`, 18 minutes (03:50 to 04:09 UTC); its runner-parity stage found no refresh builder, builder module,
  refresh driver or requirements change, and ran nothing. Its smoke job, tests run 3438 (id 43555343163), passed every
  step from 04:10 to 04:16 UTC. #148 merged with a merge commit, `bb849736`, at 04:17 UTC, and the session's branch
  went on from it. The push that merged it ran the full job, run 3439 (id 43555936877), from 04:17 to 04:41 UTC: every
  suite and the type check passed, in 23.9 minutes, as run 3437 did. The checkout took 1.5 minutes against 1.3, the
  ETL suite, five blocks larger, 13.2 against 13.3, the presentation suite 56 seconds against 57, the portal suite 143
  against 138, the tenancy suite 43 against 44 and the type check 97 against 90. The job ended 6.1 minutes inside its
  30-minute limit.
- *2026-11-14, #149:* Coke County UWCD's, Middle Trinity GCD's, Real-Edwards C and R District's, Red River GCD's,
  Corpus Christi ASRCD's, Calhoun County GCD's, Menard County UWD's, Hickory UWCD No. 1's, Mesquite GCD's, Presidio
  County UWCD's, Southern Trinity GCD's, Saratoga UWCD's, Uvalde County UWCD's, Clearwater UWCD's, Kinney County
  GCD's, Barton Springs/Edwards Aquifer CD's, Headwaters GCD's and Hudspeth County UWCD No. 1's rules on oilfield
  water, and #148's CI record: `a0357108`, `3e611100`, `d4dfed75`, `f61e625b`, `171b37f6`, `f9934d0e`, `ca542c54`,
  `bb875d66`, `c150e77d`, `ae83cbeb`, `f58cf5d8`, `4ebf13a1`, `f87c113c`, `fa04611f`, `cea472df`, `0fd549ec`,
  `6f902df7`, `04ff16cb` and `c2d20e16`. `checks.sh` passed in full on `c2d20e16`, 20 minutes (11:00 to 11:21 UTC);
  its runner-parity stage found no refresh builder, builder module, refresh driver or requirements change, and ran
  nothing. Its smoke job, tests run 3441 (id 43589839475), passed every step from 11:24 to 11:29 UTC. #149 merged with
  a merge commit, `e8f198bd`, at 11:29 UTC, and the session's branch went on from it. The push that merged it ran the
  full job, run 3442 (id 43590290293), from 11:29 to 11:55 UTC: every suite and the type check passed, in 25.4
  minutes, against run 3439's 23.9. The checkout took 1.0 minutes against 1.5, the ETL suite, eighteen blocks larger,
  14.4 against 13.2, the presentation suite 58 seconds against 56, the portal suite 145 against 143, the tenancy suite
  43 against 43 and the type check 100 against 97. The job ended 4.6 minutes inside its 30-minute limit.
- *2026-11-14, #150:* Central Texas GCD's, Cow Creek GCD's, Hill Country UWCD's, Blanco-Pedernales GCD's, Trinity Glen
  Rose GCD's, Southwestern Travis County GCD's and Comal Trinity GCD's rules on oilfield water, four districts' county
  lines from their own law, and #149's CI record: `bc5203f8`, `8832fa4f`, `38d51b95`, `0fe01324`, `9138b7fa`,
  `86574522`, `da793d82`, `e2d68ba7` and `23d48f67`. `checks.sh` passed in full on `23d48f67`, 22 minutes (15:11 to
  15:33 UTC); its runner-parity stage found no refresh builder, builder module, refresh driver or requirements change,
  and ran nothing. Its smoke job, tests run 3443 (id 43610983996), passed every step from 15:35 to 15:40 UTC. #150
  merged with a merge commit, `eb6a298d`, at 15:41 UTC, and the session's branch went on from it. The push that merged
  it ran the full job, run 3444 (id 43611514655), from 15:41 to 16:02 UTC: every suite and the type check passed, in
  20.7 minutes, against run 3442's 25.4. The checkout took 1.4 minutes against 1.0, the ETL suite, seven blocks
  larger, 12.0 against 14.4, the presentation suite 45 seconds against 58, the portal suite 100 against 145, the
  tenancy suite 34 against 43 and the type check 67 against 100. The job ended 9.3 minutes inside its 30-minute limit.
- *2026-11-14, #151:* the fee documents no one had read, read by a person (twelve scans and two Word documents),
  Kinney County GCD's ceiling put on its water use fee, and #150's CI record: `bf2fde51`, `3702edd2` and `0fd74759`.
  `checks.sh` passed in full on `0fd74759`, 38 minutes (16:58 to 17:37 UTC); its runner-parity stage ran one source,
  climate, because the first commit changes `build_water_county_coverage.py`, which climate's builders import, and it
  passed in 801 seconds. Its smoke job, tests run 3445 (id 43622167626), passed every step from 17:38 to 17:43 UTC.
  #151 merged with a merge commit, `70b59dc8`, at 17:44 UTC, and the session's branch went on from it. The push that
  merged it ran the full job, run 3446 (id 43622735109), from 17:44 to 18:05 UTC: every suite and the type check
  passed, in 20.8 minutes, against run 3444's 20.7. The checkout took 1.3 minutes against 1.4, the ETL suite, two
  blocks larger, 12.2 against 12.0, and the type check 69 seconds against 67. The presentation, portal and tenancy
  suites took 45, 100 and 34 seconds, as in run 3444. The job ended 9.2 minutes inside its 30-minute limit.
- *2026-11-14, #152:* Martin County's work resumed, in the guides and the oilfield doc, fifty-two modules off the type
  check's pending list, and #151's CI record: `cd01b6b6`, `56510bc3`, `5be34c94` and `5869af3d`. `checks.sh` passed in
  full on `5869af3d`, 23 minutes (18:56 to 19:19 UTC), on its second run; its runner-parity stage found no builder,
  builder module, refresh driver or requirements change since the branch's last push, and ran nothing. Its first run
  stopped at the portal suite: a scratch tree's copy of another module had been written through a link over
  `platform/etl/districtregisters.py`, which was put back from HEAD, and nothing was pushed from that run. Its smoke
  job, tests run 3447 (id 43631522793), passed every step from 19:20 to 19:25 UTC. #152 merged with a merge commit,
  `839f3a69`, at 19:26 UTC, and the session's branch went on from it. The push that merged it ran the full job, run
  3448 (id 43632062857), from 19:26 to 19:46 UTC: every suite and the type check passed, in 19.9 minutes, against run
  3446's 20.8. The checkout took 1.2 minutes against 1.3, the ETL suite, with no block added, 12.3 against 12.2, the
  presentation suite 41 seconds against 45, the portal suite 92 against 100, the tenancy suite 33 against 34 and the
  type check 55 against 69. The job ended 10.1 minutes inside its 30-minute limit.
- *2026-11-14, #153:* thirty-one more modules off the type check's pending list, in three commits, and #152's CI
  record: `7ddbc68e`, `b13b268e`, `88bdd0b2` and `395fa158`. `checks.sh` passed in full on `395fa158`, 23 minutes
  (20:18 to 20:41 UTC); its runner-parity stage found no builder, builder module, refresh driver or requirements
  change since the branch's last push, and ran nothing. Its smoke job, tests run 3449 (id 43638862771), passed every
  step from 20:41 to 20:47 UTC. #153 merged with a merge commit, `24d15cfc`, at 20:47 UTC, and the session's branch
  went on from it. The push that merged it ran the full job, run 3450 (id 43639364763), from 20:47 to 21:09 UTC: every
  suite and the type check passed, in 22.3 minutes, against run 3448's 19.9. The checkout took 1.4 minutes against
  1.2, the ETL suite, with no block added, 12.8 against 12.3, the presentation suite 48 seconds against 41, the portal
  suite 110 against 92, the tenancy suite 37 against 33 and the type check 73 against 55. The job ended 7.7 minutes
  inside its 30-minute limit.

## Round 9, step 80: every point store at its source's precision (2026-11-02)

**The rule** (round 9's standing rule): every point store that a ring or a nearest distance is measured on keeps its
source's published precision. `platform/bulk/positions.py` holds it:
- `keep()` keeps a coordinate's decimals up to eight (about a millimetre); a ninth, which only a converted or computed
  coordinate carries, rounds at the eighth.
- Integer stores keep degrees × 10⁸, and say so in the meta (`position_scale`). Their readers take the scale from the
  meta, and 10⁵ where a store predates it, in int64 and float64.
- `Tally` counts the decimals each coordinate came with (`decimals_published` in the meta).

**The list.** Every point store a ring or a nearest distance is measured on, found by scanning every store's
coordinates (`data/water`, the well-point store and the GWDB tables) and every builder's rounding:

| Store | Builder (refresh job) | What the source gives | Before | Now |
|---|---|---|---|---|
| `rrc_api_locations.json` | `build_rrc_api_locations.py` (rrc) | RRC's GIS viewer, layers 9 and 1: eight decimals for 871 of 998 latitudes | 10⁵ | 10⁸, version 2 |
| `surface_casing.json.gz` | `build_surface_casing.py` (rrc) | the wellbore store's and the viewer's points | 10⁵ | 10⁸, version 2 |
| `orphan_wells.json.gz` | `build_orphan_wells.py` (rrc) | the list's points moved from NAD27, or RRC's for the 312 placed by API number | 10⁵ | 10⁸, version 2 |
| `uic_wells.json.gz` | `build_uic.py` (rrc) | RRC-UIC (givw-z9t4): eight decimals for 100,157 of 119,856 located | five | as published, version 2 |
| `disposal_wells.json` | `build_disposal.py` (rrc) | RRC's viewer, layers 4 and 3, asked for eight decimals | five | eight, version 2 |
| `rrc_waste_sites.json` | `build_rrc_waste_sites.py` (rrc) | RRC's viewer, layer 36 | five | eight, version 2 |
| `fracfocus_tx.json.gz` | `build_fracfocus.py` (by hand) | its own points were already kept to eight (round 8); a job placed by API number takes the API stores' points | five for placed jobs | eight |
| `texnet_injection.json.gz` | `build_texnet_injection.py` (texnet) | TexNet's well layer: six decimals for 342 wells, seven or eight for 704 | six | as published |
| `desal_plants.json` | `build_desal_plants.py` (by hand) | TWDB's desalination layer: the geometry two decimals, its Latitude and Longitude fields six | two (the geometry) | six (the fields) |
| `desal_supply.json` | `build_desal_supply.py` (swp) | the same fields | five | six |
| `swqm_stations.json` | `build_swqm_stations.py` (by hand) | TCEQ's monitoring stations, asked for eight | five | eight |
| `subsidence.json`, stations | `build_subsidence.py` (by hand) | the stations layer: the geometry five decimals (eight at three stations), its attributes three | three (the attributes) | five (the geometry) |
| `gw_contamination.json` | `build_gw_contamination.py` (tceq-quality) | TCEQ's two case layers, asked for eight | five | as given: six to eight for most |
| `outfalls.json` | `build_outfalls.py` (tceq-quality) | TCEQ's outfalls layer, asked for eight | five | eight |
| `oilfield_supply_wells.json.gz` | `build_oilfield_supply_wells.py` (sdr) | TWDB WellReports' LatitudeDD and LongitudeDD: six decimals for 35,778 of 40,982 reports | five | six |
| `district_aquifer_atlas.json`, points | `build_district_aquifer_atlas.py` (by hand) | the districts' layers | six | as given (six) |
| `district_drilling_permits.json` | `build_district_production_units.py` (by hand) | North Plains GCD's permit layer | six | as given (to eight) |
| `produced_water_chem.json.gz` | `build_produced_water_chem.py` (by hand) | USGS's NPWGD v3.0 workbook: three decimals for 7,525 of 18,844 samples, four for 6,467, longer for 2,569 | four (rounded with every number) | as published, to eight |
| `subsidence_wells.json` | `build_subsidence_wells.py` (by hand) | the two districts' printed coordinates, as published; the geometry where a row prints none | six for the geometry | eight (3 of 17,980 moved) |
| `bracs.json`, `bracs_geology.json` | `build_bracs.py`, `build_bracs_gis.py` (bracs) | TWDB's BRACS tables: six decimals for 80,818 of the location table's 188,982 coordinates and more for 74,421; the GIS files' fields carry eleven | five | to eight: rebuilt on 2026-11-02 once this week's bracs refresh (PR #26), built before the change, had merged; the eight rows re-read (below) |

Already at their sources' precision before this step: the wellbore store and FracFocus's own points (round 8, step
73), the earthquakes (round 7, step 62), the GWDB tables (six or seven decimals, as TWDB's export gives them) and the
well-point store (six, as WellReports publishes them). The gauges, springs and their statistics, the reservoirs and the
Water Quality Portal's stations carry their sources' coordinates unrounded. The district water levels convert positions
their sources print in seconds to the hundredth (0.01″, about 0.3 m) and keep six decimals, finer than that.

**Still on fewer decimals, each with its reason:**
- **GHCN's precipitation stations, four decimals.** The station file publishes four (its F9.4 columns); the store
  keeps them as published.
- **TCEQ's public water system sources (`pws_sources.json`, `pws_source_wells.json`), five decimals, the build of
  2026-09-18 kept.** The rebuild asked for eight decimals and found the layer changed since September: 26,134 wells
  under 10,169 systems (18,595 under 6,207 then), its status codes A 14,286, I 11,331, P 452 and 64 blank, with no `O`
  left (O, P, A, E, C, T and D before). The layer publishes no domain saying what the codes mean. The readers count `O`
  as operational (`pwswells.py`) and gloss `A` as abandoned (`build_pws_source_wells.py`), so with the new layer every
  active well would read as abandoned and none as operational. Both stores were put back as committed, and
  `build_pws_sources.py` now stops on a status code outside the ones its readers know, keeping the store on disk (test
  added). The codes' meanings are a question for TCEQ or the layer's documentation before the next build; the stores are
  next due on 2027-03-17.
- **The district well registers (`district_well_registers.json.gz`), six decimals, within about 5.5 cm of the
  source's point.** The builder rounded each layer's geometry to six; it now keeps eight. The rebuild stopped before
  writing: Prairielands GCD's consultant-published layer on ArcGIS Online, public when the registers were read on
  2026-09-22, now answers "Token Required" (its register on Halff's server still answers, 3,518 rows). A layer behind a
  token isn't worked around, so the store of 2026-09-22 stays, and whether to read Prairielands from the Halff layer
  alone is a question for the next build.
- **Not point stores, so outside the rule:** the impaired waters (lines and areas TCEQ's service gives at four decimals
  and generalised by up to 0.0005°, about 50 m, before a distance is measured to them: its own question), the
  evaporation quadrangles, the district atlas's contours, the production units' polygons and the subsidence areas.

**Outside the water data.** The platform's other point layers round in their own builders: bridges, crossings, dams,
enforcement sites, freight, interchanges and obstacles at six decimals; generators, traffic counts, mineral sites and historic
places at five; severe-weather reports at three; and the map tiles at five. The rule here is the water work's; they are
left for a round that takes them up.

**Other changes the rebuilds brought:**
- North Plains GCD's layers, read again: 5,685 production units (5,707 on 2026-09-22) and 20,044 permits (20,006), a
  status "Board" new among them. The ETL suite held the September counts; it now holds each to the layer's own.
- FracFocus's rebuild left out `--downloaded` and dated the download by the zip's file time in UTC, 2026-10-30 02:43. It
  was rebuilt with the stated 2026-10-29, and the builder now keeps the date the store gives when the bytes are the same
  ones (the sha256 in its meta).
- A builder that names a local `keep` (the BRACS and district builders) imports the helper as `keep_place`; the BRACS
  builder had crashed on it in the ETL suite.

**The golden rows.** The rebuilds made 104 rows stale, eight each of thirteen rows. Each was re-read at its source with
its reader, against the rows as the new stores render them:

| Row | Reader | Result |
|---|---|---|
| `usable_water_bound` | `casing_check.py` | every count, median, range and nearest shoe agrees at the six parcels with wells; Pecos and Kendall silent |
| `disposal_wells` | `viewer_check.py` | every nearest point, API number and ring count agrees; Yoakum's 138 and 440 hold with 22 wells near a ring's edge |
| `orphan_wells` | `orphan_golden_check.py` | the nearest well, its months, the rings, the W-3s and the county counts agree |
| `oil_gas_wellbores` | `wellbores_check.py` | 8 of 8 |
| `frac_activity` | `fracfocus_check.py`, `rrc_loc_check.py` | every figure agrees at the seven parcels with jobs; the 78 jobs placed by API number lie 0.00 m from RRC's positions |
| `commercial_waste_sites` | `waste_sites_check.py` | 8 of 8 |
| `swd_screen` | `swd_screen_check.py` | 8 of 8 |
| `produced_water_chemistry` | `pw_chemistry_check.py` | 8 of 8 |
| `daily_injection` | `daily_injection_check.py` | 8 of 8, the months since the window among them (step 81) |
| `desal_plant` | `desal_check.py` | 8 of 8 |
| `oilfield_water_quality` | `water_quality_check.py` | 8 of 8 |
| `oilfield_demand` | `demand_check.py` | 8 of 8 |
| `oilfield_supply_wells` | `sdr_check.py`, and TWDB's layer read for the nearest | every SDR figure agrees; Orla's nearest report moved from 815 m to 814 m |

- **One fact moved:** Orla's nearest oilfield supply report lies 814.16 m from the centroid at the six decimals TWDB
  publishes, and 814.57 m at the five the store kept, which the row gave as 815 m. The fact is rewritten with a dated note.
- The other rows changed their read dates and, for the TexNet rows, gained step 81's months.
- All 256 hand-checked facts in those rows are still in them. Every stale row rendered exactly as the text its reader
  agreed with, and `goldenparcels.py --write` then `--check` give 136 rows as checked by hand, none stale.

**How the readers were run.** A reader compares its phrases with the row text the golden file holds, which is the text
as last written. Run on the golden file itself, the readers matched the old text; the TexNet rows' new months went
unread at first, and so did a fault in them (step 81). Each reader was therefore run again on a copy of the golden file
holding the rows as the new stores render them, and that is the run the table records.

**BRACS, after the weekly batch (2026-11-02, evening).** Once #26 had merged (step 78), the bracs job's builds ran here
on the eight-decimal builders, as `platform/refresh.sh` runs them, from a fresh download of TWDB's release (the same
2025-01-27 database, 126,941,515 bytes) and of the GIS files:
- `bracs.json` holds the same 8,269 wells, with all 1,435 GWDB marks read from the GWDB table, which was rebuilt here
  from TWDB's download of 2026-10-31 first, the one #31 brings. Its positions are TWDB's own, to eight decimals.
- `bracs_geology.json` holds the same 86,724 wells, 106,959 stratigraphic and 456,126 lithologic picks, 49,101
  calculated and 4,173 measured analyses, and its meta now says the coordinates are kept as TWDB's files give them.
- `bgpz.json` came out byte for byte #26's: the zones are polygons, outside this step.
- The builders need `access-parser`, an sdist that Debian's system setuptools cannot build. It ran in the virtualenv
  made from `requirements.txt` alone for the parity runs, as on the runner.
- The eight brackish-band rows, re-read on a copy of the golden file holding the rows as the rebuilt stores render them:
  `brackish_check.py` (the GIS release) and `brackish_zones_check.py` (the Access database) each agree 8 of 8. Five
  rows' words moved, in their read date only (2026-10-30 to 2026-11-02): no distance, count or zone moved with the
  eighth decimal.

## Round 9, step 81: TexNet's months since the window (2026-11-02)

**What the row says now.** Beside the twelve complete months, the full months since, each marked incomplete with its
share of TexNet's wells in. At Orla:

> for August 2025 to July 2026, 11 reported, 10 with a volume, 30,606,647 bbl in all; for the months since, reported so
> far, not complete and in no total: August 2026 3,639,810 bbl (94% of TexNet's wells in), September 2026 3,030,530 bbl
> (87% of TexNet's wells in), October 2026 0 bbl (10% of TexNet's wells in)

The source note adds "and the months since as reported so far, kept out of every total and the comparison with the
permit". The window's statistics, the nearest well's and the comparison with the permit read only the window.

**The store** (`texnet_injection.json.gz`, version 3), read 2026-11-02:
- `after_window` gives each month: the wells reporting, how many of them also reported in July (the window's last
  month), that share, and the barrels of the wells the store lists, with the rows of wells TexNet's layer doesn't list
  counted apart.
- Each well carries `so_far_bbl`, its barrels for each month.

| Month | Share of July's wells in | Barrels, listed wells | Barrels, wells not listed |
|---|---:|---:|---:|
| August 2026 | 94.0% | 154,792,077 | 2,229,908 |
| September 2026 | 86.9% | 141,916,859 | 5,216,182 |
| October 2026 | 10.1% | 15,024,378 | 0 |

**Re-read exactly: TexNet's own row dates.**
- TexNet stamps each daily row with the date it was added (`DateRowAdded`, a date: each weekday's batch carries its
  day; 1,798 rows were added on 2026-11-02, none in the window).
- The builder counts only the rows added before the day after its read (`rows_added_before` in the meta) on every
  daily-row query.
- The reader takes the read date from the row ("summarized on TexNet's server, read 2026-11-02") and counts the same
  rows, so a re-read gets the row's figures exactly whenever it runs.
- Until then the reader gave a live figure at or above the row's as the row's, since reports only arrive. That would
  have passed the fault below; fed that row now, the reader disagrees.

**The fault the re-read caught.** The first build summed each well's barrels and then dropped them: `so_far_bbl` was
not among the store's fields. Every golden parcel's months read 0 bbl. The fix:
- the field is in the store;
- each month's total is the sum of its listed wells', and the ETL suite holds the two equal;
- the suite also holds every daily-row query of a build to the cut-off.

The golden check and the reader phrase the months identically (the ETL suite tests the clause word for word), and the
reader agrees at all eight parcels.

## Round 9, step 82: two checks that keep things from slipping (2026-11-02)

**`flow_stats.json` calls nothing of WaterServices.**
- `build_flow_stats.py` makes no network call. It reads `usgs_doy_stats.json.gz`, built by `build_usgs_doy_stats.py`
  from the Water Data OGC API's daily values through `usgs_waterdata.py` (round 7, step 63), plus the gauge and
  spring stores and its own previous build.
- Its site list, `usgs_statistics_periods.json`, is a record of the statistics periods WaterServices published while it
  answered. Its builder reads only the frozen copies the service built, and refuses any other.
- The store's meta names no WaterServices address, and the ETL suite checks that.
- Nothing has to move before 2027-01-15. The store is rebuilt by hand after `usgs_doy_stats.json.gz`, once a year as
  USGS approves a water year (`freshness.yaml`).

**The parity test on every change.**
- `platform/qa/parity_changed.py` finds the refresh sources a change reaches: the files changed since the branch's
  last push, committed or not, mapped to each source's builders as `refresh.sh` names them and followed import by
  import. `requirements.txt`, `refresh.sh`, `refresh_audit/` and `refresh_inputs.py` reach every source.
- It runs `runner_parity.run()` for each source reached, on a commit of the working tree made in a scratch index, with a
  virtualenv of `requirements.txt` alone and strace.
- A change that reaches only the derived step runs one quick source (earthquakes). One that reaches no builder returns
  at once.
- `checks.sh` runs its self-test and then the parity run, so it runs before every push.
- A source that passes is kept, with a hash of every file its run depends on (its builders and the modules they import,
  the derived step's, `requirements.txt`, the driver and its audit), in `~/.cache/acre-parity-passes.json`. A later run
  skips a source whose files hash the same and says so: the six sources here take 50 minutes, and a push of data alone,
  or of a change that leaves a source's files as they passed, needn't repeat them. `--seed` keeps the passes of an
  earlier run's results, hashed at the commit it tested.
- The full run, every source, is the daily check-in's on the 1st of each month (its item 6), with `--all`, which runs
  every source whatever is kept.

This round's change reached six sources. Each ran as round 8's table did (a sparse cone-mode worktree, a virtualenv of
`requirements.txt` alone, strace), on 2026-11-02:

| Source | Result | Minutes | Inputs held here, not on the runner (declared optional) |
|---|---|---:|---|
| bracs | pass (2nd) | 5.0 | the GWDB wells table |
| rrc | pass | 13.4 | the GWDB wells table |
| sdr | pass | 24.8 | the GWDB wells table, `data/water/raw` |
| swp | pass | 1.3 | the GWDB wells table |
| tceq-quality | pass | 0.9 | the GWDB wells table |
| texnet | pass | 2.7 | the GWDB wells table, `data/water/raw` |

No source started a program the runner lacks, and strace found nothing read that the inputs record doesn't name. The
first bracs run failed where the ETL suite had: the BRACS builder names a local `keep` (the wells it keeps), so its call
of the position helper read that name before it was set. It imports the helper as `keep_place` now, and the second run
passed. The six passes are kept, so `checks.sh` before this round's push ran none of them again.

## Round 10: the plan's decisions (approved 2026-11-02, run from 2026-11-04)

The round-10 plan (`oilfield-water-next-steps-10`) keeps rounds 5 to 9's approvals and adds:
- **The earthquake store's read time:** the reader sets aside events ComCat updated after it (step 85).
- **TCEQ's public water system status codes:** find their meaning in TCEQ's documentation, else draft a question for Ethan
  to send, and rebuild before 2027-03-17 (step 86).
- **Prairielands GCD:** keep the register of 2026-09-22 and write to the District with the other letters (steps 86 and 88).
- **The remaining permit-register letters:** send them, skipping any district whose register is read from a public source
  or that has answered. Ethan, or a session he is present in, sends (step 88).
- **The two water drafts (Southeast Texas GCD, North Texas GCD):** send them on the same terms (step 88).
- **Lost Pines' water levels:** a district store, dated and sourced, with no names (step 88).
- **Pyright on pull requests into main**, data-only refresh pull requests still skipping (step 87).
- **`refresh.sh`'s two old-branch lines:** fix them, and let the full parity run go (step 86).
- *Unchanged:* the deed quotes and orders, paying any bill, Martin County and the title tracer stay Ethan's.

## Round 10, step 84: Tuesday's check-in (done on 2026-11-03)

The plan's step 84 is the check-in of 2026-11-03, recorded in its own entries:
- run 3222 and the first nightly run (3223) under step 79 (item 5);
- #20 merged with its documents note, and #8 merged on run 36's store re-read within a minute ("Weekly refresh merges",
  2026-11-03);
- the Tuesday merge itself (#8, #20 and #35, through #36 into `main`);
- the mail (step 55's section, "The check-in of 2026-11-03").

#8 stayed open after that merge: GitHub's late run 37 (18:27 UTC) replaced its head, so it carries a store not yet re-read.
It goes with the next Tuesday batch (2026-11-10), read under step 85's rule.

## Round 10, step 85: the earthquake store's read time (2026-11-04)

**Why.** ComCat posts an event minutes to hours after its origin, and revises old events long after. A probe of ComCat's
`updatedafter` on 2026-11-04 found seven events within 110 km of Stanton updated in the two days before. One was a
2025 event (origin 2025-05-02) whose record was updated at 22:46 UTC on 2026-11-03, hours after run 36's store was read.
A re-read of a row against ComCat as it is now therefore met events the store could not have held. Under the merge rule
that held #8 back twice (Orla on 11-02, Stanton on 11-03).

**The store** (`build_seismicity.py`) now records in its meta:
- `read_at`: when its first window was asked for, in UTC to the second;
- `read_ended`: when its last window was read.

An event ComCat updated at or after `read_at` may be missing from the store, or held in an older form than ComCat's record
now. The store's `retrieved` date is `read_at`'s day in UTC.

**The reader** (`platform/qa/seismicity_check.py`) reads each row as of the store's read. After its two usual queries
(within 25 km, and M3 or more within 100 km), it asks ComCat for every event within 110 km updated since `read_at`,
deleted ones included (`updatedafter`, `includedeleted`, held to ComCat's own count like the others). Then:
- an event not updated since the read is counted as ComCat gives it now: nothing has changed it since;
- an event updated since that the store lacks is set aside. It was posted after the read, or (ComCat's record can't tell
  the two apart) revised then while the store missed it;
- an event updated since that the store holds is counted as the store holds it. That copy is the only record of what
  ComCat said at the read. It is listed beside ComCat's record now, as revised, deleted or unchanged.

Every event set aside or taken as held is listed under `after_read` in the reader's output, never counted as a difference.
A store without `read_at` (built before round 10), or a row rendered from a store read on another day, is read as ComCat is
now and says so (`read_at`: null). The reader also checks the disposal-well screen's earthquake clause (the count within
25 km and the largest) the same way, since that row reads the same store.

**The golden check and the merge rule** read it the same way:
- the re-read of stale earthquake rows is this reader, run whenever. The rule to re-read "within a minute of the build"
  is retired;
- the merge rule takes the reader's result as it stands: a row that agrees as of the read merges, and what `after_read`
  lists goes in the batch's entry as a note;
- `platform/qa/README.md` says so, and the daily check-in's procedure was changed to match.

**Shown by a test and a live run.**
- `seismicity_check.py --self-test`, now in `checks.sh`, runs the split on made-up events:
  - a late posting, a revision and a deletion after the read leave a row that was right at its read agreeing;
  - an event the store missed before the read still differs;
  - without a read time, the late posting differs, as at Stanton on 2026-11-03.
- Live, 2026-11-04: a store built here (not committed) was read from 15:44:51 to 15:45:28 UTC, 42,672 events. The rows
  were rendered from it on a copy of the golden file, and the reader at 15:46 found 14 of 14 rows agreeing (eight
  seismicity rows and six screen clauses), none listed.
- The first committed store with a read time comes with the next earthquake refresh, which runs on `main`'s builder.

## Round 10, step 86: two blocked stores, and refresh.sh (2026-11-04)

**TCEQ's public water system status codes: a question drafted for Ethan.**
- *What the layer says:* nothing. Its `OPSTAT` field carries no domain or description, and TCEQ's metadata for the same
  layers (as HARC mirrors it) defines it only as "Operational Status. Unique code defining the use status of every water
  source."
- *What TCEQ's other material says:*
  - The Drinking Water Watch glossary (a 12-page PDF of 2021-12-14, sha256 `e6af1a863bfd8a06…`) shows a facility's
    "Status/Reason" and "Availability" columns without defining the codes. It names PDWS@tceq.texas.gov for questions.
  - Drinking Water Watch has since been decommissioned in favour of the Drinking Water Viewer (`dwv.tceq.texas.gov`).
    The viewer's facility search lists status as Active (A), Inactive (I) and Proposed (P), the list it uses for water
    systems, and availability as Emergency, Interim, Other, Permanent and Seasonal.
  - The viewer's data service was not read.
- *So:* A, I and P probably mean active, inactive and proposed, but nothing ties the map layer's field to the viewer's
  status, and the old codes (O, P, A, E, C, T, D) were never documented either.
- *Today's counts:* Wells A 14,287, I 11,331, P 452 and 64 blank (26,134); Surface Intakes A 446 and I 115 (561).
- *The question:* asks what A, I, P and a blank mean now, and what the old codes meant. It is a Gmail draft to
  PDWS@tceq.texas.gov (`r-538247264614640473`) for Ethan to send; its text and the reasoning are in
  `records_requests/water/tceq_pws_status_codes_question.txt`. Sent at his word on 2026-11-04, 18:16 UTC (Gmail
  `1a1a7c6ef0897a3f`), naming the map service in words (step 88, "Sent on 2026-11-04").
- *Until it is answered:* the stores of 2026-09-18 stand, and `build_pws_sources.py` still refuses unknown codes. The
  rebuild, with the readers' glosses, follows the answer, before 2027-03-17.
- *Not read:* a "drinking water operational status codes" sheet on a General Land Office test host turned up in the
  search. It is not TCEQ's, and the proxy answered 502; it was not tried again.

**Prairielands GCD.** The register of 2026-09-22 is kept. The plan's reason holds only in part. What answers "Token
Required" is a consultant's 105-point subset on ArcGIS Online; the District's own register on Halff's server, 3,482
wells when read, still answers. Its letter (step 88) is narrowed to what neither layer carries: permitted volumes and
production.

**`refresh.sh`'s two lines.**
- Its default base, run by hand without `WORKING_BRANCH`, is `main`, as the workflow sets it.
- Its pull request body now says the diff is data and Markdown and starts no tests run, and that the stores reach `main`
  with the Tuesday batch, whose merge runs the full suites.
- The workflow's comment on how a refresh's stores reach CI says the same.
- `platform/qa/driver_cases.sh` relied on the old default, so its stand-in base branch is `main` too. All ten cases pass.
- *The full parity run:* the change reaches every source, so `parity_changed.py` ran all 19 (below, "Parity").

## Round 10, step 87: Pyright before the merge (2026-11-04)

- The type check's file list lives once, in `platform/pyright.sh` (45 files, `pyrightconfig.json`'s settings). Four
  callers run it:
  - `tests.yml`'s full job, on pushes to `main`, nightly and on demand;
  - its smoke job, on every pull request into `main` whose diff touches code (new);
  - `sh platform/checks.sh --pyright`;
  - the launch check.
- Until now the full job ran Pyright only on pushes to `main`, which is how the lens's type error from `dc2ab711` reached
  `main` unseen (round 9, run 3219).
- A refresh pull request, data and Markdown alone, starts no run and so no type check.
- Run here: 0 errors, 5 warnings (unresolved optional imports).
- *A type error fails it.* On a copy of the commit's Python files, a function planted in `platform/portal/app.py` that
  returns a string where it declares `int` made `pyright.sh` report 1 error and exit 1, which fails the smoke job's step
  and so the pull request. The copy without it: 0 errors, exit 0.
- The first pull request to run it was this round's, #38 (below). Its smoke job (tests run 41889797052, on
  `e6cf5cbf`) ran it at 18:46 UTC on 2026-11-04: 0 errors and 5 warnings, all of them imports of the optional PDF
  readers (`pypdf`, and PyMuPDF as `fitz` and `pymupdf`), which the smoke job doesn't install. The step passed in 23 s
  with Pyright's install, and the job with it.

## Round 10, step 88: letters, replies and Lost Pines (2026-11-04)

**The two water drafts.**
- *Southeast Texas GCD:* overtaken. Ethan answered the office's question himself on 2026-11-02 (23:20 UTC), and on 11-03
  it wrote that the three documents of 11-02 "are all of the docs we have related to your request". Nothing is left to
  send.
- *North Texas GCD:* Ethan sent the details on 11-02. On 11-03 the office asked for them on its own form. The form is
  filled, and the reply drafted in its thread (with a note to attach the PDF) was still unsent on 11-04.
- Both drafts were checked in Gmail on 11-04. The other three replies drafted on 11-03 (Colorado County, High Plains,
  South Plains) also wait for Ethan.

**Southeast Texas GCD's whole reply, in its block.**
- A block's `responses:` can now list the `documents` an office sent. Each is named as sent, rests on its sha256 in
  `reply_attachments.csv`, and keeps only the question it asks of such a well.
- The block carries both messages:
  - the answer of 11-02, "the only documents that apply to the governing of the wells used for fracking are attached",
    with its three documents;
  - the answer of 11-03, after Ethan's clarification.
- The three documents:
  - its exempt well registration form (February 2026), whose section for oil and gas companies asks "Will well be used
    for Fracking?";
  - its rules as amended November 9, 2023 (a copy whose hash differs from the one read by hand, not re-read);
  - Chapter 36 of the Water Code.
- The clause names them and quotes the form's question. Frac water stays SILENT in the rules, since a registration form
  is not a permit.
- The ETL suite holds both:
  - every document an office sent rests on a logged attachment;
  - the clause reads as above.
- No golden parcel lies in the District. The seven supply-well rows that read the rules file went stale by its hash and
  render word for word as before; `goldenparcels.py --write`, then `--check`: 136 rows, none stale.

**The permit-register letters: 36 ready, waiting for Ethan's word.**
- *Where they are:* `records_requests/water/to_send/2026-11-04/` holds each as it would go (n 35 to 70), with a README
  naming every recipient, the address's source and the letter's readiness.
- *Their log:* `registers_reply_log.csv` is ready, its sent dates empty. It is wired into:
  - `prepare_district_requests.py`, so a row counts once its sent date is filled;
  - `log_reply.py --log registers`.
- *Who:* round 6's count left 43 of the 64 drafted letters unsent.
  - Skipped, register held (8): Brush Country, Fort Bend Subsidence, Gonzales County, Harris-Galveston Subsidence,
    Hickory, Middle Trinity, Rusk County and Starr County. Each one's well register is read from its public layer.
  - Answered: none. Gmail holds no earlier thread with any of the 36, searched by each one's domain or address.
  - Added: Prairielands GCD, hand-prepared from the template's narrowed form.
  - As prepared: 16 ready, 3 narrowed, 4 without a website (TCEQ's list is the route), and 13 whose site refused or did
    not answer the reader in September. The queue's rule is that a person opens those once before sending; the letters
    ask for copies even where records are posted.
- *The texts:* each carries the three changes the 10-31 letters carried:
  - copies of the records themselves, even where posted;
  - delivery as e-mail attachments;
  - the sign-off filled in.
  None carries the frac-water item, since those districts were asked on 10-31.
- *Addresses:*
  - The sources are TCEQ's GCD contact list of 2026-06-12 (sha256 `153be4a7c670e2f4…`) and the districts' own sites,
    which were read for a general address where TCEQ's list gives a named person's.
  - Where only a named staff mailbox is published, the folder records only its domain. The full addresses stay outside
    the repository until the send.
  - San Patricio County GCD's own address is used, since TCEQ's list gives Live Oak UWCD's for it.
  - Medina County GCD's two general-manager addresses are To and Cc.
  - Garza County UWCD and Wes-Tex GCD are reached at county mailboxes, not the county clerks the deed-records campaign
    wrote to.
  - Red Sands GCD's listed contact is a mailbox at a law firm.
- *Sending:* nothing is sent. Once Ethan says so, each goes and is logged, and `pia_due.py --log` fills the due dates.

**Sent on 2026-11-04, at Ethan's word.** In the session that afternoon, Ethan wrote "send whatever needs to be sent".
What went, from his Gmail, by Claude Code:
- *The 36 permit-register letters,* 18:18 to 18:22 UTC. Gmail held no earlier thread with any of the 36, searched by
  each one's address just before sending, and none bounced.
  - Each copy as sent, with its Gmail message id, is in `records_requests/water/sent/2026-11-04/`; the README there has
    every id.
  - Each row of `registers_reply_log.csv` has its sent date, its id and its due date. `pia_due.py` gives 2026-11-19:
    ten business days, with Veterans Day not counted. The district letters say they were sent, and the request queue
    counts 56 of its 64 letters sent (Prairielands', hand-prepared, is outside it).
  - Two texts were tidied first, without changing what they ask for:
    - Blanco-Pedernales's read "no copy is needed: nothing: the well database's data route redirects to a login". It
      now says plainly that the viewer could not be read, and asks for the database export.
    - Prairielands' named its map page's address. The Gmail tool sends a link as a Google redirect, so the letter names
      the page in words.
- *TCEQ's question on the PWS status codes* (step 86), 18:16 UTC, Gmail `1a1a7c6ef0897a3f`. Its draft held the map
  service's address as a Google redirect link, which the tool wrote back however the body was given. So the question
  names the service in words: "the REST service Public/PWS/MapServer on TCEQ's gisweb server".
- *Five replies,* each in its office's thread:
  - Colorado County GCD (frac24 n=15): yes to its permit sheets for the years it has them, as they are.
  - High Plains UWCD No. 1 (n=18): its answers complete the request, and no call is needed.
  - South Plains UWCD (n=31): whether its answer covers the permit list and the reported production too.
  - Irion County WCD (oil_set n=7): yes to copies of the industrial-use permits it named.
  - Neches and Trinity Valleys GCD (frac24 n=26): whether it holds any record on frac-supply wells.
  Each is noted in its log with its Gmail id.
- *Not sent:*
  - North Texas GCD's reply of 11-03. It needs the filled form attached, and the Gmail tool takes an attachment only as
    its full contents, about 150,000 characters of encoding that one wrong character would spoil. The draft stays for
    Ethan, with its note to attach the PDF he has.
  - An older draft of Ethan's to a personal address (2026-10-28) that is not part of this work, left as it was.
  - Kinney County GCD's hand-written request, which round 10 keeps unsent.
  - No deed-records draft was pending. The county clerks' campaign stays in its quoting phase.

**Lost Pines' water levels, a district store.**
- *The source:* `build_district_water_levels.py --only lpgcd` reads `LPGCD_Water_Levels.csv` from the District's reply
  zip (frac24 n=23). The zip stays outside git, and is read only when its sha256 is the logged one. A checkout without it
  carries the committed rows.
- *What is kept:* every dated reading, with the source its note names as a class:
  - the District's own measurement, TWDB's, a well owner's, a water supply corporation's, a monitoring vendor's or a
    driller's report;
  - the note's own words are dropped, and so is the legacy well id, except its TWDB grid quadrangle.
- *The counts:*
  - The file's 6,303 rows give 4,742 readings at 1,230 wells, 1939–2026, in Bastrop, Burleson, Lee and Williamson.
  - 34 placeholder dates of 1900-01-01 are dropped, and 1,519 same-day repeats; 8 same-day conflicts keep the first.
  - 151 wells have two or more years. 3,585 readings name no source.
- *Every other district's rows are unchanged.* An `--only` rebuild now leaves the store's read date as the other sources'
  (2026-09-22) and records the rebuilt source under `rebuilt_alone`.
- *The district water-level line* reads it as field readings: "Lost Pines GCD's own measured well LP-…, … (the
  District's own file, received 2026-11-02)", with the wording that the readings come from the District's own, TWDB's,
  well owners' and others' measurements.
- *The registered-wells list* in the same reply is left alone, since the public layer is newer.
- *The gap inventory's district water-level row* reads 9,074 wells (7,844 before) in the same 57 counties.

**Derived files: the coverage comes before the gap inventory.** `build_water_gaps.py` reads `county_coverage.json`. So
the order after a store changes is:
1. the county coverage;
2. the gap inventory;
3. the freshness page.

Gaps first, as the merge procedure said, leaves the inventory a build behind; it did so here until it was run again. The
check-in's procedure now says coverage, gaps, freshness. A second pass of gaps and freshness changes nothing.

**The replies (step 65)** are read by the daily check-in, as before. Follow-ups are drafted from 2026-11-18.

**Kinney County GCD's** hand-written request for its monitor-well readings (2026-09-23) is also unsent. It is not on
round 10's list, so it stays as it is.

## Round 10: parity, checks and the pull request (2026-11-04)

**Parity.** Step 86's change to `refresh.sh` reaches every source, so `parity_changed.py` ran all 19 before the push,
each as GitHub's runner runs it: a fresh cone-mode worktree of a commit of the working tree, no git-ignored file, a
virtualenv of `requirements.txt` alone, and strace.
- The first run (from 16:14 UTC, on `cde553d1`) passed 18 sources. At 18:14 the session's two-hour limit on a
  background command stopped it during twdb.
- Run again at 18:15 (on `a382748e`), it skipped the 18 kept passes and passed twdb in 640 s.
- Neither commit differs from `b9b63a66` in a builder, the driver or the requirements: only in records, data, the
  golden file and the ETL suite.

| Source | Result | Minutes | Inputs held here, not on the runner (declared optional) |
|---|---|---:|---|
| bracs | pass | 4.3 | the GWDB wells table |
| climate | pass | 12.1 | the GWDB wells table |
| conditions | pass | 1.3 | the GWDB wells table |
| earthquakes | pass | 1.6 | the GWDB wells table, `data/water/raw` |
| epa | pass | 1.0 | the GWDB wells table, `data/water/raw` |
| gwdb | pass | 2.4 | `data/water/raw` |
| levels | pass | 19.7 | the GWDB wells table |
| npdes | pass | 1.3 | the GWDB wells table |
| plan-reviews | pass | 7.0 | the GWDB wells table |
| pws | pass | 0.9 | the GWDB wells table |
| rrc | pass | 12.6 | the GWDB wells table |
| rulebooks | pass | 1.4 | the GWDB wells table, `data/water/raw` |
| sdr | pass | 20.4 | the GWDB wells table, `data/water/raw` |
| sra | pass | 1.1 | the GWDB wells table |
| swp | pass | 1.2 | the GWDB wells table |
| tceq | pass | 12.1 | the GWDB wells table |
| tceq-quality | pass | 1.0 | the GWDB wells table |
| texnet | pass | 3.5 | the GWDB wells table, `data/water/raw` |
| twdb | pass | 10.7 | the GWDB wells table |

19 sources, 115.4 minutes in all.

No source started a program the runner lacks (tceq's `pdftotext` is on it), and strace found nothing read that the
inputs record doesn't name. No required input was missing, and nothing untracked was read. The 19 passes are kept, so
`checks.sh` before the push ran none of them again.

**Checks.** `checks.sh` passed before the push. Run while parity, the ETL suite and the other suites shared the
machine's four cores, the land records suite failed four of its five OCR checks on time: tesseract gets 120 s a page,
and the pages took longer ("not read: the page took longer than the reader allows"). Run alone, the suite passed in
3 s, all five OCR checks among them, and nothing heavy ran beside `checks.sh`.

**The pull request.** #38 took round 10 and the check-in of 2026-11-04 into `main`: six commits, ending at `e6cf5cbf`.
A pull request into `main` runs the smoke job alone; the full job is for pushes to `main`, the nightly run and
dispatches. The smoke job, tests run 41889797052, passed every step from 18:42 to 18:46 UTC. That included the golden
check (136 rows as checked by hand, none with a store refreshed since, none different) and Pyright, its first run on a
pull request (step 87, above). #38 merged with a merge commit, `938aad36`, at 18:48 UTC, and the session's branch
restarted from it. The push that merged it ran the full job on `main`, run 3229, which passed every suite and
Pyright (18:48 to 19:04 UTC).

## Neches and Trinity Valleys GCD's rules of 15 October 2026 (read 2026-11-05)

The District's office answered the records request's third part (records on frac-supply wells) on 2026-11-04 by
pointing to its new rules. They were read on 2026-11-05 from the District's rules page: "District Rules (as of October
15, 2026)", 99 pages (`District_Rules__as_of_October_15__2026_.pdf`, sha256 `6134c7b2…62c4`), with Resolution and Order
2026-001 (sha256 `2e81aa3e…9aea`) and the District's notice of 2026-10-16: "The Board adopted new District Rules as of
October 15, 2026 … The moratorium (Board Resolution 2026-1) has expired." The rules give themselves 15 October and the
office's e-mail says 19 October; the entry is recorded at 15 October.

- *The entry* in `district_rules.yaml` is re-encoded from them. The permit line is the statutory 25,000 gallons a day
  on ten acres or more, and 10,000 under ten with the spacing condition, where the 2024 rules had 36,000 with no tract
  condition. A new limited production permit lets a well on ten acres or more take 9,125,000 gallons a year (28.0
  acre-feet, 25,000 gallons a day for a year) on its registration, metered, reported and charged. Permits issued before
  15 October become Historic, and a cut to hold a desired future condition falls on the newer permits first. The
  production fee is set by Board resolution, no longer $0.03 in the rules, and from 2027 it is charged on the
  authorized amount rather than the metered one. Spacing scales with capacity: the greater of 50 feet or 1 foot per gpm
  to the property line, 2 feet per gpm to a well in the same aquifer. The voluntary-subdivision clause is gone, the
  moratorium of May 2026 has expired, and a drought chapter is new. The tests that pinned the 2024 figures are
  replaced by tests of these.
- *Its oilfield block* is read from the same document: the rig-supply well exempt on conditions (§ 5.401(a)(2), with
  three business days' notice of drilling under § 6.212), registration required, metering and reports for a well under
  an operating or a limited production permit, an exportation permit outside the cases § 5.301(b) excepts, and no
  short-term permit beyond the emergency authorization of § 5.601. Frac water stays SILENT, and water used in producing
  an oil or gas well is now SILENT too: the 2024 rules' "certain wells for hydrocarbon production" is gone. The office's
  answer of 11-04 is quoted after the rules in the clause (`responses:`).
- *Two other entries cited it:* Bee GCD's (the districts with a permit line above 25,000 are now Hemphill and Bee) and
  Glasscock GCD's (the voluntary-subdivision clause). Both are corrected.
- *How the change went unseen:* `source_check.py rulebooks` found the 2024 file unchanged (`same` in
  `source_checks.json`), because it still answers at its old address; the new rules came under a new file name. Only
  the office's reply showed them. The check hashes the file a block was read from and does not list the documents a
  district's rules page links, which is where the new file appeared.
- *Not changed here:* the rules crawler's stores (`district_rule_docs.json`, `district_rule_passages.json`,
  `district_oilfield_passages.json`) still hold the 2024 document and the June 2026 draft, so `district_fees.json` still
  reads $0.03 per 1,000 gallons from the 2024 rules, and `build_district_fees.py`'s hand-read note and its test name
  that document. They move with the crawler's next run, which needs the hand-read note rewritten from the new rules.
  Henderson County's record in `county_rules.yaml` still carries the 2024 rules, the June draft and the gate
  `NTVGCD_NONEXEMPT_MORATORIUM` (IN_FLUX, read 2026-09-04): the moratorium has ended, and the adopted small-tract
  exemption (10,000 gallons a day under ten acres) is not the 1,500 that record gives for the draft. That record feeds
  the scoring and is for the county-rules pass.

## The district boundaries from TCEQ (2026-11-06)

At Ethan's word in the session ("yes do the district boundary refresh"), `data/overlays/gcd.geojson` is TCEQ's own
groundwater conservation district layer, read live, in place of TWDB's November 2019 shapefile. TWDB's GIS page still
says its file is "current as of November 2019", and its source is TCEQ; TCEQ's layer
(`gisweb.tceq.texas.gov/arcgis/rest/services/Public/GCDs/MapServer/0`) records boundary changes to December 2025.

**The builder.** `platform/bulk/build_gcd_overlay.py` reads the layer under the network rule (`arcgis_pull.query`) in
pages of 25, checked against the layer's own count (101). The polygons are TCEQ's server's, in WGS 84, rounded to 5
decimals and never simplified, as the district layer has been stored since round 4. The property names are the 2019
file's, so no reader changes: TCEQ's `TCEQ_REGISTRY`, `ORIGIN_DESCRIPTION`, `ALPHAAUG2016` and `GCD_HOME` are written
as the DBF columns cut them, the two dates as YYYY-MM-DD, `WDDLINK` is kept, and OBJECTID, TRANS and the projected
areas are not. `build_overlays.py` no longer converts the 2019 shapefile, which would put the old boundaries back.
The file is 23.4 MB (9.6 MB before): High Plains UWCD's boundary alone is 574,255 vertices, a median 1.4 m apart over
2,239 km. A point test against it takes about 0.06 s.

**Names, and one successor.** Each district is matched to its 2019 record by district number, else by short name
(Lost Pines GCD and High Plains UWCD No. 1 share number 5448660 on both files).
- *Written differently, the same district:* Bandera County River Authority & Groundwater District (was "Ground Water"),
  Garza County Underground & Fresh Water CD (was Garza County UWCD), Harris-Galveston Subsidence District (was
  "Coastal"), and the long names of Colorado County GCD and Panola County GCD (now "Groundwater", as their own documents
  write them). Their 2019 names go in `FORMER_NAMES`, and `gcdnames.py` pairs them with the current ones, so a store
  keyed on an earlier name still finds the district.
- *A successor:* HB 5320 (89th Legislature, effective 2025-09-01) dissolved Starr County GCD, transferred its assets,
  liabilities and contracts to the Starr County Drainage District, renamed the Starr County Drainage and Groundwater
  Conservation District with the powers of Water Code chapter 36, and repealed its chapter of the Special District Local
  Laws Code (chapter 8803) but for two sections it moved to the successor's. TCEQ's layer carries the successor under the
  same district number, with a new enabling act and establishment date. A different enabling act is read as a different
  district: the dissolved one's names go in `SUCCEEDS` and never pair, so Starr County GCD's rules (read 2026-09-17,
  `district_rules.yaml`, now noting the dissolution) are not read as the successor's. The act says nothing of those
  rules. The successor publishes none under its own name: TWDB's directory lists no website for it and no plan newer
  than the dissolved district's of 2021 (the 2026 plan was due 2026-08-17), and a web search on 2026-11-06 found only the
  statute. Its permit-register letter, never sent (its well register is held from the public layer), now asks for them
  as item 3: the rules it applies, with their date, or the board's record of continuing the old ones
  (`prepare_district_requests.py` `RULES_ASKS`). Sending it is Ethan's decision. The rules entry's own note, which had
  read the two names as one authority, is corrected.
- *The groundwater line* says so: a Starr parcel reads "Starr County Drainage GCD permits wells · it succeeded Starr
  County GCD (SB 1848, 2007-11-06) under HB 5320 (2025-09-01), as TCEQ's district layer records; rules read under Starr
  County GCD's name are not read as Starr County Drainage GCD's, whose own rules have not been read here", and a parcel
  stamped before the change says its district was dissolved and who succeeded it, with none of the old district's
  clauses.
- *The oilfield clause* follows: `districtoilfield.record()` finds no block for a district `gcdnames` says was
  dissolved, so neither a parcel still stamped "Starr County GCD" nor one in the successor is told the dissolved
  district's oilfield rules, in the supply-wells line or the lens. The block stays in the rules file, and `render()`
  draws it on its own.
- *Two numbers filled:* Prairielands GCD (7146775) and Reeves County GCD (7239500) had none on the 2019 file. Terrell
  County GCD and Comal Trinity GCD have none on TCEQ's either.
- *TCEQ's home pages are unchecked.* TCEQ's GCD_HOME is kept as GCD_HOME_1, and nothing reads it. It names a site for 93
  districts, and two of those sites are another authority's:
  - Garza County Underground & Fresh Water CD → evergreenuwcd.org (Evergreen UWCD's);
  - Headwaters UWCD → hgsubsidence.org (the Harris-Galveston Subsidence District's).

  Where it does help, the directory and the rules file already use the districts' own sites. Crockett's rules page
  (crockettcountygcd.com) still posts only the rules of 2017-02-06, which are held. Culberson's (ccgwcd.org) posts the
  rules as amended through 2026-04-22, also held. Mid-East Texas GCD's address on the layer (mideasttexasgcd.com) did not
  answer. Corpus Christi ASRCD's (cctexas.com) redirects to the city's home page. Read 2026-11-06.

**What moved since 2019.** Measured polygon against polygon in Texas Albers, by district (87 of 101 moved less than
0.5 km² in all, which is vertex-level difference, not a boundary change):

| District | Change (km²) | Where | TCEQ's boundary note |
|---|---|---|---|
| High Plains UWCD No. 1 | +118.9 / −463.9 | Crosby −252.5, Floyd −89.9, Potter +7.4/−43.6, Deaf Smith +79.9/−31.4, Armstrong −21.0, Randall +5.6/−19.7 | 2022-11-02, "See Court Order Agreement No 110705-E-CV" |
| Panhandle GCD | +65.0 / −8.3 | Potter +43.6/−7.2, Armstrong +21.1 | the same court order agreement |
| Barton Springs/Edwards Aquifer CD | +0.1 / −32.3 | Hays | 2015-06-21, "See Hays Co. added by HB 3405" |
| Corpus Christi ASRCD | +21.4 / −0.1 | Nueces | 2025-11-06, "Added areas recorded motion dated Nov 6, 2025" |
| Sutton County UWCD | +7.2 / −0.1 | Sutton +6.4, Schleicher +0.7 | 2019-09-01 |
| Trinity Glen Rose GCD | +1.8 / −0.8 | Kendall +1.6, Comal −0.7 | 2025-12-17, "Added area in Fair Oaks Ranch, Comal & Kendall Co." |
| Cow Creek GCD | +0.5 / −1.6 | Kendall −1.6 | 2025-12-17, "Exclude City Fair Oaks" |
| Comal Trinity GCD | +0.8 / −1.3 | Comal | "Enclaved areas in Trinity-Glen Rose" |
| Blanco-Pedernales GCD | +1.0 | — | 2015-05-31 |

Five more moved 0.5 to 0.6 km² each, all of it along their edges: Gateway GCD, North Plains GCD, the Edwards Aquifer
Authority, Kenedy County GCD and Plum Creek CD. No county gained or lost half a square kilometre of any of them.

**What was rebuilt from it.**
- `gcd_counties.json`: every district's counties as before; the five renamed keys follow TCEQ's long names, each
  record names its earlier names, and 80 districts agree with the publisher's own county count (79 on the 2019 file).
  `dfc_2021.json`: the condition GMA 16 adopted for Starr County GCD lands on Starr County through its successor, said
  so; 38 district-only conditions from the crosswalk and 15 from the districts' plans, none unresolved, 146 counties.
- `gcd_directory.json` (TWDB's district pages, fetched again): every authority matched to the overlay, the earlier
  names helping; the Starr successor's own rules status is NOT_RESEARCHED and the dissolved district's rules are its
  `predecessor_rules_key`, so no rule is held by an authority that no longer exists. Rules are held for 95 of 101 (96
  before). The directory's own county lists changed for 59 districts, and the counties it reaches went from 225 to
  220. It had last been built on 2026-09-18, over the simplified layer of the time. A county counts there once the
  district's polygon covers a tenth of a square mile of it. All 94 touches that moved lie along shared edges, and none
  covers more than 1.4 km² or 0.04% of its district. At that floor, district and county lines a few metres apart decide them. Headwaters GCD
  now reaches Real and Kimble counties by slivers just over it. The crosswalk's floor (0.5% of the district or 5 km²)
  is not met by any of them, and its county sets did not move. The coverage page's district rows follow the
  directory's lists, so they moved without any plan or rule changing:
  - counties under an oilfield block, 173 → 168: ten out and five in. Starr and Hidalgo are among the ten because the
    dissolved district's block no longer counts for its successor; the rest are edge slivers.
  - counties under a read plan, 217 → 213;
  - counties under an OCR'd plan, 30 → 29.

  Real County dropped out of the OCR-only list. The suite's check on those two plan rows now holds them to the
  directory and the plan stores rather than to pinned numbers. `groundwater-districts.md` is regenerated from the
  directory.
- `county_rules.yaml`: the three county records that name the districts carry TCEQ's names.
- *The parcel stamps.* `parcel.gcd` comes from the designations pass, point in polygon. Of the 983 parcels in the local
  county stores (Blanco, Burnet, Gillespie, Real, Travis; Martin left alone), none changes district. The stores
  statewide restamp at their next designations pass wherever they are held; until then a Starr parcel stamped with the
  old name reads as dissolved, and a parcel in one of the moved areas keeps its 2019 district.
- *The request letters:* `prepare_district_requests.py` regenerated the 64 drafts. Each draft's prepared note (not
  part of the letter) now names TCEQ's layer as the boundary and lists the counties it touches. The copies as sent, in
  `records_requests/water/sent/`, are unchanged. Starr's unsent letter gains the rules item.
- *Declared:* `freshness.yaml` (rechecked every 90 days), the gap inventory's `gcd` item (now COMPLETE),
  `data-rights.md`, `water-coverage.md` (95 held + 6 unread + 0 incomplete = 101, the sixth named), `RUN.md` and the
  portal's evidence entry.
- *Golden parcels.* Seven supply-well rows read the rules file and the district layer, so their store hashes moved.
  Each renders word for word as before. `goldenparcels.py --write`, then `--check`: 136 rows, none stale.
- *The checks.* The full-precision check's Kendall parcel (29.930263, −98.422602), on the Comal County line, was 10.9
  m inside Comal Trinity GCD on the 2019 file. On TCEQ's layer it is 5.6 m inside Cow Creek GCD. TCEQ draws the
  shared line about 16 m away there, and the parcel still falls in exactly one district, which is what the check is
  for. New checks cover the builder's attribute names, the lineage rule and its refusals, name pairing and succession,
  both Starr groundwater lines, the committed layer and the directory's Starr record. Some older checks were
  changed too. The rules-status check pairs earlier names. The encoded count, the unread remainder and the
  oilfield-block checks count the dissolved district's rules separately, as its successor's predecessor. The unread
  remainder also accepts a district whose letter asks for its rules.

## The protection depths from RRC's Full Wellbore file (2026-11-08)

RRC's download server (`mft.rrc.texas.gov`) answered the cloud session on 2026-11-08, so step 27's checklist for §9 was
done here, not on Ethan's computer. The usable-water line now leads with the Railroad Commission's own protection depths.

**The download.** The Data Sets page's Full Wellbore (ASCII) link is a GoAnywhere public page. It lists
`dbf900.txt.gz`, dated 11/7/26 6:01:09 AM (369.48 MB), beside an EBCDIC copy of the same morning and two uncompressed
copies dated 4/23/22, which are not this week's file. Posting the file's row with the page's form state answers with a
redirect to the file. `build_protection_depths.py --fetch` does that in about 36 seconds. The download is held to its
stated length (387,424,951 bytes) and a gzip stream read to its end, and keeps a note of the date the page listed;
sha256 `5a3174275b5781c5…`. A 403 or 407 is never retried. The file is git-ignored under `data/water/raw/rrc_wellbore/`.

**What the file holds:**
- 30,010,580 records and 1,214,063 well bores, one record a line.
- 817,947 `WBFRESH` records, every one 22 bytes, as the manual lays them out, and none unreadable.
- Every interval's top is 0, so each runs from the surface to its bottom.
- 239,119 records have a bottom of 0, with or without a letter date. They are counted and not kept, and 79,148 wells
  have nothing else.
- 88,325 records repeat another of the same well exactly and are kept once.
- Of the records with a depth, 194 carry a letter date that is no calendar date (`19010000`, `19940300`), and 11 one
  before 1919, the Commission's first oil and gas conservation rules, or after the download (`19000201`,
  `20660324`). Each interval is kept, undated.
- 457,763 wells carry 489,712 intervals, letters dated 1922-04-29 to 2026-10-01.
- The median well's depth is 550 ft; the 99th percentile is 5,100 ft.
- 5,361 wells are protected to 5,000 ft or more, 92 percent of them in McMullen, Karnes, Live Oak and Atascosa
  counties. The deepest is 9,951 ft.

**Where each well sits: its surface hole.** That is where surface casing, and so the protection depth, is set.
- A horizontal or directional well's surface hole comes from layer 9 of the RRC GIS viewer, read whole on 2026-11-08
  and held to its own count (172,416 features, 171,663 wells; about five minutes).
- Any other well sits at its bottom spot from `rrc_wellbores.json.gz`, which for a vertical well lies under the
  surface hole.
- 456,974 wells are placed, 133,165 of them at a layer 9 surface hole, and 789 have no position.
- Reading layer 9 moved 57,320 wells off the bottom spot the first build used: a median 0.7 mi, and 14,796 more than a
  mile, the long Permian laterals among them.
- One move was 374 mi: API 42-251-30236's bottom spot sits at longitude −104.0, beside New Mexico, while its pad lies
  in Johnson County.
- The store keeps degrees × 10⁸ (round 9, step 80) and is 6.8 MB.

**Checked against RRC's own records.** RRC's completions query publishes each completion's Form W-2, which records
"GAU Groundwater Protection Determination", a depth and a date. Eight wells match the store exactly, depth and date:

| API | W-2 (tracking no.) | Depth on the W-2 | Letter date |
|---|---|---|---|
| 42-003-31110 | 319386 | 1650.0 | 07/15/2024 |
| 42-357-31718 | 355864 and 363438 | 750.0 | 09/03/2024 |
| 42-297-36483 | 338083 | 6000.0 | 03/28/2025 |
| 42-297-36204 | 320394 | 5400.0 | 04/25/2024 |
| 42-311-37629 | 350621 | 4950.0 | 09/04/2025 |
| 42-389-34347 | 134662 | 750.0 | 06/06/2014 |
| 42-135-42608 | 148607 and 179327 | 1600.0 | 04/21/2011 |
| 42-501-33548 | 215048 | 400.0 | 11/21/2017 |

The W-2s of six more wells, nine forms, leave the determination blank, and none disagrees. Three of the eight also give an "SWR 13
Exception" depth: 3,250 ft at 42-297-36483 and 6,600 ft at 42-297-36204, both in Live Oak County, and 2,238 ft at
42-357-31718 in Ochiltree County.

**Each well's depth: its latest letter's.** The file keeps a well's letters side by side:
- 13,993 placed wells hold more than one depth.
- At 3,614 of them, a later letter set the depth shallower than an earlier one did.
- So the reader takes the deepest bottom of a well's latest dated letter, and its deepest where no letter is dated
  (9,011 wells).
- The line says "each well's latest letter" and that a later letter can change the depth. The builder's first reading,
  each well's deepest bottom, is not used.

**The casing bound, tested.** Of the 126,462 wells in `surface_casing.json.gz`, 119,440 carry a protection depth on
file. Where it lies against each well's own shoe:

| Where the protection depth lies | Wells | Share |
|---|---:|---:|
| Within the 200 ft above the shoe, the bound | 64,479 | 54.0% |
| Below the shoe | 13,767 | 11.5% |
| More than 200 ft above the shoe | 41,194 | 34.5% |

The bound's own clause said the no-deeper-than edge holds more widely than the other, and it does: 88.5 percent
against 65.5. Among counties with 1,000 or more such wells, the bound holds at 7 percent of DeWitt County's and 87
percent of Irion County's. The depth lies below the shoe at 37 percent of Ector County's, the most. So where the
depths are held, the line now tests the bound well by well, after it: of the cased wells within 2 mi, those that
carry a depth, and how many fall within the bound, below the shoe and more than 200 ft above it. At Tilden all 11 lie
below their shoes; at Gardendale 83 of 95 lie within.

**The line**, at Orla (Reeves County):

> usable-water protection on file: 117 wells within 2 mi of the centroid carry the Railroad Commission's protection
> depths (the Full Wellbore file's WBFRESH segment, read 2026-11-08): usable-quality water to be protected to a median
> 800 ft (650–3,210 ft across the wells), the nearest, API 42-389-34347 at 0.2 mi, to 750 ft (each well's latest
> letter; letters dated 1974–2025); field rules apply at 3 of them — what each letter found for its well: not today's
> determination, which a later letter can change, and not the base of fresh water; usable-water bound from surface
> casing: … ; tested well by well, 59 of these wells carry a protection depth on file: within the 200 ft above the shoe
> at 30, below the shoe at 4 and more than 200 ft above it at 25

**The golden parcels.** The usable-water rows at the seven parcels with a well near were re-read at source:
- Every count, median, range, letter span and field-rule count was recomputed by a reader written apart from the
  builder. It parses the raw records itself, places each well from the RRC GIS viewer queried that day (layer 9 looked
  up by API number for every well layer 1 maps near the parcel), and measures with pyproj on GRS80. All seven agree
  with the rows.
- Each nearest well's raw record was read. Where RRC's completions query holds the well's W-2, the record was checked
  against it: at Orla, Gardendale, Tilden and Sandy Land. Stanton's and Fort Stockton's letters (1982 and 1983) predate
  the online forms, and the Reagan County parcel's W-2 leaves the determination blank.
- Fort Stockton's row, silent before, now names one well, 1.6 m inside the 2-mi ring, from the Commission's hardcopy
  map.
- Each casing test was recomputed from the casing store as checked on 2026-10-30.
- `goldenparcels.py --write` then holds 136 rows.

The lens dates the row by both stores, and its disposal part no longer lists the protection depth as not yet held.

**Not done.**
- The refresh is by hand from a cloud session. `--fetch` serves the weekly file, but no GitHub runner has been shown
  to reach the server.
- The file's plugging segment (`WB-PLUG-FRESH-WATER-DEPTH`) and the H-15 report's base of usable water are not read.
- §7's drilling permits took the same route the same day (below).

## The drilling permits from RRC's Drilling Permit Master (2026-11-08)

The demand part of the lens had FracFocus's jobs and nothing ahead of them. RRC's Drilling Permit Master was read the day
its download server answered, by the client the Full Wellbore file uses, and the `drilling_permits` row now gives the
forward look §7 asked for: permits and spuds near the parcel in the last 12 and 36 months.

**The download.** The Data Sets page's Drilling Permit Master link ("Monthly Available By the 7th working day") is a
GoAnywhere public page listing `daf804.txt.gz`, dated 11/7/26 6:00:48 AM (79.35 MB). `build_drilling_permits.py --fetch`
posts its row through `build_protection_depths.fetch`, which now takes the link and its label: the same stated-length
and gzip checks, and a 403 or 407 never retried. 83,207,777 bytes, sha256 `8dbc8e2aaa611a34…`, git-ignored under
`data/water/raw/rrc_permits/`. A first try at 05:12 UTC met four tunnel resets in a row during the TLS handshake and
the network rule gave up; the try at 05:18 connected.

**What the file holds.** The drilling permit tape of the OGA049 manual (sha256 `dd78f01b…`): 954,697 records, every one
a 510-byte permit master segment (02), the positions as OGA049 gives them on every record (OGA049M, the manual for the
files with latitudes and longitudes, prints the segment two places later). 843,441 permit numbers: 748,499 with one
filing and 94,942 with amendments, each under its number with sequence 99 for the original and one less for each
amendment. Every API number is digits; 954,249 begin with the permit's own county code. 5 issue dates, 631 spud dates and
971 expiry dates are no calendar date or out of range, and are counted and not read; all but 2 of the 15,724 expiries
after the file's date fall two years to the day after the permit's issue. The cancellation fields carry nothing after
2005.

**What is kept.** The 98,290 permits issued, or with a well spudded under them, in the ten years to the file's date
(2016-11-07 to 2026-11-07): the API and permit numbers, the original filing's issue date and type (`01` drill, `07`
re-enter, `09` field transfer, `14` recompletion, `15` reclass), the latest spud date any filing carries, and the latest
filing's expiry, total depth and horizontal, directional and sidetrack flags. The lease name, the well number, the
operator's number, address and ZIP code, the survey and the free text are stepped over unread.

**Where each sits.** At its surface location, where the rig and the frac crew work and the water goes:
- a horizontal or directional permit at its surface hole on layer 9 of the RRC GIS viewer (172,416 features, read whole
  and held to the count), which maps permitted wells as well as drilled ones. Its bottom spot lies a median 1.8 mi from
  the pad (100 horizontal permits of 2026, up to 3.7 mi), so one layer 9 does not place is counted and not kept (72);
- any other at the casing store's surface hole, else its permitted location on layer 1 (the 114,287 features symbolled
  "Permitted Location", read whole: 74,364 carry an API number, 73,526 distinct ones, and 39,894 only a county code
  where the API number goes), else its bottom spot in
  `rrc_wellbores.json.gz`, which for a vertical well lies under the surface hole.

98,193 are placed (73,269 at a surface hole, 4,674 at a permitted location, 20,250 at a bottom spot); 25 have no position.
The store is 1.9 MB.

**Statewide**, the permits to drill or re-enter issued in each full year of the window:

| Year | Permits | Horizontal | Wells spudded |
|---|---:|---:|---:|
| 2017 | 10,701 | 72% | 8,691 |
| 2018 | 11,519 | 74% | 9,731 |
| 2019 | 10,323 | 77% | 9,099 |
| 2020 | 5,399 | 80% | 4,304 |
| 2021 | 7,509 | 78% | 6,399 |
| 2022 | 9,610 | 77% | 8,213 |
| 2023 | 8,047 | 79% | 7,344 |
| 2024 | 7,924 | 83% | 7,139 |
| 2025 | 6,524 | 83% | 6,090 |

and 6,664 in 2026 to the file's date, 84 percent horizontal. The table counts every permit of the window, placed or not;
a spud is counted in the year its date falls.

**The line.** `drillingpermits.py` counts back from the file's own date, never the day it is read: within 5 and 10 mi,
the permits to drill or re-enter issued in the 12 and 36 months (how many horizontal) and the wells spudded in them, each
by its own date, with the permits to recomplete beside them; the permits of the last 24 months with no spud date that
have not expired; the nearest of the last 12 months; and the busiest full year of the ten within 10 mi. At Orla:

> drilling permits on file: the Railroad Commission's permits to drill or re-enter a well (its Drilling Permit Master of
> 2026-11-07, read 2026-11-08), counted back from the file's date — within 5 mi, 22 permits issued in the 12 months and
> 180 in the 36 (20 and 165 horizontal), 24 and 181 wells spudded, and 7 permits to recomplete a well in the 36 months;
> within 10 mi, 132 permits issued in the 12 months and 631 in the 36 (127 and 592 horizontal), 127 and 595 wells
> spudded, and 8 permits to recomplete a well in the 36 months; the nearest of the last 12 months, API 42-389-42208 at
> 1.6 mi, issued 2026-07-09, no spud date yet; 96 permits of the last 24 months within 10 mi carry no spud date and have
> not expired; the busiest year of 2017–2025 within 10 mi was 2024, with 318 permits — a permit is leave to drill: not a
> well drilled, not a frac job and not water used, and a permit with no spud date may expire undrilled

It is silent where no permit of the ten years lies within 10 mi (Kendall County's golden parcel). The lens's demand part
carries it as its own row after the frac jobs, and no part of the lens names anything as not yet held.

**Checked.** At the eight golden parcels a reader written apart from the builder, from the raw records with positions
queried that day from the RRC GIS viewer by envelope and distances by pyproj on GRS80, gave every count the line gives:
both rings, both spans, the open permits, the busiest year and the nearest permit. Each parcel's nearest permit was read
against RRC's online Drilling Permit Query by API number, and its status number, approval date, wellbore profile and
filing purpose agree with the store; at Fort Stockton the API carries an earlier permit of 2018 that expired undrilled in
2020, and the line names the one of 2026.

**What it is not.** A permit is the Commission's leave to drill: not a well drilled, not a frac job and not water used or
bought. A spud date is drilling begun as the operator reported it. A permit to drill can be for a disposal or injection
well as well as a producing one, so the counts are the drilling around the parcel, not frac demand itself.

## Produced water on test: RRC's W-10 and G-10 files (2026-11-08)

The lens's disposal part said where produced water goes near a parcel and nothing of how much the wells there make.
Step 27 asked for test-day water rates by area from RRC's oil and gas well status files. Both were read the day RRC's
download server answered, by the client the Full Wellbore file uses, and the `produced_water_tests` row now leads the
disposal part.

**The downloads.** The Data Sets page lists both as EBCDIC, "Monthly", "Available by the 27th". The Oil Well Status
link lists `wlf607.ebc.gz` (10/24/26 6:02:13 AM, 3.54 MB) beside an uncompressed `wlf607.ebc` of 9/24/21. The Gas Well
Status link lists the month's file uncompressed, `gse10.ebc` (10/24/26 6:01:07 AM, 20.22 MB), beside a `gse10.ebc.gz`
of 12/9/21. `build_protection_depths.fetch` now holds a `.gz` download to the end of its gzip stream, as before, and any
other file to the length its server states, refusing one with none; a 403 or 407 is still never retried. 3,715,873 and
21,204,430 bytes, git-ignored under `data/water/raw/rrc_well_tests/`. The Gas Well Status page reset the tunnel four
times at 05:53 UTC and answered at 05:59. The builder refuses a file its page dates more than 62 days before the
download, so a month in which RRC posts the current file under the other name is caught rather than read stale.

**What the files hold.**
- The Oil Well Status file (OLA001, revised 1998-10-01, sha256 `5cb30a2b…`): 319,484 records of 110 bytes, every one
  as the manual lays it out. Their effective dates run 2025-10-01 to 2026-10-21 and their processing dates 2025-09-16
  to 2026-10-22: thirteen months, though the data set is called 26. 282,994 are surveys, 33,428 retests, 1,369 initial
  tests and 1,693 W-2 potentials. The type-well flag ("type of well if not producing") is `00`, no such type, on 219,385
  and `SH`, shut in, on 96,515. 2,721 carry `PR`, a code OLA001 does not list, on initial tests and W-2 potentials, every one with
  oil; a well bearing it is counted as producing, since only the listed codes mark a well that is not. 1,282 test dates
  carry day 00, a month with no day, and are read as the month's first. 92 records give 9,999 barrels of water, the most
  the four-digit field holds; 41 of them are a completion's latest test.
- The Gas Well Status file (GSA018, revised October 2009, sha256 `f70913c8…`): 163,111 records of 130 bytes, all `GT`,
  for 49,301 gas wells, effective 2024-10-01 to 2026-10-13. 39,550 are shut in; 2 have no test date.

**The join.** Neither file carries an API number. A W-10 is keyed by district, lease and well number, a G-10 by the
gas well's RRC identification number. The Full Wellbore file holds both keys under each well's API number, in its
well-ID segment (21) and its completion segment (02). Segment 21 alone holds the keys of 81 percent of the W-10s and of
3 percent of East Texas's (6E); with segment 02 every W-10 key and every G-10 number is found. The Full Wellbore file
numbers the districts 1 to 14 (6E as 07, 7B 08, 7C 09, 08 10, 8A 11, 09 13 and 10 14), and every W-10 district joins
under that numbering. 31 keys sit under two API numbers there and are not read; 3 completions' tests fall on them.

**What is kept.** Each completion's latest test dated in the 24 months to its file's date (2024-10-24 to
2026-10-24): 213,921 oil completions and 49,299 gas wells carry a test, and for 34 and 3,037 the latest is older. Each
keeps its API number, its well's position, oil or gas, the test date, whether it reported production, was shut in or
neither, the water, and the oil or condensate. The lease and well numbers and the gas well's number join a test to its
API number and are not kept; the "other producing method" text and the G-10's operator number are not read. 258,588
are placed, as protection depths are: 85,463 at a surface hole (layer 9 of the RRC GIS viewer, or the casing store),
173,125 at a bottom spot. 1,558 have no position. The store is 3.8 MB.

**Statewide.** 212,498 oil completions (145,349 reporting production on their latest test, 66,536 shut in, 613
neither) and 46,090 gas wells (35,251 producing, 10,839 shut in). The producing ones reported 40,642,561 barrels of
water a day between them on their test days: 33,198,271 from oil wells, a median of 26 a well, and 7,444,290 from gas
wells, a median of 1. Water was 78 percent of the liquids, and 28,684 reported none. Their oil sums to 9.8 million
barrels a day: test-day rates, often a new well's first, summed across two years of tests, and not the state's
production on any day. 17 G-10 tests report more than 20,000 barrels of water a day, the largest 52,714. 12 are in
Rusk County, dated 2026-06-30, and 4 in Webb County, dated 2026-08-31, and those 16 report under 25 MCF of gas and no
condensate. They are kept as filed, and the line names each ring's largest test so such a one can be seen.

**The line.** `welltests.py` counts, within 5 and 10 mi of the centroid:
- the completions whose latest test reported production;
- the barrels of water a day they reported between them, the oil wells' and gas wells' each;
- the median a well and the largest;
- the water's share of the liquids;
- the completions reported shut in;
- the span of the tests' dates.

At Orla:

> produced water on test: the Railroad Commission's oil and gas well tests (its W-10 and G-10 files of 2026-10-24,
> read 2026-11-08), each completion's latest of the 24 months — within 5 mi, 316 completions reported 463,616 barrels
> of water a day between them on their latest tests (23 oil wells, 1,297; 293 gas wells, 462,319), a median of 154 a
> well and the largest 11,389, 86 percent of the liquids they made; 32 more completions were reported shut in; within
> 10 mi, 1,150 completions reported 1,544,571 (130 oil wells, 67,619; 1,020 gas wells, 1,476,952), a median of 495 a
> well and the largest 11,389, 86 percent of the liquids they made; 205 more completions were reported shut in; the
> tests dated 2024-11 to 2026-09 — a test-day rate is one day's production as the operator reported it on Form W-10 or
> G-10: not an annual volume and not water anyone sells, and an oil lease's only producing well or a gas well at or
> under 100 MCF a day may file no test

It is silent where no completion of the 24 months lies within 10 mi (Kendall County's golden parcel).

**Checked.**
- *An independent reader.* At the eight golden parcels a reader written apart from the builder gave every figure the
  line gives, in both rings: the completions, the producing, oil and gas counts, the water and its split, the median,
  the largest, the share, the shut-in and the dates. It has its own parse of both files and its own key map from
  segments 02 and 21. It reads positions straight from layer 9 and the casing and wellbore stores, and measures by
  pyproj on GRS80.
- *RRC's Form W-2.* At Gardendale, Tilden, Stanton, Sandy Land and Reagan County, the nearest initial test or W-2
  potential within 5 mi matches RRC's own Form W-2 on the Completions query: the date, and the oil, gas and water of its
  calculated 24-hour rate.
- *RRC's Form G-1 at Orla.* No initial oil test lies within 10 mi. A gas well's Form G-1 gives the RRC gas ID the G-10
  joins by (298782, API 42-389-41025). Its initial potential, 4,537 MCF a day on 2025-04-10, is the G-10's earliest
  test of the well. The G-1 states no water.
- *Fort Stockton.* No initial test lies within 10 mi, and its figures rest on the independent reader alone.

**What it is not.** A test-day rate is one day's production as the operator reported it: not an annual volume, not the
well's rate since, and not water anyone sells or has to spare. Not every producing well files a test. Form W-10's
instructions exempt "a producing well that is the only well on an oil lease" from annual testing. Form G-10's exempt a
gas well whose deliverability and production stay at or under 100 MCF a day (250 in fields without special field
rules) "from further G-10 testing". So the counts are a floor.

## Inspection violations at wells: RRC's Oil/ICE file (2026-11-08)

The lens's disposal part had the contamination cases and outfalls near a parcel, and nothing of what RRC's own
inspectors found at the wells there. The new-sources plan listed RRC's inspections and violations file for "violation
context". It was read the day RRC's download server answered, and the `oilfield_violations` row now sits before the
oilfield water quality row.

**The download.** The Data Sets page's "RRC Oil / ICE data" link ("Weekly on Mondays") lists the statewide
`VIOLATIONS.txt` (11/7/26 5:18:55 PM, 70.37 MB), beside the district files and the inspections files.
`build_violations.py --fetch` posts its row through `build_protection_depths.fetch`, which holds the uncompressed file
to its stated length. 73,786,998 bytes, git-ignored under `data/water/raw/rrc_ice/`.

**What the file holds.** The Inspections and Violations Data manual (version 10, sha256 `26f06a85…`) describes
"inspection and violation data from completed inspections performed by RRC Oil and Gas Division inspectors since
August 1, 2015". Fields are delimited by `}`, and the first line is the manual's 17 field names. 405,049 violations,
every one splitting into its 17 fields. 270,324 name an 8-digit API number. Of the rest, 28,499 name a gas well ID,
94,090 an oil lease number and 12,136 neither. They cite 122 distinct rules; 100 violations cite the Natural Resources
Code's chapter 91 rather than a statewide rule. The most cited are Rule 8's "Unpermitted Disposal of Oil and Gas Wastes" (75,909) and Rule 14's
"Inactive Unplugged Well" (68,109).

**Where each sits.** At its well:
- by its API number;
- else, for one naming a gas well ID, at the well the Full Wellbore file holds that ID under (28,407);
- each well at its surface hole or bottom spot, as protection depths are placed.

A violation on an oil lease or a facility with no well named (106,318) is not kept, nor one whose well has no position
(5,938): a lease can spread over miles. 292,793 are kept, at 111,394 wells. The store is 5.3 MB.

**What is kept.** The rule and RRC's own short description of it, its group, the date first found, whether a backcheck
found it compliant (169,411), not compliant (25,379) or has not been made (98,003), whether it was classed major (90),
and the last enforcement action and its date. The operator's name and P-5 number, the lease or facility name, the well
number, the field name and the drilling permit number are not read.

**The groups**, by the rule's number:

| Group | Rules | Kept |
|---|---|---:|
| Waste and pits | Rule 8, Chapter 4 | 49,872 |
| Spill cleanup | Rule 91 | 5,596 |
| Plugging and inactive wells | Rules 14, 15 | 72,890 |
| Casing, cementing and well control | Rules 13, 17 | 37,381 |
| Disposal and injection wells | Rules 9, 46 | 16,844 |
| Other | signs, fire walls, power lines, reports and the rest | 110,210 |

31,510 went to State-Managed Plugging and 1,057 to the State-Managed Cleanup Program as their last action.

**The line.** `rrcviolations.py` counts, within 2 and 5 mi of the centroid:
- the violations and the wells they were found at;
- how many were found in the five years to the file's date;
- within 2 mi, how many under each group;
- how many a backcheck found not corrected, were classed major, or went to the state's plugging or cleanup programs.

At Orla:

> inspection violations on file: the Railroad Commission's inspectors' findings at oil and gas wells since August 2015
> (its Oil/ICE violations file of 2026-11-07, read 2026-11-08) — within 2 mi, 81 violations at 35 wells, 24 of them in
> the 5 years to the file's date: by rule, 25 waste and pit, 6 spill cleanup, 3 plugging, 18 casing and well-control,
> 11 disposal and injection well and 18 other; 4 found not corrected on a backcheck; within 5 mi, 292 violations at 108
> wells, 83 of them in the 5 years to the file's date; 25 found not corrected on a backcheck, 4 sent to the state's
> plugging or cleanup programs — a violation is an inspector's finding at a well, certified on RRC's review: not
> contamination found in water, a finding since corrected stays on file, and a lease's or facility's with no well named
> is not counted

It is silent where no violation lies within 5 mi (Kendall County's golden parcel).

**Checked.**
- *An independent reader.* At the eight golden parcels a reader written apart from the builder gave every figure the
  line gives in both rings. It has its own split of the raw file, its own key map and its own rule groups, reads
  positions straight from layer 9 and the casing and wellbore stores, and measures by pyproj on GRS80.
- *RRC's Online Inspection Lookup.* Each parcel's most recent violation within 2 mi was read there by API number. Its
  inspection of the date first found lists the same rule, major flag, re-inspection compliance and last enforcement
  action and date. Seven parcels were read this way; Kendall's has no violation to read.

**What it is not.** RRC says its data sets "are not intended to be used as an authoritative public record and have no
legal force or effect". A violation is an inspector's finding at a well, certified on RRC's technical review: not
contamination found in groundwater, and a finding since corrected stays on file. Wells are not inspected every year, so
where none is on file, none was found, not that none was there.

## The oil and gas wells themselves, the offset wells' designs, H-8 losses and salinity over time (2026-11-09)

Ethan asked, on top of the water rows, for each well's production and depth, the formations it reached, how much oil, gas
and water it has made since completion, its casing and frac design, the type and weight of its proppant, whether it is
a parent or a child well, and a read of what design works for a new well from the wells around it. Four lines answer
it. Two are oil and gas subjects, in the portal's development section beside the mineral sites; two are water rows, in
the lens's disposal part.

**The wells store** (`build_oil_wells.py` → `data/oil/wells/<county code>.json.gz`, one file per API county code, and
`data/oil/wells.meta.json`). It joins five downloads well bore by well bore, none of them committed:
- RRC's Full Wellbore file (`dbf900`, of 2026-11-07): 1,214,063 well bores, 1,013,858 of them placed — at the file's own
  WBNEWLOC position, else at the bottom spot RRC's map gives (200,205 have neither and are counted, not kept). Each
  keeps its total depth, original and current completion dates, plug-back depth, perforations, casing strings and
  liners as filed, and the formation tops its filings record. Since 2026-11-11 it also keeps each completion filing's
  dates, its plugging records, the drilling permit numbers the file lists, its Rule 14(b)(2) extension, its H-15
  reports, its elevation and whether a directional survey or an inclination report is on file (below).
- RRC's Production Data Query dump (`PDQ_DSV.zip`, of 2026-10-27; 79,374,069 monthly rows, 1993-01 to 2026-08). A well
  on a lease that holds it alone gets its own production (236,309 do); a well on a lease of several gets the lease's,
  said so and never split (424,702). A well whose own lease stopped reporting and that reports since on a lease of
  several keeps its own record and the lease it reports on now beside it, so it reads as producing where it is. A
  lease a well's filings name more than once is one lease, its months counted once (2026-11-10, below). A lease's
  wells are counted from the dump's completion table and the Full Wellbore file's filings together, and a record that
  sums more than one lease says so (2026-11-11, below; 241,572 and 419,439 before). Cum, the first
  6, 12 and 24 months, the last 12 months reported and the peak month are kept per lease. Texas reports no produced
  water monthly.
- RRC's horizontal drilling permits (`daf318`, of 2026-10-15), for 140,601 wells. A well bore is horizontal on such a
  permit, or with its bottom spot 1,500 ft or more from its surface hole, or perforated 1,000 ft or more below its
  total depth: 149,998 are. Its lateral is the span of its current completion's perforations.
- FracFocus (`FracFocusCSV.zip`, under the terms recorded for `frac_activity`): 123,790 Texas disclosures for 116,873
  wells. From the job's dates, TVD and base water, and its ingredient rows' purpose, trade name, ingredient name, CAS
  number and percents, each design types its proppant (sand, ceramic, resin-coated; each product typed by its main
  ingredient, so a sand's trace alumina is not ceramic), reads its mesh, names the fluid system (slickwater, gel or
  hybrid) and weighs the proppant: by the disclosed masses where every proppant row has one (56,759 jobs), else from its
  share of the job and the base water (10,192, said to be estimated), else not at all (56,839). Per foot of lateral it
  gives proppant in pounds and base water in barrels. No supplier, operator or well name is read.
- RRC's W-10/G-10 tests (`well_tests.json.gz`): each completion's latest test, its water, its oil (a gas well's
  condensate) and its gas a day, the oil in barrels from the tenths the forms give it in; an oil well's water/oil and
  a gas well's water/gas ratio; for a well on its own lease, a rough water to date at that ratio, by its oil and
  condensate or by its gas, said to be an estimate.

The parent/child class of each horizontal compares its lateral with every other's in its zone: within 1,320 ft side by
side, within 25° of parallel, overlapping by half or more, within 250 ft of true vertical depth. A lateral is a child
where an offset began producing six months or more before it, a parent where one came on six months or more after,
co-developed where they began within six months of each other, and standalone with no offset (16,936 parents, 21,222
children, 47,649 co-developed, 31,631 standalone; the rest have no bottom location or start on file).

No operator or lease name or number, well number, gas well id, survey or abstract name, or free text is kept: the
lease and gas-well keys join a well to its production in memory and are dropped. (Since 2026-11-10 the production
store keeps RRC's lease and operator numbers, at Ethan's word, and still no name: `oil-production.md`.) Nor is RRC's field name: a field takes
the name of its discovery lease, and so often of a landowner. It is read in memory, to class the parents and children
and to name each well's play (Permian Delaware or Midland, Eagle Ford, Barnett, Haynesville or other), and the play is
kept in its place.

**The oil_wells line** (`oilwells.py`): within 2 mi of the centroid, how many well bores, horizontal, on a lease or gas
well reporting production in the last 12 months reported, and plugged; the three formations their filings top most
often, at the median depth of each one's top as its newest filing gives it; the horizontals' parent/child classes, and
how many could not be classed; then the nearest well bore with a completion on file and, where it is not horizontal, the
nearest horizontal, each with its API number, distance, total depth (true vertical for a horizontal), lateral, the
formation a horizontal landed in (2026-11-10, below), play, completion month, plugging, production (with the first 12
months only where its production began after RRC's data did),
casing, frac design and latest test. It says it is what each well's filings and disclosures say, as filed, and not a
title, lease or royalty record, a reserve estimate or a forecast. It is silent where no well bore lies within 2 mi.

**The design read** (`build_oil_design.py` → `data/oil/design_read.json`). A gradient-boosted model of the log of the
first 12 months' BOE per 1,000 ft of lateral, fit to the 12,563 horizontals on their own lease that began producing
from 2016-01 to 2025-09 with a FracFocus design inside its ranges (lateral 3,000 to 20,000 ft, proppant 100 to 6,000
lb/ft, base water 3 to 200 bbl/ft) whose job ended no more than six months before the first producing month and no
later than the month after it, and whose first twelve months are all on file with production in at least nine of them
(2026-11-11, below). Of the 13,197 wells otherwise in its ranges, 191 are set aside by that last rule and 443 fall
outside that window, and their first year is not that design's output: 17 produced before their job ended (a refrac on
a producing well), 184 began producing 7 to 24 months after it and 242 more than two years after (a well moved to a
new lease, or a recompletion; one in Martin County has a job of 2013 and its own lease's first month in 2022).
Context: position, true vertical depth, vintage, parent/child class, spacing and the formation the well landed in
(2026-11-10, below). Design: proppant and water per foot, lateral length, ceramic, resin-coated, slickwater, 100 mesh.
Validated on 25 km blocks, five folds, with every training well within 2 km of a test well dropped: R² 0.512 ± 0.032
on context alone and 0.533 ± 0.029 with design, a gain of 0.021 ± 0.006, positive in every fold, so the read finds
that design explains output beyond place, depth, vintage, parent/child status and the formation a well landed in
(before the first-year rule and the fit of fixed length of 2026-11-11, on 12,755 wells: 0.401 ± 0.077, 0.421 ± 0.079
and 0.021 ± 0.005; before that formation was in the context: 0.390 ± 0.081, 0.429 ± 0.076 and 0.039 ± 0.006; before a
lease named twice was counted once, on 12,738 wells: 0.394 ± 0.084, 0.431 ± 0.076 and 0.037 ± 0.011, 2026-11-10
below). Before the window the gain read 0.065 ± 0.030 on lower skill all round (0.298 and 0.363): an early, lighter
design set beside a later year's output had passed for design at work. Each play's response to proppant and to water
per foot is the mean of 50 fits on resampled blocks, said across the 10th to 90th percentile its own wells used with
the band it kept over those fits (2026-11-11, below).

A test of 2026-11-09 asked whether the operator matters on top of that. It gave the model, for each of the 12,738
wells, the operator that reported its lease's first producing month (read from the PDQ dump in memory, coded, and
discarded; nothing written), as a category of the 200 commonest in each fold's training wells: R² 0.410 ± 0.078 with it
against 0.429 without, a gain of −0.020 ± 0.028 (on the wells before the window, 0.330 against 0.363). The operator
adds no skill on ground the model was not fit to, and no operator is in the model or any store.

**The offset_design line** (`oildesign.py`): the horizontals within 3 mi on their own lease with a design inside the
model's ranges, first producing within six months of that job, and twelve months of production since 2016, all twelve
filed and at least nine of them with production (the wells the read's first-year rule set aside are left out, and the
line says how many) — how many, their lateral, proppant and base water per foot and first-year output per 1,000 ft
(median and range), how the best quarter by that output (the top quarter to the nearest well) was completed against
the rest, and the play's response to proppant and water, each with the band it kept over the read's resamples, with
the model's held-out skill and its range from fold to fold; where the offsets landed, the best quarter's landing
beside its design, and the play's median output for each formation they landed in (2026-11-10, below). It says it is a
pattern in what offset wells did and what came of it, not an engineering design or a forecast: the landing formation
is named from filed tops, not the bench within it, and the rock beyond depth and place is not in it, nor is the
operator. It is silent with fewer than four such wells.

**The H-8 losses** (`build_h8_spills.py` → `data/water/h8_spills.json.gz`): RRC's yearly Form H-8 workbooks, 2009 to
2026, 14,679 reports. Every sheet of a workbook is read, and a report is kept in its own year's workbook only: RRC's 2015
workbook opens on a sheet named 2021, a partial copy of 2021's reports (187, every one also in the 2021 workbook), and
keeps its own year's 1,594 on its second sheet. A date of loss is kept as YYYY-MM-DD; the workbooks give a date cell to
2024 and text, MM/DD/YYYY, from 2025. Each report is placed at its own coordinates where its location text gives them
inside Texas and within a mile of its county (3,819; 389 more give coordinates farther outside their county, which are
not used), else at the centre of its lease's positioned wells where those lie within a mile of their centre (9,818),
else in its county only (1,042). The
`h8_spills` line counts those placed closely enough within 2 mi, their barrels lost and recovered as reported, and the
nearest with its date, liquid, facility and cause; then the county's whole count. It says a loss is the operator's
report, as reported, and not a spill's footprint, its cleanup or a finding of contamination.

**Salinity over time** (`build_salinity_trends.py` → `data/water/salinity_trends.json`): every TWDB groundwater
database well or spring sampled for chloride (15,544) or dissolved solids (14,311) on dates at least three years apart,
its first and latest results; rising where the latest is at least half again the first and 100 mg/L above it, neither
a reporting limit (1,068 for chloride, 1,071 for dissolved solids). The `salinity_trend` line names the nearest rising
one within 3 mi with both results, and says what a rise can come from and that it is not a cause.

**Checked.** A reader written apart from the builders, from RRC's wba091 manual and the PDQ dump's own column headers,
parsed the raw Full Wellbore file and the PDQ dump for the eight golden parcels: the well bores within 2 mi, the plugged
and the producing, the formation tops and, for each parcel's nearest well, its depth, completion, plugging, casing,
production to date and in the last 12 months and its lease's size all agree with the line. It first found two more
producing wells than the line at Gardendale and at Reagan County — wells whose own lease stopped and that report on a
lease of several since — and the store now keeps that lease (above). It also found that a well producing in the data's
first month was given a first 12 months that were not its own, and the line no longer says them. RRC's Form W-2 for the
nearest horizontal at Gardendale, Tilden, Stanton and Reagan County gives the line's total depth (true vertical), its
completion month, every casing string to the foot and its lateral as the span of its producing interval; Orla's W-2s
leave those fields blank. For salinity, a reader of TWDB's tables apart from the builder gives every count, and TWDB's
own online report for each nearest rising well (2850704 near Stanton, 5301906 at Fort Stockton) gives its first and
latest chloride and dissolved solids as the line does; 5301906 is a spring, which the line now says.

For the H-8 losses, a reader apart from the builder, which reads every sheet of every workbook and keeps a report once
by its year and form number, gives the 14,679 reports and every year's count, and at all eight golden parcels the
line's count, its placements by GPS and by lease, the barrels lost and recovered, the county's count and the nearest
report. It first read two GPS points fewer than the builder, at Sandy Land and at Reagan County (`GPS.31.279 &
-101.566`, `GPS LAT.33.027154, LONG-102.752442`): its own pattern refused a number just after a dot, and the builder
had them right. And it found the builder counting a lease's completion rows rather than its well bores, 122 for a
lease of 110 well bores at Sandy Land, and weighting a well with two completions double in the lease's centre; the
builder counts each well bore once now. For the offsets, a reader apart from `oildesign.py`, with each well's proppant
and water per foot recomputed from its job's pounds and gallons, gives every count, median and range the line gives at
the eight parcels, and the best quarter's medians once the line took its quarter to the nearest well: it had kept
every well at or above a 75th-percentile cut, 11 of 39 at Orla and 6 of 19 at Reagan County.

**What it is not.** Not a title, lease or royalty record, a reserve estimate, a forecast or an engineering design: what
RRC's filings and FracFocus's disclosures say, as filed, and a pattern in what offset wells did.

## What developing an assessment unit would take: USGS's water and proppant estimates (2026-11-09)

USGS has estimated, for five units reaching Texas, what developing the rest of a continuous assessment unit's
undiscovered, technically recoverable oil and gas would take: the water for drilling and cement, the water and the
proppant for hydraulic fracturing, and the formation water that would come up with it, each a distribution (F95, a 95
percent chance of at least that much, to F5, and the mean). They are the four Eagle Ford Group units with drilling enough
to show a pattern (Fact Sheet 2020-3037, the 2019 assessment on the 2018 petroleum assessment, version 1.1 of March 2022)
and the Haynesville Sabine Uplift Continuous Gas unit of East Texas and Louisiana (Fact Sheet 2025-3053 of January 2026,
the 2024 assessment, and its ScienceBase data release, doi:10.5066/P1UCE8FT). USGS has assessed no Permian Basin unit
for water and proppant: its Permian fact sheet (2021-3053) estimates the basin's water use for 2010 to 2019 instead. Nor
the Eagle Ford's three Cenomanian-Turonian units, where it found drilling too sparse.

| Unit | Fracturing water, mean (F95 to F5) | Proppant, mean | Formation water, mean | In Texas |
|---|---:|---:|---:|---:|
| Eagle Ford Marl Continuous Oil | 439,320 Mgal (336,183 to 562,896) | 274.6 million tons | 129,629 Mgal | all |
| Eagle Ford Marl Continuous Gas | 186,035 Mgal (123,990 to 254,640) | 116.3 million tons | 37,084 Mgal | all |
| Submarine Plateau-Karnes Trough Continuous Oil | 11,512 Mgal (4,984 to 18,561) | 7.2 million tons | 1,605 Mgal | all |
| Submarine Plateau-Karnes Trough Continuous Gas | 34,883 Mgal (26,999 to 43,764) | 21.8 million tons | 8,499 Mgal | all |
| Haynesville Sabine Uplift Continuous Gas | 267,059 Mgal (83,522 to 456,493) | 140.2 million tons | 50,282 Mgal | 60% of its area |

**The store** (`build_usgs_water_proppant.py --fetch` → `data/water/usgs_water_proppant.json`) keeps, for each unit, those
quantities and the water for drilling and cement; the inputs USGS used (water per well or per treatment, the
proppant-to-water ratio, the long-term produced water ratio); the wells drilled in it each year before the assessment;
the water produced with oil and gas, and withdrawn and used, in the unit's map area as USGS tabulates them; the
undiscovered resource and the water, proppant and formation water per unit of it; and the share of the unit's area in
Texas. The Eagle Ford's figures are read from the fact sheet's text, table by table, and each quantity's four unit means
must add to the table's total within rounding or nothing is written; the Haynesville's are read from the data release's
tables (their MD5 checked against ScienceBase's listing) and must equal the fact sheet's table 2.

**The Haynesville's units** (`build_haynesville_aus.py` → `data/overlays/haynesville_aus.geojson`): the six units of
USGS's 2024 Haynesville assessment (Gardner, 2025, doi:10.5066/P1AQ879T), four of them reaching Texas. ScienceBase lists
the release's shapefile on its manager, which answers a client with an HTML page, so each part is read from the item's
public S3 copy (`publishedS3Uri`), as `build_permian_aus.py` now does wherever an item lists one; the polygons' Z values
are dropped. The lens's basin label reaches them too, after the Eagle Ford's: Panola County reads "inside 1 of the 6
assessment units USGS drew for the Haynesville Formation (2024), its Haynesville Sabine Uplift Continuous Gas unit", and
a point in both an Eagle Ford and a Haynesville unit (Gonzales County) is said as the Eagle Ford's.

**The line** (`unitwater.py`, the `unit_water` row in the lens's demand part): where the centroid lies inside one of the
five units, the unit's mean fracturing water in gallons and acre-feet with its F95 and F5, the water for drilling and
cement, the proppant and the formation water; the per-well inputs; and, for scale, the groundwater and surface water
withdrawn in the unit's map area in 2015 and the water that came up with oil and gas there each year. At Tilden:

> USGS's estimate of what developing the rest of the assessment unit here would take — the Eagle Ford Marl Continuous Oil
> unit (USGS's 2019 water and proppant assessment, on its 2018 assessment of the unit's undiscovered oil and gas; Fact
> Sheet 2020-3037): 439 billion gallons of water for hydraulic fracturing, about 1.35 million acre-feet (the mean; a 95
> percent chance of at least 336 billion and a 5 percent chance of at least 563 billion), 10.3 billion for drilling and
> cement, 274.6 million tons of proppant and 130 billion gallons of formation water brought up with the oil and gas — at
> a mean 12.6 million gallons of fracturing water a well, 1.25 lb of proppant to the gallon and 0.6 bbl of water for each
> bbl of oil over a well's life; for scale, 63.9 billion gallons of groundwater and 15.3 billion of surface water were
> withdrawn in the unit's map area in 2015, and 10.0 billion gallons a year came up there with oil and gas from every
> formation (2013-2017); 1,038 wells were drilled in the unit in 2017 — an estimate for developing all of the unit's
> undiscovered, technically recoverable oil and gas, at a rate and over years USGS does not forecast: not this parcel's
> water, nor a demand anyone has filed

It is silent at the seven other golden parcels, none of them in an assessed unit. The golden file holds 200 rows.

**Checked.** A reader apart from the builder, reading the fact sheet with `pdftotext -raw` and plain patterns rather than
the builder's layout parser, gives every figure in Tilden's row, and a ray-casting test on the release's own shapefile
rings, without shapely, puts Tilden inside the Eagle Ford Marl Continuous Oil unit alone. Every figure of all five units
was compared with the fact sheets' tables 1, 2, 3, 5, 6 and 7 by eye, and the Haynesville's data release with its fact
sheet by the builder.

**The coverage rows.** The county coverage matrix counts the two stores the oil package added: 14,679 H-8 loss reports in
206 counties (292 marked as reaching water, in 103), and 15,550 GWDB wells and springs sampled for chloride or
dissolved solids three years apart or more, in all 254 counties, 1,480 of them rising, in 219. `gaps.yaml` says what
each one's absent counties mean, and classes the Haynesville overlay as a water layer.

**What it is not.** An estimate for a parcel, or a forecast: USGS's estimate for developing all of a unit's
undiscovered, technically recoverable oil and gas, at a rate and over years it does not forecast. Not a demand anyone has
filed, a permit or a water right. Flowback water is not assessed (USGS: too little monthly water data).

## The runner's checkout, and two stores of one name (2026-11-10)

Runner parity failed the sdr job on `56ef09eb` (exit 1 after 947 s), at the job's own freshness check: "4 of this
source's stores are tracked for freshness; not refreshed: oil/wells.meta.json (MISSING)". Three things lay behind it.
- **Two stores share a file name.** The SDR well points keep `data/wells/wells.meta.json`, and the oil wells store
  `data/oil/wells.meta.json`. `refresh.sh` took a job's own freshness rows by file name alone, so the sdr job counted
  the oil wells store as its own.
- **The runner's checkout lacked it.** The workflow checks out only the folders a refresh reads. `data/oil`, added with
  the oil package (#91, 2026-11-09), was not among them, and nor was `data/facilities`, which holds the NFIP policies
  store. On GitHub's runner the freshness page gave the oil wells store, its design read and the NFIP policies as
  MISSING: the earthquakes refresh of 2026-11-09 (`refresh/earthquakes`, `711f4c6b`) gives
  `facilities/nfip_policies.json` so. In the sdr run the golden check also found the `oil_wells` and `offset_design` rows
  stale at all eight parcels, their stores absent rather than changed.
- **The inputs check did not see the absence.** It counted every file git lists as the checkout's own. A sparse
  checkout's left-out files are still listed (tagged S, skip-worktree, by `git ls-files -t`), so the three read as
  tracked. Only strace saw them missed, the "strace-only misses 3" on every source's parity line, which parity reports
  but does not fail on.

**The fixes.**
- `refresh.sh` takes a row as the job's own when its store is a path the job writes or lies in a folder it writes. The
  path is found as `water_freshness.py` finds it, now its `store_path()`.
- The workflow's sparse checkout, and `runner_parity.py`'s copy of it, add `data/oil` (89 MB) and `data/facilities`
  (53 MB).
- `refresh_inputs.py` no longer counts a file the checkout leaves out as tracked. A builder that looks for one lacks it,
  and the run fails as it does for any required input.

**Tests.** Each fails on the code before the fix.
- `driver_cases.sh` has an eleventh case: a store of the same file name in another folder, missing, leaves the job
  passing on its own store.
- The ETL suite holds `runner_parity.py`'s folders to the workflow's, and finds every store the freshness page dates
  and every store a golden row traces inside them. It runs `refresh.sh`'s check on made-up pages: the two
  `wells.meta.json` files, a store in a folder the job writes, and every declared store at the path `water_freshness.py`
  gives it. It also runs the inputs check on a sparse checkout of a made-up repository.

The sdr job runs quarterly, next on 2027-01-20, so no scheduled run had met the failure. The refresh pull requests opened
since the NFIP policies store was declared give it as MISSING on their freshness page. The weekly merge rebuilds the
page after its last merge, as it has since the first batch.

## What University Lands charges for water on its land (2026-11-09)

University Lands manages the Permanent University Fund's lands for The University of Texas System, some 2.1 million acres,
nearly all of them in West Texas. Its Rate and Damage Schedule, effective January 1, 2026, is a published price for water on
Permian land: what an operator pays for water produced from University land for oil and gas well development, the least it
pays to pipe water onto or off that land, and what a disposal well on a University lease pays.

- **The store.** `build_university_lands.py` writes `data/water/university_lands_water.json`. It holds four of the
  schedule's sections:
  - XII.B.1: $0.55 a barrel for "Water produced from University Lands for oil or gas well development including drilling &
    completions, construction, road maintenance, etc."
  - IX.1: NEGOTIABLE, on a pipeline term of five years at most: at least $0.10 for water from an aquifer piped onto or off
    its land ("FW – Min. $0.10"), and $0.15 a barrel for produced, blended or recycled water piped off it.
  - XIII.A.1: a disposal well on a University lease, NEGOTIABLE, at least $10,000 prepaid for a five-year term plus $0.10 a
    barrel injected, or $1,000 a month, the greater of the two.
  - XII.A.1: municipal sales, NEGOTIABLE, with no figure.
- **How it is read.** Each figure is read from `pdftotext -raw` in its own section, cut from its heading to the next page's
  running head, and must be found there exactly once. The contents page names section IX too, and that entry is passed over.
  The effective date must be the same on the cover and on all 17 page feet. Otherwise nothing is written. The PDF is kept
  under `data/water/raw/university_lands/` with its sha256; its server dates the file 2026-10-13.
- **The sections.** The builder also writes `data/overlays/university_lands.geojson`: University Lands' 3,226
  sections from its own GIS layer, held to the layer's count. They measure 2,112,343 acres in EPSG:3083 against the 2.1
  million it states. Each keeps its block, section and county, in 22 counties. Two sections near Cisco carry neither a block
  nor a county, and four in Andrews County are drawn in two parts.
- **The line.** `ulwater.py` gives the `ul_water` row in the lens's supply part, after the desalination plant. It speaks
  where a section holds the centroid or lies within 25 mi of it. It says which section, how far (to the nearest point of its
  outline, measured on the GRS80 ellipsoid) and how many sections lie within 25 mi, then gives the charges. The $0.55 a barrel
  is also said as about $4,267 an acre-foot and $13.10 per 1,000 gallons. The 25 mi is a reach chosen here, not a market
  area: it keeps the line to parcels among or beside University Lands' blocks. At Fort Stockton:

> University Lands' nearest section, Block 27, Section 34, in Pecos County, lies 2.3 mi from the centroid, one of 191 within 25 mi; University Lands' Rate and Damage Schedule, effective January 1, 2026, charges $0.55 a barrel for water produced from its land for oil or gas well development — drilling and completions, construction and road maintenance — about $4,267 an acre-foot, or $13.10 per 1,000 gallons; for water from an aquifer piped onto or off its land, a negotiated fee of at least $0.10, and for produced, blended or recycled water piped off it, at least $0.15 a barrel, on a pipeline term of 5 years at most; and for a disposal well on a University lease, a negotiated charge of at least $10,000 prepaid for a 5-year term plus $0.10 a barrel injected, or $1,000 a month if that is more — University Lands' charges for its own land: not a market price, not what water from this parcel would fetch, and not what any other owner charges

- **What it is not.** University Lands' charges for its own land: not a market price, not what water from a parcel near it
  would fetch, and not what any other owner charges. Where the centroid lies on University land, the line says so, and the
  middle clause is dropped.
- **Checked.** A reader written apart from the builder read the schedule with `pdftotext -layout` and plain patterns, and
  every figure and the effective date agree. The distances and counts were recomputed with shapely's nearest points and
  pyproj's Geod, apart from the reader's plane and ray casting:
  - Fort Stockton: 2.25 mi from Block 27, Section 34, with 191 sections within 25 mi.
  - Gardendale: 9.53 mi from Block 1, Section 38, in Andrews County, with 188.
  - The Reagan County parcel: inside Block 10, Section 2, with 606, its own among them.
  - Orla (27.5 mi) and Stanton (27.1 mi): beyond the reach, and silent.

  The golden file holds the row at all eight parcels, read by hand at the three where it speaks.

## What University Lands charges an operator on its land (2026-11-10)

The same Rate and Damage Schedule, effective January 1, 2026, prices an operator's use of University Lands' surface: a
published price for using land in the Permian, for a well pad, a pipeline or road easement, caliche or a frac pit. The
`ul_surface` line gives it beside the nearest University Lands section, as `ul_water` gives the water charges.

- **The store.** `build_university_lands.py` also writes `data/oil/university_lands_surface.json`, from six of the
  schedule's sections:
  - I.A, a new well location: $16,000 below 4,000 ft of measured depth, $24,000 to 7,999 ft, $32,000 to 13,000 ft and
    $40,000 deeper, with $10,000 for each more wellbore on the pad. The depth is the total measured depth "INCLUDING
    HORIZONTAL SECTION OF THE WELLBORE", so a horizontal well whose depth and lateral together pass 13,000 ft falls in
    the top tier.
  - I.B, a frac pit, on a five-year contract: NEGOTIABLE, $0.50 a square foot for fresh water (at least $25,000) and $0.60
    for produced water (at least $50,000).
  - II.1-2, caliche or limestone: at least $6 a cubic yard used on its land, $8 off it.
  - V.A.1, a road needing an easement, 40 ft wide at most: at least $80 a rod (16.5 ft).
  - VI.A and VII.A, a new pipeline easement on a term of ten years at most, at least a rod by nominal pipe size: $68,
    $100, $160 and $275 for University Lands' own mineral lessees (below 6, 12 and 24 inches, and 24 or more), and $90,
    $140, $235 and $415 for others.
- **How it is read.** The pipeline tables run over a page break, so each surface section is cut from its own heading to
  the next section's, with every page's head and foot taken out first. Each figure must be found there exactly once, in
  the schedule's words; the depth tiers must join and the pipe sizes run on. Otherwise nothing is written.
- **The line.** `ulsurface.py` finds the section as `ulwater.py` does (the one holding the centroid, or the nearest within
  25 mi) and gives the rates. It sits with the oil and gas rows, after the offset designs. At Fort Stockton:

> University Lands' nearest section, Block 27, Section 34, in Pecos County, lies 2.3 mi from the centroid; University Lands' Rate and Damage Schedule, effective January 1, 2026, charges $16,000 for a new well location below 4,000 ft of measured depth, $24,000 to 7,999 ft, $32,000 to 13,000 ft and $40,000 deeper, the horizontal section counted in the depth, and $10,000 for each more wellbore on the pad; for a new pipeline easement, at least $68 a rod (16.5 ft) below 6 inches, $100 below 12, $160 below 24 and $275 at 24 or more for its own oil and gas lessees, and $90, $140, $235 and $415 for others, on a term of 10 years at most; at least $80 a rod for a road easement 40 ft wide at most; at least $6 a cubic yard for caliche used on its land and $8 off it; and, on a 5-year contract, a negotiated $0.50 a square foot for a fresh-water frac pit, at least $25,000, and $0.60 for a produced-water one, at least $50,000 — University Lands' charges for its own land: not a market rate, not what an operator would pay for this parcel's surface, and not what any other owner charges or is paid

- **What it is not.** University Lands' charges for its own land: not a market rate, not what an operator would pay for a
  parcel's surface near it, and not what any other owner charges or is paid.
- **Checked.** A reader written apart from the builder read the schedule with `pdftotext -layout`, line by line, and every
  figure agrees. The golden file holds the row at all eight parcels: read by hand at the three where it speaks (Fort
  Stockton, Gardendale and the Reagan County parcel, whose centroid lies in a section), silent at the other five.

## What state mineral leases drew in the parcel's county: the GLO's lease sales (2026-11-10)

The School Land Board leases the minerals of state land by sealed bid, a few sales a year: the Permanent School Fund's
lands, and the bays, the Gulf and the riverbeds the state owns. The General Land Office's Past Bid Sales page links a
Tabulation of Bids for each sale, every tract that drew a bid with its county, acres and bids, the high bid first: a
public, recurring record of what state mineral leases draw. The `state_lease_bids` line gives the parcel's county its
share of it.

- **The store.** `build_glo_lease_bids.py` reads every tabulation the page links into `data/oil/glo_lease_bids.json`:
  10 sales from 2019-10-08 to 2026-10-20, 224 tracts in
  46 counties. Each keeps its sale, area number, county or counties, acres, number of bids, high bid
  and that bid an acre, whether its description limits it to depths below a well already drilled, whether it lies under
  water and whether its lease is geothermal (one, in El Paso County in 2022). The bidders, the lease numbers and the legal
  descriptions, their surveys among them, are not kept.
- **How it is read.** The page is fetched twice, and the two fetches must agree on the tabulations it links. Each PDF is
  kept under `data/water/raw/glo_lease_bids/` with its sha256. `pdftotext -layout` gives each tract as a line opening
  "MGL # n" and ending in its county and acres, then its bids. The county column spells counties as the roster does
  while the legal descriptions print in capitals, so a county is matched as spelt:
  - a name glued to the comment before it ("DEPTHReeves") counts;
  - two counties joined by "and" both count;
  - a cell wrapped onto the next line is read there;
  - a name the column cut short ("Throckmorto") counts only where one county begins so.
  Four 2024 tracts print "#######" for their acres, an overflowed cell: they keep their bids but no figure an acre. A
  tract placed in no county, a tract with no bid, or a tabulation with two sale dates writes nothing.
- **The line.** In the parcel's county: how many tracts drew bids, the high bid an acre (the median and the range), how
  many lie under water and how many were depth-limited, and the latest sale's. It sits with the oil and gas rows. At Orla:

> The General Land Office's sealed-bid lease sales of state minerals, 10 from October 2019 to October 20, 2026 (its Tabulations of Bids): in Reeves County 54 tracts drew bids, the high bid a median $4,076 an acre (over the 52 whose acres the tabulation prints), from $1,150 to $27,856; 9 of them under a river, a bay or a lake; 6 limited to depths below a well already drilled; the latest here, on October 20, 2026: 2 tracts, the high bid a median $3,854 an acre — preliminary high bids for state-owned minerals: not awards, not a royalty, and not what this parcel's minerals would lease for

- **What it is not.** Preliminary high bids for state-owned minerals: not awards, not a royalty, and not what this
  parcel's minerals would lease for. The tabulation itself says it "is a preliminary listing of bids received" and not
  an indication "that all high bids will be accepted". A few acres of riverbed inside a producing unit can draw far more
  an acre than a whole section: the Pecos River tracts of 2022 in Reeves County did.
- **Checked.** A reader written apart from the builder read the ten tabulations with `pdftotext -raw`, each tract's
  block from its header to the next. It agrees with the store on 223 of the 224 tracts, the other being the county the
  column cut short, which it does not read. From it alone, the four golden counties' counts, medians, ranges and latest
  sales are the line's. The golden file holds the row at all eight parcels: read at Orla, Fort Stockton, Sandy Land and
  the Reagan County parcel, and silent at the other four, whose counties had no state tract bid on.

## What the state charges a pipeline or power line to cross its land: the GLO's easement schedule (2026-11-10)

The General Land Office grants rights-of-way across the land the state owns: the Permanent School Fund's land, the bays,
the Gulf out to the Three Marine League Line, and the riverbeds. Its Easements and Permits page says the current fee
schedule for oil and gas pipelines and electric power lines is at the bottom of the applications. That schedule is a
published price a rod for a line across state land, by region, renewed each fiscal year. The `state_easement_rates`
line gives the parcel's region its part of it, beside University Lands' surface rates and the GLO's lease sales.

- **The store.** `build_glo_easement_rates.py` reads the application the page links into
  `data/market/glo_easement_rates.json`: the schedule for fiscal year 2026
  (2025-09-01 to 2026-08-31), the server dating the form 2026-08-12. Since the same day it holds fiscal year 2027's,
  from the Surface Leasing and Easements page (the section on fiscal year 2027, below).
  - **Pipelines:** by term (10 and 20 years) and size (up to 13 inches, over 13 inches), the rate a rod in each region,
    the damages a rod on a new easement and the column the table heads "Non-State Oil & Gas". The form does not say what
    that column covers, so it is kept and the line does not use it.
  - **Power lines:** by capacity (under 69 kV, 69-137 kV, 138 kV, over 138 kV), the 10-year rate a rod in each region and
    the damages a rod.
  - **Terms, regions and source:** each table's minimum consideration, minimum damages, fees and notes as printed; each of
    the 254 counties' region; and the PDF's sha256, kept under `data/water/raw/glo_easements/`.
- **How it is read.** The page is fetched twice, and both fetches must link the same application. `pdftotext -bbox` gives
  every word on the schedule's page with its position, and the page is cut between the two tables' titles.
  - A figure belongs to the row whose label shares its line and to the column whose heading spans it. Every row must
    have exactly one figure in each column.
  - The fiscal year must be printed once. The minimums, fees and notes are read from each table's own words, each once,
    and both tables must say a rod is 16.5 feet. Otherwise nothing is written.
- **The regions.** The schedule's Miscellaneous Easement Regions Map draws three:
  - Region 1 is the Gulf.
  - Region 2 is the bays and 19 coastal counties: Aransas, Brazoria, Calhoun, Cameron, Chambers, Galveston, Harris, Jackson, Jefferson, Kenedy, Kleberg, Liberty, Matagorda, Nueces, Orange, Refugio, San Patricio, Victoria and Willacy.
  - Region 3 is the rest of the state.

  The map is an image, so the counties were read off it by fitting the state's county outlines to it
  (`platform/qa/glo_regions_check.py`: Texas Centric Albers, 99.7% of the outline on the map's drawn line). Region 2 is
  the area its region line and its bay-gulf line enclose, and every county lies wholly in one region. The map is held to
  the sha256 of its image: a new map stops the build until the check reads its regions again.
- **The line.** Wherever the parcel's county is known, the line gives its region, then what the schedule charges there: a
  pipeline by size and term with the damages, a power line by capacity with the damages, and the least a contract may
  cost. At Fort Stockton:

> The General Land Office's schedule for a right-of-way across state land in Region 3, all of Texas but the Gulf and Region 2's bays and 19 coastal counties, as its easement application prints it for fiscal year 2027 (September 2026 to August 2027): an oil or gas pipeline up to 13 inches, $28 a rod for a 10-year term or $37 for 20 years, and over 13 inches $66 or $90, with damages of $25 a rod ($33 over 13 inches) on a new easement, and at least $899 for a 10-year contract; a power line, $28 a rod under 69 kV for a 10-year term, $42 at 69–137 kV, $70 at 138 kV and $98 above 138 kV, with damages of $14 to $28 a rod on a new easement, and at least $1,350. A rod is 16.5 ft, the charges are per line, per crossing, and the base rates may rise each September 1 with the CPI-U — what the state charges to cross its own land: not what a private easement fetches, not an appraisal, and not the charge on land the Permanent School Fund acquired or inside a city or its ETJ, where the rates are negotiated

- **What it is not.** What the state charges to cross its own land: not what a private easement fetches, not an
  appraisal. Nor is it the charge on land the Permanent School Fund acquired, or inside a city or its extraterritorial
  jurisdiction: there, the form says, the rates are negotiated. The schedule names its fiscal year. The base rates may
  rise each September 1 with the CPI-U, so the line says the year the form prints rather than calling it current. On
  2026-11-10 the Easements and Permits page's form still printed FY 2026, which ended on August 31; the Surface Leasing
  and Easements page's printed FY 2027 (below).
- **Checked.** A reader written apart from the builder read the schedule with `pdftotext -layout`, one line at a time,
  and its figures agree with the store in all 13 comparisons: the fiscal year, the four pipeline rows, the four power
  line rows, the minimums and the fees. The golden file holds the row at all eight parcels, every one in a Region 3
  county, read against it.

## How hard the ground shook at the parcel: USGS ShakeMap (2026-11-10)

The seismicity row counts the earthquakes ComCat locates near the parcel. It says nothing of how strongly any of them
shook the parcel itself, and says so: "not a ... ground-motion estimate". For an earthquake of note, USGS's ShakeMap is
that estimate. It maps the Modified Mercalli Intensity (MMI), the shaking as people feel it and buildings show it, across
the region around the event. It works from the magnitude, the location, ground-motion models and the stations that
recorded the event. The `shaking` row reads it at the centroid. It sits in the lens's disposal part beside the seismicity
row, because in the Delaware and Midland Basins the question of disposal and the question of earthquakes are the same one.

- **The store.** `build_shakemaps.py` asks ComCat for every earthquake of magnitude 4 or more since 2000-01-01
  in the seismicity store's box that carries a ShakeMap. On 2026-11-10 there were 177, and
  the list is held to ComCat's count.
  - For each event, the preferred ShakeMap's MMI grid is read and kept: the medium-resolution coverage, 1/60 of a degree
    (109 events). The older maps of version 3 publish no coverage, so their
    grid.xml is read instead, thinned to about the same spacing (68 events).
  - Each grid is held to its axes and its shape. A grid not reaching Texas's box is set aside and counted:
    0 were. 0 ShakeMaps published neither file.
  - 177 grids are kept in `data/water/shakemaps.json.gz`, the largest events being the M5.8 of
    2016-09-03 (14 km NW of Pawnee, Oklahoma), the M5.7 of 2011-11-06 (8 km NW of Prague, Oklahoma) and the
    M5.4 of 2022-11-16 (Coalson Draw, Texas).
- **The line.** Each grid that covers the centroid is read there by bilinear interpolation. The row gives the strongest
  intensity: its Roman numeral (ShakeMap's value rounded, so IV runs from 3.5 to 4.5), the event, and how far its
  epicentre lies. It then counts how many events reached MMI IV (light, felt indoors by many) or more there, and how many
  V (moderate). It is silent where no ShakeMap estimates MMI IV at the centroid: among the golden parcels, at
  the Kendall County parcel. At Orla:

> shaking: of the 177 earthquakes of M4 or more since 2000 whose USGS ShakeMap reaches Texas, the strongest shaking estimated at the centroid is MMI V (moderate, 4.9), from the M5.2 of 2023-11-08 at Coalson Draw, Texas, its epicentre 22.5 km away; 18 of them reached MMI IV or more here, 2 V or more (USGS ShakeMap, read 2026-11-10) — a model's estimate of the shaking at the centroid, not a measurement here, not a forecast, not a judgment of damage to any building, and no attribution of any earthquake to a cause

- **What it is not.** A model's estimate of the shaking at the centroid: not a measurement there, not a forecast of
  earthquakes to come, and not a judgment of damage to any building. ShakeMap marks where an estimate rests on few
  stations, and this keeps the estimate, not that uncertainty. Nor does it say what caused any earthquake: TexNet and the
  Railroad Commission study which earthquakes injection or completions induced, and the row says nothing of it.
- **Checked.** A reader written apart from the builder and the line read each kept event's other grid: ShakeMap's
  low-resolution coverage (1/30 degree), or the older maps' grid.xml at full resolution. It took the MMI at the nearest
  node rather than interpolating. At the eight golden parcels, it agrees with the line on the Roman numeral of the
  strongest shaking at all eight, the Kendall County parcel silent to both. It names the same strongest event at six of
  the seven where the row speaks. At Orla the two Coalson Draw events lie a tenth apart, and the events' full-resolution
  grids (1/120 degree) confirm the line's: 4.86 for 2023-11-08 against 4.76 for 2022-11-16. Its counts of events at MMI
  IV or more agree at five parcels. They differ by one at Orla (19 against 18; at V or more, 3 against 2) and at Fort
  Stockton (3 against 2), each an event within a tenth of the boundary. The golden file holds the row at all eight
  parcels, and records a count only where the two readers agree.

## The type check over every module (2026-11-10)

- **Until now** `platform/pyright.sh` named 47 files: the portal, the parcel engines and, since #94, `sitelines.py`
  and `present.py`. A type error in any other module, a builder, a line's reader or a QA tool, reached `main` unseen.
- **Now** it runs `platform/qa/type_ratchet.py`: Pyright 1.1.408 over every module of the program, 751 files in
  `platform/etl`, `platform/bulk`, `platform/portal`, `platform/qa`, `platform/deeds`, `platform/delinquency` and
  `platform/refresh_audit`, with `platform/launch_check.py` and the modules at the repository's root.
  - A file not on `platform/pyright_pending.txt` must have no error, and a file on it must still have one. Once it is
    clean it comes off (`sh platform/pyright.sh --prune`), and nothing goes on: the list only shrinks, and a new
    module is checked from its first commit.
  - The list holds the 188 files with an error today, 1,285 errors among them. The other 563 are held clean, the old
    list's 47 among them.
  - Left out: `test_etl.py`, whose 34,000 lines overflow Pyright's stack in its code-flow analysis and stop the whole
    run; and the film's scripts, the notebooks and the docs, which are not the program. Checking a module changes
    nothing in it, so the deed and delinquency modules are held where they stand.
- **The docstring fix, first.** 92 command lines in 92 modules took their description from the module's own docstring
  (`__doc__.split(...)`), which Pyright types as Optional, and 53 of those modules had no other error. Each such line
  now reads `(__doc__ or "")`: the same while the module has a docstring, and an empty description instead of an
  AttributeError where Python strips docstrings (`-OO`). The two builders #92 added, `build_haynesville_aus.py` and
  `build_usgs_water_proppant.py`, had that error and no other; #92's type check was `pyright.sh`'s list, which named
  neither.
- **The site lines' readers, second.** The 16 modules `sitelines.py` reads that still had an error, 30 among them, are
  clean: guards Pyright cannot follow written out (a store loaded without its grid, a projection missing with its
  rings, a share of agreeing wells the condition above has already tested), a None-safe key or a cast where every
  store's value is a string, an Optional annotation where None was always handled, and `# pyright:
  ignore[reportCallIssue]` on rasterio's `Window`, an attrs class whose constructor Pyright cannot see. Rendered
  before and after at 193 places (the 8 golden parcels, 25 towns and 160 random points in Texas), all 139 lines read
  the same, 26,827 renders; the changed functions give the same on 23 edge inputs (a missing value, an unknown code,
  an empty list). No module `sitelines.py` imports is on the list now.
- **The scoring engines, third.** The engines at the repository's root, the launch check and the portal's evidence
  module held 42 errors in 12 files, now none: guards written out, the weighted sum read over the live subscores as
  before, the connector lists built in one display, annotations that take what was always passed, and two helpers that
  hold a launch check's aggregate row and a regression check's score present. The engine regression suite's output is
  byte for byte the same before and after.
- **Measured against CI's packages.** Pyright's errors depend on the packages imports resolve to. This container has
  packages CI doesn't install (pandas and geopandas among them) and lacks three it does (access-parser, construct,
  tabulate). So the list was measured with `--pythonpath` on a virtualenv of exactly CI's set, `requirements.txt` and
  the portal stack at their pinned versions. On the container's own packages two files count otherwise:
  `census_growth_batch.py` (7 errors, from pandas' and geopandas' types; none in CI's set, where those imports don't
  resolve) and `build_pws_source_wells.py` (18, and 5 in CI's set).
- **The pinned version.** A bare `pyright` on this container's PATH is 1.1.414, and another version finds other
  errors. The check runs `python3 -m pyright`, the package CI pins, and stops on any version but 1.1.408. Re-run on
  1.1.408, `pyright.sh`'s list gives 0 errors at #92's, #93's and #94's heads, as recorded, and the modules #93 and
  #94 changed give 0.
- **Time.** Here 64 s and 2.2 GB for the 751 files; run 3333's full job took 16 s over the 47.
- **Tests,** the ETL suite's block: every module is in the scope and the ETL suite and the film's scripts are not; the
  list names each file once, each in scope, and none of the old list's 47; an error off the list fails, a listed file
  that is clean now fails, and so do a path listed twice, a file that is gone and the one file never checked;
  Pyright's report is read as each file's error lines and a count of warnings; `--prune` takes the clean and the gone
  files off and keeps the list's comments; another version than 1.1.408 fails; `pyright.sh` runs the check, and both
  of CI's jobs run `pyright.sh`.

## The modules the refresh jobs run, under the type check (2026-11-10)

- **What was left.** Once #95 put every module under Pyright, 30 of the modules a refresh job runs were still on
  `platform/pyright_pending.txt`, with 141 errors among them: 22 builders (`build_bracs`, `build_desal_supply`,
  `build_disposal`, `build_ghcn_precip`, `build_gw_pumpage`, `build_nclimdiv_county`, `build_oilfield_supply_wells`,
  `build_orphan_wells`, `build_plan_reviews`, `build_produced_water_permits`, `build_reservoir_history`,
  `build_reservoirs`, `build_rrc_api_locations`, `build_sdr_tech`, `build_seismicity`, `build_sra`,
  `build_surface_casing`, `build_swp_workbook`, `build_texnet_injection`, `build_twdb_recorder_wells`,
  `build_water_use_sources`, `source_check`) and 8 modules they import (`arcgis_pull`, `build_facilities`,
  `build_tx_map`, `environment_bulk`, `highway_bulk`, `restpull`, `roads_bulk`, `zipremote`). Each is clean now and off
  the list.
- **Annotations that say what a value always was.** The State Water Plan's county roll-up, the desal plants' TDS record,
  TexNet's tally, a water use county row and two lists of nearest matches are declared for what they hold; `_num`,
  `_tag_words` and `screened` take the None they always handled; `build_sdr_tech.build()` says it returns the pair it
  returns; and `positions.keep` is typed in two overloads, a number in and a number out, None in and None out (which
  also clears 2 of `build_district_well_registers.py`'s 4 errors). Every one of these modules defers its annotations
  (`from __future__ import annotations`), so no annotation is evaluated when it runs.
- **A refusal's status, read as its guard reads it.** Nine refusal messages printed `e.code` on an exception caught as
  an OSError or any Exception; the guard on the line above already read it as `getattr(e, "code", None)`, and the
  message now does too. Only an HTTPError carries a code, and only a 403 or 407 reaches the message.
- **Guards Pyright cannot follow, written out.** A well id that is None is not looked up (BRACS); a county the boundary
  layer holds is measured through its own shape (orphan wells, TexNet); the SRA shapefiles' shapes and records are held
  present; the surface casing rows' depths are read through `_depth()`, on the rows already kept for having one; a
  stream's member record and a header's columns are held present where the code above has set them; and shapely's
  point and segment arrays reach `STRtree` as the arrays they are.
- **Two error messages that could fail before saying what was wrong.** The pumpage and water use builders named the
  years an export held by sorting them, and a row with no year would have raised a TypeError over the message; they sort
  by text now, which orders four-digit years the same.
- **Checked.** Each changed file's syntax tree with its annotations removed: 3 of the 30 have no runtime change at all,
  and `build_rrc_api_locations.py` needed no change, `keep`'s overloads clearing its 2 errors. Each
  statement that does differ was run old against new on the same inputs (a missing key, None, blank and bad text,
  coordinates off the state, 4,000 random wells' casing rows, 86 TexNet wells against the county layer, a zip stream
  with a short row): all agree. The SRA store, built offline from the held shapefiles both ways, is byte for byte the
  same and equal to the store on disk. Pyright 1.1.408 gives 0 errors on the 31 files; the list holds 158 files, 1,142
  errors among them.

## Roads that came back as chords: the road pull's tolerance (2026-11-10)

- **What happened.** `access_bulk.pull_roads` asks TxDOT's roadway inventory to simplify each road to a tolerance
  (`maxAllowableOffset`): 0.0002 degrees for the nearest-road distance, 0.00002 for frontage. 5645c9a7 (2026-08-27) added
  that argument, and the page counter already carried its name, so the first page asked for 0 (no simplification) and
  the pages after it for 2000, 4000 … degrees: every road past a county box's first 2,000 segments came back as a
  straight chord between its two ends. Pyright found it once `access_bulk` came under the type check: an int assigned to
  a name declared a string.
- **What it reached.** `frontage_bulk`, which writes `parcel.road_frontage_ft` (an engine input, and what lets
  NO_LEGAL_ACCESS run), and `access_bulk`'s own nearest-road pass. `roads_bulk` and `highway_bulk`, which write today's
  nearest-road and highway distances, page on their own and fix the tolerance in the request: untouched. Llano's second
  page, fetched both ways: all 1,157 roads as chords, up to 1,891 m from where the intended tolerance draws them, 98 of
  them more than 100 m off. Frontage on the held counties' parcel boundaries, walked against both pulls: a county box
  of one page (Real 661 roads, Gillespie 1,946, Blanco 2,008) barely moves; Burnet (10,204 roads, the 8,204 past its first page chords)
  has 21–29% of its parcels' frontage move by more than 10 ft, and at 12 m its share with none falls from 63.7% to 59.2%;
  Travis (43,680 roads, 95% of them chords) has 68–78% move, and at 12 m 40.6% with none falls to 31.9%. None of the held county
  files carries `road_frontage_ft`: frontage was never run on them.
- **Fixed.** The page counter has its own name, and every page asks for the caller's tolerance. A road cache records
  its version and tolerance (`{version, offset, paths}`); one from before, a bare list with its chords, or one at
  another tolerance is pulled again. `access_bulk`'s fetch no longer retries a 403 or 407.
- **What to re-run.** Any `road_frontage_ft` written since 2026-08-27 was measured on chords. So was `frontage_bulk`'s
  threshold sweep (62% with no frontage at 6 m to 31% at 40 m), and its rule that a zero is a gap in the road layer
  rather than a finding rests on that sweep: `--sweep` should be run again before the rule is leaned on. Its docstring
  says so.
- **Tests,** the ETL suite: `pull_roads` pages by resultOffset to the short last page, and every page asks for the
  caller's tolerance (the code before asks for 0, 2000, 4000); a cache from before is pulled again, one at this version
  and tolerance is read, one at another tolerance is pulled again; `frontage_bulk` reads through the same cache; and a
  refusal stops at the first answer.

## A source that did not answer, run once more (2026-11-10)

- **Why.** Runner parity fails a source whose build fails, and a build fails, as it is built to, when its source's own
  server does not answer. On 2026-11-10 TCEQ's plan-review report timed out in the middle of a checks run and answered
  again five minutes later; `checks.sh` stopped at runner parity and was run again (the other 13 sources kept their
  passes). The same day's earlier run had lost levels to waterdatafortexas.org answering 503.
- **Now** `platform/qa/parity_changed.py` runs such a source once more, after the others: a failed run whose log shows
  the source's own server timing out, dropping the connection or answering 502, 503 or 504 (`unanswered()`). A run a
  server refused, with a 403 or 407 the network rule never asks again, is not run again, nor is one that failed in any
  other way. The second run decides, its pass is kept as any other, and the summary names the sources run twice.
- **Tests,** the parity self-test (`--self-test`, which `checks.sh` runs): a timeout and a 503 are run again; a
  refusal, a 407 among the words, a pass and a KeyError are not. Read over the day's two runs, it picks out exactly
  plan-reviews' timeout and levels' 503.

## The test day's oil, in barrels (2026-11-10)

The oil wells store (`build_oil_wells.py`, built 2026-11-09) takes each completion's latest W-10 or G-10 test from the
well tests store, which keeps the oil, and a gas well's condensate, in tenths of a barrel a day, as the two forms give
it (OLA001's daily oil and GSA018's condensate, each to one decimal) and as that store's layout says. The builder read
the tenths as barrels. So the oil_wells line said a well's test day made ten times the oil it did (Reagan's nearest
horizontal: "31 bbl/d of water with 150 bbl/d of liquid" for a test of 15.0 barrels of oil), and its water to date,
the test's water/oil ratio times the oil and condensate to date, was a tenth of what that ratio gives. The
produced_water_tests line reads the same store in barrels and was right; nothing else read the field.

- Measured: on the 16,418 oil wells on their own lease that produced through 2026-08 and have a W-10 test with oil,
  the test day as held was a median 17.2 times the well's own average daily oil over its last twelve months (10.5 to
  52.5 from the 10th to the 90th percentile); in barrels it is 1.72 times (1.05 to 5.25), a stabilized test day
  against a year that holds the downtime and the decline.
- Fixed: the store keeps the test day's oil in barrels (`oil_bpd`, to the tenth), and the ratio and the estimate from
  it; the line says oil for a W-10 and condensate for a G-10, to the tenth. The store is `oil-wells-2`. Rebuilt from
  the same downloads, every one of its 1,013,858 well bores is as it was but for those three fields on its 255,816
  tests (210,705 W-10s, 45,111 G-10s), 162,193 ratios and 37,851 water-to-date figures, each recomputed from the old
  record and equal to the new.
- The golden oil_wells rows at Gardendale, Tilden, Sandy Land and Reagan say their wells' test days anew: Gardendale
  3.1 and 197.0 bbl/d of oil where 31 and 1,970 were held, water to date roughly 191,400 bbl where 19,100; Tilden 36.7
  bbl/d of oil where 367 were held, water to date roughly 26,400 bbl where 2,600; Sandy Land 20.0 and 216.0 bbl/d of
  oil where 200 and 2,160 were held; Reagan 15.0 bbl/d of oil where 150 were held. The offset_design rows read none of
  the three fields; their text is unchanged and their stores' hashes are refreshed.
- The ETL suite holds it: a test of 400 bbl of water and 200 tenths of a barrel of oil is 20.0 bbl/d of oil, a ratio
  of 20 and 8.0 million bbl of water to date on 400,000 bbl of oil; a G-10's test day says condensate.

## The formation each horizontal landed in (2026-11-10)

The design read left out where a horizontal's lateral runs. A well's completion filings top the formations its bore
went through (the Full Wellbore file's formation record, `forms` in the wells store), and its FracFocus job gives the
true vertical depth of the lateral where it and RRC's total depth for the well agree within 10% (325 of the read's
wells disagree by more, and are not named). `oildesign.landing_of` now names the formation each horizontal landed in,
and the design read and the `offset_design` line both take it.

- **The rule.** The deepest of the play's target formations whose top lies at or above that depth: in the Midland
  Basin the San Andres, Clear Fork, Spraberry, Dean, Wolfcamp and the formations below it; in the Delaware the
  Delaware Mountain Group, Bone Spring, Wolfcamp and below it; in the Eagle Ford play the Austin Chalk, Eagle Ford and
  the Buda and below; in the Haynesville the Cotton Valley and the Haynesville or Bossier; in the Barnett the Barnett
  and below it. A top is the well's own, the shallowest its filings give for the formation (up to 100 ft below the
  depth counts: a top read in measured depth, or rounded), else the median top filed by at least three well bores
  within 3,000 m of it. A filed name is read without its remarks (" - H2S"), as the formation in its brackets
  ("GIDDINGS (AUSTIN CHALK-3)"), and without a leading top or bench word ("TOP OF WOLFCAMP", "LOWER SPRAYBERRY"); a
  base ("BASE DEAN", "B/WOLFCAMP") is never read as a top.
- **Why the wells around it.** A filing often stops at the formation above the one the well was drilled for. On their
  own tops alone, 445 of the Delaware Basin's horizontals sat in the Delaware Mountain Group, a median 6,301 ft above
  their laterals; with the tops filed around them, 31 do.
- **Checked against the field names.** For 7,126 of the 12,738 wells the RRC field name states a formation (the
  Spraberry and Wolfbone trend areas do not); the rule names a target for 6,632 of them, and 5,783 agree (87.2%),
  against 79.0% from each well's own tops alone. The field names are read in memory, counted and dropped, and
  `build_oil_design.py` repeats the check wherever the horizontal permits file is held.
- **Where they landed.** Of the 12,738: the Wolfcamp 5,791, the Eagle Ford 2,060, the Spraberry 1,200, the Bone Spring
  721, the Haynesville or Bossier 441, the Austin Chalk 369, the Barnett 261, the Dean 220, the Cotton Valley 183,
  below the Wolfcamp 159 and the rest fewer; 288 lie above every target top known around them, and 786 are not named
  (307 of them in no play the rule names).
- **In the model.** The landing formation is context now. On the same blocks, folds and buffer: R² 0.394 ± 0.084 on
  context alone and 0.431 ± 0.076 with design, a gain of 0.037 ± 0.011 from design, positive in every fold (0.022 to
  0.055). Design still explains output beyond place, depth, vintage, parent/child status and the formation a well
  landed in, and each play's response to proppant and water is read with each well's landing as it was.
- **By formation.** Each play's median first 12 months per 1,000 ft of lateral by where its wells landed: the Midland
  Basin's Wolfcamp 20,953 BOE (3,331 wells) and Spraberry 18,285 BOE (1,200 wells); the Delaware's Wolfcamp 31,816 BOE
  (2,460 wells) and Bone Spring 23,601 BOE (721 wells); the Eagle Ford play's Eagle Ford 22,462 BOE (2,060 wells) and
  Austin Chalk 30,613 BOE (369 wells); the Haynesville or Bossier 70,422 BOE (441 wells) and the Cotton Valley 39,710
  BOE (183 wells). Medians of what was drilled where and when, not a ranking of the rock.
- **Curves by formation.** Where at least 300 of a play's wells landed in one formation, the read keeps that
  formation's own response to proppant and water, over its own wells, and the line says it where more than half of a
  parcel's offsets landed there: in the Midland Basin output per foot changes +9% from 1,750 to 2,500 lb/ft of
  proppant for the Wolfcamp's 3,331 wells and +0% from 1,750 to 2,250 lb/ft for the Spraberry's 1,200, and +7% from 40
  to 60 and +16% from 35 to 50 bbl/ft of water, where the play's 5,171 together read +8% from 1,750 to 2,500 lb/ft and
  +7% from 40 to 60 bbl/ft.
- **The line.** `offset_design` says where its offsets landed ("the Wolfcamp 30, the Bone Spring 8 (1 not named)" at
  the Reeves County golden parcel), the best quarter's landing beside its design, and the play's median for each
  formation its offsets landed in that holds at least 30 of the play's wells. It says the landing formation is named
  from filed tops, not the bench within it.
- **The oil wells line.** `oil_wells` names the formation its nearest horizontal landed in, by the same rule.
- **Checked at the golden parcels.** A reader written apart from `oildesign.py` and `oil_sources.py`, from the raw
  Full Wellbore file with its own reading of the names and pyproj's geodesic, gives the same landing for all 93
  offsets at the four golden parcels that have them and for each parcel's nearest horizontal; the parcels'
  `offset_design` and `oil_wells` rows are rewritten with it.
- **Not in it.** The bench within a formation (the Wolfcamp A from the B, the second Bone Spring sand from the third):
  the filings rarely top one.

## The test day's gas, and a gas well's water by it (2026-11-10)

Both forms report the test day's gas, in MCF a day: a W-10's (OLA001's W10-DAILY-GAS, an oil well's casinghead gas)
and a G-10's (GSA018's G10-DLY-GAS). The well tests store read it, to tell a test that reported production from one
that reported none, and dropped it. It keeps it now (`well-tests-2`), and the oil wells store carries it
(`oil-wells-3`).

- The tests store, rebuilt from the same W-10, G-10 and Full Wellbore files, is the store before it row for row: its
  258,588 completions, tests, states, water and oil the same, the gas beside each. Layer 9 of the RRC GIS viewer, read
  again, moves 3 surface holes 27 m. On their latest tests that reported production, 90,246 of 145,349 oil wells
  report casinghead gas and 35,248 of 35,251 gas wells their gas.
- The oil_wells line says a test day's gas beside its oil or condensate, and its water to its oil (an oil well's
  barrels a barrel of oil) or to its gas (a gas well's barrels a million cubic feet). A gas well's water to date, a
  rough figure, is its test's water/gas ratio times its gas and casinghead gas to date, where it was its
  water/condensate ratio times its oil and condensate: on the 14,471 gas wells on their own lease with both figures
  above zero, the new is a median 0.86 times the old (0.27 to 7.41 from the 10th to the 90th percentile). 6,566 gas
  wells have one for the first time (6,446 with no condensate on test, 120 with none to date), and 9 have none now (3
  with no gas on test, 6 with none to date). An oil well's ratio and figure are as they were.
- A G-10 that reports its gas and neither condensate nor water is not read as a measurement of none. 11,204 gas wells'
  latest tests did. Of the 11,196 on their own lease, 3,651 (33%) made condensate or oil in their last 12 months,
  which such a test's zero does not show; for the rest, the files cannot tell a zero measured from one not reported.
  Such a test gets no ratio and the well no water to date; the line says it reported gas alone.
- The oil wells store, rebuilt from the same downloads, is the store before it but for each test's gas and a gas
  well's ratio and water to date, each recomputed from the new record and equal to it: 23,724 gas wells' water/gas
  ratios, a median 69 bbl a million cubic feet (0 to 924).
- The golden oil_wells rows at Orla, Gardendale, Tilden, Sandy Land and Reagan say their test days anew: Orla's
  "latest test (G-10, 2026-06-06): 1,777 mcf/d of gas, no condensate or water reported" (where it said no test
  before); Gardendale's "latest test (W-10, 2026-07-29): 6 bbl/d of water with 3.1 bbl/d of oil and 33 mcf/d of gas
  (1.9 bbl of water a barrel of oil)"; "latest test (W-10, 2025-10-19): 138 bbl/d of water with 197.0 bbl/d of oil and
  457 mcf/d of gas (0.7 bbl of water a barrel of oil)"; Tilden's "latest test (W-10, 2026-01-19): 6 bbl/d of water
  with 36.7 bbl/d of oil and 48 mcf/d of gas (0.2 bbl of water a barrel of oil)"; Sandy Land's "latest test (W-10,
  2025-05-02): 870 bbl/d of water with 20.0 bbl/d of oil and 593 mcf/d of gas (43.5 bbl of water a barrel of oil)";
  "latest test (W-10, 2026-04-26): 1,644 bbl/d of water with 216.0 bbl/d of oil and 0 mcf/d of gas (7.6 bbl of water a
  barrel of oil)"; Reagan's "latest test (W-10, 2026-01-18): 31 bbl/d of water with 15.0 bbl/d of oil and 70 mcf/d of
  gas (2.1 bbl of water a barrel of oil)".
- The ETL suite holds it: an oil well's 300 mcf/d of gas beside its 20.0 bbl/d of oil and its 20.0 bbl of water a
  barrel; a gas well's 30 bbl of water to 600 MCF, 50 bbl a million cubic feet and 25,000 bbl to date on 500,000 MCF;
  a G-10 that reported its gas alone (no ratio, no water to date); and a test from a store before the gas was kept.

## The water a new well makes, on its offsets' latest tests (2026-11-10)

With the test day's oil in barrels and its gas kept (above), a well's latest test gives its water against what it
made: an oil well's barrels of water a barrel of oil (its W-10), a gas well's barrels a million cubic feet of gas (its
G-10). The design read (`design-read-3`) keeps them for each play and each formation its wells landed in, in a well's
first two years on production and after, each said from 20 tested wells or more; of its 12,738 wells, 6,981 tested as
oil wells and 2,821 as gas wells on a latest test that gives a ratio (one that reported its oil, or its gas and some
liquid). The offset_design line says the offsets' own median, where four or more of them tested as one kind, beside
the play's, or the formation's where most of the offsets landed in it and the read holds it: the Midland Basin's
Wolfcamp oil wells tested a median 1.7 bbl of water a barrel of oil in their first two years on production and 1.9
after; the Delaware Basin's oil wells 4.0 and 3.4, and its gas wells 555 and 626 bbl a million cubic feet.

| play | wells | kind | in their first two years on production | after that |
|---|---|---|---:|---:|
| Permian (Midland) | all its wells | oil wells, bbl a barrel of oil | 2.0 (1,134) | 1.9 (3,536) |
| Permian (Midland) | landed below the Wolfcamp | oil wells, bbl a barrel of oil | — | 1.6 (37) |
| Permian (Midland) | landed in the Dean | oil wells, bbl a barrel of oil | 1.7 (64) | 1.7 (145) |
| Permian (Midland) | landed in the Spraberry | oil wells, bbl a barrel of oil | 2.4 (386) | 2.3 (760) |
| Permian (Midland) | landed in the Wolfcamp | oil wells, bbl a barrel of oil | 1.7 (629) | 1.9 (2,452) |
| Permian (Delaware) | all its wells | oil wells, bbl a barrel of oil | 4.0 (206) | 3.4 (1,008) |
| Permian (Delaware) | all its wells | gas wells, bbl a million cubic feet | 555 (182) | 626 (1,225) |
| Permian (Delaware) | landed in the Bone Spring | oil wells, bbl a barrel of oil | 3.7 (78) | 3.2 (288) |
| Permian (Delaware) | landed in the Bone Spring | gas wells, bbl a million cubic feet | 842 (47) | 784 (202) |
| Permian (Delaware) | landed in the Delaware Mountain Group | oil wells, bbl a barrel of oil | — | 3.7 (20) |
| Permian (Delaware) | landed in the Wolfcamp | oil wells, bbl a barrel of oil | 4.5 (101) | 3.3 (595) |
| Permian (Delaware) | landed in the Wolfcamp | gas wells, bbl a million cubic feet | 523 (125) | 607 (990) |
| Eagle Ford | all its wells | oil wells, bbl a barrel of oil | 0.5 (263) | 0.3 (750) |
| Eagle Ford | all its wells | gas wells, bbl a million cubic feet | 54 (146) | 16 (767) |
| Eagle Ford | landed below the Eagle Ford | oil wells, bbl a barrel of oil | — | 0.1 (34) |
| Eagle Ford | landed in the Austin Chalk | oil wells, bbl a barrel of oil | 0.4 (30) | 0.3 (87) |
| Eagle Ford | landed in the Austin Chalk | gas wells, bbl a million cubic feet | 36 (48) | 22 (115) |
| Eagle Ford | landed in the Eagle Ford | oil wells, bbl a barrel of oil | 0.5 (208) | 0.3 (594) |
| Eagle Ford | landed in the Eagle Ford | gas wells, bbl a million cubic feet | 60 (89) | 16 (588) |
| Haynesville | all its wells | gas wells, bbl a million cubic feet | 78 (51) | 58 (228) |
| Haynesville | landed in the Cotton Valley | gas wells, bbl a million cubic feet | — | 107 (80) |
| Haynesville | landed in the Haynesville or Bossier | gas wells, bbl a million cubic feet | 84 (43) | 47 (145) |
| Barnett | all its wells | gas wells, bbl a million cubic feet | 164 (49) | 65 (88) |
| Barnett | landed in the Barnett | gas wells, bbl a million cubic feet | 119 (26) | 62 (58) |

(Each cell is the median and, in brackets, the wells; a dash, fewer than 20.)

Some oil wells' latest tests report no water at all. The read keeps them as the forms give them, in its medians and
quartiles, and counts them in each cell (`none`); the line says how many of the offsets' tests did. Of the oil wells
tested in each play, those reporting no water: the Permian (Midland) play's 1% (54 of 4,670); the Permian (Delaware)
play's 1% (7 of 1,214); the Eagle Ford play's 13% (134 of 1,013).

- At the golden parcels the line says: Orla, 12 of them tested as gas wells (1 reporting no water), a median 384 bbl
  of water a million cubic feet of gas (the Permian (Delaware) play's Wolfcamp wells: 523 in their first two years on
  production (125 wells), 607 after that (990 wells)); 18 of them tested as gas wells reporting their gas alone, no
  condensate or water, which gives no ratio; Stanton, 26 of them tested as oil wells (2 reporting no water), a median
  1.4 bbl of water a barrel of oil (the Permian (Midland) play's Wolfcamp wells: 1.7 in their first two years on
  production (629 wells), 1.9 after that (2,452 wells)); Reagan, 19 of them tested as oil wells, a median 2.4 bbl of
  water a barrel of oil (the Permian (Midland) play's Wolfcamp wells: 1.7 in their first two years on production (629
  wells), 1.9 after that (2,452 wells)).
- Checked apart (`indep_water.py`, nothing of the builders' imported): each offset's keys read from the raw Full
  Wellbore file as wba091 lays its completion and well-ID segments out, its tests from the raw W-10 and G-10 files as
  OLA001 and GSA018 lay them out (the oil and condensate in tenths), its latest in the store's window: the 79 of the
  93 offsets at the 4 parcels that filed a test agree with the store in date, form, water, oil and gas, and so do the
  medians the line says.
- What it is not: one test day a well, its latest, so a ratio of that day, not of a year's water; an oil lease's only
  producing well may file no test, and a gas well at or under 100 MCF a day may not; a G-10 that reported its gas and
  neither condensate nor water gives no ratio and is not in it (the line counts four or more such offsets apart); not
  a forecast of a new well's water.

## The frac water the wells permitted near a parcel would take (2026-11-10)

The demand part counted the drilling permits near a parcel and said nothing of the water their wells would use. The
`frac_water_ahead` line (`fracahead.py`) does, as an estimate: within 5 and 10 mi, the horizontal wells the Railroad
Commission permitted to be drilled or re-entered in the 24 months to its Drilling Permit Master of 2026-11-07, not
expired by it, each API number once at its latest permit, that no frac job has reached. A well is reached where
FracFocus (its file of 2026-10-29) holds a job for it that ended on or after the permit's issue date, or where the
Full Wellbore file shows its well bore completed since then: a job is disclosed weeks after it ends, and at the golden
parcels 100 of the 1,199 wells permitted within 10 mi are completed with no job disclosed yet, against 566 that
FracFocus shows fracked. What the 533 left would take is the play's median job: the base water of its horizontal jobs
disclosed with a volume that ended in the 24 months to FracFocus's file, each in the play the design read names for
where it lies, from 50 jobs or more, the middle half beside it.

| play | horizontal jobs | median job, million gallons | middle half |
|---|---:|---:|---|
| Permian (Midland) | 4,994 | 22.5 | 18.8 to 29.1 |
| Permian (Delaware) | 2,112 | 21.6 | 18.0 to 26.3 |
| Eagle Ford | 2,113 | 18.7 | 13.6 to 23.7 |
| Haynesville | 404 | 34.7 | 25.6 to 42.6 |
| Barnett | under 50 | — | — |

- At the golden parcels: Orla, 35 of 116 within 5 mi and 152 of 317 within 10 mi not reached (69 of those spudded);
  Gardendale, 16 of 32 within 5 mi and 134 of 240 within 10 mi not reached (57 of those spudded); Fort Stockton, none
  permitted within 5 mi and 3 of 5 within 10 mi not reached (3 of those spudded); Tilden, 2 of 12 within 5 mi and 16
  of 47 within 10 mi not reached (10 of those spudded); Stanton, 37 of 42 within 5 mi and 135 of 327 within 10 mi not
  reached (75 of those spudded); the Hill Country control, none permitted within 10 mi (the line is silent); Sandy
  Land, 15 of 31 within 5 mi and 36 of 84 within 10 mi not reached (23 of those spudded); Reagan, 26 of 49 within 5 mi
  and 57 of 179 within 10 mi not reached (44 of those spudded). Stanton's would take roughly 2,600 acre-feet within 5
  mi and 9,300 within 10 mi, at the Midland Basin's median job of 22.5 million gallons.
- Checked apart (`indep_fwa.py`, nothing of the readers imported): the permit, FracFocus and oil wells stores read as
  JSON, distances on the GRS80 ellipsoid by pyproj, the play by the design read's place rule written out; every ring's
  counts and every play's median agree with the line at all 8 parcels.
- What it is not: an estimate from a median job, as if each permitted well were drilled and fracked like the play's
  middle job; not an operator's plan, a forecast of drilling or of water bought, nor water the parcel holds or could
  sell. A permit may expire undrilled, and a well fracked after FracFocus's file and not yet filed as completed is
  counted as not reached.

## The water the floods near a parcel inject: enhanced recovery on Form H-10 (2026-11-10)

The disposal part said where a field's produced water goes into disposal wells and nothing of the floods, which take
it too: a waterflood, or the water of a CO2 flood, injected into the formation the field produces from to recover more
oil. The UIC store (`uic_wells.json.gz`, read 2026-11-02) holds those wells already, type 3 in the Commission's codes,
secondary or tertiary recovery, with what each reported on Form H-10. The `enhanced_recovery` line (`recovery.py`,
reading the store through `uic.py`'s own load) says within 5 and 10 mi how many there are, how many have an active
permit, how many reported in the store's window (August 2024 to July 2025) and the liquid barrels they reported, a
day's average over the window, the median permitted top of the intervals of those that reported a volume, the disposal
wells' barrels over the same months and rings beside them, and the nearest active well's permit beside its reports.

| parcel | wells within 5 mi | active | reported | bbl | wells within 10 mi | reported | bbl | disposal wells' bbl, 5 mi | 10 mi |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Orla | 35 | 15 | 16 | 41,110 | 253 | 32 | 304,691 | 201.1 million | 508.4 million |
| Gardendale | 9 | 3 | 3 | 418,636 | 1,627 | 970 | 89.5 million | 6.5 million | 18.3 million |
| Fort Stockton | 52 | 18 | 18 | 434,269 | 210 | 45 | 1.6 million | 126,535 | 17.2 million |
| Tilden | 0 | 0 | 0 | 0 | 10 | 0 | 0 | 2.2 million | 14.7 million |
| Stanton | 4 | 0 | 0 | 0 | 33 | 1 | 15,597 | 42.7 million | 160.7 million |
| the Hill Country control | none within 10 mi | | | | | | | | |
| Sandy Land | 1,425 | 987 | 998 | 60.8 million | 3,337 | 2,319 | 189.1 million | 3.9 million | 22.0 million |
| Reagan | 3 | 0 | 0 | 0 | 53 | 11 | 358,618 | 11.9 million | 54.8 million |

- Statewide, 32,075 of the store's 88,081 recovery wells reported 2.80 billion bbl of liquid over the window, against
  7.95 billion from 10,673 of its 36,942 disposal wells: the floods took 26% of the liquid the two kinds reported.
- Where the floods are, they outweigh disposal: within 5 mi of Sandy Land they reported 15.6 times the disposal wells'
  barrels, and within 10 mi of Gardendale 4.9 times. Where they are not, the line says so: within 10 mi of Stanton, 1
  of 33 reported, 15,597 bbl beside the disposal wells' 160.7 million.
- Checked apart (`indep_er.py`, nothing of `recovery.py`, `uic.py` or `pointgrid.py` imported): the store read as JSON
  by its layout, distances on the GRS80 ellipsoid by pyproj; every ring's counts and barrels, the disposal wells'
  barrels and the nearest active well agree with the reader at all 8 golden parcels.
- What it is not: liquid barrels as operators reported them. A waterflood's liquid is water, its reservoir's own
  produced water returned or water brought in, fresh, brackish or produced elsewhere, and the H-10 does not say which;
  the store keeps no gas volume, so a CO2 flood's gas is not counted. Permitted is not injected, and a month not
  reported is not a zero.

## The oil and water builders and the QA readers, under the type check (2026-11-10)

- **What was left.** After #96, 30 of the files on `platform/pyright_pending.txt` were builders run by hand and the
  readers the golden checks are made with, 152 errors among them: eleven builders and `oil_sources`, the module the oil
  wells, the design read and the H-8 losses read RRC's files through (`build_aquifer_exemptions`,
  `build_drilling_permits`, `build_fracfocus`, `build_h8_spills`, `build_oil_wells`, `build_permian_aus`,
  `build_produced_water_chem`, `build_spills`, `build_tri_releases`, `build_wqp_results`, `build_wqp_stations`), 79
  errors; and 18 readers in `platform/qa`, 73. Each is clean now and off the list. No refresh job runs any of them
  (runner parity reaches no source from them), and no store moves.
- **What the builders say.** The Full Wellbore reader's well bore, completion and filing are declared for the dicts
  they are and its member lines for the iterator they are; the spill register's sites, a drilling permit's fields and
  the Permian assessment units' shape records likewise; a workbook's cells are the values openpyxl hands back (USGS's
  produced-water chemistry), and a CSV row's are text or None (the portal's stations). Where the code already rests on
  a value, a cast says so: the H-8 workbook's year from its name (every workbook RRC posts is h8s-YYYY.xlsx), TRI's
  answer where none may be absent, an aquifer exemption's area (a missing one is None, which `float()` refuses as
  before), a well's field from its permit, and a county's distance where the county is one the boundary layer holds
  (FracFocus). `build_fracfocus` holds a table's column map present, as `classify` sets it for every table it names,
  with two asserts.
- **One reader's branches, nested.** `oil_sources.wellbores` tested a casing, perforation, liner or form segment's
  filing in the first of five branches, a test Pyright could not carry into the other four; the four segments sit
  under the one test now. Run old against new over the held Full Wellbore file, the two give the same 1,214,063 well
  bores and the same counts.
- **The QA readers.** The same kinds of edit: a regex match held where the row or the file names it, a workbook's cells
  as values, a distance on a county the layer holds, a fetch declared to return the answer it returns, and a filter on
  pyshp's records that drops nothing (pyshp yields None only with `deleted_as_None`). `daily_injection_check`'s
  `half_text` said it returns two values; it returns three, and says so. Three refusal messages read `e.code` as their
  guard does, `getattr(e, "code", None)`, and `fracfocus_check` names `urllib.request` in the function whose own
  `import urllib.error` rebinds the package there (the module imports it at its top).
- **The Water Quality Portal, under the network rule.** `build_wqp_stations` and `build_wqp_results` asked the portal
  again on any answer but a 200, a 403 and a 407 among them, four times in all: round 6 brought the rule to the eight
  refresh clients that retried a refusal (step 54b), and these two, run by hand, were not among them. They keep it now
  (`netrule.py`): a 403 or 407 is refused at the first answer and never asked again, any other client error but a 429 is
  raised at once, and a reset, a timeout, a 429 or a server error is asked again, three more times at most. Through the
  ETL suite's new block, a 403, a 407 and a 404 are each asked once (the code before asked each four times), and a 503,
  a reset and a 429 before a 200 reach it on the fourth ask, as before.
- **Checked.** Each file's syntax tree with its annotations removed and each cast read as the value it casts, against
  the files as they were: 16 differ only by a typing import and `qa_wells.py` not at all; four more differ by a typing
  import and a return annotation evaluated where the function is defined (three `-> Any` and `half_text`'s), as
  `fracfocus_check.py` does beside its import (`-> Any`). The statements that do differ are the nesting, the two
  asserts, the pyshp filter, the three refusal messages, the import and the network rule. Pyright 1.1.408 on CI's
  packages gives 0 errors on the 30 files; the list holds 127 files, 988 errors among them.

## Carbon storage near a parcel: the Railroad Commission's Class VI applications and notices (2026-11-10)

A Class VI well stores carbon dioxide in a deep saline formation below every underground source of drinking water, and
the Railroad Commission has held the program in Texas since 2025-12-15 (16 TAC chapter 5, subchapter B; EPA's
applications here passed to it). A storage project fills the pore space of a formation that can reach under
neighbouring land, and its area of review reaches miles from its wells; in the Permian Basin the approved project
injects into the Lower San Andres, the formation the shallow disposal wells use. A new store, `class_vi.json`
(`build_class_vi.py`, read 2026-11-10), reads RRC's Class VI Application Tracker by column, the PDF its CO2 storage
page names "Class VI Application List" (last updated 2026-11-05), and each project its notices page lists, with the
English fact sheet's injection wells, the CO2 planned and the area of review. The `carbon_storage` line (`classvi.py`)
says the nearest injection well of a noticed or approved project within 50 mi, with its standing, wells, formation,
interval, tonnage and area of review, the others within the reach, and the applications in the county and the counties
that touch it, which no notice places yet.

| permit | counties | formation | interval, ft TVD | wells (placed by the sheet) | CO2 planned | area of review | standing |
|---|---|---|---|---:|---|---:|---|
| 57099 | Upton | Devonian | 12,200–13,849 | 1 (1) | 11.9 MMT over 12 years | 5 sq mi | draft permit noticed; tracker: drafting response to comments |
| 57803 | Jefferson | Fleming, Upper Frio | 3,340–8,455 | 3 (3) | 53 MMT over 13 years | 10.2 sq mi | draft permit noticed; tracker: hearing |
| 57900 | Chambers, Liberty | Frio, Hackberry | 7,346–8,286 | 6 (6) | 157.2 MMT over 20 years | 22 sq mi | draft permit noticed; tracker: public comment period closed |
| 58339 | Jefferson (offshore) | Lower Miocene 1 & 2 | 5,850–9,150 | 6 (5) | 121.5 MMT over 20 years | 22 sq mi | draft permit noticed; tracker: public comment period |
| 58608 | Jefferson, Liberty | Frio, Fleming | 4,188–7,687 | 3 (3) | 25.3 MMT over 11 years | 10 sq mi | draft permit noticed; tracker: public comment period |
| 59502 | Ector | Lower San Andres | 4,402–5,177 | 3 (3) | 9.11 MMT over 12 years | 4.8 sq mi | approved 2026-08-20 (amends 55294, approved 2025-10-16) |

- The tracker lists 20 applications in 15 counties: 4 on hold by operator, 4 under review, 3 pending operator
  response, 2 approved, 2 public comment period, 2 withdrawn, 1 drafting response to comments, 1 hearing, 1 public
  comment period closed. 6 projects are at the notice of a draft permit or approved, with 21 injection wells placed by
  their sheets; the other 14 have no position until RRC notices them, and the line says them by county.
- Read by hand against the documents as printed: the tracker's 20 rows (a wrapped county or status goes to the row
  whose tracking number it flanks), and each sheet's well table, tonnage, injection years and area of review. Permit
  58339's tracker row counts 6 wells and its sheet places 5.
- At the golden parcels the line speaks at 4: Gardendale, 26.6 mi from Ector County's approved project; Reagan, 33.9
  mi from Upton County's noticed project; Stanton, 37.3 mi from Upton County's noticed project, with Gaines County's
  application beside it; and Sandy Land, from Gaines County's application alone. It is silent at the other 4 (Orla,
  Fort Stockton, Tilden, the Hill Country control), where no noticed well lies within 50 mi and no live application
  names the county or a neighbouring one (Orla's neighbour, Loving County, holds a withdrawn one).
- Checked apart (`indep_cvi.py`, nothing of `classvi.py`, `build_class_vi.py`, `countyplace.py` or `pointgrid.py`
  imported): the store read as JSON, distances on the GRS80 ellipsoid by pyproj, the counties that touch each from the
  boundary file by shapely; every parcel's projects within 50 mi, county and neighbouring applications agree with the
  reader at all 8 golden parcels.
- Not kept: the operator's, the project's and the wells' names (some well names are a surface owner's or a lease's),
  the ranch, survey, abstract, block and section a sheet names, and the docket number.
- What it is not: an application is not a permit and a permit is not injection. The tonnage is the operator's plan,
  and an area of review is the operator's modelled reach for finding and fixing old wells, re-evaluated every five
  years: not a plume boundary, an easement, a pore-space right or a finding about any tract in it.

## Storage and brine mining wells near a parcel: RRC's UIC types 5 to 8 (2026-11-10)

The UIC store holds the wells the Railroad Commission permits for underground storage and brine mining beside its
disposal and recovery wells, and no line read them. A salt cavern, for storage or from brine mining, is dissolved out
of a salt formation with fresh water and stays when its well is plugged, and gas is stored in depleted reservoirs too;
a parcel next to them has neighbours under the ground as well as on it. A new line, `storage_brine`
(`storagewells.py`, on the UIC store already held, read through uic.py's own load), counts within 1 and 5 mi the wells
of each kind and those with an active permit (an active permit and no plugging report, as the disposal and recovery
lines count them), and gives the nearest active well's kind, permitted pressure and interval.

| type | what RRC permits it for | wells | with an active permit | placed | most of those placed, by county | median permitted top, ft |
|---|---|---:|---:|---:|---|---:|
| 5 | liquid or liquefied hydrocarbons stored in a salt cavern (Statewide Rule 95) | 775 | 485 | 479 | Chambers 167, Brazoria 132, Jefferson 44, Hutchinson 25 | 2,064 |
| 6 | natural gas stored in a depleted or productive reservoir (Rule 96) | 488 | 317 | 315 | Harrison 79, Jack 58, Harris 35, Gaines 27 | 6,126 |
| 7 | gas stored in a salt cavern (Rule 97) | 135 | 110 | 110 | Liberty 21, Jefferson 18, Anderson 14, Matagorda 14 | 3,455 |
| 8 | brine mining: fresh water injected to dissolve salt, the brine produced (Rule 81) | 349 | 172 | 171 | Brazoria 47, Matagorda 14, Reeves 14, Howard 8 | 2,200 |

- **Type 8 is read as brine mining.** RRC's UIC database manual (uia010) names types 1 to 7 and not 8, and the store
  keeps 8 unnamed. RRC's own UIC query lists eight injection types: the manual's seven and Brine Mining. And RRC's
  well map, asked on 2026-11-10 for each type's API numbers (its public viewer's well layer, by API), shows 120 of the
  289 type-8 wells it places with a brine-mining symbol (88 Brine Mining, 21 Plugged Brine Mining and the rest storage
  or disposal from brine mining), against 12 of the 1,148 wells of types 5 to 7; most of type 8's other symbols are
  what the map first recorded for the hole (67 dry holes, 23 permitted locations, 20 plugged oil wells) or the storage
  a mined cavern can be permitted for afterwards (41 storage wells). The line names the reading where it uses it.
- **API numbers.** 6,655 of the store's 126,780 UIC numbers carry the county's code and 00000 where an API number
  goes, a permit not tied to a drilled well's number. uic.py's helper wrote them as 42-ccc-00000, so the disposal and
  recovery lines could give a nearest well an API number it does not have (none of the golden rows did); it now says
  the API is not given, for all three lines. The TexNet injection builder imports uic.py and joins its wells to their
  permits by UIC and API number, not through the helper, so its store does not move; runner parity runs it all the
  same.
- At the golden parcels the line speaks at 6 and is silent at 2 (Tilden, the Hill Country control). Stanton has 7
  brine mining wells within 5 mi, 3 with an active permit, and 2 within a mile, both plugged; Sandy Land, the only one
  with storage near it, has 2 liquid storage wells in a salt formation within 5 mi, none with an active permit, beside
  a brine well 0.8 mi away, plugged.
- Checked apart (`indep_storage.py`, nothing of `storagewells.py`, `uic.py` or `pointgrid.py` imported until the
  comparison): the store read as JSON by its own row layout, distances on the GRS80 ellipsoid by pyproj; every
  parcel's counts by kind within 1 and 5 mi, active permits and nearest well agree with the reader at all 8 golden
  parcels.
- What it is not: a permit, not a cavern. The store holds no cavern's size, product or pressure history; the storage
  wells' monthly report (Form H-10H in RRC's UIC manual) is not in it, and the line reads none of the H-10 volumes the
  store holds for some reservoir gas storage wells; nearness is not a finding about subsidence, a sinkhole or the
  parcel's groundwater. Operator, lease and field are not read, as for the store's other lines.

## The line linter: wording only other places show (2026-11-10)

The golden parcels are eight places read by hand, and a row's wording is only ever seen there; a plural or a
placeholder that only some other place produces stays unseen. `platform/qa/line_lint.py` renders every row of the
oilfield lens, and the oil rows beside it, at random points in the oil counties (seeded, so a run repeats) and lists
each piece of text that matches a defect's pattern: a placeholder API number, None or nan, an empty value, an unfilled
format, a count of one with a plural noun, "1 of the 1", a doubled word or space; and every row that raises.

- At 120 points (seed 7) the 31 rows spoke 2,593 times. Before this change the oil wells row gave a formation topped
  by one well as "1 wells" 35 times; the frac row said "as 1 of the 1 jobs" 4 times where the one job on FracFocus's
  4.0 form states its water sources; and the frac water ahead row said "1 of the 1 permitted" 3 times where one
  horizontal permit lies in a ring, which now reads "the one permitted" (the suite's own pin on that case moved with
  it). The placeholder API number had been found the same day, in the storage line's work (above). After it, no row
  matches a pattern and none raises. - The ETL suite runs the patterns' own test, the golden rows as the fixture keeps
  them through every pattern (none matches), the frac row's one-job case on the FracFocus block's own jobs, and the
  frac water ahead row's rings with one permit. - What it is not: a pattern catches the defects it names, not every
  awkward sentence, and a row it passes is not thereby read; the golden parcels stay the rows read by hand.

## The line linter over every line (2026-11-10)

The linter's first runs read the oilfield lens's rows in the oil counties. `line_lint.py --all` renders every site
line, 143 of them, at seeded random points in all 254 counties, a county drawn at random and then a point inside it,
so a small county is drawn as often as a large one. A point's record carries its coordinates and county only, so a
line that needs another of the parcel's fields stays silent there, which is not a finding.

- At 150 points (seed 7), 102 of the 143 lines spoke, 11,050 times in all. Before this change eight matched a pattern:
  the gauge line's "1 years behind a typical day" (1 times); the water use survey line's "1 of the 1 reporter is a
  public water system" and "across 1 reported wells" (17); the H-8 line's "holds 1 reports however placed, 0 of them
  reaching water" (5); the map change line's "(FEMA's revalidation status: None)" (9), FEMA's own word for 13,783
  letters printed bare, which reads as a value missing here; and the driller's log, whose interval descriptions the
  SDR store keeps to 60 characters (188,752 of them trimmed), shown cut with no mark ("fine sand, low ; 20 to 25")
  (2); the flood history line's "holds 1 structures with repeated NFIP flood claims" (10); the oilfield supply line's
  "of 1 registered wells" (1); and the USGS groundwater line's "has 1 depth-to-water readings 1992–1992" (5). After it
  no line matches a pattern and none raises, and each speaks as often as before. - Read by county, the survey sentence
  was wrong wherever a county has one reporter or one paired: "1 of the 1 reporter is" in 18 counties, "0 of the 1
  reporters are" in 2, "1 of the 5 reporter is" (one of several paired) in 19, and "across 1 reported wells" in 12. It
  now says "the one reporter is" (or "is not paired with a public water system"), "1 of the 5 reporters is" and "1
  reported well". - The patterns were tightened from what the run showed, and none was loosened to pass a line: a
  count is a whole 1, not the end of "18.1 years" (the flood map status line's map age) or "2,001"; a source's own
  value is quoted (FEMA's “None”); a doubled word is a lowercase one, as this platform's prose is, so a source's name
  keeps its own (TCEQ's short descriptions of stations 10050, "Lake Meredith Meredith Harbor", and 10519, "Prairie
  Creek Creek At Fm 724"); and a word between the count and its noun no longer hides the plural ("1 reported wells").
  - The ETL suite holds the patterns' edges and each fixed wording on a record built for it: a gauge with one year of
  statistics, a county's lone reporter paired and not and one of five, a county holding one loss report, FEMA's “None”
  beside its other statuses, a description kept to 60 characters, a county with one multiple-loss structure, a
  register of one well, and a USGS site with one reading and one with three in a year. No golden row moves. - What it
  is not: as for the lens's run, a pattern catches the defects it names, and a line that needs a parcel's acreage,
  district or tract is not reached by points that carry only a place.

## Still to do

- **Held-data item 4, the next districts**: Duval County once it sends its rules as adopted, which its office's reply
  of 2026-11-10 to the letter of 2026-10-31 did not mention; Permian Basin UWCD, Gateway, Texana, Victoria County,
  Northern Trinity, Guadalupe County, San Patricio County, Refugio, Kenedy County, Prairielands and Garza County, read
  on 2026-11-13, and Hemphill County, Medina County, Wes-Tex, Sterling County, Clear Fork, Plateau, Coke County,
  Middle Trinity, Real-Edwards, Red River, Corpus Christi ASRCD, Calhoun County, Menard County, Hickory UWCD No. 1,
  Mesquite, Presidio County, Southern Trinity, Saratoga, Uvalde County, Clearwater, Kinney County, Barton
  Springs/Edwards Aquifer, Headwaters, Hudspeth County, Central Texas, Cow Creek, Hill Country, Blanco-Pedernales,
  Trinity Glen Rose, Southwestern Travis County and Comal Trinity, read on 2026-11-14 (below); then, by wellbores and
  disposal wells, Brush Country, whose site refused the rules crawler (HTTP 406) on 2026-09-17, Plum Creek CD, whose
  rules are not held, Lone Star, whose site gave an empty reply on 2026-11-14 and whose rules are not held, Red Sands,
  whose site showed a suspended-website page on 2026-11-14 and whose rules are not held as text, Kimble County, to be
  read after its board's hearing of 2026-11-30 on its water export fee rule, Bandera County River Authority and
  Groundwater District, whose site refused the crawler (HTTP 403) on 2026-09-22 and whose rules are not held, and Hays
  Trinity, whose entry was read from its drought management page and whose rules are not held. Every other district
  with an entry has been read. The 32 frac-water letters and Duval's were reworded on 2026-10-30 to ask only for the
  records that govern a frac-supply well. The oil set (eight districts and Duval) was sent on 2026-10-31 at Ethan's
  instruction, and the other 24 that evening at his word; all the replies are due 2026-11-17 (`oil_set_reply_log.csv`,
  `frac24_reply_log.csv`).
- **New sources** (`oilfield-water-new-sources.md`): RRC's other bulk files through its GoAnywhere public links,
  which answered the cloud session on 2026-11-08 — the Full Wellbore file (the protection depth per API number, §9),
  the Drilling Permit Master (permits and spud dates, §7), the W-10 and G-10 well tests (step 27's test-day water) and
  the Oil/ICE violations were read that day (above); TCEQ's land-application permits once its SB 1145
  rules take effect. FracFocus is built (below); its next download is
  Ethan's, in a browser on his own computer, monthly (round 3, step 28). RRC's bulk files are pulled by Claude Code on
  Ethan's computer (round 3, step 27), not on a VM: this work uses no Google Cloud (round 3, below).
- **Round 5 (above):** the refresh workflow is on `main`, and the ETL suite no longer pins the stores it rewrites (step
  41). Its refresh pull requests wait on a repository setting only Ethan can turn on (issue #5). Once it is on, each job
  is dispatched once and its minutes recorded; until then, step 41's by-hand dates stand. RRC's inactive-well list goes
  to Ethan's computer with the other RRC queries (step 47.4), as do the 23 FracFocus jobs and 197 orphan wells that
  RRC's public map gives no position (step 47.5).
- **The refreshes** (round 6, step 51; the check-in of 2026-11-01): the setting is on, all 18 jobs have run, and the
  first batch of 15 pull requests is merged ("Weekly refresh merges", at the end of this file). The second batch
  (#26, #31, #32 and #33) was merged here on 2026-11-02, as the weekly task never reached the repository; the check-in
  merges each Tuesday from now on (round 9, step 78). #8 and #20, held back on 11-02, merged with #35 in the check-in's
  first Tuesday merge (2026-11-03). TexNet's window is
  settled (round 8, step 72, above). Every refresh records its inputs and fails on a missing one since round 8, step 75
  (above), and the GWDB tables reach the runner through the workflow's cache (#29).
- **Two lines that still named the old working branch:** fixed in round 10, step 86 (above).
- **The seismicity reader and a same-day re-read:** settled in round 10, step 85 (above). The store records its read
  time, and the reader sets aside, and lists, every event ComCat updated after it. The first committed store with a
  read time comes with the first earthquake refresh on `main` after #38 merged (2026-11-04, 18:48 UTC); #8 goes with
  the Tuesday batch of 2026-11-10.
- **What two districts sent:** Southeast Texas GCD's whole reply, its exempt well registration form named and its
  question quoted, is in its block since round 10, step 88. Colorado County GCD's own summary of permitted and
  produced acre-feet still has no import route; that waits for a plan round.
- **What three more sent (the check-in of 2026-11-04, step 55):** Neches and Trinity Valleys GCD's register is
  imported (2026-11-11): the importer takes a header below a title and keeps a sheet's own foot total apart from its
  permits. Its production workbooks and Jeff Davis County UWCD's billing sheets, a district's own production by well,
  have no route, like Colorado County's summary. Those are held in `replies/`; a plan round decides.
- **The registers held, and the importer:** settled 2026-11-11 ("The register importer under a floor of three",
  below). The importer has its floor, and San Patricio County GCD's, Neches and Trinity Valleys GCD's and Menard
  County UWD's registers are imported, and on 2026-11-13 Central Texas GCD's and Plum Creek CD's, their files saved from
  Gmail with the attachment tool ("Two more registers, and a zero adds nothing", below), and the same day Hemphill
  County UWCD's, under the importer's fourth version, which states no sum that with the others gives a permit back
  ("Hemphill County UWCD's register, and no permit given back across splits", below). No row reads a register store
  yet; a plan round decides what the groundwater line says of one, and whether Central Texas GCD's monthly production,
  Plum Creek CD's annual reports and Hemphill County UWCD's metered readings become a store.
- **Barton Springs/EACD after its amendments (from the re-read of 2026-11-11):** Volume 2 of its Rules, the Well
  Construction Standards, is not read. No other district's site was searched for a board order. Its fee schedule for
  fiscal year 2027 was read later that day.
- **After the fee-document locator's second look (2026-11-11):** Brazos Valley GCD's hearing on export fees for fiscal
  year 2027 was on 2026-11-12. The locator's own look at its site on 11-13, narrowed to that district and written to
  scratch, not to the store, found no fee document on the six pages it followed, and the hearing's notice is no longer
  linked from them: look again in December. Kimble County GCD's hearing, on its water export fee rule, is on 2026-11-30:
  look at its site again after that day. Bee GCD's, Goliad County GCD's and Southwestern Travis County GCD's sites were
  not reached. Brazoria County GCD's site bars crawlers and South Plains UWCD's refused: a person can look at either.
  The scheduled change check, and the crawlers a person runs for district rules, management plans, permit registers,
  production reports and fee documents, ask each host for its robots.txt since 2026-11-12.
- **For Ethan from the check-in of 2026-11-04:** Jeff Davis County UWCD's invoice, $36.00 by check (step 55, above).
  The check-in's two reply drafts (Irion County WCD, Neches and Trinity Valleys GCD) went at his word the same day.
- **For Ethan from the check-in of 2026-11-05:** Culberson County GCD's question, whether the request is from a person
  and which organization Ethan is with: a reply is drafted in its thread, and the organization is Ethan's to add. Red
  River GCD's open records form, to fill in and return (saved in `replies/registers_66/`). Upper Trinity GCD asks for
  a phone call. (Step 55, above.)
- **For Ethan from the check-in of 2026-11-06:** Colorado County GCD's question, the last five years or only the years
  it has sheets for, which it wanted answered before noon Central on 11-06: a reply is drafted in its thread (five
  years, any charge under its schedule accepted). Mesquite GCD's voluntary question on what the records are for: a
  reply is drafted. Hudspeth County UWCD No. 1's delivery is delayed, and the District's second address waits for his
  word. Real-Edwards C&RD's thread holds a message the tools cannot read, perhaps in Spam. (Step 55, above.)
- **For Ethan from the check-in of 2026-11-07:** Colorado County GCD's invoice, $50.00 by check payable to the
  District, for two hours of document retrieval: an acceptance is drafted in its thread, due by 2026-11-23, and the
  answer to its question of 11-06 is still a draft in the first thread. Hudspeth County UWCD No. 1's delivery failed
  for good on 11-07; the District's second address, from its own contact page, waits for his word. (Step 55, above.)
- **For Ethan from the check-in of 2026-11-09:** Upper Trinity GCD's question, the annual reports' summary or the raw
  data: an answer is drafted in its thread (the summary for production; the permit list itself for the register).
  Colorado County GCD's $50.00 acceptance and the answer to its question of 11-06 are still drafts; the acceptance is
  due by 2026-11-23. (Step 55, above.)
- **For Ethan from the check-in of 2026-11-11:** Duval County GCD asks who he is and whom he represents: a reply is
  drafted in its thread with the organization he gave North Texas GCD, his to confirm. Comal Trinity GCD wants its own
  request form: the completed form was sent to him in the session, to attach to the draft in its thread, with the
  form's two redaction answers his to settle. Menard County UWD sent its well list and nothing on reported production:
  a two-line question is drafted. Central Texas GCD's nine files and Plum Creek's three were saved from Gmail on 11-13
  with the attachment tool, so they are no longer his to save. The drafts to Culberson County, Colorado County (two,
  the $50.00 acceptance due by 2026-11-23), Mesquite, Upper Trinity and North Texas GCD still wait. (Step 55, above.)
- **For Ethan, 2026-11-12: the full test job's 30-minute limit.** The tests workflow's full job (`suites`) reached its
  limit on #132's merge (run 3408, 19:49 to 20:20 UTC): every suite passed, and the type check, its last step, was
  cancelled. Its runs earlier that day took 27.6 to 28.4 minutes. Raising its `timeout-minutes` from 30 to 45, one line
  of `.github/workflows/tests.yml`, is his to make; until then a full run that runs long loses its type check, which
  the smoke job and `platform/checks.sh` still run on every pull request's head. It was reached again on #134's merge
  (run 3412). Since #135 (2026-11-13) the job runs in about 21 minutes (run 3414), its ETL suite in 10 in place of 17
  ("The ETL suite in less time", below), so the change is no longer pressing; it would still leave room for a slow
  checkout.
- **For Ethan from the check-in of 2026-11-13:** TCEQ's estimate for the reclaimed-water request, $72.00 ($86.40 at
  most as invoiced), no deposit: an acceptance is drafted in its thread, due by 2026-12-01 (11-27 if Thanksgiving and
  the day after were counted), best sent by 11-25. Hemphill County UWCD's charge for its records, $15.00, which its
  statement gives no way to pay: a question is drafted in its thread. The drafts to Culberson County, Colorado County
  (two, the $50.00 acceptance due by 2026-11-23), Mesquite, Upper Trinity, North Texas GCD, Duval County, Comal Trinity
  and Menard County still wait, and Jeff Davis County UWCD's $36.00 is his to pay by check. (Step 55, above.)
- **Read, from the check-in of 2026-11-05:** Neches and Trinity Valleys GCD's District Rules of 2026-10-15 (the office
  wrote 10-19), on 2026-11-05: its entry and its oilfield block ("Neches and Trinity Valleys GCD's rules of 15 October
  2026", above). **Still to do from it:** the rules crawler's stores and the fee store's hand-read note, at the
  crawler's next run, and Henderson County's `county_rules.yaml` record, in the county-rules pass. San Patricio County
  GCD's first sheet (Water_Used.xlsx) was saved and hashed on 2026-11-13 (step 55).
- **Round 10's letters and questions:** sent on 2026-11-04 at Ethan's word (step 88, "Sent on 2026-11-04"):
  - the 36 permit-register letters, now in `records_requests/water/sent/2026-11-04/`, every reply due 2026-11-19, so
    their follow-ups are drafted from 2026-11-20;
  - TCEQ's question on its public water system status codes (step 86); the rebuild follows the answer, before
    2027-03-17;
  - the replies to Colorado County, High Plains, South Plains, Irion County and Neches and Trinity Valleys.
  - Still Ethan's: North Texas GCD's reply, with the filled form attached (the Gmail tool can't attach a local file
    safely). Kinney County GCD's hand-written request stays unsent; it is not on round 10's list.
- **Distances on the ellipsoid**: done in round 7, step 62 (above). The sources' eight digits are kept in the FracFocus
  and RRC wellbore stores since round 8, step 73, and in every water point store a ring or a nearest distance is
  measured on since round 9, step 80 (above), which lists the stores still on fewer decimals with the reason for each.
  Readers take each store's own scale.
- **TCEQ's reclaimed-water request** (round 6, step 55): sent 2026-10-31. On 2026-11-13 TCEQ wrote that it had
  located responsive information and estimated $72.00 (PIR 122177); the acceptance is drafted for Ethan, and the
  records come within ten business days of it. A list goes in with `import_reclaimed_auth.py`; the volume reports and
  production facilities, if sent, are read by hand first.
- **USGS's statistics service**: done in round 7, step 63 (above). The gauge conditions assign WaterWatch's top class
  from the computed 90th since round 8, step 74 (above), with WaterServices' own 90th, as read on 2026-11-02, at the two
  gauges where they differ. Nothing on the schedule calls WaterServices; the comparison is run by hand while it answers.
- **The lens's demand part** holds FracFocus's jobs and, since 2026-11-08, RRC's drilling permits and spuds near the
  parcel, counted back from the permit file's own date; since 2026-11-10 the frac water the horizontal wells
  permitted would take, at the play's median job (`frac_water_ahead`, above).

## What the new-sources routes look like (checked 2026-10-29; the UIC tables, earthquakes and SRAs since built, above)

- **RRC datasets: the host is data.texas.gov.** The ids in data.gov's harvest answer there (`/api/views/<id>.json`, SODA
  at `/resource/<id>.json`, no login); data.austintexas.gov only redirects. The older copies (`t9ai-tqhm`,
  `8nns-qz94`) answer 404 on both hosts, so there is no choice to make. Rows and last update: UIC well location `givw-z9t4` 126,780
  (2026-10-27, permit parameters and NAD83 coordinates); H-10 monitoring `qq2j-f2zm` 21,143,785 (2026-10-20 — pull
  the last months by SoQL aggregation per UIC number, not the whole table); wellbore casing `u9m4-xnh6` 2,414,224;
  wellbore plugging `wfzn-9fje` 1,680,718; well bottom location `uumf-5r4y` 1,397,402. The UIC location table carries
  `operator_number` and `lease_name`; the contamination store's precedent is to drop operators, so those two are not
  kept. The casing table has no casing-type column, so the surface string is read from the strings' depths and sizes
  (§9 above).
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

## Weekly refresh merges

Each batch of `refresh/*` pull requests merged into the working branch under round 5's rule: every stale golden row
re-read at source, `checks.sh` passing, one push.

### 2026-11-01: the first batch (the check-in, by hand)

**Merged (15):** #9 pws, #12 sra, #13 tceq-quality, #14 epa, #15 conditions, #16 swp, #17 npdes, #18 rulebooks,
#19 texnet, #21 rrc, #22 plan-reviews, #23 sdr, #24 climate, #25 levels and #27 twdb.
- Each was merged as a merge commit, its stores taken as the runner built them: all 290 store files are byte for byte
  the pull request's.
- The derived files were rebuilt here after the last merge, where the GWDB parquet is on disk. The county coverage moves
  only in the refreshed columns (the SDR wells, outfalls, TexNet reporting, disposal wells and supply reports). On the
  freshness page the nClimDiv county series and its rows, DUE before, are FRESH again: 92 stores FRESH in all.
- TWDB's change was real: it revised the 2023 water-use survey in nine counties (Dallas's municipal use from 509,918 to
  510,200 acre-feet among them), none of them a golden parcel's.

**Held back (3):**
- *#8 earthquakes* was built before step 62 unrounded the positions. The earthquake run of 11-02 rebuilds it.
- *#20 tceq* wrote a store with no applications at all. GitHub's runner has no `pdftotext`, so none of the 91
  candidates' packages could be read. The builder listed each as unreadable and wrote the rest, which was nothing. TCEQ's
  page was the one read on 2026-10-29 (the same sha256, modified 2026-10-21), whose packages confirm 7 applications.
  `build_produced_water_permits.py` now stops before it fetches when `pdftotext` is missing, and stops when any package
  is not read, keeping the store on disk (round 5, step 42's rule), with two tests. The driver installs poppler-utils
  first on a runner.
- *#26 bracs* lost two things on the runner:
  - all 1,435 marks of the sample wells also in the GWDB, which the builder reads from the gitignored GWDB parquet. With
    them the brackish line's "also in TWDB's Groundwater Database" would have gone. `build_bracs.py` now carries the marks
    from the store on disk, by state well number, when the parquet is absent, and says so in the meta's `gwdb_marks`,
    with a test. Rebuilt here with the parquet hidden, the store's 8,269 wells are the committed ones exactly, all 1,435
    marks among them;
  - its release date: the driver saved TWDB's zip as `bracs.zip`, and the builder reads the date from TWDB's own file
    name. The driver now keeps the name.

Both were dispatched again on the batch's fixes (3b93269f) that evening, and both passed:
- *tceq* (run 23) installed poppler-utils and read all 92 packages. It confirmed the same 7 applications, and its
  permits are the committed store's exactly (#20 now holds this run).
- *bracs* (run 24) kept the release date and all 1,435 marks, carried and saying so. Its 8,269 wells are the
  committed ones exactly, and its coverage carried both GWDB rows (#26 now holds this run).
Their pull requests, with #8, are left for the weekly merge task's first batch of its own (Monday 2026-11-02), once
their rows are re-read; the Tuesday check-in confirms it.

**The SDR cell index.** The sdr pull request deleted `data/water/sdr_tech/_cells.json`, the occupied-cell index that
`sdrwell.py` builds on first use: `build_sdr_tech.py` removes it as stale, and nothing in a refresh used it. Rebuilt
here from the new shards, it is byte for byte the committed index (6,322 cells), and the driver now rebuilds it after
the SDR tables.

**The golden rows.** After the merges 96 rows were stale: twelve rows at all eight parcels (supply wells, demand, water
quality, disposal wells, wellbores, the usable-water bound, the response area, the disposal screen, daily injection,
orphan wells, waste sites and desalination plants). Each was re-read at source on 2026-11-01 by its `platform/qa/`
reader, against the rows as the merged stores render them:
- TWDB's SDR zip was downloaded again for `sdr_check.py`: 152,226,938 bytes, with the sha256 the runner read
  (`7ffc9cd5…`).
- Every figure agreed, but for three differences already on record. Two rows read one off their source where a
  five-decimal position sits at a ring's edge: Yoakum's 2-mile ring (1,272 against RRC's 1,273) and Pecos's nearest
  bottom spot (0.79 mi against 0.80; round 7, step 62). The third is Stanton's yields, where the reader counts round
  4's "80-40" test.
- 18 hand-checked facts moved with their rows and were rewritten with the new words and a dated note. Twelve are
  TexNet figures, the window having rolled to November 2025–October 2026; six are SDR read dates.
- `goldenparcels.py --write`, then `--check`: 136 rows as checked by hand, none stale.

**For Ethan: TexNet's window.** The builder takes the last twelve full calendar months before the month it runs in.
Run early in a month, as the schedule has it (the 3rd), that window ends on the month just past, which no well near the
golden parcels has reported yet. So each row now counts 334 days, to 2026-09-30, and the window's statewide total reads
about a twelfth short: 1,639 million bbl, against 1,772 million for October 2025 to September 2026. The rows say so
("reported 334 days to 2026-09-30"). It could close two ways: end the window at the last month TexNet holds, or move
the monthly run to the 20th. Neither is done without his word, since it changes what the row measures.
*Decided in round 8: both, with the window's rule measured (step 72, above).*

**Pushed once,** after `checks.sh` passed: the merges, the fixes above and the check-in's records.

### 2026-11-02: the second batch (this session, by hand; the weekly task did not reach the repository)

**Merged (4):** #26 bracs, #31 gwdb, #32 climate and #33 levels, oldest first, each as a merge commit. Their 13 store
and inputs files are byte for byte the pull requests'.
- *bracs:* the same release (2025-01-27), read on 11-02, its 1,435 GWDB marks read from the GWDB table on the runner
  rather than carried. Then rebuilt here on step 80's eight-decimal builders (round 9, step 80).
- *gwdb:* TWDB's download of 2026-10-31: one well and 24 quality rows more. Its tables were rebuilt here from the same
  zip (sha256 33a93dfb…), which the BRACS rebuild reads for its marks.
- *climate:* the nClimDiv county store names all ten divisions (round 9, step 78.2); GHCN precipitation rebuilt.
- *levels:* the recorder wells' readings to 11-02, and their GWDB overlap read: 408 wells, "not read" before.
- The derived files were rebuilt after the last merge: the gap inventory (carried from the committed one, as this
  checkout lacks three gitignored overlays), the county coverage, then the freshness page.

**Held back (2):**
- *#20 tceq:* its seven permits are the committed store's exactly, but the store lacks the note on how a package is
  kept (by kind, bytes and sha256, never its URL), which had been written into the store by hand and which the checks
  require. The builder now writes it, with a test. The tceq run of 11-03 rebuilds the store with it.
- *#8 earthquakes:* 42,597 events, 29 more. Re-read at ComCat, all eight SWD-screen rows and seven of the eight
  seismicity rows agreed. Orla's did not:
  - the row (the store read at 18:02 UTC by run 31) gives 3,963 earthquakes within 25 km, the latest an M2.4 on
    2026-10-31;
  - ComCat now gives 3,964, the latest an M1.6 on 2026-11-02, TexNet's, its origin 10:53:30 UTC and its record updated
    at 18:19:48 UTC, after the run's read.

  The store is right as of its read, but the merge rule writes nothing for a row whose figure differs, so #8 stays out
  of the batch. The earthquake run of 11-03 rebuilds it for the next merge ("Still to do" has the reader's side).

**Golden rows:** 15 stale after the merges, all re-read:
- the eight brackish-band rows: `brackish_check.py` and `brackish_zones_check.py`, 8 of 8 each, on the rows as the
  rebuilt stores render them; five rows' words moved, in their read date only;
- seven oilfield-supply-wells rows, stale only because `district_rules.yaml` changed. Its one change is Lost Pines GCD's
  first answer (the check-in of 2026-11-02, round 6, step 55's section), and no golden parcel lies in that district.
  The seven rows' words are unchanged.

`goldenparcels.py --write`, then `--check`: 136 rows as checked by hand, none stale.

**Checks:** `checks.sh` passed, with the runner-parity run for tceq, whose builder changed.

### 2026-11-03: Tuesday's merge (the daily check-in's first)

**Merged (3):** #8 earthquakes, #20 tceq and #35 plan-reviews, oldest first, each as a merge commit, into `main`
through the session's branch and one pull request. The four generated files were kept from `main`'s side where they
conflicted and regenerated after the last merge: the gap inventory (carried from the committed one), the county
coverage, then the freshness page.
- *#8 earthquakes:* the store of run 36, built at 18:05 UTC: Orla 3,970 earthquakes within 25 km, the latest an M1.6 on
  11-02. Re-read at ComCat within a minute of the build, all eight seismicity rows and all eight SWD-screen rows agree.
  - The first try, on run 34's store, held at Stanton: the row gave 2,384 earthquakes, ComCat 2,385, the extra an M2.3
    12.1 km away (us7000tvrn, origin 17:34:24 UTC) that ComCat posted at 17:56:12, while run 34 was reading (its commit
    17:56:50). The rule wrote nothing; that merge was undone, and run 36 rebuilt the store with the event in it.
  - Two hand-checked facts moved with their rows and were rewritten with dated notes of the re-read: Orla's latest (now
    M1.6 on 11-02) and Stanton's (now M2.3 on 11-03).
- *#20 tceq:* the dispatched run of 11-03 (step 78.4): the same seven applications, all 92 packages read, the package
  note written by the builder. `pw_permits_check.py` read TCEQ's page and the 33 candidate applications in counties within
  100 mi of a golden parcel live, confirmed 6 as produced water (the seventh, Maverick County's, lies beyond that reach) and
  agrees 8 of 8; four rows' words moved, in their read date only.
- *#35 plan-reviews:* the 13:31 slot of 11-02, run late: 16 systems as before, 921 documents (920), 92 read (91), 859
  chains (858) and 335 pending statewide (342). No golden row reads it.

**Golden rows:** 29 stale after the merges and the replies, all re-read: the 8 seismicity and 6 SWD-screen rows (#8),
the 8 produced-water-permit rows (#20), and 7 supply-well rows stale by the rules file's hash, their words unchanged.
`goldenparcels.py --write`, then `--check`: 136 rows as checked by hand, none stale.

**Freshness:** `water_freshness.py --check --as-of 2026-11-10` finds nothing STALE; drought, the reservoirs and the two
gauge-conditions stores fall due, and Friday's conditions run refreshes them.

**Checks:** `checks.sh` passed before the push.

**Main's suites on the merge (confirmed 2026-11-04).** The push that merged #36 (`3faf9a34`, 19:08 UTC) ran the full
suites on `main` (run 3226, id 41700460985, 19:08 to 19:26), and every suite and Pyright passed.

### 2026-11-10: Tuesday's merge

**Merged (7):** #8 earthquakes, #37 tceq, #39 levels, #43 conditions, #44 rrc, #87 gwdb and #89 twdb, oldest first,
each as a merge commit, into `main` through the session's branch and one pull request. The four generated files were
kept from `main`'s side and regenerated after the last merge: the county coverage, the gap inventory (carried from the
committed one), then the freshness page. The merge script now takes `HEAD`'s copy of the four outright: `git checkout
--ours` keeps a clean merge's result, which for #8 was the pull request's own coverage file, since `main` had not
touched it since #8's branch point. The first try refused there and was aborted, nothing written.
- *#8 earthquakes:* run 55's store, read 17:02:04 to 17:02:38 UTC: 42,807 events (42,635), 41,346 of them TexNet's.
  Re-read at ComCat as of that read, nothing updated after it, all eight seismicity rows agree, with the six SWD-screen
  rows the same reader checks (14 of 14), and `swd_screen_check.py` agrees 8 of 8. Orla now counts 3,975 within 25 km
  (3,970), the latest tx2026wcawdp, M2.1 on 11-09, 23.87 km away; Gardendale 1,175 (1,174).
- *#37 tceq:* run 56's store: the same seven applications, their read date new. `pw_permits_check.py` read TCEQ's page
  and the candidate applications live and agrees 8 of 8.
- *#39 levels:* the 11-04 run: 408 recorder wells (306 active, 305), 33,938,539 readings (33,898,979) through 11-04,
  and the 122 reservoirs' history through 11-04. No golden row reads them. Its inputs record lists the two files each
  builder wrote, where 11-02's listed every cache file it made (414 and 124).
- *#43 conditions:* the 11-06 run: the drought map of 11-03; 545 gauges classed on 11-06 (much above normal 5, 19 before;
  below normal 106, 93 before); the reservoirs' conditions of 11-06. No golden row reads them.
- *#44 rrc:* run 57's stores: 12,473 orphan wells (12,317) from RRC's October list (page updated 11-06), 1,005 API
  positions (998), surface casing from layer 9's 172,431 features (172,311) and the disposal points; the wellbores, UIC
  wells, UIC tests and waste sites the same records with a new read date.
- *#87 gwdb:* the 11-08 run on TWDB's zip of 11-07 (its page now `data-well-reports.asp`). TWDB has since posted the zip
  of 11-10 (03:02 UTC) and no longer serves 11-07's, and the coverage counts the database's tables, which are not
  committed, so the tables were built here from 11-10's zip (143,293 wells, 2,404,667 levels, 2,911,371 quality rows)
  and the salinity trends after them, as the gwdb refresh runs them. One well moved: 3043805's position by 12 m (Taylor
  County, 123 to 272 mi from every golden parcel). `gwdb.meta.json` and `salinity_trends.json` carry that read
  (17:51 UTC), and the coverage now counts 143,293 wells where 11-02's tables gave 143,291.
- *#89 twdb:* the 11-09 run: the pumpage and water use sources rebuilt from TWDB's reports, the water use store's read
  date new.

**Golden rows:** 95 stale after the merges, all re-read at source.
- Read live by the readers: the 8 seismicity and 8 SWD-screen rows, the 8 produced-water-permit rows, the 8 wellbore
  rows, the 8 waste-site rows and the 7 oilfield-demand rows (`demand_check.py`, 8 of 8 with the silent one).
- Read live and compared figure by figure, the readers printing what they measured: the 8 disposal-well rows
  (`viewer_check.py`: every nearest point, distance and count within 1 and 2 mi; Orla's counts now 14 and 31, Sandy
  Land's 439 within 2 mi), the 8 usable-water rows (`casing_check.py`: every well count, median, spread and nearest
  shoe) and the 8 orphan-well rows (`orphan_golden_check.py` on the October list, `orphanwells-10-26.zip`, sha256
  `9ac78408…`: every nearest well, distance, months and count, and the W-3s within 5 mi). Orla's nearest on the
  September list, 42-389-31544, is off the list; its nearest is now 42-389-31553 at 2.1 mi, which the list gives no
  position, placed at RRC's map position for its API number.
- Unchanged at source: the 8 enhanced-recovery and 8 storage-and-brine rows, whose UIC records are the same records,
  run 57 having read them again (no reader is named for them), and the 8 salinity rows, whose wells within 5 mi of each
  parcel are the same before and after.
- Nine hand-checked facts moved with their rows and were rewritten with dated notes of the re-read: Orla's and Sandy
  Land's disposal counts, Orla's latest earthquake, and the nearest orphan well at six parcels (each a month longer
  inactive, Orla's a different well). `goldenparcels.py --write`, then `--check`: 272 rows as checked by hand, none
  stale.

**Freshness:** `water_freshness.py --check --as-of 2026-11-17` finds nothing STALE: drought, the reservoirs, the two
gauge-conditions stores and the PWS restrictions fall due; Friday's conditions run refreshes the first four.

**Checks:** `checks.sh` passed before the push.

## The easement schedule for fiscal year 2027 (2026-11-10)

The `state_easement_rates` line read FY 2026's schedule, which ended on August 31. The GLO had posted FY 2027's on
another page: its Surface Leasing and Easements page links the right-of-way applications as "2027 Rates", the renewal,
amendment and assignment form (its server dated 2026-09-30) with the schedule on its second page and the new
right-of-way form with the same schedule on its fourth. The Easements and Permits page, the one the builder read, still
links FY 2026's form (2026-08-12).

- **The builder** now reads both pages, fetches every renewal form either links, reads the fiscal year each prints, and
  keeps the latest. The others are recorded in the store's meta (`also_linked`) with their years. Two different forms
  headed with the same latest year stop the build, as does a page that links more than one renewal form. The new
  right-of-way form and the surface lease application are other forms and are not read.
- **What changed.** Every rate, damage and fee is the same in FY 2027 as in FY 2026. The one figure that moved is the
  least a 20-year pipeline contract may cost, $1,799 (FY 2026: $1,798), which the line does not give. The regions map is
  the same image, by its sha256. So the line changes only in the year it names: "as its easement application prints it
  for fiscal year 2027 (September 2026 to August 2027)".
- **Checked.** The reader written apart from the builder (`pdftotext -layout`, one line at a time) agrees with the
  rebuilt store in all 13 comparisons. The golden rows at all eight parcels were rendered again and their fiscal-year
  fact rewritten, with the two rate facts re-read on the FY 2027 form; `goldenparcels.py --check` holds them. The ETL
  suite holds the page reading, the latest-year rule and the store's meta.

## A district's counties, by one rule (2026-11-10)

Santa Rita UWCD's directory entry gave it four counties, Crockett, Irion, Reagan and Sterling, where its enabling
law (Special District Local Laws Code § 8883.004: the district "includes the territory in Reagan County") and
`gcd_counties.json` give it Reagan alone. The difference was not Santa Rita's. The GCD directory found a district's
counties by intersecting the district's boundary with the county lines again, under a floor of about a tenth of a
square mile, while `gcd_counties.json` (`build_gcd_counties.py`) counts a county only where the overlap is at least
0.5% of the district's area or 5 km², the program's documented rule. Two boundaries digitised from different sources
overlap along every shared edge, and a tenth of a square mile is cleared easily there: the directory held 515
district-county pairs where the rule holds 223, with extra counties at 90 of the 101 authorities (Upper Trinity GCD in
13 counties, its boundary reaching four: Hood, Montague, Parker and Wise). The rule never names a county the
directory lacked.

- **The directory** now takes the verdict: `build_gcd_directory.py` reads each authority's counties from
  `gcd_counties.json` by its legal name, and the touches the rule rejects are its `boundary_slivers`. A build refuses
  when an authority on the overlay has no verdict, which means `gcd_counties.json` was built from another overlay.
  `--recount` refreshes only those two fields, fetching nothing, as `--restamp` does for the rules status.
- **The copies.** Six stores keep a district's counties on its record, copied when their crawls ran and never
  refreshed, most of them before TCEQ's boundary layer replaced TWDB's 2019 file on 11-06. Every copy was a superset
  of the verdict. `platform/bulk/restamp_district_counties.py` rewrites only those fields from the directory, each
  store in its own builder's format (the writer is found by reproducing the file byte for byte), and its `--check`
  is held by the ETL suite. 412 district records changed: county entries 535 to 223 in the rule-document index,
  432 to 183 in the rule passages, 373 to 166 in the fee documents, 396 to 172 in the fee findings, 122 to 44 in the
  fee schedules and 535 to 223 in the permit-register finds.
- **What the county coverage counts now** (counties, before and after):

  | Column | Before | After |
  |---|---:|---:|
  | `district_oilfield_rules_read` | 168 | 112 |
  | `district_frac_water_answered` | 73 | 36 |
  | `district_fee_finding` | 206 | 144 |
  | `district_fee_rate_in_rules` | 20 | 6 |
  | `district_export_rate_in_rules` | 13 | 7 |
  | `district_fee_schedule_published` | 85 | 40 |
  | `district_fee_rate_in_schedule` | 41 | 19 |
  | `district_fee_schedule_seen_by_ocr` | 22 | 8 |
  | `district_mgmt_plan_held` | 213 | 168 |
  | `district_rules_inside_the_plan` | 33 | 12 |
  | `district_mgmt_plan_read_by_ocr` | 29 | 10 |

  179 counties now lie in a groundwater district and 75 in none; the old floor put 220 in one. The gap inventory's
  notes on these columns carry the new counts, and so do the status table above and the coverage page.
- **What the rule costs.** A district of 3,000 km² that reaches 4 km² of a county is not counted there. The rule
  knows it: `gcd_counties.json` names the 21 districts whose county count differs from the one TCEQ's layer prints
  (`CNTIESNUM`), and it was not tuned to close them, because some of those counties are edge artifacts and some
  real extensions of the same size. Every touch stays listed as a sliver.
- **Prepared letters.** The permit-register letters' prepared header (not part of the letter) now names the rule
  with the counties, and Santa Rita's says Reagan. The letters sent on 11-04 are kept as sent.
- **Checked.** The ETL suite holds the directory to the verdict at every authority, Santa Rita to Reagan and Upper
  Trinity to its four counties, the six stores to the directory, and a recount against a verdict file missing an
  authority to a refusal that writes nothing. Two checks that pinned counts by the old floor now hold the new ones:
  the fee schedules' 40 and 19 counties, and the plans' 10 and 168. The oilfield supply row reads the two fee
  stores, so its seven rows went stale with their words unchanged; `sdr_check.py` re-read them at source and every
  figure agrees but Stanton's yields, the case recorded above (the reader takes report 268609's "80-40" as a band, the
  builder refuses it). `goldenparcels.py --write` then re-recorded their stores, and `--check` finds every golden row
  as checked.

## The districts' enabling laws (2026-11-10)

Santa Rita's correction above came from its enabling law, and the same check runs for every district now. Most of
Texas's groundwater districts were created by a special act, and the Legislative Council has codified those acts in
the Special District Local Laws Code: Title 6, Subtitle H, "Districts Governing Groundwater", one chapter a district.
A chapter says what chapter 36 of the Water Code does not: the district's territory, and the limits the Legislature
set on it. `platform/bulk/build_district_enabling_laws.py` reads them into `data/water/district_enabling_laws.json`.

- **Where from.** The Texas Constitution and Statutes site serves the code's table of contents from
  `tcss.legis.texas.gov/api` (chunked, with no length, so it is fetched twice and must name the same chapters) and
  each chapter as HTML from `tcss.legis.texas.gov/resources`, its length held to its Content-Length, under the network
  rule, 1.5 seconds apart. The chapters are kept as served under `data/water/raw/enabling_laws/` (out of git) with
  their sha256 and Last-Modified; 87 were last modified on 2026-04-10, two (8811, 8876) on 2026-10-03.
- **Which chapters.** All 88 of Subtitle H (8801 to 8894), and Starr County Drainage and Groundwater Conservation
  District's chapter 11022 in Subtitle X, found because its title is an authority's name; a chapter belongs to an
  authority when its title, letters and digits only, is the authority's name or legal name. 82 of the 101 authorities
  have a chapter. The 19 without one were created under general law or by an act the code has not taken in: Blanco-
  Pedernales, Evergreen, Garza County, High Plains No. 1, Hudspeth County No. 1, Llano Estacado, Lone Star, Medina
  County, Panhandle, Permian Basin, Plateau, Plum Creek, Presidio County, Real-Edwards, Red Sands, Rusk County, Uvalde
  County, Wintergarden and the Edwards Aquifer Authority. Seven chapters are no authority's: Anderson County UWCD
  (8809), Aransas County GCD (8823) and Deep East Texas GCD (8873), which TWDB does not list, and four water
  authorities (North Fort Bend 8813, Central Harris County 8815, West Fort Bend 8878, North Harris County 8888).
- **How it is read.** Each chapter is cut into its sections, a heading the upper-case words before the first
  lower-case letter, history lines apart, every act cited listed once; a list item is read with each colon-ended
  line introducing it, so "(2) exercise the power of eminent domain;" under "The district may not:" reads as the bar
  it is. A provision is kept as the exact lines it stands on, and a figure only where the code's whole phrase is
  there ("17 cents per thousand gallons", "five cents on each $100"). The chapters with each kind: a tax limit 35, no
  tax 14, a fee limit 29, other export provisions 17, a bar on the district's own dealing in water 16, eminent domain
  39 (most of them withholding it), Railroad Commission standing 4, Railroad Commission wells 5, other oil, gas,
  mining or injection lines 10.
- **For the oilfield.** Four chapters let the district appear before the Railroad Commission on an injection well
  application: Lipan-Kickapoo (§ 8805.109), Sterling County (§ 8814.112), Hill Country (§ 8844.157) and Santa Rita
  (§ 8883.103). Five put a well the Commission permits outside the district's rules, the water produced under that
  permit free to leave without a district permit (the lignite counties: Panola § 8819.102, Brazos Valley § 8835.102,
  Lost Pines § 8849.103, Post Oak Savannah § 8865.102, Mid-East Texas § 8866.102). Refugio GCD may charge its
  production fee on "any water produced for injection into a geologic formation for the recovery of oil or natural
  gas" (§ 8854.102(e)), and Anderson County UWCD's chapter lets it require an injection well's permit holder to buy
  water from it (§ 8809.104).
- **On the groundwater line.** `platform/etl/districtlaws.py` reads the store at render time, and the line names the
  district's chapter and each limit with its section after its fee schedule: Santa Rita's says it may appear before
  the Railroad Commission on an injection well application (§ 8883.103) and may not supply water (§ 8883.104); Jeff
  Davis County's that it may levy no property tax (§ 8891.102) and its production fee is at most $1 an acre-foot for
  agricultural use and 17¢ per 1,000 gallons for other use (§ 8891.103(b)). 65 of the 82 get a clause; the rest
  state none of these limits, and the clause is silent there and on whatever a chapter does not state. A limit is
  not a rate and a tax limit is not the district's levy.
- **The territory check.** Of the 82 authorities' chapters, 69 name the counties the district was created in, 10
  describe its territory by reference to the act that created it or an order, Corpus Christi's by the city's limits,
  and two (Hickory UWCD No. 1, Gonzales County UWCD) hold only a definition and an election or precinct section. The
  69 were `gcd_counties.json`'s verdict in 57 and differed in 12 when read (61 and 8 once the edges in the next
  section were set aside), and the chapters explain some of the differences
  themselves: Santa Rita's § 8883.004(b)
  excludes the part of Reagan County annexed into Glasscock County's district before 1989, which is Glasscock GCD's
  248 km² there. Where the verdict holds more counties than the chapter names, the overlap and TCEQ's own county count
  (`CNTIESNUM`) sort them:

  | District | Chapter names | The verdict adds | Overlap | TCEQ's count |
  |---|---|---|---:|---:|
  | Gateway | Foard, Hardeman | Motley, King, Cottle, Childress | 1,776 to 2,604 km² each | 6 of 6 |
  | Mesquite | Collingsworth | Hall, Childress, Briscoe | 2,387, 114 and 7.6 km² | 3 of 4 |
  | Glasscock | Glasscock | Reagan | 248 km² (9.7%) | 2 of 2 |
  | Irion County | Irion | Tom Green | 132 km² (4.7%) | 2 of 2 |
  | South Plains | Terry | Hockley | 41 km² (1.7%) | 2 of 2 |
  | Sterling County | Sterling | Tom Green | 33 km² (1.4%) | 2 of 2 |
  | Calhoun County | Calhoun | Refugio | 30 km² (1.3%) | 1 of 2 |
  | North Texas | Collin, Cooke, Denton | Tarrant | 12.3 km² (0.2%) | 3 of 4 |
  | Sutton County | Sutton | Schleicher | 7.3 km² (0.2%) | 1 of 2 |
  | Middle Trinity | Erath, Comanche, Bosque, Coryell | Eastland | 6.3 km² (0.1%) | 2 of 5 |
  | McMullen | McMullen | Atascosa, La Salle | 5.6 and 5.2 km² (0.2% each) | 1 of 3 |

  The first six read as districts that grew past the counties they were created in: the overlaps are large, TCEQ's
  count is the verdict's (Mesquite's but for Briscoe), and the chapters provide for it ("unless the district's
  territory has been modified under: (1) Subchapter J or K, Chapter 36, Water Code; or (2) other law"). Calhoun
  County's 30 km² of Refugio County passes the rule's 0.5% leg, yet its chapter and TCEQ's count both give it Calhoun
  alone. The last four, and Mesquite's Briscoe, are counties the verdict admits only by its 5 km² leg (under 0.5% of
  the district), where the chapter names none of them and TCEQ's count says fewer; they read as edges, and TCEQ's
  count says fewer in 13 of the 14 counties that leg admits statewide (the one it supports is High Plains No. 1's
  107 km² of Potter County).
  Lower Trinity's chapter names Liberty County among its initial counties, its § 8807.004(b) providing for a county
  that does not confirm; the verdict and TCEQ give it Polk and San Jacinto. The rule's 5 km² leg was settled next, in
  the section below; the store copies no county list from the directory, and the ETL suite compares the two live.
- **What it is not.** The chapter as codified when read, not the session law, not the district's rules, and not a fee
  or tax the district charges. Chapter 36 applies beside every chapter, and a chapter's "notwithstanding" can displace
  it; nothing here reads chapter 36, and a chapter's silence is not read as anything.
- **Checked.** The ETL suite holds the table of contents' reading, the section and history split, the list leads, the
  fee and tax figures, the counties a territory sentence names, the bars that are and are not bars, the store's
  integrity (every provision on a section its chapter holds, every figure in its own line, each chapter one
  authority's at most), the territory check against the verdict, a rebuild from the held chapters reproducing the
  store, and the clause on the groundwater line through the line linter's patterns for all 82 authorities.

## The enabling law settles an edge (2026-11-10)

The territory check found five districts whose counties in `gcd_counties.json` included one only by the rule's 5 km²
leg, under 0.5% of the district, where the district's chapter names its counties without it and TCEQ's own count
(`CNTIESNUM`) says fewer. Size cannot tell a district's real reach of a few square kilometres from an edge digitised
twice; those two statements together can. So `build_gcd_counties.py` now sets such a county aside: where the chapter
names its counties and not this one, and the count says fewer counties than the intersect finds, a county the 5 km² leg
alone admits is set aside, smallest first, until the count is met. Neither statement alone is enough. A chapter names a
district's first counties and annexations follow (Glasscock GCD's 248 km² of Reagan County), and the count understates
real multi-county districts (it gives Middle Trinity two of its four). A county the 0.5% leg admits is never touched,
and each one set aside is listed on its district under `set_aside_by_enabling_law` and among its slivers. A chapter
reaches its district by the district's name on TCEQ's layer, through the directory, since five chapter titles are not
that name: the code's "Calhoun County Groundwater Conservation District" is the layer's "CALHOUN GROUNDWATER
CONSERVATION DISTRICT", and two write "and" where the layer writes "&".

| District | Set aside | Overlap | TCEQ's count | Its counties now |
|---|---|---:|---:|---|
| McMullen | La Salle, Atascosa | 5.2 and 5.6 km² (0.2% each) | 1 | McMullen, as the count says |
| Mesquite | Briscoe | 7.6 km² (0.15%) | 3 | Collingsworth, Hall, Childress, as the count says |
| Middle Trinity | Eastland | 6.3 km² (0.06%) | 2 | Erath, Comanche, Bosque, Coryell (the count still says 2) |
| North Texas | Tarrant | 12.3 km² (0.17%) | 3 | Collin, Cooke, Denton, as the count says |
| Sutton County | Schleicher | 7.3 km² (0.2%) | 1 | Sutton, as the count says |

- **The verdict.** 84 of the 101 districts now agree with TCEQ's count (80 before), 17 disagree, and the floor's 542
  rejected touches are unchanged. District-county pairs 223 to 217; 177 counties lie in a groundwater district and 77
  in none. Briscoe and Eastland are in none now. Atascosa keeps the Evergreen UWCD and the Edwards Aquifer Authority,
  La Salle Wintergarden, Tarrant Northern Trinity and Schleicher the Plateau district. High Plains No. 1's 107 km² of
  Potter County stays: its count leaves room for it.
- **The conditions.** McMullen GCD's district-only desired future condition (GMA 16, the Gulf Coast Aquifer System)
  takes its county from the verdict, which now agrees with the count, instead of from the district's own plan. It is
  the same county, McMullen; 39 conditions resolve from the verdict and 14 from a plan, and 146 counties carry one.
- **The copies.** `build_gcd_directory.py --recount` took the verdict, and `restamp_district_counties.py` brought the
  six stores to it: five districts in the rule-document index (223 to 217 county entries) and the permit-register
  finds (223 to 217), four in the rule passages (183 to 178), the fee documents (166 to 161) and the fee findings (172
  to 167); none in the fee schedules.
- **What the county coverage counts now** (counties, before and after; each change is one of the six counties):

  | Column | Before | After | Counties |
  |---|---:|---:|---|
  | `district_oilfield_rules_read` | 112 | 110 | Schleicher, Tarrant |
  | `district_frac_water_answered` | 36 | 35 | La Salle |
  | `district_fee_finding` | 144 | 143 | Eastland |
  | `district_export_rate_in_rules` | 7 | 5 | Atascosa, La Salle (McMullen's charge on water leaving the district) |
  | `district_mgmt_plan_held` | 168 | 166 | Briscoe, Eastland |

  The gap inventory's notes on these columns, the status table above and the coverage page carry the new counts.
- **The territory check.** The counties a chapter names are the verdict in 61 chapters and differ in 8: Gateway,
  Mesquite, Glasscock, Irion County, South Plains and Sterling County, which grew past their first counties; Calhoun
  County's 30 km² of Refugio County, which the 0.5% leg admits; and Lower Trinity's Liberty County.
- **Prepared letters and the districts table.** The permit-register letters' prepared header (not part of the letter)
  and the districts table state the rule in its new words, and McMullen's says McMullen. The letters sent are kept as
  sent.
- **Checked.** The ETL suite drives the rule on three one-degree counties (the edge is set aside only where the chapter
  names the counties without it and the count says fewer; the chapter naming it, a count with room or no chapter keep
  it), holds the state to the six set-asides, each under 0.5% of its district, with Potter kept for High Plains No. 1
  and the Edwards Aquifer Authority's three kept (its act is not in the code), and holds a chapter to its district's
  name on the layer. The directory is held to the verdict and the six stores to the directory, as since #240. The
  oilfield supply row reads two of the restamped fee stores, so its seven golden rows went stale with their words
  unchanged; `sdr_check.py` re-read them at source with the same figures as #240's re-read, and `goldenparcels.py
  --write` re-recorded their stores, after which every golden row is as checked.

## Santa Rita's act of 1989 (2026-11-11)

Chapter 8883 of the code restates the act that created the Santa Rita district, and cites only the act of 2017 that
codified it. Ethan supplied the bill file of the creating act itself, S.B. No. 1634 of the 71st Legislature (1989): a
73-page scan with no text layer. It was read by OCR, each line quoted then checked by eye against its page, and the
reading is the `creating_act` block on the district's entry in `data/water/district_rules.yaml`, with the file's
sha256, the page of each line and the date read. The file names people (the temporary directors, the bill's officers,
witnesses); none is recorded.

- **What the act says that the chapter restates.** The district may appear before the Railroad Commission on an
  injection well application (Section 11(b), now § 8883.103). It may not contract or act to supply underground water
  inside or outside the district (Section 11(e), § 8883.104). A landowner's and a lessee's rights in underground and
  surface water are recognized (Section 11(c), § 8883.005). And land annexed into Glasscock County's district before
  the act took effect is outside it (Section 14(a), § 8883.004(b), where the code puts a date, June 14, 1989).
- **What only the act says.** For one year a landowner inside a critical area delineated under the Water Code could
  petition to have land excluded, the board had to grant a petition in proper form, and a granted petition "shall be
  filed of record in the office of the county clerk of Reagan County, Texas" (Section 14(b)). So land inside Reagan
  County can lie outside the district for a second reason besides Glasscock's annexation, and the record of it is the
  county clerk's. None was read. The chapter allows for it: "unless the district's territory has been modified under:
  (1) Subchapter J or K, Chapter 36, Water Code; or (2) other law".
- **The name.** The bill as introduced created the "Reagan County Underground Water Conservation District"; the
  enrolled act, stamped May 24, 1989, names it Santa Rita.
- **Dates.** It passed the Senate on May 4, 1989 (31 to 0) and the House with amendment on May 22 (141 to 1, one
  present not voting), and the Senate concurred on May 24 (31 to 0). The act takes effect "from and after its
  passage"; the copy in the file is unsigned, so the file gives no effective date, and the code's June 14, 1989 is
  the only one read.
- **What it is not.** The bill file, not the session law as published, whose chapter number was not read. It does not
  say whether or when the voters confirmed the district, which the act required within five years (Section 13).
- **Checked.** The ETL suite holds the block to its form (the act, the file's hash, a page for every line, no line
  quoted from the section that names the directors) and each line said to be in the code to a section chapter 8883
  holds.

## A lease a well's filings name twice is one lease (2026-11-10)

The production store (`oil-production.md`) holds each lease's months, and its ETL check holds a well that reports only
on entities of its own to the wells store's figures for it. The check's first run found two wells of a hundred at
twice their production in the wells store. The cause was one line of `build_oil_wells._production`. A well bore's
completion segments in the Full Wellbore file each name the lease or gas well it reports on; a well recompleted on the
lease it was already on names that lease again; and the join summed a lease once for each time it was named.

- **How many.** 36,072 well bores name an entity more than once, most of them twice and a few as many as seven times.
  33,682 of them have production in the wells store, and 31,520 of those records change: 2,661 wells on a lease of
  their own and 28,859 on a lease of several, whose total the line gives as the lease's. The other 2,162 name twice an
  entity their record does not sum: one with no production on file, or a lease of several beside a lease of the
  well's own. No well outside the 36,072 changes, and nothing but production changes on any well.
- **What was wrong on them.** Production to date was the lease's counted once a mention (30,685 wells) and so were the
  last 12 months (22,017). The first 6, 12 and 24 months were dropped (25,263): a well's own leases are summed, two
  leases' first-year windows are not one window, and a lease named twice read as two. The lease a well reports on now
  (868) and the rough water to date made from oil or gas to date (223) took the same doubling. API 42-329-00352, on a
  lease of its own in Midland County, read 18,010 bbl of oil and 154,674 mcf of casinghead gas since 1993 where the
  lease's months give 9,005 and 77,337.
- **The fix.** The join takes each entity once, in the order the filings first name it. The store is `oil-wells-4`,
  rebuilt from the same Full Wellbore file and dump: the same 1,214,063 well bores in the same 269 county files, 196 of
  them changed; 241,572 wells on a lease of their own and 419,439 on a lease of several, as before; every horizontal's
  parent/child class as before. The ETL suite gives the builder a well whose filings name its lease twice, in five
  digits and in six, and holds it to the lease's figures once with its windows kept.
- **The design read, refit.** A first year that had been dropped is back, so 17 more horizontals meet the read's rules:
  12,755 where 12,738 (of 13,198 otherwise in its ranges, where 13,177). No well it had is gone or changed. On the same
  blocks, folds and buffer: R² 0.401 ± 0.077 on context alone and 0.421 ± 0.079 with design, a gain of 0.021 ± 0.005,
  positive in every fold (0.015 to 0.027), where it read 0.394 ± 0.084, 0.431 ± 0.076 and 0.037 ± 0.011 (0.022 to
  0.055). Design still explains output beyond the context, by less. The `offset_design` line now says the model
  explains 42% of the variation with design and 40% without it, where 43% and 39%, and one response reads differently:
  for the Midland Basin's Wolfcamp wells, output per foot rises 5% from 40 to 60 bbl/ft of water where it rose 7%, and
  the line's words for that are "gains little from water beyond about 50 bbl/ft" where they were "still rises with
  water". The other responses at the golden parcels move by one to three points, their words as they were.
- **Why 17 wells move it that far.** Two of the 17 made almost nothing in their first year on their lease: 21 and 196
  BOE per 1,000 ft of lateral against a median 22,882 (API 42-389-35359, four months of oil and then none; API
  42-151-33237, four months and a new completion filed two years on). On the log scale the model fits, they sit 11 and
  7 standard deviations below the mean, and held-out R² is the measure such a point moves most. They are not new in
  kind: 46 of the 12,738 wells already made under 1,000 BOE per 1,000 ft in their first year, five of them under 100.
  **Open:** whether a first year of almost nothing is a completion's output or something else (a well shut in, a lease
  that barely reported), and whether the read should hold out such years. The production store now has each lease's
  months to answer it from; until it is answered, the read is fit to every well its rules admit, and its response
  wording can turn on a few of them. Answered on 2026-11-11, below: the read keeps a well where its first twelve
  months are all on file with production in at least nine of them.
- **The golden rows.** 23 rows read a changed store: `oil_wells` and `offset_design` at the eight parcels and
  `frac_water_ahead` at seven. 19 are unchanged in words, every `oil_wells` row among them: no figure of a well named
  at a golden parcel was among the doubled. The four `offset_design` rows at Orla, Gardendale, Stanton and Reagan
  County change only in the play's figures from the read: the counts by play and landing formation rise by exactly the
  added wells (the Delaware's Wolfcamp 2,460 to 2,462 and Bone Spring 721 to 722; the Midland Basin's 5,171 to 5,179,
  its Wolfcamp 3,331 to 3,334, Spraberry 1,200 to 1,202 and below the Wolfcamp 105 to 107), and the medians, the
  responses, the tested wells behind a water ratio and the two percentages are the refit read's. The offsets counted
  around each parcel, and their own medians, are as they were. The design read builds to the same bytes twice. The
  rows were re-recorded.
- **What it does not touch.** The production store counted each entity once from its first build. The H-8 losses take
  only positions from the wells store, and the wells' depths, casing, tops, designs and tests are as they were.

## A lease's wells from both records, and a well bore's own records (2026-11-11)

The dossier (`oil-dossier.md`) asks whether a well is the only well bore of its entity, and asks it of the production
store's index, which joins the dump's completion table to the Full Wellbore file's filings. The wells store counted a
lease's wells from the completion table alone, and the two disagreed: 5,064 of the 241,572 well bores it gave
production of their own were not the only bore of any entity in that index, 58 of them horizontals with a first year
on file. The store is rebuilt as `oil-wells-5` from the same Full Wellbore file and dump: the same 1,214,063 well
bores in the same 269 county files and the same order, 149,998 of them horizontal, every parent/child class as before.

- **A lease's wells, from both records.** The dump's completion table puts a well on the lease it is on now. The Full
  Wellbore file's completion filings name every lease a bore has reported on. `add_filed_wells` adds the second to the
  first by the production store's own join (`build_oil_production.wellbore_links`: 1,033,355 links of a well bore to
  an entity, on 520,449 entities), and 17,244 of the 324,547 leases and gas wells with production gain a well bore. A
  lease another bore reported on is no longer one well's own, whatever the completion table says today.
- **What moved.** The production record of 269,897 well bores changes, and nothing else the store already kept
  changes on any bore.
  - 216,806 on a lease of several keep their figures, and the lease's count of wells is larger.
  - 5,263 that read as producing on their own are on a lease of several. For 4,537 the figures are as they were and
    are now said to be the lease's: API 42-003-00782 in Andrews County read 39,824 bbl of oil and 58,666 mcf of
    casinghead gas from 1993-01 to 2018-05 as the well's own, and they are its lease's, a lease of 4 well bores. For
    726 the record had been one lease's and is now the total of the leases the bore's filings name (below). 303 lose
    the rough water to date, which is made only for a well on a lease of its own.
  - 4,466 keep a record of their own. 3,749 change only in the count of wells on the lease they report on now, and 717
    no longer sum a lease that is not theirs alone; 153 of those carry it now as the lease they report on since.
  - 43,362 change only in saying how many leases their record sums (below).

  236,309 well bores now read as producing on their own and 424,702 on a lease of several.
- **What the count is.** "Lease of N wells" counts the well bores either record ties to the lease, bores plugged long
  ago among them. It is the production store's count of well bores on file and not a count of the wells producing
  today, which no file read here gives.
- **Held to the production store.** Every one of the 236,309 is the only well bore of an entity in the production
  store's index, where 5,064 of the 241,572 were not. The other 199 that moved are each the only bore of an entity
  that filed nothing but zeros, and their production is a lease's that another bore's filings also name. No volume is
  missed by it: each of the 35,425 bores that is the only bore of an entity and not on a well basis has an own entity
  that filed only zeros or nothing, and of the 22,865 bores on an entity with filed months and no production in the
  store, a sample of 400 all sit on entities that filed only zeros.
- **A record that sums more than one lease says so.** A bore whose filings name two or more leases of several has had
  their total since the store's first version, and the `oil_wells` line said it as "its lease's (lease of N wells)", N
  being the largest lease's count. 36,856 well bores are so (31,888 on two leases, 4,261 on three, 707 on four or
  more). The record now says how many it sums (`leases`), and the line says of API 42-317-00209 in Martin County "the
  total of the 2 leases its filings name (the largest a lease of 35 wells), not split among their wells". The figures
  are as they were. 22,619 bores on a well basis sum two or more entities of their own, and that is still the well's
  own. The lease a well reports on now is two or more leases for 1,411 bores, and is said so.
- **A well bore's own records.** Eight more keys, each as the Full Wellbore file gives it, at the positions in RRC's
  guide to the file (`wba091`, last updated May 20, 2019):
  - `filings`: for the 290,436 bores with more than one completion filing (185,122 with two, 63,083 with three, 24,087
    with four, 9,681 with five and 8,463 with six or more), each filing's form-received, completed and
    drilling-completed dates, oldest first. The bore's own three dates are still its current filing's.
  - `plugs`: for 463,381 bores, each plugging record's date plugged as its W-3 reports it, the date the W-3 reached
    RRC's district office and the type of well at the time. Of 472,407 records, 252,464 are oil, 118,497 dry hole,
    78,702 gas and 22,732 service. Of the 458,668 bores marked plugged, 458,667 have a plugging record and 458,085 a
    date plugged; 4,714 bores have a plugging record and no plugged mark.
  - `permits`: for 602,992 bores, the drilling permit numbers the file lists, of any year. The permits store keeps
    ten years.
  - `ext`: for 116,935 bores, the Rule 14(b)(2) extension record: its status (approved 90,409, denied 24,500, expired
    73, none given 1,953), the dates it was approved, was denied and is scheduled to expire, the flags the guide says
    would cause an extension to be denied (24,667 records carry one: `OPER-DELQ` 17,255, `H15-NOT-FILED` 11,975,
    `W3X-VIOL` 3,296, `FIELD-OPS-HOLD` 2,957, `W3C-SURF-EQP-VIOL` 2,199, `H15-PROBLEM` 1,331, `MECH-INTEG-VIOL` 1,174,
    `WELL-OTHER-VIOL` 908, `GOOD-FAITH-VIOL` 307 and five others under 20 each), and the HB 2259 options marked on
    it (34,581 records: `BONDING` 20,021, `10PCT` 7,202, `AOP` 6,318, `H13-EOR` 1,115, `ESCROW` 157, `MIT` 50). The
    guide's letters for four of the flags differ between its layout and its text, so a flag is read by its place in
    the record. 83,684 of the 106,120 records with both dates have an approval date later than the scheduled expiry
    date; the dates are kept as the file gives them.
  - `h15`: for 219,352 bores, their H-15 reports: how many, the most current, which the file gives first, and the
    latest with a test date where that is another (57,874). The most current status is "Wellbore status has changed
    and bore is now COMPLIANT" on 150,322, "H15 filed was APPROVED" on 38,681, "H15 is DELINQUENT" on 14,137 and
    blank on 12,911.
  - `dir_survey` and `w12`: whether a directional survey (145,479 bores) or an inclination report (356,962) is on
    file with any filing. 116,406 of the 149,998 horizontals carry the survey mark, 68,534 of the 70,988 whose current
    completion is dated 2015 or later, and so do 29,073 bores that are not horizontal. The survey itself is in no
    file read here.
  - `elev`: for 568,805 bores, the elevation above mean sea level in feet from the latest filing that gives one, and
    the point it was measured from (`GR` 214,794, `GL` 209,742, `KB` 56,839, `DF` 29,447, `RT` 1,079, none given
    56,904).

  The cementing company on a plugging record, the application, surety and bond numbers on a 14(b)(2) record and the
  operator, lease and well numbers on an H-15 are never read. The county files are 115.2 MB where 93.1 MB.
- **The dossier reads them** (`oil-dossier.md`): every completion filing and each plugging among a bore's dates, the
  survey mark, the permit numbers of a bore older than the permits store, and a bore's plugging, extension and H-15
  among what needs investigation.
- **The design read is not refit.** `design_read.json` stays the read fit to `oil-wells-4`, and its meta says so. On
  the rebuilt store one of its 12,755 wells leaves the set, API 42-329-46705, a Midland County Wolfcamp well of 2024
  whose lease another bore's filings also name, and no other row of the set differs. A refit with that one well gone
  moved the held-out R² on context alone from 0.401 ± 0.077 to 0.371 ± 0.134, one fold from 0.267 to 0.116, and moved
  265 values of the plays' response curves, the Barnett's response to fluid per foot at the top of its range from
  0.379 to 0.254. One well cannot carry that. The fit stops early against a tenth of its rows held out by a seeded
  draw, which a set one row smaller redraws, and the folds come from a grouping that can reassign its blocks when one
  block's count changes; so the read's figures move with the draw. **Open:** a fit that does not turn on such a split,
  blocks that keep their folds, and the curves' spread said beside them. Until then the `offset_design` line keeps the
  read it had. Done on 2026-11-11, below, where the cause is put more exactly.
- **The golden rows.** 23 rows read the changed store, and 21 are unchanged in words. Two `oil_wells` rows change
  only in their lease's count of wells: Orla's nearest well (API 42-389-00102) is on a lease of 49 where 44, and
  Sandy Land's (API 42-501-33548) on a lease of 120 where 110. A reading apart from the builders, of the completion
  table's first six columns and the Full Wellbore file's completion segments, gives 44 and 49 bores for the first
  lease and 110 and 120 for the second; the five and the ten the filings add were plugged between 1974 and 1990. No
  well named at a golden parcel sums more than one lease. The rows were re-recorded.
- **Checked.** The ETL suite gives the reader made-up records of the file's own width, one for each segment read,
  and holds each key to them, the fields never read among them; gives the builder a lease the completion table gives
  one well and another bore's filings also name; holds a record of two leases of several to their total, the count
  of leases and the line's words; and on the store as built holds each of Martin County's 3,430 well bores on a well
  basis to being the only well bore of an entity in the production store's index.
- **Open.** 958 of the 5,263 are on a lease whose every other bore is marked plugged, its latest date plugged before
  the lease's first month on file. By the file's own dates those leases' months are that bore's alone, and neither
  store says so yet: the rule would have to change in both at once. Done on 2026-11-12, below, in both at once. Among
  the file's segments not read are its Senate Bill 126, drilling permit status and W-3C segments, its remarks, and the
  casing, perforations and plugs set that a plugging record details.
- **What it does not touch.** The production store; every position, depth, casing string, perforation, formation
  top, frac design and test in the wells store; and the H-8 losses, which take only positions from it.

## The design read, made to hold still (2026-11-11)

When the wells store was rebuilt (above), one well left the design read's set and its figures moved further than one
well can carry: one fold's held-out R² from 0.267 to 0.116, the Barnett's response to water from 0.379 to 0.254. The
read was left as it was until the cause was found. It is found, in three parts, and under all three lay the question
of 2026-11-10 about first years of almost nothing. The read is rebuilt as `design-read-4` over `oil-wells-5` and the
production store of the same dump, and the `offset_design` line reads it.

- **Why it moved.** Three things, each shown by refitting.
  - *Early stopping, on in some fits and off in others.* scikit-learn 1.5.2's gradient boosting turns early stopping
    on by itself above 10,000 rows, and then stops against a tenth of them held out by a seeded draw. Each fold
    trained on about 10,000 wells (9,903 to 10,049), so two folds could stop early and three ran all 400 rounds, and
    which did which could turn on one well. The note above said the fit stops early: that held for the fit to every
    well and for two folds of five.
  - *Folds dealt by size.* The folds came from a grouping that deals blocks out by their well counts. With the one
    well back in its block, 172 of the 253 blocks fall in another fold, holding 1,821 of the wells, the two sets of
    folds matched as well as their labels allow.
  - *One fit's curve.* With both of those fixed, taking one well out still moved one fit's response by as much as 6.65
    points (six wells tried, one at a time), because a tree's split can move with one well. The mean of 25 fits on
    resampled blocks moved by 0.68 points at most (four wells tried).
- **A first year on file as a year.** The production store has each entity's months, so the rule reads reports and not
  output: a well is kept where the twelve months from its first producing month are all filed, with production in at
  least nine of them. Of the 12,754 wells inside the read's window, 191 are set aside and 12,563 are read.
  - 66 have a month of the twelve not filed, or outside the entity's reporting cycle. A month not filed is not a zero,
    so the twelve are not a year's total. For 7 the missing month is one of the dump's last three, whose report had
    not come in: a well that began in 2025-09 had an eleven-month first year under the old rule.
  - 125 have all twelve filed and production in fewer than nine. At Orla three of the 39 offsets are so: API
    42-389-35661 made production in December 2017 and January 2018, nothing from February to June, and came on in
    July. Its first twelve months are seven months of production and not what came of its design.
  - They are 1.5% of the wells and held 17% of the variance of the log output the model fits. Of the 48 wells that
    made under 1,000 BOE per 1,000 ft, 35 are among them, all six under 100. The other 13 produced in nine to twelve
    of the months and made little, and they stay: the rule never looks at output.
  - Nine is a judgment, a quarter of the year shut in allowed. Held-out R² with design reads 0.532 under it, and
    0.537, 0.543 and 0.556 if ten, eleven or all twelve months were required. The rule was not tightened to raise it.
  - The read lists the wells set aside by API number. The line drops them from a parcel's offsets and says how many,
    so it does not open the production store when it renders.
- **Folds a block keeps.** A 25 km block's fold is (its column + 2 × its row) mod 5. It depends on where the block is
  and on nothing else, so a block keeps its fold whichever wells join or leave, and the four blocks beside a block are
  always in other folds. The folds hold 45 to 53 blocks and 2,333 to 2,856 wells.
- **A fit of fixed length.** Early stopping is off and the fit runs 150 rounds. With it off the fit draws on no random
  number: the same wells gave the same predictions under another seed and in another order, and two builds gave the
  same file byte for byte. The length was read off the held-out R² with design by rounds: 0.445 at 25, 0.508 at 50,
  0.529 at 100, 0.532 at 150, 0.534 from 200 to 300 and 0.532 at 400. The read keeps that table, and the build stops
  if the length kept falls more than 0.01 below the best it checked.
- **The skill, now.** R² 0.512 ± 0.032 on context alone and 0.533 ± 0.029 with design, a gain of 0.021 ± 0.006,
  positive in every fold (0.010 to 0.026). With design the folds run 0.501 to 0.574, where they ran 0.282 to 0.489.
  Most of the rise is the first-year rule: on the same folds and length the read with every well gives 0.454. The gain
  from design is what it was.
- **Curves with their band.** A curve is the mean of 50 fits, each on the wells reweighted block by block. A block's
  weight in a resample is a Poisson(1) count read off a hash of its grid position and the resample's number, so
  nothing is drawn and a block's weight never depends on which other wells are in the set. The change said is across
  the range the play's wells used, from their 10th percentile to their 90th, each a well's own value. Beside it the
  read keeps the 5th to 95th percentile of that change over the 50 fits, and the line says both.
  - Where the band holds zero in the whole percent it is said in, the line says no clear change. That is 4 of the 24
    curves: the response to proppant of the Barnett, of the Delaware Basin's Wolfcamp wells and of the Midland Basin's
    Spraberry wells, and to water of the Haynesville or Bossier wells.
  - What one fit said was sometimes well outside the band. The Eagle Ford's output per foot rises 17% (12% to 23%)
    across the 1,326 to 3,033 lb/ft its wells used, where the read said 33% from 1,500 to 3,000. The Midland Basin's
    Wolfcamp wells' rises 7% (2% to 12%) with proppant and 6% (3% to 10%) with water. The Haynesville's rises 58% with
    proppant with a band of 31% to 97%, which says how little 640 wells settle.
- **One well out, now.** Six wells were taken out one at a time, one from each of the Barnett, the Haynesville, the
  Eagle Ford's Austin Chalk and the Midland Basin's Wolfcamp and two by their place in the list, and the 50 fits run
  again each time: 144 changes said.
  - In five of the six runs no change said moved by more than 0.8 points.
  - The sixth took out API 42-067-30806, a Haynesville well of 278 lb/ft of proppant, the fifth lowest of the play's
    640 in proppant and the ninth lowest in output. It moved the Haynesville's response to proppant by 2.6 points,
    inside a band of 31% to 97%, and its response to water by 1.8, inside a band of 10% to 49%.
  - That well is also the lowest in proppant of the 437 Haynesville or Bossier wells, so without it the low end of the
    range they used is the next well's value, 2,357 lb/ft where 2,184, and the change said across that range moved by
    5.5 points. A change is of the range it names, and a range's ends are wells' own values. Between the same two grid
    values the most any response moved in any run was 2.53 points.
  - 4 of the 144 sentences changed between a response and no clear change, each where the band's low end stood within
    a point of zero, and each in a run that took out a well of another play: the Barnett's response to water in three
    of the six runs, whose band starts at 0.6% and is said in whole percent, and the Haynesville or Bossier wells' in
    one. One model is fit to every play, so any well moves every band a little.
  - Under the read as it was, one Midland County well's leaving moved the Barnett's response to water by 12.5 points.
- **The line.** A response reads "output still rises with proppant at the top of the 1,668–2,656 lb/ft its wells used
  (output per foot +7% across it, +2% to +12% over 50 refits on resampled blocks)", the skill ends "(25 km blocks, 5
  folds, 50% to 57% with design from fold to fold)", and the offsets are said as "twelve months of production since
  2016, all twelve filed and at least 9 of them with production; 3 more set aside by that test".
- **The golden rows.** The `offset_design` row changes in words at Orla, Gardendale, Stanton and the Reagan County
  parcel, and is silent as before at the other four. Each was recomputed apart from the readers: the wells from the
  store's county files with distances by pyproj, each well's twelve months decoded from the production store's own
  files, the medians, ranges and best quarter from those, and the response and skill from the read's own fields. Every
  phrase so recomputed is in its row. The play tables the rows quote are the earlier builder's rows less the wells set
  aside, to the well. And 19 of the 191 wells set aside, Orla's three among them, were read month by month in RRC's
  dump itself: each fails the rule there as it does in the store.
- **Checked.** The ETL suite gives the rule made-up months (a month not filed, a month filed with nothing, a cycle
  that ended, an entity that began earlier), holds a block's fold to its place and its four neighbours to other folds,
  pins a block's weights in eight resamples, holds a curve's change and band to resamples worked by hand, and holds
  the line's words for a band clear of zero, a band that holds it and a read from before the bands. On the stores as
  built it reads all 191 wells again from the production store, where each fails the rule by the reason the read
  counts, and holds the offsets the line counts at Orla and Stanton to the rule.
- **Open.** The first-year rule is the design read's and the `offset_design` line's alone: the `oil_wells` line and
  the dossier still say a well's first twelve months as the wells store sums them. (The dossier's like-for-like
  comparison has asked the test of the well and of each of its like since later that day: `oil-dossier.md`.) The wells
  store's sums also take a figure RRC holds for a month it flags as not filed (181 such months in the dump). The
  production store keeps such a figure beside the month's flag, and its reader counts the month as not filed and never
  adds it: API 42-475-38235's first twelve months read 1,764,720 mcf of gas in the wells store and 1,511,188 over the
  eleven months filed. (Both answered later that day, below: the store sums only months filed, and the `oil_wells`
  line says a first year's months where they are fewer than twelve.) Whether nine months should be ten is a judgment,
  recorded above. A well far from its play in both design and output still moves its play's curve by two or three
  points, and a loss such wells move less was not tried. A sentence whose band ends within half a point of zero can
  change its words with any well.
- **What it does not touch.** The wells store, the production store, and every line but `offset_design`.

## The wells store sums only months filed (2026-11-11)

RRC's lease table flags each month's report as filed or not (`PROD_REPORT_FILED_FLAG`), and for 181 months it flags as
not filed it holds a figure all the same: each in January 2022, one to a gas well id. The production store has kept
such a figure beside its flag since its first build, and its reader never adds it (`oil-production.md`). The wells
store's builder read the same table without the flag. It summed any month with a figure, and it gave a first twelve
months as twelve whatever was on file in them. Both were named as open earlier the same day, above.

- **The sums.** `oil_sources.leases` sums a month only where the table flags it as filed, takes a lease's first and
  last months from its filed months alone, and counts the figures it leaves out: 181, the number the production store
  counts in the same dump. No lease's first month moves and none loses its production. 138 well records change, each a
  well's own: the total to date on all of them; the first six, twelve and twenty-four months on 8; the first
  twenty-four alone on 3 more; and the last month on file on 2, where the figure left out was the last the table held.
  Seven rough water estimates, made from gas to date, move with them. API 42-475-38235 reads 3,748,873 mcf of gas to
  date where 4,002,405, and 1,511,188 in its first twelve months where 1,764,720: the table holds 253,532 mcf for
  January 2022, a month it flags as not filed.
- **The months of a first year.** A record with a first twelve months now keeps beside it how many of those months are
  filed and how many of them produced (`y12`), counted up to the dump's latest month: 601,536 records, 213,690 of them
  a well's own. A month filed with nothing produced is filed. A month not filed is neither.
- **What the line says.** The `oil_wells` line gives a well's first twelve months where the record is the well's own
  and its production began after RRC's data does and at least twelve months before the dump's latest month: 153,620
  wells. For 130,052 of them all twelve months are filed and produced, and the line reads as it did. For 20,763 all
  twelve are filed and fewer produced, and the line says how many: API 42-389-35661 at Orla reads "its first 12 months
  91,008 bbl and 322,158 mcf, production in 7 of them" (it produced in December 2017 and January 2018, made nothing
  from February to June, and came on again in July). For 2,805 fewer than twelve are filed: API 42-317-43150 in Martin
  County reads "its first 12 months 235,178 bbl and 288,629 mcf, 11 of them filed" (January 2022 is not filed, and the
  table holds no figure for it). The line sets no well aside. It says the months, since a month not filed is not a
  zero and a year with months shut in is not twelve months of output.
- **The store.** `oil-wells-6`, rebuilt from the same Full Wellbore file and dump: the same 1,214,063 well bores in
  the same 269 county files, 241 of them changed. The 28 others hold no record with a first twelve months and are the
  same bytes. Nothing but production and the seven water estimates changes on any well.
- **Against the production store.** The two stores are written by two readers of one dump. For each of the 184,240
  well bores statewide whose record is the well's own and that are alone on one reporting entity, the wells store's
  two counts are the months the production store holds for that entity: 27,079 of them with fewer than twelve filed or
  producing, and none different. Each of the 138 records changed reads the total to date that the production store's
  filed months give for the entities that are the well's own.
- **The design read.** Rebuilt over `oil-wells-6`, it is the read it was but for the store's version in its meta.
  Every well it keeps has all twelve months filed, and the eight first years that changed each have eleven.
- **The golden rows.** 23 rows read a changed store: `oil_wells` and `offset_design` at the eight parcels and
  `frac_water_ahead` at seven. None changes in words: each well whose first twelve months a row gives has all twelve
  filed and produced. The rows were re-recorded with the stores' new hashes.
- **Checked.** The ETL suite gives the reader a made-up dump: a lease with a month filed at nothing, a month not filed
  that holds 5,000 bbl, a month not filed and a thirteenth month; and a gas well with a figure in a month not filed
  before its first filed month and a coming month of its cycle past the dump's latest. It holds the sums, the two
  counts, the first month and the count of figures left out; the builder's keeping of the counts on a well's own
  record and on no record that sums two leases; and the line's words for all twelve months, for months shut in, for
  months not filed and for a store older than the counts. On the stores as built it holds the wells store's count of
  figures left out to the production store's, and each of Martin County's 3,178 well bores that are alone on one
  entity to the months the production store holds.
- **Open.** The design read and the dossier ask the first-year test of the production store's months, not of these
  counts. The two agree for every well compared, and one of them could go. A lease of several wells keeps the counts
  too, and no line says them.
- **What it does not touch.** The production store, the dossier's sentences, and every line but `oil_wells`.

## The enabling law in the oilfield lens (2026-11-11)

The districts' enabling laws were read into a store on 2026-11-10 (above), and the groundwater line says each
district's limits from it. The oilfield lens did not have them: what it said of a district was the district's own
rules on oilfield water and its export charge. A chapter says things neither holds, and the lens now says them as a
fact of the district.

- **What it takes.** `districtlaws.oilfield` gives what a chapter says that bears on oilfield water. For the supply
  part: that wells the Railroad Commission permits are outside the district's rules (5 districts), the limit on an
  export fee (10), and the chapter's own lines on water leaving the district or naming oil, gas, injection, coal or
  lignite (27 lines in 20 districts). For the disposal part: that the district may appear before the Commission on an
  injection well application (4 districts). 31 of the 82 districts with a chapter get a fact, 27 in the supply part
  and 4 in the disposal part.
- **In whose words.** A provision the groundwater line also says is said in the same words, from one constant in the
  reader. A provision no reader paraphrases is the code's own line in quotation marks with its section. Refugio GCD's
  reads "(e) Notwithstanding Section 36.117, Water Code, the district may assess a production fee under Subsection (c)
  of this section for any water produced for injection into a geologic formation for the recovery of oil or natural
  gas." (§ 8854.102(e)). A list item is quoted with the line that introduces it, and a line that only introduces a
  list is left out where one of its items, or a limit read from them, is said.
- **What it leaves.** A line among a chapter's oil, gas and mining provisions that names none of oil, gas, injection,
  coal or lignite: the general list of beneficial uses in the two subsidence districts' definitions, and the director
  Brush Country's chapter gives its industrial and mining interests. A bar on the district's own dealing in water, a
  tax limit and eminent domain stay the groundwater line's.
- **At the golden parcels.** The Reagan County parcel's disposal part says Santa Rita may appear before the Commission
  on an injection well application (§ 8883.103). Fort Stockton's supply part quotes Middle Pecos's two lines on water
  leaving the district: "(a) The district may not impose a rule on the production of groundwater for use outside the
  district that is in addition to the rules the district imposes on the production of groundwater for use inside the
  district." (§ 8851.104(a)) and "(b) In addition to other fees assessed by the district, the district may assess a
  fee on groundwater transferred out of the district in an amount not to exceed 10 percent of the amount of the fee
  assessed for the production of water for use in the district." (§ 8851.104(b)). The other six have no fact. Four lie
  in districts whose chapters say nothing of the kind (Reeves County, McMullen, Cow Creek, Sandy Land), Stanton's
  district has no chapter in the code, and Gardendale lies in no district.
- **Where it shows.** On the tract page's lens card, where the row is named "District enabling law"; in the fact
  memo's lens; and in a dossier's water section, which reads the lens at the mean of its wells' points. Martin
  County's five dossiers are as they were: Permian Basin UWCD has no chapter in the code.
- **What it is not.** The chapter as the code prints it, beside chapter 36 of the Water Code: not the district's
  rules, not a fee the district charges and not a permit. A chapter's silence is not said, and a district with no
  chapter gets no fact.
- **Checked.** The ETL suite gives the reader a made-up chapter with every kind the lens takes and two it must leave,
  and holds each sentence, its order and its section; the lead line of a list left out where the limit read from the
  list is said; a chapter that is silent and a district with no chapter; and the lens's fact, its reach, its stores
  and its place after the rows of the supply and disposal parts. On the code as held it holds every quotation to a
  provision's own lines and every other sentence to the groundwater line's clause for that district, and the facts at
  the Reagan County, Fort Stockton and Stanton parcels.
- **Open.** A fact is as long as its chapter's lines: Red River's supply fact runs to 1,092 characters. The lens dates
  the fact by the day the code was read, 2026-11-10, and a chapter amended since is not known here until the store is
  rebuilt.
- **What it does not touch.** The store, the groundwater line's words, every site line and the golden rows.

## The applications builder under the network rule (2026-11-11)

Tuesday's scheduled tceq refresh (run 60, 2026-11-10) failed in sixteen seconds: TCEQ's site refused the connection
for the pending-applications page, and `build_produced_water_permits.py` fetched each URL once. Step 54b put the
network rule into the eight refresh clients that retried a refusal. This builder retried nothing, and was left as it
was.

- **The fetch.** `_get` runs under `netrule.retry`: a refused or reset connection, a timeout, a rate limit or a server
  error is tried again, three more times at most, two seconds before the first retry and doubled each time; a 403 or a
  407 is raised at once and never retried; any other client error is raised at once; and a body short of the length
  the server states is tried again.
- **What an error names.** The page by what it is, a package by its kind ("adminpackage"), never by its URL: TCEQ's
  file names carry the applicant's and the facility's names, and a failed package's reason is printed when the build
  stops.
- **Tests.** Nine checks in the ETL suite drive the builder against a stand-in for `urlopen`: refused twice then read;
  refused every time, four calls and then it stops; a 403 and a 407, one call each; a 404; a 503 and a 429; a short
  body; a package's error; and the whole build with the page refused once, whose store carries the page's own hash.
- **Not changed.** The store, its reader and its line. The builder still stops, the store on disk kept, when a package
  cannot be read.
- **Still fetching once.** A first pass over the builders `platform/refresh.sh` runs found others with a network call
  and no retry of their own; they are under the rule since the same day ("Every scheduled builder under the network
  rule", below).
- **After the merge.** tceq is dispatched on `main` once, and issue #108 closed when it passes.

## Every scheduled builder under the network rule (2026-11-11)

The applications builder was not the only one to fetch once. `platform/refresh.sh` runs 42 modules of `platform/bulk`,
and they import 12 more. Of those 54, 23 open a URL themselves, and ten did it with one call and no retry: the
applications builder and nine more, which read the Drought Monitor, TWDB's reservoir conditions, TCEQ's water-use
restrictions, RRC's seismic response areas, TWDB's water-use workbook, the BRACS map layers, the State Water Plan
workbook, the GWDB download and RRC's orphan-well list. Any of their jobs would have stopped on one refused
connection, as tceq's did on 11-10. The two TWDB report-viewer builders, which go through a session, would have too.

- **One fetch, one download.** `netrule.get` is one GET's body under the rule, and `netrule.download` a large body
  streamed to a file under it. Each is held to the Content-Length the server states. A download is written beside its
  file and moved into place only when whole, so one that is cut or fails never replaces the file that was there; the
  BRACS layers used to be written straight over the zips held.
- **The ten builders** call them, and none opens a URL itself. The two that stop in their own words (the reservoirs
  and the water-use workbook: "did not download", "the store on disk is kept") still do, after the rule's last retry
  or its refusal.
- **The report viewer's session** (`tlsextra.session`, behind the pumpage, water-use-survey and three more TWDB
  builders) tries a connection again when it does not open, three more times: measured against a port nothing listens
  on, four attempts for a GET and for a POST. Nothing has been sent by then, so nothing is repeated. It retries
  nothing else: an answer of any status is taken as it comes, and a request cut after it was sent is not sent again.
- **`refresh.sh`'s two curl downloads** (the BRACS database and the SDR zip) carry `--retry 3 --retry-connrefused`: a
  transient failure or a refused connection is tried three more times, and a 403 fails at once as before.
- **Held by the suite.** The ETL suite reads `refresh.sh`, follows the builders' imports through `platform/bulk`, and
  holds every module that opens a URL to one of three things: `netrule.retry`; a bounded loop of its own (eleven
  modules, named, a list that may only shrink); or `build_tx_map`, whose one fetch no scheduled job runs. A scheduled
  builder that fetches bare fails the suite.
- **Not changed.** No store, reader or line. The eleven modules with loops of their own keep them.

## The register importer under a floor of three (2026-11-11)

Menard County UWD's list (the check-in of 2026-11-11, step 55) showed that `import_district_permit_register.py` would
have given single permits back: a sum for every use, county and aquifer however few permits it added, a median that
was one permit's volume, and a largest-permit share that, times the total, was the largest permit. No register had
gone through it. It is rewritten before one does, and three held registers then go in.

- **A sum needs three permits.** For the register, and for each use, county, aquifer, status and end year. Where the
  groups too small to state hold fewer than three permits between them, the smallest stated group's sum is withheld
  with theirs, so that the total less the stated sums is never one or two permits'. What is withheld is stated once,
  together, when it is three permits' or more.
- **No figure from one permit.** The median is the size bin the middle permit falls in. The largest permit's share is
  gone, and no sum over permits picked by size takes its place: beside a class's own sum, the three largest permits'
  sum could leave one permit's.
- **A label is kept only when it reads as a class.** A use, an aquifer or a status is kept as the district spells it
  when every word of it is a class word for its field and it holds no digit: two word lists in the importer, and for
  an aquifer the words of USGS's aquifer names (`usgs_aquifer_codes.json`). A county is kept when it is one of the
  254. Any other label, a note or a name written into the cell, is counted under "(not spelled here)" and never kept.
  A use that names frac supply, oil or drilling water is its own class, `oil_and_gas`, apart from the rest of
  industry.
- **The sheet as it comes.** The header is the first row with a permitted-volume column, so a title may sit above it.
  The unit is the one the column's header states, and a `--unit` the header contradicts is refused. A column of
  amounts used or metered is never taken for the permitted volume; it is summed apart, as written where its header
  states no unit. Gallons a minute are a rate, never a volume. A row with nothing but a computed zero is not a row. A
  workbook whose volume cells are formulas with no stored value is refused.
- **The sheet's own total** is kept apart from the permits, with how many of them it adds: by its formula where the
  workbook keeps one, else by what it equals. Where it leaves out one or two permits, only it is carried and no sum of
  our own, since the difference would be theirs. Where what it leaves out cannot be told, it is not carried.
- **Columns dropped by name.** Now also a permit number written "Permit #", a state, any id, and an operator, company
  or producer. No longer a column whose header only holds "lon", "lat", "city" or "location" inside another word: that
  rule had dropped "gallons", "allocation" and "capacity". Of a dropped column only two things are ever looked at:
  whether its cell is empty, and whether it says "total", to tell the sheet's own total and an empty row from a
  permit.

**The three registers.**

| District | Received | Rows | With a volume | Permitted, af/yr | The sheet's own total |
|---|---|---|---|---|---|
| San Patricio County GCD | 2026-11-04 | 70 | 54 | 58,741 | 48,201: a sum over its first 44 rows, 38 of the 54 |
| Neches and Trinity Valleys GCD | 2026-11-04 | 610 | 604 | 73,466 | 73,466: all 604 |
| Menard County UWD | 2026-11-11 | 43 | 7 | 1,292 | none |

- **San Patricio County GCD.** Its sheet names no use, county or aquifer. 17 rows carry a metered use, 2,855 in all as
  written, the column stating no unit; the 16 of them with a permitted volume allow 11,217 acre-feet a year. By
  status, 49 of the 54 permits with a volume carry none, and 6 rows are marked void.
- **Neches and Trinity Valleys GCD.** The header is at row 3, under a title. The sheet states each permit in gallons
  and in acre-feet, agreeing on all 604, and ends each permit five years after its issue: 323 end in 2030, with 47,146
  acre-feet a year between them.
- **Menard County UWD.** Use, aquifer and status are counted for all 43 wells. Its four irrigation permits allow 940
  acre-feet a year, and its four Hickory permits 940; the other three by use (livestock, public supply and a water
  station) allow 352 together, as do the other three by aquifer.

- **Tests.** 48 checks in a new block of the ETL suite: the floor and what is withheld with it, on a made-up register
  of nine permits; labels; columns and units; the sheet's own total by formula, by what it equals, and where it cannot
  be told; a used column; a header below a title; and the three stores as imported. The importer's older checks are
  restated for the store as it is now.
- **Type check.** The importer is clean and comes off `pyright_pending.txt`.
- **Not changed.** The producer-sheets route and Lost Pines GCD's store. No reader, site line or golden row: no row
  reads a register store yet.
- **Still open.** Central Texas GCD's and Plum Creek CD's files were saved and their registers imported on 2026-11-13
  ("Two more registers, and a zero adds nothing", below). Neches and Trinity Valleys
  GCD's production workbooks, Colorado County GCD's summary and Jeff Davis County UWCD's billing sheets have no route.
  What the groundwater line says of a district's register is a plan-round matter.

## One robots.txt rule, and the scheduled change check keeps it (2026-11-12)

The fee-document locator began asking each site for its robots.txt on 2026-11-11. The change check, `source_check.py`,
which a schedule runs for the district rulebooks, the Commission's disposal documents and TWDB's MAG summaries,
fetched every recorded document without asking.

- **One rule.** `platform/bulk/robotsrule.py` holds it, moved from the locator: a host is asked once, before anything
  of it; a path its rule disallows is not requested; a Crawl-delay is kept, up to 60 seconds; a refusal of the file
  itself (401, 403, 407) is the site declining; a robots.txt that cannot be reached is the run's failure, filed apart.
  The module opens no connection: each crawler hands it the function that fetches a robots.txt, through its own
  session and under its own name. The locator keeps the rule through it.
- **How a file is read: the standard's way.** The locator's first version read each file with Python's own parser,
  which takes the first line that matches an address and reads "*" and "$" as themselves, so a rule such as "Disallow:
  /*.pdf$" bound no one. The rule now reads a file as RFC 9309 sets out: groups that name the same crawler read as
  one; a crawler no group names held to the "*" group; of the patterns that match, the longest decides, an allow
  deciding a tie; "*" any run of characters and "$" the end; the robots.txt itself always readable. A group binds
  where its name is found in the crawler's own, which binds a little more than the standard's exact token would. Read
  that way, nothing moves in what was done before: the 79 of the locator's 343 requests of 2026-11-11, and the 37 of
  the trial's 65 sources below, whose site's file is held here, are judged as they were; the rest are read the new way
  from the next run.
- **The change check.** Each of its two fetches is behind the rule, asked for the check's own name and for
  `Python-urllib`. A document a site's rule bars is reported `not fetched: robots.txt`, with the hash last seen kept
  beside it, and is not a changed document. A robots.txt that could not be reached leaves the document's last result
  standing, as for any host that does not answer. The robots.txt itself is asked for in the check's own bounded loop.
- **Stricter than the standard in the 400 range.** RFC 9309 says of a robots.txt answered in the 400 range, "the
  crawler MAY access any resources on the server". This rule takes a refusal of the file itself (401, 403 or 407) as
  the site's no, as Python's own parser takes 401 and 403, and a rate limit (429) as the site not reached; in either
  case nothing of the site is read. Any other answer in the 400 range is no rule. Of a robots.txt unreachable through
  a server or network error the standard says "the crawler MUST assume complete disallow", and so does this rule. A
  refusal and a failure to reach are filed apart.
- **What a trial run found** (2026-11-12, against the live hosts, its state file outside the repository): 46 hosts
  asked; 38 answered with a robots.txt, 4 publish none, 3 refused it (HTTP 403) and 1 was not reached. Of the 50
  rulebook sources 41 read the same as recorded, and 7 would not be fetched. By the host's rule: Brazoria County GCD's
  own site ("# Block everything else", "User-agent: *", "Disallow: /"); Live Oak UWCD's and North Texas GCD's
  rulebooks, on a file host whose whole robots.txt is "User-agent: *", "Disallow: /"; and Gonzales County UWCD's, a
  Dropbox share link, where Dropbox's rule for every crawler it does not name disallows "/scl/". By a refused
  robots.txt: Middle Pecos GCD's, North Plains GCD's and South Plains UWCD's sites; South Plains UWCD's rulebook was
  already refused to the check. The Commission's eight sources and TWDB's sixteen read as before. The trial gave a
  generic client name; the scheduled run gives the check's own, and a host may answer the two differently: Middle
  Pecos GCD's and North Plains GCD's sites served their robots.txt to the fee locator's name on 2026-11-11 and refused
  it to the trial's the next day.
- **What that costs.** Those seven rulebooks leave the automatic check and, with Mesa UWCD's on Google Drive, make
  eight that a person looks at. The committed record, `source_checks.json`, changes when the schedule next runs the
  check, on 2026-11-18, and not in this commit.
- **Tests.** Thirteen checks in a new block of the ETL suite, on made-up hosts and files with no request leaving it:
  the shared rule in each of its answers, how a file is read (groups, the longest match, "*" and "$", the two ways of
  writing a character), the locator on it, the change check's two fetches behind it, and the state file after a run.
- **Not done.** The crawlers a person runs for district rules, management plans, permit registers and production
  reports still ask no site. The agencies' own hosts that the scheduled builders download from have not been asked for
  their robots.txt either.

## The district crawlers a person runs keep the rule, and their redirects are held to it (2026-11-12)

The scheduled change check asked each host for its robots.txt from 2026-11-12. The crawlers a person runs did not: the
locators of the rule documents and the permit registers, the readers of the district rules, the management plans and
the production reports, and the fee documents' reader, which had only the flag the fee locator left on a document at
its look. Each now keeps the rule, and no store changes here: a store moves when a person next runs its crawler.

- **One rule, through the crawler's own session.** `robotsrule.for_session` asks each host's robots.txt by the
  crawler's own session and name, once a run, and `robotsrule.guard` holds the session's redirects to it. Python's
  requests follows a redirect before the crawler sees the answer, so the rule had been asked only of the address a
  crawler started from. A redirect into an address the rule does not allow is now not followed: the answer that
  redirects is the one kept, and the address it names is never requested. A redirect the rule allows waits the target
  host's Crawl-delay first. A robots.txt's own redirects are followed as they come, as RFC 9309 has a crawler follow
  them. The fee locator's two sessions are held the same way.
- **The two locators** (`build_district_rule_docs.py`, `fetch_district_permit_registers.py`). A page or document the
  rule bars is not requested, and is on the record as `disallowed_by_robots`. A site that refuses its robots.txt, or
  bars its home page, is not read: the rule-document store marks it `refused_by_robots`, and the permit-register store
  files it `SITE_REFUSED`. One whose robots.txt cannot be reached is the crawl failing to reach it, as any site that
  does not answer. A link that names itself rules, on a host whose rule does not let the crawler ask what the address
  serves, is kept on its label as not asked, so the record still shows a rulebook a person may read: the rulebooks on
  a website builder's file host, whose robots.txt disallows every crawler, are of that kind.
- **The four readers** (`fetch_district_rules.py`, `fetch_district_mgmt_plans.py`, `fetch_production_reports.py`,
  `read_district_fee_docs.py`). A document the rule bars is not requested. The rules reader passes it over for the
  next document that names itself rules, with the reason, and where nothing can be fetched in a pass it keeps the
  reading made before, marked `kept_from_an_earlier_reading` with the day it was tried and why not: a document that
  its host now bars, or that is gone from its address, is still what was read from it. The plan reader records the
  plan as an attempt not fetched and tries the next one TWDB lists; TWDB's own robots.txt bars only its calendar. The
  production-report reader files the report `NOT_FETCHED_ROBOTS`, and one on a host whose robots.txt cannot be reached
  `FETCH_FAILED`. The fee documents' reader asks the rule again before each document, since the locator's flag is from
  the day of its look.
- **Tests.** Fifteen checks in a new block of the ETL suite: the redirect guard against a site served on the loopback
  address, whose robots.txt itself redirects once; and each crawler on made-up sites and sessions, no request leaving
  the suite. The fee documents' block of 2026-11-11 drives the reader's pass with a stand-in for `read_one`; the
  stand-in now takes the rule the pass hands it.
- **Not done.** The builders that read a district's own services and files at fixed addresses, for water levels, well
  registers, DFC tracking and rainfall, ask no robots.txt; nor do the scheduled builders of the agencies' hosts, whose
  robots.txt files are a question put to Ethan on 2026-11-12.

## A rate the schedule itself ends is left out of the clause (2026-11-12)

Trinity Glen Rose GCD's schedule, adopted November 16, 2023, prints its non-agricultural production rate twice:
"$0.00009207/gallon produced *through December 31, 2023*" and "$0.00012276/gallon produced *Effective January 1,
2024*". The clause dated the schedule by the later day from 2026-11-11 and still listed both figures, as if both were
charged.

- **The rule.** A rate whose own words, straight after the figure, print a day it is charged through, where that day
  is before the latest day the schedule prints as effective, has ended by the schedule's own words. `districtfees.py`
  leaves it out of the clause and of the export figures, and the clause says so: "A rate the schedule prints as
  charged through December 31, 2023 is left out: by the schedule's own words it ended before the latest day the
  schedule takes effect". An end after that day, words that name no day, or a schedule with no effective day to order
  it against leave the rate in.
- **What moves.** Of the 12 districts whose schedule states its rates, Trinity Glen Rose GCD's clause alone: it now
  gives $0.00012276 a gallon on non-agricultural production, with its other figures as they were. Every other
  district's clause, and every district's export figures, read as before, word for word. No store and no golden row
  changes.
- **Tests.** Three checks in a new block of the ETL suite: Trinity Glen Rose GCD's clause, the rule on made-up
  schedules, and that no other schedule held has a rate it ends.

## The rainfall and DFC tracking builders under both rules (2026-11-12)

Two builders a person runs read a district's own website at fixed addresses: `build_district_rainfall.py`, the
rainfall tables of Cow Creek GCD, Hickory UWCD No. 1, South Plains UWCD and Glasscock GCD, and
`build_dfc_district_tracking.py`, Headwaters GCD's DFC tracking report. Each asked no robots.txt, and each fetched in
a loop of its own that tried every failure again, a 403 among them, up to four attempts.

- **Both rules.** Each host's robots.txt is asked first, once a run (`robotsrule.Robots`), and a document it does not
  allow is not requested; a host that refuses the file is not read. The fetch itself is the network rule's:
  `netrule.get` for a rainfall document, `netrule.download` for the tracking report, whose Last-Modified the store
  keeps. A 403 or 407 is never tried again. A redirect is followed as urllib follows it, the rule asked of the address
  the builder names.
- **What it costs.** South Plains UWCD's site refused its robots.txt to the trial of 2026-11-12, so the next run of
  the rainfall builder fetches nothing of that site: it reads the Terry County table from the copy held under
  `data/water/raw/`, and where none is held the run stops at that table, as it stops at any table it cannot fetch. No
  store changes here.
- **Tests.** Three checks in a new block of the ETL suite, on made-up hosts through a stand-in for the network rule:
  the rule's answers, the 403 asked once, and that neither builder opens a URL outside the two rules.
- **Still not asked.** The water levels and well registers builders read districts' map services (ArcGIS servers of
  their own or of their consultants, and ArcGIS Online), and the water levels builder reads documents on ten
  districts' own websites besides. A map service is published for programs to call, the question put to Ethan about
  the agencies' data hosts, and the two builders wait on its answer.

## One bore's own, by its lease's other bores' plugging (2026-11-12)

Since 2026-11-11 the wells store has counted a lease's wells from the dump's completion table and the Full Wellbore
file's filings together (above), bores plugged decades ago among them, and a lease of several wells is the lease's,
never split. The open item of that day named the case this left: a lease whose every other bore was plugged before its
first month on file, whose months are by the file's own dates the one remaining bore's alone, and which neither store
said. Both say so now, by one rule and one function, so the two stores still say the same of a bore.

- **The rule** (`build_oil_production.sole_producer`). An entity with two or more well bores on file names a
  `sole_producer` where every other bore was gone before the entity's first month on file with production
  (`first_produced`: a month filed with any of the four volumes not zero), by its own records: its root segment marks
  it plugged, its latest date plugged (each plugging record's date plugged, else the date its W-3 reached RRC's
  district office) falls in an earlier month, and none of its completion filings has a later date (its W-2 or G-1
  received, completed, drilling completed), which a re-entry would give it. A bore plugged in the entity's first
  month, one marked plugged with no date, and one with a plugging record its root does not mark all stay in, and an
  entity every bore of which was plugged first names none.
- **A date of RRC's, not a filing.** Each completion segment also carries `WB-FILE-DATE`, "DATE THE COMPLETION IS
  BUILT" in RRC's guide (`wba091`): the day RRC built the record. A first trial read it as one of the bore's filings
  and named 1,200 entities; the rule, which does not, names 1,638.
- **The production index.** 1,638 entities name a sole producer, beside the month, every one an oil lease: 1,300 with
  two bores on file, 196 with three, 64 with four, 37 with five and 41 with six or more. One bore is the sole producer
  of two. For 1,437 the first month on file with production is January 1993, where RRC's data begins; 151 began later
  in the 1990s, 21 in the 2000s and 29 in 2010 or after. Each keeps every bore on file under `wells`, and the meta
  counts them and gives the rule in words. `build_oil_production.py --sole-producers` marks them on the store as held,
  from its months and the Full Wellbore file without the dump, and is refused while `revisions.json` holds a changed
  month. It marked the store of 2026-11-10, whose `revisions.json` holds none, and nothing else in the index moved.
  The store keeps its version, `oil-production-1`: its months do not change, and the two keys are new beside them, so
  the stores built with it still hold to it.
- **The wells store, `oil-wells-7`.** 1,623 well bores now read as the well's own by the rule, each with how many
  other bores are on file for the leases it sums (`others_plugged_before_first`: one for 1,288, two for 193, three for
  64, four for 37, five or more for 41). 1,480 read before as on a lease of several, 110 of them as the total of
  several leases. 143 were the well's own already, on an entity or entities of their own, and now also sum the lease
  they were alone on; 144 now sum two or more entities of their own. The total to date changes for 253 and the first
  month for 154; 117 now carry the rough water to date at their test's ratio, made only for a well's own; 96 report
  since on a lease of several, kept beside them as the lease's and never added in. 236,309 well bores read as
  producing on their own before, and 237,789 now. The store is rebuilt from the same Full Wellbore file and dump: the
  same 1,214,063 well bores in the same 269 county files.
- **What the line says.** The `oil_wells` line says why a well is its own. API 42-317-30326 in Martin County read
  "68,353 bbl of oil and condensate and 89,750 mcf of gas from 1993-01 (where RRC's production data begins) to
  2026-08, the total of the 2 leases its filings name (the largest a lease of 3 wells), not split among their wells",
  and reads "5,357 bbl of oil and condensate and 2,064 mcf of gas from 1993-01 (where RRC's production data begins) to
  1999-10, the well's own: the 2 other well bores on file for its lease were plugged before the lease's first month on
  file with production; since then it reports on a lease of 2 wells", the later lease's figures beside it as the
  lease's. "On file" is meant: for most of these leases that month is where RRC's data begins, and the lease's own
  first month may be decades earlier.
- **Parent and child.** 55 of the 1,623 are horizontals. One, API 42-235-36241 in Irion County, now sums the lease it
  was alone on from 2020-03 with the entity of its own it reports on since 2024-10, so it reads as first producing in
  2020-03, and four of its offsets, each a child before and after, count it among their earlier offsets. No other
  well's class or offsets move.
- **The readers.** `oilproduction.alone_on(api)` gives the entities whose months on file are a bore's alone, by either
  rule. The design read's first year (`oildesign.own_first_year`), the dossier's test of a well its own entity holds
  alone, and its like-for-like comparison read it, and a dossier whose entity names a sole producer says whose its
  months are and compares that bore where it is a horizontal (`oil-dossier.md`).
- **What moved with it.** The design read, rebuilt over `oil-wells-7`, is the read it was but for the store's version
  in its meta: the same 12,563 wells, and no figure moves. Martin County's five dossier cases, rebuilt over the new
  stores, came out the same five, each reconciled to RRC's rows again, nothing in them moving but the date of the
  build, and are kept as held. 23 golden rows read a changed store (`oil_wells` and `offset_design` at the eight
  parcels, `frac_water_ahead` at seven) and none changes in words; they are re-recorded with the stores' new hashes.
  Their entries on the freshness store move with them.
- **Checked.** The ETL suite gives both builders one made-up dump and Full Wellbore file. A lease whose two other
  bores were plugged before its first month, one whose W-3 gives no date plugged (the date it reached RRC stands) and
  one whose record RRC built after its plugging, names its producer; four leases name none: one whose other bore's W-2
  reached RRC after its plugging, one whose other bore was plugged in the lease's first month, one whose other bore's
  root does not mark it plugged, and one every bore of which was plugged first. The suite holds the narrow pass to the
  build and to its two refusals, and the wells store's record and line, the readers and the dossier's statement and
  comparison to the same case. On the stores as built it holds the index's count and each sole producer's place among
  its entity's bores, each of Martin County's 61 to the bore the index names, and their first years to the production
  store's months. Earlier checks that named `oil-wells-6` take `oil-wells-7` too, and those that count a well's own
  entity take the index's sole producer as one.
- **Open.** The rule takes an entity's months whole. For 18,837 entities every bore on file but at most one is marked
  plugged, and at least one of the others was not gone before the entity's first month on file: 69,157 bores were
  plugged in or after that month, and 57 have a completion filing after their plugging (a re-entry, or a filing late
  on file: the file does not say which). Their months after the last such plugging may be one bore's alone, but
  neither store splits an entity's months by date, and they stay the entity's. Done on 2026-11-12, below, in both
  stores, from the month after the last such plugging; and neither rule now names a bore plugged before its entity's
  last month with production. 32 entities filed production after every bore on file for them was plugged, and name
  none; the file does not say which bore made it.
- **What it does not touch.** Every volume as RRC holds it; a lease's figures, still never split among its wells; and
  every position, depth, casing string, perforation, formation top, frac design and test in the wells store.

## One bore's own from a month, by its lease's other bores' plugging (2026-11-12)

The morning's rule (above) takes an entity's months whole, and its open item named the case it left: an entity whose
other bores were plugged after its first month on file with production, whose months after the last of those pluggings
are, by the same records, the one bore left's alone. Both stores now say so from that month, by one rule and one
function, and a lease's figures stay the lease's. Reading those entities showed a case that neither rule can name, the
morning's included: an entity that filed production after its one bore left was itself gone by its own records. Its
file does not hold every bore that produced for it.

- **The rule** (`build_oil_production.sole_window`, `sole_from`). A bore is gone from the month after its latest date
  plugged, where its root segment marks it plugged and none of its completion filings is later (`gone_from`, by the
  morning's records: `gone_before(fact, month)` is `gone_from(fact) <= month`). Of an entity's two or more bores on
  file with no sole producer, where every bore but one is gone, the one left is alone from the month after the last of
  the others' dates plugged. The index names it under `sole_from`, {`api`, `from`}, where that month falls after the
  entity's first month on file with production and not after its last. Two bores never gone, or the last two gone in
  one month, name none; a bore that came on after the others' plugging and was itself plugged moves the month on.
- **Neither rule past the bore's own plugging.** A first build named 4,615 entities, 78 of them only to the month
  before their bore's own date plugged, because each filed production after it; 24 of the 78 filed no production in
  that window at all. An entity that filed production after its one bore left was gone has a producer its file does
  not hold, and that producer may have made the months before as well. Neither rule now names a bore that was itself
  plugged, by its own records, before the entity's last month on file with production (`sole_producer` takes the
  entity's first and last months). The 78 name none, with 192 months of production after their bore was gone, and so
  do 27 of the morning's 1,638 sole producers, with 63; no window has an end.
- **The production index.** 4,537 entities name a bore from a month, every one an oil lease: 2,933 with two bores on
  file, 799 with three, 395 with four, 160 with five and 250 with six or more. The month falls in the 1990s for 1,045,
  the 2000s for 1,075, the 2010s for 1,489 and in 2020 or after for 928. The bore's own months are a median 43% of its
  entity's reporting cycle, under 23% for a quarter of them and over 71% for another; 1,770 filed production in the
  dump's last twelve months. 1,611 entities name a sole producer. The narrow pass (`--sole-producers`) marks both
  rules on the store as held, and marked the store of 2026-11-10: nothing else in the index moved. The store keeps its
  version, `oil-production-1`, as the stores built with it hold to it.
- **The wells store, `oil-wells-8`.** 4,492 well bores keep their own months from then beside the lease's figures,
  which stay the lease's (`own_from`: `from`, `cum`, `months` [filed, with production], `last12`, `others`, and for
  623 the rough water from then at their test's ratio, `water_estimate_bbl`). `oil_sources.leases` sums them in its
  second pass over the dump, given the windows by the index's function before it starts (`windows_of`). Of the index's
  4,537, 4,486 read the same in the wells store, 12 are summed in pairs by six bores whose filings name both, and 39
  are of bores with no position, which have no record. 1,747 reported production of their own in the dump's last
  twelve months; 245 are horizontals; 478 are on records that sum several leases, their own months those of the lease
  the bore was left alone on (of the two, for the six). The 27 bores of the sole producers the rule no longer names
  are on their leases' figures again, none of them a horizontal or with a rough water: 237,762 bores read as producing
  on their own, where 237,789. Every other value of every record is as it was: the same 1,214,063 well bores in the
  same 269 county files.
- **What the lines say.** API 42-317-36269 in Martin County reads "103,837 bbl of oil and condensate and 181,944 mcf
  of gas from 2011-02 to 2026-08, its lease's (lease of 2 wells), not split among them; the last 12 months reported
  2,335 bbl and 2,004 mcf; from 2022-07 the lease's months are the well's own, the other well bore on file for it
  plugged by then: 10,360 bbl of oil and condensate and 14,644 mcf of gas, the last 12 months reported 2,335 bbl and
  2,004 mcf". Where a test gives a ratio the test line adds the rough water from then: API 42-317-00234's reads
  "roughly 26,300 bbl of water from 2025-07, its own months, at its water/oil ratio (an estimate, not a measurement)".
  A dossier says it in its wells section: "From 2022-07, its months on file are API 42-317-36269's alone: every other
  well bore on file for it was plugged by then, by its own records (marked plugged, its latest date plugged before
  that month, and no filing of its after that date)." Martin County has 329 such bores, each alone on one lease.
- **What the comparison takes.** The dossier's like-for-like comparison and the design read's first year take whole
  months only. A bore alone from a later month is not one well's own for them: its entity's first year was its
  lease's.
- **Why most name none.** Of the 64,743 entities with two or more bores on file and no sole producer, 38,338 have two
  or more bores never gone by their records (23,207 none gone at all); 7,566 have no month filed with production; for
  7,310 the bore left is alone only after the entity's last month with production; for 6,871 the last two go in one
  month; 78 filed production after the bore left was gone, and 27 more whose months the morning's rule took whole; and
  for 16 every bore was gone by the first month with production.
- **What moved with it.** The design read, rebuilt over `oil-wells-8`, is the read it was but for the store's version
  in its meta: the same 12,563 wells, and no figure moves. Martin County's five dossier cases, rebuilt over the new
  stores, came out the same five, each reconciled to RRC's rows again, nothing in them moving but the date of the
  build, and are kept as held. 23 golden rows read a changed store (`oil_wells` and `offset_design` at the eight
  parcels, `frac_water_ahead` at seven) and none changes in words; they are re-recorded with the stores' new hashes.
  Their entries on the freshness store move with them.
- **Checked.** The ETL suite gives both builders one made-up dump and Full Wellbore file of six leases. A lease whose
  two other bores were plugged in 2012 and 2014 names its producer from the month after the later, and the wells store
  sums that bore's 29 months from then, the lease's figures staying the lease's, with its rough water and the line's
  and the dossier's words. Five name none: one whose bore left was plugged before the lease's last month with
  production, one whose two bores were plugged in one month, one with a bore re-entered after its plugging, one whose
  other bore was plugged after the lease's last month, and one whose producer, the sole producer of the morning's
  rule, was plugged before its last month. The narrow pass marks the same, and a bore is gone from a month exactly
  where `gone_before` says it is gone before it. On the stores as built the suite holds the index's count and each
  mark inside its entity's cycle, and each of Martin County's 329 bores to the month the index names and its months to
  the production store's own months from then. The morning's block passes on the stores as rebuilt; the checks that
  named `oil-wells-7` take `oil-wells-8` too.
- **Open.** The months a lease of several filed before its others were gone stay the lease's: its bores' shares of
  them are not on file. A bore with a completion filing after its date plugged is never gone by the rule, a re-entry
  or a filing late on file alike. An entity that filed production after every bore on file was gone, as the 78, the 27
  and the 16 above did, has a producer its file does not hold, and the file does not say which bore it was.
- **What it does not touch.** Every volume as RRC holds it; a lease's figures, still never split among its wells; and
  every position, depth, casing string, perforation, formation top, frac design and test in the wells store.

## Plugs on file against the usable-water depth (2026-11-12)

The usable-water row said where usable-quality water must be protected near a parcel (RRC's letters) and what the
casing of recent wells bounds it by, and nothing of the wells already plugged around it, the old holes a review of
nearby wellbores looks for. The Full Wellbore file holds each bore's W-3 plugging reports and the plugs each reports,
and no store read them. The protection-depths store now does, and the row says, of the plugged bores within 2 mi, how
many report a plug across the depth of usable water their W-3 gives.

- **What is read.** Segment 14, WBPLUG, "Well Bore Plugging Data": WB-DATE-W3-FILED (3-10), WB-DATE-WELL-BORE-PLUGGED
  (11-18), WB-PLUG-TOTAL-DEPTH (19-23, "THE MAXIMUM DEPTH OF THE PLUGGED BORE") and WB-PLUG-FRESH-WATER-DEPTH
  (132-136, "THE MAXIMUM DEPTH OF USABLE WATER IN THE BORE"); and each plug after it, segment 16, WBPLREC:
  WB-MEAS-TOP-OF-PLUG (11-15, "MECHANICALLY-VERIFIED DEPTH TO WHICH TOP OF PLUG WAS SET"), WB-BOTTOM-TUBE-PIPE-DEPTH
  (16-20, "DEPTH TO WHICH BOTTOM OF PLUG WAS SET INSIDE CASING") and WB-PLUG-CALC-TOP (21-25, "ESTIMATED DEPTH TO
  WHICH TOP OF PLUG WAS SET (MAY BE REPORTED IN LIEU OF MEASURED TOP OF PLUG OR ALONG WITH TOP OF PLUG)"), all in
  wba091's words. Nothing else of either is read: not the cementing company, the plugged well's lease or gas well
  number, the mud, the log, a plug's sacks or material, and no remarks.
- **What is kept.** For each bore, its latest W-3 (by its date plugged, else the date it reached RRC, else the file's
  order), where that W-3 reports plugs: the date, the usable-water depth, the bore's total depth and each plug's top
  (the measured one where given, else the calculated) and bottom, a depth of 0 as none. The file of 2026-11-07 holds
  484,723 W-3s on 475,633 bores and 1,728,101 plug records; the latest W-3 of 445,491 bores reports plugs and that of
  30,142 more none. 436,221 are placed as the store places a well (17,808 at a surface hole from layer 9) and 9,270
  have no position. They sit in a second table of `protection_depths.json.gz`, now `protection-depths-3`, beside the
  WBFRESH intervals, which do not change; the store grows from 6.8 MB to 20.3 MB.
- **Across, or not.** A plug is across the depth where its top lies at or above it and its bottom at or below it, its
  two depths in that order. Of the 369,206 placed bores whose W-3 gives the depth, 323,961 report a plug across it. At
  22,644 the plugs lie above it and below it and none across it, at 4,501 every plug lies above it and at 1,673 every
  plug lies below it. At 12,204 a plug with a depth not given, or given out of order, could lie across it, and the
  bore is left undecided, never "none across": a first reading counted 10,191 bores all below the depth, 8,167 of them
  with a plug whose only depth given was a bottom at or beneath it. 4,223 W-3s give a depth below the bore's own total
  depth on the same form, one in Martin County 25,000 ft, and are not read against their plugs.
- **Which top.** Of the 1,728,101 plug records, 246,300 give a measured top alone and 1,055,851 a calculated top
  alone; 120,481 give both the same and 240,368 both different, by more than 100 ft at 50,330; 65,101 give neither.
  The measured top, "mechanically verified", stands where given. 20,269 give a top below their bottom and 40,456 no
  bottom.
- **By decade.** The bores with none across are older on the whole: of those plugged in the 1970s, 4,844 report a plug
  across the depth and 3,189 none; of those plugged in the 2020s, 37,516 and 1,898.
- **What the line says.** The `usable_water_bound` row ends with the plugs clause after the protection depths and the
  casing bound. At the Reagan County parcel: "plugs on file: 74 plugged well bores within 2 mi of the centroid carry a
  W-3 plugging record in the Full Wellbore file (segments 14 and 16, read 2026-11-08) giving the depth of usable water
  within the bore and the plugs set; of them 70 report a plug across that depth; at 2 the plugs lie above and below it
  and none across it; at 2 a plug with a depth not given, or given out of order, could lie across it; the nearest with
  none across it is API 42-383-10714 at 1.5 mi, plugged 1971-10-06, giving usable water to 450 ft and plugs at
  5,180–5,200, 500–636 and 1–20 ft — each its latest W-3, the operator's report of the plugs set and not a test of
  them, its usable-water depth its own, which can differ from a letter's". Of the bores whose latest W-3 reports plugs
  and gives the depth and which carry a letter's interval too, the W-3's depth and the deepest interval their letters
  give agree at 79,669 of 134,838; the W-3's is deeper at 31,218 and shallower at 23,951.
- **What moved with it.** The store was rebuilt from the same file of 2026-11-07 with layer 9 read again on 2026-11-12
  (172,455 features, 39 more than on 2026-11-08): the same 456,974 wells and 489,712 intervals, 5 positions moved. Six
  golden rows gain the clause (`usable_water_bound` at Orla, Gardendale, Tilden, Stanton, Sandy Land and the Midland
  Basin parcel) and nothing else in them changes; at Fort Stockton and in the Hill Country no plugged bore within 2 mi
  gives the depth, and the rows stand as they were. Each clause was read again from the raw file by a reader written
  apart from the builder and the line, its own distances on the GRS80 ellipsoid, and agrees in every count and in the
  nearest bore; its count across and its nearest bore are held in the fixture as checked by hand. Its entry on the
  freshness store moves with it; the page's row, which gives the file's own dates, does not.
- **Checked.** The ETL suite gives the builder a made-up file of twelve plugged bores: plugs across the depth, above
  and below it, all above and all below, one with only a bottom, one whose top is reported below its bottom, a W-3
  with no depth, a later W-3 standing over an earlier one, a latest W-3 with no plugs, an undated one, one 4.6 mi off,
  and a depth below the bore. It holds the records kept, the fields never read (a cementing company and a lease key
  are written into the made-up records), each class, the plugs' words and the line's, and on the store as built the
  count placed, each record's plugs and dates, and where the plugs lie across Texas.
- **Open.** Only each bore's latest W-3 is read: an earlier plugging the bore was re-entered after is not said. The
  W-3's own intervals of usable water (WB-PLUG-UWQP, four from and to depths, given on 34,579 W-3s) are not read, nor
  the casing and perforations a plugging record details (segments 17 and 18). A plug across the depth is what the W-3
  reports, not cement found sound; and 9,270 plugged bores have no position.

## A plugged bore, by its own records (2026-11-12)

The plugs clause took every bore whose latest W-3 reports plugs for a plugged bore. Some are not plugged by the file's
own records: the root segment does not mark them plugged, or a completion filing comes after their latest date plugged,
which a re-entry would leave, and then their latest W-3's plugs say nothing of the bore as it stands. The table now
keeps a bore only where its own records say it is gone, by the rule and the function the production index and the
wells store use since 2026-11-12 (`build_oil_production.gone_from`): marked plugged (the root's plug flag), a date
plugged on file, and no filing of its after that date, read in months. The builder reads those facts with the
production index's own reader (`wellbore_links`), a second pass over the file of about a minute.

- **Who is left out.** Of the 445,491 bores whose latest W-3 reports plugs in the file of 2026-11-07, 440,210 are gone
  by their own records. 4,283 have no plugged mark, and 998 are marked plugged with a completion filing in a month
  after their latest date plugged; none lacks a date. Of the 4,264 placed bores without the mark, the wells store gives
  3,632 a completion filing, a completion date or a shut-in month later than the W-3's date. A dossier says a bore with
  a plugging record and no plugged mark apart (`oil-dossier.md`), and the clause now leaves it out. A bore whose W-3s
  give no date at all would be left out too, its records giving no month it was gone from; the file holds none.
- **The table.** `protection-depths-4`, rebuilt from the same file with the surface holes the store held, so that no
  position moves: the WBFRESH table is the same in every column, and the plugged table keeps 430,976 placed bores
  (17,331 at a surface hole), each as it was, and loses 5,245; 9,234 have no position. The store is 20.1 MB.
- **Across, or not.** Of the 365,017 placed bores whose W-3 gives the depth, 320,349 report a plug across it; at 22,237
  the plugs lie above and below it and none across it, at 4,468 all above and at 1,633 all below; at 12,140 a plug with
  a depth not given, or given out of order, could lie across it; and 4,190 give a depth below the bore's own total
  depth.
- **What moved with it.** One golden row: at Sandy Land in Yoakum County the clause counts 247 bores, not 249, 211 with
  a plug across, not 212, and 13 with the plugs above and below and none across, not 14; the nearest with none across
  is the same. The reader written apart from the builder for the clause took the bores of the store as committed
  before, read each one's plug flag (position 91), its months plugged and its completion filings' dates (segment 03)
  from the raw file by its own parsing, and applied the rule itself. It agrees at all eight parcels, leaving out 2
  bores at Sandy Land and 1 at Orla, whose W-3 gives no depth, so that Orla's clause stands. The count across at Sandy
  Land is held in the fixture as re-read; the other seven rows' words do not move.
- **The dossier.** The plugs sentence a dossier gives its own bores reads the same table (`oil-dossier.md`), so it too
  speaks only of bores gone by their own records.
- **Checked.** The ETL suite gives the builder six made-up bores: one marked plugged with nothing after its W-3, one
  with no plugged mark, one with a completion filing after its W-3, one whose only W-3 gives no date, one with a
  filing in the month it was plugged and one with a filing years before. The first and the last two are kept, and the
  line counts only them. On the store as built it holds the counts to the bores read and to those placed, and every
  bore the table keeps in Martin County (4,548) to the wells store, which marks each one plugged. The made-up roots of
  the first plugs block carry the plug flag now, and its W-3 with no date plugged takes the date it reached RRC.

## Plugged with state funds, and material left in the hole (2026-11-12)

The W-3 says two more things a buyer near an old well would ask about: whether the state paid to plug it, and whether
the operator left something in the hole that a drill bit will not pass. The plugs table now keeps both, from segment 14
in wba091's words, and the plugs clause and a dossier say them.

- **What is read.** WB-PLUG-MATERIAL-LEFT (177): "OPERATOR INDICATES WHETHER OR NOT ANY NON-DRILLABLE MATERIAL WAS LEFT
  IN HOLE. FORMAT IS 'Y' = YES 'N' = NO". WB-STATE-FUNDED-PLUG-NUMBER (220-226): "THIS 7 DIGIT NUMBER IS ASSIGNED TO
  EACH LEASE THAT IS PLUGGED WITH STATE FUNDS." The number is read only for whether one is given, and is never kept.
- **What is kept.** `protection-depths-5`: where either holds, a fifth element of the bore's record, 1 where its latest
  W-3 gives a state-funded plugging number and 2 where it marks material left. Of the 430,976 placed plugged bores,
  30,629 give a number and 31,518 mark material left, 1,664 both. The numbers fall almost all after 1999: 13,284 on
  W-3s dated in the 2000s, 9,315 in the 2010s and 7,875 in the 2020s, and 155 before 2000. The store was rebuilt from
  the same file with the surface holes it held, and everything else in it is as it was; it is 20.2 MB.
- **What the line says.** Of the bores the clause counts, how many were plugged with state funds and how many report
  material left. At Orla: "4 of these 63 were plugged with state funds (a state-funded plugging number on each W-3); 4
  of these 63 report non-drillable material left in the hole". Four golden rows gain the part: at Orla, at Stanton (11
  of 70 with material left), at Sandy Land (28 of 247) and at the Midland Basin parcel (4 of 74). The reader written
  apart from the builder read positions 177 and 220-226 on each bore's latest W-3 itself and agrees at all eight
  parcels; its counts are held in the fixture as checked by hand (5 facts).
- **The dossier.** Section 8 names the entity's bores plugged with state funds and those whose W-3 marks material left,
  with their dates plugged (`oil-dossier.md`).
- **What it is not.** A state-funded plugging number says the state paid to plug the lease's wells. It does not say who
  was liable, what the plugging cost or whether the cost was recovered. Material left is the operator's own mark, and
  the file does not say what was left.
- **Open.** The W-3's own usable-water zones (WB-PLUG-UWQP, 137-176: four tops, then four bottoms, "THE DEPTH OF THE TOP
  OF USABLE WATER ZONE" and "THE DEPTH OF THE BOTTOM OF USABLE WATER ZONE") are given on 30,585 of the latest W-3s kept,
  17,302 of them with no maximum depth of usable water. Where a W-3 gives both, the deepest zone's bottom is that depth
  at 4,852 of 13,283, lies above it at 6,469 and below it at 1,962, so a zone is not read in its place. Not read
  either: whether a cementing report (W-15) was filed with the W-3, and the flag of an exception to "SWR 13A".
- **Checked.** The ETL suite gives the builder six made-up W-3s: a number, material left, both, a number of zeros, no
  depth, and a number alone 8 mi off. It holds the flags kept, no number kept, the line's counts and words for many and
  for one, the dossier's two sentences, and on the store as built the counts and the dossiers of the first 150 leases
  and gas wells with a state-funded bore, each naming exactly its flagged bores.

## The plugs against the protection letters' depth too (2026-11-12)

The plugs clause reads each plugged bore's plugs against the depth of usable water its own W-3 gives, the operator's
figure. RRC's protection letters give many of the same bores another: the depth to which usable-quality water must be
protected, the one the usable-water row reads first for the wells within 2 mi. Of the 144,739 placed plugged bores that
carry a letter, 131,841 have a W-3 that gives a depth too: the two agree at 78,192, and the W-3's is deeper at 30,874
and shallower at 22,775. The other 12,898 have a W-3 that gives no depth, and the clause said nothing of their plugs.
The clause and the dossier now read each such bore's plugs against its letters' depth as well, by the same rule,
whatever depth its W-3 gives or none.

- **What is read.** Nothing new, and the store does not change. The letters' depth is the one the reader gives each well
  (`depth_of`: the deepest bottom of its latest dated letter, else its deepest bottom), and the plugs are its latest
  W-3's, as the plugged table keeps them.
- **Across, or not.** Against the letters' depth, 119,828 of the 144,739 report a plug across it; at 14,089 the plugs
  lie above and below it and none across it, at 1,360 all above and at 777 all below; at 7,578 a plug with a depth not
  given, or given out of order, could lie across it; and 1,107 have it below the bore's own total depth on the W-3. The
  two readings part at 8,516 bores with a plug across the W-3's depth and none across the letters' (7,892 of them with
  plugs above and below it), and at 1,858 the other way. Of the 12,898 whose W-3 gives no depth, 10,316 report a plug
  across the letters' depth and 1,869 none.
- **The letters' dates.** At 33 bores the latest letter is dated after the W-3's date plugged, and at 1,684 no letter is
  dated; both are read as the others are.
- **What the line says.** The letters' part follows the W-3's part and its flags. At Orla: "RRC's protection letters
  give 31 of the plugged well bores within 2 mi a depth to which usable-quality water must be protected, each bore's
  from its latest dated letter: against that depth, 24 report a plug across it; at 7 the plugs lie above and below it
  and none across it; the nearest with none across it is API 42-389-30420 at 1.0 mi, its letters' depth 650 ft and its
  plugs at 3,700–3,760, 2,725–2,950, 690–740 and 1–100 ft". By the W-3's own depths there, 4 of 62 have none across. One
  bore is said as one, and where no plugged bore within 2 mi has a W-3 that gives a depth, the clause gives the letters'
  part alone.
- **What moved.** Six golden rows gain the part: Orla, Gardendale (5, each with a plug across), Tilden (3, the same),
  Stanton (49: 39 across, 1 none across, 9 that could), Sandy Land (64: 51, 3 and 10) and the Midland Basin parcel (40:
  37, 1 and 2). At Fort Stockton and in the Hill Country no plugged bore within 2 mi carries a letter, and the rows
  stand. The reader written apart from the builder and the line, now also reading each bore's WBFRESH records from the
  raw file itself (WB-TWDB-DATE, 6-13, and WB-UQWP-TO, 19-22), agrees at all eight parcels in every count and in the
  nearest bore; its counts and nearest bores are held in the fixture as checked by hand (16 facts).
- **The dossier.** Section 8 says, after the W-3's sentence, how many of the entity's plugged bores the letters give a
  depth and where their plugs lie against it, those with none across it by name (`oil-dossier.md`). Of the 1,941 Martin
  County leases and gas wells that a plugged bore reports on, 1,658 carry it.
- **What it is not.** A letter's depth is what the letter of its date found for that well, not today's determination,
  and a plug across it is what the W-3 reports, not cement found sound. Where the two depths part, neither record says
  which one the plugging was set to.
- **Checked.** The ETL suite gives the reader a made-up store of seven plugged bores and their letters: none across the
  W-3's depth and one across the letter's; one across the W-3's with two dated letters, where the later and shallower
  stands and every plug lies below it; one with no W-3 depth and two undated letters, where the deeper stands, with a
  plug across it; a letter below the bore; a bore with no letter; one 8 mi off; and one alone 16 mi north with no W-3
  depth. It holds the counts against each depth, the line's words with and without the W-3's part and for one bore, the
  dossier's sentence, and on the store as built each bore's letters' depth the WBFRESH table's own and the sentence of
  every Martin County lease and gas well that a plugged bore reports on. The first plugs block's bore with a letter now
  gains the part, said as one.
- **The line linter.** Its rule for a count of one with a plural took "1 reports a plug across it" for a plural noun: at
  its 120 random points in the oil counties it flagged six rows, the W-3's part among them, which has said "of them 1
  reports a plug across that depth" since the plugs clause began. "Reports" before a, an, no or none is now read as the
  verb, "1 reports filed" is still caught, and the 120 points give no hit.

## Each bore at its own position in the file (2026-11-12)

The protection-depths store placed a horizontal or directional well at its surface hole from layer 9 of RRC's GIS viewer
and any other at its bottom spot. 789 of its WBFRESH wells and 9,234 of its plugged bores had neither, and a horizontal
missing from layer 9 sat at its lateral's end, not at the pad where the surface casing is set. The Full Wellbore file the
builder reads gives each bore's own position too, and the wells store already places every bore there.

- **What is read.** Segment 13, `WBNEWLOC`, "Well Bore New Location" (non-recurring): `WB-WGS84-LATITUDE` (133-142) and
  `WB-WGS84-LONGITUDE` (143-152), each S9(3)V9(7) with its sign over-punched in the last character, "LOCATION OF WELL
  ACCORDING TO SYSTEM OF SPHERICAL COORDINATES OF THE EARTH WHICH RUN EAST AND WEST" (and "NORTH AND SOUTH"), read as
  the wells store reads them, the longitude taken west. Nothing else of the segment is read: not the abstract, the
  survey name, the block, the section, the distances from the survey lines, the plane coordinates or the verification
  flag (position 178, which in this file holds no 'Y', 'N' or 'C'). 1,013,848 bores carry a position; 6,889 of the
  segment's records give none, and none lies outside Texas's box.
- **What it is.** Where layer 9 gives a surface hole, the file's own position is that hole: within 0.01 mi of it at
  137,718 of the 138,579 bores layer 9 places, and like it a median 1.05 mi from the bore's bottom spot. Where the store
  had a bore at its bottom spot, the file's own position lies within 0.01 mi of that spot at 603,916 of 604,631.
- **Where a bore sits** (`protection-depths-6`): at its surface hole from layer 9 (else the casing store's), else at its
  own position in the file, else at its bottom spot (`surface_point` 1, 2 or 0). Where its own position lies more than
  5 mi from a bottom spot on file, farther than all but 5 of layer 9's 138,577 surface holes lie from theirs, one of the
  two is wrong and the file does not say which: the bore stays at its bottom spot (11 bores, 5.4 to 106 mi apart).
- **What moved.** 105 bores are placed for the first time, 2 of them in both tables: 13 of the WBFRESH wells (776 still
  have no position) and 94 of the plugged bores (9,140 still have none). 604,620 bores move from a bottom spot to their
  own position, 601,601 of them within 5 ft (the median 0.014 ft: the file gives seven decimals, the bottom spots
  eight). 160 move more than 0.05 mi, 69 of them horizontal by the wells store's rule, and the 18 that move more than a
  mile are all horizontal, the farthest 2.88 mi: a horizontal's pad in place of its lateral's end. Every bore at a
  surface hole stands where it was, every interval and plugging record is as it was, and the store is 19.5 MB.
- **The golden rows.** None of the eight parcels' `usable_water_bound` rows moves; the hash of the store they read does.
- **Checked.** A reader written apart from the builder and `oil_sources` decoded segment 13 from the raw file with its
  own reading of the over-punched sign: each of the 323,814 wells and 413,730 plugged bores at their own position sits
  exactly there, each at a surface hole is where the committed store had it, and each of the 15 at a bottom spot has no
  own position or one more than 5 mi off. The ETL suite gives the builder a made-up file of seven bores: a surface hole
  that stands over an own position, an own position 1.2 mi from its bottom spot, one alone with its longitude's sign a
  plain digit, one 8 mi from its bottom spot, one outside Texas, one of zeros, and a plugged bore at its own position;
  the abstract, survey name and block the file carries are never kept. It holds the reader to the placement and, on the
  store as built, the three placements' counts.
- **What it is not.** A position on file is RRC's mapping of the well, not a survey of it, and where two of RRC's records
  place a bore apart, neither says which is right.

## The ETL suite in less time (2026-11-13)

Main's full test job ran 27.6 to 30 minutes against the workflow's 30-minute limit, and on two of the last three merges
(runs 3408 and 3412) the type check, its last step, was cancelled. The ETL suite is 17 of those minutes. A profile of
the suite (cProfile, 2026-11-13) put about half of its time in parsing JSON, and most of that in the collector rather
than the parser.

- **The collector.** At its default thresholds Python's collector sets off full collections again and again while a big
  store is parsed: json builds millions of lists and dicts, none of them in a reference cycle, and each full collection
  walks every object the suite holds. In a fresh process the protection-depths store parses in 2.86 s with the
  collector at its defaults and in 0.89 s with it off; inside the suite, whose heap is large, the difference is far
  greater. The suite now raises the thresholds to (100,000, 50, 100) at its head. With that alone it ran in 14.6 minutes
  in place of 19.5 here, each of its 8,646 checks the same, and its peak fell from 5.45 GB to 5.25 GB. `release_stores()`
  still collects in full where it drops the stores, and nothing outside the suite's own process changes.
- **The protection-depths store, a table at a time.** The reader parsed the whole 71 MB of the store's text for each of
  its two tables, and the plugged table asks for the other as well, so each use parsed it twice; and `meta()`, which the
  dossier asks 4,553 times in the suite for the store's date, built the whole well table the first time after each
  release. The builder writes the store with its metadata first and its plugged table last, so `_load()` now parses the
  text before the plugged table's key, `_plugged()` that table's own value, and `meta()` the head of the file; a store
  laid out any other way is parsed whole. On the committed store every column, record and the metadata are as before.
- **The funnel's place lists.** `criteria.parse()` read the 16 MB city layer and the county list on every sentence. Each
  is now read once a process and shared read-only, so a sentence after the first is parsed in a millisecond in place of
  about a second, in the portal as in the suite.
- **Checked.** The ETL suite reads #296's made-up store laid out as the builder writes it and as json.dump spaces it, and
  holds the two to the same tables, records and metadata, the metadata read from the head with no table built; it holds
  each part of the committed store, read a table at a time, to the whole file parsed; and it holds the funnel's place
  lists to one read a process, a sentence's place still read. In the land the full ETL suite gave 8,649 passing lines
  in 14.9 minutes, against 24.5 at #296's land, and the presentation, engine and dsl-2 suites, which read `criteria.py`
  too, passed.
- **For Ethan.** The proposal in "Still to do" stands: with the suite this much faster the full job should fit under 30
  minutes, with less room than 45 would give it.

## Two more registers, and a zero adds nothing (2026-11-13)

Central Texas GCD's and Plum Creek CD's answers to the register letters of 11-04 came on 11-10 in messages the Gmail
connector's raw fetch could not carry (11.8 MB and 20.8 MB). Gmail's attachment tool, which takes a file of up to 12 MB,
brought each of their attachments on 11-13. They are saved under `replies/registers_35/` and `replies/registers_65/`,
each with its row in `reply_attachments.csv`.

- **A zero adds nothing** (`district-permit-register-3`). Central Texas GCD's permit list carries a reported amount in
  acre-feet on each of its 199 permits, 197 of them zero. The importer counted every row with an amount toward the
  floor of three, so it would have stated a sum over 199 rows that was the other two permits' own. A used column is
  now summed over its amounts above zero, the floor counts those rows alone, and the permits a used sum is set beside
  are those with both a volume and an amount above zero. Central Texas GCD's store states no reported sum.
- **The three held registers, imported again.** Neches and Trinity Valleys GCD's and Menard County UWD's stores are as
  they were but for the version and the day. San Patricio County GCD's metered-use column has 17 rows with an amount,
  5 of them zero: its sum is still 2,855.08 as written, and it is now set beside the 12 permits above zero, allowed
  10,346 acre-feet a year (on 11-11, beside 16 permits and 11,217).
- **Central Texas GCD** (`registers` n=35). `permits_11_10_2026.csv` is its register, a permit a row: 199 permits, 132
  with a volume above zero, 8,482 acre-feet a year. The 118 approved allow 7,960; 20 are terminated, and the 3 pending
  and 1 denied are stated together, 478 between the 4. The median permit is 10 to 50 acre-feet; 3 allow 500 or more,
  none 1,000. By aquifer as the District spells them, the Ellenburger-San Saba's 33 permits allow 5,765 acre-feet a
  year and the Trinity's 17 allow 687, and 43 with a volume name none. 52 permits end in 2027 (3,386 acre-feet a year
  between them), 30 in 2028 (1,177), 13 in 2029 (1,856), 15 in 2030 (989) and 11 in 2031 (370). The list has no use or
  county column; its "Type" column says whether the well is existing or new and metered, and is not read.
- **Its production** (`production_volumes_11_10_2026.csv`): each well's volume by month, January 2010 to December 2026
  (2026's months mostly empty), for 180 wells, the well's number dropped. The header states no unit. Each year's
  volumes above zero add to, as gallons, 314 acre-feet in 2010 (24 wells), 1,651 in 2011, 1,428 in 2012, 1,607 in
  2013, 1,710 in 2014, 1,888 in 2015, 1,244 in 2016, 1,719 in 2017, 1,991 in 2018, 2,115 in 2019, 2,664 in 2020, 2,528
  in 2021 (100 wells), 3,474 in 2022, 3,031 in 2023, 2,905 in 2024 and 3,098 in 2025 (126 wells). The District's chart
  of 2025's reported production by aquifer adds to 3,312.3 acre-feet, and its updated chart to 3,324.9, so the file's
  2025 sum, as gallons, is 7% below the District's own. Two more PDFs chart each permit's permitted and reported
  production in 2025: a permit's own figures, not read.
- **Its well registry** (`search_results_11_10_2026.csv`), which the letter did not ask for: 9,954 registered wells in
  138 columns, the owners', drillers' and pump installers' names and addresses and each well's position, parcel and
  legal description beside its use, aquifer, depth, casing, pump and status. It is kept in `replies/` and not read.
- **Plum Creek CD** (`registers` n=65). `PCCD Permitted Wells 2026.xlsx` lists wells, not permits: 57 wells, 44 with a
  permitted amount above zero, 17,505 in all. The sheet states no unit; it is read in acre-feet a year (`--unit af`),
  the unit of the permit table in the District's draft 2025 report, whose total of 17,466.67 acre-feet permitted as of
  August 2025 is within a quarter of one percent of it. Its 22 public supply wells hold 14,969 acre-feet a year and its
  17 irrigation and agriculture wells 1,910; its poultry and commercial wells are stated together, 625.93 between 5;
  and the aquifer split is withheld whole, the Carrizo having one well with a volume. Since a well is not a permit,
  each sum the store states was checked against the report's own permit table: the public supply wells are four
  permits' and the irrigation and agriculture wells thirteen's, and the five held together are two poultry production
  permits' wells and a commercial well of a permit that table, which lists no commercial permit, does not hold. A
  Production column, its header with no unit or year and its sum like no year's use, is not read.
- **Its reports**: the draft 2025 water use report and, in `Water Use.zip`, fourteen annual reports for 2011 to 2024.
  As each prints it, the permit holders used 2,011.87 of 13,965.17 acre-feet permitted in 2012, 1,560.1 in 2013,
  1,668.45 of 12,764.5 in 2014, 1,675.49 of 12,804 in 2015, 1,562.538 of 17,504 in 2017, 1,704.474 in 2018, the same
  1,704.474 of 17,466.67 in 2019, 1,503.69 in 2020, 1,593.45 in 2021, 2,010.797 in 2022, the same 2,010.797 in 2023 and
  1,758.4419 in 2024; and in the draft for 2025, 1,902.686 of 17,466.67, or 10.90%, with exempt use of 402.55
  acre-feet. The report of 2011 and the two pages for 2016 state no such total. Each report also lists each permit
  holder's own use, which is not read. The District wrote that all its permits are for 30 years, each reviewed every
  five.
- **No route yet** for Central Texas GCD's production file, its registry or Plum Creek CD's reports:
  `district_production.json` holds what districts publish, and these were sent. A plan round decides.
- **Checked.** The ETL suite gives the importer a list whose used column is three zeros and two amounts, which states
  no sum; three amounts above zero, which state theirs beside no permitted sum, since the two permits left out would
  be its difference from the total; and five, which state theirs beside the same five permits' volume. It holds both
  new stores to their counts, with every sum over three rows or more and no reported sum in Central Texas GCD's, and
  every register through the importer to its third version.
- **Not changed.** No row reads a register store yet, and no golden row moves.

## The W-3's usable-water zones (2026-11-13)

The plugs clause reads each plugged bore's plugs against the depth of usable water its W-3 gives and against its
letters' depth. A W-3 can also list the zones of usable water in the bore, up to four, each with a top and a bottom;
they were left for later when the W-3's flags went in. 17,627 of the plugged bores whose latest W-3 lists zones give no
usable-water depth beside them, so the clause said nothing of those bores' plugs. The store now keeps the zones, and the
clause and the dossier read each zone's base against the plugs.

- **What is read.** Segment 14's `WB-PLUG-UWQP` (137-176): `WB-PLUG-FROM-UWQP` OCCURS 4 TIMES, "THE DEPTH OF THE TOP OF
  USABLE WATER ZONE", then `WB-PLUG-TO-UWQP` OCCURS 4 TIMES, "THE DEPTH OF THE BOTTOM OF USABLE WATER ZONE", each PIC
  9(05). 36,042 of the file's 484,723 W-3s list a zone, 41,306 zones in all; 589 slots are not digits and are not read.
- **What is kept** (`protection-depths-7`). On the latest W-3 the store keeps, where it lists any, its zones as given, a
  sixth element after the flags (0 where neither holds). 31,930 of the 431,070 placed plugged bores have them, 36,899
  zones: 27,885 bores list one, 3,188 two, 790 three and 67 four. A top of 0 is kept as 0, the surface, which the file
  cannot tell from a top not given. Where a W-3 gives both, its deepest zone's bottom is its usable-water depth at 4,852
  of 13,284 bores, below it at 1,962 and above it at 6,470, so the zones are kept beside the depth, not in its place.
  Every other column of both tables is as it was, the surface holes those of layer 9's read of 2026-11-12, and the store
  is 19.7 MB.
- **How a zone is read.** At its bottom, the base of the zone, by the rule the W-3's depth is read by: a plug across it,
  one that could be, plugs above and below it, above it or below it, or a bottom below the bore's own total depth. A
  zone with no bottom (2,120 in the file) or a bottom above its top (3,759) is counted and not read.
- **Across, or not.** Of the 31,807 zones that can be read, a plug lies across the base of 16,479; none does at 10,974
  (8,602 with plugs above and below it, 1,901 with all above and 471 with all below); at 673 a plug with a depth not
  given, or given out of order, could; and 3,681 lie below the bore's own total depth. 5,092 cannot be read. By bore, a
  plug lies across every zone's base read at 12,462, and 10,756 have a zone none lies across, 8,855 of them among the
  W-3s that give no usable-water depth.
- **What the line says.** The zones' part follows the W-3's part and its flags, before the letters' part. At Sandy Land:
  "the latest W-3s of 14 plugged well bores within 2 mi list 14 usable-water zones (the depth of the top and the bottom
  of each): a plug lies across the base of 1; none across the base of 12; at 1 a plug with a depth not given, or given
  out of order, could lie across it; the nearest bore with a zone whose base no plug lies across is API 42-501-00808 at
  0.2 mi, plugged 1981-03-12, listing usable water at 350–1,950 ft and plugs at 1–214 ft; 13 of these W-3s give no
  usable-water depth beside the zones". One bore, or one zone, is said as one.
- **What moved.** Six golden rows gain the part: Orla (2 zones: none across the base of 1, and 1 below the bore),
  Gardendale (3, each with a plug across), Tilden (7: 4 across, 3 none), Stanton (2, none across either), Sandy Land
  (14: 1, 12, and 1 that could) and the Midland Basin parcel (1, with a plug across). At Fort Stockton and in the Hill
  Country no plugged bore within 2 mi lists a zone, and the rows stand. The reader written apart from the builder and
  the line, now reading each bore's zones from the raw file itself (137-176), agrees at all eight parcels in every count
  and in the nearest bore; its counts and nearest bores are held in the fixture as checked by hand.
- **The dossier.** Section 8 says, after the flags, how many zones the entity's plugged bores' W-3s list and where the
  plugs lie against each base, the bores with a zone none lies across by name (`oil-dossier.md`). Of the 1,941 Martin
  County leases and gas wells that a plugged bore reports on, 54 carry it: at 11 a plug lies across every zone's base
  read, at 29 a zone has none across, and at 14 the zones read could have one across, lie below the bore or cannot be
  read.
- **What it is not.** A zone is the operator's entry on the W-3 of where usable water lies in the bore, not RRC's
  determination and not a measurement, and a plug across its base is what the W-3 reports, not cement found sound.
- **Checked.** The ETL suite gives the builder a made-up file of five plugged bores: two zones, each with a plug across
  its base; no usable-water depth and a zone none lies across, the plugs above and below its base; a zone whose plugs
  all lie below it, a zone below the bore and a slot of letters; a zone with no bottom and one with its bottom above its
  top; and a W-3 with no zone. It holds the records kept and the counts, each zone's class, the summary, the line's
  words, the dossier's sentence, and on the store as built the plugged table's zones against the store's own counts. The
  four older plugs blocks hold the store to its seventh version.

## The H-15's base of usable water (2026-11-13)

The usable-water row gives the depths RRC's protection letters set, the casing bound and the plugs. An H-15, the report
of a test on an inactive well bore (RRC's guide gives its status as that of "the 25+ year old inactive wellbore relative
to H-15 test requirements"), also gives a base of usable water, and of the 165,485 placed bores whose H-15 gives one,
99,579 carry no protection letter in the file. The store now keeps each bore's base from its most current H-15 that
gives one, with that report's test, and the row and the dossier say them.

- **What is read.** Segment 23, WBH15, "Well Bore H-15 Report": `WB-H15-TEST-DATE` (62-69, "Date the test on the
  wellbore was conducted."), `WB-H15-BASE-USABLE-WATER` (70-75, PIC 9(06), "The bottom of the deepest usable water in
  the bore area. This is determined by the Texas Water Commission."), `WB-H15-TYPE-TEST-FLAG` (76: F "Fluid Level Test",
  M "Mechanical Integrity Test"), `WB-H15-TOP-OF-FLUID` (77-82, "Top of fluid in the wellbore if fluid level test
  conducted.") and `WB-H15-FLUID-TEST-FLAG` (83: W "Wire Line Test", S "Sonic Survey", V "Visual Test", O "Other", said
  on the line as another kind of test). Nothing else: not the operator, lease, well or gas well number on the report,
  nor its remarks (segment 24). Of the file's 1,052,087 H-15s, 875,224 give a base and 176,863 none.
- **Which report.** The guide's date key puts the most current first. Its definition, "Derived by subtracting the
  mailing date for the H-15 Listing from 999999999. This provides us with a date key placing the", breaks off on its
  page (2-70), where the line for the record ID reads "most current segment in the first position encountered when
  reading the data base." The file bears it out: of 704,528 consecutive pairs of dated H-15s within a bore, 703,195 run
  newest first by test date. The store keeps each bore's first H-15 that gives a base no deeper than the deepest bottom
  any protection letter in the file gives, 9,951 ft (246 deeper are counted and left out, and 4 bores have only such):
  at 110,241 bores the most current H-15, at 57,036 an earlier one where the most current gives none.
- **What is kept** (`protection-depths-8`). A third table, `h15`, placed as the others are: 165,485 bores (5,526 at a
  surface hole, 159,956 at their own position in the file, 3 at a bottom spot; 1,792 not placed), each with the test
  date, the base, the test type, the top of fluid and the fluid test's kind. The bases run 1–9,760 ft, a median 490
  (quartiles 250 and 1,025). By test: 109,125 fluid level tests by sonic survey, 7,773 by another kind, 5,198 by wire
  line, 1,158 visual and 199 not said; 38,937 mechanical integrity tests; 3,095 with no type. The median test year is
  2019: 77,187 tested since 2020, 16,468 before 2000 and 3,413 undated. The other two tables are as they were, and the
  store is 22.4 MB (19.7 before).
- **Against the letters.** 99,579 of the bores carry no protection letter in the file, so for them the H-15 is the only
  depth of usable water the store holds. Of the 65,906 that carry one, the base is their protection depth (the deepest
  bottom of the latest dated letter) at 28,799, shallower at 14,074 and deeper at 23,033; 46,960 are within 50 ft of it.
- **The top of fluid.** 123,251 of the reports kept give one, all of them fluid level tests: it lies above the base at
  18,018, at it at 178 and below it at 105,055.
- **What the line says.** The H-15 part follows the letters and the casing bound, before the plugs. At Orla:

  > H-15 reports on file: 32 well bores within 2 mi of the centroid carry an H-15 in the Full Wellbore file (segment 23,
  > read 2026-11-08) giving the base of usable water, "The bottom of the deepest usable water in the bore area. This is
  > determined by the Texas Water Commission." in RRC's guide: a median 800 ft (400–1,200 ft across them); 17 of them
  > carry no protection letter in the file; the nearest is API 42-389-00103 at 0.2 mi, 750 ft, tested 2026-07-23, a
  > fluid level test, the top of fluid at 2,998 ft by sonic survey; of the 24 whose report gives the top of fluid, 2
  > found it above the base — each its most current H-15 that gives a base

  One bore is said as one, with its own test. The nearest bore is named with its base and its test.
- **What moved.** Five golden rows gain the part: Orla (32 bores, a median 800 ft), Gardendale (2, 1,550 ft), Stanton
  (18, 300 ft), Sandy Land (87, 400 ft, 48 with no letter) and the Midland Basin parcel (7, 450 ft). At Fort Stockton,
  Tilden and in the Hill Country no bore within 2 mi has an H-15 that gives a base, and the rows stand. A reader written
  apart from the builder and the line, re-reading each bore's H-15s from the raw file itself (62-83 and no other place
  in the record) and the deepest letter over the whole file, agrees at all eight parcels in every count, the median and
  range and the nearest bore's record, and each bore's record equals the one stored; its figures are held in the fixture
  as checked by hand (24 facts).
- **The dossier.** Section 8 says, after the H-15 records, the base each of the entity's bores' H-15s give, with its
  test, and how many fluid level tests found the top of fluid above it (`oil-dossier.md`). 754 Martin County leases and
  gas wells carry it, 198 of them with a fluid level test that found the top of fluid above the base.
- **What it is not.** The base is the report's entry, which the guide says the Texas Water Commission determines: not
  RRC's letter for the bore, which can differ, and not today's determination. A top of fluid is what that test found on
  its date.
- **Checked.** The ETL suite gives the builder a made-up file of six bores: a most current H-15 with no base and an
  earlier one with a base and a fluid test; a letter and an H-15 at the same depth; a base deeper than any letter and
  then one within; only a base deeper than any letter; a base of letters; and a letter with no H-15. It holds the
  records kept and the counts, the summary, the line's words, the dossier's sentence, the same store written with spaces
  and one with no H-15 table, and on the store as built the table against the store's own counts. The older blocks hold
  the store to its eighth version, and the block that reads the store a table at a time reads the third table too.

## Inactive well bores near a parcel, by their H-15 status (2026-11-13)

The oil wells row counts the well bores within 2 mi: how many, how many horizontal, producing and plugged. The wells
store also keeps each bore's H-15 reports (segment 23: how many, and of the most current its status, the date that
status was assigned, its test and the month the next is due), which the dossier reads for an entity's own bores. The row
now says them for the bores near a parcel.

- **What it says.** After the counts: of the bores within 2 mi not marked plugged, how many carry H-15 reports, whose
  status RRC's guide gives as that of "the 25+ year old inactive wellbore relative to H-15 test requirements"; the
  status each one's most current report gives, most often first, in the guide's words (`WB-H15-STATUS`: A "H15 filed was
  APPROVED", C "Wellbore status has changed and bore is now COMPLIANT", D "H15 is DELINQUENT", N "H15 was filed but not
  APPROVED", P "H15 APPROVAL is PENDING", W "A W3A plugging extension was filed for the wellbore", U "UIC H5 Violation",
  E "H15 no test proj ext", X "Denied W1X application due to invalid H5 Test."), a report with no status counted apart;
  and the nearest whose most current report is delinquent, with the date that status was assigned (`WB-H15-STATUS-DATE`,
  "Date the current status of the H-15 was assigned."). A plugged bore is left out by the same mark the row's plugged
  count reads.
- **Across Texas.** Of the 1,013,858 placed bores in the wells store, 103,054 not plugged carry H-15 reports. The most
  current says "Wellbore status has changed and bore is now COMPLIANT" at 39,744, "H15 filed was APPROVED" at 34,982,
  "H15 is DELINQUENT" at 13,002, "H15 was filed but not APPROVED" at 1,323, "UIC H5 Violation" at 1,111, "H15 APPROVAL
  is PENDING" at 76, "H15 no test proj ext" at 35 and "A W3A plugging extension was filed for the wellbore" at 26;
  12,755 give no status. Another 116,298 plugged bores carry them, 110,578 of those compliant. In Martin County 298
  bores not plugged carry them, 10 of them delinquent.
- **What moved.** Five golden rows gain the part: Orla (16 bores: 10 compliant, 5 approved, 1 with no status),
  Gardendale (2, both compliant), Stanton (7: 4 approved, 3 compliant), Sandy Land (140: 97 compliant, 28 approved, 1
  not approved, 1 UIC violation, 13 with no status) and the Midland Basin parcel (2: 1 approved, 1 with no status). None
  of the eight has a delinquent bore within 2 mi. At Fort Stockton, Tilden and in the Hill Country no bore within 2 mi
  that is not plugged carries an H-15. A reader written apart from the line and the wells store's parser, re-reading
  each bore's plug mark and H-15 status from the raw file itself, agrees at all eight parcels; its counts are held in
  the fixture as checked by hand (18 facts).
- **One place for the words.** The guide's words for the statuses moved from the oil dossier to the oil wells reader,
  which the dossier imports; the dossier says them as before.
- **What it is not.** A status is RRC's record of where a bore stands against the H-15 test requirement, as the file
  gives it: not a test of the bore, a finding that it leaks, or a plugging order. Nearness is not a finding about the
  parcel's groundwater.
- **Checked.** The ETL suite gives the reader eight made-up bores (a plugged one left out, two approved, two delinquent,
  one with no status, one with no H-15 and one UIC violation) and holds the line's words, its order and the nearest
  delinquent; one bore said as one; silence where every bore is plugged or carries none; the dossier's words the same
  object; and at Orla, on the store as built, the part after the counts from the bores the ring holds.

## The gap inventory's last full build (2026-11-13)

The gap inventory is rebuilt on checkouts that lack three gitignored overlays (districts, protected areas and zoning).
Their rows are carried from the last inventory built with the whole estate on disk (`build_water_gaps.py
--carry-absent-from`), and `water-gaps.md` names that build's date. The builder took the date from the inventory it was
handed. After the first carried inventory, each rebuild was handed the one committed before it, so each named its
predecessor as the last full build: the page of 2026-11-12 said 2026-11-10.

- **What git shows.** The first carried inventory (`b59a6cde`, 2026-10-29) was carried from the full build of 2026-09-22
  (`2ab92475`, nothing missing from disk). Every later one names the inventory before it, and none since 2026-09-22 was
  built with the whole estate on disk.
- **The fix.** An inventory carried from one that was itself carried now names the full build that one came from, not
  that one's own date. Rebuilt once from the inventory of 2026-09-22, the page says "the last full build: 2026-09-22",
  and later rebuilds from the committed inventory keep that date. The rows do not move: the carried rows are written
  from the overlays' declarations, never from the inventory carried.
- **Checked.** The ETL suite builds the inventory carried from a made-up full build of 2026-11-10, and from an inventory
  dated 2026-11-12 that was carried from it, and holds both to name 2026-11-10.

## Permian Basin UWCD's rules on oilfield water (2026-11-13)

Permian Basin UWCD (Howard and Martin counties) was first by oil and gas activity among the districts whose rules had
not been read for oilfield water. It was held back while Martin County work was paused (the decisions of rounds 1 and 2,
above). Ethan unpaused Martin County for the proof of concept once the statewide layers were in place (#112), and the
district's rules are now read.

- **What was read.** The Rules of The Permian Basin Underground Water Conservation District, enacted February 8, 1993,
  amended November 19, 2024 and effective January 1, 2025, at the address the District's rules page links (454,399
  bytes, sha256 `8ee0d575…`), in the copy `fetch_district_rules.py` keeps. The text was read whole, and every quote was
  found verbatim in it before it was written.
- **What it says.** A well supplying a drilling rig is exempt on the statute's conditions: the Railroad Commission
  permit holder drills and operates it, on the lease or field the rig serves (Rule 3B(a)(2)). The District may cancel
  the exemption once the well no longer supplies the rig alone (3B(c)(2)). Every well needs a permit or, if exempt, an
  approved registration before it is drilled or operated (Rule 3A(a), 3B(h)(1)), and no well produces water until it is
  registered or permitted (5(B)). Exempt water moved out of the district "is subject to any applicable production and
  export fees under Sections 36.122 and 36.205" (3B(g)): the rules set no export permit and no fee schedule of the
  District's own, which the block encodes as NO, as it does for South Plains. There is no short-term permit, only an
  exemption of up to 180 days for a well supplying a rig that drills a groundwater production well the District
  permitted (3B(a)(4)). The rules are silent on frac water, on water used in producing an oil or gas well and on
  metering or reporting such a well. The text has no "frac", "hydraulic" or "meter", and its reporting rules are a
  driller's records within 60 days of completion (5(A)) and a surface coal mining permit holder's monthly report
  (3B(d)).
- **What moved.** Stanton's oilfield supply wells row now closes on the district's own rules, the first Martin County
  row to do so. The clause is held there as always present, and its five answers are held as checked by hand against the
  rules' text. The other seven golden parcels' oilfield supply rows move only in the rules file's hash.
- **The counts.** 50 districts are read, reaching 112 counties (Howard and Martin added), and the county coverage, the
  gap inventory and the freshness page are regenerated. Seventeen still answer frac water in their own words. Permian
  Basin UWCD is SILENT on it. A letter asking for its records on a frac-supply well is prepared, a short one of
  its own as the District has no permit-register letter, and it is not sent.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, each quote against the held text where the
  text is on the machine, the clause through the GCD layer's short name, and Stanton's line closing on it before its
  source note.

## A frac-water question after a letter that went without it (2026-11-13)

Each district whose rules are SILENT on a well supplying frac water is asked for its records on such a well. A district
that has a permit-register letter is asked inside it, as item 3, and the rest by a short letter of their own
(`prepare_district_requests.py`). The builder folded the question into the permit-register letter whether or not that
letter had gone. 31 permit-register letters went, on 2026-10-31 and 2026-11-04, to districts whose rules have no
oilfield: block yet. Gateway, Guadalupe County, Kenedy County and San Patricio County are among them, and their rules
are held and next in line. Had any of the 31 been read as SILENT, the queue would have counted the question as asked on
the day its letter went, in a letter that never carried it, and the draft of the sent letter would have gained it.

- **The rule.** A question is folded into a permit-register letter only while that letter has not gone, or where its
  text as sent carries it. A sent letter with no copy as sent on record counts as having gone without it. Otherwise the
  question gets a short letter of its own, NOT SENT, which says that the District's permit-register letter went on that
  date without it and that this is a second letter. The letter also tells the District that it is separate from the
  earlier request and asks for different records. The sent letter's draft is not given the question. The queue marks
  such a question with `after_permit_register_letter_sent`, and whether a second letter goes is a person's decision.
- **What the queue held.** Nothing moves today. Each of the 20 frac-water questions counted as asked inside a sent
  permit-register letter is in that letter's text as sent, as is Duval County's question on its rules.
- **Checked.** The ETL suite holds every question that a sent letter is said to ask to that letter's text as sent. It
  then builds the queue again, its letters written to a scratch directory, with a made-up SILENT block for a district
  whose letter went without the question. The question becomes a second letter, NOT SENT, that says so, and every other
  request, question and letter, the sent letter's draft among them, comes out as the queue holds it.

## Gateway GCD's rules on oilfield water (2026-11-13)

Gateway GCD (Childress, Cottle, Foard, Hardeman, King and Motley counties) was next by RRC wellbores and active disposal
wells among the districts whose rules had not been read for oilfield water, after Permian Basin UWCD.

- **What was read.** The District Rules of the Gateway Groundwater Conservation District, adopted July 1, 2003 and last
  amended September 4, 2025, at the address the District's rules page links (716,938 bytes, sha256 `cf8dc2c7…`), in the
  copy `fetch_district_rules.py` keeps. The text was read whole, and every quote was found verbatim in it before it was
  written.
- **What it says.** A well supplying a drilling rig needs a District registration but no permit, on the statute's
  conditions (Rule 8.1(1)(B)). Its registration form is filed before it is drilled (8.2(1)), and a new one meets the
  spacing rule (8.2(2)). The District may cancel the exemption, require a permit, restrict production and assess fees
  once the well no longer supplies the rig alone (8.1(2)(B)). Groundwater may not leave the District without a transport
  permit from the Board, held besides the permit to drill and produce (Rules 9.1, 9.2), and exempt water that leaves
  pays any applicable production and export fees (8.1(6)). The export fee is negotiated or up to 20 cents per thousand
  gallons over the production fee, set after a hearing (9.6(b)). Metered pumpage and transport reports are required for
  a well with a transport permit or a density exception, its meter installed at the owner's expense when it is drilled
  (8.8(2), 6.2(2)). No permit class serves short-term use: there is a temporary permit of up to four months while a
  contested permit case is completed (13.4(5)), and an exemption of up to 180 days, which the District may extend, for a
  well supplying a rig that drills a District-permitted groundwater well (8.1(1)(D)). The rules are silent on frac water
  and on water used in producing an oil or gas well. The text has no "frac" or "hydraulic".
- **A rule the text does not hold.** Rule 14.4(B), on abandoned wells, says "Water wells used for oil and gas operations
  are required to comply with District Rule 9.2.5." These rules have no Rule 9.2.5: Rule 9 is the transfer of
  groundwater out of the District, and 9.2 stops at (3). The same paragraph's "9.1.(a)(2-3)" points into the same older
  numbering. Nothing is read from either reference. The frac-water letter asks for the records that govern such a well,
  which reach whatever that rule now is.
- **The letter.** Gateway's permit-register letter went on 2026-11-04, before its rules were read, and did not carry the
  frac-water question. Under the rule of the section above, the question is a second, short letter of its own, prepared
  and not sent, which says so. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 51
  districts are read, reaching 118 counties (Childress, Cottle, Foard, Hardeman, King and Motley added). The county
  coverage, the request queue, the gap inventory and the freshness page are regenerated. Seventeen still answer frac
  water in their own words, and thirty-four are SILENT. The entry's export field, which said "not read in this pass",
  now says what Rule 9 holds.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, and each quote against the held text where
  the text is on the machine. It holds the clause through the GCD layer's short name, and a point at Quanah whose
  oilfield supply wells line closes on it before its source note.

## Hemphill County UWCD's register, and no permit given back across splits (2026-11-13)

Hemphill County UWCD answered its register letter of 11-04 at 18:18 UTC on 11-12, after that day's check-in had read
the mail (step 55's section). Gmail's attachment tool brought its three files, saved under `replies/registers_39/`, each
with its row in `reply_attachments.csv`; the statement of charges is saved as `request_charges_2026-11-10.doc`, since its
name as sent carries the requester's. Read through the importer as it stood, the register would have given one permit's
volume back, though every sum it stated was over three permits or more: the small production permits' sum, less those
written to end in 3003 to 3025, less the cancelled ones, was the one expired small production permit's own. So the
importer was made to look across its splits before the register went in (`district-permit-register-4`).

- **No permit given back across splits.** Every sum a store states is an equation over its permits' volumes: the total,
  each split's groups and what each holds back together, the sheet's own total, and the permits beside a used sum. A
  permit's volume is given back exactly when its unit vector lies in their row space. After the floor of three, the
  importer withholds the smallest group sum that holds a permit given back, and again, until none is, and counts what it
  withheld (`sums_withheld_across_splits`). The six registers were audited the same way from their lists, outside the
  importer: none of the five already on `main` gave a permit back, and Hemphill's withholds four sums.
- **A permit's kind**, read only where `--map kind=<column>` names it, since a column called "Type" can say something
  else (Central Texas GCD's says whether a well is existing or new). A kind is kept as spelled only when every word of it
  is a kind word, under the same floor as every split.
- **An end date centuries on**, more than a hundred years after the list was received, ends under "no end in view", the
  years as written said once in the meta. A year is now read from a date written as text up to 3999, as from a date cell.
- **One county and one aquifer for a whole list**, where the list has no such column and the office's own words give
  them (`--county-for-all`, `--aquifer-for-all`). A list with the column, a county not among the 254 and an aquifer that
  reads as a name are refused.
- **The register** (`registers` n=39). `Permits.xlsx` holds a permit a row, 273 rows, each permit's amount in acre-feet a
  year and in gallons, the two agreeing on all 139 permits with an amount above zero. It is read in acre-feet (`--unit
  af`, the column's header saying only "Amount By Acres"), its "Type" column as the kind, and Hemphill County and the
  Ogallala for the whole list on the office's word: "Our district all falls in Hemphill County and only Hemphill County
  and all our wells are in the Ogallala Aquifer." 139 permits allow 7,385 acre-feet a year. The 124 active allow 5,449
  and the 9 cancelled 228; the 3 expired and the 3 whose status does not read as a class are held back together, 1,708
  between the 6. By use, the 7 irrigation permits allow 1,742 and the 4 livestock permits 195; the 125 that name no use
  and the three uses of a permit each are held back together. By kind it counts 134 drilling permits
  ("Construction/Drilling"), with no amount, 125 small production permits, 13 large production permits and one export
  permit, and states no kind's sum. The median permit is under 10 acre-feet a year; 20 allow 100 to 500, and one 1,000
  to 5,000.
- **An end date 999 years on.** 115 permits are written to end in 3003 to 3025, each 999 years after its first date.
  They are the active small production permits, and Rule 5.119(b) reads: "Production permits for small production wells
  do not expire unless a SCDA order is issued" (a strategic conservation depletion area, where the aquifer's decline
  exceeds the acceptable rate). Under Rule 2.003 a small production well is one equipped to produce 288,000 gallons a day
  (200 gpm) or less, and a large one more; the large production permits carry the five-year terms Rule 5.119(a) sets.
  The 115 allow 2,138 acre-feet a year with no end in view; 4 permits end in 2008 (790) and 4 in 2027 (1,308), and the
  other years' 16 are held back together.
- **Its production** (`Production.xlsx`): 333 metered readings at 21 wells, each in gallons and acre-feet, agreeing on
  all 333, dated as reported from 2021-12-14 to 2026-10-13. By the year reported: 2022, 48 readings at 18 wells, 4,275
  acre-feet; 2023, 66 at 17, 3,469; 2024, 69 at 18, 4,282; 2025, 62 at 17, 3,518; and 2026 to 10-13, 65 at 17, 4,091
  (2021, 23 readings in December alone, 868). A reading is dated when it was reported, and the sheet does not say what
  period each covers, so these are sums of what was reported in each year, not each year's production. 49 readings are
  zero and one is negative. Who reported each reading is a column not read. Like the other districts' production by
  well, it has no route yet; a plan round decides.
- **The five other registers**, imported again under the fourth version, are as they were but for the version, an
  empty kind split and no sum withheld, except Central Texas GCD's. Six of its rows are written to end in 3000; they read
  as unstated before, a year the importer did not take from text, and now have no end in view: 5 permits, 146 acre-feet
  a year.
- **Checked.** The ETL suite holds the solver on small sums, and the importer on made-up lists: a kind column named and
  one never guessed, three permits written to end in 3005 to 3007, a county and an aquifer for a whole list and the three
  refusals, and a list whose small permits less those with no end in view and less the cancelled are one permit's own,
  which under the floor alone states all three sums and under the fourth version gives no permit back. It holds
  Hemphill's store to its counts and sums, #274's and #303's checks to the fourth version, and the seven district stores.
- **Not changed.** No row reads a register store yet, and no golden row moves.

## Texana GCD's rules on oilfield water (2026-11-13)

Texana GCD (Jackson County) was next by RRC wellbores and active disposal wells among the districts whose rules had not
been read for oilfield water, after Gateway GCD.

- **What was read.** The Texana Groundwater Conservation District's Rules of the District, adopted October 17, 2024, in
  the copy `fetch_district_rules.py` keeps (sha256 `6db2ef84…`). Every page's running footer still reads "Management
  Proposed Revision - 20240919", which the District's entry already notes. The text was read whole, and every quote was
  found verbatim in it before it was written.
- **What it says.** The rules take the statute's exemptions by reference, "otherwise exempt under Section 36.117,
  Water Code" (Rule 1.1), the rig-supply well's among them, and restate none of its terms. Oil, gas and minerals use,
  "the use of groundwater for exploring for, producing, handling, or treating oil, gas, sulphur, or other minerals",
  is one of the purposes of use the rules name (Rule 1.1), and it is not an exempt-use purpose: a well producing water
  for it needs a production permit before it operates (4.1(18)). The one exception is a well that met the definition
  of an exempt-use well in the rules adopted December 14, 2015 and was registered before they were superseded. No
  permit is needed to drill a well (4.1(11)), but every well drilled since the rules were first adopted, exempt or
  not, is registered within 90 days of its construction, with its drilling log (3.1(6)). A non-exempt-use well's
  production is measured to within ten percent and reported each January (4.2(2)-(5)), and an exempt-use well reports
  nothing. Produced groundwater leaves the District only under a transfer permit where the rules require one
  (4.1(27)). None is required for less than ten acre-feet a year, for water in a product made in the District, for
  land or a certificated service area that has straddled the boundary since the rules were first adopted, or for water
  used to hydrotest a pipeline at least half in the District that has straddled it as long (7.1(1)). The transfer fee
  is set by the Board's resolution and paid each January (10.3). The only short-term permit is the temporary permit of
  up to four months while a contested permit hearing is completed (12.5(2)).
- **Silent on frac water.** The rules never name hydraulic fracturing: the text has no "frac" and no "fractur". Whether
  a well supplying frac water is the statute's rig-supply well, or a well for oil, gas and minerals use under a
  production permit, is the board's to decide. Its one "Railroad Commission" is a well under a permit issued under
  Chapter 134, Natural Resources Code, for surface coal mining, which reports its withdrawals each month (4.2(14)). Its
  definition of injection use lists eight purposes, from returning cooling water to recharging an aquifer, and names oil
  or gas only to set it aside: fluids injected into a zone that produces neither, against the subsidence an overdraft of
  water brings (definition 4.7).
- **The letter.** Texana is not among the districts sent a permit-register letter, so its frac-water question is a short
  letter of its own, prepared and not sent. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 52
  districts are read, reaching 119 counties (Jackson added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Seventeen still answer frac water in their own words, and thirty-five are
  SILENT. The entry's export field, which said "not read in this pass", now says what Rules 4.1(27), 7.1 and 10.3 hold.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, and each quote against the held text where
  the text is on the machine. It holds the clause through the GCD layer's short name, production water under a permit,
  the pipeline hydrotest among the transfers it excepts, and a point at Edna whose oilfield supply wells line closes on
  it before its source note.

## Victoria County GCD's rules on oilfield water (2026-11-13)

Victoria County GCD (Victoria County) was next by RRC wellbores and active disposal wells among the districts whose
rules had not been read for oilfield water, after Texana GCD. Its rules and Texana's share one text: the twelve passages
this block rests on were compared word for word, and are the same.

- **What was read.** The Victoria County Groundwater Conservation District's Rules of the District, adopted October 18,
  2024, in the copy `fetch_district_rules.py` keeps (sha256 `bb489c64…`). Every page's running footer still reads
  "Proposed Revision - 20240910", which the District's entry already notes. The text was read whole, and every quote was
  found verbatim in it before it was written.
- **What it says, as Texana's does.** The rules take the statute's exemptions by reference, "otherwise exempt under
  Section 36.117, Water Code" (Rule 1.1), the rig-supply well's among them. Oil, gas and minerals use is one of the
  purposes of use the rules name, and not an exempt-use purpose: a well producing water for it needs a production permit
  before it operates (4.1(18)). No permit is needed to drill a well (4.1(11)), but every well is registered within 90
  days of its construction (3.1(6)). A non-exempt-use well's production is measured to within ten percent and reported
  each January (4.2(2)-(5)). A transfer permit is needed where the rules require one (4.1(27)), outside the same five
  cases, the pipeline hydrotest among them (7.1(1)), and its fee is set by the Board's resolution (10.3). The only
  short-term permit is the four-month temporary permit while a contested hearing is completed (12.5(2)). Each of these
  rules has the same number and words in both texts.
- **Where it differs.** The one exception to the production permit, the original exempt-use well, is a well that met the
  definition of an exempt-use well in Victoria County's rules adopted April 26, 2019, and was registered before they
  were superseded, where Texana's are those of December 14, 2015.
- **Silent on frac water.** The rules never name hydraulic fracturing: the text has no "frac" and no "fractur". Its one
  "Railroad Commission" is the monthly report of a well under a Chapter 134 surface coal mining permit (4.2(14)), and
  its definition of injection use names oil or gas only to set it aside (4.7).
- **The letter.** Victoria County is not among the districts sent a permit-register letter, so its frac-water question
  is a short letter of its own, prepared and not sent. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 53
  districts are read, reaching 120 counties (Victoria added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Seventeen still answer frac water in their own words, and thirty-six are
  SILENT. The entry's export field, which said "not read in this pass", now says what Rules 4.1(27), 7.1 and 10.3 hold.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, the 2019 rules its exception names, and
  each quote against the held text where the text is on the machine. It holds the clause through the GCD layer's short
  name, and a point at Victoria whose oilfield supply wells line closes on it before its source note.

## Production water, read again across the blocks (2026-11-13)

Texana GCD's first draft called water used in producing an oil or gas well SILENT, though its rules name "oil, gas, and
minerals use" among the purposes a production permit is granted for and require that permit for every purpose not exempt
(Rule 4.1(18)). It was corrected before it landed. Every block whose production answer was SILENT was then read again
for the same miss, in the held copy each was read from, by its hash.

- **The test the blocks already apply.** Production water is YES where the rules' own words reach it: either an oil and
  gas use, or a mining use defined to take it in, that the rules permit while requiring a permit for every well they do
  not exempt (Texana, Glasscock, Upper Trinity), or a rig-supply exemption the rules end at a point in the oil or gas
  well's life, when the rig stops or the well is completed, with a permit for any use after it (Brazoria, Evergreen). It
  is CONDITIONAL where the rules' own term for what they permit leaves out a well the Railroad Commission regulates as
  an injection water source (Rolling Plains, Middle Pecos). Three things are not enough on their own: a list of
  beneficial uses that repeats the statute's "oil, gas, sulfur, or other minerals", a general sentence that an exempt
  well used otherwise needs a permit, and the statute's own words that a district may cancel the rig-supply exemption
  once the well no longer supplies the rig alone, which the blocks keep in the rig-supply answer's note (Permian Basin
  UWCD, Gateway).
- **Two answers change.** Irion County WCD's rules require a notice of intent before any water well "for any purpose
  including oil and gas production" and a permit for every well the rules or Section 36.117 do not exempt (Rule
  1.101(48), (49) and 3.201(a)). Colorado County GCD's Appendix A defines mining use to take in "oil field
  re-pressuring", and its exemptions free only a Railroad Commission Chapter 134 well from a permit for mining (Rule
  3.3.2(c), 3.3.3(c)), so a new well for re-pressuring needs an operating permit (3.3.1) above its management zone's
  low-capacity floor. Both now read YES. Frac water stays SILENT in both, as their rules never name it. Irion's office
  answered on 11-03 that its industrial-use production permits include off-lease oil and gas use for hydraulic
  fracturing: that stays the office's answer, quoted after the rules, and moves no rule value.
- **Twelve stand.** Their rules mention oil and gas, mining or fracturing without reaching production water. Gateway's
  Rule 14.4(B) points to a rule it does not hold. North Texas exempts only the statute's rig-supply well and names a
  hydrocarbon well converted to a water well. In North Plains "fractures" are rock's, and in Lipan-Kickapoo "frac" is a
  fraction of a well. Coastal Plains' and Coastal Bend's oil and gas words are a beneficial-use list and the generic
  loss of an exemption. Pecan Valley lists mining use undefined. Terrell closes the rig-supply well after the rig
  leaves, or hands it to the landowner under a registration. Sandy Land's words reach frac water, already YES, but not
  production. Jeff Davis's are its management plan's prose on registration. Crockett's leave an injection water source
  well out of "water well", but its permit rules speak of a "well". Neches and Trinity Valleys' are all the conversion
  of an oil and gas well to a water well. The suite holds the twelve SILENT, so a change to one comes with its own
  reading.
- **What moved.** No golden parcel lies in either district, so the golden rows move only in the rules file's hash. No
  count of frac-water answers moves, and the request queue is as it was.

## Northern Trinity GCD's rules on oilfield water (2026-11-13)

Northern Trinity GCD (Tarrant County) was next by RRC wellbores and active disposal wells among the districts whose
rules had not been read for oilfield water, after Victoria County GCD.

- **What was read.** The Northern Trinity Groundwater Conservation District Rules, effective December 17, 2018 and
  last amended November 19, 2025, in the copy `fetch_district_rules.py` keeps (sha256 `f1e76c0c…`). The text was read
  whole, and every quote was found verbatim in it before it was written.
- **What it says.** The rules have a rule of their own for the oilfield, Rule 2.3, "Limited exemption for certain
  hydrocarbon-related water wells". A well the statute exempts from a permit for drilling or exploring for oil or gas
  (Section 36.117(b)(2)) is free of the production limits of Section 5 and the water use fees of Section 6, but is
  registered, its drilling recorded, metered and its production reported, with the new-well registration fee and
  deposit, unless its capacity, 17.36 gallons a minute or less as equipped, qualifies it for Rule 2.1's exemption. A
  registration is approved, with its fee and well report deposit paid, before any new well is drilled (3.3(a)). Every
  well not exempt under Rule 2.1 is metered before it produces (7.1(a)) and reports its production by month and
  purpose each January 31 and July 31 (3.8). Water moved out of the District comes from a registered well under an
  Operating or Grandfathered Use Permit, or an amendment, that authorizes it after notice and hearing, and pays the
  Groundwater Transportation Fee (13.1), with no condition stricter than in-district users bear (13.2(b)). The only
  short-term permit is the Emergency Permit of up to 60 days, issued to prevent loss of life or a severe, imminent
  threat to public health or safety (5.8), beside an exemption of up to 180 days for a well supplying a rig that
  drills a District-permitted water well (2.1(a)(5), (e)).
- **Silent on frac and production water.** The rules never name hydraulic fracturing: the text has no "frac" and no
  "fractur". Every well not exempt under Rule 2.1 is permitted (2.2(a)), but the rules name no oil and gas purpose
  beyond the rig-supply well of Rule 2.3, so water used in producing a well is SILENT under the test the blocks apply
  ("Production water, read again across the blocks", above).
- **The letter.** Northern Trinity is not among the districts sent a permit-register letter, so its frac-water
  question is a short letter of its own, prepared and not sent. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 54
  districts are read, reaching 121 counties (Tarrant added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Seventeen still answer frac water in their own words, and thirty-seven are
  SILENT. The entry's export field, which said "not read in this pass", now says what Rule 13.1 holds.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, and each quote against the held text
  where the text is on the machine. It holds the clause through the GCD layer's short name, and a point at Fort Worth
  whose oilfield supply wells line closes on it before its source note.

## Guadalupe County GCD's rules on oilfield water (2026-11-13)

Guadalupe County GCD was next by RRC wellbores and active disposal wells among the districts whose rules had not been
read for oilfield water, after Northern Trinity GCD.

- **What was read.** The Rules of the Guadalupe County Groundwater Conservation District, adopted June 12, 2025 and
  effective August 1, 2025, in the copy `fetch_district_rules.py` keeps (sha256 `eb2526da…`). The text was read whole,
  and every quote was found verbatim in it before it was written.
- **What it says.** The rig-supply well is exempt on the statute's terms, written out in full, and the District may
  require a permit once the well no longer supplies the rig alone (Rule 5.2(a)(2), (b)(1)). An exempt well is
  registered and cased to the District's rules, and its driller files the log (5.2(d)). A Notice of Intent to Drill
  comes before any new well, exempt or not, and a nonexempt well needs a Drilling Permit before it is drilled (6.2). A
  permitted well is metered, the meter calibrated within five percent (5.1, 5.10), and reports its production each
  month, or each year for agricultural use (5.3(h)). The location of use is a term of the ordinary permit, so moving
  water out of the District needs that permit's amendment (5.7(a)), and exported water pays the export fee of Rule
  10.3, negotiated or up to 20 cents per thousand gallons or a 50 percent surcharge on the production fee. A Temporary
  or Emergency Permit is granted only while an application for a permit is pending, until the Board decides it (5.8),
  beside an exemption of up to 180 days for a rig drilling a District-permitted water well (5.2(a)(4)).
- **The export field, corrected.** The District's entry said "a transportation permit is required to move groundwater
  outside the District". The rules speak of District transportation permitting requirements and fees, in their
  definition of an emergency interconnect (1.1), but set out no transportation permit of their own, and the enabling
  act, Chapter 8833 of the Special District Local Laws Code as held, has no export provision. The entry now says what
  Rule 5.7(a) holds, and keeps Rule 10.3's fee ceiling as it was.
- **Silent on frac and production water.** The rules never name hydraulic fracturing: the text has no "frac" and no
  "fractur". Their oil and gas words are the statute's list of beneficial uses (1.1(h)) and the rig-supply well's
  exemption and its cancellation, which under the test the blocks apply leave production water SILENT ("Production
  water, read again across the blocks", above).
- **The letter.** Guadalupe County's permit-register letter went on 2026-11-04, before its rules were read, and did
  not carry the frac-water question. As for Gateway, the question is a second letter, prepared and NOT SENT, and
  whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 55
  districts are read, still reaching 121 counties: Guadalupe County was already counted under the Edwards Aquifer
  Authority's block, and it now counts two. The county coverage, the request queue, the gap inventory and the
  freshness page are regenerated. Seventeen still answer frac water in their own words, and thirty-eight are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, and each quote against the held text
  where the text is on the machine. It holds the clause through the GCD layer's short name, and a point at Seguin
  whose oilfield supply wells line closes on it before its source note.

## San Patricio County GCD's rules on oilfield water (2026-11-13)

San Patricio County GCD was next by RRC wellbores and active disposal wells among the districts whose rules had not
been read for oilfield water, after Guadalupe County GCD.

- **What was read.** The San Patricio County Groundwater Conservation District's Rules of the District, December 2016
  and amended 2026, in the copy `fetch_district_rules.py` keeps (sha256 `fee3e6d7…`). The cover gives the year of the
  amendment and no day, which the District's entry already notes. The text was read whole, and every quote was found
  verbatim in it before it was written.
- **What it says.** The rules take the statute's exemptions by reference: an exempt well is one equipped to produce
  less than 25,000 gallons a day "and any well exempted under Sec. 36.117, Water Code", the rig-supply well's among
  them, and it is registered but otherwise needs no permit, meter or report (Rule 1). Registration is required for
  every exploratory hole and well, a nonexempt well registering by its application to drill or operate (Rule 3). A new
  exempt well pays a one-time $100 registration fee and delivers its well log and an estimate of its production (Rule
  10), and every well's drilling records are filed within 90 days of its completion (Rule 7). A permitted well pays a
  production fee on its capacity, 50 cents per gallon per minute a year, unless its owner chooses a meter and pays on
  the water used, and the holder of a permit for nonagricultural use who pre-pays meters each well and reports its
  production by February 1 (Rule 10). Moving water out of the District takes a Transportation Permit of its own (Rules
  6(3) and 21). It is heard within 90 days of a complete application and approved on five findings, the first a
  legitimate need shown by the project's place in the approved regional water plan and the current State Water Plan.
  It is valid three years, or thirty once the conveyance is begun (8(c)). The permittee reports the water transported
  each quarter, its facilities carrying flow monitoring devices, and pays an export fee of 21.21 cents per thousand
  gallons, which may rise three percent each January 1 after notice and a hearing (Rule 10). Rule 21 names no
  exception, though the definition of an exempt well frees one from any other requirement to obtain a permit, and the
  block says so.
- **Silent on frac water, production water and short-term permits.** The rules never name hydraulic fracturing: the
  text has no "frac" and no "fractur", and no "Railroad Commission". Their only oil and gas words are the definition
  of beneficial use, which repeats the statute's "exploring for, producing, handling, or treating oil, gas, sulfur, or
  other minerals" (Rule 1). Every well able to produce more than 25,000 gallons a day needs a permit to drill or
  operate (Rule 5), whatever its use, so under the test the blocks apply production water is SILENT ("Production
  water, read again across the blocks", above), as in Coastal Plains and Coastal Bend. The rules have no temporary or
  emergency permit: a drilling permit is valid 180 days and a production permit up to five years (Rule 8).
- **The export field.** The District's entry said "not read in this pass". It now says what Rules 6(3), 8(c), 10 and
  21 hold, and that Rule 21 names no exception.
- **The letter.** San Patricio County's permit-register letter went on 2026-11-04, before its rules were read, and did
  not carry the frac-water question, and its office answered that letter with records the same day. As for Gateway and
  Guadalupe County, the question is a second letter, a new question rather than the first request again, prepared and
  NOT SENT, and whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 56
  districts are read, reaching 122 counties (San Patricio added). The county coverage, the request queue, the gap
  inventory and the freshness page are regenerated. Seventeen still answer frac water in their own words, and
  thirty-nine are SILENT. The entry's exempt-well figure still says "not read in this pass": the definition gives
  25,000 gallons a day, and setting it moves the district table, so it is left for its own change.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, and each quote against the held text
  where the text is on the machine. It holds the clause through the GCD layer's short name, the Transportation Permit
  with its first finding, and a point at Sinton whose oilfield supply wells line closes on it before its source note.

## Refugio GCD's rules on oilfield water (2026-11-13)

Refugio GCD (Refugio County) was next by RRC wellbores and active disposal wells among the districts whose rules had
not been read for oilfield water, after San Patricio County GCD. Its rules and Texana's share one text, as Victoria
County's do: the two were compared word for word, whole, with the districts' names set aside.

- **What was read.** The Refugio Groundwater Conservation District's Rules of the District, adopted October 21, 2024,
  in the copy `fetch_district_rules.py` keeps (sha256 `8f83e2d4…`). Every page's running footer still reads
  "Management Proposed Revision - 20240916", which the District's entry already notes. The text was read whole, and
  every quote was found verbatim in it before it was written.
- **The comparison.** Of about 41,000 words, the two texts differ in 17 short stretches: the district's name on the
  cover, the history of each district's adoptions and revisions, the enabling act's chapter (8854, where Texana's is
  8857), the county named in the well construction rule (2.4), and five small differences of spacing, punctuation or
  wording, in the notice of intent to drill (2.1), the setback rate (2.2), the end of Rule 4.1 and the production
  permit's performance conditions. None falls in a passage the block rests on, so every answer, rule, quote and note
  is Texana's, and the suite holds them equal.
- **What it says, as Texana's does.** The rules take the statute's exemptions by reference, the rig-supply well's
  among them (Rule 1.1). Oil, gas and minerals use is a purpose of use the rules name, and not an exempt-use purpose,
  so a well producing water for it needs a production permit before it operates (4.1(18)), unless it is an original
  exempt-use well under the rules adopted December 14, 2015, which Refugio's own history lists among its revisions.
  Every well is registered within 90 days of its construction (3.1(6)), a non-exempt-use well's production is measured
  and reported each January (4.2(2)-(5)), a transfer permit is needed outside the same cases, the pipeline hydrotest
  among them (4.1(27), 7.1(1)), and the only short-term permit is the four-month temporary permit while a contested
  hearing is completed (12.5(2)).
- **Silent on frac water.** The rules never name hydraulic fracturing: the text has no "frac" and no "fractur". Its
  one "Railroad Commission" is the monthly report of a well under a Chapter 134 surface coal mining permit (4.2(14)).
- **The letter.** Refugio is not among the districts sent a permit-register letter, so its frac-water question is a
  short letter of its own, prepared and not sent. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 57
  districts are read, reaching 123 counties (Refugio added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Seventeen still answer frac water in their own words, and forty are SILENT.
  The entry's export field, which said "not read in this pass", now says what Rules 4.1(27), 7.1 and 10.3 hold, in
  Texana's words.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, every answer equal to Texana's, the 2015
  rules its exception names, and each quote against the held text where the text is on the machine. It holds the
  clause through the GCD layer's short name, and a point at Refugio whose oilfield supply wells line closes on it
  before its source note.

## Kenedy County GCD's rules on oilfield water (2026-11-13)

Kenedy County GCD (Kenedy County, with parts of Brooks, Hidalgo, Jim Wells, Kleberg, Nueces and Willacy) was next by
RRC wellbores and active disposal wells among the districts whose rules had not been read for oilfield water, after
Refugio GCD. Its rules answer frac water in their own words: they count hydraulic fracturing among a rig's exploration
operations.

- **Which rules are in force.** The passages store holds RULES_011409.pdf, the District's rules effective January 14,
  2009. The District's site also links "Adopted Rule Amendments", which is the whole rulebook as amended effective
  July 25, 2012, 89 pages, and "Revised District Rules", a 13-page scan with no text layer that, read by OCR, is the
  District's bylaws as amended June 18, 2025, about its board and offices, with no groundwater rule in it. The rules
  in force are those of 2012. They were fetched from the District's site after its robots.txt, which allows them, and
  kept by the name `fetch_district_rules.py` gives their address (sha256 `28107c90…`), and read whole. Every quote was
  found verbatim in their text before it was written.
- **The entry, corrected.** The District's entry quoted Rule 11.3.G, 0.6 acre-inch an acre a year for applications
  after July 25, 2012, under the address of the 2009 rules, which have no Rule 11.3.G. It now names the 2012 rules the
  quote is from, and says what the 2009 copy and the bylaws link are. Its exempt-well figure, 25,000 gallons a day,
  was the statute's: the rules exempt by use, a well for domestic or livestock use whatever its capacity, a rig-supply
  or secondary recovery supply well and the rest (Rule 3.1.A), and state no threshold, so the figure is now empty with
  that reason. The export field, which said "not read in this pass", now says the rules have no word on moving water
  out of the District.
- **Frac water inside the rig-supply exemption.** "Exploration operations include Well Completion and workover,
  including hydraulic fracturing operations" (Rule 13.3.A(2), and the definition of a Temporary Rig Supply Well in
  Rule 2), so a well supplying a frac job is a rig-supply well, exempt from an Operating Permit (3.1.A(2), 13.3.A(1)).
  A well is one while its water goes to a rig solely or in part (13.3.A(4)), and one that no longer is comes under all
  the District's rules, which may include an Operating Permit (13.3.C(1)). With Reeves County's Rule 15.A.2.b, it is
  the second set of rules to place fracturing inside the exemption.
- **Production water, on conditions.** A well supplying secondary recovery of oil or gas is exempt as the rig-supply
  well is (3.1.A(3), 13.3.A(3)). An injection water source well that penetrates the base of usable quality water needs
  no District permit, because the Railroad Commission permits it (13.3.B). Every other water well for oil and gas, an
  injection water source well that does not penetrate that base among them, comes under all the District's rules,
  which may include an Operating Permit (13.3.C(2)), and Rule 2 counts oil and gas water outside rig and secondary
  recovery supply as industrial use.
- **Registered, metered and reported.** The operator of an exempt oil and gas water supply well, the Railroad
  Commission permit holder, registers it, with its use on the certificate (3.2, 13.3.A(5), (6)), builds and spaces it
  to the District's rules (13.3.A(8)), files its logs (13.3.A(9)), and meters its water at the operator's expense,
  reporting each January 31 for the year before, even a year with no production, as long as the District's records
  show the well in oilfield supply (5.4). Turning a registered well to oilfield supply, or from it, needs written
  notice to the District 14 days before, not its authorization (3.8.A(1)(d)).
- **Silent on export and short-term permits.** The text has no "transport" and no "export", and no temporary or
  emergency permit: an Operating Permit is perpetual unless a special condition says otherwise (3.8.D).
- **No letter.** Kenedy County's rules answer frac water, so no frac-water question is prepared. Its permit-register
  letter went on 2026-11-04 and is due 2026-11-19.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 58
  districts are read, reaching 130 counties: the District's seven are new to both columns, the districts read and the
  districts that answer frac water, which reaches 42 counties. Eighteen now answer frac water in their own words, and
  forty are SILENT. The county coverage, the gap inventory, the freshness page and the district table are regenerated,
  and the request queue is as it was.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, the entry's corrected address, note and
  empty exempt-well figure, each quote and the entry's Rule 11.3.G against the held 2012 text where it is on the
  machine, the clause through the GCD layer's short name, and a point at Sarita whose oilfield supply wells line
  closes on it before its source note.

## Prairielands GCD's rules on oilfield water (2026-11-13)

Prairielands GCD (Ellis, Hill, Johnson and Somervell counties, in the Barnett Shale) was next by RRC wellbores and
active disposal wells among the districts whose rules had not been read for oilfield water, after Kenedy County GCD.
Its rules answer all seven questions, and none is silent.

- **What was read.** The District Rules for Water Wells in Ellis, Hill, Johnson, and Somervell Counties, as amended
  and effective April 21, 2025, in the copy `fetch_district_rules.py` keeps (sha256 `3d021fa5…`). The District's entry
  cites its rules of January 1, 2023, amended three times since. The text was read whole, and every quote was found
  verbatim in it before it was written.
- **Frac water outside the rig-supply exemption.** The rig-supply well is exempt from the permit alone, on the
  statute's terms (Rule 2.3(a)(1)), and "does not include a well used to supply water for hydraulic fracturing
  purposes" (2.3(b)). A frac-supply well needs an Operating Permit, as every nonexempt well does (Rule 1.1(41)),
  unless an older well is small enough to be exempt by its capacity (2.1(a)(2), (3)). Like Sandy Land's Rule 3.1(b)
  and Upper Trinity's Rule 3.2(b), these rules say in so many words that the exemption does not take in a frac-supply
  well.
- **The rig-supply well, metered and paying.** It is still registered, metered and spaced (2.3(d), 3.2(a)(1), 8.1(a)),
  files a sworn Water Production Report each month by the 15th with its meter log and, where its water is used or sold
  off the well's land, where and to whom (3.15), and pays water use fees on its monthly pumpage (7.1(c)). Put to any
  other use, it needs a permit first (2.3(c)).
- **Production water, in the rules' own words.** Where the mineral estate is severed or leased, "the sum total of
  annual production of groundwater by the landowner and annual production of groundwater by the person authorized to
  explore for, develop, or produce such minerals" may not exceed the land's limit, the two jointly and severally
  liable for any excess (Rule 5.6). With an Operating Permit needed for every nonexempt well, the rules reach the
  operator's production water by name, so the answer is YES. That is a third way the rules' own words can reach
  production water, beside an oil and gas use under a permit and a rig-supply exemption that ends with the rig
  ("Production water, read again across the blocks", above).
- **Export inside the permit.** Water moved out of the District comes from a registered well under its permit where
  one is required, and pays the groundwater transport fee, a 50 percent surcharge on the in-District water use fee
  rate (Rules 6.1(a), 7.2), reported in the monthly report (6.2). There is no transport permit of its own.
- **Short-term permits.** A temporary permit of up to four months while a contested case hearing is completed
  (10.7(m)), and an exemption of up to 180 days, which the District may extend by 180 more, for a well supplying a rig
  that drills a District-permitted water well (2.3(a)(3), (e)).
- **The entry.** Its export field, which said "not read in this pass", now says what Rules 6.1 and 7.2 hold. Its other
  fields still cite the 2023 rules: their figures, 50,000 gallons an acre a year under an Operating Permit and a
  two-acre tract, read the same in the 2025 text, and the rest of the entry is left for its own reading.
- **No letter.** The rules answer frac water, so no frac-water question is prepared. The District's permit-register
  letter went on 2026-11-04 and is due 2026-11-19.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 59
  districts are read, reaching 134 counties: the District's four are new to both columns, and the frac-water column
  reaches 46. Nineteen now answer frac water in their own words, and forty are SILENT. The county coverage, the gap
  inventory and the freshness page are regenerated, and the request queue is as it was.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, each of its seven quotes against the
  held text where the text is on the machine, the clause through the GCD layer's short name with no question silent,
  and a point at Cleburne whose oilfield supply wells line closes on it before its source note.

## Garza County UWCD's rules on oilfield water (2026-11-13)

Garza County UWCD (Garza County) was next by RRC wellbores and active disposal wells among the districts whose rules
had not been read for oilfield water, after Prairielands GCD. Its rules are a scan with no text layer, which the
passages store passed over.

- **What was read.** The Rules of the Garza County Underground Water Conservation District, adopted October 6, 1998,
  with Rules 4 and 6 amended January 25, 2001, in the eighteen-page scan the county's site links (sha256 `1c0a4a23…`).
  The county's site publishes no robots.txt (it answered 404), and the scan was fetched once. Every page was rendered
  at 300 dpi and read by tesseract, all eighteen this time where the District's entry, read on 2026-09-17, had
  fourteen. The scan and its OCR text are kept by the name `fetch_district_rules.py` gives its address, and the one
  quote was found verbatim in that text.
- **What it says.** A drilling permit comes before any well that could produce more than 25,000 gallons a day "unless
  the drilling and operation of the well is exempt by law or by these rules" (Rule 3(a)): the rules take the statute's
  exemptions by reference, the rig-supply well's among them, and restate none of its terms. Their only oil and gas
  words are the statute's list of beneficial uses (Rule 1). A permitted well files its enrollment and log to have its
  deposit back (Rule 4), and the District may read any meter a well has (Rule 12), but no rule asks an exempt well to
  register, a well to be metered or its production to be reported.
- **Silent on six questions.** Frac water, production water, the registration of an exempt or oilfield well, metering
  or reporting, export and short-term permits: the OCR text of all eighteen pages has no "frac", no "fractur", no
  "transport" and no "export", and the only term the rules set is a drilling permit's four months, which the Board may
  extend (Rule 10). SILENT is not NO.
- **The letter.** Garza County's permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question. As for Gateway, Guadalupe County and San Patricio County, the
  question is a second letter, prepared and NOT SENT, and whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 60
  districts are read, reaching 135 counties (Garza added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and forty-one are SILENT. The
  entry's export field, which said "not read in this pass", now says the rules are silent on it.
- **Checked.** The ETL suite holds the block's answers, rule, hash and date, its quote against the held OCR text where
  it is on the machine, the clause through the GCD layer's own name for the District, and a point at Post whose
  oilfield supply wells line closes on it before its source note.

## Hemphill County UWCD's rules on oilfield water (2026-11-14)

Hemphill County UWCD (Hemphill County) was next by RRC wellbores among the districts whose current rules are held and
had not been read for oilfield water, after Duval County, whose rules as adopted are asked for, and Brush Country,
whose rules are not held.

- **What was read.** The Hemphill County Underground Water Conservation District Rules, including rules and amendments
  adopted through December 9, 2025, in the copy `fetch_district_rules.py` keeps (sha256 `e2e7ca83…`). The text was
  read whole, and every quote was found verbatim in it before it was written.
- **What it says.** The rules define a rig supply well on the statute's terms: a water well whose production supplies
  only a rig actively engaged in drilling or exploration operations for an oil and gas well the Railroad Commission
  permits, the RRC permit holder responsible for drilling and operating it, on the same lease or field (§ 2.003(54)).
  It needs neither a production permit nor a drilling permit (5.203(a)(3), 6.103(3)), but it is registered, the
  registrant showing the permit holder's responsibility and the lease or field (5.205, 5.307(12)), with a $15 fee and
  a $100 well log deposit for a new well (4.005), and an existing unregistered well put to rig supply is registered
  too (5.305(d)(2)). It is spaced (5.403), held to the water a rig actively drilling uses without waste or to the
  allowance of a strategic conservation depletion area order, which the rules apply to rig supply wells by name
  (5.207(b), 5.109(a)(3)), and it loses the exemption once it no longer qualifies, its owner telling the District
  within 30 days (5.209). Meters go on a new well able to produce more than 200 gpm, on new small wells that commingle
  200 gpm or more, on a production well the Board places in such an area, and on any export (5.503), their readings
  reported each January 15 (5.709), and the exempt rig supply well is not among them. Groundwater leaving the District
  needs a Groundwater Exportation Permit (5.607), except an arrangement in effect before March 2, 1997 that seeks no
  increase, emergency water trucked out per incident, and occasional truckloads for county or state construction or
  paving projects (5.603(b)); the export is metered, reported each quarter and pays an export fee per thousand
  gallons, negotiated each year or set by Board order within a cap of 20 cents that rises three percent a year, 21.22
  cents in 2026 (4.011, 5.719). The only short-term provision is an exemption of up to 180 days, which the District
  may extend until the well is complete, for a well supplying a rig that drills a groundwater production well the
  District permits (5.203(a)(6), 6.103(6)). The District asserts no jurisdiction over the Railroad Commission's
  permitted wells themselves (3.005).
- **Silent on frac and production water.** The rules never name hydraulic fracturing: the text has no "frac". Every
  well the rules do not exempt needs a production permit (5.103, 5.113), but the uses a production permit may be
  issued for are domestic, livestock, agricultural, municipal, industrial, commercial and recreational (5.105), with
  no oil and gas or mining use, and the definition of beneficial use repeats the statute's list (2.003(8)), so water
  used in producing a well is SILENT under the test the blocks apply ("Production water, read again across the
  blocks", above).
- **The entry, corrected and completed.** Its basis spelled out SCDA as a "Sub-Critical Decline Area", a term the
  rules do not use: they define a strategic conservation depletion area (2.003(56)), and the basis now says so. Its
  export field, which said "not read in this pass", now carries the export rules above.
- **The letter.** Hemphill County's permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question, and its office answered on 2026-11-12 with its register and
  production. As for Gateway, Guadalupe County, San Patricio County and Garza County, the question is a second letter,
  prepared and NOT SENT, and whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 61
  districts are read, reaching 136 counties (Hemphill added). The county coverage, the request queue, the gap
  inventory and the freshness page are regenerated. Nineteen answer frac water in their own words, and forty-two are
  SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held text
  where it is on the machine, the entry's export field and basis, the clause through the GCD layer's own name for the
  District, and a point at Canadian whose oilfield supply wells line closes on it before its source note.

## Medina County GCD's rules on oilfield water (2026-11-14)

Medina County GCD (Medina County, whose boundary it shares; TCEQ's district layer also takes in 12.8 square kilometres
of Frio County at its edge) was next by RRC wellbores among the districts whose current rules are held, after Hemphill
County UWCD.

- **What was read.** The Medina County Groundwater Conservation District Rules, including rules and amendments adopted
  through July 16, 2025, in the copy `fetch_district_rules.py` keeps from the District's documents page (sha256
  `ebba1883…`). The text was read whole, and every quote was found verbatim in it before it was written.
- **What it says.** The rig-supply well is exempt on the statute's terms: a well supplying only a drilling rig
  actively engaged in drilling or exploration for an oil or gas well the Railroad Commission permits, the permit
  holder responsible for the water well, on the rig's lease or within its field (§ 5.55(a)(2)). Every exempt well is
  registered (5.55(e)), cased to the District's rules (5.55(f)) and spaced (5.55(g)), its driller files its log within
  60 days (5.55(h)), and the District may require a permit once the well no longer supplies the rig alone (5.55(c)(2))
  or is used in a manner that is not exempt (5.55(j)). A well a Railroad Commission permit under Chapter 134 of the
  Natural Resources Code authorizes is exempt for its mining withdrawals, its holder reporting them each month
  (5.55(a)(3), (d)). Every non-exempt well is metered before it withdraws, read at least monthly and reported each
  year before March 1 (13.1(a), 13.7(a)). Groundwater from any source but the Edwards Aquifer leaves the District only
  under a groundwater exportation permit (5.35), except an arrangement in effect before March 2, 1997 that has not
  grown, groundwater in a finished product made in Medina County, and water used on a contiguous tract that straddles
  the boundary (5.33(b)), and it pays an export fee within a cap of 21.22 cents a thousand gallons in 2026 (8.5).
  Water from an exempt well taken out of the District owes the production and transfer fees (5.55(i)). The only
  short-term provision is an exemption of up to 180 days, which the District may extend until the well is complete,
  for a well supplying a rig that drills a groundwater production well the District permits (5.55(a)(4)).
- **Silent on frac and production water.** The rules never name hydraulic fracturing: the text has no "frac". Every
  well the rules do not exempt needs an operating permit for the applied-for purpose of use (5.13, 5.15), but the
  rules define no oil and gas or mining use, and their list of beneficial uses repeats the statute's (1.1(7)), so
  water used in producing a well is SILENT under the test the blocks apply ("Production water, read again across the
  blocks", above).
- **The entry, completed and its source set right.** Its export field, which said "not read in this pass", now carries
  the export rules above. Its source address named a domain, medinagcd.org, that is neither TWDB's address for the
  District (medinagwcd.org) nor the site its rules are posted on (mcgcd.org), and it now names the document the rules
  were read from. The district table's row follows it.
- **The letter.** Medina County's permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question, so the question is a second letter, prepared and NOT SENT. Whether
  it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 62
  districts are read, still reaching 136 counties: Medina County was already reached under the Edwards Aquifer
  Authority's block and Frio County, by the layer's edge, under two districts' blocks, and each now counts one
  district more. The county coverage, the request queue, the gap inventory, the freshness page and the district table
  are regenerated. Nineteen answer frac water in their own words, and forty-three are SILENT.
- **Checked.** The ETL suite holds the block's answers, rule, hash and date, its five quotes against the held text
  where it is on the machine, the entry's export field and source, the clause through the GCD layer's own name for the
  District, and a point at Devine whose oilfield supply wells line closes on it before its source note.

## Wes-Tex GCD's rules on oilfield water (2026-11-14)

Wes-Tex GCD (Nolan County) was next by RRC wellbores among the districts whose current rules are held, after Medina
County GCD.

- **What was read.** The Rules of the Wes-Tex Groundwater Conservation District, revised May 21, 2013 and August 27,
  2019, in the copy `fetch_district_rules.py` keeps (sha256 `882f8e09…`). The text was read whole, and every quote was
  found verbatim in it before it was written.
- **What it says.** Two wells are exempt from a drilling permit: the rig-supply well, on the statute's terms, and a
  well a Railroad Commission permit under Chapter 134 of the Natural Resources Code authorizes, for its mining
  withdrawals (§3.5(a)). Both are registered and cased to the District's rules (3.5(c)), their drilling logs filed
  (3.5(d)), the Board may ask an exempt well's annual production and require a meter (3.5(f)), and a well used for a
  purpose or in a manner not exempt loses the exemption and must be permitted, a major violation (3.5(b)). Every well
  but a leachate, extraction, injection or dewatering well is registered (3.1). Every well §3.5 does not exempt needs
  a permit before it is drilled, equipped, completed, altered, operated or produced (3.4(a)). The rules set no meter
  for every well: wells permitted in aggregate are each measured or metered (3.20(b)), a Chapter 134 permit holder
  reports its withdrawals each year (3.40(a)(1)), and an exporter reports the water exported each year (3.40(a)(2)).
  Export is asked for inside the permit application, with the receiving area, the uses there, the effect on the
  aquifer and any plan to mitigate it (3.11(b)(2)), and pays an export fee the Board sets by resolution (3.41(b)).
  Incidental use of 50,000 gallons a year or less, an agricultural operation on the boundary and a retail system
  straddling it are not export (3.11(e)), and water exported from an exempt well needs notice to the District and pays
  production and export fees (3.5(e)). The General Manager may issue a temporary emergency permit, lasting until the
  Board decides the well's permit application, where no other supply is at hand and the need threatens human life or
  health or severe property damage or economic loss (3.21).
- **Production water needs a permit.** The rules' list of beneficial uses is their own, not the statute's: it names
  "oil and gas operations" and "injection operations" (2.2(11)), where the statute speaks of exploring for, producing,
  handling or treating oil, gas, sulfur or other minerals. A permit is required for every well §3.5 does not exempt,
  and §3.5 exempts only the rig-supply well and a Chapter 134 well, so a well supplying water to oil and gas
  operations other than a drilling rig needs a permit: YES under the test the blocks apply ("Production water, read
  again across the blocks", above), as for Glasscock, whose application lists oil and gas among its uses. The rules
  also leave water produced with oil and gas production out of what they call groundwater (2.2(31)).
- **Silent on frac water.** The rules never name hydraulic fracturing: the text has no "frac". Whether a frac-supply
  well fits the rig-supply exemption is for the Board to decide.
- **The letter.** Wes-Tex's permit-register letter went on 2026-11-04, before its rules were read for oilfield water,
  and did not carry the frac-water question, so the question is a second letter, prepared and NOT SENT. Whether it
  goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 63
  districts are read, reaching 137 counties (Nolan added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and forty-four are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where it is on the machine, the clause through the GCD layer's own name for the District, and a point at Sweetwater
  whose oilfield supply wells line closes on it before its source note.

## Sterling County UWCD's rules on oilfield water (2026-11-14)

Sterling County UWCD (Sterling County, with 33.4 square kilometres of Tom Green County at its edge in TCEQ's district
layer) was next by RRC wellbores among the districts whose current rules are held, after Wes-Tex GCD: Clear Fork GCD's
rules, between them, are bound into its 2022 management plan at TWDB and are not held.

- **What was read.** The Rules of the Sterling County Underground Water Conservation District, adopted March 9, 2026,
  in the copy `fetch_district_rules.py` keeps (sha256 `1c38cf3d…`). The text was read whole, and every quote was found
  verbatim in it before it was written.
- **What it says.** The rules exempt by reference every well the statute bars a district from requiring a permit for,
  the rig-supply well among them, without restating the statute's terms, and add a domestic or livestock well on ten
  acres or less unable to produce 25,000 gallons a day (Rule 3.202(a)). Every well, exempt or not, is registered
  (3.101), and a Notice of Intent to Drill naming the proposed use is filed at least five business days before any new
  well is drilled (3.102), on which the District makes a preliminary determination of exempt status (3.103). Unless
  the statute provides otherwise, an exempt well meets the District's registration, preregistration, spacing, well
  log, reporting and construction requirements (3.202(b)). A permit is required before drilling, equipping,
  completing, operating, producing or exporting groundwater from any non-exempt well (3.201(a)). Permits run five
  years, and a permittee reports its production by use each January 15, with the amount exported where it produces for
  use outside the District (3.207(b)-(d)). The export fee is negotiated with the transporter or set within the
  statute's cap, which rises each year from January 1, 2024 once the Board approves the rise after a hearing, and the
  fee adopted with the rules is 20.6 cents per thousand gallons (6.103). A landowner whose contiguous property
  straddles the boundary is not counted as exporting while the use stays on it (1.101(67)).
- **Silent on frac water, production water and short-term permits.** The text has no "frac" and no "meter". Every well
  the rules do not exempt needs a permit, but the rules define no oil and gas or mining use, and their list of
  beneficial uses repeats the statute's (1.101(10)), so water used in producing a well is SILENT under the test the
  blocks apply ("Production water, read again across the blocks", above). The rules provide no temporary or emergency
  permit.
- **The entry, completed and its source set right.** Its export field, which said the permit and fee terms were not
  read, now carries them. Its source address named sterlingcountyuwcd.org, a homepage on another domain than the
  District's site (sterlinguwcd.org), and it now names the document the rules were read from. The district table's row
  follows it.
- **The letter.** Sterling County is not among the districts sent a permit-register letter, so its frac-water question
  is a short letter of its own, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 64
  districts are read, reaching 138 counties (Sterling added, and Tom Green, at the layer's edge and already reached,
  one district more). The county coverage, the request queue, the gap inventory, the freshness page and the district
  table are regenerated. Nineteen answer frac water in their own words, and forty-five are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its four quotes against the held text
  where it is on the machine, the entry's export field and source, the clause through the GCD layer's own name for the
  District, and a point at Sterling City whose oilfield supply wells line closes on it before its source note.

## Clear Fork GCD's rules on oilfield water (2026-11-14)

Clear Fork GCD (Fisher County) ranks between Wes-Tex GCD and Sterling County UWCD by RRC wellbores, but its rules were
not held: they are bound into the District's 2022 management plan, a scan at TWDB. The plan was fetched again and read
by local OCR, so the District was read after Sterling County.

- **What was read.** The Rules of Clear Fork Groundwater Conservation District, adopted November 30, 2017, bound as an
  attachment to the management plan TWDB approved on February 25, 2022 (sha256 `3fecb4da…`, the copy the plans store
  recorded on 2026-09-17). TWDB's robots.txt disallows only its calendar, and the plan was fetched once. All 149 pages
  were rendered at 300 dpi and read by tesseract, the rulebook running from page 76, and the scan and its OCR text are
  kept by the name `fetch_district_rules.py` gives the plan's address. Every quote was found verbatim in that text.
- **What it says.** The rig-supply well is exempt on the statute's terms (Rule 4.1.B). Its exemption is stated in an
  Application to Drill and approved by the District before drilling (3.2), it is registered and built to the
  District's construction rules (4.1.E), its drilling log is filed within 60 days (4.1.F), and it alone among exempt
  wells is free of the spacing rules (4.1.D). Every well needs an Application to Drill or a registration (3.1), and a
  non-exempt well receives a Well Permit once its logs are filed (3.2.E). Water leaving the District needs an Export
  Production Permit (9.1), the District may ask anything Water Code § 36.122 authorizes (9.2), and the export pays an
  annual fee at the District's tax rate per hundred dollars of valuation for each thousand gallons, figured from the
  meters on each well (9.3). Water from an exempt well taken out of the District owes production and export fees under
  a Rule 9.8 the rules do not print (4.1.H). The rules set no meter or production report for any other well and
  provide no temporary or emergency permit.
- **Production water turns on a condition.** The rules' definition of a Well leaves out "any injection Water source
  Well regulated by the Railroad Commission of Texas" (13.31), as Rolling Plains' does, so such a well needs no
  Application to Drill or permit, and other water for producing a well comes from Wells the rules treat like any
  other: CONDITIONAL under the test the blocks apply ("Production water, read again across the blocks", above).
- **Silent on frac water.** The OCR text of all 149 pages has no "frac". Whether a frac-supply well fits the
  rig-supply exemption is for the Board to decide.
- **The letter.** Clear Fork's permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question, so the question is a second letter, prepared and NOT SENT. Whether
  it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 65
  districts are read, reaching 139 counties (Fisher added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and forty-six are SILENT. The
  entry's own list of counties names Fisher, Jones, Kent, Nolan and Scurry, where TCEQ's district layer places the
  District in Fisher alone, and the coverage, which reads the layer, counts Fisher alone.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held OCR
  text where it is on the machine, the clause through the GCD layer's own name for the District, and a point at Roby
  whose oilfield supply wells line closes on it before its source note.

## Plateau UWC&SD's rules on oilfield water (2026-11-14)

Plateau Underground Water Conservation and Supply District (Schleicher County) was next by RRC wellbores among the
districts whose rules are held, after Sterling County UWCD and Clear Fork GCD.

- **What was read.** The Rules of the Plateau Underground Water Conservation & Supply District, adopted January 25,
  1993 and last amended June 23, 2016, in the scan the District's site links (sha256 `388fb590…`). The scan's own text
  layer is clean in Rule 4 and garbles parts of Rules 3, 5 and 6, so the whole was read again from a local OCR at 300
  dpi, kept only as a reading aid. Every quote was taken from the scan's own text layer, where it was found verbatim,
  and the rest is in our words.
- **What it says.** "No permit shall be required for the drilling of temporary wells exempt by Subsection 117 of
  Chapter 36, Texas Water Code (being generally wells used for the production of oil, gas or other minerals and water
  wells used in conjunction therewith)" (Rule 4.B). The rules take the statute's exemption by reference and describe
  it in broader words than the statute's own, which exempt a water well only while it supplies a rig drilling or
  exploring for an oil or gas well. No well is drilled without a Notice of Intent to Drill the District approves,
  deciding within three business days whether it is exempt (3A), and every exempt well is registered (3). Among exempt
  wells, "any well related to hydrocarbon activity" reports its production, as does any other exempt well above 25,000
  gallons a day, and an exempt well pumping more than an annualized average of 9,125,000 gallons a year loses its
  exempt status (3). Every other well needs a permit for any use but domestic or livestock (4.A), its holder reporting
  each well's pumping by March 1 (6), and the District may require it to be metered (7.D). Water produced in the
  District and used outside it needs a transport permit, applied for with a $500 fee and decided after a hearing
  within 30 days on findings that the District's water will not be substantially affected and that no other source or
  liquid could serve. A well in operation before the rule took effect needs none while it transports no more than its
  greatest annual amount of the three years before, and the permittee reports the water transported each quarter (27).
- **Silent on frac water, production water and short-term permits.** The text has no "frac". Rule 4.B's description of
  the statute's exemption is not a rule of its own: the exemption it grants is the statute's, so water used in
  producing a well is SILENT under the test the blocks apply ("Production water, read again across the blocks",
  above). The rules provide no temporary or emergency permit.
- **The letter.** Plateau's permit-register letter went on 2026-11-04, before its rules were read for oilfield water,
  and did not carry the frac-water question, so the question is a second letter, prepared and NOT SENT. Whether it
  goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 66
  districts are read, reaching 140 counties (Schleicher added). The county coverage, the request queue, the gap
  inventory and the freshness page are regenerated. Nineteen answer frac water in their own words, and forty-seven are
  SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its four quotes against the scan's own
  text layer where it is on the machine, the clause through the GCD layer's own name for the District, and a point at
  Eldorado whose oilfield supply wells line closes on it before its source note.

## Coke County UWCD's rules on oilfield water (2026-11-14)

Coke County UWCD (Coke County) was next by RRC wellbores after Plateau UWC&SD. The District has no website in TWDB's
directory, and its rules are bound into its management plan, a scan at TWDB with no text layer.

- **What was read.** The Rules of the Coke County Underground Water Conservation District, published March 27, 1989,
  with the amendments effective June 6, 1994 and May 12, 2003, bound as Appendix D into the District's management plan
  at TWDB (sha256 `ca23a9de…`, the copy the plans store recorded). TWDB's robots.txt disallows only its calendar, and
  the plan was fetched once. All 133 pages were rendered at 300 dpi and read by tesseract, the rulebook running from
  page 96, and the scan and its OCR text are kept by the name `fetch_district_rules.py` gives the plan's address. The
  scan's type is worn, so the OCR misreads some words the page prints plainly. The block's two quotes and the
  amendment page's words were taken where the OCR text matches the page image and were found verbatim in that text,
  and the longer quotes below are the page's own words, read from its image.
- **What it says.** "No permit shall be required for the drilling of temporary wells exempt by Subsection 118 of
  Chapter 52, Texas Water Code (being generally wells used for the production of oil, gas, or other minerals and water
  wells used in conjunction therewith)" (Rule 3(b)). The rule takes the exemption of the Water Code's former Chapter
  52 by reference, in broader words than today's rig-supply exemption, and frees such a well of the drilling permit
  Rule 3(a) asks of a well able to produce more than 25,000 gallons a day. A well under that rate is an exempt well,
  "exempt from any and all rules and regulations created hereunder" (1(o)), but since May 12, 2003 it is preregistered
  with the District before it is drilled, its Well Registration form following within 30 days of completion (3(c)).
  Any other well is registered, with its driller's log, before it produces beyond its drilling and testing (6(b)). The
  rules set no meter or production report and provide no temporary or emergency permit.
- **Export: none in force.** Rule 21 required a permit to transport water produced in the District for use outside it.
  The amendment page of June 6, 1994, bound into the appendix three times, reads "RULE XXI --TRANSPORTATION OF WATER
  FROM THE DISTRICT - OMIT", with Rule XXIV, Disposal of Hazardous Wastes, omitted beside it. Its effective date is
  handwritten, and the OCR text does not carry it, so it was read from the page images at 300 dpi, the same in all
  three copies. As amended the rules set no export permit, so export is SILENT. The entry's export field, which
  described Rule 21 as in force under the number 22, and its note that the amendment date was illegible were read
  again with it.
- **Silent on frac water and production water.** The OCR text of the rules' 38 pages has no "frac", though the plan
  they are bound into says that "Groundwater of varying quality is used in drilling and fracturing of oil and gas
  wells in the District". Rule 3(b)'s description of the exemption is not a rule of its own: the exemption it grants
  is the statute's, so water used in producing a well is SILENT under the test the blocks apply ("Production water,
  read again across the blocks", above).
- **The letter.** Coke County's permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question, so the question is a second letter, prepared and NOT SENT. Whether
  it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 67
  districts are read, reaching 141 counties (Coke added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and forty-eight are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its two quotes and the amendment page's
  words against the held OCR text where it is on the machine, the entry's export field, the clause through the GCD
  layer's own name for the District, and a point at Robert Lee whose oilfield supply wells line closes on it before
  its source note.

## Middle Trinity GCD's rules on oilfield water (2026-11-14)

Middle Trinity GCD (Bosque, Comanche, Coryell and Erath counties) was next by RRC wellbores after Coke County UWCD.

- **What was read.** The Middle Trinity Groundwater Conservation District Rules, amended November 13, 2025 (54 pages),
  in the copy the District's site links, held by the rules fetcher under the District's full name (sha256
  `2484ea5e…`). Its text layer is clean, and every quote was found verbatim in it.
- **What it says.** The rig-supply well is exempt from the District's permits on the statute's terms and two of the
  District's own: the holder of the Railroad Commission permit must drill and operate the water well, and the well
  must lie on the same lease or field as the rig (Rule 5.4(a)(3)). Like any exempt well it is registered, cased and
  spaced (5.4(e)) and its drilling log is filed (5.4(f)), it reports its production by the 5th of each month (5.3),
  and it needs a permit under all the District's rules once its water goes to anything else (5.4(c)(1)). Every well,
  exempt or not, is registered before it is drilled, operated or altered, and the District's staff decide from the
  registration whether it is exempt (5.1, 5.2). Water used outside the District needs no permit beyond the well's
  Grandfather or Operating Permit (12.1), amended for any change in where or how the water is used (12.2). The Board
  may set an export fee or surcharge after a public hearing, of up to 20 cents per thousand gallons with the ceiling
  rising three percent a year from January 1, 2024, and the water exported is metered and reported each January 15
  (12.1). A rig drilling a groundwater well the District permits may draw on an exempt well for up to 180 days, which
  the District may extend until the well is complete (5.4(a)(5), (h)).
- **Silent on frac water and production water.** The text has no "frac". The rules' definition of beneficial use names
  "exploring for, producing, handling, or treating oil, gas, sulphur, or other minerals" in the statute's own words,
  so water used in producing a well is SILENT under the test the blocks apply ("Production water, read again across
  the blocks", above).
- **The letter.** Middle Trinity's permit-register letter has not been sent, so the frac-water question joins it as
  item 3, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 68
  districts are read, reaching 145 counties (Bosque, Comanche, Coryell and Erath added). The county coverage, the
  request queue with the District's permit-register letter, the gap inventory and the freshness page are regenerated.
  Nineteen answer frac water in their own words, and forty-nine are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its four quotes against the held text
  where it is on the machine, the clause through the GCD layer's own name for the District, and a point at
  Stephenville whose oilfield supply wells line closes on it before its source note.

## Real-Edwards C and R District's rules on oilfield water (2026-11-14)

Real-Edwards Conservation and Reclamation District (Edwards and Real counties) was next by RRC wellbores after Red
River GCD, whose rules are a scan not held as text. TCEQ's district layer also takes in 5.4 square kilometres of
Kinney County at its edge.

- **What was read.** The Real-Edwards Conservation and Reclamation District Rules, adopted December 12, 2001 and
  revised through October 18, 2023, in the copy the District's site links (sha256 `5d444544…`, 642,917 bytes, the size
  the entry recorded when its limits were read on 2026-09-17). The rules were not held, so the copy was fetched once
  on 2026-11-14 after the site's robots.txt allowed it, and is kept by the name `fetch_district_rules.py` gives its
  address. Its text layer is clean, and every quote was found verbatim in it.
- **What it says.** No Operating Permit is needed for a well supplying a rig drilling or exploring for an oil or gas
  well the Railroad Commission permits, where the permit holder drills and operates the water well on the same lease
  or field as the rig (Rule 7.3(a)(2)). The well is registered like any other and built to Rule 13.4 (6.1, 7.3(e)),
  reports each year by January 31 its monthly withdrawals and the water its exempt use needed (7.3(b), 7.2.1(j)), and
  needs an Operating Permit once it no longer meets the exemption (7.3(d)). Every well is registered, the District's
  staff deciding from the registration whether it is exempt (6.1). Export needs the Board's authorization, written
  into the Operating Permit that authorizes the production (7.4) and decided on the water available, the effect on the
  aquifer and its users, and the regional and District plans (7.4.1). The export fee is negotiated with the exporter
  or capped at the District's tax rate per hundred dollars of valuation for each thousand gallons, or 2.5 cents where
  that rate is lower, the cap rising each year from January 1, 2024 (7.4.2). The General Manager may grant a Temporary
  Permit of 120 days, where no suitable alternative supply is immediately available, or an Emergency Permit lasting
  until the Board decides an Operating Permit application (7.8), and a rig drilling a District-permitted groundwater
  well may draw on an exempt well for up to 180 days (7.3(a)(4)).
- **Silent on frac water and production water.** The text has no "frac". The rules' definition of beneficial use names
  "exploring for, producing, handling, or treating oil, gas, sulfur, or other minerals" in the statute's words, so
  water used in producing a well is SILENT under the test the blocks apply ("Production water, read again across the
  blocks", above).
- **The letter.** Real-Edwards' permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question, so the question is a second letter, prepared and NOT SENT. Whether
  it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 69
  districts are read, reaching 148 counties (Edwards, Kinney and Real added). The county coverage, the request queue,
  the gap inventory and the freshness page are regenerated. Nineteen answer frac water in their own words, and fifty
  are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its four quotes against the held text
  where it is on the machine, the clause through the GCD layer's own name for the District, and a point at Rocksprings
  whose oilfield supply wells line closes on it before its source note.

## Red River GCD's rules on oilfield water (2026-11-14)

Red River GCD (Fannin and Grayson counties) ranks ahead of Real-Edwards by RRC wellbores, 2,174 of them and 131
disposal wells, but its rules are a scan with no text layer that was not held, so it was read after Real-Edwards.

- **What was read.** The Rules for Water Wells in Fannin and Grayson Counties, Texas, as amended on October 20, 2022,
  the scan the District's site links (sha256 `af708960…`, 28,149,215 bytes, the size the rules locator recorded). The
  host's robots.txt sets rules for Google's crawlers alone, and the scan was fetched once on 2026-11-14. All 65 pages
  were rendered at 300 dpi and read by tesseract, and the scan and its OCR text are kept by the name
  `fetch_district_rules.py` gives its address. Its type is clean, every quote was found verbatim in the OCR text, and
  the quoted passages were checked against the page images. The entry called the scan 66 pages, and now says 65.
- **What it says.** Wells for "certain limited oil and gas operations" are exempt from the District's permits "only
  under Section 36.117(b) of the Texas Water Code" (Rule 3.7(a)(4)), and such a well "shall meter, report and pay
  production fees based on groundwater produced from the well" (3.7(b)). Every water well is registered, a new exempt
  well with a Notice to Proceed before it is drilled (3.1(a)), and a non-exempt well reports each quarter with its
  meter log (9.1). Water used outside the District needs no permit of its own: the Production Permit's application
  describes the water available, the effect on the aquifer and its users, and the regional and District plans
  (3.10(a)(16)), the water transported is reported each quarter (8.2), and the District may impose a Groundwater
  Transport Fee under Water Code § 36.122(e), but not on a water supplier's own certificated area or where the well
  and the place of use are contiguous land of one owner (9.3). The only short-term permit is an Emergency Permit of no
  more than 60 days, to prevent the loss of life or severe, imminent threats to public health or safety (3.17).
- **Silent on frac water and production water.** The OCR text has no "frac". The rules' definition of beneficial use
  names "exploring for, producing, handling, or treating oil, gas, sulfur, lignite, or other minerals", the statute's
  words with lignite added, so water used in producing a well is SILENT under the test the blocks apply ("Production
  water, read again across the blocks", above).
- **The letter.** Red River's permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question. Its office answered the same day by asking for its own open
  records request form, which is Ethan's to fill in. The frac-water question is a second letter, prepared and NOT
  SENT, and whether it goes, on that form or beside it, is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 70
  districts are read, reaching 150 counties (Fannin and Grayson added). The county coverage, the request queue, the
  gap inventory and the freshness page are regenerated. Nineteen answer frac water in their own words, and fifty-one
  are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its four quotes against the held OCR
  text where it is on the machine, the entry's page count, the clause through the GCD layer's own name for the
  District, and a point at Sherman whose oilfield supply wells line closes on it before its source note.

## Corpus Christi ASRCD's rules on oilfield water (2026-11-14)

The Corpus Christi Aquifer Storage and Recovery Conservation District (Aransas, Kleberg, Nueces and San Patricio
counties in TCEQ's layer) was next by RRC wellbores after Red River and Real-Edwards. Kleberg and Nueces were reached
already under Kenedy County GCD's block, and San Patricio under San Patricio County GCD's.

- **What was read.** The District's Rules and Regulations, adopted April 18, 2013 and revised December 1, 2016, bound
  as Appendix C into its 2019 management plan at TWDB (sha256 `7ae0ba7e…`, the copy the plans store recorded). TWDB's
  robots.txt disallows only its calendar, and the plan was fetched once on 2026-11-14. Its text layer is clean, the
  plan is kept by the name `fetch_district_rules.py` gives its address, and every quote was found verbatim in the
  rules' own pages.
- **What it says.** Rule 8.7, "Registration or Operating Permit Not Required", excludes from the rules a well drilled
  under a Railroad Commission permit, for oil, gas or other minerals or for injection, but for its additional
  production, the water beyond what the Railroad Commission permits. "The District may not require a drilling permit
  for a well to supply water for drilling any wells permitted by the Railroad Commission of Texas, except as allowed
  by the Texas Water Code." "Water wells drilled to supply water for hydrocarbon production activities, including
  lignite, must meet the spacing requirements of the District", and water a Railroad Commission well produces beyond
  its permitted activity comes under the rules and fees. Every other new water well needs a drilling registration or a
  drilling permit before it is drilled (8.1(a)), and a well neither exempt nor excluded needs an operating permit
  (8.5(b)), its water metered or measured within 10 percent and reported monthly (8.4). An exempt or excluded well
  that exports its water reports it each month and pays the pumping fee and surcharge (7.2(b)). Water leaves the
  District only under a transfer permit, by any means, a watercourse included (9.1), with three exceptions (9.2), for
  at least three years, or thirty where its conveyance was begun first (9.6), and a surcharge of up to half the
  production fee (7.2(e)). The hearing body may recommend a temporary permit of up to four months while a contested
  case is completed (13.4(d)).
- **Production water turns on a condition.** A water well supplying hydrocarbon production is named, held to spacing
  and, like any well neither exempt nor excluded, permitted, but one drilled under a Railroad Commission permit is an
  excluded well: CONDITIONAL under the test the blocks apply ("Production water, read again across the blocks",
  above), as for Rolling Plains and Clear Fork.
- **Silent on frac water.** The rules' pages have no "frac". Whether a frac-supply well fits the rig-supply exemption,
  or Rule 8.7's hydrocarbon production, is for the Board to decide.
- **The letter.** The District, whose listed website is the City of Corpus Christi's, had no permit-register letter,
  so its frac-water question is the only letter prepared for it, NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 71
  districts are read, reaching 151 counties (Aransas added, Kleberg, Nueces and San Patricio counting one district
  more). The county coverage, the request queue, the gap inventory and the freshness page are regenerated. Nineteen
  answer frac water in their own words, and fifty-two are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the rules' own
  pages of the held text where it is on the machine, the clause through the GCD layer's own name for the District, and
  a point in Corpus Christi whose oilfield supply wells line closes on it before its source note.

## Calhoun County GCD's rules on oilfield water (2026-11-14)

Calhoun County GCD (Calhoun County, with an edge of Refugio County in TCEQ's layer) was next by RRC wellbores and
disposal wells among the districts whose rules are held, after Corpus Christi ASRCD. Its rules and Texana's share one
text, as Victoria County's and Refugio's do: the two were compared word for word, whole, with the districts' names set
aside.

- **What was read.** The Calhoun County Groundwater Conservation District's Rules of the District, adopted October 28,
  2024, in the copy `fetch_district_rules.py` keeps (sha256 `ba3be66f…`). Every page's running footer still reads
  "Management Proposed Revision - 20240917", which the District's entry already notes. The text was read whole, and
  every quote was found verbatim in it before it was written.
- **The comparison.** Of about 41,000 words, the two texts differ in 78 short stretches. Twenty-four are Rule 6.2.1's
  item numbers, which Calhoun's text starts at 2. Most of the rest are the district's own: its name, the history of
  its adoptions, the enabling act's chapter (8860) and the date the definitions give the first rules. The others are
  the notice of intent to drill (2.1), the spacing offset (2.2), the county and an annular seal in the well
  construction rule (2.4), the plugging notices (2.5, 2.7), the registration application's list (3.2), the surface
  water named in the high-capacity permit conditions (6.3, 6.3.1), an entry Calhoun's table of contents leaves out
  (4.4.1), and small differences of spacing, punctuation or spelling.
- **One difference the block carries.** An original exempt-use well keeps its standing if it met the definition of an
  exempt-use well in "the version of the rules of the district adopted on October 1, 2017" and was registered before
  that version was superseded, where Texana's definitions name December 14, 2015. Calhoun's prologue says its first
  rules were adopted on May 31, 2017 and in effect as of October 1, 2017, so the production-water note names the first
  rules, in effect October 1, 2017, the date the definitions give them. Every other answer, rule, quote and note is
  Texana's, and the suite holds them equal.
- **What it says, as Texana's does.** The rules take the statute's exemptions by reference, the rig-supply well's
  among them (Rule 1.1). Oil, gas and minerals use is a purpose of use the rules name, and not an exempt-use purpose,
  so a well producing water for it needs a production permit before it operates (4.1(18)). Every well is registered
  within 90 days of its construction (3.1(6)), a non-exempt-use well's production is measured and reported each
  January (4.2(2)-(5)), a transfer permit is needed outside the same cases, the pipeline hydrotest among them
  (4.1(27), 7.1(1)), and the only short-term permit is the four-month temporary permit while a contested hearing is
  completed (12.5(2)).
- **Silent on frac water.** The rules never name hydraulic fracturing: the text has no "frac". Its one "Railroad
  Commission" is the monthly report of a well under a Chapter 134 surface coal mining permit (4.2(14)).
- **Rule 4.1(27)'s own words.** Texana's, Victoria County's and Refugio's entries said the rule reaches "groundwater
  produced under a production permit", as Texana's section above did. The rule says "produced groundwater", whatever
  well it came from, and the three entries, the section and Calhoun's new entry now say so. No block changes: each
  quotes the rule itself.
- **The letter.** Calhoun County is not among the districts sent a permit-register letter, so its frac-water question
  is a short letter of its own, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **The ranking.** Plum Creek CD, with 4,218 RRC wellbores and 63 wells under an injection or disposal permit inside
  its boundary in TCEQ's layer, ranks after Brush Country among the districts not read. It has no entry in the rules
  file, so the list of districts to read next had passed it over. It now names it: its rules are not held.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 72
  districts are read, reaching 152 counties (Calhoun added, and Refugio counting one district more). The county
  coverage, the request queue, the gap inventory and the freshness page are regenerated. Nineteen answer frac water in
  their own words, and fifty-three are SILENT. The entry's export field, which said "not read in this pass", now says
  what Rules 4.1(27), 7.1 and 10.3 hold.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, every answer equal to Texana's but the
  production-water note, which names the 2017 rules the definitions give, and each quote against the held text where
  the text is on the machine. It holds the clause through the GCD layer's short name, and a point at Port Lavaca whose
  oilfield supply wells line closes on it before its source note.

## Menard County UWD's rules on oilfield water (2026-11-14)

The Menard County Underground Water District (Menard County) was next by RRC wellbores and disposal wells after
Calhoun County GCD, among the districts whose rules can be read: its rules, published as of April 14, 2015, are
Appendix D of its groundwater management plan at TWDB, approved July 22, 2022.

- **What was read.** The plan, fetched once on 2026-11-14 from TWDB, whose robots.txt disallows only its calendar,
  matched the hash the plans store recorded (sha256 `c54a61e9…`). Its text layer is clean: `pdftotext -layout` gives
  the same 119 pages and 238,618 characters the entry's September reading recorded, each line numbered in the margin.
  The plan is kept by the name `fetch_district_rules.py` gives its address, and every quote was found verbatim in the
  rules' own pages, the margin's line numbers set aside.
- **The plan's address, corrected.** The entry named `mcuwd_mgmt_plan2021.pdf`, an address TWDB answers with an empty
  page. It now names `mcuwd_mgmt_plan2022.pdf`, the plan its rules were read from, and the district table's row moves
  with it.
- **What it says.** The rules exempt from the drilling permit the wells Section 36.117 exempts, "being generally wells
  used for the production of oil, gas, or other minerals and water wells used in conjunction therewith" (Rule
  10.01(b)), and count "certain wells for hydrocarbon production" among them (2(t)). A water well drilled after
  September 1, 1997 to supply hydrocarbon production is spaced, unless no space is available within 300 feet of the
  production well or central injection station, and registered before it is drilled (10.01(b)). Every well, exempt or
  not, is registered, a new one only after its Notice of Intent to Drill is filed and approved (9.01, 9.02, 9.05). A
  well permitted after April 15, 2015 is metered and reports its use each January 31 (10.01(e), (f)). Water leaves the
  District only under a transport permit, but for a landowner's property that straddles the boundary (12.01, 12.02),
  for at most five years (12.07), the facility metered and reporting monthly (12.11), with a fee the District may
  assess of 17 cents per thousand gallons, or a dollar an acre-foot for agriculture (12.08).
- **Production water turns on the statute.** The rules name no oil and gas use they permit: they leave such wells to
  the statute's exemptions without saying which, as Southeast Texas' and Pineywoods' rules do, so production water is
  CONDITIONAL under the test the blocks apply ("Production water, read again across the blocks", above).
- **Silent on frac water and on short-term permits.** The rules' pages never name hydraulic fracturing: their one
  "frac" is a fraction of a well in the spacing rule (Section 11), and their "hydraulic" an engineer's report on a
  transport application (12.03). A permit is permanent until its terms change (10.07), and the rules provide no
  temporary or emergency permit.
- **The letter.** Menard County's permit-register letter went on 2026-11-04 without the frac-water question, and its
  office answered on 2026-11-11 with its list of non-exempt wells. So the question is a second letter, prepared and
  NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 73
  districts are read, reaching 153 counties (Menard added). The county coverage, the request queue, the gap inventory,
  the freshness page and the district table are regenerated. Nineteen answer frac water in their own words, and
  fifty-four are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the rules' own
  pages of the held text with the margin's line numbers set aside, where the text is on the machine, the entry's
  corrected address, the clause through the GCD layer's own name for the District, and a point in Menard whose
  oilfield supply wells line closes on it before its source note.

## Hickory UWCD No. 1's rules on oilfield water (2026-11-14)

Hickory Underground Water Conservation District No. 1 (Concho, Kimble, Mason, McCulloch, Menard and San Saba counties)
was next by RRC wellbores and disposal wells after Menard County UWD, among the districts whose rules can be read. Its
Amended District Rules, approved and effective March 26, 2026, are held.

- **What was read.** The rules in the copy `fetch_district_rules.py` keeps (sha256 `cd7e69aa…`), whose text layer is
  clean. The text was read whole, and every quote was found verbatim in it before it was written.
- **What it says.** The rig-supply well needs no drilling permit on the statute's own terms: the Railroad Commission
  permit holder drills and operates it on the rig's own lease or field (Rule 8.2(B)). It is still registered, as every
  well the rules exempt is (7.0, 8.2(G)), and it is no longer exempt once its water goes to another use or place
  (8.2(I)). A well supplying a rig that drills a groundwater well the District permits is exempt for up to 180 days,
  which the District may extend (8.2(D)). A permitted well reports its pumping each year by March 15, with no flow
  meter required unless the rules or its permit ask one (8.7). Water leaves the District only under a transport
  permit, from wells that are themselves permitted (13.1), except trucked water for emergencies and occasional
  truckloads for county or state construction or paving (13.2), with a fee negotiated or set in the District's fee
  schedule (13.6), for at least three years, or thirty once a conveyance system is begun (13.7).
- **Silent on frac and production water.** The text has no "frac" and no "hydraulic". Its oil and gas words are the
  statute's beneficial-use list and the generic loss of an exemption (8.2(I)), which the test the blocks apply does
  not count ("Production water, read again across the blocks", above).
- **The letter.** Hickory's permit-register letter has not been sent, so the frac-water question joins it as item 3,
  prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 74
  districts are read, reaching 157 counties (Kimble, Mason, McCulloch and San Saba added, and Concho and Menard
  counting one district more). The county coverage, the request queue, the gap inventory and the freshness page are
  regenerated. Nineteen answer frac water in their own words, and fifty-five are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held text
  where the text is on the machine, the clause through the GCD layer's own name for the District, and a point in San
  Saba County, by the District's one drillers' report for rig supply, whose oilfield supply wells line closes on it
  before its source note.

## Mesquite GCD's rules on oilfield water (2026-11-14)

Mesquite Groundwater Conservation District (Childress, Collingsworth and Hall counties) was next by RRC wellbores and
disposal wells after Hickory UWCD No. 1. Its rules, effective April 24, 2026, were not held, so the copy its entry
names was fetched once, after the site's robots.txt, which disallows only its administration pages.

- **What was read.** The rules (sha256 `8a8fb986…`), whose text layer is clean, kept by the name
  `fetch_district_rules.py` gives their address. The pages carry the running footer "MGCD/Rule Revisions 10.16.2023",
  which the entry already notes. The text was read whole, and every quote was found verbatim in it before it was
  written.
- **What it says.** The rig-supply well is exempt by law on the statute's own terms, the Railroad Commission permit
  holder drilling it on the rig's own lease or field, and must still be registered (Rule 7.5, 7.15(2)). Once it no
  longer supplies the rig alone and can produce more than 25,000 gallons a day, it needs a permit (7.5(1)). Every
  other well but a small domestic or livestock well is permitted, whatever its capacity (7.4), and every non-exempt
  well's water has been metered since January 1, 2017 (4.1). An Export Permit is needed to move water out of the
  District, but not for an export begun before March 2, 1997, which registers its facility and needs a permit to grow
  (12.1). An export facility meters each well and the point where its water leaves (12.5), reports monthly and each
  January 30 (12.6), and holds its permit for three years, or thirty once a conveyance system is begun (12.7).
- **Production water turns on a condition.** The rules' definition of a well leaves out "any injection Water source
  Well regulated by the Railroad Commission of Texas" (16.39), while any other well producing water for an oil or gas
  well is permitted like any other: CONDITIONAL under the test the blocks apply ("Production water, read again across
  the blocks", above), as for Rolling Plains and Middle Pecos.
- **Silent on frac water and on short-term permits.** The text has no "frac", and its one "Hydraulic" is the
  backpressure a check valve may not rely on (13.2). It provides no temporary or emergency permit.
- **The letter.** Mesquite's permit-register letter went on 2026-11-04 without the frac-water question, and its office
  answered on 2026-11-06 by asking what the records are for. So the question is a second letter, prepared and NOT
  SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 75
  districts are read, reaching 159 counties (Collingsworth and Hall added, and Childress counting one district more).
  The county coverage, the request queue, the gap inventory and the freshness page are regenerated. Nineteen answer
  frac water in their own words, and fifty-six are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held text
  where the text is on the machine, the clause through the GCD layer's own name for the District, and a point in
  Collingsworth County, by one of the District's three drillers' reports for rig supply, whose oilfield supply wells
  line closes on it before its source note.

## Presidio County UWCD's rules on oilfield water (2026-11-14)

Presidio County Underground Water Conservation District (Presidio County) was next by RRC wellbores after Mesquite GCD
among the districts whose rules can be read: Red Sands GCD ranks between them, and its site showed a suspended-website
page on 2026-11-14. Presidio's rules, originally adopted July 21, 2008 and amended through October 23, 2025, are held.

- **What was read.** The rules in the copy `fetch_district_rules.py` keeps (sha256 `c1626796…`), whose text layer is
  clean. The text was read whole, and every quote was found verbatim in it before it was written.
- **What it says.** The permit and meter requirements do not apply to the rig-supply well, on the statute's own terms
  (Rule 5.6(a)(2)), but every well is registered, a new one before it is drilled (5.1(a)), and the rig-supply well
  reports each month the water withdrawn, the water the rig needed and any withdrawn for other purposes (5.6(d)). Once
  its water no longer supplies the rig alone, it must be permitted (5.6(c)(1)). A nonexempt well is metered (8.1).
  Export is authorized in the Operating Permit (10.1), the transport metered and reported (10.4), with a transport fee
  negotiated, a rate of up to 20 cents a thousand gallons rising each year from 2024, or a surcharge of half the
  production fee (12.1). Short-term water comes under a Temporary Emergency Permit for an existing well, until the
  Board decides its permit application (5.5), and an exemption of up to 180 days, extendable until the well is
  complete, for a rig drilling a District-permitted water well (5.6(a)(4)).
- **Silent on frac and production water.** The text has no "frac" and no "hydraulic", and its only mining words are
  the statute's exemption for a well under a Chapter 134 surface mining permit (5.6(a)(3)).
- **The letter.** Presidio County's permit-register letter went on 2026-11-04 without the frac-water question, and its
  office acknowledged it. So the question is a second letter, prepared and NOT SENT. Whether it goes is Ethan's
  decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 76
  districts are read, reaching 160 counties (Presidio added). The county coverage, the request queue, the gap
  inventory and the freshness page are regenerated. Nineteen answer frac water in their own words, and fifty-seven are
  SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held text
  where the text is on the machine, the clause through the GCD layer's own name for the District, and a point in
  Presidio County, by one of its two drillers' reports for rig supply, whose oilfield supply wells line closes on it
  before its source note.

## Southern Trinity GCD's rules on oilfield water (2026-11-14)

Southern Trinity Groundwater Conservation District (McLennan County) was next by RRC wellbores after Presidio County
UWCD among the districts whose rules can be read. Its rules, amended and effective August 29, 2019, are a scan bound
as Appendix 10.12 of its 2021 management plan at TWDB, pages 200 to 316 of 324. The District's entry was read from
them in September by OCR of pages 200 to 276, and said the rest, fees, meters and reporting among them, was unread.

- **What was read.** The plan, fetched once from TWDB on 2026-11-14 (sha256 `45ebe8e6…`), the file the entry names.
  Its text layer has nothing on pages 200 to 320, so the rulebook's 117 pages were rendered at 300 dpi and read by
  local OCR at the lowest priority, and the held text is the plan's text layer with those pages' OCR in their places.
  The rulebook was read whole, and every quote was found verbatim in the held text before it was written.
- **What it says.** A well supplying water solely for a drilling rig in operations the Railroad Commission permits is
  free of the drilling and withdrawal permits if the Commission permit holder is responsible for it and it lies on the
  rig's lease, within its field or "in close proximity to the drilling rig", a reach wider than the statute's same
  lease or field (§ 5.501(a)(3)). It is registered before it is drilled, as every exempt well is (§ 5.601(a),
  5.501(e)), and it loses its exemption once it is used for a purpose that is not exempt, its owner giving the
  District notice within 30 days (§ 5.501(j), 5.503). Every non-exempt well is metered before it withdraws and its
  readings are recorded each month (§ 8.1(a), 8.7), and a Chapter 134 well reports monthly (§ 5.501(d)). Export needs
  a groundwater exportation permit of its own, outside four exceptions (§ 5.401(b), 5.403), for three years, or thirty
  once a conveyance system is begun (§ 5.411), with an export fee of half the production fee on the metered volume (§
  7.15).
- **Silent on frac water, production water and short-term permits.** The rulebook's pages have no "frac" and no
  "hydraulic". Their oil and gas words are the rig-supply exemption, the Chapter 134 well, the solid-waste
  definition's carve-out for oil and gas waste and the generic loss of an exemption, which under the test the blocks
  apply leave production water SILENT ("Production water, read again across the blocks", above). No temporary or
  emergency permit class is set.
- **The entry.** It gains a line saying pages 277 to 316 are read now, so the metering, reporting and fee provisions
  are no longer unread, and that the rulebook ends at page 316, the pages after it being the plan's adoption
  resolution and the notice of its hearing. The entry's own figures still come from its first reading.
- **The letter.** Southern Trinity's permit-register letter went on 2026-11-04 without the frac-water question, and
  its office answered on 2026-11-05 with the non-historic use production permits it issued this year. So the question
  is a second letter, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 77
  districts are read, reaching 161 counties (McLennan added). The county coverage, the request queue, the gap
  inventory and the freshness page are regenerated. Nineteen answer frac water in their own words, and fifty-eight are
  SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its four quotes against the held text
  where the text is on the machine, with no "frac" or "hydraulic" in the rulebook's pages, the clause through the GCD
  layer's own name for the District, and a point 11 miles east of Waco, by the one rig-supply report the drillers'
  file places inside the District, whose oilfield supply wells line closes on it before its source note. That report
  names Freestone County, though its position lies in McLennan.

## Saratoga UWCD's rules on oilfield water (2026-11-14)

Saratoga Underground Water Conservation District (Lampasas County) was next by RRC wellbores after Southern Trinity
GCD among the districts whose rules can be read: Kimble County GCD ranks between them, and it is left until after its
board's hearing of 2026-11-30 on its water export fee rule. Saratoga's rules, published August 13, 2007 and amended
through November 14, 2024, are held.

- **What was read.** The rules in the copy `fetch_district_rules.py` keeps (sha256 `27ac470d…`), whose text layer is
  clean. The text was read whole, and every quote was found verbatim in it before it was written.
- **What it says.** The rules exempt the statute's rig-supply and Chapter 134 wells by reference, "as long as Texas
  Water Code § 36.117 (d) does not apply to such wells" (Rule 3.2(2)). Every new well is registered before it is
  drilled, and a new exempt well waits for the District's Notice to Proceed, issued within 10 business days of a
  complete registration (2.2(a)). A non-exempt well's flow monitoring device is read monthly by the District (3.7(a)),
  and a well producing water for transport measures its daily production and reports it each month (5.6). Water
  leaving Lampasas County, however it leaves, needs a transport permit unless the well is exempt (5.1), with
  exceptions for water trucked for emergencies such as fire fighting and for an exempt well's water used on a tract
  straddling the boundary (5.2), and an export fee at the greater of the fee schedule's and the statute's (5.4). The
  General Manager or the Board may grant an Emergency Permit of no more than 60 days, where no other water is at hand
  and the need threatens life or public health or safety (3.13).
- **Silent on frac and production water.** The text has no "frac" and no "hydraulic". Its oil and gas words are the
  statute's exemptions by reference and the statute's cancellation words in § 36.117(d), which under the test the
  blocks apply leave production water SILENT ("Production water, read again across the blocks", above).
- **The letter.** Saratoga's permit-register letter went on 2026-11-04 without the frac-water question, and its office
  has not answered. So the question is a second letter, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 78
  districts are read, reaching 162 counties (Lampasas added). The county coverage, the request queue, the gap
  inventory and the freshness page are regenerated. Nineteen answer frac water in their own words, and fifty-nine are
  SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held text
  where the text is on the machine, the clause through the GCD layer's own name for the District, and a point in
  Lampasas County, under two miles from a rig-supply report just over the line in Coryell County, whose oilfield
  supply wells line closes on it before its source note.

## Uvalde County UWCD's rules on oilfield water (2026-11-14)

Uvalde County Underground Water Conservation District (Uvalde County, with an edge of Zavala in TCEQ's layer) was next
by RRC wellbores after Saratoga UWCD among the districts whose rules can be read. Its rules, adopted November 28, 1994
and amended through November 28, 2023, are held.

- **What was read.** The rules in the copy `fetch_district_rules.py` keeps (sha256 `fd54163e…`), whose text layer is
  clean. The text was read whole, and every quote was found verbatim in it before it was written.
- **What it says.** A well supplying a rig drilling an oil or gas well the Railroad Commission permits is free of a
  permit on the statute's terms (Rule 5.1(b)(2)). It is registered before it is drilled, as every exempt well is, on
  the District's form with a $100 deposit, the registration void if the well is not drilled within four months (5.2),
  and it must be permitted once its purpose is no longer solely to supply the rig (5.1(c)(2)). Every well permitted
  under the production limits is metered (12.2(e)), and a Chapter 134 well reports monthly (5.4). Water leaves the
  District under a transportation permit, outside three exceptions: a project begun by June 1, 1997, water in a
  manufactured product, which bottled water is not, and irrigation on one owner's tract straddling the county line
  (9.1, 9.3). Water from an exempt well taken out is subject to the permits and the export fees (5.6), and the export
  fee is negotiated but never less than 2.5 cents a thousand gallons (4.3).
- **Production water, in the rules' own words.** Rule 5.1(e) says the exemption rule "applies to test wells and to
  wells used to produce groundwater, including wells used to supply groundwater for activities related to the
  exploration or production of hydrocarbons or minerals". The rule exempts no oilfield well but the rig-supply well,
  and every new well it does not exempt needs a construction permit and an operating permit (6.1(a)), so a well
  supplying water for producing oil or gas needs a permit, and the answer is YES. The sentence sets the rule's reach
  rather than naming a use the rules permit, so it is a fourth way the rules' own words can reach production water,
  beside an oil and gas use under a permit, a rig-supply exemption that ends with the rig and the operator's
  production counted against the land's limit ("Production water, read again across the blocks", above).
- **Silent on frac water and short-term permits.** The text has no "frac" and no "hydraulic", so frac water stays
  SILENT, though the reach of Rule 5.1(e) may take it in. No temporary or emergency permit class is set.
- **The entry put right.** The entry said the document's adoption history ended at September 13, 2016, and that the
  date in the file's name, November 28, 2023, was not the document's. The held copy's title page lists "Amended
  November 28, 2023" after 2016, though the paragraph opening the rules still stops at 2016. The entry's as_of is now
  2023-11-28, its source title says so, its source is the document itself rather than the District's downloads page,
  and the suite's older check on the date now asks for the title page's year. The district table's row moves in its
  link.
- **The letter.** Uvalde County's permit-register letter went on 2026-11-04 without the frac-water question, and its
  office has not answered. So the question is a second letter, prepared and NOT SENT. Whether it goes is Ethan's
  decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 79
  districts are read, still reaching 162 counties, as the Edwards Aquifer Authority's block reaches Uvalde and Zavala
  already, and Wintergarden's Zavala. The county coverage, the request queue, the gap inventory, the freshness page
  and the district table are regenerated. Nineteen answer frac water in their own words, and sixty are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held text
  where the text is on the machine, the entry's corrected date and source, the clause through the GCD layer's own name
  for the District, and a point in Uvalde County's northeast corner, about three miles from a rig-supply report over
  the Bandera line, whose oilfield supply wells line closes on it before its source note.

## Clearwater UWCD's rules on oilfield water (2026-11-14)

Clearwater Underground Water Conservation District (Bell County) was next by RRC wellbores after Uvalde County UWCD
among the districts whose rules can be read, level with Kinney County GCD. Its entry names the rules approved August
26, 2026, while the copy held was its October 11, 2023 rules, so the 2026 rules were fetched once from the District's
site after its robots.txt, which allows them and asks ten seconds between requests: 1,312,354 bytes, the size the
documents store recorded.

- **What was read.** The rules fetched (sha256 `89c0dd72…`), whose text layer is clean. The text was read whole, and
  every quote was found verbatim in it before it was written.
- **What it says.** The rig-supply well is exempt on the statute's terms (Rule 6.3(g)), registered and built to the
  District's casing rules (6.3(m)), and permitted once its water no longer supplies the rig alone (6.3(k)(1)). Every
  well, existing and new, is registered, and none is drilled before it is (4.1, 4.2.1). A permitted well is metered
  and reports its pumpage each month, a Chapter 134 well reports monthly, and meters are not required on exempt wells
  (5.5.1, 5.5.2). Export is approved inside the permit, the Board weighing supply in both areas, the aquifer and the
  plans, and able to review and limit the amount (6.10.27), with an export fee negotiated or at the Board's rate
  within the statute's cap, which rises each year from 2024 (13.2). Short-term water comes under an emergency order of
  up to 75 days while an Operating Permit Application is made (6.11), and an exemption of up to 180 days, which the
  District may extend, for a rig drilling a District-permitted well (6.3(t)).
- **Production water, on conditions.** "An injection water source well permitted by the Railroad Commission of Texas
  for secondary or enhanced oil or gas recovery" is exempt (6.3(i)), and must be permitted once its water no longer
  serves that recovery alone (6.3(k)(3)). Other water for producing a well comes from wells that need the District's
  permits (6.1.1). So the answer is CONDITIONAL, as in the rules of Kenedy County, Rolling Plains and Middle Pecos,
  which also leave the Railroad Commission's injection water source well out.
- **Silent on frac water.** The text has no "frac" and no "hydraulic". Its hydrocarbon words are well construction's:
  bentonite grout may not be used where hydrocarbons are present (9.3.2).
- **The letter.** Clearwater publishes its production reports, so no permit-register letter was prepared for it. Its
  frac-water question is a short letter of its own, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 80
  districts are read, reaching 163 counties (Bell added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and sixty-one are SILENT. The
  entry is left as it was: it already names the 2026 rules and their date.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where the text is on the machine, the clause through the GCD layer's own name for the District, and a point in Bell
  County under a mile from the one rig-supply report the drillers' file places inside the District, whose oilfield
  supply wells line closes on it before its source note. That report names Brazos County, though its position lies in
  Bell.

## Kinney County GCD's rules on oilfield water (2026-11-14)

Kinney County Groundwater Conservation District (Kinney County) was next by RRC wellbores after Clearwater UWCD, level
with it, among the districts whose rules can be read. Its rules, adopted December 16, 2025, are held.

- **What was read.** The rules in the copy `fetch_district_rules.py` keeps (sha256 `f27168a5…`), whose text layer is
  clean. The text was read whole, and every quote was found verbatim in it before it was written.
- **What it says.** "Exempt use wells" are the uses Section 36.117 exempts (Rule 2.01(A)), so the rig-supply well is
  exempt on the statute's terms. It is registered, as every exempt use well is, and may be built once the registration
  is approved (2.01(B), 2.03(C)(1)), and it forfeits the exemption, after a Board hearing, once it is used for a
  purpose that is not exempt (2.01(E)). Every operable non-exempt well is metered (4.02(B)), and a permit holder
  reports each January its production month by month (4.04). Water leaves the District under an Export Permit, backed
  by a Regular Permit for the water, outside two exceptions: a manufactured product made in Kinney County, bottled
  water among them, and a tract straddling the boundary owned by the well's owner (6.01). An exempt use well's water
  taken out needs the permit and pays the export fees (6.05(A)). The short-term class is the Testing Permit, under
  which a new or existing well produces on a temporary basis for up to a year, or until an acceptable pumping test,
  before the Board grants a Regular Permit (3.01(C), 3.04).
- **Silent on frac and production water.** The text has no "frac" and no "hydraulic". Its one oil and gas word is the
  definition of groundwater, which leaves out water produced with oil and gas, and its one Railroad Commission word
  says a discharge under a Commission permit is not an export (6.05(B)). Neither reaches water used in producing a
  well.
- **The letter.** Kinney County publishes its permitted production, so no permit-register letter was prepared for it.
  Its frac-water question is a short letter of its own, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 81
  districts are read, still reaching 163 counties, as Real-Edwards' block reaches Kinney already by the edge of it in
  TCEQ's layer. The county coverage, the request queue, the gap inventory and the freshness page are regenerated.
  Nineteen answer frac water in their own words, and sixty-two are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its five quotes against the held text
  where the text is on the machine, and the clause through the GCD layer's own name for the District. No drillers'
  report for rig or frac supply lies within 5 miles of the District, so the oilfield supply wells line is silent at
  Brackettville, and the suite holds the block where it does reach the parcel: the oilfield lens's
  groundwater-district row.

## Barton Springs/Edwards Aquifer CD's rules on oilfield water (2026-11-14)

Barton Springs/Edwards Aquifer Conservation District (Hays, Travis and Caldwell counties) was next by RRC wellbores
after Kinney County GCD among the districts whose rules can be read. Its entry was read again on 2026-11-11 from
Volume 1 of its Rules and Bylaws, effective October 16, 2026, and said then that its oil and gas words were not
encoded as an oilfield block. They are now.

- **What was read.** Volume 1, Rules 1 to 4, in the copy fetched once on 2026-11-11 for the entry's re-read (sha256
  `6d93ca72…`), whose text layer is clean. The store held the rules of August 14, 2025, so the October 2026 copy is
  held beside them now. The text was read whole, and every quote was found verbatim in it before it was written.
  Volume 2, the Well Construction Standards, was not read.
- **What it says.** The rig-supply well is exempt where the Railroad Commission permit holder drills and operates it
  on the rig's lease or field "and within the boundaries of the field in which the drilling rig is located", a test
  narrower than the statute's (Rule 3-1.3(B)(11)), registered and built to the District's standards (3-1.3(G)), its
  well report filed (3-1.3(H)). Every well in the District is registered, exempt wells among them (3-1.1). Every
  nonexempt well is metered at the point each permitted amount applies, meters are not required on exempt wells
  (3-2.1), and a Chapter 134 well reports monthly (3-1.3(D)). Water leaves the District under a Transport Permit,
  outside three exceptions: an arrangement in effect by March 2, 1997 within 5 million gallons a year of its earlier
  volume, incidental or sporadic transport, and property a boundary change divided after June 19, 2015 (3-1.3.1). The
  permit runs at least three years, or thirty once a conveyance system is begun (3-1.7(C)), and water from an exempt
  well taken out pays the production and export fees (3-1.3(J)). Short-term water comes under a temporary order of the
  General Manager against an emergency from acts of God or nature, drought not among them (3-1.18(B)), and an
  exemption of up to 180 days for a rig drilling a District-permitted well (3-1.3(B)(13)).
- **Production water, in the rules' own words.** "The District may not deny an application for a permit to drill and
  produce water for hydrocarbon production activities if the application meets all applicable rules" (3-1.3(F)), and
  the exemption rule reaches wells supplying water for hydrocarbon production (3-1.3(K)), exempting only the
  rig-supply well. So the answer is YES, as in the rules of Bluebonnet, Reeves County and Santa Rita, which carry the
  same words.
- **Silent on frac water.** The text's "frac" is the geology's: a fault is "a fracture or fracture zone". It never
  says hydraulic fracturing.
- **The entry.** Its line on oil and gas said they were not encoded as an oilfield block, and now says they were read
  for the block below on 2026-11-14. Nothing else in it moves.
- **The letter.** Barton Springs/Edwards Aquifer publishes its permits, so no permit-register letter was prepared for
  it. Its frac-water question is a short letter of its own, prepared and NOT SENT. Whether it goes is Ethan's
  decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 82
  districts are read, reaching 164 counties (Travis added, with Hays and Caldwell reached already). The county
  coverage, the request queue, the gap inventory and the freshness page are regenerated. Nineteen answer frac water in
  their own words, and sixty-three are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where the text is on the machine, the entry's line on oil and gas, the clause through the GCD layer's own name for
  the District, and a point in the District's Caldwell County part, about four miles from a rig-supply report south of
  it, whose oilfield supply wells line closes on it before its source note.

## Headwaters GCD's rules on oilfield water (2026-11-14)

Headwaters Groundwater Conservation District (Kerr County) was next by RRC wellbores after Barton Springs/Edwards
Aquifer CD among the districts whose rules can be read. Its entry was read from its rules adopted May 14, 2025, and
said of export only that the rules carry transport provisions whose permit and fee terms were not read. Its oil and
gas words are now encoded as an oilfield block, and its transport words are read.

- **What was read.** The District Rules, revised May 14, 2025, in the copy `fetch_district_rules.py` keeps from the
  District's rules page (795,130 bytes, sha256 `4a6b8ca8…`), whose text layer is clean. The text was read whole, and
  every quote was found verbatim in it before it was written.
- **What it says.** The rules exempt "Drilling and operating a Groundwater Well in accordance with Section
  36.117(b)(2), (b)(3) or (b)(4)" (Rule 4, Section 1.A(2)), the statute's rig-supply exemption by reference. Like
  every exempt well, the rig-supply well is registered at least ten days before drilling, on a form with a fee, a
  survey and proof of ownership, and the District decides whether it is exempt (Section 2.A, Section 1.B(1)). It is
  spaced like other exempt wells (Section 6.A), and a rig-supply well used with oil and gas activities the Railroad
  Commission regulates is drilled and completed in the Lower or Middle Trinity Aquifer (Rule 13.C(7)). A well under a
  Production/Operating Permit carries a Monitoring Device, records a meter reading each month and reports the year's
  production each January (Rule 5, Section 7.H). An exempt well needs no meter except to report the production Water
  Code Section 36.117(e) asks for (Rule 4, Section 6.C).
- **Export, read and left SILENT.** Rule 11 says only that "The District will regulate and impose transport fees as
  authorized by Water Code Chapter 36.122", and the definitions name an "Application to transport Groundwater" (Rule
  1(J)(6)). No rule says what moving water out of the District needs, sets a transport permit's terms or names a fee
  figure, so the block reads neither a permit nor its absence into a definition, and export is SILENT. The entry's
  export line, which said the permit and fee terms were not read, now says what Rule 11 and the definition hold.
- **Silent on frac water, production water and short-term permits.** The text has no "frac". The rules' definition of
  Beneficial Purpose names "Exploring for, producing, handling, or treating oil, gas, Sulphur, or other minerals" in
  the statute's own words (Rule 1(L), citing Water Code Section 36.001(9)), so water used in producing a well is
  SILENT under the test the blocks apply ("Production water, read again across the blocks", above). The rules provide
  no temporary, testing or emergency permit; their emergency is the Board's emergency rule (Rule 20.2).
- **The letter.** Headwaters publishes its annual groundwater report, so no permit-register letter was prepared for
  it. Its frac-water question is a short letter of its own, prepared and NOT SENT. Whether it goes is Ethan's
  decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 83
  districts are read, reaching 165 counties (Kerr added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and sixty-four are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its three quotes against the held text
  where the text is on the machine, the entry's export line, and the clause through the GCD layer's own name for the
  District, Headwaters UWCD. Kerr County holds no drillers' report for rig or frac supply, so the oilfield supply
  wells line is silent at Kerrville, and the suite holds the block where it does reach the parcel: the oilfield lens's
  groundwater-district row.

## Hudspeth County UWCD No. 1's rules on oilfield water (2026-11-14)

Hudspeth County Underground Water Conservation District No. 1 (Hudspeth County) was next by RRC wellbores after
Headwaters GCD among the districts whose rules can be read. Its entry was read on 2026-09-17 from its rules as amended
September 16, 2024, but that copy was not kept, so the rules were fetched once on 2026-11-14 from the address the
entry names, after the site's robots.txt allowed it and at the crawl delay it asks. The copy's hash is the one the
entry records.

- **What was read.** The rules as amended September 16, 2024 (717,807 bytes, sha256 `eae5b610…`), held now by the
  fetcher's name for their address, whose text layer is clean. Chapter 7 on exemptions was read whole, with Chapter
  5's metering and reporting rules and Chapter 6's sections on registration, the Transfer Permit and wells drilled or
  operated without a permit, and every quote was found verbatim in the text before it was written.
- **What it says.** A well supplying a drilling rig is exempt where the Railroad Commission permit holder is
  responsible for the well and it sits on the rig's lease, within the boundaries of its field or in close proximity to
  the rig (Sec. 7.1(b)), and the District may require a permit once it no longer supplies the rig (7.2(a)). Every
  exempt well is registered before it is drilled (6.17(a), 6.6), and its driller files the drilling log with the
  District (7.4). A non-exempt well is metered (5.1(a)), and its permit holder reads the meter and reports each
  quarter (5.5(a)). No groundwater use report is asked of an exempt well (5.5(c)), and a Chapter 134 mining permit
  holder reports its withdrawals each quarter (7.3). "Groundwater produced from within the District may not be
  transferred outside the District's boundaries unless the Board has issued the Well Owner a Transfer Permit"
  (6.16(j)), which runs three years, or thirty once a conveyance system is begun (6.16(g), (h)), and issues on an
  underlying Operating Permit or a 3.11 Production Permit (6.16(k), (m)). An exempt well's water taken out pays any
  applicable production and transfer fees (7.7). There is no short-term permit, only an exemption of up to 180 days,
  or until the well is completed under a District-granted extension, for a well supplying a rig that drills a
  groundwater production well the District permitted (7.1(d)).
- **Production water, in the rules' own words.** Section 7.8 says "This Chapter 7 applies to water wells, including
  water wells used to supply water for activities related to the exploration or production of hydrocarbons or
  minerals." The chapter exempts no oilfield well but the rig-supply well, and no one drills a non-exempt well without
  a Drilling Permit or draws from it without a Validation, Operating or 3.11 Production Permit (6.17(b), (d)), so a
  well supplying water for producing oil or gas needs a permit, and the answer is YES, by the fourth way Uvalde
  County's rules opened ("Uvalde County UWCD's rules on oilfield water", above).
- **Silent on frac water.** The text's only "frac" is the leaching fraction of irrigation water, and it never says
  hydraulic, so frac water stays SILENT, though the reach of Section 7.8 may take it in.
- **The entry.** Its line on what was read said Chapters 5 and 6 were not read in full, and now adds that Sections
  5.1, 5.5, 6.6, 6.16 and 6.17 were read for the block below on 2026-11-14. Nothing else in it moves.
- **The letter.** Hudspeth County's permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question. Its reply is due 2026-11-19. The frac-water question is a second
  letter, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 84
  districts are read, still reaching 165 counties, as Culberson County GCD's block reaches Hudspeth already. The
  county coverage, the request queue, the gap inventory and the freshness page are regenerated. Nineteen answer frac
  water in their own words, and sixty-five are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where the text is on the machine, the entry's line on what was read, the clause through the GCD layer's own name for
  the District, and a point at Dell City, where the county's rig-supply reports lie more than 5 miles off, whose
  oilfield supply wells line still speaks and closes on the district's own rules before its source note.

## Central Texas GCD's rules on oilfield water (2026-11-14)

Central Texas Groundwater Conservation District (Burnet County) was next by RRC wellbores after Hudspeth County UWCD
No. 1 among the districts whose rules can be read. Its entry was read from its rules as revised August 25, 2026, and
said its export terms were not read in that pass. They are read now, with the rules' words on oilfield water.

- **What was read.** The rules as revised August 25, 2026, in the copy `fetch_district_rules.py` keeps from the
  District's rules page (878,475 bytes, sha256 `ce0e7a04…`), whose text layer is clean. The text was read whole, and
  every quote was found verbatim in it before it was written.
- **What it says.** Every well is registered, exempt wells among them (§ 3.40(6)): "No new well may be drilled or
  completed until the proposed new well has first been registered with the District" (§ 3.31(a)), and no well is
  drilled without registering and, where required, permitting it (§ 3.01(a)(1)). A new well that needs an Operating
  Permit is metered whatever its capacity, as is a new well on a system able to produce 25,000 gallons a day or more
  and any well whose water is moved out of the District (§ 11.01(b)(3)-(5)). Its meter is read and logged each month
  and the log filed by May 1 (§ 11.05). Water carried out of the District is produced under an Operating Permit,
  Grandfathered Use Permit or amendment to such a permit, obtained before the water leaves (§ 10.01(a)), which may
  carry stricter conditions and a Groundwater Transport Fee (§ 10.01(c), (d)). The fee is set by Board resolution,
  negotiated or an export surcharge on the volume (§ 12.02(a)), and an exempt well's water moved out pays it too (§
  10.02(a)). The only short-term permit is an Emergency Permit of no more than 60 days, granted by the General Manager
  where no suitable surface water or permitted groundwater is immediately available and the need threatens life or
  public health or safety (§ 3.65).
- **Silent on the rig-supply well, frac water and production water.** The exemptions of § 3.40 are wells incapable of
  producing more than 25,000 gallons a day, on the tract-size and spacing terms each period sets, and leachate and
  monitoring wells. They never name a well supplying a drilling rig, so the rules are SILENT on it, and the statute's
  exemption (Water Code §36.117(b)(2)) still applies, as the clause says. The text has no "frac". The rules'
  definition of beneficial use names "exploring for, producing, handling, or treating oil, gas, sulfur, lignite, or
  other minerals" (§ 1.01(8)), the statute's words with lignite added, so water used in producing a well is SILENT
  under the test the blocks apply ("Production water, read again across the blocks", above).
- **The entry.** Its export line said the terms were not read in that pass, and now says what Chapters 10 and 12 hold.
  The district table's row does not move, as the export topic was counted already.
- **The letter.** Central Texas' permit-register letter went on 2026-11-04, before its rules were read for oilfield
  water, and did not carry the frac-water question. Its office answered with its permit list on 2026-11-10. The
  frac-water question is a second letter, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 85
  districts are read, reaching 166 counties (Burnet added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and sixty-six are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its four quotes against the held text
  where the text is on the machine, the entry's export line, and the clause through the GCD layer's own name for the
  District, with the statute's word on the rig-supply well. Burnet County holds no drillers' report for rig or frac
  supply, so the oilfield supply wells line is silent at Burnet, and the suite holds the block where it does reach the
  parcel: the oilfield lens's groundwater-district row.

## Cow Creek GCD's rules on oilfield water (2026-11-14)

Cow Creek Groundwater Conservation District (Kendall County) was next by RRC wellbores after Central Texas GCD among
the districts whose rules can be read. Its entry was read from its rules as amended, effective July 13, 2026, and said
its export terms were not read. They are read now, with the rules' words on oilfield water.

- **What was read.** The rules as amended, effective July 13, 2026, in the copy `fetch_district_rules.py` keeps from
  the District's site (683,947 bytes, sha256 `2af02e66…`), whose text layer is clean. The text was read whole, and
  every quote was found verbatim in it before it was written.
- **What it says.** Since September 8, 2025 the District allows only the statute's exemptions (Rule 3.2.A(1)), the
  rig-supply well's among them, on the statute's terms: the permit holder drills and operates it on the rig's lease or
  field (3.2.A(1)(c)). Every exempt well is registered, and a new one holds a Certificate of Registration before it is
  drilled (3.2.B). The rig-supply well is held to the spacing rules, and permitted once it no longer supplies the rig
  alone (3.2.A(2)(c)). Every other well needs an operating permit (3.3(1), (2)), which requires a meter (3.3.D),
  registered with the District (5.11), the production reported monthly by the 10th (5.6.C). "Groundwater produced from
  a well within the District may not be transported outside the District's boundaries unless the Board has issued the
  well owner or operator a transport permit, except as provided within these Rules" (3.6.A). The transport permit sits
  beside the drilling or operating permit for a new arrangement or more water under an old one since March 2, 1997,
  and the District may not prohibit an export under a purchase in effect on or before June 1, 1997 (3.6.B). The export
  fee is negotiated or up to 20 cents per thousand gallons beside the production fee, the cap rising three percent a
  year (4.6).
- **Production water, in the rules' own words.** The definition of industrial use says "Water used in the oil and gas
  industry, other than for temporary rig supply or secondary recovery supply as defined in this District Rule 2, is
  considered industrial use or purpose", so it needs an operating permit like any non-exempt well. But secondary
  recovery supply is left out, though Rule 2 never defines it, and the definition of a water well leaves out "an
  injection water source well associated with oil and gas activities that penetrates the base of usable quality water"
  the Railroad Commission regulates. So the answer is CONDITIONAL, as in Kenedy County's, Rolling Plains', Middle
  Pecos' and Clearwater's rules.
- **Short-term water.** The definitions name a One-Time Authorization, "a well used for a limited purpose, production
  volume, and duration specified in that authorization", and call a Temporary Permit the same thing, but no rule says
  how one is granted. A rig drilling a District-permitted well may draw on an exempt well for up to 180 days, which
  the District may extend until the well is complete (3.2.A(1)(e)).
- **Silent on frac water.** The text's "fractures" are the rock's: solution-enlarged fractures in karst. It never says
  hydraulic fracturing, though the definition of industrial use may take frac water in.
- **The entry.** Its export line said the permit and fee terms were not read, and now says what Rules 3.6 and 4.6
  hold. The district table's row does not move, as the export topic was counted already.
- **The letter.** Cow Creek publishes its annual report, so no permit-register letter was prepared for it. Its
  frac-water question is a short letter of its own, prepared and NOT SENT. Whether it goes is Ethan's decision.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 86
  districts are read, reaching 167 counties (Kendall added). The county coverage, the request queue, the gap inventory
  and the freshness page are regenerated. Nineteen answer frac water in their own words, and sixty-seven are SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where the text is on the machine, the entry's export line, and the clause through the GCD layer's own name for the
  District. Kendall County holds no drillers' report for rig or frac supply, so the oilfield supply wells line is
  silent at Boerne, and the suite holds the block where it does reach the parcel: the oilfield lens's
  groundwater-district row.

## Hill Country UWCD's rules on oilfield water (2026-11-14)

Hill Country Underground Water Conservation District (Gillespie County in TCEQ's layer) was next by RRC wellbores
after Cow Creek GCD among the districts whose rules can be read. Its entry was read on 2026-09-17 from the rules,
amended November 14, 2023, that TWDB publishes bound into the District's 2024 management plan, since the District's
own site refuses the crawler (HTTP 406). The plans store's copy is not on this machine, so the plan was fetched once
from TWDB on 2026-11-14, after TWDB's robots.txt, which disallows only its calendar.

- **What was read.** The 2024 plan (3,708,303 bytes, sha256 `bf642d8e…`, the hash the plans store recorded), held now
  by the fetcher's name for its address, whose text layer is clean. The rules bound into it were read whole, and every
  quote was found verbatim in the text before it was written.
- **What it says.** A well for a rig drilling or exploring for an oil or gas well needs no permit on the statute's
  terms, "provided that the person holding the permit is responsible for drilling and operating the water well and the
  water well is located on the same lease or field associated with the drilling rig", though the District may require
  one under Section 36.117(d)(1) (Rule 5.2.C(1)). Every exempt well is registered before it is drilled (5.2.I, 6.1.A),
  and is no longer exempt once its water is used otherwise (5.2.H). A permitted well reports its water each year by
  March 15, and the Board may require monitoring devices on permitted wells, an hour meter among them (5.5). An Export
  Permit is required for water carried out by pipeline or canal (10.2), for at least three years or thirty once a
  conveyance system is begun, renewed every five (10.8), while de minimis amounts may go by fire truck, water truck or
  temporary hoses, and a retail public utility's small exports need no permit. Short-term water comes under a
  Temporary Production Permit for a set time and production amount (5.8), and a 180-day exemption, extendable, serves
  a rig drilling a District-permitted well (5.2.C(2)).
- **Frac water and production water, in the rules' own words.** "Drilling or exploration operations for an oil and gas
  well does not include hydraulic fracturing operations or secondary recovery operations" (5.2.C(1)). A well the
  exemptions do not reach is a "Non-exempt (permitted) well" (Rule 1.1), and no well is drilled or operated without a
  registration or permit unless Rule 5.2 exempts it (5.1). So frac water needs a permit, as in Sandy Land's, Upper
  Trinity's and Prairielands' rules, and so does water for secondary recovery, as in Gonzales County's: both YES.
- **What moved.** No golden parcel lies in the District, so the golden rows move only in the rules file's hash. 87
  districts are read, reaching 168 counties, and twenty answer frac water in their own words, reaching 47: Gillespie
  is new to both columns. The rules answer frac water, so no question is prepared, and the queue is as it was. The
  county coverage, the gap inventory and the freshness page are regenerated, and sixty-seven districts stay SILENT.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its seven quotes, frac and production
  water sharing one, against the held text where the text is on the machine, and the clause through the GCD layer's
  own name for the District, its frac and production answers among them. Gillespie County holds no drillers' report
  for rig or frac supply, so the oilfield supply wells line is silent at Fredericksburg, and the suite holds the block
  where it does reach the parcel: the oilfield lens's groundwater-district row.

## Blanco-Pedernales GCD's rules on oilfield water (2026-11-14)

Blanco-Pedernales Groundwater Conservation District (Blanco County in TCEQ's layer) was next by RRC wellbores after
Hill Country UWCD among the districts whose rules can be read, Hays Trinity's rules not being held and Comal Trinity's
only in part. Its entry was read from the rules published January 18, 2024, which the store holds, but the District's
rules page now posts rules adopted October 15, 2026, effective November 1, 2026, so those were fetched once on
2026-11-14, after the site's robots.txt, which allows them.

- **What was read.** The adopted rules (682,855 bytes, sha256 `019078e7…`), 90 pages whose text layer is clean, held
  now by the fetcher's name for their address. They were read whole for the seven questions, and every quote was found
  verbatim in the text before it was written.
- **What it says.** A well supplying a rig drilling or exploring under a Railroad Commission permit needs no Operating
  Permit where the permit holder drills and operates it on the rig's lease or field "or is in close proximity to the
  drilling rig", and it is permitted once it no longer supplies the rig alone (Rule 3.1.B(2)). "The District may not
  deny an application for a permit for any well used to supply water for hydrocarbon production activities" that meets
  its spacing, density and production rules (3.1.B(2)), and any well equipped to produce more than 25,000 gallons a
  day needs an Operating Permit whatever its use (3.1.A), so production water is YES, as in Bluebonnet's, Reeves
  County's and Mesa's rules. Every well in Blanco County is registered, a new one before it is drilled (Rule 3,
  3.3.C). A nonexempt well's withdrawals are measured, and an annual report of its monthly withdrawals is filed by
  January 31 (4.1.D). New in 2026, "an export permit must be obtained before exporting any groundwater" (3.6.A), each
  transportation facility, a water truck among them, metered and reported monthly with a fee set by Board resolution
  (3.6.F), for three years, or thirty once a conveyance system is begun (3.6.I). Operating Permits have no expiration
  date unless a special condition sets one (3.4.D(3)), and the only temporary terms are an application approved on a
  temporary basis for a production quantity the Board accepts (3.4.D(5)) and an exempt temporary well for a rig
  drilling a District-permitted well (3.1.B(4)).
- **Frac water.** The rules never name fracturing, so frac water is SILENT, and its question is a second letter,
  prepared and NOT SENT: the District's permit-register letter went on 2026-11-04, before its rules were read, without
  the question.
- **The entry.** It was read from the January 2024 rules, and it now says the 2026 rules replace them. Its export
  line, which recorded the absence of any export provision, now gives Rule 3.6 and keeps that absence as history, and
  the suite's check of it follows. Its notice threshold follows Rule 3.4.B's new line, 10,000,000 gallons a year where
  20,000,000 stood, and its two citations of Rule 5.1.D are put right as 3.4.D, where both publications hold them. Its
  other lines wait to be read again from the 2026 rules.
- **What moved.** Blanco County is new to the oilfield column: 88 districts are read, reaching 169 counties, and
  twenty answer frac water, reaching 47. The queue gains the District's question alone. The county coverage, the gap
  inventory and the freshness page are regenerated, and sixty-eight districts stay SILENT. No golden parcel lies in
  the District, so the golden rows move only in the rules file's hash.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where the text is on the machine, the entry's lines that follow the 2026 rules, and the clause through the GCD
  layer's own name for the District. Blanco County holds no drillers' report for rig or frac supply, so the oilfield
  supply wells line is silent at Johnson City, and the suite holds the block where it does reach the parcel: the
  oilfield lens's groundwater-district row.

## Trinity Glen Rose GCD's rules on oilfield water (2026-11-14)

Trinity Glen Rose Groundwater Conservation District (Bexar, Comal and Kendall in TCEQ's layer, all three reached
already) was next among the districts whose rules are held, though no RRC wellbore lies inside it. Its rules page
still posts the rules adopted October 16, 2025, the copy the store holds, which was read by its hash.

- **What was read.** The rules as adopted October 16, 2025 (639,021 bytes, sha256 `890ebaa8…`), whose text layer is
  clean, read whole for the seven questions, and every quote was found verbatim in the text before it was written.
- **What it says.** A well supplying a rig drilling or exploring for an oil or gas well under a Railroad Commission
  permit is outside the Chapter 5 permit requirements on the statute's terms (Rule 5.1(b)), though it is authorized to
  be drilled (4.2(a)) and registered (4.1(a), 5.1(h)), and the District may cancel the exemption once the well no
  longer serves the rig alone (5.1(f)). A new well the exemptions do not reach needs an operating permit (5.2(a)), but
  the rules' definition of a water well leaves out "any injection water source well regulated by the Railroad
  Commission of Texas" (Chapter 2(72)), so production water is CONDITIONAL, as in Rolling Plains' and Clear Fork's
  rules. A registered or permitted well able to produce more than 25,000 gallons a day, an exempt rig-supply well
  among them, is metered and reported each month (8.1). A transport permit is needed for a new arrangement or more
  water under an old one since March 2, 1997 (12.1, 12.2), and water an exempt well sends out of the District owes any
  production and export fees (5.1(g)). The only short-term provision is a 180-day exemption, extendable until the well
  is complete, for a rig drilling a District-permitted well (5.1(e)), and operating permits run three years at first
  and five once renewed (5.5(b)).
- **Frac water.** The rules never name fracturing, so frac water is SILENT. The District was sent no permit-register
  letter, so its question is a short letter of its own, prepared and NOT SENT.
- **The entry.** Its source named the District's home page and now names the document read, so the district table's
  row follows it. Its export line, which said the terms were not read, gives Chapter 12's. Its exemption threshold
  read 25,000 gallons a day, the statute's figure, which these rules use only to say which wells are metered: an
  exempt domestic or livestock well must be "incapable of producing more than 10,000 gallons of groundwater per day (7
  gallons per minute)" on a tract larger than 10 acres (5.1(a)), and the entry now says 10,000.
- **What moved.** Bexar, Comal and Kendall each count one district more, all three reached already: 89 districts are
  read, still reaching 169 counties, and twenty answer frac water, reaching 47. The queue gains the District's
  question alone. The county coverage, the gap inventory, the freshness page and the district table are regenerated,
  and sixty-nine districts stay SILENT. No golden parcel lies in the District, so the golden rows move only in the
  rules file's hash.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where the text is on the machine, the entry's threshold and export line, and the clause through the GCD layer's own
  name for the District. At Helotes, where Bexar County's rig-supply reports lie more than 5 miles off, the oilfield
  supply wells line still speaks and closes on the District's own rules.

## Southwestern Travis County GCD's rules on oilfield water (2026-11-14)

Southwestern Travis County Groundwater Conservation District (Travis County in TCEQ's layer, reached already) was the
last district with an entry whose rules are held, though no RRC wellbore lies inside it. Its entry was read on
2026-09-17 from its rules amended through September 10, 2025, effective October 1, 2025, and the copy held is that
rulebook as the District's file host served it then, with a version parameter on the address the entry names. The host
stopped answering the crawler within the hour, as the entry records, so it was not asked again.

- **What was read.** The held copy (740,727 bytes, sha256 `2371892e…`), 105 pages whose text layer is clean, read
  whole for the seven questions, and every quote was found verbatim in the text before it was written.
- **What it says.** A well supplying a rig drilling or exploring under a Railroad Commission permit needs no
  Production Authorization where the permit holder drills and operates it on the rig's lease or field "or is in close
  proximity to the drilling rig" (Rule 3.1(B)(4)), and "Wells described in this section of the Rules are Exempt Wells,
  provided that they are registered with the District" (3.1(B)). "The District shall not deny an application for an
  Operating Permit for any well used to supply water for hydrocarbon production activities" that meets its spacing,
  density and production rules (3.1(B)(4)), and every well the exemptions do not reach needs a Production
  Authorization (3.1(A)), so production water is YES, as in Blanco-Pedernales' rules. A well under an Operating Permit
  is metered and its readings reported each month, exported water metered apart (3.4(D)(6)). Water leaves the District
  only under an Operating Permit, never under a General Permit by Rule (3.5(B)(8), (D)(8)), and water an exempt well
  sends out owes any production and export fees (3.1(B)(9)(e)). Operating Permits run one year and are renewed
  (3.4(D)(3)), an existing well runs under a temporary Operating Permit while its application is completed (3.4(B)),
  and a rig drilling a District-authorized well has a 180-day exemption, extendable until the well is complete
  (3.1(B)(7)).
- **Frac water.** The rules never name fracturing, so frac water is SILENT, and its question is a second letter,
  prepared and NOT SENT: the District's permit-register letter went on 2026-11-04, before its rules were read, without
  the question.
- **What moved.** Travis County counts one district more, reached already: 90 districts are read, still reaching 169
  counties, and twenty answer frac water, reaching 47. The queue gains the District's question alone. The county
  coverage, the gap inventory and the freshness page are regenerated, and seventy districts stay SILENT. No golden
  parcel lies in the District, so the golden rows move only in the rules file's hash.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its six quotes against the held text
  where the text is on the machine, and the clause through the GCD layer's own name for the District. Travis County
  holds no drillers' report for rig or frac supply, so the oilfield supply wells line is silent at Bee Cave, and the
  suite holds the block where it does reach the parcel: the oilfield lens's groundwater-district row.

## Comal Trinity GCD's rules on oilfield water (2026-11-14)

Comal Trinity Groundwater Conservation District (Comal County in TCEQ's layer, reached already) posts its rules as
eleven chapters, each its own file on its rules page, and the store held only Chapter 1. Its site's robots.txt allows
the files, so the other ten were fetched once on 2026-11-14, with two earlier copies the page also links, and read.
Chapters 5 and 11, which hold every passage the block quotes, each revised October 19, 2020, are held now by the
fetcher's names. Chapter 8, the procedural rules, was revised November 9, 2026, and touches none of the seven
questions.

- **What it says.** The District issues no operating permit. "Written authorization must be obtained from the District
  before any well is drilled" (Rule 5.2(1)), and it serves as the well's registration (5.2(3)). A non-exempt well is
  metered and reports its use each quarter with a production fee (11.4, 11.5). The rig-supply well is exempt from "the
  District's production permit and fee" on the statute's terms (11.3(1)(c)(i)). The rules never name fracturing, water
  for producing an oil or gas well, export or a short-term permit, so those four questions are SILENT.
- **Frac water.** Its question is a second letter, prepared and NOT SENT: the District's permit-register letter went
  on 2026-11-04, before its rules were read, without the question, and its office replied on 2026-11-11 with a request
  for clarification.
- **What moved.** Comal County counts one district more, reached already: 91 districts are read, still reaching 169
  counties, and twenty answer frac water, reaching 47. The queue gains the District's question alone. The county
  coverage, the gap inventory and the freshness page are regenerated, and seventy-one districts stay SILENT. Every
  district with an entry has now been read but Hays Trinity, Lone Star, Red Sands and Duval County, whose rules cannot
  be reached, and Kimble County, waiting on its hearing of 2026-11-30. No golden parcel lies in the District, so the
  golden rows move only in the rules file's hash.
- **Checked.** The ETL suite holds the block's answers, rules, hash and date, its three quotes against the two
  chapters' held text where the text is on the machine, and the clause through the GCD layer's own name for the
  District. Comal County holds no drillers' report for rig or frac supply, so the oilfield supply wells line is silent
  at Bulverde, and the suite holds the block where it does reach the parcel: the oilfield lens's groundwater-district
  row.

## District fee schedules read by a person (2026-11-14)

The oilfield supply line names what a district charges on water taken out of it, from the fee schedule the district
publishes, so water sold off a tract for a frac job elsewhere is priced where a schedule states it. Twelve schedules
were scans, read by OCR and never published as a rate, and two were Word documents that could not be converted where
the store was built. Each was fetched once after its site's robots.txt, found byte for byte the file the store had
read, and read by a person, every figure kept with its page and the words it was read from
(data/water/district_fee_hand_read.yaml).

- **What moved for oilfield water.** Calhoun County, Refugio, Texana and Victoria County GCDs each charge "$67.12 per
  acre-foot transferred out of the District" under their resolutions of October 2024, and the oilfield supply line now
  says so. Water produced within a permit is charged $0.00, and production beyond it a surcharge of $20, $100 or $500
  an acre-foot, marked as a penalty and never as the price of water.
- **Production fees.** Kinney County's schedule charges $1.00 an acre-foot a year for agriculture, $0.25 at the CRP
  rate and $10.00 for all other uses, on what a permit authorizes whether pumped or not (Rule 7.01(C)); its export fee
  is "To be negotiated". Fayette County's 2014 schedule charges $0.20 an acre-foot for agriculture and $1.00 to $10.00
  for other uses, and a minimum of $0.025 per 1,000 gallons on water transported out of the county, kept apart as a
  floor and not a rate. Colorado County's charges $0 for production.
- **No figure.** Hemphill County's order for fiscal year 2025-2026 leaves its export rate a blank line, and its three
  earlier orders (2.605 cents, "$0.20 cents" and 20.6 cents per thousand gallons) are kept as what was charged before
  and never stand in front of it. Clearwater's scan is a rule-change resolution with no figure.
- **What moved in the store and the matrix.** 18 districts' schedules state a rate priced by volume, where 12 did,
  reaching 26 counties where 20 did, and no county is left whose schedule only OCR has read. The golden rows move in
  the schedule store's hash alone.

## Kinney County GCD's ceiling is on its water use fee (2026-11-14)

The oilfield supply line said Kinney County GCD's rules "cap a fee at $1.00 per acre-foot, $10.00 per acre foot on
water transported out of the district". The rules fee store read the ceiling's basis from the words around it, and the
words "F) Export Fees" follow the figures, so the language gave export, and the hand reading kept beside it said the
same. It is not: Rule 7.01(E) of the rules adopted December 16, 2025 is headed "Limit on Water Use Fees" and caps the
water use fee "Pursuant to the District Act", Rule 7.01(C) charges that fee on "the total annual production authorized
in the permit whether pumped or not pumped", and 7.01(F), which begins after the figures, sends the export fee to
Board resolution. The District's fee schedule, read by a person the same day, charges its use fees at $1.00 and $10.00
an acre-foot a year and says its export fee is "To be negotiated". The hand reading in build_district_fees.py now sets
the basis to production and says why, the store's Kinney record and its counts by basis follow for that district
alone, and the oilfield supply line says nothing of an export charge for Kinney County. Mid-East Texas GCD's ceiling,
whose passage carries both kinds of words, is the suite's example of a cap in its place.

## Martin County's work resumed: the guides and this page say so (2026-11-14)

Ethan unpaused Martin County for the proof of concept once the statewide layers he set as the bar were on `main` (#112,
2026-11-11), and Permian Basin UWCD's rules were read on 2026-11-13. Several places still said the work was paused.

- **The knowledge pack's guides.** `01-start-here.md` said "Martin County work is paused", and the guardrails guide
  "Martin County is paused: no further Martin processing until Ethan says otherwise". Both now say the work resumed for
  the proof of concept on 2026-11-11 and the title tracer stays paused. The land-records guide's paragraph on the
  delivered Martin archive, and the status guide's "paused 2026-10-25" against it, are about the archive and stay.
- **This page.** The two decision rows of rounds 1 and 2 keep what was decided then, each with what came later. Step
  12's line says the title tracer is what stays paused. The golden table's Stanton row, and the golden fixture's own
  description of the parcel, no longer say its district's rules are unread.
- **The presentation.** Its default oilfield region still leaves Martin County out. It was left out while the work was
  paused, and whether a presentation carries it now is Ethan's to say: the region's comments, its test's label and this
  page's line on the default region now say so, and nothing the presentation does has changed. `ACRE_PRESENT_REGION`
  sets the counties either way.

## Thirty modules more under the type check (2026-11-14)

- **What came off the list.** Of the 125 files on `platform/pyright_pending.txt`, 30 are clean now and off it, which
  holds 95 files with 948 errors. Twenty-two had one error each: sixteen in `platform/bulk` (`build_buildings`,
  `build_county_bounds`, `build_designstorm`, `build_district_registry`, `build_spc_severe`, `build_water_districts`,
  `build_wug_areas`, `build_zoning`, `fetch_district_rules`, `geology_bulk`, `ordinance_probe`, `polytree`,
  `traffic_bulk`, `twdb_wells_bulk`, `wellstatus_bulk`, `zoning_bulk`) and six in `platform/etl` (`lead_clusters`,
  `market_import`, `order_reader`, `pricecard`, `regrid_pull`, `stratmap_convert`). Eight water builders had two each
  (`build_dfc_reports`, `build_district_well_registers`, `build_entity_pumpage`, `build_evaporation`,
  `build_gwdb_chemistry`, `build_pws_lcr`, `build_sso`, `gwdb_bulk`). No refresh job runs any of the thirty (runner
  parity reaches no source from them), and no store moves.
- **Two were faults.** `twdb_wells_bulk`'s closing reconcile line subtracted from the service's own count when the
  service had given none (its count query answers None when it fails), a TypeError in place of the line: the line now
  says what was pulled and no comparison. `build_water_districts` read a viewer sublayer's statistics when they were
  neither cached nor fetched (downloads off), an AttributeError: it stops now in its own words, nothing written, as it
  does for a sublayer it cannot name.
- **The rest say what the code rests on.** COUNT(*)'s and max()'s one row, read once; a segment's four coordinates
  spelled out in the call that takes seven; the first grid's header held present once a grid is read; the retrieval
  stamp declared as possibly absent; a tornado track's end kept only with both its coordinates, as the line before it
  already made sure; the polygon tree present whenever it is available; a MultiPolygon tested by its class; a held
  record present once its document has been picked; the overlays present when the collapse layer is; `urllib.error`
  imported, not reached through `urllib.request`; shapely's two imports tested together; the nearest-station list
  declared a list; SciPy's `cKDTree`, which its stubs leave out of `scipy.spatial`, imported under a type comment in
  two modules; a city list without None before the sort; numpy named for the checker alone; a price read once; an
  order's count of thin pages absent only when its pages are; a card with no tier given no provenance line, as before;
  a parcel's pieces computed once; a Mercator source's gross acres declared the number they are; the joint-planning
  page held read once its block has run; a register's report number read only where one is printed; the pumpage
  viewer's year key taking the county report's county, under a type comment, and a set difference that takes the row's
  own names; an evaporation year's series, every one present; a GWDB county no longer sharing its name with a dict; a
  missing and an empty sample date read alike; and a sewer overflow's missing cause falling to the unstated class, as
  before.
- **Checked.** The type check over every module, with the list pruned by `sh platform/pyright.sh --prune`; the ETL
  suite and the map build suite, which run `stratmap_convert`, `regrid_pull` and the others.

## Twenty-two modules more under the type check (2026-11-14)

- **What came off the list.** Of the 95 files #374 left on `platform/pyright_pending.txt`, 22 are clean now and off
  it, which holds 73 files with 891 errors. Eighteen are in `platform/bulk` (`build_fhfa_hpi`,
  `build_gw_levels_county`, `build_roads_osm`, `build_usgs_gwlevels`, `buildings_bulk`, `city_bulk`,
  `designations_bulk`, `fuels_bulk`, `oil_counties`, `read_dfc_county_tables`, `schools_bulk`, `sdwa_archive`,
  `slope_bulk`, `spotcheck`, `streams_bulk`, `terrain_bulk`, `wetlands_bulk`, `zonal_slope_bulk`), three in
  `platform/etl` (`industrial_sensitivity`, `pacs_layout`, `purge_licensed`), and the last is the tenancy suite
  (`test_tenancy`). They held 57 errors, two to four each. No refresh job runs any of them (runner parity reaches no
  source from them), and no store moves.
- **Seven paths that raised a TypeError, none of them taken by a caller today.** `fuels_bulk`'s and `slope_bulk`'s
  `fetch()`, given neither a county box nor an Albers tile, says so (every call gives it a tile). `terrain_bulk` gives
  a parcel with a longitude and no latitude no slope points, as it gives one with neither. `sdwa_archive` stops on an
  archive member with no rows at all, as it stops on one without its key column. `build_gw_levels_county` stops on a
  levels store with no dated measurement, as it stops on a missing one. `pacs_layout` stops when the layout is given
  neither as a spreadsheet nor as a PDF, where openpyxl raised. And `build_usgs_gwlevels`'s retry loop has a failure
  to raise even when it made no attempt.
- **The rest say what the code rests on.** The FHFA sheet's Year cell, a number in every Texas row, read under a type
  comment; a way with no highway tag looked up by the empty name, which takes the default speed as None did; a
  school's score and a USGS well measurement's value, when missing, read as the empty string, which the same except
  clause catches; the marker audit's readers, row functions and score functions alike, held in one list, and its
  phrase reader taking any value, as it always read None as empty; rasterio's `Window`, whose constructor attrs makes
  at run time, called under a type comment as `cropland.py`'s two calls are; max()'s and COUNT(*)'s one row read once,
  in two modules and the tenancy suite; SciPy's `cKDTree` imported under a type comment, as in #374; a parcel's
  building record holding a source name beside its counts; the city tree's absence taken as its geometries' too, as
  both are made together; a city's name read once where the set already kept only named cities; the nearest lists in
  four modules declared lists; the LCRA hits' empty-tuple default named in its signature; a county's well tally
  declared a dict of a count and two Counters; the DFC table reader's county names declared the dict `county_names()`
  gives, which its readers already looked up with `get()`; a waterbody page's reply read as present once its features
  are; `pyogrio.raw` imported by name; a sensitivity run's kept baseline taken by value, and its perturbed composite
  declared a number, since every record it keeps has its freight score; and a synthetic record allowed the missing
  sub-score it is given.
- **Checked.** The type check over every module, with the list pruned by `sh platform/pyright.sh --prune`; the ETL
  suite, which imports seventeen of the 22; the tenancy suite; and an import of each of the other four
  (`build_fhfa_hpi`, `build_gw_levels_county`, `oil_counties`, `zonal_slope_bulk`).

## Fifteen modules more under the type check (2026-11-14)

- **What came off the list.** Of the 73 files #375 left on `platform/pyright_pending.txt`, 15 are clean now and off
  it, which holds 58 files with 827 errors. Twelve are in `platform/bulk` (`build_ccn`, `build_impaired`,
  `build_overlays`, `build_pws_compliance`, `build_pws_enforcement`, `build_pws_source_wells`, `build_ters`,
  `build_unique_sites`, `county_audit`, `energy_bulk`, `fiber_bulk`, `roll_diff`), two in `platform/etl`
  (`calibration_packet`, `export_energy_leads`), and the last is the portal's browser smoke (`smoke_portal`). They
  held 64 errors, three to five each. No refresh job runs any of them (runner parity reaches no source from them), and
  no store moves.
- **Two needed no edit of their own.** `build_pws_compliance` and `build_pws_enforcement` held only calls of the SDWA
  archive's date reader with a value that may be None. `sdwa_archive.mdy()` always read None as no date, and its
  signature now says so.
- **One crash is a failed check now.** The portal smoke's calendar-feed check opened whatever the page answered, so a
  page that answered with an error crashed the smoke. The check now fails in its own words instead.
- **The rest say what the code rests on.** pyshp's records asserted to hold their shape and their attributes, as every
  record it reads does, and a shape's GeoJSON read as a plain dict; a simplified stream's parts read through
  `getattr`, as `hasattr` tested them, and a polygon asserted a Polygon once a MultiPolygon has given its largest
  part; a TERS table's title asserted matched, as its caller has matched it, a held line's numbers read only where a
  line is held, and a title's match read once; a reservoir site row with no name stopping the build, which the name
  check before the loop already rules out; the nearest lists in two modules declared lists; the fiber layer declared
  the pair of features and FIPS code it returns; an older roll's match tested itself where `is_new` stood for it, and
  a parcel's counts given room for the share beside them; a water system's record declared a dict; a county's distance
  read where the county has a shape, a parcel on the twin grid needing both coordinates, as on the first pass, and a
  share's wanted value allowed any value; a queue entry and an energy lead with no phase or angle looked up by the
  empty name; STRtree given its points as an array, as `highway_bulk` gives its segments; cadio's module spec asserted
  present, as the file is the package's own; and the smoke's missing Node or Chromium named by the empty string, which
  skips as None did.
- **Checked.** The type check over every module, with the list pruned by `sh platform/pyright.sh --prune`; the ETL
  suite, which imports eight of the fifteen and the SDWA reader; the portal smoke; and an import of each of the other
  six (`build_ccn`, `build_overlays`, `build_pws_compliance`, `build_pws_enforcement`, `calibration_packet`,
  `county_audit`).

## Eight modules more under the type check (2026-11-14)

- **What came off the list.** Of the 58 files #376 left on `platform/pyright_pending.txt`, 8 are clean now and off it,
  which holds 50 files with 770 errors. Seven are in `platform/bulk` (`acreage_audit`, `build_fiber`,
  `build_gam_grids`, `build_lake_bands`, `precision_audit`, `rrc_infra_bulk`, `value_screen`) and one in
  `platform/etl` (`export_scored`). They held 57 errors, three to nine each. No refresh job runs any of them (runner
  parity reaches no source from them), and no store moves.
- **One path that raised.** `value_screen` looked up a parcel with a latitude and no longitude in the overlays, and
  `hits()` raised a TypeError on it; that parcel now has no point to look up, as one with no latitude has none.
- **The rest say what the code rests on.** pyshp's records asserted to hold their attributes and their shape, as every
  record it reads does, in three modules, and a shape's GeoJSON read as a plain dict; a 2-D file's points unpacked as
  pairs under a type comment; a holding company's tally declared, and `pyogrio.raw` imported by name; a paging reply
  read as present once its features are, the pipeline segments handed to STRtree as an array, and the nearest lists
  declared lists; a layer's features declared the pairs of properties and geometry that `source_features()` already
  says they are, and the repaired polygons given to STRtree under a type comment; an archive's row and a parcel's row
  declared dicts; cadio's module spec asserted present; and a row with no license looked up by the empty name, which
  takes the unknown code as None did.
- **Checked.** The type check over every module, with the list pruned by `sh platform/pyright.sh --prune`; the ETL
  suite, which imports six of the eight; the map build suite, which imports `acreage_audit`; and an import of
  `build_lake_bands`.

## Eight modules more under the type check, the map suite among them (2026-11-14)

- **What came off the list.** Of the 50 files #377 left on `platform/pyright_pending.txt`, 8 are clean now and off it,
  which holds 42 files with 604 errors. All eight are in `platform/bulk`: `build_gam_properties`,
  `build_gam_county_properties`, `build_grid_upgrades`, `build_storm_surge`, `explain_parcel`, `large_tracts`,
  `vet_leads` and the map build suite, `test_tx_map`. They held 166 errors, five to 47 each. No refresh job runs any
  of them (runner parity reaches no source from them), and no store moves.
- **One stop that is new.** `build_grid_upgrades` now stops on a TPIT sheet that lacks one of the eleven columns it
  reads, and names the column's heading. Before, a row that read the missing column raised a TypeError, and a sheet
  whose rows never reached that column was read without it.
- **The rest say what the code rests on.** In the GAM builders, the number reader takes a missing value as no number,
  as `float()` of it always answered; a long file reads its base roles and a wide one its plans (`column_plan` gives
  no third layout); and an archive's row and the county join's tally are declared dicts. In `large_tracts`, pyshp's
  records are read as present (it gives a deleted one back as None only when asked to, with `deleted_as_None`), and so
  is a shape (none is withheld without a bounding box); `Writer.field` is called under a type comment
  (`functools.wraps` hides that it binds self); and a value that is no number is passed over, as it was, under a type
  comment, there and in the TPIT voltage. `explain_parcel` and `vet_leads` assert that a county file's record is an
  object of fields, as every reader of it takes it. `build_storm_surge` calls rasterio's `Window` under the type
  comment the repository uses elsewhere, asserts the array `rasterize` gives back and the leveed cells the first
  category sets, and reads the dilated mask as the booleans it is. The map suite asserts a geometry present where each
  check after it reads it, takes a value a function may not give as a failed check rather than a crash, and imports
  math as `_math` in its projection helper, the name `_m` holding acres there.
- **Checked.** The type check over every module, with the list pruned by `sh platform/pyright.sh --prune`; the ETL
  suite, which imports five of the eight and reads the GAM properties of a long and a wide file; the map build suite,
  the eighth; and an import of `large_tracts` and `vet_leads`, which no suite imports. The GAM reader's output on a
  long LPF file, a long BCF file and a wide file is the same as before the change.

## Brewster County GCD's and Medina County GCD's registers, and what follows a list's total (2026-11-14)

The check-in of 2026-11-14 brought two permit lists (step 55's record). Read through the register importer's fourth
version, Brewster County GCD's came out wrong in two ways, and the store it gave was not kept.

- **The importer's fifth version** (`district-permit-register-5`).
  - Brewster County GCD's holder column is headed "Permitee". The drop list took the word with two t's only, so the
    column was ignored rather than dropped by name: no value of it reached a store, but the store did not list it
    among the columns dropped. It is dropped by name now, spelled either way.
  - Below its own total, a formula that adds the permit rows above it, the sheet keeps its working: a figure in
    gallons and, beside it, the same in acre-feet. The fourth version read that acre-feet cell as a fifteenth permit
    with no use or aquifer, so it found the sheet's total leaving one permit out and stated no sum of its own. A total
    whose formula adds the rows above it now closes the list: a row below it that carries no label is counted
    (`rows_below_the_sheet_total`) and read no further, and one that carries a use, county, aquifer, status, end date
    or kind is still a permit.
  - The six registers held were imported again under it and are as they were but for the version and the new count,
    which is none in each. Lost Pines GCD's producer sheets have a reader of their own and do not move.
- **Brewster County GCD** (`frac24` n=12, received 2026-11-14). The workbook, "Permits and Groundwater Production in
  Brewster County 26", has four sheets. "Production and Fees", under the title "Groundwater Production in Brewster
  County", lists the permits a row each: the permit number and permittee (dropped), the permitted amount in acre-feet,
  the aquifer, the surface acreage, the current production fee per acre-foot, the use and the permit term, then each
  year's production in acre-feet and payment from 2011, in columns to 2029. "Yearly Production" holds production by
  permit from 2006 to 2025, "Production list" a permit's year a row, and "production by aquifer" the District's own
  sums by aquifer and year.
  - The register is read from "Production and Fees", its header in the sheet's third row: 14 permits with a volume
    allow 1,754 acre-feet a year, the sum the sheet's own total gives, adding all 14. Brewster County is taken for the
    whole list (`--county-for-all`) on the sheet's own title.
  - By use, the 9 municipal permits ("Municipal" and "Commercial/Municipal", as the District writes them) allow 1,077
    acre-feet a year, and the 3 industrial and 2 irrigation permits are held back together, 677 between the 5. By
    aquifer, the 8 in the Igneous allow 658, and the 5 whose aquifer is written "Unconfirmed Minor" or "Non- Specified
    Aquifer", which do not read as aquifer names, are held back with the one in the Marathon, 1,096 between the 6. The
    median permit is 50 to 100 acre-feet a year, and 6 allow 100 to 500. 13 of the 14 are written as perpetual.
  - Of the 19 rows read, 4 carry no volume (the sheet's second header row, a permit with no amount and two rows that
    total the production columns) and one a zero.
  - Its production by permit has no route yet, like the other districts' production by well, and the fee column, each
    permit's, is not read: a plan round decides both. Its answer on item 3 is quoted, dated, in the District's
    oilfield block.
- **Medina County GCD** (`registers` n=42, received 2026-11-13). Two files, sent twice that day (step 55's record).
  - "Open Records Request 20261104 - Part 1 Permit Register.xlsx" holds a permit a row, 151 rows, with its use class,
    county, aquifer, permitted annual volume, unit, permit status and term, after a first column that numbers the rows
    1 to 151. The volume column's header states no unit and the Unit column says "Acre-feet per year" on every row, so
    it is read in acre-feet a year (`--unit af`). Every row is in Medina County, every status reads "Active - End of
    2024", which does not read as a status class, and every term "Ongoing".
  - 151 permits allow 66,064 acre-feet a year. By use, the 133 irrigation permits allow 51,467, the 10 industrial
    10,763 and the 8 municipal 3,834. By aquifer, the 112 in the Leona Gravel allow 36,335, the 17 in the Trinity
    15,206 and the 22 in the Carrizo-Wilcox 14,523. The median permit is 100 to 500 acre-feet a year, and 13 allow
    1,000 to 5,000. No permit names the Edwards.
  - "Open Records Request 20261104.pdf" is a five-page scan from the District's copier, with a text layer: a page a
    year from 2024 back to 2020, each with a line for each of the three aquifers and the year's total pumped. It is
    the first production record to come summed by aquifer, at the District's own level, rather than by well. Like the
    others it has no route yet, and its figures are not read here. The office wrote that the District "generally
    provides such data upon request" and is "working on making the data available for pull online".
- **Checked.** The two new stores were audited from their lists as the held ones were: no sum either states gives a
  permit's volume back with the others. The ETL suite holds the importer on made-up lists: a holder column spelled
  "Permitee" dropped by name; a total whose formula adds the five permits above it, with two rows of working below it
  left out and a sixth permit written below it with its labels still read; and a total at the top of a sheet, which
  closes nothing. It holds the two stores to their counts and sums, the two replies in their logs, the attachments
  table and the queue, and Brewster's answer quoted in its clause. #274's, #303's and #319's checks are restated for
  the fifth version and the nine stores.
- **Not changed.** No row reads a register store yet, and no golden row moves.

## Four builders and the DSL-2 suite more under the type check (2026-11-14)

- **What came off the list.** Of the 42 files #378 left on `platform/pyright_pending.txt`, 5 are clean now and off it,
  which holds 37 files with 413 errors. Four are builders in `platform/bulk` (`build_generators`, `build_power_queue`,
  `build_municipal_intake`, `build_pws_facilities`) and one is the develop-score DSL-2 suite
  (`platform/etl/test_dsl2.py`). They held 191 errors, 30 to 50 each, nearly all on a tally or a set of fields whose
  values the checker read as one type. No refresh job runs any of them (runner parity reaches no source from them),
  and no store moves.
- **One stop that is new.** `build_generators` now stops on an EIA-860 plant file whose name carries no year, and
  names the file. Before, reading the year from a name without one raised an AttributeError.
- **The rest say what the code rests on.** Five tallies are declared the defaultdicts they are: a plant's megawatts,
  counts, years and technology tables; a county's queued megawatts, counts, fuels and largest project; a survey
  number's years of intake months, sums and sets; a water system's facility counters, sellers and flag; and a county's
  system counts beside a counter. The DSL-2 suite's parcel fields are declared a dict, and a Denton location score the
  scorer may not give reads as a failed check rather than a crash.
- **Checked.** The type check over every module, with the list pruned by `sh platform/pyright.sh --prune`; the ETL
  suite, which imports three of the builders; the DSL-2 suite itself; and an import of `build_generators`, which no
  suite imports.

## The groundwater line reads the districts' own permit registers (2026-11-14)

Nine districts' permit registers are held, each the District's answer to a records request, and no row read them,
though the requests' stated purpose was to say how much groundwater is already permitted from the aquifer under the
land.

- **What the line says.** `permitregisters.py` finds the store for the parcel's district (the GCD layer's short name,
  joined to the store's district by `gcdnames.match`) and the groundwater line adds, after the District's own
  production: the date the register was received, the permits with a volume and what they allow in acre-feet a year
  (or the sheet's own total and what it adds, or that no total is stated and why), then by aquifer and by use the
  groups the store states a sum for, largest first and at most four, with how many permits the store holds back
  together. It closes: what the permits allow, not what was pumped and not this parcel's water; aggregates only, no
  holder named.
- **Only what the store states.** Every figure in the clause is one the store states, and the store states no sum over
  fewer than three permits and none that with the others gives a permit back, so the clause gives none back either. A
  group whose label the store did not keep as spelled (`(not spelled here)`, `unstated`) is not named.
- **Two stores of their own kind.** Lost Pines GCD's producer sheets give the latest year's printed permit and pumped
  totals, and how many producer rows the printed pumped total adds. Plum Creek CD's list is of permitted wells, a row
  a well, and the clause says wells.
- **Checked.** The ETL suite holds the clause for Medina County GCD, Brewster County GCD, Plum Creek CD and Lost Pines
  GCD, and every number each of the nine clauses states to one its store states; a district with no register, and a
  parcel with no district, add nothing; and on the groundwater line the clause follows the District's own production.
  No golden row moves: no golden parcel sits in one of the nine districts, and the golden rows do not record the
  groundwater line.
