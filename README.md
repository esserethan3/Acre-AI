# Hill Country Land Intelligence

A parcel-scoring and subdivision-feasibility engine for a 13-county Austin /
Hill Country / South Central Texas corridor: **Travis, Hays, Comal, Kendall,
Blanco, Burnet, Gillespie, Bandera, Real, Medina, Atascosa, Williamson,
Guadalupe.**

It locates and ranks land by what it would actually take to develop or hold —
water permitting, lot-size floors, legal access, cost to build, and whether a
deal pencils in a non-disclosure state — and emits a **0–100 score** only for
parcels where every blocking gate clears. The architecture is *gate-then-score*:
the engine refuses to score rather than guess.

---

## See the work — the site

**`hill_country_dashboard.html`** is the visual. One self-contained file: no
server, no build, no external dependencies (fonts are embedded, so it renders
the same offline and online). It works in light "plat sheet" and dark
"blueprint" themes — it follows your system setting, and the **Theme** button in
the footer flips it.

- **Open locally:** double-click the file, or `open hill_country_dashboard.html`.
- **Hosted version (view from anywhere):**
  https://claude.ai/code/artifact/ba792854-c48d-4d0e-9843-64205a462296

Every number on the sheet is pulled **live from the models** below — the code
was run and its output dumped, not transcribed. The dashboard is a view, not a
copy; regenerate it by rerunning the pipeline.

**`parcel_scorecards.html`** — the newer view: four real parcels scored end to end,
with a *Live data* panel on each card tracing every attribute to its source (FEMA
flood, PUC water CCN, OSRM routing, county appraisal). Regenerate with
`python3 build_scorecards.py` then rebuild the page.

The sheet reads top to bottom: the headline finding, county readiness, the
scored parcels, whether each deal pencils, what drives cost, location, what
remains, and the code pipeline itself.

---

## The code, and how it chains

The pipeline runs left to right. Each file consumes the one before it.

```
county_rules.yaml ─→ landspec ─→ landcost ─→ landfinance ─→ landscore ─→ dashboard
                        │            │            │             │
                     (gates)    (cost stack)  (uses cost)  (uses landlocation)
```

### Data + contract
- **`county_rules.yaml`** — the ruleset. 13 counties, every fact carrying
  provenance (status, severity, source URL, TTL). Primary county ordinances,
  live groundwater-district status, and the extracted road standards, fee
  schedules, and testing requirements that drive cost. This is the moat.
- **`county_rules.schema.json`** — the JSON Schema the YAML validates against.
  Defines the gate-then-score contract and the provenance discipline.

### Models — Python 3, only dependency is PyYAML
- **`landspec.py`** — loader, validator, gate evaluator. Ages every fact against
  its TTL, recomputes readiness from provenance rather than trusting a stored
  flag, runs universal + county gates. Refuses to score incomplete counties.
  Run: `python3 landspec.py county_rules.yaml`
- **`landcost.py`** — horizontal development cost stack, built from each county's
  own road cross-sections, fees, and surety terms, plus a sensitivity pass that
  ranks which unit-cost assumptions actually matter. Run: `python3 landcost.py`
- **`landfinance.py`** — the financial sub-score, inverted for a non-disclosure
  state. Computes the price a lot **must** fetch to clear target margin, then
  checks it against observed asking bands. Run: `python3 landfinance.py`
- **`landlocation.py`** — location sub-score. Gravity accessibility over 15 real
  job centers with per-county terrain-friction multipliers.
  Run: `python3 landlocation.py`
- **`landscore.py`** — composes the six sub-scores into a 0–100, weighted by
  strategy profile, with confidence bands. Run: `python3 landscore.py`
- **`landingest.py`** — the connector layer. Turns a parcel reference into a
  populated parcel with per-field provenance. Live connectors: FEMA flood
  (floodplain %), USGS 3DEP slope (terrain deduction), PUC/TCEQ water CCN
  (public-water vs. well), OSRM drive-time routing (real isochrones to 15 job
  centers), school district + TEA rating, FCC broadband availability, and county
  CAD (Travis/Hays/Williamson live + a free-download path for the rest). Run:
  `python3 landingest.py`
- **`landfeeds.py`** — the live-feed layer. Polls public drought / Edwards
  critical-period stages into a `feed_state.json` overlay that merges onto the
  spec in memory, so the curated YAML stays pristine. The Edwards Aquifer feed is
  live across five counties. Run: `python3 landfeeds.py --write`
- **`score_parcel.py`** — the product front door. Scores one real parcel from a
  JSON file: gates, six sub-scores, composite + band, and the source of every
  attribute used. Run: `python3 score_parcel.py` (built-in example).
- **`landbacktest.py`** — does the score mean anything? Self-consistency checks
  (a better input must never score worse — runs today as a regression test) plus a
  calibration scaffold that compares engine scores to broker-verified verdicts once
  those exist. Run: `python3 landbacktest.py`
- **`txgio_pull.py`** — download a county's parcels (owner, acreage, deed date,
  centroid) free from the TxGIO DataHub straight into `cad_local/`. Any Texas
  county, no license. Needs `pip install fiona`. Run: `python3 txgio_pull.py Comal`
- **`cad_local/`** — bring-your-own CAD data for counties with no public endpoint;
  populated by `txgio_pull.py` or by hand. See `cad_local/README.md`.

### Generated view + working docs
- **`dashboard_data.json`** — model output the dashboard reads.
- **`ROADMAP.md`** — the prioritized path from engine to sellable product; the
  source of truth for what gets built next.
- **`AUTONOMY.md`** — how the build proceeds without sign-off on every step, and
  the bright lines that always require yours.
- **`gap_closure_protocol.md`** — how to close the remaining data gaps.
- **`CONTINUE_HERE.md`** — a cold-start brief so any fresh session picks up here.

### Run it
```bash
pip install pyyaml
python3 landspec.py county_rules.yaml    # health + readiness
python3 landscore.py                     # composite 0–100 scores
```

---

## Where the project stands

- 13 counties mapped; **101 of 126 facts verified** against primary sources
- **2 counties ready to score today** (Travis 71, Comal 61); 11 have their
  primary document located, so the rest is parsing, not hunting
- **1 of the tested develop-and-sell deals pencils** on current evidence
- 16 live-feed scraper targets defined (no public APIs exist for any of them)

## Three findings that outlast any single parcel

1. **Five acres is the corridor's structural planning unit.** It traces to the
   Model Subdivision Rules (31 TAC ch. 364). Every lot-size threshold sits on
   one side of that line or reacts to it.
2. **No groundwater district is not water availability.** Williamson has no GCD,
   so a naive model scores it highest on water. That is backwards — it is
   unmanaged and unmeasured on the same stressed Trinity that is failing in Hays.
3. **Development cost dominates land cost, and per-lot costs do not scale.** Land
   was 14% of the tested Comal deal. Tripling project size barely moved cost per
   lot, because wells and septic are per lot, not per project.

## Two honest limits, kept visible

- **The price bands are the weakest input** — asking-price observations, not
  closed sales, at 0.20–0.45 confidence. The pencil / no-pencil verdicts are only
  as good as those bands.
- **Everything is planning-level, −20% / +35%.** Built to rank parcels and kill
  bad ones, not to bid. The highest-value next step is two phone calls — a well
  driller and a land broker — not more code.

Nothing here is legal or financial advice. Before capital moves, the statutory
items flagged in the spec need review by a Texas land-use attorney.
