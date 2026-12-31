# QA: the separate readers, the driver's cases and the clock

These scripts check the platform's outputs against their sources, apart from the code that built them. The platform
imports nothing from here, and nothing here writes a store. They came into the repository in oilfield-water round 5,
step 43, from the scratchpads of rounds 3 and 4, so that a fresh session can repeat each check.

They keep the oilfield work's rules:
- each reads only the columns it needs, and none reads or prints an operator, lease, well, supplier, trade or ingredient
  name;
- certificate checks stay on, and a host that refuses is reported, never worked around;
- run from the repository root.

## The golden rows, re-read at source

When `python3 platform/etl/goldenparcels.py --check` lists a row as stale (a store it reads was refreshed), re-read the row
at its source. Rewrite the facts with `goldenparcels.py --write` only when every figure agrees. The one exception, since
round 7, step 62: a figure that differs from its source only because a store rounds a position more coarsely than the
source gives it, at a ring's edge, is written as the row gives it with the difference stated in the fact's `differs`
note (three such, each under a metre). Each reader takes the golden file (`platform/etl/golden/oilfield_parcels.json`) for
the parcel records, and writes what it read to `OUT.json`.

**What the readers read again** (`golden_coverage.py`, 2026-12-13). A reader agrees where every phrase it wrote is in
the row. That does not say every hand-checked fact of the row was read again: the usable-water rows had two readers
that agreed on all eight rows and wrote 18 of their 124 checked facts. `python3 platform/qa/golden_coverage.py
GOLDEN.json OUT.json [OUT.json ...]` takes the readers' own results and lists each checked fact that lies inside no
phrase a reader found in its row; a fact of several clauses is read where each clause is. So a reader writes a clause
whole, in the row's words, and not a figure out of it. On 2026-12-13 twenty-four readers could reach their sources,
or fetch again the very documents their stores had read, and were run on the golden file as committed. Ten of them
were given the row's words that day (`casing_check.py`, `viewer_check.py` and `orphan_golden_check.py`, which had
printed what they measured for a person to compare, and `seismicity_check.py`, `sra_check.py`, `wellbores_check.py`,
`disposal_uic_check.py`, `glo_rates_check.py`, `glo_bids_check.py` and `ul_check.py`), two an ending or an aside
they had left off (`swd_screen_check.py`, `daily_injection_check.py`). After that:

| Row | Checked facts read again | Readers |
|---|---|---|
| `brackish_band` | 13 of 13 | `brackish_check.py`, `brackish_zones_check.py` |
| `carbon_storage` | 17 of 17 | `class_vi_check.py` |
| `commercial_waste_sites` | 32 of 32 | `waste_sites_check.py` |
| `daily_injection` | 18 of 18 | `daily_injection_check.py` |
| `disposal_wells` | 25 of 25 | `viewer_check.py`, `disposal_uic_check.py` |
| `enhanced_recovery` | 40 of 40 | `recovery_check.py` |
| `h8_spills` | 20 of 20 | `h8_check.py` |
| `oil_gas_wellbores` | 9 of 9 | `wellbores_check.py` |
| `oilfield_violations` | 21 of 21 | `violations_check.py` |
| `orphan_wells` | 8 of 8 | `orphan_golden_check.py` |
| `salinity_trend` | 12 of 12 | `salinity_check.py` |
| `seismic_response_area` | 3 of 3 | `sra_check.py` |
| `seismicity` | 12 of 12 | `seismicity_check.py` |
| `shaking` | 50 of 50 | `shakemap_check.py` |
| `state_easement_rates` | 104 of 104 | `glo_rates_check.py` |
| `state_lease_bids` | 15 of 15 | `glo_bids_check.py` |
| `storage_brine` | 18 of 18 | `storage_check.py` |
| `swd_screen` | 7 of 7 | `swd_screen_check.py`, `seismicity_check.py` |
| `ul_surface` | 33 of 33 | `ul_check.py` |
| `ul_water` | 35 of 35 | `ul_check.py` |
| `usable_water_bound` | 116 of 124 | `casing_check.py`, `casing_depths_check.py`, `usable_water_check.py` |

