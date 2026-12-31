# The engine: how a parcel becomes a score

The engine lives at the repository root (pure Python, standard library plus PyYAML). It answers one question at a
time about one parcel or a whole county, and it is built on two rules that everything else in Acre AI inherits:

1. **Gate, then score.** Hard pass/fail gates run *before* any number is produced. A parcel that fails a blocking gate
   gets no score at all — not a low one.
2. **Unknown stays unknown.** Every attribute carries provenance (source, as-of date, confidence). A missing input is
   never filled with a guess; it widens the confidence band instead. "57 (56–58)" and "55 (7–87)" say very different
   things, and the engine always shows the band.

Sources for this guide: `ENGINE.md`, `README.md`, the module docstrings (`extended/code-engine.md`),
`platform/docs/develop-score-dsl2.md`, `platform/docs/scoring-model.md`.

## The shape of a score

```
parcel attributes ──► GATES ──► any BLOCKING gate fails → refuse (no score) or provisional
        │
        └──► six SUB-SCORES (each 0–100 with its own confidence)
                 ──► weighted by STRATEGY ──► composite 0–100 + confidence band
```

### The gates (`landspec.run_gates`)
- `SPEC_INCOMPLETE` — the county's ordinance rules are not verified enough to trust.
- `GCD_PERMIT_MORATORIUM` — the groundwater conservation district is not issuing well permits.
- `NO_LEGAL_ACCESS` — landlocked (no road frontage, no recorded easement).
- `FLOODPLAIN_DOMINANT` — more than 60% of the parcel in FEMA's Special Flood Hazard Area.
- `FLOODWAY_DOMINANT` — more than 50% in a regulatory floodway (44 CFR 60.3(d): no fill, no structure); not curable.
  Not measured passes the gate here, and the lead vet treats it as starved rather than clear.
- `PUBLICLY_OWNED` — a public owner (a park, a refuge, a city) is not for sale; a missing owner name does not trip it.
- `NO_ATTRIBUTE_DATA` — a row with neither an owner of record nor a land value is refused (curable: a better export fixes it).
- County-specific gates from `county_rules.yaml`: `TRAVIS_AQUIFER_LOT_FLOOR`, `COMAL_WPAP_REQUIRED`,
  `COMAL_ACCESS_FROM_MAINTAINED_ROAD`, and the rules each county's spec carries (every gate with its citation is in
  `ref-gates.md`).

A *curable* gate (ETJ status, missing access) routes the parcel to a value-creation queue; a *terminal* one
(floodplain-dominant) kills it. A reading past its time-to-live (TTL) is not a reading: the gate reports UNKNOWN and
carries the last reading with its age (this is how Hays stopped being a blanket exclusion when its district's drought
page went behind a bot challenge).

### The six sub-scores

