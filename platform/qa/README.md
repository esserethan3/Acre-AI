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
at its source. Rewrite the facts with `goldenparcels.py --write` only when every figure agrees. Each reader takes the golden
file (`platform/etl/golden/oilfield_parcels.json`) for the parcel records, and writes what it read to `OUT.json`.

| Row | Reader | What it reads | Run |
|---|---|---|---|
| `oilfield_supply_wells` | `sdr_check.py` | TWDB's WellReports layer within 5 mi of each parcel; `WellLevels.txt` and `WellTest.txt` in TWDB's `SDRDownload.zip` (the table with names is never opened) | `python3 platform/qa/sdr_check.py platform/etl/golden/oilfield_parcels.json data/sdr/raw/SDRDownload.zip OUT.json` |
| `usable_water_bound` | `casing_check.py` | RRC's GIS viewer surface points (layers 9, then 1) and RRC-Wellbore Casing (`u9m4-xnh6`), live | `python3 platform/qa/casing_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `disposal_wells` | `viewer_check.py` | RRC's GIS viewer, layers 4 (injection/disposal) and 3 (commercial disposal), by envelope | `python3 platform/qa/viewer_check.py platform/etl/golden/oilfield_parcels.json OUT.json` |
| `frac_activity` | `fracfocus_check.py` | FracFocus's `DisclosureList_1.csv` and `WaterSource_1.csv` in the zip; the county polygons; RRC's casing store, for the jobs placed by API number, and since round 5 RRC's GIS viewer (layers 9 and 1) and bottom locations (`uumf-5r4y`) read live for the wells that store lacks | `python3 platform/qa/fracfocus_check.py data/water/raw/fracfocus/FracFocusCSV.zip data/boundaries/tx_counties.geojson data/water/surface_casing.json.gz PLACED.json` |
| `frac_activity` (the jobs placed by API number) | `rrc_loc_check.py` | the jobs in `PLACED.json` against RRC's GIS viewer (layer 9) and RRC-Well Bottom Location (`uumf-5r4y`) | `python3 platform/qa/rrc_loc_check.py PLACED.json` |
| `orphan_wells` | `orphan_golden_check.py` | RRC's orphan-list zip, read as sheet XML, the name columns never touched; RRC's bottom spots (`uumf-5r4y`) and W-3 records (`wfzn-9fje`); since round 5, RRC's GIS viewer (layers 9 and 1) read live for the wells the list gives no position, kept within a mile of a county they name | `python3 platform/qa/orphan_golden_check.py data/water/raw/rrc_orphan/<zip> platform/etl/golden/oilfield_parcels.json OUT.json` |

**The other ten rows have no reader here yet:**
- `seismicity`, `oil_gas_wellbores`, `produced_water_permits`, `produced_water_chemistry`, `brackish_band`;
- `seismic_response_area`, `swd_screen`, `daily_injection`;
- `oilfield_demand`, `oilfield_water_quality`.

Each was re-read by hand, by queries run in the session. The golden file names the query behind every checked fact, in
its `source` text, for example "USGS ComCat tx2022wmmd" or "data.texas.gov givw-z9t4". So a fresh session repeats them
from there.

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

## The refresh driver's cases

`driver_cases.sh` runs `platform/refresh.sh`, as it is in this checkout, through nine cases on a stand-in repository. The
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
   step 42).

It exits 1 if any case comes out otherwise. Nothing touches the repository or GitHub.

    sh platform/qa/driver_cases.sh

## The clock

`as_of.sh DATE COMMAND...` runs a command with the calendar moved to `DATE`, keeping the time of day. It works through
`clock/sitecustomize.py`, which shifts `time.time()`. This is how the suites were checked as of a later date in round 4:

    sh platform/qa/as_of.sh 2026-12-31 python3 platform/etl/test_etl.py
    sh platform/qa/as_of.sh 2027-06-30 python3 platform/etl/goldenparcels.py --check

For the freshness statuses alone, `python3 platform/bulk/water_freshness.py --as-of DATE --check` says the same without a
shim, and writes nothing.
