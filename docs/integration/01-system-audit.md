# 01 — System audit

Read-only audit of both systems as they stood on 2026-12-18, verified against code, schemas and data rather than
their documentation. Line references are to the files as of `main` 5327d2ec. No person's name is recorded here.

## Acre AI (this repository)

**Portal** — `platform/portal/app.py`, one FastAPI process (`python3 platform/portal/app.py`, port 8300), SQLite
in WAL mode behind one serialised connection, so one instance per database. 190 routes (98 GET, 66 POST,
12 PATCH, 14 DELETE): sign-in and sessions, search (`/api/search*`, `/api/locate`), the site page
(`/api/site/{county}/{apn}` and about thirty sub-routes: evidence, outline, geometry, pads, concept, underwrite,
scenarios, timeline, encumbrances, aerial, changes, values, market, incentives, power, documents, research,
acquisition, offers, tasks), assembly (`/api/assemble`), the land records desk (`/api/records/*`,
`/api/archive/{county}/*`, `/api/records/dossier/*`), the workspace (projects, pipeline, saved searches, alerts,
tasks, watches), reports (`/api/reports*`, packets, share links), admin, and ten bearer-key routes under
`/api/v1/*` documented in `platform/docs/api.md`. Static pages under `/static`, vendored MapLibre under `/vendor`.

**Access control** — scrypt passwords, an httponly `acre_session` cookie (14-day sessions stored as a hash),
optional TOTP, bearer keys (`acre_…`, hashed, write scope for analysts, read for viewers). Roles admin, analyst,
viewer and external; every query filters by `workspace_id`; external users see only their projects. Workspace
plans (`workspaces.plan`, default `pilot`) are shown but were never enforced before this work. Rate limits are
kept in memory. An activity log records writes.

**Scoring** — `readiness.py`: six weighted components per target, unknown inputs dropped and the rest
renormalised with a coverage figure, hard fails give LIKELY NO-GO. `landscore.py`: gates, then six sub-scores,
missing inputs imputed with a wider band. The Readiness Water component is separate from the oilfield water lens
(`present.py`, `ACRE_PRESENTATION=oilfield`). This integration reads both and changes neither.

**Parcels and maps** — the statewide parcel index (`cad_local/index/*.parquet`, about 12.1M parcels claimed) is
licensed roll data and is **not on this machine**; neither are the outline cache or the map tiles. The repository
holds `data/inventory/statewide_large_tracts.csv.gz` (large tracts with legal, polygon and acquisition acres and
a centroid) and the overlays read by `landoverlay.Overlays()` (districts, aquifers, GMAs, planning regions).
Parcel outlines are fetched live per site from TxGIO StratMap by `outline.py`.

**Land records** — `data/records/martin/` holds the Martin County archive's manifest (18 series, 1,496,730
pages), index-book readings (309,269 rows), 389 instrument files, reconciliation (2026-10-21: 347,085 index
entries, 46,421 confirmed), links (164,858 citations; 212,532 document-to-account links over 446 accounts) and one
research dossier, `dossiers/sec70-blk-b/`. The dossier's exported package (register, gaps, findings) is in
`docs/video/acre-ai-martin/exports/`, made 2026-10-16. No human review is recorded anywhere in the archive.

**Tests and CI** — plain Python scripts with `check()`; `platform/checks.sh` is the local gate (it omits
`test_archive`); GitHub Actions runs a smoke job per pull request and a full job on `main` and nightly.

**Security findings (none introduced by this work; the second is fixed on this branch)**

1. The records, archive and dossier routes need only a sign-in: no plan check, reachable by bearer keys, and they
   return the clerk index's party names, which `platform/docs/api.md` says the API does not.
2. Fixed on this branch (2026-12-18): three records-desk write routes had no role check, so a viewer or a
   read-only key could save a records search, set a note on an instrument or keep a copy request. They now need
   an admin or analyst; pricing a copy request without keeping it stays open to a viewer, as a read. The
   archive's by-index route, listed here at first, is a lookup that writes nothing.
3. `/api/site` returns an acquisition summary and other projects' pipeline rows that an external user's
   `/acquisition` call is refused (403).
4. `/openapi.json` is served without a sign-in.
5. Rate-limit state lives in memory, and SQLite with one connection limits the portal to one instance.

## Renovo (`renovo/`)

Imported on 2026-12-12 from a copy of its repository; `renovo/ACRE_IMPORT.md` lists the 90 files left out on
purpose (title report readings and previews, four schema files, clerk test fixtures) and 26 lines in 14 files
changed to stand-ins. The audit found more missing than that note says:

- `renovo/scripts/` (statewide loaders, county layer builder, CAD converters, lateral tools) and
  `renovo/ocr_pre1993/` were never copied.
- Without schema 046, tables and views later files need (`tract_availability`, `title_flag`, `score_v2` and
  others) are undefined, so 047, 067, 069 and 069b fail and the pipeline stops at its availability stage;
  without 058, 059 aborts. Twelve schema files load data files that are not in the repository.

**What it is** — FastAPI with a psycopg pool over PostGIS 16/3.4 (EPSG:4326). 82 routes: tracts, wells,
parcels, owners, tiles (`/tiles/{layer}/{z}/{x}/{y}`), the clerk API (documents, instruments, volumes, probate,
coverage), a subscriber app API (`/api/app/*`: HBP, opportunity, water, permits, pay zones, depth, legal leads,
gaps), and a title API (`/api/title/*`: search, chain, requirements, chain package PDF). Four single-file front
ends; the Mineral Desk (`web/mineral/`) has a fifteen-tab tract page. Identifiers: county FIPS and RRC code,
survey tract (abstract label, survey, block, section), parcel (prop id, geo id, account), wells (api8, api10),
RRC leases, clerk instruments (series, volume/page, instrument number). Wells are joined to tracts by
`ST_Contains`; parcels to tracts live by intersection share. There is no stored crosswalk.

**What runs here** — nothing that needs the database: no PostGIS server, no psycopg, no database dump
(25–31 GB), no RRC bundles, CAD rolls or clerk images. Pure-Python modules (clerk `normalize.py`, the lease rules
engine and parser, `title/lots.py`, `build_chain`) import without a database. Renovo has no automated tests.

**Security and rights findings** — no authentication (a hard-coded demo account); default database credentials
with port 5432 published on all interfaces; a SQL runner; error bodies carry exception text; CORS `*`; document
pages free through GET routes that the paid route charges for; unauthenticated writes (credits, notes, depth
overrides, chain package saves); a script logs the first characters of an API key. Personal data is the product
(owner names and mailing addresses, clerk parties, probate, water-well owners) and is served without a sign-in.
The import sweep missed some names; [DATA_RIGHTS.md](DATA_RIGHTS.md) lists the files without quoting them.

## Overlap and incompatibility

- Both products have a water desk, an RRC wells reader, a drilling-permit reader, a GLO lease reader, a CAD
  loader and a clerk-records pipeline. Acre's run on files and SQLite; Renovo's on PostGIS.
- Identity differs: Acre keys a parcel by county and appraisal account (no FIPS in the index, no polygon beyond
  a point); Renovo keys a survey tract by a serial id and joins parcels spatially. Neither has a crosswalk with
  evidence, so this work adds one.
- Renovo serves personal data freely; Acre's API promises not to. The integration follows Acre's rule.

## Environment limits found

No PostGIS server or psycopg; no OCR engine (and installing one was declined); no statewide parcel index,
outline cache or tiles; outbound hosts limited and several agency hosts on hold; no Docker. The portal, its
SQLite store, DuckDB, shapely, pyproj and a headless Chromium with Playwright are available.
