# Acre-AI — Texas land acquisition intelligence

A parcel-scoring engine for Texas land: it reads **12.1 million parcels in 254
counties** from free public records, disqualifies the ones that legally cannot
work, ranks what survives 0–100, and shows the result on a map.

The architecture is **gate-then-score**. Hard binary gates — water permitting,
legal access, floodplain dominance, lot-size floors — run *before* any score is
emitted. A parcel that fails a gate gets no score at all, not a mediocre one.

The second principle matters as much: **unknown stays unknown.** Every fact
carries provenance and a confidence value, and missing data widens the
confidence band instead of quietly scoring as a guess. A parcel scored 57 (56–58)
and one scored 55 (7–87) are telling you very different things.

---

## Two halves, one system

| | | |
|---|---|---|
| **The engine** | repo root | The brain: gates, six sub-scores, confidence bands, connectors. Python 3, stdlib + PyYAML. |
| **The platform** | [`platform/`](platform/) | The body: PostGIS datastore, ETL, and the MapLibre map. |

```
txgio_pull.py ─→ cad_local/*.json ─→ [load_cad_local] ─→ parcels ─┐
                                                                  │
county_rules.yaml ─→ landspec (gates) ─→ landscore (six sub-scores)┤
                          │                      │                 │
                    landcost/landfinance   landlocation     [score_to_db]
                                                                  ↓
                                                           parcel_scores
                                                                  ↓
                                                      [export_scored] ─→ the map
```

**Also here: Renovo.** [`renovo/`](renovo/) holds the Renovo (Texas Mineral Desk) repository, copied in whole on
2026-12-12: the Permian mineral platform's PostGIS schema, loaders, API, county clerk adapters, title pipeline
and web apps. It stands apart for now, and nothing in the engine or the platform reads it.
[`renovo/ACRE_IMPORT.md`](renovo/ACRE_IMPORT.md) says what came in and what was left out.

## Quick start

**See the map with no database and no Docker** — this works from a fresh clone,
because 18 scored datasets are checked in:

```bash
python3 -m http.server -d platform/app 8080     # then open localhost:8080
```

**Run the customer portal** — the Texas Site Readiness Engine behind a login:
plain-language criteria screened against every parcel in Texas, the Site
Intelligence page, the pipeline with its outcomes, the acquisition memo:

```bash
pip install -r requirements-optional.txt
python3 platform/bulk/build_index.py --all       # the statewide index (needs the county files)
python3 platform/portal/app.py                   # http://127.0.0.1:8300 — prints the demo sign-in
```

**Score one parcel end to end:**

```bash
pip install pyyaml
python3 score_parcel.py            # gates, six sub-scores, band, every source
```

**Pull and score a whole county for free:**

```bash
pip install -r requirements.txt
python3 txgio_pull.py Burnet                            # → cad_local/Burnet.json
python3 platform/etl/export_scored.py --county Burnet --from-cad
```

**See minerals over ownership** — GLO leases drawn on StratMap parcels, county
boundaries included, no database and no subscription:

```bash
python3 platform/bulk/build_tx_map.py --minerals <agol_v2> --parcels <map_data/parcels>
python3 -m http.server -d platform/app 8080     # then localhost:8080/minerals.html
```

Both flags are optional — county boundaries ship with the repo, so this opens on
a working map of Texas before you build anything. Details in
**[platform/docs/texas-map.md](platform/docs/texas-map.md)**.

The full stack (PostGIS + map, 100k+ parcels a county) is in
**[platform/RUN.md](platform/RUN.md)**. What the statewide intake stamps on every
parcel — thirty-one passes, 183 fields from public sources, each pass streaming
its county file so the largest counties run in a gigabyte — is in
**[platform/docs/data-intake-plan.md](platform/docs/data-intake-plan.md)** and the
field-by-field **[platform/docs/site-fields.md](platform/docs/site-fields.md)**.

## How the score works

Six sub-scores, each 0–100 with its own confidence, weighted by the strategy you
pick (subdivide / land bank / recreational / ag split):