| Sub-score | Asks | Key logic |
|---|---|---|
| **water** | Can you legally get water, and is the source stressed? | Public-water CCN → 85; **no groundwater district ≠ abundant** → 45; drought stage caps (Stage 3 → 45, emergency → 15, moratorium → 5); unpolled districts cut confidence; a reading past its TTL counts no higher than one never read; where the parcel's own districts are known (TCEQ's layer: `parcel.gcds`, or the stamp `parcel.gcd` read by its legal names) only they count, and a district on the layer that the county record does not name is scored as one not read; a well inside one of TCEQ's seven Priority Groundwater Management Areas costs 12 points, in a district or outside them all; where they are not, the share of districts not read is a share of their area in the county; drillers'-report evidence (nearby completed supply wells, median depth) is the only thing that moves a no-district county, and a permit moratorium beats any amount of it |
| **physical** | Is the dirt buildable? | Floodplain share, road frontage, slope deduction (>25% severe), water-frontage premium (≥200 ft → +16), usable-acre bonus, active mineral lease → −14 (the Texas mineral estate is dominant) |
| **entitlement** | How much regulatory friction? | High = low friction: −amendment in progress, −public meeting, −commissioner contact, −WPAP, −12-month building clock; what State law gives every county (platting exemptions, vesting) scores nothing |
| **financial** | Does the deal pencil? | `landcost` (cost per finished lot from the county's road cross-section, terrain band, wells, OSSF, soft costs, carry) → `landfinance` (the lot price that clears the target margin) → is that price inside the observed asking band? Verdicts PENCILS / TOP OF MARKET REQUIRED / DOES NOT PENCIL / INSUFFICIENTLY SUPPORTED |
| **location** | Jobs, schools, connectivity? | Gravity accessibility over every Texas place of 5,000 jobs and more (201), at any distance, with per-county terrain friction (or real drive times); the school district's State letter, by points fitted to what homes are worth (`platform/qa/location_fit.py`); an exit-price nudge from the census tract's median home value; broadband, corridor and frontage class where a caller knows them |
| **acquisition** | How likely is it to become *available*? | Starts at 25; earns up on absentee/out-of-state/expired listing. **Distress signals (probate, heirship, tax delinquency) route to a SENSITIVE conduct queue — never a ranked buy list** |

### From six numbers to one
- **Composite** = weighted mean over the sub-scores that can be determined; missing weight is redistributed and widens
  the band (a missing sub-score never zeroes the score).
- **Strategy weights** — the same parcel scores differently by exit plan:

| Sub-score | develop_and_sell | hold_and_entitle | recreational_hold | ag_exempt_split |
|---|---|---|---|---|
| location | 0.22 | 0.28 | 0.12 | 0.18 |
| physical | 0.18 | 0.12 | 0.30 | 0.20 |
| water | 0.20 | 0.22 | 0.25 | 0.15 |
| entitlement | 0.20 | 0.13 | 0.03 | 0.27 |
| financial | 0.15 | 0.10 | 0.20 | 0.15 |
| acquisition | 0.05 | 0.15 | 0.10 | 0.05 |

- **Confidence band** half-width = `100 × (0.5·missing-weight + 0.4·confidence-penalty + 0.25·(1 − spec-confidence))`.
  Independent unknowns *compound* (`landscore.attenuate`), so the second missing input is not free.

### The yield solver
`min_lot_acres = MAX(state floor (30 TAC 285.4), county minimum, groundwater-district rule, city ETJ rule)` — returned as
a **bound** (optimistic ceiling vs. underwritable), never one number. State floor: 1 acre on a well, ½ acre on public
water, and 1 acre either way on the Edwards recharge zone (30 TAC 285.40(c)(1)). `landspec.county_floor_detail` keeps
two numbers apart: the yield divisor (Kendall: 1 lot per 10 acres on a well) and the smallest individual lot the rule
permits (Kendall will approve a 3-acre lot). Some counties measure lots net of creeks and right of way (Williamson).

**A rule holds where it was written for.** Six counties price parts of themselves apart: Hays and Medina by the
Edwards Aquifer's zones, Hays also by the Priority Groundwater Management Area, and Freestone, Navarro, Henderson and
Tarrant within 2,000 feet of a water authority's reservoir. `landspec.places_for` reads three layers at the tract
(`edwards_zones`, `pgma`, `lake_bands`), `rule_holds` keeps the rows that hold there and `rule_place` says where, so 40
acres on wells in Hays are 20, 13, 8 or 6 lots. Where no map was read, the stricter row wins. A plat of up to five lots
is spared Hays' six acres: `small_plat` is what it may hold, and the larger of the two counts is told.

**A groundwater district's own minimum tract is in the count.** Where a district asks a smallest tract for a new lot's
own well and the county's rule asks less or does not say, the district's row (`gcd_lot_rules`, eleven counties) stands
beside the county's and the stricter wins: 40 acres in Burnet are 20 lots over the Trinity Aquifer and 40 off it, in
Bosque 8. Where a district asks for more in a place that no layer here draws, `floor_undrawn` says so in words. The pro
forma sells no more lots of a size below the floor than the rule lets one plat have (`most_lots`).

**Two approvals stand beside the county's** and come before any ground is broken. Where the land drains to the Highland
Lakes in Burnet, Travis or a part of Llano County, LCRA's watershed ordinance asks its permit from 10,000 square feet of
impervious cover or an acre disturbed (`platform/etl/lcra.py`, looked up at the tract; LCRA also permits the septic
systems within some 2,000 feet of the lakes). Over the Edwards Aquifer's recharge zone, and for work on five acres or
more in its contributing zone, TCEQ approves a plan (`platform/etl/edwardsplan.py`, by `parcel.edwards_zone`).
The site page, the readiness read, the timeline and the lots answer's next steps tell both, with their days and fees;
no points are taken for LCRA's, and for TCEQ's the 12 of entitlement and the $42,000 of cost that were there before.

What verification buys — the same 40-acre tract on a well, lots by right: Guadalupe 1.0 ac → **40 lots**; Williamson
2.0 → 20; Atascosa 2.5 → 16; Medina (outside Edwards) 3.0 → 13; Travis and Bosque 5.0 → 8; Comal 5.01 → 7;
Gillespie 8.0 → 5; Bandera, Kendall, Real 10.0 → **4**. A tenfold swing on identical land, invisible until the
ordinance is read. Every county's well and public-water floor is in `30-county-status-matrix.md`.

## The model versions: develop and sell lots (dsl-2, dsl-2.1)

The develop-and-sell-lots score is versioned (`model_version` travels with every result; the portal shows it beside
the number). **dsl-2 (2026-10-08)** kept the weights and fixed the errors a Burnet audit demonstrated, each with a
regression check in `platform/etl/test_dsl2.py`:
- **Slope inside the polygon** (`zonal_slope_bulk.py`: 3DEP 30 m, Horn slope, mean/p90/share over 8% and 15%) instead of
  a relief ÷ √area proxy that read a 3,868-acre ranch at 0.8% when the ground averages 16.5%.
- **Financial on net developable acres** (gross × (1 − floodplain share) × (1 − share over 15% slope)), only the lot
  products the price evidence is about, lots after street right-of-way, sell-out at 1.6 months a lot (a labelled model
  constant), carry included; a sell-out beyond the 18 months the evidence describes → INSUFFICIENTLY SUPPORTED
  (sub-score None, the no-evidence prior of 25 imputed, band widened).
- **Overlap is not service**: a tract plats on public water only when a CCN covers at least half of it; the CCN path
  scores 85 at confidence 0.6, and a will-serve letter, capacity and line-extension cost stay unknown.
- `strategyscore.develop_lots()` is the single source for this score — the index, the search, the site page and the
  memo all read the same payload (score, band, components with evidence, deductions, assumptions, missing data).
- The dsl-1/dsl-2 Burnet results were purged with the Regrid data on 2026-10-09 (see `18-rules-and-guardrails.md`).

**dsl-2.1 (2026-12-31)** changes the location part alone. Every place of 5,000 jobs counts for every tract: a cut at 100
miles from the county's centre had Houston count in Tyler County and not in Jasper County beside it. The school
district's letter and the census tract's home values, on file for every parcel, are handed over and count. The lots
score moves by +0.6 at the median of 2,020 large tracts and by −7.2 to +6.6 at most
(`platform/docs/develop-score-dsl2.md`, "Location: 2026-12-31"). The index holds the scores it was built with until
`build_index.py --all --redo --strategy-scores` runs.

## The other engines

| Engine | File | Question | Sub-scores / output |
|---|---|---|---|
| Land (lots) | `landscore.py` + `landspec.py` | Can I subdivide and sell lots, under which strategy? | the six above |
| Site readiness | `readiness.py` | Will this site work for *what I want to build*? | Power, Water, Development, Transportation, Commercial + land fit → ACRE SITE READINESS 0–100 and LIKELY GO / INVESTIGATE / LIKELY NO-GO, every figure labelled **fact**, **estimate** or **confirm** |
| Industrial | `industrialscore.py` | Can a truck get in, can a plant get power and water, is the pad buildable, is anyone moving here? | freight (required), power, utilities, buildable, momentum, cost; `card()` renders the site-selector card |
| Energy / minerals | `energyscore.py` | What is under it, has it been proven, can it be acquired? | resource, proven, availability, water, liability (private severance is a deed-records question and stays unknown) |
| Solar | `solarscore.py` | Can an array land here and connect? | interconnect (half the weight), assembly, cost, buildable |
| Buyer personas | `personas.py` | How well does a parcel fit the three buyers who write cheques for Texas land? | per-persona fit 0–100 with must-haves, missing and unmeasured criteria |

**Readiness targets and weights** (`readiness.py`): data center 150 MW, 1,500 acre-ft/yr, 200–600 ac (power 0.30,
water 0.20, development 0.15, transportation 0.10, land 0.10, commercial 0.15); industrial 30 MW, 300 acre-ft/yr,
50–500 ac (transportation 0.25); master-planned residential 10 MW, 800 acre-ft/yr, 300–3,000 ac (development and
commercial 0.25 each, water 0.22); land investment 100–5,000 ac (commercial 0.35). The voltage a load needs is a
planning rule: ≥100 MW → 345 kV, ≥20 MW → 138 kV, ≥5 MW → 69 kV. LIKELY NO-GO is triggered by a floodway, flooding,
public land or conservation easement, power readiness under 30 for a data-center or industrial load, water readiness
under 25 for a data center, or a land fit under 40. LIKELY GO needs readiness ≥ 70, no measured component under 45 and
at least 70% of inputs measured; no data center is one while its county's moratorium stands. A county's moratorium costs
the development score 25 points, a cap on what may be built 10 (`largeload.py`). The success probability is a
placeholder until the outcome dataset holds enough recorded diligence outcomes (200) to fit one, and says so.

**The criteria funnel** (`criteria.py`): a plain-language profile ("200–600 acres within 3 miles of 345 kV, under 5%
floodplain, interstate within 15 miles, outside city limits, 150 MW data center") is parsed by a rule-based reader (an
API-backed reader is optional; the rule reader is always the fallback), run as one DuckDB query over the statewide
Parquet index, then read against the readiness engine: QUALIFIED = not LIKELY NO-GO with readiness ≥ 55; TIER 1 =
LIKELY GO or readiness ≥ 68. Example from the module: 12,147,932 parcels analysed → 183 meet the hard requirements →
42 qualified → 11 Tier 1. The parsed profile is always shown back to the user. What the sentence says with a "no" is
read for what it is (`sentence.py`: "no rail line within 2 miles" is a tract at least two miles from one, "not in
Travis County" keeps out of it, "no less than 300 acres" is a floor) or named as not read ("no sewer"), not as asked
for; and what may be so or not ("with or without buildings") sets nothing. A tract at least so far from a thing is
measured from its centroid, and one with no figure passes: the pass found none within its reach, or has not run there.
The reader goes by words and still takes some for their opposite: of 200 sentences that an AI agent wrote without
sight of its rules, 13 in some part, where it took 59 before, and 33 lost a part without a word, where 110 did. Of 500
ordinary searches by another such agent it read 394 as the reader before it, asked for something more in 95 (what had
been dropped without a word), and took 11 otherwise, two of them wrongly. Those causes are mended; others will be met.

**Places** are the 254 counties, the regions of `REGIONS` ("DFW", "Hill Country") and the 1,227 cities and towns of
`data/overlays/cities.geojson`. One that is named without a distance ("near Marfa", "300 acres Waco", "30 minutes from
Temple") is 25 miles about the middle of the town, and its chip says "no distance named"; "west of Fort Worth" is that
side of it, "Waco or Bell County" either of them, "in Parker or Wise" two counties. The middle of a town is that of
its land (`sentence.land_middle`), which is not always its downtown: about two miles off in Dallas and Austin, seven
in Corpus Christi, whose limits reach far over the bay. Until 2026-12-30 it was the mean of the corners of the town's
line, 7.8 miles from the middle of Dallas and more than a mile off in 157 towns. Where the one who asks lives or was
("I grew up in Pampa") is not where the land is to be. A place without a town government (The Woodlands, Terlingua) is
in no list and is named as not read. So is every part of a sentence that no rule reads, in its own words ("owned by a
family trust", "on US 281"): `leftover.py` takes it out and looks whether the reader still says the same. On 200
sentences about places that an agent wrote without sight of the rules it read 263 of the places asked for, named 124
as not read and lost 5 without a word (the reader before it: 104, 156 and 132); and of 36 places that a sentence only
mentions it took 13 for one asked for. All but one of those are mended; others will be met.

So the chips are to be read before the result is. `platform/etl/golden/search_sentences.json.gz` holds 7,296 sentences
with what is read of each, and says of 55 that it is wrong; `search_unread.json.gz` holds 1,609 with what is named as
not read. A saved search and a project's criteria are read by the reader of the day, and say so once where an earlier
one took them otherwise.

## Where attribute values come from

- **Per-parcel connectors** (`landingest.py`): FEMA flood, USGS 3DEP slope, PUC/TCEQ water CCN, OSRM drive time, Census
  school district + TEA rating, FCC broadband, county CAD (Travis/Hays/Williamson/Llano live; the free StratMap download
  for the rest), GLO minerals (state-owned only), Census ACS (needs a free key). Higher-confidence sources win;
  hand-keyed values override; a connector whose source is not wired reports `available() == False` rather than
  inventing a number. `python3 landingest.py` prints the registry.
- **Bulk passes** (`platform/bulk/*_bulk.py`, see `07-intake-passes.md`) stamp ~183 `parcel.*` fields on every parcel
  county by county, because the bulk path cannot call a service per parcel. `platform/etl/score_to_db.py` scores whole
  counties from those stored attributes.
- **Live feeds** (`landfeeds.py`): groundwater-district drought stages and the Edwards Aquifer Authority's
  critical-period stage are polled into `feed_state.json` and merged onto the spec **in memory** — the curated YAML is
  never written by a scraper. A fetch that cannot be completed writes nothing and keeps the last good reading at its
  original date. Live parsers: EAA CPM (the San Antonio pool and, since 2026-11-15, the Uvalde pool), BSEACD, CTGCD,
  Blanco-Pedernales, Hill Country UWCD, and since 2026-11-15 Headwaters (Kerr), Real-Edwards (Real, Edwards),
  Trinity Glen Rose (Bexar) and Clearwater (Bell): 10 of 18 district feeds. Cow Creek's site has answered 403 since
  2026-08-27, and HTGCD and several others sit behind bot challenges that are out of bounds to defeat (see
  `ref-spec-freshness.md`).
- **The ruleset** (`county_rules.yaml`, 2.5 MB): see `05-county-rules-and-ordinance-research.md`.

## Licensing inside the engine

Provenance says where a value came from; a **license** says what may be done with it. Every connector declares one,
and the default fails closed (untagged = restricted). The sub-scores, composite, band and conduct flag are Acre's own
work product; raw attribute values (owner, APN, acres, assessor figures) belong to their source. Three mechanisms make
contract terms demonstrable: `purge_licensed(prov, vendor=…)` (destroy one vendor's values, keep scores and public
data), `redact()` on export, and attribution in the dataset manifest. A test fails the build if a connector lacks a
license or a live connector carries restricted data.

## Proving the number

- `landbacktest.py` — **177 self-consistency checks pass** (a better input never scores worse: public water ≥ well,
  dry ≥ flooded, near ≥ far; gate discipline; band honesty; fact freshness). Run after any scoring change; CI runs it.
- **Calibration has not happened.** The calibration half waits for broker-verified 0–100 verdicts (2 hand-keyed
  reference parcels are still unverified). Protocol: `ref-calibration-protocol.md` (Spearman, permutation, bootstrap,
  class agreement); blind packets from `platform/etl/calibration_packet.py`, scored by `calibration_score.py`.
  Until then: **scores are triage, never a bid.**
- Cost model accuracy is planning-level (−20% / +35%): good enough to rank and kill, not to bid.

## Known limits (kept visible on purpose)

- **Revenue is the weakest input.** Texas is a non-disclosure state; price bands are asking observations at 0.20–0.45
  confidence. Real closed prices need an MLS/IDX feed, title-company data or a licensed deed index.
- **Discovery** — the engine scores parcels; it does not know what is for sale.
- **Minerals** — the GLO connector sees state-owned minerals only; privately severed minerals live in county clerk records.
- **Ordinances** — 94 counties are encoded at the state floor with their own order unread; every yield there is an
  upper bound.
- `landcost` unit costs are 2026 Hill Country planning estimates to be replaced with real bid history.

## Run it

```bash
python3 score_parcel.py                       # the built-in example: gates, six sub-scores, band, every source
python3 score_parcel.py my_parcel.json --strategy all --json
python3 strategyscore.py Burnet 59158         # the develop-lots payload for one parcel (needs its county file)
python3 readiness.py --county Llano --apn X   # readiness of one parcel against a target use
python3 criteria.py "200-600 acres within 3 miles of 345 kV ..."   # the statewide funnel (needs the index)
python3 landspec.py                           # spec health: stale facts, readiness by county
python3 landbacktest.py                       # the 177 checks
```
