# Texas Mineral Desk — Onboarding Guide

*For a new person, or a second machine, picking up the Texas Mineral Desk platform (the code still calls it the
"Permian Mineral Desk" in places). Written 12 Nov 2026 from the code in `Texas GLO Project\db`, `scripts` and
`ocr_pre1993`.*

The platform turns public Texas data into a parcel-level map: for any survey tract it shows who owns the minerals and
surface, what leases are recorded, whether they are still held, what wells and production sit on it, and what it is worth.

- **Database:** PostgreSQL 16 + PostGIS 3.4 in Docker (`permian-db`), about 25 GB.
- **API:** FastAPI, run on the host with uvicorn.
- **Front end:** MapLibre GL. The analyst map is at `http://localhost:8000/` and the subscriber app at `/app/`.
- **Inputs:** RRC well and production files, GLO state-minerals layers, TxGIO/StratMap parcels, appraisal-district (CAD)
  mineral rolls, and county-clerk bulk deliveries (indexes plus scanned images).

---

## 1. Folder map

All paths are relative to `C:\Users\<you>\OneDrive\Desktop\Texas GLO Project`.

| Folder | What's in it |
|---|---|
| `db\` | **The application.** `docker-compose.yml`, `.env`, `requirements.txt`, `restart_app.bat` |
| `db\schema\` | Numbered SQL migrations (`001_…` to `068_…`) plus `_xxx_load\` folders that extract steps write COPY files into |
| `db\api\` | FastAPI routers: `main.py`, `tiles.py`, `clerk_api.py`, `title_api.py`, `hbp_api.py`, `gap_api.py`, … |
| `db\web\` | The front end |
| `db\load\` | Loaders and extractors for statewide/public data: RRC, GLO, CAD, TWDB |
| `db\clerk\` | County-clerk records pipeline: per-county YAML plus format adapters |
| `db\pipeline\` | The per-county orchestrator, lease rules engine and Claude API readers |
| `db\title\` | Title report tooling and parcel-to-lot links |
| `db\_q\` | Query-runner drop folder (see §3.5) |
| `scripts\` | Builders and format converters: CAD roll parsers, RRC tools, pay zones |
| `ocr_pre1993\` | Docker OCR kit (tesseract) for scanned books and the lease queue |
| `data\raw\`, `data\processed\` | Source downloads and intermediate outputs (large; not code) |
| `output\` | Published maps, analyses and the war map |

**County clerk images are not in this folder.** Each county's delivery lives on an external drive (the My Passport
drive) at `E:\Winkler`, `E:\Andrews`, `E:\Howard`, `E:\Glasscock`, `E:\Reagan`, and so on. Martin is the exception: it
sits in `data\raw\LGS`.

> **Cleanup note:** many code files have siblings named `*.pre-xxx`, `*.v1` or `*.bak`. These are hand-made backups
> from before an edit. They are never imported, so ignore them; they should go once the code is in git.

---

## 2. Setting up a machine

### 2.1 Install

1. **Docker Desktop**, which runs the database and the OCR containers.
2. **Python 3.12 or later.** The main PC runs 3.14. Use `python -m pip` rather than bare `pip`.
3. **Poppler** (`pdftotext`) if you'll run the CAD PDF parsers on Windows. The OCR container already has it.
4. **Python packages**, from the `db` folder:

```powershell
cd "C:\Users\<you>\OneDrive\Desktop\Texas GLO Project\db"
python -m pip install -r requirements.txt
python -m pip install openpyxl reportlab pyyaml      # used by the code but missing from requirements.txt
```

`requirements.txt` holds `psycopg[binary]`, `psycopg_pool`, `fastapi`, `uvicorn[standard]`, `pypdf` and `pillow`.
`openpyxl` is needed by the clerk Excel adapters, `reportlab` by the title reports, and `pyyaml` by the clerk and
pipeline county files.

There is no geopandas or GDAL anywhere; they would not install. Shapefiles are read with `scripts\shapelib.py`, and
spatial work happens in PostGIS.

### 2.2 Configure `db\.env`

Copy `.env.example` to `.env`. These are the settings everything reads:

| Setting | Meaning |
|---|---|
| `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` | Where the database is. The defaults are `localhost:5432`, `permian`/`permian`/`permian` |
| `PERMIAN_DSN` | One connection string that overrides the parts above, e.g. `postgresql://permian:PASS@192.168.1.20:5432/permian` |
| `PERMIAN_POOL_MAX`, `PERMIAN_STATEMENT_TIMEOUT_MS` | API connection pool size and query timeout |
| `PERMIAN_CORS` | Allowed origins; `*` for local work |
| `CLERK_ROOT_<fips>` | *(optional)* Where a county's clerk images sit on **this** machine, e.g. `CLERK_ROOT_48495=F:\Winkler`. Overrides `root:` in that county's YAML |
| `ANTHROPIC_API_KEY` | Needed only for the Claude readers (lease_api, lease_batch, idx_transcribe, dt_extract, title_doc_read) |