| Sub-score | Asks |
|---|---|
| **water** | Can you legally get water, and is the source stressed? |
| **physical** | Is the dirt buildable — flood, slope, frontage, minerals? |
| **entitlement** | How much regulatory friction to develop? |
| **financial** | Does the yield support the economics? |
| **location** | Access to jobs, schools, connectivity? |
| **acquisition** | How likely is this parcel to become *available*? |

Full detail — including why "no groundwater district" is not water availability,
and how distress signals are quarantined — is in **[ENGINE.md](ENGINE.md)**.

## The code

**Engine (root)** — `county_rules.yaml` is the ruleset and the moat: every fact
carries status, severity, source URL, and TTL.

| File | Does |
|---|---|
| `landspec.py` | Loader, validator, gate evaluator. Ages facts against TTL; recomputes readiness from provenance rather than trusting a stored flag. |
| `landscore.py` | Composes six sub-scores into 0–100 by strategy, with confidence bands. |
| `landcost.py` / `landfinance.py` | Development cost stack; the price a lot *must* fetch to clear margin (a non-disclosure state inverts the usual math). |
| `landlocation.py` | Access to every Texas place of 5,000 jobs and more, with per-county terrain friction, the school district's State letter and what homes nearby are worth. |
| `landingest.py` | The connector layer — parcel reference → populated parcel with per-field provenance. `python3 landingest.py` prints the registry. |
| `landfeeds.py` | Live drought / Edwards critical-period stages, overlaid in memory so the curated YAML stays pristine. |
| `score_parcel.py` | Front door: score one parcel, showing the source of every attribute. |
| `landbacktest.py` | Regression suite (177 checks, 9 on fact freshness) + calibration scaffold awaiting broker verdicts. |
| `landfeeds.py` | Polls district drought/CPM feeds onto the spec. Records blocked sources rather than dropping them, and a blocked poll keeps the last good reading at its original date rather than deleting it — see [docs/spec-freshness.md](docs/spec-freshness.md). |
| `txgio_pull.py` | Any Texas county's parcels, free, from TxGIO StratMap. |

**Platform** — see [platform/README.md](platform/README.md).

## Where this actually stands

Honest state, because the confidence bands only mean something if the summary is
honest too:

- **12.1M parcels loaded** across 254 counties; thirty-one intake passes stamp
  183 fields on every one, the statewide index reads 248 engine fields on
  12,122,481 parcels in 253 counties, and 724 lead datasets (234,440 leads:
  82,249 value leads, 75,891 ranked industrial sites, 43,600 energy and 32,700
  solar leads) are exported statewide; 17 scored datasets are checked in for
  the map.
- **Terrain at 10 m in all 253 priority counties** (2026-09-05): the 30 m 3DEP
  read remains the statewide screen; where a lead's grade matters, the priority
  counties quote a 10 m figure. See [platform/docs/terrain-resolution.md](platform/docs/terrain-resolution.md).
- **143 counties carry ordinance rule sets** (453 verified nodes, 12 not yet);
  115 of them still hold a question only the county can answer, and the
  Public Information Act letters for them are drafted. The first 14 counties
  scored against verified specs as of 2026-08-27.
  Blanco was the last holdout — its published rules self-labelled DRAFT, and the
  adopted copy turned out to be a different file on a different path on the same
  county site, verbatim identical. Real still has a few MATERIAL (non-blocking)
  gaps. See [docs/county-call-sheet.md](docs/county-call-sheet.md).

  **What verification buys.** The same 40-acre tract on a well, lots by right:

  | County | Floor | Lots |
  |---|---|---|
  | Burnet, Guadalupe | 1.0 ac | **40** |
  | Williamson | 2.0 ac | 20 |
  | Atascosa | 2.5 ac | 16 |
  | Medina (outside Edwards) | 3.0 ac | 13 |
  | Travis | 5.0 ac | 8 |
  | Comal | 5.01 ac | 7 |
  | Gillespie | 8.0 ac | 5 |
  | Bandera, Kendall, Real | 10.0 ac | **4** |

  A 10x swing on identical land, invisible until the ordinance is read. No vendor
  sells this table; it is the moat.
