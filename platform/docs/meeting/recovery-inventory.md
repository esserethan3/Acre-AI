# Recovery inventory

What is stored where, what survives what, and how to rebuild it. Written 2026-09-23 after the
container restarted at about 12:37 UTC and emptied `/dev/shm`. No credentials or signed URLs appear here.

## Where things live, and what survives what

| Location | Holds | Survives a container restart | Survives the end of the session |
|---|---|---|---|
| git remote, branch `claude/real-estate-scoring-platform-ncahlg` | code, docs, the committed data stores (`data/**`), meeting evidence (`platform/docs/meeting/evidence/`) | yes | yes — the only durable destination this session can write to |
| container root disk: `/home/user/Acre-AI` | the checkout, plus untracked runtime data: `cad_local/` (20 GB: 253 county files, the 2.5 GB criteria index, value screens, vets, tax rolls, sale lists, deeds) and `platform/app/leads_*` (the standalone map's exports) | yes (it survived the 2026-09-23 restart) | no — the container is reclaimed |
| container root disk: the session scratchpad under `/tmp/claude-0/…/scratchpad` | working files and measurement evidence (below) | yes | no |
| `/dev/shm` (16 GB RAM) | scratch space for large rewrites | **no** — emptied by every restart | no |

No other storage is available under the current authorization. The session's environment documentation names
no durable volume, and no connector, bucket or credential for one exists here. `/opt/rclone` is a read-only
mount holding one `rclone-filestore` binary with no configured remote. Nothing authorizes it as a backup
destination, so it was not used.

## What the 2026-09-23 restart erased

| Item | Size | Unique? | Status | How to recover |
|---|---|---|---|---|
| Research copies (`scratchpad/research`, moved to `/dev/shm/acre_scratch_moved/research` earlier the same day to free root disk) | 124 MB, 275 files. The largest: `hgsd_2025_agr.pdf` 28 MB, `kc_mp2023.pdf` 24 MB, `fbsd_2025_agr.pdf` 17 MB, `ocr/` 11 MB, `oz2elig.xlsx` 5.9 MB, `tceq_urls.txt` 4.0 MB, `donley15-16.pdf` 3.4 MB, `roll_head.csv` 3.2 MB | No. These were working copies of public documents: subsidence-district and groundwater-district reports, a TCEQ URL list, an Opportunity Zone eligibility workbook, OCR text of scanned plans, and a roll-export sample. What each one fed is committed (the water, subsidence and incentive stores). | **Lost.** No checksums were recorded for these copies, so a re-download can be checked against the committed stores built from them, but not byte for byte against the lost files. | Re-fetch from the source addresses the committed stores and builders record: `data/water/production_report_docs.json` lists 153 district report URLs, and the subsidence and incentive builders (`platform/bulk/build_subsidence*.py`, `build_incentives.py`) name their pages. Needed only if a source has to be re-extracted; the current release does not need one. |
| Rollback copies of the ten re-stamped counties (`/dev/shm/acre_work/orig`: the pre-re-stamp county files and index parquets for Dallas, Collin, Bexar, Tarrant, Williamson, Montgomery, Harris, Fort Bend, Travis, Denton) | ≈ 4.0 GB (3.0 GB of county files, 0.96 GB of index parquets, measured from the files that replaced them) | Yes: they were the only copy of the pre-re-stamp state | **Lost; not recoverable.** The D1 re-stamp can no longer be rolled back byte for byte. | Nothing to restore. The files that replaced them were checked again after the restart: all 10 match the SHA-256 recorded when each was swapped in (`evidence/d1/verify_restamp_sha.json`). The pre-re-stamp designation *values* survive as a column snapshot (`designations_before.parquet`, below). |
| NOAA sea-level-rise raw downloads (`/dev/shm/acre_raw/slr`) | size not recorded | No | Lost | `python3 platform/bulk/build_slr.py`. The rebuild is deterministic; the committed store is `data/hazards/slr_tx.json.gz`, sha256 prefix `b80413f5`. |
| `/dev/shm/acre_tmp` | scratch | No | Recreated | `mkdir -p /dev/shm/acre_tmp` (tests run with `TMPDIR` there) |

## Evidence kept, and where

| File | Size | sha256 (first 16) | Durable? |
|---|---|---|---|
| `platform/docs/meeting/evidence/d1/restamp_measure.json`: the statewide D1 measurement (fields changed, contradictions resolved, residuals by county) | 12 KB | see git | yes (committed) |
| `platform/docs/meeting/evidence/d1/restamp_result.json`: the ten-county re-stamp (records, stamped counts, index rows, checksums before and after) | 2 KB | see git | yes (committed) |
| `platform/docs/meeting/evidence/d1/verify_restamp_sha.json`: the post-restart checksum check of those ten files | 1 KB | see git | yes (committed) |
| scratchpad `designations_before.parquet`: every indexed parcel's designation columns before the re-stamp (12.43 M rows) | 61 MB | `691029439acb1c9b` | no (session lifetime). It holds parcel identifiers derived from licensed StratMap attributes, so it is not committed. |
| scratchpad `gcd_diff.json`, `gcd_real_diff.json`: the district comparison behind D1 | 11.7 MB, 0.9 MB | `793eb72f8d91491c`, `d89dba7d3b19480f` | no (session lifetime); the aggregate results are committed above |

### Added later on 2026-09-23 (precision re-stamp)

| File | Size | Durable? |
|---|---|---|
| `platform/docs/meeting/evidence/precision/audit_statewide.json`: the per-layer audit of the old simplified layers against the agencies' geometry at every indexed centroid (counts, counties, distance bands, a sample of examples by account id) | 27 KB+ | yes (committed) |
| `platform/docs/meeting/evidence/precision/verify_rebuilt_5counties.json`: the same audit of the rebuilt layers on Comal, Kendall, Bexar, Hays and Travis | 16 KB | yes (committed) |
| `/dev/shm/acre_prec/index_before.parquet`: every indexed parcel's designation and CCN columns before the precision re-stamp (12,461,694 rows) | 108 MB | **lost at the 17:25 UTC restart** (RAM scratch). A per-parcel before/after of the whole run cannot be rebuilt; D11 uses the pre-re-stamp audit as the baseline and the three-county before/after taken before the restart |
| `/dev/shm/acre_prec/raw`: the agencies' source files the audit read (PUC CCN zips, TWDB aquifer and PGMA zips, TCEQ Edwards and TxDOT city GeoJSON) | 81 MB | no; re-fetched by the builders |
| `platform/docs/meeting/evidence/precision/restamp_verify_statewide.json`: every stamp against the committed full-precision layer at every indexed centroid, after the re-stamp | small | yes (committed) |
| `platform/docs/meeting/evidence/precision/restamp_measure_partial_3counties.json`: before/after for Dallas, Collin and Bexar, taken before the restart | small | yes (committed) |
| `cad_local/restamp_ledger.json`, `cad_local/export_refresh.json`: the re-stamp and export-refresh ledgers | small | root disk (survives a restart, not the session) |

## Exposure that remains

- **`cad_local/` has no durable copy.** It is 20 GB of licensed, derived runtime data and cannot be committed.
  If this container is reclaimed, it is rebuilt from public sources by the pipeline in `platform/RUN.md`. That
  means many hours of downloads and passes, and some sources may have changed in the meantime. This exposure
  existed before today; the restart did not create it.
- **The standalone map's exports (`platform/app/leads_*`)** are derived. They are rebuilt by
  `python3 platform/bulk/refresh_exports.py --run <run id>`, which is resumable and validates each file
  before replacing it. `--reconcile OUT.json --deep` then checks them. The 2026-09-23/24 statewide run took
  about 4 h on this host (B7 in the gap register).
- **Scratchpad evidence** lasts only as long as the session.

The smallest missing resource: an authorized private storage location of about 25 GB (for example a bucket
or volume the owner provisions), with its credential supplied through the environment's secret settings.
Asking for it is the owner's call; nothing here provisions or buys one.

## Restoring

1. Code, docs and committed stores: clone the repository and check out the branch.
2. `cad_local/`: follow `platform/RUN.md` (county pulls, then the intake chain and passes), then
   `python3 platform/bulk/build_index.py`.
3. Lead exports: `bash platform/bulk/refresh_leads.sh`, then `python3 platform/etl/export_industrial_leads.py --all`.
4. Research documents: re-fetch from the URLs recorded in the committed stores, only when a source must be re-extracted.