Check the Claude key without sending any lease text with `python -m pipeline.check_api_key`.

### 2.3 Start it

Double-click `db\restart_app.bat`. It:

1. stops anything already on port 8000;
2. runs `docker compose up -d db dbq`;
3. waits for `pg_isready`;
4. starts uvicorn in a new window and opens `http://localhost:8000/app/`.

The same thing by hand:

```powershell
cd db
docker compose up -d db
python -m uvicorn api.main:app --port 8000
```

A brand-new empty database needs the schema loaded in order: `001` to `005` first, then the rest as their features are
used (see `db\README.md`). In practice, **restore a dump instead** (§3.2).

---

## 3. Running on two machines

### 3.1 The model: one database, many workers

- **Database host:** one PC runs `permian-db` and the app. Leave it on.
- **Workers:** any PC that runs extraction or pipeline jobs. Set `PERMIAN_DSN` in that PC's `db\.env` to point at the
  database host. Each worker has its own county drives plugged in.

**Before opening the database to the network:**

1. Change the password. The default is `permian`/`permian`. Set the new password with
   `ALTER USER permian PASSWORD '…'`, then update `.env` on every machine.
2. Allow inbound TCP 5432 in Windows Firewall on the database host, for your private network only.
3. Give the database host a fixed local IP address (a DHCP reservation on the router).

### 3.2 Moving or copying the database

Export on the current host (this works while the app is running):

```powershell
docker exec permian-db pg_dump -U permian -d permian -Fc -f /tmp/permian.dump
docker cp permian-db:/tmp/permian.dump C:\permian.dump
```

Use `C:\`, not OneDrive. Then on the new host, after `docker compose up -d db`:

```powershell
docker cp C:\permian.dump permian-db:/tmp/permian.dump
docker exec permian-db pg_restore -U permian -d permian -j 4 /tmp/permian.dump
```

Both sides use the same image (`postgis/postgis:16-3.4`). Stop the old copy afterwards so the two don't drift apart.

### 3.3 Clerk images on a worker

The app and the OCR job find images through the county root: the `CLERK_ROOT_<fips>` setting if present, otherwise
`root:` in `db\clerk\counties\<county>.yaml`, which currently says `E:/…`.

- If the drive mounts as a different letter, set `CLERK_ROOT_<fips>` instead of editing the YAML.
- The app's document viewer only shows images for counties whose drive is attached **to the machine running the API**.

### 3.4 Known changes needed for a worker

These still assume a single machine. Fix them before running them anywhere other than the database host:

- `pipeline\run_county.ps1` and `ocr_pre1993\start_lease_ocr.bat` start the OCR container **without** passing
  `PERMIAN_DSN`, so the container uses its default, which is the local machine's database. On a worker, add
  `-e PERMIAN_DSN=postgresql://permian:PASS@<db-host-ip>:5432/permian` to the `docker run` line.
- `run_county.ps1` defaults to `-ImageRoot "E:\Winkler"`, and the `.bat` launchers hard-code drive letters. Pass
  `-ImageRoot` explicitly.
- `-WaitForMartin` reads a status file that only exists on the machine that ran Martin. Don't use it on a worker.
- **One county, one worker.** Two machines OCRing the same county at once will claim the same lease queue.
  `run_county.ps1` keeps a lock file, but that file is per machine, so it doesn't stop the other PC.