- **Hays is no longer a blanket exclusion.** Its groundwater district put the
  drought page behind a bot challenge; the moratorium reading aged past its TTL
  and the engine went on asserting it. A reading past its TTL is not a reading —
  the gate now reports UNKNOWN and carries the last reading with its age, so
  Hays parcels are evaluated rather than excluded on a fact nobody has confirmed
  in over a month.
- **The bulk pass scores from stored attributes only.** The statewide intake
  passes (`platform/bulk/intake_chain.py`) now stamp the FEMA flood share and
  the regulatory floodway on every parcel inside FEMA's mapped area, so those
  gates fire county-wide; slope is still SSURGO's map-unit proxy where 3DEP
  has not sampled, and mineral status is unknown for most parcels — the bands
  say so. The deep per-parcel pass (live connectors) is what narrows them.
- **Calibration has not happened.** `landbacktest.py` checks the engine is
  self-consistent; nothing yet checks it against a broker's read of the same
  parcel. Until that exists, treat scores as triage, never as a bid.

### Three findings that outlast any single parcel

1. **Five acres is the corridor's structural planning unit** — it traces to the
   Model Subdivision Rules (31 TAC ch. 364), and every lot-size threshold sits on
   one side of that line or reacts to it.
2. **No groundwater district is not water availability.** Williamson has no GCD,
   so a naive model scores it highest on water. That is backwards — it is
   unmanaged and unmeasured on the same stressed Trinity that is failing in Hays.
3. **Development cost dominates land cost, and per-lot costs do not scale.** Land
   was 14% of the tested Comal deal; tripling project size barely moved cost per
   lot, because wells and septic are per lot, not per project.

### Limits kept visible

- **Price bands are the weakest input** — asking observations, not closed sales,
  at 0.20–0.45 confidence. Every pencil / no-pencil verdict inherits that.
- **Planning-level, −20% / +35%.** Built to rank parcels and kill bad ones, not
  to bid.
- **The GLO mineral connector sees state-owned minerals only.** A "no lease"
  result means no *state* lease of record — privately severed minerals live in
  county clerk records.

## Docs

