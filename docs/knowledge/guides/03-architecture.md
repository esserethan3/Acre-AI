# Architecture: how the pieces fit

The repository (`esserethan3/Acre-AI`, 2,108 commits since 2026-07-24; working branch
`claude/real-estate-scoring-platform-ncahlg`) holds two halves of one system: **the engine** at the root (the brain:
gates, sub-scores, bands, connectors) and **the platform** under `platform/` (the body: data passes, stores, the map,
the portal, the records pipelines, the films). Sources: `README.md`, `platform/README.md`, `platform/RUN.md`, and the
file map in `extended/code-*.md`.

## The flow, end to end

```
PUBLIC SOURCES (TxGIO, FEMA, USGS, TWDB, TCEQ, PUC, RRC, TxDOT, Census, EPA, ERCOT, EIA, county sites …)
   │
   ├─ platform/bulk/build_*.py (≈170 builders) ──────► data/  (overlays, water, facilities, hazards, market …)
   │                                                     + *.meta.json source records
   │
   ├─ txgio_pull.py / statewide_pull.py ──► cad_local/<County>.json   (the county files: system of record, gitignored)
   │        cad_service_pull, taxroll_import, deeds_refs, delinquency ──► <County>.cad_service / .taxroll / .deeds /
   │                                                                     .delinquency .json beside it
   │
   ├─ platform/bulk/*_bulk.py  (the intake passes, run by intake_chain.py) ──► parcel.* fields stamped into county files
   │
   ├─ platform/bulk/build_index.py ──► cad_local/index/<County>.parquet  (12.1 M parcels, 248 fields; DuckDB)
   │        build_tiles.py ──► cad_local/tiles/parcels.pmtiles
   │
   └─ county_rules.yaml + landspec.py (gates, yield bounds) + landscore/landcost/landfinance/landlocation
         + readiness / industrialscore / energyscore / solarscore / strategyscore / personas / criteria
                 │
                 ├─► portal (platform/portal/app.py): search funnel, Site Intelligence, memo, pipeline, monitor, API
                 │      reads the index + render-time readers (platform/etl/*.py) + site engines + sitelines sentences
                 ├─► lead exports (platform/etl/export_*.py) ──► platform/app/ map (static MapLibre)
                 ├─► PostGIS path (load_cad_local → score_to_db → export_scored) — the older per-county route
                 └─► films (platform/video/*) recorded from the running portal

RECORDS PROGRAMS: records_requests/ (prepared letters, trackers) · data/deeds, data/taxroll, data/tax_delinquency
(registries) · platform/deeds (drive import) · platform/etl/lgs_* (delivered-archive pipeline) · data/records/martin
```

## Three ways a parcel gets scored

1. **Deep, per parcel** — `score_parcel.py` with the live connectors in `landingest.py` (FEMA, 3DEP, CCN, OSRM, school,
   broadband, county CAD, GLO): every attribute fetched with provenance. For shortlists.
2. **Bulk, per county** — the intake passes stamp stored attributes; `score_to_db.py` / `strategyscore` score every
   parcel without network calls; unknowns widen the band honestly.
3. **Portal, per question** — DuckDB over the index for the funnel, then render-time readers and site engines for the
   page a customer opens.

## Directory map