### 3.5 The query runner (`dbq`)

`dbq` is a second container that polls `db\_q\`. Drop `name.sql` there and within seconds `name.sql.out` appears
beside it. It exists so tools that can't reach port 5432 can still run SQL. Several extract steps also write load
scripts there.

---

## 4. How data flows

```
 RRC county GIS + TxGIO parcels ──► scripts\build_county_layers.py ─┐
                                    db\load\load_statewide.py ───────┼─► county, survey_tract, well, parcel
 CAD mineral roll ──► (converter) ──► db\load\load_minerals.py ──────┤   mineral_owner, mineral_interest, lease_sheet
 RRC production / permits / wellbore ─► db\load\*_extract.py ────────┤   production, permit, wellbore
 GLO state leases / land grants ──────► glo_state_load / glo_grants ─┤
 County clerk delivery ──► db\clerk (adapter per format) ────────────┤   instrument, instrument_party/legal/ref
 Scanned leases ──► OCR (Docker) ──► rules engine ──► Claude API ────┘   lease_ocr_text, lease_terms, lease_verdict
                                                                     │
                     schema\005_link.sql + pipeline stages ──────────┴─► tract value, HBP, availability, gaps, coverage
```

The per-county orchestrator ties the clerk and lease steps together:

```powershell
cd db
$env:PERMIAN_DSN = "postgresql://permian:permian@localhost:5432/permian"
python -m pipeline 48317 status            # what has run for Martin
python -m pipeline 48317 plan              # what would run
python -m pipeline 48317 run               # every enabled stage, stopping on a failure
python -m pipeline 48317 run --from lease_rules
python -m pipeline 48317 coverage
```

Stages are defined in `pipeline\stages.yaml` and per-county settings in `pipeline\counties\<fips>.yaml`. Counties
configured so far: 48003 Andrews, 48173 Glasscock, 48227 Howard, 48317 Martin, 48495 Winkler.

---

## 5. Extraction packages, with examples

Every extractor we've used for county data. Run `scripts\…` from the project folder and `db\…` modules from the
`db` folder. Most loaders accept `--emit-dir DIR`, which writes COPY files instead of connecting to the database.

### 5.1 RRC wells, survey grid and parcels

| Tool | Reads | Example |
|---|---|---|
| `scripts\recover_truncated_rrc_zip.py` | A cut-off RRC MFT county-layers download (no central directory) | `python scripts\recover_truncated_rrc_zip.py documents_20260831.zip --extract 227 data\raw\rrc_county_layers` |
| `scripts\shapelib.py` | Shapefile + DBF reader with no dependencies, used by the builders | `from shapelib import read_dbf, read_shapes` |
| `scripts\build_county_layers.py` | RRC county bundle (`well###s/b/l`, `surv###p`) + TxGIO parcels + `rrc_api_master.csv` → map JSON | `python scripts\build_county_layers.py 329 48329 Midland` |
| `db\load\load_county.py` | That JSON → `county`, `survey_tract`, `well`, `parcel` | `python db\load\load_county.py 48329 --data output\permian_poc\data` |
| `db\load\load_statewide.py` | Every county straight from the RRC Atlas zips + TxGIO, resumable | `python db\load\load_statewide.py --atlas "C:\Users\<you>\OneDrive\Desktop\Atlas\RRC - All Layers"` |
| `db\load\load_context.py` | All 254 county outlines + the state boundary | `python db\load\load_context.py --data ..\output\permian_poc\data` |
| `db\load\load_laterals.py` | Horizontal laterals with API numbers (`well###l`) | `python load\load_laterals.py --atlas "C:\…\Atlas\RRC - All Layers"` |
| `scripts\lateral_tract_split.py` | Splits each lateral across the tracts it crosses (feet, share %) | `python scripts\lateral_tract_split.py --rrc 317 --fips 48317 --out data\processed\rrc_wellbore` |

**Things to know about this data:**
- RRC layers are NAD27. The well DBFs carry both NAD27 and NAD83 coordinates, so the shift is derived from the data.
- TxGIO parcel shapefiles are **not** in a consistent projection: Martin and Dawson are Web Mercator, while Andrews,
  Ector, Howard and Midland are lon/lat. The builders read the `.prj` file. If the well-in-parcel rate comes out at
  0%, the projection is wrong.
