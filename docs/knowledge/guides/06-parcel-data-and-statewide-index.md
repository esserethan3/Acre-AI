# Parcels: where the 12 million records come from, how they are kept, and the statewide index

Every product in Acre AI starts from the parcel roll — one record per appraisal account, with a location, acreage,
values and ownership class. Sources: `README.md`, `platform/docs/free-parcel-data.md`, `platform/docs/texas-data-sources.md`,
`docs/data-licensing.md`, and the docstrings of `txgio_pull.py`, `platform/bulk/{statewide_pull,cad_service_pull,cadio,
counties,county_audit,county_repair,acres_repair,deficit_repair,parcel_recover,roll_diff,enrichment_snapshot,build_index,
build_tiles,large_tracts,rings_bulk,zonal_slope_bulk}.py` and `platform/etl/{stratmap_convert,county_inventory,
county_reconcile,load_cad_local}.py`.

## The source: TxGIO StratMap Land Parcels (free, statewide)

TxGIO (formerly TNRIS) publishes StratMap "Land Parcels" as free per-county downloads: the appraisal districts' rolls
joined to geometry in one common schema. The live map service is query-disabled, but the bulk download is open.
- 41 columns, including `Prop_ID` (the key — `GEO_ID` is only 71.7% filled), `OWNER_NAME` (97.0%), `LEGAL_AREA`,
  `GIS_AREA`, `LEGAL_DESC` (86.8%), `LAND_VALUE`/`IMP_VALUE`/`MKT_VALUE` (100%), `SITUS_ADDR` (99.2%), `MAIL_*`,
  `DATE_ACQ` (the day TxGIO received the county's file, one for every row: never a deed's), `FIPS`, `COUNTY`,
  `TAX_YEAR`, `YEAR_BUILT` (44.5%). The schema: www.geographic.texas.gov/_uploads/TxGIO-land-parcel-schema.pdf.
- Merged statewide once: 13,342,667 rows from 252 county ZIPs (11.2 GB as GeoPackage); Delta County failed on repeated
  connection resets at that time.
- Licence: TxGIO calls its downloadable data public domain; the county appraisal rolls are the underlying public
  record. Raw owner names, mailing addresses and legal descriptions are **never redistributed** — they stay in the
  gitignored county files, and everything served (index, tiles, portal, films) carries ownership *flags* only.

## The county files (`cad_local/<County>.json`, gitignored)

