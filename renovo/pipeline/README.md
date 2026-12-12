# County pipeline

One process takes a county from raw deliveries to a fully built platform, so any abstract can be searched
and every tract shows owners, documents, lease terms, production, value, availability and root of title.

    cd db
    $env:PERMIAN_DSN = "postgresql://permian:permian@localhost:5432/permian"
    python -m pipeline 48317 status          # what has run, and what each stage left behind
    python -m pipeline 48317 plan            # the stages that would run
    python -m pipeline 48317 run             # run every enabled stage in order (stops on a failure)
    python -m pipeline 48317 run --from lease_rules
    python -m pipeline 48317 run --only coverage
    python -m pipeline 48317 coverage        # completeness summary

Every run is logged in the `pipeline_run` table and `pipeline/logs/`. The app's Coverage page shows the
same picture per tract.

## Stages (pipeline/stages.yaml)

| Stage | What it does | Runs |
|---|---|---|
| base, minerals, clerk | Survey grid, appraisal roll, clerk index and images | once per delivery (skipped in the Martin manifest) |
| clerk_rematch | Quarter-section re-match where abstracts share a section | 044 |
| hbp | Held-by-production screen | 029 (needs statewide production/permits) |
| lease_targets | Queue every unread lease, memo, amendment and ratification on the county's tracts, with its pages; priority 1 = newest two per tract | 048 |
| lease_ocr | Docker job: OCR the queue straight into `lease_ocr_text` | `ocr_pre1993/start_lease_ocr.bat` |
| lease_rules | Rules engine reads term, royalty, Pugh, depth, shut-in, cessation, pooling; anything not settled goes to the API queue | `pipeline/lease_rules.py` |
| lease_api | Claude API reads the queued leases (needs `ANTHROPIC_API_KEY`; `--dry-run` shows token volume first) | `pipeline/lease_api.py` |
| lease_verdict | Per-lease verdicts per tract (held, Pugh, depth, terminated ...) | 030b |
| holders | Record holders where the roll has none | 040 |
| pre93_text | Load OCR text of the pre-1993 books; tie pages to tracts by the legal descriptions they mention | `pipeline/pre93_text.py` |
| glo_state | GLO state leases, units, PSF lands | `load/glo_state_load.py` |
| glo_grants | GLO Land Grant record (patent) per abstract | `pipeline/glo_grants.py` |
| value, opportunity, opportunity_v2, availability | Value per net acre, scores, availability (v3 score) | 042, 034, 043, 046 (all counties) |
| coverage | Per-tract coverage and completeness | 047 (all counties) |

SQL stages run as `docker exec permian-db psql -v county=<fips> -f /schema/<file>`; county-specific
files default to Martin (48317) when run without `-v county`.

## Adding a county

1. Load the base grid and roll (README in db/) and the clerk delivery (`clerk/README.md`).
2. Copy `pipeline/counties/48317.yaml` to `<fips>.yaml`; set the name, clerk name, roll files and where its
   pre-1993 OCR output will be; list in `skip` any stage already done.
3. Pull the GLO state-minerals layers for the county (same services as Martin; files go in
   `data/raw/glo_state_minerals/glo_<county>_<layer>.geojson`) and harvest its land-grant records into
   `data/raw/glo_land_grants/<fips>_land_grants.csv`.
4. `python -m pipeline <fips> run`, then start the lease OCR job, then `run --from lease_rules`.

## Lease reading

- Rules engine (`lease_rules_engine.py`): checked against 626 leases read by hand. When it finds a Pugh or
  depth clause it was right every time (260 and 293 positives, no false Pugh, one false depth); it never
  trusts the absence of a clause from OCR, so those go to the API. Term and royalty are right about 90% of
  the time when found. Only leases with term, royalty, Pugh and depth all settled skip the API (~17%).
- API reader (`lease_api.py`): model `claude-sonnet-5-5` by default (`--model` or `LEASE_API_MODEL` to change).
  Readings from the API or a person are never overwritten by the rules engine.