The eight usable-water facts not read are the eight that RRC's file of 12-12 moves: the store is on the file of 11-07,
and its rebuild is held ("A store rebuilt by hand", below); on the store's own file all 124 are read. The other
thirteen kinds of row, 380 checked facts, were not asked that day. Six wait for the wells store's rebuild, which
waits for FracFocus's download: their readers need FracFocus itself, or RRC files (the Full Wellbore file, the W-10
and G-10 files, the drilling permit master) that are read again together when those stores are rebuilt. Two need a
download held back (USGS's fact sheets and unit outlines, the produced waters database), and five a host that was
down, held or out of reach (TCEQ, TWDB's services). Each is counted when its source is next read. Three readers
still print what they measure for a person to compare: `fracfocus_check.py`, `rrc_loc_check.py` and `sdr_check.py`.

A document a store read can be fetched again for its reader, by the builder's own route and building nothing, where
the site's robots.txt allows the route. A download note is the fetch's own record, so a file fetched again agrees
with its note whatever it holds: `glo_rates_check.py` and `glo_bids_check.py` therefore say, before any row, whether
what they hold is what the store read, by the sha256 and size the store's meta records (`qa_common.same_documents`),
and where it is not, that a row that differs may differ by the document. `ul_check.py` says it of University Lands'
schedule and its two stores, and `h8_check.py` of RRC's eighteen workbooks, by sha256 alone where a store records no
size. `brackish_check.py` and `brackish_zones_check.py` say the same of TWDB's releases, whose stores record no
hash: by the date stamped on the shapefile inside each zip, as the builder takes it, and by the name TWDB gives each
release of the database. So were read on 2026-12-13 the GLO's easement application and its ten Tabulations of Bids
and University Lands' schedule, each the file its store read on 2026-11-10; RRC's H-8 workbooks, the eighteen the
store read on 2026-11-09; and TWDB's BRACS downloads, the GIS release stamped 2026-10-28 and the Access database of
2025-01-27, the two the stores name.

An input the store does not name is held to the store that does. The H-8 store names its workbooks and not the
production dump it placed leases by, so `h8_check.py` holds its dump to the one the wells store names. On
2026-12-13 it read RRC's dump of 2026-11-27 where the stores had read the one of 2026-10-27, said so before any
row, and agreed on all eight rows.

The readers of files that were never lost say it too, since 2026-12-13, each from its store's own record of what
it read (`store_read()` in each, the held file taken by `qa_common.held_file`):

| Reader | What it holds | The store's record |
|---|---|---|
| `usable_water_check.py`, `casing_depths_check.py` | RRC's Full Wellbore file | the protection depths' `file` |
| `violations_check.py` | the violations file and the Full Wellbore file | its store's `file` and `wellbore` |
| `orphan_golden_check.py` | RRC's orphan-list zip | the orphan store's `download_sha256` and `download_bytes` |
| `class_vi_check.py` | the Class VI tracker and each fact sheet | the store's `tracker`, each project's `fact_sheet` |
| `salinity_check.py` | TWDB's GWDB download | the salinity store's `gwdb`, a sha256 with no size |

The violations reader joins its wells to their positions through the Full Wellbore file, and each fact sheet is a
noticed project's. One file held where the store read another is said by the two hashes. On 2026-12-13 the two
readers of the protection depths said it: they hold RRC's file of 12-12, and the store read the file of 11-07 ("A
store rebuilt by hand", below). The other four held what their stores read.

**Earthquakes, as of the read (round 10, step 85).** ComCat posts events minutes to hours after their origin and revises
old ones, so a re-read hours after a build used to find events the store could not have held, and the merge rule held
the pull request back (Orla on 2026-11-02, Stanton on 2026-11-03). The store now records when it was read, and
`seismicity_check.py` reads ComCat as of then: re-read whenever, and treat what it lists under `after_read` as a note for
the batch's entry, not a difference. A store without `read_at` (built before round 10) is read as ComCat is now, as before.

A reader holds its phrases to the row text the golden file keeps, which is the text as last written, not the row as the
refreshed stores now render it. When a row's words moved, run the reader on a copy of the golden file whose `lines` hold
the rows as rendered now (`goldenparcels.render()` over the parcel records), and keep that run's result: on 2026-11-02 the
readers run on the golden file itself matched the old TexNet rows and never read the months new to them (round 9,
step 81).

| Row | Reader | What it reads | Run |
|---|---|---|---|
| `oilfield_supply_wells` | `sdr_check.py` | TWDB's WellReports layer within 5 mi of each parcel; `WellLevels.txt` and `WellTest.txt` in TWDB's `SDRDownload.zip` (the table with names is never opened) | `python3 platform/qa/sdr_check.py platform/etl/golden/oilfield_parcels.json data/sdr/raw/SDRDownload.zip OUT.json` |
| `usable_water_bound` | `casing_check.py` | RRC's GIS viewer surface points (layers 9, then 1) and RRC-Wellbore Casing (`u9m4-xnh6`), live | `python3 platform/qa/casing_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `usable_water_bound` (each cased well against its protection depth) | `casing_depths_check.py` | `casing_check.py`'s wells, live, and WBFRESH in RRC's Full Wellbore file, as held or downloaded that day (below) | below |
| `usable_water_bound` (the protection letters, the H-15 reports and the plugging records) | `usable_water_check.py` | RRC's Full Wellbore file, as held or downloaded that day, and where RRC maps each bore, live: layer 9 of its GIS viewer and its bottom locations (`uumf-5r4y`) (below) | below |
| `disposal_wells` | `viewer_check.py` | RRC's GIS viewer, layers 4 (injection/disposal) and 3 (commercial disposal), by envelope | `python3 platform/qa/viewer_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `disposal_wells` (the UIC clause) | `disposal_uic_check.py` | RRC's UIC well location table (`givw-z9t4`) and H-10 reports (`qq2j-f2zm`), live, over the row's own window (below) | below |
| `frac_activity` | `fracfocus_check.py` | FracFocus's `DisclosureList_1.csv` and `WaterSource_1.csv` in the zip; the county polygons; RRC's casing store, for the jobs placed by API number, and since round 5 RRC's GIS viewer (layers 9 and 1) and bottom locations (`uumf-5r4y`) read live for the wells that store lacks | `python3 platform/qa/fracfocus_check.py data/water/raw/fracfocus/FracFocusCSV.zip data/boundaries/tx_counties.geojson data/water/surface_casing.json.gz PLACED.json` |
| `frac_activity` (the jobs placed by API number) | `rrc_loc_check.py` | the jobs in `PLACED.json` against RRC's GIS viewer (layer 9) and RRC-Well Bottom Location (`uumf-5r4y`) | `python3 platform/qa/rrc_loc_check.py PLACED.json` |
| `orphan_wells` | `orphan_golden_check.py` | RRC's orphan-list zip, read as sheet XML, the name columns never touched; RRC's bottom spots (`uumf-5r4y`) and W-3 records (`wfzn-9fje`); since round 5, RRC's GIS viewer (layers 9 and 1) read live for the wells the list gives no position, kept within a mile of a county they name | `python3 platform/qa/orphan_golden_check.py data/water/raw/rrc_orphan/<zip> platform/etl/golden/oilfield_parcels.json OUT.json` |
| `seismicity`, and the earthquake clause of `swd_screen` | `seismicity_check.py` | USGS ComCat's FDSN event service: every earthquake within 25 km (1900 to the day after the row's read), and those of M3 or more within 100 km; each answer held to ComCat's own count of the same query. Since round 10, step 85, read as of the store's `read_at`: every event ComCat updated since (`updatedafter`, deleted ones included, within 110 km) is set aside if the store lacks it, or taken as the store holds it, and listed under `after_read`, never counted as a difference. `--self-test` runs the split on made-up events (in `checks.sh`) | `python3 platform/qa/seismicity_check.py platform/etl/golden/oilfield_parcels.json OUT.json` (`--store PATH` when the rows were rendered from another copy) |
| `oil_gas_wellbores` | `wellbores_check.py` | RRC's bottom locations (`uumf-5r4y`), W-3 plugging (`wfzn-9fje`) and casing (`u9m4-xnh6`) on the Texas Open Data Portal, live, by `qa_wells.py` | `python3 platform/qa/wellbores_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `swd_screen` | `swd_screen_check.py` | the county's RRC district and the disposal wells within 5 mi (`givw-z9t4`), their H-10 months (`qq2j-f2zm`) over the row's window, their latest bottom-hole pressure gradients (`qxfy-wcfs`), and the ½- and 2-mi wellbores (`qa_wells.py`); the row's earthquakes and response area are `seismicity_check.py`'s and `sra_check.py`'s | `python3 platform/qa/swd_screen_check.py platform/etl/golden/oilfield_parcels.json data/boundaries/tx_counties.geojson OUT.json` |
| `seismic_response_area` | `sra_check.py` | RRC's three Seismic Response Area zips, read with pyshp, each ring closed in EPSG:3083 | `python3 platform/qa/sra_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `daily_injection` | `daily_injection_check.py` | TexNet's wells (layer 0) within 5 mi and every daily row (table 1) of each in the row's window and the months since, recomputed apart from the server's summaries, from the rows TexNet held on the row's read date (`DateRowAdded`, round 9, step 81); the permit from `givw-z9t4` | `python3 platform/qa/daily_injection_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `oilfield_demand` | `demand_check.py` | TWDB's pumpage and water-use-survey reports, exported from its SSRS viewer a year at a time; the 2027 plan workbook's demand and need sheets; TWDB's WellReports count of rig and fracking supply reports | `python3 platform/qa/demand_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `oilfield_water_quality` | `water_quality_check.py` | TCEQ's contamination viewer (layers 23 and 4, RRC's cases), TCEQ's outfalls layer, and EPA ECHO's detailed facility report for each permit's SIC codes | `python3 platform/qa/water_quality_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `produced_water_chemistry` | `pw_chemistry_check.py` | USGS's NPWGD v3.0 workbook as downloaded, its Texas samples; the county polygons for the one-mile conflict rule | `python3 platform/qa/pw_chemistry_check.py platform/etl/golden/oilfield_parcels.json data/water/raw/pwgd/USGS_NPWGDv3_excel.xlsx data/boundaries/tx_counties.geojson OUT.json` |
| `produced_water_permits` | `pw_permits_check.py` | TCEQ's Pending TPDES Applications page, live (number, county, dates and package links only), and each candidate's packages, downloaded to a temporary directory and read with pdftotext: the site the application states, the draft permit's outfall table, and the row's quoted route word for word | `python3 platform/qa/pw_permits_check.py platform/etl/golden/oilfield_parcels.json data/boundaries/tx_counties.geojson OUT.json` |
| `commercial_waste_sites` | `waste_sites_check.py` | RRC's GIS viewer, layer 36, live: the permit type and point only, held to the layer's count | `python3 platform/qa/waste_sites_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `desal_plant` | `desal_check.py` | TWDB's Desalination Plants map service, live: county, source water, status, the figure and the six-decimal position, never the plant's name, held to the layer's count | `python3 platform/qa/desal_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `brackish_band` | `brackish_check.py` | TWDB's BRACS GIS release: the well positions, the laboratory analyses and the log-interpreted TDS | `python3 platform/qa/brackish_check.py platform/etl/golden/oilfield_parcels.json data/water/raw/bracs_gis OUT.json` |
| `brackish_band` (the zones by depth) | `brackish_zones_check.py` | TWDB's BRACS Access database, through mdbtools (`apt-get install mdbtools`; round 7, step 64), apart from the builder's access_parser: `tblWell_Location`'s position and state and `tblWell_Geology`'s salinity-zone picks, by named columns (the owner, address, directions and remarks are never asked for), each table held to its own row count | `python3 platform/qa/brackish_zones_check.py platform/etl/golden/oilfield_parcels.json data/water/raw/bracs/dbBracs_Public_01272025.zip OUT.json` |
| `salinity_trend` | `salinity_check.py` | TWDB's own GWDB download (the paragraphs below) | below |
| `storage_brine` | `storage_check.py` | RRC's UIC well location table, live (below) | below |
| `enhanced_recovery` | `recovery_check.py` | RRC's UIC well location and H-10 tables, live (below) | below |
| `carbon_storage` | `class_vi_check.py` | RRC's Class VI tracker and fact sheets, as downloaded (below) | below |
| `h8_spills` | `h8_check.py` | RRC's H-8 workbooks and PDQ well table, as held; its GIS viewer, live (below) | below |
| `drilling_permits` | `drilling_permits_check.py` | RRC's permit master, as held; its viewer, live (below) | below |
| `frac_water_ahead` | `drilling_permits_check.py` | the same, FracFocus and the Full Wellbore file (below) | below |
| `shaking` | `shakemap_check.py` | USGS ComCat's ShakeMaps as held at the store's read, live (below) | below |
| `produced_water_tests` | `well_tests_check.py` | RRC's W-10, G-10 and wellbore files, as held (below) | below |
| `oilfield_violations` | `violations_check.py` | RRC's Oil/ICE violations file, as held (below) | below |
| `state_easement_rates` | `glo_rates_check.py` | the GLO's easement application and its map, as held (below) | below |
| `ul_surface`, `ul_water` | `ul_check.py` | University Lands' rate schedule and its sections, as held (below) | below |
| `state_lease_bids` | `glo_bids_check.py` | the GLO's Tabulations of Bids, as held, by word boxes (below) | below |
| `state_minerals`, `state_lease_terms` | `glo_leases_check.py` | the GLO's lease layers, as held, by their outlines as served (below) | below |
| `pooled_units` | `glo_units_check.py` | the GLO's layers of pooled units, as held, by their outlines as served (below) | below |
| `unit_water` | `unit_water_check.py` | USGS's two fact sheets and its units' shapefiles, as held (below) | below |
| `oil_wells` | `oil_wells_check.py` | RRC's Full Wellbore file and DAF318 as held, bottom spots live (below) | below |
| `offset_design` | `offset_design_check.py` | RRC's wellbore, dump and tests, FracFocus, as held (below) | below |

The ETL suite holds this table to the golden file: each kind of row `goldenparcels.KEYS` names is in its first column,
every kind there is one of them, and every reader in its second column is a file in this folder, so a new kind of row
comes with its reader (2026-11-17).

**The salinity trend reader** (`salinity_check.py`, 2026-11-16). It reads TWDB's "Full GWDB Database Download"
(`GWDBDownload.zip`) whole and by named columns, apart from `build_gwdb.py`, `build_salinity_trends.py` and
`salinitytrends.py`: WellMain's position, aquifer, depth and well type, and the four WaterQuality splits' chloride
(00940, 00941) and dissolved solids (70301, 70300) in mg/L, each line split on the pipe and held to its header's field
count. The owner, the driller, the remarks, the other well numbers, the collecting entity, the laboratory and the
collection remarks are never read past the split. It keeps the store's own rule (the later sample of a date, two
dates three years apart, a rise half again the first and 100 mg/L above it, neither a less-than) and writes the row's
figures as the row phrases them: the wells and springs within 3 mi with a series, how many rise, and the nearest that
rises with its aquifer, depth and each rising parameter's first and latest results. Run:
`python3 platform/qa/salinity_check.py platform/etl/golden/oilfield_parcels.json data/gwdb/raw/GWDBDownload.zip
OUT.json`, on the zip `build_gwdb.py` keeps or one downloaded the day the store was built.