`txgio_pull.py <County>` or `platform/bulk/statewide_pull.py --all` downloads a county, converts it, deletes the ZIP and
moves on (~9.4 GB of ZIPs for the state). Both go through one converter, `platform/etl/stratmap_convert.py`, in pure
Python, because GDAL has no wheels on the operator's Python 3.14 machine. It measures each parcel's acres on its outline
(the State's own `GIS_AREA` is not in acres, or is wreckage, in 51 of 253 counties of the 2026 files) and reads every
shapefile of an archive (Harris has two). Records are keyed by APN in a **dotted field format** that the engine reads:

- `parcel.*` — acreage (`parcel.gross_acres`), centroid, land value, every field the intake passes stamp (see
  `07-intake-passes.md`).
- `ownership.*` — derived flags: entity, out-of-state, owner-occupied, public owner, owner on record, holding class,
  tenure (years held, with its basis and bounds).
- `location.lat` / `location.lon`.
- `_owner`, `_situs`, `_legal` — the raw private fields, which never leave the file.

**Never overwrite an enriched county.** A county file carries hours of public-source work that is not in StratMap
(flood shares, slope, wells, roads, boundaries…). `statewide_pull` skips existing files unless `--force` names them.
`cadio.py` is the only way the tools write: temp file + fsync + atomic `os.replace`, and it refuses a write when the
file changed underneath (two passes on one county lose nothing; a collision costs a re-run). `counties.py` holds the
254-county roster and checks what is actually on disk (it caught a ledger file being screened as a "county" and Donley
missing from every `--all` run).

Other parcel sources, written **beside** the StratMap file and never merged silently:
- `platform/bulk/cad_service_pull.py` — an appraisal district's own published ArcGIS service where one exists
  (current, complete, land/improvement split: Gillespie CAD publishes 32,429 records against 11,954 in the StratMap
  copy) → `<County>.cad_service.json`. This is the district's own public API, not scraping.
- Appraisal districts' certified roll exports (`platform/etl/taxroll_import.py`) → `<County>.taxroll.json` — exemptions,
  homestead, open-space (1-d-1) appraisal; see `14-tax-roll-and-delinquency.md`.
- `platform/etl/regrid_pull.py` — the converter for a purchased Regrid county export. **The Regrid subscription was
  cancelled and every Regrid-derived file (Burnet) was destroyed on 2026-10-09** (uploads found later were destroyed on
  2026-10-12); Burnet is out of the index until rebuilt from StratMap.

## Repairs that were measured, not assumed

| Problem found | Tool | What it does |
|---|---|---|
| 51 of 254 counties publish `GIS_AREA` in Web Mercator, overstating acreage 30% (Rio Grande) to 53% (Panhandle) | `acres_repair.py` | Multiplies by cos²(latitude) locally — median 1.0001× true area on 4,622 Karnes parcels (vs 1.3047× before); for county files made before 2026-12-28, since when each outline is measured. A record that was right when it was written is passed over |
| The day the State received a county's file read as the day its owners bought: every parcel "held 1.6 years" | `stratmap_convert.py`, `acres_repair.py` | No tenure is read from it; a figure that every parcel of a county carries alike (or the two or three of a file added to later) is taken out of the older files |
| The first converter kept only the last row per key (`out[apn] = row`): Comanche lost 16.5% of its parcels | `deficit_repair.py`, `parcel_recover.py` | Re-converts into a scratch file and **adds** the missing keys without touching stamped parcels |
| Parcels filed under a county that does not contain them | `county_shapes.py`, `county_audit.py`, `county_repair.py` | Containment against `data/boundaries/tx_counties.geojson` (built by `build_county_bounds.py` at containment resolution) with slack for the layer's simplification and bbox-midpoint centroids; stamps `parcel.county_offset_m`, `parcel.county_geom` and quarantines geometry-only shells — never concludes a stray "belongs" to another county |
| A county's acreage does not add up to the county | `acreage_audit.py` | Sums parcel acreage against the county's area |
| Of the 92,183 rows of October's list of large tracts 5,695 were no tract of their own, and 1,291 tracts were missing (codes read as accounts, one section under each of its owners, another county's outlines, square metres read as square feet) | `large_tracts.py` | Lists each tract once, measured on its outline and left to the county it lies in; `check` looks for rows that break that: 87,054 tracts on 2026-12-28 (`platform/docs/large-tracts.md`) |
| Two parcel sources disagree | `platform/etl/county_inventory.py`, `county_reconcile.py`, `candidate_dispositions.py` | One inventory per county with every acreage measure kept side by side; records in one source and not the other matched by polygon |

## Changes in the roll over time (`roll_diff.py`)

Texas does not disclose sale prices, so the roll's own changes are among the few observable market signals. The pass
downloads an older StratMap vintage (2024) into a scratch directory and stamps, on the current roll: `parcel.roll_prev`,
`roll_new` (a split, plat or renumbering), `roll_owner_changed` (owner names normalised for case, punctuation, ET UX /
ET AL / TRUSTEE / JR and word order), `roll_acres_prev` (where acreage moved), plus new accounts and turnover within a
mile. `roll_map.py` / `roll_page.py` aggregate it into "Where the Roll Is Moving" — a map nobody can read a parcel off.

## Boundaries (polygons)

Most work runs on centroids. **Since 2026-12-30 a county file keeps the outline of every tract of 40 acres and more**:
the converter reads each outline to measure it, and writes the large ones as `rings`, all of a tract's rings in one
list, the largest first, their corners thinned to within two metres of the State's drawing. Over the whole State that
is 782,287 tracts with 187.7 million acres, 31,167 of them drawn in several pieces and 38,786 with a hole, 294 bytes
each and 230 MB together. `rings_bulk.py --all` brings them to county files made before that day, and to smaller
parcels where a well stands near enough to lie on them. Every reader takes the list through one function,
`landingest.outline_pieces`: a ring inside another is a hole in it, and one inside a hole is land again, whichever way
it was drawn. Outlines stay in the county files and the index, never in git.