- Use the per-feature `fips` property, never the file name. The old `map_data\parcels\48XXX.geojson` files are
  mislabeled.
- The RRC county number is the odd FIPS code (317 = Martin); the 5-digit FIPS is `48` plus that code.

### 5.2 RRC production, permits and wellbore

| Tool | Reads | Example |
|---|---|---|
| `db\load\pdq_extract.py` | RRC PDQ dump zip (`OG_LEASE_CYCLE`, `OG_WELL_COMPLETION`) without unzipping | `python load\pdq_extract.py PDQ_DSV.zip --months 36` then `docker exec permian-db psql -U permian -d permian -f /schema/_prod_load/_load.sql` |
| `db\load\load_production.py` | Older path: TSV from `RRC_Production_Data.csv` (PDQ district codes remapped) | `python load\load_production.py prod.tsv` |
| `db\load\permit_extract.py` | W-1 drilling permit master `daf420.dat.*` (manual OGA049M) | `python load\permit_extract.py permits.zip` → `schema\_permit_load\` |
| `db\load\permit_pending_extract.py` | "Drilling Permits Pending Approval" twice-daily files | `python load\permit_pending_extract.py pending.zip` (`refresh_permits.bat` runs it) |
| `scripts\parse_dbf900.py` | RRC Full Wellbore `dbf900.txt.gz`: W-2 tops, perforations, plugs | `python scripts\parse_dbf900.py --src dbf900.txt.gz --out data\processed\rrc_wellbore --counties 317,495` |
| `scripts\wellbore_payzones_v2.py` | Wellbore CSVs + the lateral split → landing bench per well, depth profile per tract | `python scripts\wellbore_payzones_v2.py --rrc 317 --fips 48317 --wb data\processed\rrc_wellbore --out data\processed\rrc_wellbore` |

`rrc.texas.gov` cannot be reached from Claude's shells. Download RRC files by hand in a browser.

### 5.3 GLO and TWDB

| Tool | Reads | Example |
|---|---|---|
| `db\load\glo_state_load.py` | GLO ArcGIS GeoJSON: active/inactive state leases and units, PSF lands, nominated tracts | `python load\glo_state_load.py` (reads `data\raw\glo_state_minerals\glo_<county>_<layer>.geojson`) |
| `db\pipeline\glo_grants.py` | GLO land-grant harvest CSV (one patent record per abstract) | `python -m pipeline.glo_grants 48317` or `--emit` for SQL |
| `db\load\water_extract.py` | TWDB `SDRDownload.zip` + `GWDBDownload.zip` from Downloads | `python load\water_extract.py sdr gwdb levels wq` |
| `db\load\lith_extract.py` | TWDB lithology and strata tables | `python load\lith_extract.py` |

### 5.4 CAD mineral rolls (appraisal districts)

Every roll is converted into **one shape**: the Pritchard & Abbott 2,260-byte flat file plus a lease-sheet CSV. That way
`db\load\load_minerals.py` is the only loader. Choose the converter by who appraises the county:

| Appraiser / format | Counties | Converter | Example |
|---|---|---|---|
| **P&A, usable flat file** | Martin, Midland, Dawson, Reagan, Sterling, Ward, Winkler, Loving | none (already flat) | see the loader example below |
| **P&A appraisal PDF** (per-lease valuation model) | all P&A counties | `scripts\pa_appraisal_pdf_to_csv.py` | `python scripts\pa_appraisal_pdf_to_csv.py "6. YR X YR APPRAISALS.PDF" --county 48317 --out data\processed\martin_cad` |
| **P&A CSV** (flat file missing or truncated) | Upton, Borden | `scripts\pa_csv_to_flat.py` | `python scripts\pa_csv_to_flat.py upton.zip -o C:\permian_scratch\upton_flat.txt --out-leases …` |
| **True Automation PACS** (`APPRAISAL_INFO.TXT`) | Andrews, Gaines, Yoakum, Reeves | `scripts\pacs_to_flat.py` | `python scripts\pacs_to_flat.py 48003 andrews.zip --out-flat C:\permian_scratch\andrews_flat.txt --out-leases data\processed\andrews_cad\andrews_leases.csv --rrc-county 3` |
| **T.Y. Pickett PDF roll** | Crane, Irion, Glasscock | `scripts\pickett_pdf_to_rows.py` then `scripts\pickett_rows_to_flat.py` | `python scripts\pickett_pdf_to_rows.py 48103 crane_roll.pdf -o crane_interests.csv`<br>`python scripts\pickett_rows_to_flat.py 48103 crane_interests.csv --out-flat C:\permian_scratch\crane_flat.txt --out-leases data\processed\crane_cad\crane_leases.csv` |
| **Named-column spreadsheet** (xlsx/CSV) | Howard, Ector | `scripts\xlsx_rows_to_flat.py` (column maps live in `COLMAPS`; pick one with `--layout`) | `python scripts\xlsx_rows_to_flat.py 48227 howard.xlsx --layout howard --out-flat C:\permian_scratch\howard_flat.txt --out-leases data\processed\howard_cad\howard_leases.csv`<br>Ector: `48135 ector.xlsx --layout ector …` |
| **Packed legal string** | Mitchell | `scripts\mitchell_csv_to_flat.py` | `python scripts\mitchell_csv_to_flat.py 48335 MITCHELL.csv --out-flat C:\permian_scratch\mitchell_flat.txt --out-leases …` |

**Loading a roll:**

```powershell
python db\load\load_minerals.py 48329 `
  --flat   "C:\permian_scratch\midland\3. MINERAL DATA FLAT TEXT FILE.TXT" `
  --leases data\processed\midland_cad\6_yr_x_yr_appraisals_leases.csv `
  --years  data\processed\midland_cad\6_yr_x_yr_appraisals_lease_years.csv
docker exec permian-db psql -U permian -d permian -f /schema/005_link.sql   # place interests on tracts, apportion value
```

