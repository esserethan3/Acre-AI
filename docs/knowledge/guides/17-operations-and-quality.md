# Operations: running it, testing it, and keeping it honest

Sources: `platform/RUN.md` (the full command reference, copied as `ref-run-commands.md`), `.github/workflows/tests.yml`,
`platform/checks.sh`, `platform/launch_check.py`, `docs/AUTONOMY.md`, `platform/docs/deploy.md`, `requirements*.txt`,
and the docstrings of the QA tools.

## The stack

- **Python 3.11** (the suites; pinned in `requirements.txt`: numpy, shapely, pyproj, pyogrio, rasterio, openpyxl, PyYAML,
  scipy, pyshp, pillow). The engine itself is standard library + PyYAML, and several modules stay pure-stdlib on purpose
  because GDAL has no wheels on the operator's Python 3.14 machine (`stratmap_convert.py` uses pyshp; `landoverlay.py`
  and `tx_geom.py` need no GDAL or shapely).
- **Optional** (`requirements-optional.txt`): duckdb, pyarrow (the index), fastapi, uvicorn, python-multipart, httpx2 (the
  portal), fiona (counting a licensed export's formats in `county_inventory.py`), osmium (the OSM road build),
  construct/tabulate (the BRACS Access reader), brotli (some districts' proxies), py7zr (GAM grids).
- **Data stores**: files (`data/`, `cad_local/`), Parquet + DuckDB (the index), SQLite (the portal), PostGIS
  (`platform/docker-compose.yml`, `platform/db/schema.sql`: `parcels` + `parcel_scores`) for the older per-county path.
- **Front ends**: the static MapLibre map (`platform/app/`, vendored, no remote style — degrades to a blank ground if
  the basemap is unreachable), the portal single-page app, the public page (`platform/site/`).
- **Media**: Playwright + Chromium, ffmpeg, Kokoro TTS (local).
- **Other runners**: `platform/etl/gcp_startup.sh`, `wsl_setup.sh` (operator machines), `lgs_bigrun.sh`, `lgs_cycle.sh`.

## Tests and CI

`.github/workflows/tests.yml` runs on GitHub's ubuntu-24.04 runners, on a checkout with **none of the gitignored
county data** (fixtures and committed layers only), as two jobs: a **smoke job** on each pull request into main (the
fast suites, the golden parcels and the type check; a 15-minute limit), and the **full job** on each push to main,
nightly and on demand (every suite below and the type check; a 30-minute limit). A push or pull request that changes
only Markdown or `docs/` starts no run, and a pull request whose whole diff is data starts no smoke job.

| Suite | File |
|---|---|
| Syntax of every module | `python -m compileall` |
| ETL transform suite (offline; 45,939 lines and 9,011 checks on 2026-11-16) | `platform/etl/test_etl.py` |
| Map build suite (owns the popup contract: every `sitelines.LINES` row must reach the map) | `platform/bulk/test_tx_map.py` |
| App smoke (the real map in headless Chromium, the lead popup rendered) | `platform/bulk/smoke_app.py` |
| Presentation suite (the developer and oilfield presentations) | `platform/portal/test_present.py` |
| Golden parcels (the oilfield rows as checked by hand; 09-water.md) | `platform/etl/goldenparcels.py --check` |
| Engine regression (177 checks) | `landbacktest.py` |
| Develop-score dsl-2 (one check per error the Burnet audit demonstrated) | `platform/etl/test_dsl2.py` |
| Deed-records import, drive inspector, deed-index format | `platform/deeds/test_*.py` |
| Tax delinquency (the PII wall, semantic quarantine, every refusal) | `platform/delinquency/test_delinquency.py` |
| Portal end to end on a throwaway database and a two-parcel index | `platform/portal/test_portal.py` |
| Land records (surveys, permits, pay zones, matching, runsheet; offline) | `platform/portal/test_records.py` |
| Delivered archive (page counts, page route and resume, reconciliation, search; needs tesseract + poppler) | `platform/etl/test_archive.py` |
| Tenancy (customer A against customer B on every id-taking route; an outside consultant on every route) | `platform/portal/test_tenancy.py` |
| Portal browser smoke (uvicorn + headless Chromium through every page) | `platform/portal/smoke_portal.py` |
| Pyright over every module, held to the list of files not yet clean, which only shrinks | `sh platform/pyright.sh` |

`sh platform/checks.sh [--pyright]` runs the same list locally in CI's order and stops at the first failure; the map
suite checks that every workflow step appears in `checks.sh`, so the two cannot drift. **CI status** (2026-12-27):
both jobs run and pass. Main's full run after #366's merge (run 3848) took 26.1 of its 30 minutes, the ETL suite 9.5
of them and the portal's browser smoke 9.8; the smoke has read its two presentations side by side since then. Each
pull request's CI record, its smoke run and main's run after the merge, is kept in `platform/docs/oilfield-water.md`.
The scheduled refreshes have a workflow of their own (`oilfield-refresh.yml`, 09-water.md), which never runs the full
suites.

## Readiness and audit tools

- `platform/launch_check.py [--quick|--json]` — "could a paying customer be given ACRE AI right now?": LAUNCH READY or
  NOT LAUNCH READY with the exact reasons; critical checks (the real index readable, the store writable, a search
  returns parcels, a memo renders, a backup restores, tenancy holds) versus advisory ones.
- `platform/bulk/spotcheck.py` — random finished parcels read the way a buyer would, plus audits: `--markers` (absence
  markers vs their layers), `--redaction` (no owner or legal description reaches a memo), `--prose` (every sentence the
  product shows), `--index` (columns typed against their values), `--ranges`, `--exports`.
- `platform/bulk/jobrun.py` — what a long job is doing and whether it is alive (pid + start time from `/proc`, never a
  process-name pattern, which matches the waiter itself).
- `platform/bulk/water_freshness.py --check`, `python3 landspec.py` (stale and expiring rule facts),
  `platform/bulk/precision_audit.py`, `county_audit.py`, `acreage_audit.py`, `taxroll_audit.py`, `delinquency/cli.py status`.
- `platform/bulk/check_county_sources.py --due 60` — are the documents behind the county rules that lapse next still
  the ones that were read? Its answers keep the rules good or name what a person has to open (`docs/spec-freshness.md`).
- `platform/bulk/field_dictionary.py` (→ `site-fields.md`), `gate_table.py` (→ `gates.md`), `plan_coverage.py` (→ the
  intake ledger block), `build_water_county_coverage.py`, `build_water_gaps.py`, `deeds_coverage.py`, `coverage_doc.py` —
  the generated documents, rewritten from the data so they cannot disagree with it.

## Safe-write and resumability conventions

- `cadio.read/write` — temp file + fsync + atomic replace; refuses a write if the file changed underneath.
- `storeio.py` — publish a data store by replacing it, never by truncating it.
- Ledgers make every long job restartable: `.intake_done.json` (passes), `export_refresh.json` (exports),
  `.deeds.json`, the delinquency registry, page-level partial files for the archive reader.
- Large counties stream (Dallas 2.9 GB, Bexar 3.2 GB plain) under a shared memory budget.
- Never overwrite an enriched county file with a fresh conversion; add what is missing instead (`deficit_repair.py`).

## How the build is run (`docs/AUTONOMY.md`)

On "go", the top open item in `ROADMAP.md` is built end to end, run, committed and pushed to the feature branch
`claude/real-estate-scoring-platform-ncahlg`, and reported. **Green light** without asking: write/run/test code, build
connectors against free, public, terms-permitting data, update docs, commit and push to that branch. **Bright lines —
always ask first**: spend money; contact real people or agencies; scrape anything whose terms forbid it or bypass a login
or robots block; any owner outreach on a SENSITIVE parcel; send or publish anything outside the repo and private
artifacts; move capital or present output as investment, legal or tax advice; delete or overwrite data or history not
created in the session. (Parked by the operator in that file: visual/UI polish, at the time it was written.)

## Run (the short list)

```bash
python3 -m http.server -d platform/app 8080           # the static map, no database (committed datasets)
python3 platform/portal/app.py                         # the portal on :8300 (needs the index)
python3 platform/bulk/intake_chain.py --status         # where the passes stand
python3 platform/bulk/build_index.py --stale           # refresh the index
bash platform/bulk/refresh_leads.sh                    # the value-lead chain
sh platform/checks.sh                                  # every suite CI runs
python3 platform/launch_check.py --quick
```