What they are for: of the square of a tract's acres about its centroid, which the flood and slope passes read where no
outline is held, the tract's own land is 83% at the median of 2,020 tracts of 500 acres and more, and half or less at
101 of them; the rest is a neighbour's. And the nearest centroid is a poor guide to the tract under an address: at
half of 12,000 points strewn over the large tracts of Llano and Burnet counties it was another tract's
(`platform/portal/locate.py`, guide 11).

Other ways to a boundary: `geom_bulk.py` (value-screen leads, from a county's own service), `large_tracts.py` (every
Texas tract of 500+ acres with its boundary: 87,054 tracts by any acreage measure,
`data/inventory/statewide_large_tracts.csv.gz`; `platform/docs/large-tracts.md`), `platform/portal/outline.py` (one
parcel's polygon on demand from TxGIO's statewide layer; the county file's own stands in where that does not answer or
draws another tract) and `outline_bulk.py` (a list of parcels measured on their own outlines with the portal's
geometry module). `zonal_slope_bulk.py` takes the 3DEP slope inside each polygon (model dsl-2).
`platform/etl/propertyline.py` measures the public registers from a tract's own line: the portal's outline where it is
tied to the account, else the county file's, else a circle of the acres (guide 10). `platform/etl/tractfacts.py`
measures the map layers, the roads, the wells and the neighbours from the same line, for the property report.

## The statewide index (`cad_local/index/<County>.parquet`)

`platform/bulk/build_index.py` copies every parcel's engine fields into one Parquet file per county so a statewide
screen reads only the columns it names (DuckDB) instead of walking 253 county files: **12,122,481 parcels in 253
counties, 248 engine fields each** (README; before the Burnet purge). Columns: apn, county, lon, lat, the ownership
flags and every `parcel.*` field the passes stamped, plus the develop-lots score columns (`score.dsl*`, from
`strategyscore.index_fields`) so the search ranks on exactly the number the site page shows, and `rings`, the outline
of a tract of 40 acres and more. The searches' view leaves that column out: it is read with one tract's row, and by
the address lookup. It makes a county's file about 18% larger (Llano, Burnet). Owner names, addresses and legal
descriptions are **not** in the index. `--stale` rebuilds only the counties whose file is newer than their index
entry; `.meta.json` records the column set, type rule, counts and when each county was indexed. A half-rebuilt index
is never read as a whole one.

Downstream of the index:
- `criteria.py` — the plain-language funnel (about a second statewide).
- the portal's search, site pages and monitor (`11-portal.md`).
- `build_tiles.py` → `cad_local/tiles/parcels.pmtiles`: every parcel of an acre or more as points with compact popup
  fields (acres, city/ETJ, tenure, special appraisal, nearest HV line and kV, floodplain and floodway shares, freeway
  exit and rail miles, land value per acre, water and sewer CCN, protected-area kind), zooms 5–13 by tippecanoe, read by
  byte range with no tile server.

The system of record stays the county files; the PostGIS path (`platform/etl/load_cad_local.py` → `parcels`,
`score_to_db.py` → `parcel_scores`, `export_scored.py` → the map) loads a county at a time and is the older route
(`platform/RUN.md`).

## Headline numbers and their dates

| Figure | As of | Source |
|---|---|---|
| 12,122,481 parcels, 253 counties, 248 fields in the index | 2026-09 (before the 2026-10-09 Burnet purge) | README, platform/README |
| 12,122,482 parcels in `cad_local/`, 254 counties | 2026-09-02 | data-intake-plan.md |
| 12,461,694 parcels in the local index after the deficit repairs | 2026-09-21 | data/deeds/coverage.json |
| 63.8% of parcels inside a water CCN, 42.7% inside a sewer CCN (12,121,440 measured) | 2026-09-02 | data-intake-plan.md |
| Assessed land value on 72% of parcels | 2026-09-02 | data-intake-plan.md |

## Commands

```bash
python3 txgio_pull.py Comal                                  # one county → cad_local/Comal.json
python3 platform/bulk/statewide_pull.py --all                # every county, pure Python, never overwrites an enriched file
python3 platform/bulk/build_index.py --stale                 # refresh the index after any pass
python3 platform/bulk/build_index.py --status
python3 platform/bulk/county_audit.py --classes              # misfiled parcels, segmented by evidence
python3 platform/bulk/roll_diff.py --county Llano            # roll changes since the 2024 vintage
python3 platform/bulk/build_tiles.py                         # the PMTiles archive for the portal map
```