**Batch wrappers:** these pick the converter, write to `C:\permian_scratch`, load the roll, then delete the extract.

```powershell
powershell -ExecutionPolicy Bypass -File db\load_pa_counties.ps1 -Counties dawson,ward
powershell -ExecutionPolicy Bypass -File db\load_converted_counties.ps1 -Counties crane,andrews -Link
```

**Other roll tools:**
- `scripts\parse_cad_mineral_roll.py` is the original standalone P&A parser, which writes an owner CSV:
  `python scripts\parse_cad_mineral_roll.py "<flat file>" 48317 martin_owners.csv`
- `db\load\load_parcel_values.py` adds surface values from the CAD real and personal roll, for counties whose
  StratMap values are zero:
  `python db\load\load_parcel_values.py 48317 --roll data\raw\martin_cad\2026_martin_cad_real_personal_roll.csv`

**Rules for mineral rolls:**
- Check that the record length is **2,260** before trusting a P&A flat file from a new county.
- Records flagged confidential under Tax Code §25.025 are dropped by the loader and must never be published.
- The roll's EMAIL field holds tax agents only, so it is useless for owner outreach.
- A CAD's appraisal report includes leases the RRC places in **other** counties. Those are filtered out by
  `rrc_county_code`.
- CAD websites cannot be reached from Claude's shells. Download rolls by hand.

### 5.5 County clerk deliveries