| Path | What it holds |
|---|---|
| `/` (root) | the engine: `landspec.py`, `landscore.py`, `landcost.py`, `landfinance.py`, `landlocation.py`, `landingest.py`, `landfeeds.py`, `landoverlay.py`, `landtax.py`, `landbacktest.py`, `readiness.py`, `criteria.py`, `sentence.py`, `leftover.py`, `kept_patterns.py`, `strategyscore.py`, `industrialscore.py`, `energyscore.py`, `solarscore.py`, `personas.py`, `score_parcel.py`, `txgio_pull.py`, `kingsland_scan.py`, `build_scorecards.py`; `county_rules.yaml`; `README.md`, `ENGINE.md`, `ROADMAP.md`, `CLAUDE.md` |
| `platform/bulk/` (391 modules on 2026-11-16) | builders (`build_*`), intake passes (`*_bulk`), drivers (`intake_chain`, `refresh_exports`, `restamp_counties`), audits and repairs, screens (`value_screen`, `vet_leads`, `statewide_screen`, `large_tracts`), research (`ordinance_probe`, `research_queue`, district rule/fee/plan readers), request writers, safe I/O (`cadio`, `storeio`, `httpfile`, `zipremote`), test suites |
| `platform/etl/` (255 modules on 2026-11-16) | render-time readers (one per store), `sitelines.py` (one sentence per field), site engines (costs, underwrite, timeline, incentives, power_econ, values, assembly, wwcapacity, …), exporters, the taxroll pipeline, deed references and clerk registry, the `lgs_*` archive pipeline, skip trace, PostGIS loaders, `test_etl.py` |
| `platform/portal/` (47 modules) | the customer portal (`app.py`, `db.py`, `memo.py`, `present.py`, geometry/pads/concept, verification, research, data room, offers, knowledge, monitor, hooks, records desk), `static/` front end, test suites |
| `platform/deeds/` | the county-drive inspector, import and one deed-index format |
| `platform/delinquency/` (30 modules) | the 254-county delinquency registry and pipeline |
| `platform/qa/` (41 modules) | readers that check a refreshed store against its source; runner parity; line lint |
| `platform/video/` | film pipelines (`ctx`, `hcranch`, `devdemo`, `demo`, `statewide`, `landrecords`, `martin`, `showcase`, `hillcountry`) |
| `platform/app/` | the static map: `index.html`, `minerals.html`, `datasets.json`, 16 committed scored datasets (the Burnet one left with the Regrid purge), vendored MapLibre and PMTiles |
| `platform/site/` | acreai.com marketing page (static) |
| `platform/db/schema.sql`, `docker-compose.yml` | PostGIS schema (`parcels`, `parcel_scores`) and the local stack |
| `platform/scaffold/` | designed, not wired (the source-registry control plane) |
| `platform/docs/` (~100 docs) | method, coverage and run documents (copied into this pack as `ref-*.md`) |
| `docs/` | operating agreement, merge plan, licensing, call sheet, gap protocol, research notes, film documents |
| `data/` (12,313 files, 1.4 GB) | committed public datasets and registries (see `32-data-inventory.md`) |
| `sources/` (153 county folders) | the documents behind the county rules |
| `records_requests/` (620 files) | prepared requests, trackers, call logs, price sheets |
| `reports/` | generated reports (delinquency QA, etc.) |
| `cad_local/` (gitignored, ~5–18 GB depending on machine) | county files, the index, tiles, ledgers, raw downloads, the portal database, private cover lists |
| `.claude/skills/` | agent skills; the Acre-specific ones are `deal-document-intake-parser`, `property-condition-and-environmental-review`, `submarket-study`, `title-and-survey-reviewer` |
| `.github/workflows/`, `platform/checks.sh`, `platform/refresh.sh` | CI, the scheduled refreshes, local runs |

## Stores and what may leave them

| Store | Format | In git | May be served? |
|---|---|---|---|
| County files `cad_local/<County>.json` | dotted JSON per APN | no | never raw: owner, situs, mailing, legal stay inside |
| Statewide index `cad_local/index/` | Parquet per county | no | yes — no owner fields in it |
| Public layers `data/` | GeoJSON, JSON(.gz), Parquet, CSV, YAML, GeoTIFF, NPZ | yes | yes, with attribution |
| Portal database `cad_local/portal.sqlite` | SQLite | no | per workspace only |
| Lead exports `platform/app/leads_*` | GeoJSON | no | local use |
| Scored exports `platform/app/scored_*` | GeoJSON | yes | yes (engine output) |
| Archive caches `cad_local/archive/<County>.sqlite` | SQLite | no | the workspace's own desk |

## Design principles that shape the code

- **Pure standard library where it matters** (the engine, `landoverlay`, `tx_geom`, `stratmap_convert` via pyshp) so it
  runs on the operator's Windows/Python 3.14 machine where GDAL has no wheels.
- **Pull once, join locally**: no per-parcel network calls at bulk scale; every layer cached with its source record.
- **Atomic, resumable, ledgered**: `cadio`, `storeio`, intake and export ledgers, page-level partial files.
- **Generated documents** are rewritten from the data by their generators (coverage, gates, fields, sweeps).
- **One source per number**: `strategyscore.develop_lots` feeds the index, search, site page and memo; `sitelines` holds
  the one sentence every surface uses for a field.
- **Fact / estimate / confirm** on every figure; **unknown stays unknown** everywhere.
