# County rules: the ruleset, how a rule gets in, and the research that feeds it

`county_rules.yaml` (2.5 MB, repo root) is the engine's ruleset and, in the company's own words, the moat: what each
Texas county requires before land can be split and sold — minimum lot sizes by water and sewer source, groundwater
district rules, platting, impervious cover, special districts — with the document behind every figure. No vendor sells
this table. Sources: the spec itself, `landspec.py`, `platform/bulk/{rulesgate,ordinance_probe,research_queue,
call_sheet,ordinance_requests,gate_table,ossf_agents}.py`, `docs/gap-closure-protocol.md`, `docs/spec-freshness.md`,
`platform/docs/ordinance-queue.md`, `platform/docs/ordinance-requests.md`.

## What is in it (spec 0.3.0-alpha, generated 2026-09-09)

**Coverage** (counted 2026-12-29): all 254 Texas counties. **151** stand on lot rules read from a county's or a
groundwater district's own document, **6** on a local figure that is reported and not verified, and **97** on the 30 TAC
285.4 state floor alone, each with its own order still unread and saying so (every yield there is an upper bound).

Top-level sections:

| Key | Holds |
|---|---|
| `jurisdiction_precedence` | `state_statute → special_district → gcd → county → city_etj → private_restriction` |
| `state_rules` | groundwater availability certification (30 TAC ch. 230), ETJ release right, Model Subdivision Rules (31 TAC ch. 364), legacy-lot strategy, Priority Groundwater Management Areas, failed 89R legislation, exempt-well statute, the OSSF state lot floor, county platting exemptions, condominium carve-out, a market anchor, reference documents |
| `universal_gates` | gates every county runs (e.g. `GCD_PERMIT_MORATORIUM`, `GROUNDWATER_CERT_INFEASIBLE`), each with its expression, inputs and what happens on failure (`EXCLUDE_UNLESS_OVERRIDE`, curable, the cure path) |
| `cure_paths` | how a curable failure is cured: alternate water source (CCN service, LCRA/GBRA raw water, exempt-well density, wait for drought recovery), reduce density or import water, negotiate an access easement, … |
| `counties` | 254 entries (below) |
| `research_backlog` (17), `scraper_targets` (16) | open research items and the feeds/pages worth automating |

Each county carries: `fips`, `name`, `trerc_region`, `primary_aquifers`, `etj_cities`, `groundwater_districts` (with
type, coverage, and any `live_feed` — URL, poll frequency, `parser_id`, current stage), `special_district_overlays`,
`lot_size_rules` (one entry per water source × sewer source × overlay, each with `min_lot_acres` and, where it matters,
`measured_on` gross/net, a cap on the number of lots (`max_density_divisor`, `max_density_acres_per_lot`),
`stated_min_lot_size` or an averaging floor), `gcd_lot_rules` (below), `impervious_cover_rules`, `platting`, `gates`,
`data_sources`, `underwriting_flags` and `completeness` (`pct_verified`, `blocking_unverified`, `material_unverified`,
`ready_to_score`, `verified_on`, `note`).

