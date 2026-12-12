# Clerk records pipeline

Turns a county clerk's delivery (index exports, Excel indexes, scanned books)
into one set of tables that is the same for every county: `instrument`,
`instrument_party`, `instrument_legal`, `instrument_ref`, `probate_case`,
`court_case`, plus `clerk_source_file` / `clerk_volume` so any instrument opens
to its page image.

## Layers

| Layer | Where | Rebuilt by |
|---|---|---|
| Raw delivery, never edited | `data\raw\LGS` (Martin) | — |
| Inventory | `C:\permian_scratch\clerk\<county>\inventory.json` | `inventory` |
| Extracted records (JSONL, one file per source file) | `C:\permian_scratch\clerk\<county>\extract\<adapter>\` | `extract` |
| Canonical tables | Postgres | `load` (runs `schema/019_clerk_merge.sql`) |

Every stage can be rerun. Extract caches by file fingerprint, so only new or
changed files are parsed; load replaces what that adapter loaded before.

## One-time setup

    docker compose exec -T db psql -U permian -d permian -f /schema/018_clerk.sql

## Running a county (PowerShell, from the db folder)

    $env:PERMIAN_DSN = "postgresql://permian:permian@localhost:5432/permian"
    python -m clerk martin inventory          # ~2,300 PDFs; --budget 900 to do it in parts
    python -m clerk martin extract            # all adapters in the county file
    python -m clerk martin load               # stage + merge + link to survey tracts

Or all three: `python -m clerk martin all`. Without psycopg, add
`--emit-dir C:\permian_scratch\clerk_load` and run the `_load.sql` it writes with psql.

## Adding a county

1. Copy `counties/martin.yaml` to `counties/<name>.yaml`; set `county_fips`, `root`.
2. Map each delivery folder to a series code (`DR`, `OPR`, `OGL`, `PM`, ...) with
   the regex that pulls the volume number out of its file names.
3. List adapters and file globs. Reuse an existing adapter if the format matches
   (`opr_text_index` reads any export with the REFER/NUMBR/VOL/ PAGE header);
   otherwise add one in `adapters/` (a module with `NAME` and
   `extract(path, ctx, emit)`) and register it in `adapters/__init__.py`.
4. `python -m clerk <name> all`, then check `SELECT * FROM v_clerk_scorecard`.

Instrument types, names, dates, legal descriptions and book/page references are
parsed by `normalize.py`, shared by every county. Add a county's odd spellings
under `type_overrides` in its yaml; change the shared rules only with a test.

## Useful queries

    -- run sheet for a survey tract
    SELECT * FROM v_tract_runsheet WHERE abstract_label = 'A-776' ORDER BY recorded_date;
    -- everything a party signed or received
    SELECT i.* FROM instrument i JOIN instrument_party p ON p.instrument_id = i.id
    WHERE p.name_norm % 'DOE JOHN';
    -- where to open the document
    SELECT * FROM v_instrument_image WHERE instrument_id = 123;
    -- what a deed cites, and whether we hold it
    SELECT * FROM instrument_ref WHERE instrument_id = 123;

## Tests

    python -m clerk.tests.test_opr_index

## Next adapters

- `index_book_htr`: the handwritten Index Books via `data\raw\_htr\htr_index.py`
  (Claude vision), emitting the same instrument records with `inst_key`
  `v<vol>p<page>`, lower `confidence` and the page-check flags.
- Docx "instrument return logs" (pre-2018 monthly) only if the yearly exports
  prove incomplete.