Each county is described by a YAML file in `db\clerk\counties\` that names its root folder, its adapters and its
document-type mappings. Common commands:

```powershell
cd db
python -m clerk <county> inventory      # resumable; --budget 900 stops after 15 min
python -m clerk <county> extract        # all adapters in the YAML; caches by file fingerprint
python -m clerk <county> load           # stage + schema\019_clerk_merge.sql + link to tracts
python -m clerk <county> all
```

Then check the result: `SELECT * FROM v_clerk_scorecard;`

| Delivery format | Counties | Adapter / module | Example |
|---|---|---|---|
| **Document-level index CSV + one TIFF per document** (`"Document Number","Book/Vol/Page",…,"Image Path"`) | Winkler, Andrews, Howard | `clerk\adapters\doc_csv_index.py` | `python -m clerk winkler all` |
| **Clerk-system text-PDF index** (REFER/NUMBR/VOL/PAGE columns, 1993+) | Martin | `clerk\adapters\opr_text_index.py` | `python -m clerk martin extract --adapter opr_text_index` |
| **Probate cause index, Excel** | Martin | `clerk\adapters\probate_xlsx.py` | `python -m clerk martin extract --adapter probate_xlsx` |
| **District court civil index, Excel** | Martin | `clerk\adapters\dcm_xlsx.py` | `python -m clerk martin extract --adapter dcm_xlsx` |
| **One XML per document (KOFILE)**, flat and `Recording\YYYY\Mon\DD` layouts | Glasscock (also the Fort Bend Record Decoder POC) | `clerk\kofile_xml.py` | `python -m clerk.kofile_xml glasscock --out schema\_clerk_load_gc`<br>`docker exec permian-db psql -U permian -d permian -f /schema/_clerk_load_gc/load_glasscock.sql` |
| **Tab-separated per-book index (one row per party)** + OPR `IndexDocs.txt`/`IndexParties.txt` | Reagan | `clerk\reagan_idx.py` | `python -m clerk.reagan_idx reagan --out schema\_clerk_load_rg` (or `extract_reagan.bat`), then load `schema/_clerk_load_rg/load_reagan.sql` |
| **Handwritten General Index pages** (Claude vision) | Martin | `pipeline\idx_transcribe.py` → `clerk\adapters\index_transcript.py` | `python -m pipeline.idx_transcribe submit C:\permian_scratch\idx_pages`<br>`python -m pipeline.idx_transcribe collect C:\permian_scratch\idx_pages --wait` |
| **Index-book letter-group finding aid** (tagged by eye) | Martin | `clerk\tools\index_sheets.py` → `clerk\adapters\index_book_reads.py` | `python -m clerk.tools.index_sheets martin tiles --budget 150`<br>`python -m clerk.tools.index_sheets martin sheets --step 2` |
| **Page typing** (typed / form / handwritten / blank) for scanned volumes | Martin | `clerk\tools\page_sample.py` → `clerk\adapters\page_class.py` | `python -m clerk.tools.page_sample martin sample --per 6`<br>`python -m clerk.tools.page_sample martin score` |
| **Hand-written legal descriptions** in the General Index | Martin | `clerk\adapters\idx_legal.py` (used by the index adapters) | — |
| **Hand-abstracted pre-1993 instruments + GLO patents** | Martin top-10 package | `clerk\tools\pre1993_load.py` | `python -m clerk.tools.pre1993_load` → `_q\pre1993_load.sql` |

**Adding a county with a format we've already seen:**

1. Copy the YAML of a county with the same format (e.g. `winkler.yaml` for CSV + TIFF).
2. Set `county_fips`, `name`, `root` and `received`.
3. Fill in `type_overrides` for that county's document codes. Check them against sample rows first.
4. Optionally use `skip_types` and `skip_doc_prefix` to drop vital records (Howard skips `V-…` documents).
5. Run `python -m clerk <county> all`.

**A new format** gets a new module in `clerk\adapters\` that exposes `NAME` and `extract(path, ctx, emit)`, registered
in `adapters\__init__.py`. Names, dates, document types and book/page citations are normalised by the shared
`clerk\normalize.py`. Change that file only with a test (`python -m clerk.tests.test_opr_index`).

### 5.6 OCR and document reading

| Tool | What it does | Example |
|---|---|---|
| `ocr_pre1993\ocr_books.py` (Docker `lgs-ocr`) | OCRs typed pre-1993 book PDFs to JSONL per volume; resumable | `ocr_pre1993\start_ocr.bat` · `status_ocr.bat` · `stop_ocr.bat` |
| `ocr_pre1993\ocr_leases.py` (Docker) | OCRs the lease queue (`lease_target`) straight into `lease_ocr_text` | `ocr_pre1993\start_lease_ocr.bat 48495` or `python -m pipeline.lease_ocr_job 48317` |
| `pipeline\lease_rules.py` (+ `lease_rules_engine.py`) | Regex engine for term, royalty, Pugh, depth, shut-in, cessation and pooling; sends unsettled leases to the API queue | `python -m pipeline.lease_rules 48317` |
| `pipeline\lease_api.py` | Claude reads queued leases one at a time | `python -m pipeline.lease_api 48317 --dry-run` then without `--dry-run` |
| `pipeline\lease_batch.py` | The same through Message Batches (half price, results within 24 h) | `python -m pipeline.lease_batch 48317 submit --max-priority 1`<br>`python -m pipeline.lease_batch 48317 collect --wait` |
| `pipeline\lease_rule_stage.py` (+ `lease_rule_parse.py`) | Royalty and depth terms → structured `lease_rule` rows; no API | `python -m pipeline.lease_rule_stage 48317` |
| `pipeline\pre93_text.py` / `pre93_emit.py` | Loads book OCR and ties each page to the tracts it mentions | `python -m pipeline.pre93_text 48317` |
| `pipeline\legal_refs.py` | Pulls section/block/township and abstract out of OCR text (shared helper) | — |
| `pipeline\deed_legals.py` | Land description from the OCR'd first page of index-only deeds | `python -m pipeline.deed_legals deed_text.csv parties.csv out\` |
| `pipeline\dt_extract.py` | Martin's pre-1991 Deeds of Trust (no index exists) read from book OCR | `python -m pipeline.dt_extract test --vol 110` · `submit --vols 70-132` · `collect --wait` |
| `pipeline\title_doc_read.py` | Claude reads the documents behind a title report's open items (needs the app running) | `python -m pipeline.title_doc_read title\report\v3_targets.json --dry-run` |
| `pipeline\eval_models.py` | Compares Claude models on hand-read leases before choosing one | `python -m pipeline.eval_models --n 100 --models claude-haiku-5-5,claude-sonnet-5-5` |
| `scripts\lease_extract_pages.py` | Cuts each target instrument's pages out of OPR volume PDFs | `python scripts\lease_extract_pages.py targets.csv data\raw\LGS out\` |
| `title\build_links.py` (+ `title\lots.py`) | Links CAD parcels to clerk documents on the same town lot | `python -m title.build_links title_parcels.csv title_lots.csv out\` |

**Full unattended run for one county:**

```powershell
powershell -File db\pipeline\run_county.ps1 -Fips 48495 -ImageRoot "E:\Winkler"
```

This runs lease OCR (priority 1) → rules → Claude batch → re-score → OCR the rest → rules → batch → re-score.
Progress is written to `db\pipeline\logs\run_all_status.txt`. Add `-NoApi` to skip the Claude steps.

---

## 6. Gotchas

- **OneDrive is slow for big writes.** Extract and convert in `C:\permian_scratch`, then load from there.
- **PowerShell is not Command Prompt.** Use `$env:VAR`, not `%VAR%`. Single-quote anything containing `$`
  (e.g. `'$RECYCLE.BIN'`).
- **PowerShell variable names ignore case.** `$fips` and `$FIPS` are the same variable, which has already broken two
  load scripts.
- **Run `ANALYZE` after a bulk load.** A fresh table without statistics made one query take 1 h 46 min; after
  ANALYZE it took 5.6 s.
- **psycopg:** cast bare parameters (`%s::text`) in `IS NULL` tests, and never set `row_factory` on a pooled
  connection.
- **Partial joins:** when a join is only partly reliable (e.g. fuzzy lease-name matching), label its coverage and keep
  it secondary in the UI.
- **The Claude readers cost money.** Run with `--dry-run` first to see the token estimate, and prefer `lease_batch`
  (half price) for anything large.
- **Known bad file:** `data\processed\rrc_formatB2_well_records.csv` is field-shifted and unusable.

---

## 7. Where to look next

- `db\README.md`: database setup and schema order.
- `db\clerk\README.md`: the clerk pipeline in depth.
- `db\pipeline\README.md`: stages and lease reading accuracy.
- `_DEV_HANDOFF_20261022\README.md`: the October developer handoff copy (code only).
- Artifacts: *Lease Gap Logic* and *Texas Mineral Desk User Map* on claude.ai.