A lot rule that holds in a part of its county only carries a mark of the place, and the engine reads the map at the
tract: `edwards_zone` (in TCEQ's recharge or contributing zone, or in neither), `zone` (the two apart, or `other`),
`pgma` (the Priority Groundwater Management Area), `lake_band` (a water authority's band around a reservoir). A row
with `spares_plats_up_to: 5` leaves a plat of up to five lots alone. A mark needs a layer in `data/overlays` that draws
it; without one the place goes into the note, not into a field.

### A groundwater district's minimum tract
Some districts let a well be drilled only on a tract of a certain size, which binds a new lot that is to have its own
well. `data/water/district_rules.yaml` holds what each of its 97 districts asks (`new_lot_tracts`: acres, counties, the
day from which plats are held to it, the rule), and each county's `gcd_lot_rules` is what the count is made with; a
check in `test_etl.py` holds the two together. A row never goes into `lot_size_rules`: its readers would take the
district's figure for the county's own. Where a district asks for more in a place no layer draws (the Upper Trinity's
five acres where its aquifer is thin, Central Texas' ten in northeast Burnet), `undrawn` says it in words that every
page tells beside the count. Twelve districts on file set such a minimum. The whole rules of 74 were searched for one on
2026-12-29; 23 could not be (a site that refused or did not answer, a scan without text, a web page in the document's
place), and the file's head names them.

### Every fact carries provenance
A figure is a node with a value and a `provenance` block:

```yaml
min_lot_acres:
  value: 5.0
  unit: acres
  provenance:
    status: VERIFIED            # VERIFIED | UNVERIFIED | IN_FLUX | NOT_APPLICABLE
    severity: BLOCKING          # BLOCKING | MATERIAL | ADVISORY
    source_type: primary_agency # primary_ordinance | state_rule | statute | primary_agency | research_report | news | secondary
    source_url: https://www.traviscountytx.gov/tnr/permits/water-availability-regulation
    as_of: 2026-07-21
    ttl_days: 180
```

Across the whole spec (counted 2026-12-29 with `landspec.walk_provenance`): **1,041 cited facts** — 668 VERIFIED, 368
UNVERIFIED, 4 IN_FLUX, 1 NOT_APPLICABLE; 533 BLOCKING, 504 MATERIAL, 4 ADVISORY; sources mostly primary ordinances
(491), state rules (240) and statutes (159). TTLs: 365 days (223 facts), 180 (57), down to 30 for fast-moving facts;
the 745 without one lapse after 180 days too. `as_of` is the day the source was read, not the day the rule was adopted.
`landspec.audit` currently flags 7 stale facts. `platform/docs/gates.md` (copied as `ref-gates.md`) lists every cited
node with its status, severity and document, county by county.

### How the engine uses it (`landspec.py`)
1. Loads the spec and reports its structural health.
2. Ages every fact against its TTL and marks it STALE (`ACRE_TODAY` overrides the date for tests only).
3. Recomputes `ready_to_score` **from the provenance**, never trusting the stored flag.
4. Runs a parcel through the gates and returns a yield **bound**.

A BLOCKING fact that lapses takes its county out of scoring the day it lapses; the audit reports facts expiring within
14 days so they can be re-verified first. Live readings (drought stages, critical-period stages) never touch the YAML —
they are merged in memory from `feed_state.json` (see `04-engine-and-scoring.md`).

## How a rule gets in: the five checks (`rulesgate.py`)

Twice the spec was wrong about the *status* of a document rather than its numbers: Blanco's lot rules sat UNVERIFIED
for weeks because the file read was labelled DRAFT (the adopted copy lived at another path, word for word the same, and
427 value leads were gated out over a cover page); Zavala's currently published file is a "Public Hearing Draft" whose
acreage table looks exactly like law. So before a figure is encoded the document must answer, with text it actually
contains:

0. **TEXT** — is there a text layer, or is it a scan?
1. **COUNTY** — does the expected Texas county name appear, as a county? *(blocking)*
2. **BODY** — is the issuing body the one entitled to set this rule? *(blocking)*
3. **ADOPTED** — adopted/approved law, or a draft, proposal or petition? *(blocking)*
4. **DATE** — the adoption or amendment date. *(material)*
5. **QUOTE** — the exact sentence the figure comes from, with its page. *(blocking)*

Field notes that keep repeating (`docs/gap-closure-protocol.md`): the stored URL is probably dead (county sites
migrate); the lot size may not be where the last note said; **a density cap can beat the lot minimum** (Blanco states
5 acres *and* caps lots at acres ÷ 6 — record the divisor, which is what `yield_bound` consumes); **a draft is not law**
(record it as `candidate_value`, UNVERIFIED). The fastest close is one phone call: *"Which document and revision date
are the county's currently adopted subdivision regulations, and what is the minimum lot size for a lot on an
individual well with septic?"*

## The research machinery

| Tool | Does |
|---|---|
| `platform/bulk/ordinance_probe.py <County>` | Finds candidate documents and prints every sentence that mentions a lot area, with adoption dates — and decides nothing. Built around name collisions (Cherokee County GA), superseded editions (Kerr 2007 vs 2022) and rotting domains. A human reads the output. |
| `platform/bulk/research_queue.py` → `platform/docs/ordinance-queue.md` | Orders the unread counties by the value leads they hold ("the top 33 hold half"), because there is no bulk source: Municode has 337 Texas clients and zero counties; American Legal and eCode360 refuse automated access. |
| `platform/bulk/ossf_agents.py` | The one statewide answer that does exist: whether a county is a TCEQ OSSF *authorized agent* (30 TAC 285.10). A county that is not one cannot have a septic rule stricter than the state's, so 285.4's figures are the operative law there. |
| `platform/bulk/call_sheet.py` → `platform/docs/ordinance-call-sheet.md` | Every blocked county sorted by value leads, with the office to reach and the one question that settles it (county office phone numbers and emails as published). |
| `platform/bulk/ordinance_requests.py` → `platform/docs/ordinance-requests.md` | One Public Information Act letter per blocked county (37 counties with 100+ leads, 12,813 leads together, as of 2026-09-06), plus the one-office route: a single request to TCEQ's Central File Room for every authorized agent's approved OSSF order. **Drafted, not sent** — nothing goes out without Ethan's go-ahead. |
| `platform/bulk/gate_table.py` → `platform/docs/gates.md` | Every gate and cited node in one table. |
| `docs/county-call-sheet.md` | The call script for verifying a county by phone. |
| `sources/<county>/` | The governing documents as fetched (PDF + extracted text), 153 county folders — e.g. `sources/blanco/subdivision-regs-2019-05-17.pdf` beside the 2024 DRAFT that is not law. |

## Where things stand

- The first 14 corridor counties were closed by document research in August 2026 (11 of 14 derived ready on
  2026-08-26; Blanco closed when its adopted copy was found at a different path; Travis's conjunctive/disjunctive
  reading of its 3-acre ÷ 4 rule still wants a written interpretation).
- The 2026-09-09 batch put every remaining county on the state floor with its unread order named, so all 254 score —
  but **the 97 counties still there carry upper bounds**, labelled DO NOT BID until their order is read.
- `platform/docs/ordinance-queue.md` (generated) counts the counties still on statutory floors and the value leads they
  hold, and splits them by whether TCEQ lists their own OSSF order.
- Per-county status (instrument vs state floor, % verified, blocking items open, the binding well and public-water lot
  floors) is in `30-county-status-matrix.md`.

## Commands

```bash
python3 landspec.py                                   # health, stale and expiring facts, live-feed coverage
python3 platform/bulk/ordinance_probe.py Taylor       # candidate documents and lot-area sentences
python3 platform/bulk/research_queue.py --md > platform/docs/ordinance-queue.md
python3 platform/bulk/call_sheet.py --md > platform/docs/ordinance-call-sheet.md
python3 platform/bulk/gate_table.py                   # rewrites platform/docs/gates.md
python3 platform/bulk/ordinance_requests.py --list    # the counties, the office, the question (drafting only; sending needs Ethan)
```