| | |
|---|---|
| [ENGINE.md](ENGINE.md) | How scoring works, and what a bid-grade engine still needs |
| [ROADMAP.md](ROADMAP.md) | What gets built next, in priority order |
| [platform/RUN.md](platform/RUN.md) | Running the full stack end to end, the portal included |
| [platform/docs/company-plan.md](platform/docs/company-plan.md) | The company: the Site Readiness Engine, who pays, the products and pricing, the $10M math, the 2028 metrics |
| [platform/docs/deploy.md](platform/docs/deploy.md) | Deploying the portal: one VM, Docker, Caddy for HTTPS, nightly backups (`deploy/`) |
| [platform/docs/pilot-packet.md](platform/docs/pilot-packet.md) | The design-partner packet: the twenty-minute demo, pilot terms, the quarterly money-saved number, the outcome sheet |
| [platform/docs/portal-security.md](platform/docs/portal-security.md) | The portal's security review: findings, fixes, what was checked, what a public deployment still needs |
| [docs/AUTONOMY.md](docs/AUTONOMY.md) | How the build proceeds without sign-off on every step |
| [docs/gap-closure-protocol.md](docs/gap-closure-protocol.md) | Closing the county-spec gaps |
| [docs/county-call-sheet.md](docs/county-call-sheet.md) | The phone call that verifies a county — script + contacts |
| [docs/MERGE-PLAN.md](docs/MERGE-PLAN.md) | How the engine and platform branches were reconciled |
| [docs/data-licensing.md](docs/data-licensing.md) | What each source permits, and what the engine enforces |
| [platform/docs/data-rights.md](platform/docs/data-rights.md) | Every dataset with its terms, attribution and cost — public-domain data with no recurring vendor licence fee, and the exceptions |
| [platform/docs/gates.md](platform/docs/gates.md) | Every gate the engine scores on, with its citation and verification status (generated) |
| [platform/docs/submarket-williamson-data-center.md](platform/docs/submarket-williamson-data-center.md) | A submarket study from the index — Williamson County for a 100 MW data center: supply by band, tenure, activity, power, water, the district's own market values, and the top site's condition screen |
| [platform/docs/taxroll-sweep.md](platform/docs/taxroll-sweep.md) | The tax-roll sweep, county by county: which districts publish a roll export, what the sweep stamped from it, and why the rest did not (generated) |
| [platform/docs/costs.md](platform/docs/costs.md) | the Development Cost Estimator and the residual land value — a preliminary site basis range per site from the stamped fields and cited allowances, and the most the land can cost |
| [platform/docs/assembly.md](platform/docs/assembly.md) | the Parcel Assembly Engine — contiguous sites of an asked acreage from adjoining tracts, how it reads contiguity and what it is not |
| [platform/docs/verification.md](platform/docs/verification.md) | the verification workflow — utility capacity requests, groundwater-district and CCN inquiries, zoning, access and title asks written from the site's facts, tracked draft → requested → received → verified, and a verified answer read by the engine and the memo as a fact with its provenance |
| [platform/docs/geometry.md](platform/docs/geometry.md) | the tract measured on its own outline — floodway, floodplain, wetlands, steep ground, transmission and pipeline corridors, footprints and road frontage clipped to the polygon, and net developable acres as the headline |
| [platform/docs/pads.md](platform/docs/pads.md) | the Buildable Pad Generator — the largest inscribed rectangles of the developable ground at any heading, "largest pad 89 acres, 2,133 × 1,821 ft; second 22", on the site page's map and in the memo |
| [platform/docs/concept.md](platform/docs/concept.md) | the Site Concept Generator — a data center, a distribution building, a plant or a solar array laid out on the measured ground with its yards, parking, substation, detention, buffer and drive, labelled conceptual |
| [platform/docs/underwriting.md](platform/docs/underwriting.md) | Full Deal Underwriting — a land play or a build-and-hold as monthly cash flows with IRR, equity multiple, NPV and a sensitivity table in three cases, saved to the site and carried in the memo |
| [platform/docs/scenarios.md](platform/docs/scenarios.md) | the Scenario Engine — change the load, the water, the acres or the miles on a search or a site and see the funnel, the scores, the budget and the residual move against the base |
| [platform/docs/timeline.md](platform/docs/timeline.md) | the Entitlement and Permitting Timeline Engine — every step a site's program goes through with its authority, what it waits on and best / expected / difficult months, scheduled on the dependency graph with the critical path |
| [platform/docs/data-room.md](platform/docs/data-room.md) | the Diligence Data Room — the title commitment, the survey, the Phase I, the geotechnical and the letters uploaded to a site and read for their easements, reservations, liens, conditions and refusals; findings move the score, alert the team and reach the memo |
| [platform/docs/knowledge.md](platform/docs/knowledge.md) | the ACRE Proprietary Knowledge Network — everything a workspace learns by working its sites (the authorities' verified answers and their days, the lookups verified with their sources, the offers decided and the prices they settled at, the outcomes and their reasons, the stage and deliverable durations, the market facts, the documents' findings) read back by authority, by county and for one parcel; a pooled network of county and authority aggregates at three entries or more that a workspace opts into and reads in return — never a parcel, a workspace, a name, a reason's text or one deal's price |
| [platform/docs/research.md](platform/docs/research.md) | the ACRE Research Agent — "Investigate site" reads every question the parcel's reads left open (the engine's confirmation lines, the unmeasured inputs, the layers that did not answer, the uncertain programmes, the unverified gates, the map-versus-commitment questions, the deliverables every buyer orders), classes each as a letter, a lookup, an order, a call or a pass with the authority that answers it, drafts the letters and sets the tasks, and moves each question UNKNOWN → REQUESTED → RECEIVED → VERIFIED — a letter's state from the verification workflow, a lookup's from the answer and its named source; on the site page, the comparison and the memo |
| [platform/docs/offers.md](platform/docs/offers.md) | the Acquisition CRM and Offer Generator — the opening offer the site's own evidence supports (the price card's anchor, the residual's ceiling, a conventional opening under both), the contingencies read from the facts, the letter of intent, the offer to purchase and the response to a counter written from them; offers and counters as numbered rounds with the gap and the days, the people on the other side, the calls and emails, the deadlines each letter sets and the alerts they raise; the pipeline follows the deal forward; the owner's name and address are held in the CRM alone and never reach the engine, the memo or an export |
| [platform/docs/power-economics.md](platform/docs/power-economics.md) | Industrial Power Economics — the ERCOT load zone a parcel settles in and the zone's own real-time prices year by year (ERCOT's archive), the congestion it is known for, ERCOT's generation mix and the plants and renewables around the site, the county's queue, and the annual cost of the program's load under each year's market, a 4CP-managed load and a renewable PPA |
| [platform/docs/incentives.md](platform/docs/incentives.md) | the Developer Incentives Engine — Chapter 312 abatements, JETI, the data-center sales-tax exemption, the Enterprise Zone refund, the Enterprise Fund, training and rural infrastructure grants, Chapter 380/381 agreements, EDCs, freeport, the Opportunity Zone — each with its statute, who decides, what it needs and what it is worth at typical terms; the net effective development cost after them, compared across sites |
| [platform/docs/values.md](platform/docs/values.md) | the value ledger and the market feed — assessed, asking, verified transaction and modeled figures side by side with their sources, never averaged; a licensed feed or a hand entry with its source and licence reaches the price card, the budget's land line and the residual |
| [platform/docs/changes.md](platform/docs/changes.md) | Historical Change Detection — two NAIP years on a parcel's window co-registered, normalised and differenced for what was cleared, built or paved, dug or drained, or grew back, on the tract and around it, with the controls (the shift, the fits, the threshold, the sensitivity, the season) stated beside the count |
| [platform/docs/product-evidence.md](platform/docs/product-evidence.md) | Product evidence — the industrial composite's weight sensitivity and the value-lead discounts' spatial-dependence tests on the statewide exports |
| [platform/docs/calibration-protocol.md](platform/docs/calibration-protocol.md) | The calibration protocol — how a broker's read of the packet is scored against the engine (Spearman, permutation, bootstrap, class agreement) |
| [platform/docs/data-sourcing-and-product.md](platform/docs/data-sourcing-and-product.md) | Data sourcing and the path to a sellable product — the early plan the platform grew from |
| [platform/docs/free-parcel-data.md](platform/docs/free-parcel-data.md) | The owned, no-vendor parcel data route — TxGIO StratMap and the appraisal rolls instead of a licensed feed |
| [platform/docs/large-tracts.md](platform/docs/large-tracts.md) | The statewide list of tracts of 500 acres or more — how it is read from the State's parcel files, what was wrong with the list of October 2026, and what it does not settle |
| [platform/docs/energy-product.md](platform/docs/energy-product.md) | Product #2 — the energy-rights scorer (a plan; the energy and solar lead exports are its first output) |
| [platform/docs/ordinance-requests.md](platform/docs/ordinance-requests.md) | The Public Information Act letters for the counties whose orders are not online — drafted, not sent |
| [platform/docs/ordinance-call-sheet.md](platform/docs/ordinance-call-sheet.md) | The ordinance call sheet — the questions to ask a county office when its order is not online |
| [platform/docs/loading-travis-parcels.md](platform/docs/loading-travis-parcels.md) | Superseded — the original single-county loader, kept for the record |
| [platform/docs/encumbrances.md](platform/docs/encumbrances.md) | Title and Easement Intelligence — the encumbrance layer on a parcel's outline: transmission and pipeline easements, the floodway and the floodplain, mapped wetlands, a drainage corridor along each mapped stream and the building line off the road, drawn from the public corridors at stated typical widths, with the data room's title commitment read against them |
| [docs/regrid-call-playbook.md](docs/regrid-call-playbook.md) | Buying or licensing Regrid data — terms to get in writing |
| [docs/inherited-research.md](docs/inherited-research.md) | Claims carried in from earlier AI chats: verified, known, or wrong |

Nothing here is legal or financial advice. Before capital moves, the statutory
items flagged in the spec need review by a Texas land-use attorney.