**The storage and brine reader** (`storage_check.py`, 2026-11-16). It asks the Texas Open Data Portal for RRC-UIC
well location (`givw-z9t4`) rows of injection types 5 to 8 in a box around each parcel, apart from `build_uic.py`,
`uic.py` and `storagewells.py`, by named fields only: the UIC and API numbers, the type, the activated flag, the W-3
plugging date, the permitted pressure and interval and the NAD83 position, never the operator, lease, well or field.
Each box is held to the portal's own count. A well is active where its permit is active and no plugging date is
given, in whatever form. Within 1 and 5 mi it writes each kind's wells and active wells and the nearest active well's
permit, as the row writes them. Run: `python3 platform/qa/storage_check.py platform/etl/golden/oilfield_parcels.json
OUT.json`.

**The enhanced recovery reader** (`recovery_check.py`, 2026-11-16). The same table for types 1 to 3 within 10 mi, and
RRC-UIC H10 Injection Monitoring (`qq2j-f2zm`) summed by the portal for those wells over the row's own window (the
months the row names, so a window that has moved on since is not read as a difference): the months each reported,
its liquid barrels and its highest pressure, and the nearest well's latest month. It writes the recovery wells and
the active ones within 5 and 10 mi, those that reported and their barrels, a day's average over the window, the
median permitted top of the intervals of those that reported a volume, the disposal wells' barrels over the same
months, and the nearest active recovery well beside its reports, apart from `build_uic.py`, `uic.py` and
`recovery.py`. Run: `python3 platform/qa/recovery_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The disposal rows' UIC reader** (`disposal_uic_check.py`, 2026-12-12). `viewer_check.py` reads the row's map points;
this reads the records the map leaves out. It asks the Texas Open Data Portal for RRC-UIC well location (`givw-z9t4`)
rows of types 1 and 2 in a box around each parcel, apart from `build_uic.py` and `uic.py`, by named fields only (the
UIC and API numbers, the type, the activated flag, the W-3 plugging date, the permitted volume, pressure and interval
and the NAD83 position, never the operator, lease, well or field), and has the portal sum RRC-UIC H10 Injection
Monitoring (`qq2j-f2zm`) for those wells over the months the row names, so a window that has moved on since is not
read as a difference. It writes the clause's two statements as the row words them: the disposal wells within 5 mi with
their kinds, active permits and commercial marks, those that reported and their barrels; and the nearest active
well's permit beside its months and barrels. A parcel whose row carries no such clause agrees when the table holds no
disposal well within 5 mi. It was written when the H-10 window first moved under the rows' hand-checked facts (the
catch-up merge of 2026-12-12). Run: `python3 platform/qa/disposal_uic_check.py
platform/etl/golden/oilfield_parcels.json OUT.json`.

**The protection-depth reader** (`casing_depths_check.py`, 2026-12-12). The usable-water row tests each cased well
against the protection depth on file for it. The wells and their shoes are `casing_check.py`'s own
(`casing_check.wells_within`), read live. Their depths are read from RRC's Full Wellbore file (`dbf900.txt.gz`), apart
from `build_protection_depths.py`, `protectiondepths.py` and `surfacecasing.py`: of each record the two-byte segment
code, and then of a root record its API number (positions 3-10) and of a WBFRESH record (segment 11) positions 6-22,
the letter's date, the field-rule code and the interval's top and bottom. No other segment and no other position is
sliced. A well's depth is its latest dated letter's deepest bottom, the store's own rule, and the reader writes how
many depths lie within the 200 ft above their shoe, below it and more than 200 ft above it, as the row words it. It
also lists each well whose depth in the file differs from the store's: a file later than the store's can carry a
letter the store lacks, a difference with a cause. Run: `python3 platform/qa/casing_depths_check.py
platform/etl/golden/oilfield_parcels.json data/water/raw/rrc_wellbore/dbf900.txt.gz OUT.json`, on the file
`build_protection_depths.py --fetch` keeps or one fetched that day (`build_protection_depths.fetch()` downloads it
without building the store).

**The usable-water reader** (`usable_water_check.py`, 2026-12-13). The rest of the usable-water row: the wells within
2 mi that carry a protection letter, the H-15 reports that give a base of usable water, and the plugged bores' W-3s
read against the depths they give, the zones they list and the letters' depths. Those figures were checked by hand
on 2026-11-08 to 2026-11-13 with readers kept in a scratch directory, which a rebuilt container took with it, so on
2026-12-13 a store rebuilt on a later file could not be read again and was held back; this reader is those checks,
kept. It reads RRC's Full Wellbore file apart from `build_protection_depths.py` and `protectiondepths.py`, held to
the size its download note gives: of each record the segment code, and then only the columns its docstring lists,
of the root (01), a completion filing's three dates (03), WBFRESH (11), the bore's own position (13), a W-3 (14) and
its plugs (16), and an H-15 (23). It reads no operator, lease, well or field, and the state-funded plugging number
only for whether one is given. It places a bore as the store's rule says, from sources of its own: layer 9's surface
hole by API number, else the file's own position where no bottom location on the portal lies more than 5 mi from it,
else that bottom location. It writes each of the three clauses whole, as the row gives it, beside its figures one by
one, so a row that says more than was read differs too, and a clause it reads nothing for must be absent from the
row. A file later than the store's can carry a letter, a test or a W-3 the store lacks, a difference with a cause.
The ETL suite builds a store from the reader's made-up file with the builder and holds the reader's clauses to the
line's, word for word. Run: `python3 platform/qa/usable_water_check.py platform/etl/golden/oilfield_parcels.json
data/water/raw/rrc_wellbore/dbf900.txt.gz OUT.json`; `--self-test` asks nothing of the network.

**The carbon storage reader** (`class_vi_check.py`, 2026-11-16). It reads the Railroad Commission's Class VI
Application Tracker and its notices' fact sheets as `build_class_vi.py` downloaded them, under
`data/water/raw/rrc_class_vi/`, each held to the length and sha256 the download's manifest records, apart from
`build_class_vi.py` and `classvi.py`. The tracker is read from pdftotext's word boxes, a cell being one paragraph of
words, set under the column whose label lies nearest and in the row whose tracking number lies nearest; the operator,
project and docket columns are found only to be stepped over, and never assembled. Each fact sheet gives its injection
wells' positions, the CO2 planned and over how many years, the area of review, and whether the permit is an amended
one; a tracking number it prints must be the one its file is saved under. It keeps the line's own rule (approved where
the tracker reads Approved with a date; an amended permit's earlier permit the one approved row before it with the same
counties, formation, interval and wells; counties neighbours within 100 m of each other in EPSG:3083) and writes the
row's figures as the row phrases them. Run: `python3 platform/qa/class_vi_check.py
platform/etl/golden/oilfield_parcels.json OUT.json`.

**The H-8 loss-report reader** (`h8_check.py`, 2026-11-16). It reads the Railroad Commission's yearly Form H-8
workbooks as `build_h8_spills.py` downloaded them, under `data/water/raw/rrc_h8/`, each held to the sha256 the
download's manifest records, as sheet XML with zipfile rather than openpyxl, apart from `build_h8_spills.py` and
`h8spills.py`. Only the cells of the columns the row speaks of are dereferenced, the header checked to name them: the
operator, the lease and field names, the remedy, the remarks and the name of a water body reached never are, and the
location text is searched for coordinates and dropped. A report is placed by its own coordinates within a mile of the
county it names, else at the centre of its lease's wells, an identifier of 2025 on being a lease only where its kind
names one: the wells from the Production Data Query dump's well completion table (`PDQ_DSV.zip`, held), an H-8
district matched to the dump's by the dump's own DISTRICT_NAME column, and their positions from RRC's GIS viewer,
live, layer 9 then layer 1, not the wells store the builder reads. It keeps the line's own rule (near is within 2 mi,
by a report's own GPS or by a lease whose wells lie within a mile of their centre; the county's count is every report
filed under it, matched on its letters) and writes the row's parts as the row writes them. Run: `python3
platform/qa/h8_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The drilling-permit and frac-water-ahead reader** (`drilling_permits_check.py`, 2026-11-16). It reads RRC's Drilling
Permit Master (`daf804.txt.gz`) as `build_drilling_permits.py` downloaded it, held to the size its download note
records, slicing each 510-byte permit record only at the positions the Drilling Permit Master Tapes manual (OGA049)
gives for the permit number, sequence, type of application, dates, flags and API number; the Full Wellbore file's root
API numbers and completion dates; and FracFocus's disclosure table by column index, never an operator, well, supplier
or ingredient column. It reads them apart from both builders, `build_oil_wells.py`, `drillingpermits.py` and
`fracahead.py`. Each permit is placed by the store's own rule from RRC's GIS viewer, live: layer 9's surface hole, a
horizontal or directional well nowhere else, any other at layer 1's permitted location, else its bottom spot
(`uumf-5r4y`). It writes both rows as they write themselves: in each ring the permits issued, the wells spudded and
the recompletions, then the nearest permit, the open ones and the busiest year; and the horizontal wells permitted in
the 24 months that no frac job has reached, how many spudded, and what they would take at the play's median job, over
the jobs on every well a horizontal new-hole permit of the ten years names, placed on the map or not. Run: `python3
platform/qa/drilling_permits_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The shaking reader** (`shakemap_check.py`, 2026-11-17). It asks USGS ComCat's FDSN event service, as
`build_shakemaps.py` asks it, for every earthquake of M4 or more since 2000 that carries a ShakeMap in the seismicity
store's box, held to ComCat's count of the same query, and reads each event's record with its superseded products: the
ShakeMap read is the one ComCat held at the store's `read_at` (of each map's versions, the last updated by then unless
it is a deletion; of those, the highest preferred weight, then the latest). Each version's medium-resolution MMI
coverage, or an older map's `grid.xml` thinned to about 1/60 degree, is read by a parser of its own and held to its
axes and shape, every node to the tenth. A grid is fetched only where the version's stated extent comes within 0.1
degree of a golden centroid or of the edge of Texas's box; elsewhere the extent alone says whether the map reaches
Texas. At each centroid every covering grid is interpolated in exact fractions, and the reader writes the row's facts
as the row phrases them: how many events' maps reach Texas, the strongest at the centroid with its numeral, name and
tenth, its event and the epicentre's distance (GRS80), and how many reach MMI IV and V there. A ShakeMap version or an
event updated after the read is listed under `after_read`. Its self-test runs in the ETL suite. Run: `python3
platform/qa/shakemap_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The produced-water tests reader** (`well_tests_check.py`, 2026-11-17). It reads RRC's Oil Well Status and Gas Well
Status files as held, each held to the size its download note gives, by slicing only the positions their tape manuals
give (OLA001 for the W-10's district, lease and well number, dates, oil, water, gas and type of well; GSA018 for the
G-10's record id, identification number, dates, gas, condensate, water and shut-in indicator), and takes each
completion's latest test of the 24 months to its file's date by the builder's stated rules. It joins each to its API
number by a key map of its own from the Full Wellbore file's completion (02) and well-ID (21) segments, the district
numbered as wba091's table of converted values gives it, and places each well live: layer 9's surface hole (each API
number's first feature by OBJECTID), else its bottom location on the Texas Open Data Portal (`uumf-5r4y`, the first in
API order). It writes each ring's producing completions, their water (the oil wells' and the gas wells'), the median,
the largest, the share of the liquids and the completions shut in, and the tests' span, as the row phrases them. Its
self-test, and its reading of the ETL suite's W-10 fixture files against the builder's, run in the ETL suite. Run:
`python3 platform/qa/well_tests_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The violations reader** (`violations_check.py`, 2026-11-17). It reads RRC's Oil/ICE violations file as held, held to
the size its download note gives and to the 17 field names its manual (Inspections and Violations Data, version 10)
gives, each line split at its delimiter and read by position alone: the oil lease number or gas well ID, the API
number, the rule violated, the major-violation indicator, the backcheck's finding, the last enforcement action and the
date first found, and no name or other number. Each violation sits at the well its API number names, else at the well
the Full Wellbore file holds its gas well ID under (the keys `well_tests_check.py` reads), each well placed live as
that reader places it. Each rule's group follows its chapter and number, a chapter cited alone being that chapter. It
writes each ring's violations, wells, recent ones, groups, uncorrected, major and state-program counts as the row
phrases them. Its self-test, and its reading of the ETL suite's violations fixture against the builder's, run in the
ETL suite. Run: `python3 platform/qa/violations_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The easement rates reader** (`glo_rates_check.py`, 2026-11-17). It reads the General Land Office's easement
application as the builder downloaded it, held to the sha256 and size its download note records, and its second page
alone, as laid-out text (`pdftotext -layout`), each table from its own half of the page, where the builder reads the
page word by word with each word's box. A row is its label and the dollar figures on its line: the pipeline rows under
each term with five figures, the power line rows with four. The fiscal year is the one the page prints, the minimums
and fees are read by their own sentences, and each table must say a rod is 16.5 feet. Region 2's counties are the ones
`glo_regions_check.py`, run as a process of its own, reads off the regions map as wholly inside. It writes the region,
the fiscal year, the pipeline and power line rates in the parcel's region, the damages and the minimums as the row
phrases them. Since 2026-12-13 it also reads the page's notes, that all charges are per line, per crossing, and that
the base rates may rise each September 1 with the CPI-U, and writes the row's sentence whole to that last note; a
page whose notes do not say so fails it. Its self-test runs in the ETL suite. Run:
`python3 platform/qa/glo_rates_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The University Lands reader** (`ul_check.py`, 2026-11-17). It reads University Lands' Rate and Damage Schedule as
the builder downloaded it, held to the sha256 and size its download note records, as laid-out text (`pdftotext
-layout`) where the builder reads it in reading order, and only the schedule's pages 1 to 13, sections I to XIII: the
pages after them, on payment and the University's representatives, are not read. Each page's head and foot come off,
the effective date must be the same on the first page's head and every page's foot, and each figure is read from its
own section and item by the item's own words. University Lands' own layer of its sections is on ArcGIS Online, which
the program does not ask, so the sections are read from the overlay the builder wrote, and the reader finds the one
holding the centroid, or the nearest outline and how many lie within 25 mi, its own way (shapely in EPSG:3083,
measured on GRS80). It writes both rows' phrases, and since 2026-12-13 each row's statement whole, from the place
to the last figure of its charges: for the water row's words on what the water is for, it reads that XII.B names
road maintenance beside drilling, completions and construction, and fails where it does not. Its self-test runs in
the ETL suite. Run: `python3 platform/qa/ul_check.py platform/etl/golden/oilfield_parcels.json OUT.json`.

**The lease-bids reader** (`glo_bids_check.py`, 2026-11-17). It reads every Tabulation of Bids the builder downloaded,
each held to the sha256 and size of its download note, as words with their boxes (`pdftotext -bbox`) where the builder
reads laid-out text, and places them by each tabulation's own headings. A tract is a line opening "MGL # n"; its acres
are the figure under ACRES (a name glued to it split off), its counties the roster's names at the end of the words
between the description's column and the acres (glued, joined by "and", "an", "&" or a comma, or cut short), its bids
the dollar figures to the next tract, the high bid the largest. It is a water tract where the words after its number
and left of the description name water and do not open SURVEYED or PUBLIC SCHOOL LAND, the next line counting only
where it holds no bid. The bidders, lease numbers and legal descriptions are never printed or kept. It writes each
county's row as the line phrases it. Its self-test runs in the ETL suite. Run: `python3 platform/qa/glo_bids_check.py
platform/etl/golden/oilfield_parcels.json OUT.json`.

**The state-leases reader** (`glo_leases_check.py`, 2026-12-26). It reads the pages of both layers the builder kept,
held to the counts of their note, and says first whether they are the ones the store was built from (the sha256 of
them all). Where the builder draws each outline to a metre in a projection and the reader of the store counts the
edges a line crosses, it takes the outline as served, in degrees, and sums the angle its edges turn about the parcel's
center; how far off a drawing lies it measures to the nearest side in a projection laid about that center; the acres
drawn are the ellipsoid's. Whose the minerals are it reads from the land type by the Land Office's own legend, and a
lease's kind, the State's half made whole, the acres a bonus was paid on, the bonus an acre, the share of the minerals
and the acres a lease holds now, and the leases that carry another's figures by rules written again. What it takes
over from the builder, so that its agreement says nothing about it, its header lists: the figures the lines are drawn
at, from 15 percent for a royalty filed whole to the five kilometres outside of a county at which a drawing is wrong.
What holds the terms themselves is the State's sales: it prints how many of the leases sold by sealed bid are told at
the high bid of a tract of that sale, county and acreage (`data/oil/glo_lease_bids.json`). It writes both rows whole,
their caveats with them, and prints no name, for none is in the pages. Its self-test runs in the ETL suite, which also
holds it to the two lines over the same made-up drawings. Run:
`python3 platform/qa/glo_leases_check.py platform/etl/golden/oilfield_parcels.json OUT.json [RAW_DIR]`.

**The pooled-units reader** (`glo_units_check.py`, 2026-12-26). It reads the pages of the two layers of units as the
state-leases reader reads those of the leases, by that reader's outline test, distances and areas, and says first
whether they are the ones the store was built from. Which drawings are units, which of them stand, how large each is,
land under two of its drawings counted once, how a former one ended and which ones lie near it reads by rules written
again. What it takes over from the builder,
its header lists: the three miles and five years, the share at which a drawing is far more or far less than the acres
filed, the acre under which a drawing is a sliver. It writes the row whole, its caveat with it, and prints no name, for
none is in the pages. Its self-test runs in the ETL suite, which also holds it to the line over the same made-up units.
Run: `python3 platform/qa/glo_units_check.py platform/etl/golden/oilfield_parcels.json OUT.json [RAW_DIR]`.

**The unit-water reader** (`unit_water_check.py`, 2026-11-17). It reads USGS's two water and proppant fact sheets as
the builder downloaded them (the Eagle Ford Group's, Fact Sheet 2020-3037 in its version 1.1, and the Haynesville
Formation's, Fact Sheet 2025-3053), each held to the sha256 and size of the store's record of its download, as words
with their boxes (`pdftotext -bbox`), where the builder reads the Eagle Ford sheet as laid-out text and the
Haynesville figures from the data release's tables. Each figure is placed by its own table's column headings: table
2's fractiles of each quantity for each unit, the units' means adding to each section's printed total, table 1's
inputs, table 3's wells by year, adding to its totals row where it prints one, and table 5's water produced and
withdrawn in each unit's map area, with the years its headings or its note give. A row is a label left of the columns
and nothing right of it but figures, so the text around a table is never read as one. The years of the two assessments
and the sheet's number come from its title, its references and its series line. The units' outlines are read from
USGS's release shapefiles as held (each .shp and .dbf to the size and sha256 its overlay's meta records) by the
module's own shapefile reader, a centroid is in a unit where even-odd ray casting over every ring says so, and a
unit's share of its area in Texas is its rings against the Census county outlines in EPSG:5070. It writes the row's
phrases. Its self-test runs in the ETL suite. Run: `python3 platform/qa/unit_water_check.py
platform/etl/golden/oilfield_parcels.json OUT.json`.

**The oil wells reader** (`oil_wells_check.py`, 2026-11-17). It reads RRC's Full Wellbore file as the wells store's
builder downloaded it, held to the size its download note and the store's record of it give, at the positions RRC's
guide to the file (wba091) gives and nowhere else: the root's API number, total depth and plug flag, each filing's
dates, perforations' bottoms and formations' depths, the new location's WGS84 position, and each H-15 report's status
and the date it was assigned; of a completion segment only its code, never its lease or gas well number. DAF318's
horizontal permits as held (to their sha256), each permit's API number alone, and RRC's bottom spots on the Texas Open
Data Portal, read live, each API number's first. A bore sits at its new location, else its first bottom spot, and
counts within 2 mi on the GRS80 ellipsoid; it is horizontal by a permit, a bottom spot 1,500 ft or more from its new
location or a perforation 1,000 ft or more below its total depth, and plugged by its plug flag; its H-15 status is its
first report's, and a formation's depth its newest filing's. It writes the row's counts of bores, horizontals and
plugged bores, its H-15 clause and its three formations, and a clause it finds no ground for must be absent from the
row. The bores the row describes it finds by their API numbers, and in the Permian box holds the play the row gives
each to its place, by USGS's assessment units (`qa_common.permian_play`); outside the box a field's name may give the
play, and it is not re-read. Its self-test runs in the ETL suite. Run: `python3 platform/qa/oil_wells_check.py
platform/etl/golden/oilfield_parcels.json OUT.json`.

**The offset design reader** (`offset_design_check.py`, 2026-11-17). It reads RRC's Full Wellbore file as the oil
wells reader holds it, at the positions RRC's guide gives and nowhere else: the root's API number, total depth and
plug flag, each completion's oil lease or gas well (joined in memory to the production dump, never kept or printed),
each filing's dates, each perforation's top and bottom, each formation's name and depth, the new location's WGS84
position and each plugging record's dates. RRC's Production Data Query dump to its note's size and sha256: the
completion table's lease and API numbers (never a well number), the lease cycle table's key, month, filed flag and
four volumes, nothing past them, and its newest month. FracFocus's registry by column index: the disclosure id, the
job's dates, the API number, the true vertical depth and the base water, and no other column. The W-10 and G-10 files
as the produced-water tests reader reads them, the G-10's gas kept. A bore within 3 mi, horizontal by the oil wells
reader's rule, with a lateral (its current completion's gross perforated interval) and a lease or gas well of its own
(alone on it, or every other bore gone before its first month with production), first producing from 2016 to the
read's last first month, inside the read's window from its FracFocus job (the first that gives base water) and inside
its ranges, is an offset; one whose first twelve months are not all filed with nine producing is set aside. Its output
is its first twelve months' BOE per 1,000 ft of lateral; it landed in the deepest of its play's targets topped at or
above its job's depth, by its own tops or the median of three neighbours' within 3,000 m; the play is by place, in the
Permian box by USGS's assessment units (the Delaware's and the Midland's shale units, the Permian Basin Province's
other units for the shelf and platform, none for other), whatever its field is named. Each offset's proppant per foot
is the wells store's (FracFocus's ingredient rows are read by no reader), and the play's curves, skill, formation
medians and water on test are the design read's, as held. It writes every clause of the row and holds the row to the
whole, a clause more or less differing. Its self-test runs in the ETL suite. Run: `python3
platform/qa/offset_design_check.py platform/etl/golden/oilfield_parcels.json OUT.json` (about 11 minutes: the dump's
lease months are read whole).

The ten readers added in round 6, step 54, the two of step 55 and round 7's zone reader share `qa_common.py` (the parcel records, the network rule, distances, and the
comparison) and, for the wellbores, `qa_wells.py`. Each writes the row's figures as the row phrases them, and says for
each parcel whether the row as rendered carries every one, and which it does not. A difference is for a person to read: a
source that moved on since its store was built is a difference with a cause, not a failure to hide.

**The network rule, in every reader** (since round 6, step 54, the older ones too). A reset, a timeout, a rate limit
or a server error is tried again, three more times at most. A 403 or 407 stops the reader at once, never retried and
never worked around. Certificate checks stay on (TexNet's chain ends at a root in certifi's Mozilla list, which
`qa_common.mozilla_context()` adds to the proxy's CA). The portal and ComCat send their answers with no stated length,
so their rows are held to the count each publishes.

**Distances.** Since round 7, step 62, the platform and every reader measure along the GRS80 ellipsoid: the platform
through `pointgrid.distance_m`, each reader through pyproj's `Geod` on its own. Until then both measured on a sphere of
the mean radius, except the orphan reader, and in Texas the sphere is up to about 30 m out at 5 mi. So a reader checks
the sources' data, not the distance model (round 6, step 54, and round 7, step 62, in `platform/docs/oilfield-water.md`).

## The weekly merge, step by step

The scheduled refreshes open one pull request each (`refresh/<source>`), and the weekly merge brings them into `main`
once every hand-checked row they move has been re-read at its source. The batches are recorded at the end of
`platform/docs/oilfield-water.md` under "Weekly refresh merges"; the tools are here, so a fresh session can repeat a
merge (2026-12-12: the scratch helpers of the earlier merges had been lost with their container).

1. **Compare first** (round 5, step 41). Hold each pull request's stores against `main`'s copy, by counts and meta,
   and leave out one built without its inputs: a store that lost its rows, its marks or its dates on the runner.
   Note each pull request's head commit.
2. **Merge:** `sh platform/qa/merge_refresh.sh "LABEL" SOURCE:PR:HEAD ...`, oldest first, on the working branch with a
   clean tree. Each branch becomes one merge commit. The four generated files stay the branch's own, and a merge is
   refused unless what it stages is the pull request's files, byte for byte, at the head given. Nothing is pushed.
3. **See what moved:** `python3 platform/qa/golden_now.py COPY.json REPORT.json` writes the golden file with its rows
   as the merged stores render them, and lists each row that is stale, whose words moved, or that holds a hand-checked
   fact its new words no longer carry.
4. **Re-read every stale row at its source** with the table's reader, on `COPY.json` (above). A reader that prints
   what it measured is compared figure by figure. Then count what was read: `python3 platform/qa/golden_coverage.py
   COPY.json OUT.json ...` over those results lists each hand-checked fact of the rows read that lies inside no phrase
   a reader found. Such a fact was not read again, whatever the reader says of the row: give it to its reader, in the
   row's own words, before the row is written over, and put the count in the batch's record. A row whose figure differs holds its pull request back: undo that
   merge, nothing having been pushed, and record both values. A store days old can differ only because its source
   moved on; dispatching that source's refresh on `main` and reading its rows the same hour settles which. Every
   reader of a held file says so itself before any row, twelve of them ("What the readers read again", above): where
   a file it holds is not the one the store read, a difference in its rows may be the file's, and the store is
   rebuilt from that file before the row is judged.
5. **Rewrite the facts that moved:** `python3 platform/qa/golden_moved.py candidates COPY.json CANDIDATES.json`
   proposes each moved fact's new wording from the row; read each against the reader's result, give it a dated note
   of what was read, and `python3 platform/qa/golden_moved.py apply MOVES.json COPY.json` writes them, refusing while
   any checked fact is missing from its row.
6. **Regenerate the derived files** after the last merge. The gap inventory takes each store's freshness from the
   freshness report, so the report is built before it and again after it:

       python3 platform/bulk/water_freshness.py
       python3 platform/bulk/build_water_county_coverage.py
       python3 platform/bulk/build_water_gaps.py --carry-absent-from COMMITTED_GAPS.json
       python3 platform/bulk/water_freshness.py

   `COMMITTED_GAPS.json` is a copy of `data/water/gaps.json` as committed. Run the last three once more: a second pass
   must change nothing. The county coverage counts the GWDB tables, which are not committed: where a gwdb refresh is
   in the batch and TWDB no longer serves its zip, build them from the zip TWDB serves (`build_gwdb.py`, then
   `build_salinity_trends.py`) and re-read the salinity rows on that download.
7. **Write and check:** `python3 platform/etl/goldenparcels.py --write`, then `--check`: every row as checked by hand,
   none stale. Then `python3 platform/qa/report_words.py`: read the sentences of the property report that the merge
   moved, and write them with `--write` ("The property report's words", below). Then `water_freshness.py --check
   --as-of` a week on, `platform/checks.sh`, one push, and the batch's record. Where `ACRE_TODAY` two months on makes
   `python3 landspec.py` list county rules as stale, run
   `platform/bulk/check_county_sources.py --due 60` in the same batch (`docs/spec-freshness.md`).

`merge_refresh.sh` is held to its cases on a stand-in repository by the ETL suite, and `golden_moved.py`'s alignment
and refusals on made-up rows.

## A store rebuilt by hand

A store whose scheduled refresh cannot land in time, or that has none, is rebuilt by hand and lands by the same
steps as a merge, from step 3 on. Four things differ (2026-12-13).

1. **Keep what is committed first:** a copy of the store, and of `data/water/gaps.json` for the derived files. A row
   whose figure differs from its reader's puts the committed store back, nothing having landed, with both values
   recorded.
2. **A row with no reader is not re-read by eye.** Where a stale row carries a hand-checked fact that no reader in
   the table re-derives, the store waits for one: write the reader, give it a self-test and a row in the table, and
   then read the row. The protection depths waited for `usable_water_check.py` this way.
3. **Run the ETL suite once before the land:** `python3 platform/etl/test_etl.py`. A new store passes its own block
   and can still stop an older one, which reads the committed store, or reads it through another module, and pins
   what the rebuild moved: a figure, a headline year, a record the builder no longer writes. Twice on 2026-12-13
   `platform/checks.sh` stopped on such a check after the commit was made. Where a check pins a figure, it is
   rewritten to hold the rule and not the figure.
4. **Two stores a check holds to each other are rebuilt together.** Such a check is not rewritten. Every plugged
   bore the protection depths keep in Martin County must be one the wells store marks plugged: rebuilt alone on a
   later Full Wellbore file, the protection depths kept 906 bores plugged since, 32 of them in that county, and were
   put back. The two are rebuilt from one download of the file, or the one that cannot follow is held.

## Reading a text without printing a name

`python3 platform/qa/masked.py FILE [PAGE[-PAGE] ...] [--grep REGEX] [--show WORD ...]` prints a text's pages, counted
by its form feeds, or the lines a pattern finds. With no file it passes standard input through. A word that may be
part of a person's name is printed as its shape. Every print of text an office wrote goes through it: a new crawl's
link texts and file names before its store lands, a page of a rulebook, the text of a reply.

It fails closed. A word that could be a name by its form, which is one with a capital, one in capitals or one in a
file's name, is shown only where the docs' own prose uses it as an ordinary word, or writes it beside the same
neighbour. A common given name and the word after it are always shapes, and so is the word after a title or an
initial, and a capitalised word beside a shape. The rules and what they cannot see are in the script's own
docstring and in `platform/docs/oilfield-water.md` ("A masker in the repository").

Three things to keep:
- a closing, a signature block and a letterhead are not printed at all, masked or not;
- `--show WORD` is for a word known to be no person's name, such as an aquifer a table names without its noun;
- a made-up name in a doc is written in a code span. The masker reads the docs' prose as its vocabulary, and a
  name written there beside its neighbour would be vouched for.

## The property report's words

`python3 platform/qa/report_words.py` writes the property report (`platform/portal/propertyreport.py`) of thirteen
made-up tracts from the Gulf to El Paso and compares every sentence with `report_words.txt`: each place in the report
once, and under it each thing said there with the tracts that say it. Figures, days and the names that a register alone
answers for are masked. The ETL suite holds the same comparison, on the county rules as they stood on the file's day.

Two things move a line: a change of the code, and a refreshed register ("None within 10 miles" becomes "The nearest is
…"). Read the lines that differ. Where they are right, `--write` writes the file anew and the same change carries it.
Reading the first file line by line (2026-12-30) found a dozen sentences that no check had held, among them "The
floodplain and septic do." for land partly inside a city.

## The location part of the lots score

`python3 platform/qa/location_fit.py` (a second) sets what homes are worth in the rural census tracts of Texas beside
the access to jobs and the school district's letter, by `landlocation.py`'s own rule, and says which points for the
letters would fit best. Run it when the State's letters are renewed (each August) or a new ACS is built. The ETL suite
holds that the points in use bring the location part nearer to the home values than the access to jobs alone, and that
no others do much better.

## Internal checks behind recorded results

| Check | Script | Run |
|---|---|---|
| The orphan store: county names against API codes, distances outside the listed county, W-3 records | `orphan_cross.py` | `python3 platform/qa/orphan_cross.py` |
| The orphan list's NAD27 positions moved to NAD83, against RRC's bottom spots | `orphan_datum_check.py` | `python3 platform/qa/orphan_datum_check.py data/water/raw/rrc_orphan/<zip> data/water/rrc_wellbores.json.gz` |
| FracFocus's jobs against USGS's 2009–2019 Permian release, by well and year | `usgs_dedup_check.py` | `python3 platform/qa/usgs_dedup_check.py <USGS csv> data/water/fracfocus_tx.json.gz` |
| Which Stanton test the SDR row and TWDB's export disagree on (round 4's "80-40") | `stanton_tests.py` | `python3 platform/qa/stanton_tests.py data/sdr/raw/SDRDownload.zip` |
| FracFocus: the county each job names against the county its API number codes | `ff_county.py` | `python3 platform/qa/ff_county.py OUT.json` |
| The parcel pipeline's wrong-county test, before and after the county-distance fix, over the county files held | `wrongcounty_rerun.py` | `python3 platform/qa/wrongcounty_rerun.py <county_shapes.py as of 22fe00e3^>` (Martin skipped) |
| GHCN's station files as read, against the sizes NCEI serves now (valid until NCEI's next daily rewrite) | `ghcn_size_check.py` | `python3 platform/qa/ghcn_size_check.py data/water/ghcn_precip.json.gz OUT.json` |
| The day-of-year statistics computed from USGS's approved daily means against WaterServices' own tables, as the gauge-condition and flow-statistics stores held them before the switch (round 7, step 63): each difference with its cause (rounding, a year approved since, a tie in the record-low year) | `usgs_doy_compare.py` | `git show bcd729b9:data/water/gauge_conditions_rows.json.gz > WS_ROWS.json.gz` (the last build on WaterServices' tables, read 2026-10-31), then `python3 platform/qa/usgs_doy_compare.py data/water/usgs_doy_stats.json.gz WS_ROWS.json.gz platform/etl/frozen/flow_stats.json OUT.json [data/water/raw/usgs_daily]` |
| The 90th percentile computed from USGS's daily values against WaterServices' own, while the service answers (round 8, step 74): WaterServices fills its daily 90th only for `statTypeCd=all`; every 90th classed like the other percentiles, and WaterServices' table kept for each site that does not match | `usgs_p90_compare.py` | `python3 platform/qa/usgs_p90_compare.py OUT.json [--raw data/water/raw/waterservices_stats] [--keep data/water/usgs_waterservices_p90.json]` (fetches the 545 gauges' statistics ten a request, or reads them from the raw folder; 2026-11-02: the 90th matched at 543, and 08088000 and 08158860 kept) |
| A person's readings of district fee documents, held to the documents' own text: every figure, and every word of what a rate, a charge that is no rate or a printed day was read from, on the page the reading names. Text documents whose files are held with the reading's sha256, a marked-up line by the words its text layer has; `--word` holds a Word file's reading to LibreOffice Writer's text of it. A scan's figures are set beside the amounts the store's OCR pass gave, a second witness and no hold; a file not held is said to be not checked. The ETL suite runs it wherever the files are held, so a reading that quotes what its page does not print stops the push on the machine it was made on | `fee_hand_read_check.py` | `python3 platform/qa/fee_hand_read_check.py [--word] [OUT.json]` (`--self-test` for its own cases) |
| The quotes in the districts' rules store, held to the rules' own text: every `quote` of an oilfield block and, where an entry is read from the block's document, every passage of 25 characters or more between straight single quotes in its base fields. The marks of a field pair in the order they come, and an apostrophe inside a word is not one: a field with a mark left over is named, and fails. A document is read only where the rules reader's copy is on the machine and is the block's document by sha256; a scan kept there without its text is counted as held without it. A quote is the text's as written, or once a word the text breaks at a line end with a hyphen is joined again, or once the numbers are taken off a page that numbers its lines down the margin; a ligature reads as its letters. Anything else is a miss, named by entry and field: no quote and nothing of a document is printed, and nothing is fetched. The suite runs it, and on a machine that holds no document it checks none and says so | `rule_quotes_check.py` | `python3 platform/qa/rule_quotes_check.py [--district NAME] [OUT.json]`, `--self-test` |
| The oilfield lens's rows, and the oil rows beside them, read for text that is a defect on its face: a placeholder API number, None or nan, an empty value, an unfilled format, a count of one with a plural noun, "1 of the 1", a doubled word, a doubled space, and every exception a row raises. `--golden` reads the rows as the fixture keeps them, and the ETL suite runs the same; `--points` renders every row at random points in the oil counties from the stores on disk, seeded so that a run repeats, and `--all` every site line at points in all 254 counties. A pattern catches the defects it names and not every awkward sentence | `line_lint.py` | `python3 platform/qa/line_lint.py --golden platform/etl/golden/oilfield_parcels.json`; `--points 120 --seed 7 --out OUT.json [--root CHECKOUT]`; `--all --points 254 --seed 7 --out OUT.json`; `--self-test` |
| The readiness engine's and the land score's lines, the verification letters and the memos as rendered, on records nobody reads: each engine run on records drawn from a fixed seed with every field present, absent, empty, nought or one, a voltage also as HIFLD's placeholder of -999999, and the district as every district of the rules store. The readiness engine's fields are found in its own source, so a field read later is swept as well, and a land-score parcel's are drawn by their declared types. The letters the portal drafts to a utility, a district, a city and the rest (`platform/portal/verify.py`) are read for drawn sites against each target use: every request's question, every line of its letter and the summary of an answer. The acquisition memo's markdown and the property fact memo's (`platform/portal/memo.py`), with the analysis, the problems, the diligence list and the next actions they carry, are read on the readiness sweep's records, in a site payload built as the portal builds it. Every line is held to the shapes of a missing value (None, an empty pair of brackets, a doubled space, a comma with nothing before it, a dash before a unit), to a nought that says nothing or cannot be (after "at least" or "under", a line of 0 kV, a volume of 0 acre-ft/yr or acre-feet, a tract of about 0 acres, a coordinate of 0.00000, a load of 0 MW asked for, a memo's head of 0.0 acres), to a value printed raw (True or False, a whole voltage or load said as a float), to the placeholder printed as a figure, and to the line linter's patterns; a read, a letter or a memo that raises is a hit. The ETL suite runs the four sweeps at the default sizes. The tool also scans the source for f-string fields that print a nought where a value is missing (`nought_for_missing`), and the suite holds the list to what was looked at. A drawn record or site is not a real parcel, and a field of a new kind (a list, a flag, a name) is typed in the tool's tables or drawn as a number. It writes nothing | `engine_sweep.py` | `python3 platform/qa/engine_sweep.py [--records N] [--parcels N] [--sites N] [--memos N] [--seed S] [--root CHECKOUT]` (exits 1 on any hit); `--self-test` |

## Runner parity

`runner_parity.py` runs refresh sources the way GitHub's runner does (round 8, step 75): a fresh worktree, sparse in cone
mode to the folders the workflow checks out, so no git-ignored file is in it; a Python whose packages are
`requirements.txt` alone (give it a virtualenv made from that file); and `GITHUB_ACTIONS` unset, so `refresh.sh` stops
before any commit. It reads back the inputs record the driver writes, checks each program a builder started against the
runner image's software list (GitHub's Ubuntu 24.04 readme, image 20261026.354.1) and the programs `refresh.sh` installs,
and with `--strace` names any file a process looked for that the record does not. A source passes when the driver exits
0, no required input is missing, every program is on the runner or installed there, and nothing was read that the run
neither tracked nor made.

    python3 -m venv VENV && VENV/bin/pip install -r requirements.txt
    python3 platform/qa/runner_parity.py OUT.json SOURCE [SOURCE ...] --python VENV/bin/python [--strace] [--ref REF]

`parity_changed.py` (round 9, step 82) runs it for the sources a change reaches, and `checks.sh` calls it before each
push: the files changed since the branch's last push, committed or not, mapped to the builders `refresh.sh` names for
each source and followed import by import; `requirements.txt`, `refresh.sh`, `refresh_audit/` and `refresh_inputs.py`
reach every source. It makes the virtualenv itself (`~/.cache/acre-parity-venv`, remade when `requirements.txt` changes),
runs on a commit of the working tree made in a scratch index, and keeps each pass with a hash of the files the source's
run depends on (`~/.cache/acre-parity-passes.json`), so a source whose files are unchanged since it passed is skipped.

    python3 platform/qa/parity_changed.py [--list] [--all [--only SOURCES]] [--out FILE] [--seed RESULTS] [--self-test]

`--all` runs every source whatever is kept (the monthly run); `--seed` keeps the passes in an earlier run's results.
`--all --only a,b,c` runs the sources named and no other: the monthly run in a month when some sources' hosts are not
to be asked. The run's record names each source left out, and why.

The monthly run takes one to two hours, and nothing else may write to the checkout or its `.git` while it runs. To
keep working meanwhile, run it from a clone of the pushed branch: `git clone` the repository to a scratch folder and
run that clone's `platform/qa/parity_changed.py`. It takes its root from where its file is, a clone holds no
git-ignored file, as a runner holds none, and a pass is kept by the hash of the files it ran, so `checks.sh` in the
working checkout honours it. Don't run `checks.sh` while it runs: the two share the machine's cores.

## The refresh driver's cases

`driver_cases.sh` runs `platform/refresh.sh`, as it is in this checkout, through eleven cases on a stand-in repository. The
builders and checks are stubs, `gh_standin.py` stands in for `gh`, and each case gets a fresh shallow single-branch clone,
as the workflow's checkout leaves it. The cases:
1. a first run;
2. a second run, with another source's store stale;
3. a run after someone else's commit on the refresh branch, which is left alone;
4. a run after the pull request merges;
5. a failed golden check;
6. the source's own store stale;
7. nothing changed;
8. GitHub's API down;
9. the derived steps' order: the freshness page is written after the county coverage it dates (round 5,
   step 42);
10. a builder that looks for an input, lacks it and carries on: the inputs check fails the run before anything is
   pushed, the store is kept as the checkout held it, and the inputs record names the input (round 8, step 75). The
   seed carries the real audit hook and inputs check for it.
11. a store of the same file name in another folder, missing from the checkout: it is not the source's, and the job
   passes on its own store. By name alone, the sdr job counted the oil wells store's `wells.meta.json` as its own and
   failed (2026-11-10).

It exits 1 if any case comes out otherwise. Nothing touches the repository or GitHub.

    sh platform/qa/driver_cases.sh

## The clock

`as_of.sh DATE COMMAND...` runs a command with the calendar moved to `DATE`, keeping the time of day. It works through
`clock/sitecustomize.py`, which shifts `time.time()`. This is how the suites were checked as of a later date in round 4:

    sh platform/qa/as_of.sh 2026-12-31 python3 platform/etl/test_etl.py
    sh platform/qa/as_of.sh 2027-06-30 python3 platform/etl/goldenparcels.py --check

For the freshness statuses alone, `python3 platform/bulk/water_freshness.py --as-of DATE --check` says the same without a
shim, and writes nothing.

## The ETL suite's time

`platform/etl/test_etl.py` is one long script, and the longest step of `checks.sh` and of the CI job. Since 2026-12-31
it runs as up to four runs side by side, each a process of its own (`suite_runs.py`, whose docstring says how a run is
put together). It starts them itself:

    python3 platform/etl/test_etl.py                                 # as many runs as the machine has room for
    ACRE_SUITE_RUNS=1 python3 platform/etl/test_etl.py               # the one long script that it is

Each run takes a stretch of neighbouring blocks, and before it the earlier blocks that the stretch needs. What is
printed is what the one long script prints, in its order, and then a line for each run. Four runs want four processors
and 12 GB of free memory; a machine with less takes fewer. On the session's machine the suite took 245 seconds in four
runs, 308 in three and 791 in one, on GitHub's 368 in four and 744 in one, and each time printed the same checks in the
same order. The file was also cut into 48 stretches, each run by itself, to see whether a later cut could lose a check.
One failed: its block wrote a changed `gaps.yaml` into the tree as another run was reading it. What that asks of a new
block:

- **It writes into a folder of its own, never into the tree.** A file of the tree that changed while the suite ran is
  a failure by its name, so nothing else may write there meanwhile either. A file that is written only where there is
  none yet shows on a fresh checkout alone, as on GitHub's machine: `git worktree add` makes one to try in.
- **It leaves nothing behind that has no name in the suite**, such as a module's attribute set and not put back. A check
  that passes with `ACRE_SUITE_RUNS=1` and fails without it is one that counted on such a thing.
- **It goes to the end of the file, as ever, so the last run grows.** When the lines at the end show that run a minute
  behind the others, cut the file anew and put what the second command prints into `CUTS`:

      python3 platform/qa/suite_runs.py --seconds OUT.json
      python3 platform/qa/suite_runs.py --cuts OUT.json

To see where the time goes, `suite_profile.py` (2026-12-13) runs the one long script as itself with a mark after each
header comment:

    python3 platform/qa/suite_profile.py OUT.json
    python3 platform/qa/suite_profile.py --self-test

It records each block's seconds and the process's resident memory as the block begins, each `release_stores()`
call with the memory before and after it, and the calls and seconds of `json.load` and `packedrows.load` by file.
`OUT.json` holds them, and the slowest blocks and the files read most are printed as the suite ends. A header is
marked only where a statement can follow it: a comment at the left margin, outside every bracket and block, found
with the tokenizer, so a line of a fixture string that looks like a header is left alone. It runs the whole suite,
so never beside `checks.sh` or another run of the suite; a run takes the suite's own time.

What it found that day, and what was changed, is in `platform/docs/oilfield-water.md` ("The ETL suite's store
release" and the section after it). Two figures to hold a later run against: 419 seconds for the suite alone on
the session's machine, and a peak of 5.21 GB, under the 8 GB of the runner. A reader kept through the releases
(`KEPT_READERS` in the suite) can cost memory at that peak. Before adding one, run the profiler with it kept and
compare three points with a run without it: the peak, the highest point after the peak, and the end. The
production index was added that way, 434 MB that raised none of the three; a county's wells were tried and left
out. Since the stores are held packed (2026-12-25) the peak is 3.3 GB. The protection depths' tables, kept since
2026-11-15, hold 85 MB in place of 450, and the one reading they now share is kept with them.
