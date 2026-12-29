# Acre AI knowledge pack — start here

**Acre AI** is a Texas land-acquisition intelligence system. It reads every parcel in Texas (about 12.1 million, from
free public records), disqualifies what legally cannot work, measures what is left against what a buyer wants to build —
water, power, access, flood, slope, soils, county subdivision rules, groundwater district rules, utilities, records — and
answers with the facts, Acre's estimates, and the questions only an engineer, a utility, a district or an attorney can
settle. It is a scoring engine, a statewide data platform, a customer portal, a county-records program and a set of
recorded demonstrations, built in one repository since July 2026.

This pack turns that repository into documents a Claude Project can read. It was built on 2026-10-28 from the repository
by `docs/knowledge/build_pack.py`; numbers carry the dates of the documents they come from.

## How the pack is organised

**core/** — read these first; together they fit in a Project's context.

| File | Covers |
|---|---|
| `01-start-here.md` | this page |
| `02-company-and-product.md` | what Acre AI sells, to whom, the pilot, the moat, the 2028 targets |
| `03-architecture.md` | how the pieces fit: the flow, the three scoring paths, the directory map, the stores |
| `04-engine-and-scoring.md` | gates, the six sub-scores, strategies, bands, the yield solver, dsl-2, readiness, the funnel, the other engines |
| `05-county-rules-and-ordinance-research.md` | `county_rules.yaml`, provenance and TTLs, how a rule gets in, the ordinance research machinery |
| `06-parcel-data-and-statewide-index.md` | StratMap parcels, the county files, repairs, roll changes, boundaries, the index and tiles |
| `07-intake-passes.md` | every pass that stamps parcel fields, its source, and how the chain runs |
| `08-public-data-layers.md` | the non-water layers: hazards, environment, access, power, market, incentives, places |
| `09-water.md` | the water stack: groundwater, districts, public water systems, CCNs, wastewater, surface water, climate, planning |
| `10-site-intelligence-engines.md` | geometry, pads, concept, costs and residual, underwriting, timeline, incentives, power economics, values, encumbrances, change detection |
| `11-portal.md` | the customer portal, its features, the API, presentation mode, security |
| `12-leads-and-screens.md` | the value screen, lead products, the statewide develop-lots screen, calibration |
| `13-land-records-and-deeds.md` | deed references, the clerk registry, the bulk-records campaign, drive import, the delivered-archive pipeline, the land records desk |
| `14-tax-roll-and-delinquency.md` | appraisal-roll exports and the 254-county delinquency registry |
| `15-records-requests-and-outreach.md` | every request program and the rules for contacting anyone |
| `16-films-and-media.md` | the films and how they are made |
| `17-operations-and-quality.md` | the stack, tests and CI, audits, safe-write conventions, how the build is run |
| `18-rules-and-guardrails.md` | every standing rule — read before acting on anything |
| `19-status-and-roadmap.md` | where everything stands, what limits it, the roadmap, decisions waiting on Ethan |
| `20-glossary.md` | Texas land, water, records and Acre terms |
| `30-county-status-matrix.md` | **all 254 counties, one row each**: lot rules, min lot on a well and on public water, tax roll, delinquency, deed references, clerk request stage and quote, water records |
| `31-clerk-records-campaign.md` | every county's answer and quote in the clerk bulk-records campaign |
| `32-data-inventory.md` | what the repository holds, folder by folder |
| `ref-site-fields.md` | every `parcel.*` field the passes stamp, with its meaning, and every site line written at render time, with what it says (generated field dictionary) |
| `ref-clerk-email-rules.md` | the county clerk email rules, verbatim |

**extended/** — for questions the guides do not answer.

- `code-*.md` — every Python module's own description (its docstring), grouped: engine, bulk builders, bulk passes, bulk
  tools, ETL, ETL records, portal, deeds and delinquency, video. Use these to find *which file does X*.
- `data-sources-meta.md` — every dataset's source record (`*.meta.json`): publisher, URL, retrieval date, vintage, notes.
- `ref-*.md` — the repository's own method, coverage and run documents, copied whole (e.g. `ref-data-rights.md` is every
  dataset with its terms, attribution and cost, `ref-run-commands.md` the full command reference, `ref-gates.md` every gate with its citation, `ref-water-county-coverage.md` the per-county
  water matrix, `ref-ordinance-call-sheet.md` the county offices to call and the question for each).

## Using it in a Claude Project

1. Create a Project and upload every file in `core/` to its knowledge.
2. Add the `extended/` files you want (all of them, or the ones a piece of work needs — e.g. the water references for a
   water question). A large knowledge set is searched rather than read whole.
3. Paste the instructions below into the Project's instructions.
4. Rebuild the pack after the repository changes (`python3 docs/knowledge/build_pack.py --out <folder> --zip`) and
   replace the files.

### Suggested Project instructions

```
You are working with Ethan Esser on Acre AI, a Texas land-acquisition intelligence system. The project knowledge is
the Acre AI knowledge pack, built from the Acre-AI repository; start from 01-start-here.md.

- Answer from the knowledge files and name the file (and the section or table) each answer comes from. If the pack
  does not hold the answer, say so and name the repository file or command that would.
- Keep Acre's three tiers apart: FACT (a public record, with its source and date), ESTIMATE (Acre's reading), CONFIRM
  (what only an engineer, utility, district, county or attorney can settle). Unknown stays unknown — never fill a gap
  with a guess, and say how old a number is.
- Follow 18-rules-and-guardrails.md. In particular: anything that would go outside (an email, a letter, a form, a
  purchase, a payment) is a draft until Ethan says to send it; for county clerks, read ref-clerk-email-rules.md first —
  we are in the quoting phase, counties that have quoted get no more emails, never repeat a question a clerk answered,
  never resend to anyone who replied. Martin County's work resumed for the proof of concept on 2026-11-11; the title
  tracer stays paused. Owner names, mailing addresses and legal descriptions are never part of a product. Scores are
  triage, not bids; nothing here is legal or financial advice.
- For a county question, start with 30-county-status-matrix.md; for the clerk campaign, 31-clerk-records-campaign.md;
  for what a parcel field means, ref-site-fields.md; for where a dataset came from, ref-data-rights.md and
  data-sources-meta.md; for which code does something, the code-*.md files.
```

## Where to look for …

| Question | File |
|---|---|
| What is the minimum lot size in a county, and is it verified? | `30-county-status-matrix.md`, then `ref-gates.md` |
| Which clerks quoted, how much, and what they offer? | `31-clerk-records-campaign.md` |
| How is a score computed, and why is the band wide? | `04-engine-and-scoring.md` |
| What does `parcel.<field>` mean and which pass stamps it? | `07-intake-passes.md`, `ref-site-fields.md` |
| Where did a dataset come from, how old is it, can we use it commercially? | `ref-data-rights.md`, `data-sources-meta.md`, `ref-water-freshness.md` |
| What water evidence exists for a county? | `09-water.md`, `30-county-status-matrix.md`, `ref-water-county-coverage.md`, `ref-water-gaps.md` |
| What can the portal do, and what does the API return? | `11-portal.md`, `ref-api.md` |
| What has been asked of which office, and what is still unsent? | `15-records-requests-and-outreach.md` |
| How do I run X? | `17-operations-and-quality.md`, `ref-run-commands.md` |
| What is allowed? | `18-rules-and-guardrails.md` |
| What is next, and what is waiting on a decision? | `19-status-and-roadmap.md` |

## Ten things to know before anything else

1. **Gate, then score** — a parcel that fails a legal gate gets no score.
2. **Unknown stays unknown** — missing data widens the confidence band; it is never a zero or a guess.
3. **Fact / estimate / confirm** on every figure, with its source and date.
4. **County rules are the moat** — the same 40 acres yields 4 lots or 40 depending on the county, and in some on the
   part of it; 151 counties stand on a county's or a groundwater district's own document, 6 on a reported figure and 97
   on the state floor alone (upper bounds).
5. **No groundwater district is not water availability**, and **a CCN is an obligation to serve, not a pipe**.
6. **Texas is a non-disclosure state** — revenue (comps) is the weakest input; assessed is not asking.
7. **Owner names never leave the county files**; distress signals never enter a buy list.
8. **Everything outside is a draft until Ethan says send**; the clerk campaign is in its quoting phase.
9. **Scores are triage, not bids**; calibration against a broker and against outcomes has not happened yet.
10. **Public-domain data with no recurring licence fee** — Regrid was cancelled and purged on 2026-10-09.
