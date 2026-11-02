# Tax rolls and tax delinquency

Two separate programs read what the appraisal districts and the tax collectors publish. The **tax roll** says how a
parcel is appraised and exempted (homestead, total exemption, open-space 1-d-1 appraisal and its rollback exposure).
**Delinquency** says what a collector asserts is owed and unpaid — a **SENSITIVE** signal that never enters a ranked buy
list. Sources: `platform/docs/taxroll-sweep.md`, `taxroll-coverage.md`, `taxroll-audit.md`, `taxroll-evidence.md`,
`TAX_DELINQUENCY_ARCHITECTURE.md`, `TEXAS_TAX_DELINQUENCY_COVERAGE.md`, `TAX_DELINQUENCY_RESEARCH_LOG.md`,
`skiptrace.md`, and the code in `platform/etl/taxroll_*.py`, `pacs_layout.py`, `platform/delinquency/`.

## The tax roll (the appraisal district's own export)

**Pipeline**: `taxroll_discover.py` (find the roll export a district publishes) → `data/taxroll/sources.yaml` (where each
district publishes it and how it is read) → `taxroll_sweep.py` (fetch, read into `cad_local/<County>.taxroll.json`, stamp,
report) → `taxroll_import.py` (1,602 lines: PACS certified export in tab and fixed-width forms, TrueProdigy Orion and
Property Data Export, BIS web export, the certified appraisal roll CSV ~60 districts post, HCAD's, DCAD's and TAD's own
files, WCAD's and Collin's open-data portals; `pacs_layout.py` picks the PACS layout version an export was written in,
from the vendor's own layout documents in `data/taxroll/pacs_appraisal_info_<version>.json`) → `taxroll_bulk.py` stamps
exemptions, homestead, total exemption, open-space appraisal, the appraiser's market value behind it, and a rollback
estimate (Tax Code 23.55).

**Eight stages kept apart** (`taxroll_audit.py --registry` → `taxroll-coverage.md`): discovered, listed, retrieved,
parsed, reconciled (source rows = kept + dropped, with reasons), matched to parcels, fields carried, freshness. At the
last report: **253 of 254 discovered · 132 with an export located · 132 retrieved · 131 parsed · 130 reconciled**; the
sweep stamped **131 of 254 counties**. Where no export is published, the district is often a TrueProdigy site with
downloads behind an authenticated app (a manual download), or nothing is posted.

**Books that balance** (`taxroll_audit.py --md` → `taxroll-audit.md`): 9,696,934 source rows; 2,598,116 are not land
(business personal property, minerals, vehicles, separately billed mobile homes); of 7,098,818 eligible rows, 25,147
(0.35%) did not become a record. `taxroll_recheck.py` re-imports every county and says what an older import lost;
`taxroll_evidence.py` keeps the durable record of each repair (counts, digests and dates only); `taxroll_trace.py`
follows real records from the export to what a customer sees and checks uncertainty survives every step.

**Requests**: `taxroll_requests.py` writes the Public Information Act letter for a district whose certified export is not
published (`records_requests/taxroll/`, 125 files including the manifest; `data/taxroll/roll_requests.csv` tracks them).
Two CAD account crosswalk requests (Denton, Kendall) sit at the top of `records_requests/`. Nothing is sent without
Ethan's go-ahead.

**What it feeds**: the value ledger's *assessed* kind (`ref-values.md`), the cost estimator's rollback line, the price
card, the assembly engine's homestead and exemption flags, and the screens.

## Tax delinquency (`platform/delinquency/`)

**254 separate problems.** There is no statewide delinquent roll: taxes are collected by county tax assessor-collectors,
consolidated collectors, school and city offices and contracted portals, each with its own file and vocabulary. The
layer is a **registry** (`data/tax_delinquency/sources.yaml`, seeded from `county_rules.yaml` so FIPS cannot drift) plus a
small set of generic parsers.

**Research status of all 254 counties (registry, read 2026-10-28)**: RECORDS_REQUEST_REQUIRED 229, CONFIRMED_AUTOMATED
13, PARTIAL 6, CONFIRMED_PORTAL 3, BLOCKED 2, CONFIRMED_DOWNLOAD 1 — the milestone **NOT_RESEARCHED = 0** is met.
Researched is not ingested: `cli.py status` reports seven stages from seven different artifacts (method verified, data
acquired, ingested, reconciled to the county's own control total to the cent, parcel linkage verified, results available
in ACRE, awaiting/blocked/stale).

**The rules that govern it**:
- **Delinquency must be asserted by the source, never inferred from an unpaid balance.** A record becomes DELINQUENT only
  under a named per-county rule (`rows_are_delinquent`, `flag_column`, `past_due_date_with_balance`). On Dallas's weekly
  file that leaves 3,859,462 of 5,245,709 rows UNKNOWN — correctly.
- **"No delinquency found" is not "taxes are current."** Statuses: UNKNOWN, PAID, NO_DELINQUENCY_FOUND, CURRENT_BALANCE,
  DEFERRED (Tax Code 33.06/33.065), DELINQUENT, DELINQUENT_TAX_SUIT / _FORECLOSURE / _TAX_SALE; a parcel's standing is the
  **worst** of its records.
- **The PII wall is a type boundary**: `DelinquentRecord` (restricted, in `cad_local/`) may carry owner identity because the
  matcher needs it; `schema.summarise()` is the only door to `ParcelDelinquency`, which has **no owner fields at all**;
  `aggregate.write` refuses a parcel file that carries one.
- **A false match is worse than a missed one** (`match.py`, `crosswalk.py`): collector accounts are linked to ACRE parcels
  by verified identifiers, and the crosswalk refuses to guess where the two identifier systems differ.
- **Validation**: suspicious data is not published (`validate.py`, `reconcile.py` against the county's own totals, golden
  fixtures in `regress.py`).

**Modules**: `registry.py`, `directory.py` (the statewide seed from the Comptroller), `discover.py` (254 counties → a
ranked queue of leads), `classify.py`, `filekind.py`, `relabel.py`, `acthunt.py`, `vendors.py` ("254 counties are
probably 15 or 20 pieces of software"), `collect.py` (fetch, keep the original forever, notice when the county changes
it), `adapters.py`, `normalize.py`, `stream.py` (5.2 million rows folded per parcel without holding them), `aggregate.py`,
`archive.py`, `coverage_doc.py`, `requests_gen.py` + `requests_manifest.py` (PIA letters in three queues: READY_TO_SEND,
NEEDS_MORE_RESEARCH, DO_NOT_REQUEST_YET — "nothing here sends anything"; `records_requests/*_delinquent_tax_roll_request.txt`),
and three readers of **tax-sale lists** published by delinquent-tax counsel — `salelist.py`, `mvba.py` (McCreary, Veselka,
Bragg & Allen bid sheets and in-trust lists), `pbfcm.py` (Perdue Brandon) — each a **partial** signal kept apart.
`platform/bulk/delinquency_bulk.py` stamps the parcel from `cad_local/<County>.delinquency.json`. Suite:
`platform/delinquency/test_delinquency.py` (CI).

## Skip tracing (SENSITIVE, gitignored output)

`platform/etl/contact_sheet.py` groups scored parcels by owner and applies the gates (public owner, SENSITIVE conduct,
the engine's gates) to decide **who is worth asking**; `skiptrace.py` decides **how that owner is reached and what proves
it**, tracing entities against the Comptroller's Active Franchise Taxpayers file (3,463,622 rows at the 2026-09-21 read:
SOS status, right to transact business). Output `contacts/skiptrace/<County>_skiptrace.csv` is gitignored; the JSON and
console carry counts only. Estate, heirship, life-estate and guardianship language routes an owner to "not traced —
sensitive conduct".

## Commands

```bash
python3 platform/etl/taxroll_sweep.py --report          # the sweep, county by county
python3 platform/etl/taxroll_audit.py --registry        # the eight-stage coverage table
python3 platform/delinquency/cli.py status              # the seven delinquency stages
python3 platform/delinquency/cli.py coverage            # writes the coverage doc
python3 platform/delinquency/test_delinquency.py        # the suite
```
