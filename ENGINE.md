# How the engine scores — and what it still needs

Two parts: exactly how a property becomes a 0–100 today, and the honest list of
what's still missing to make that number bid-grade.

---

## Part 1 — How the engine scores a property

### The shape of it: gate → six sub-scores → weighted composite → confidence band

```
parcel attributes ──► GATES ──► if any BLOCKING gate fails: refuse / provisional
        │                       else:
        └──► 6 SUB-SCORES ──► weighted by STRATEGY ──► 0–100 + confidence band
```

The core rule is **gate-then-score**: hard binary gates run *before* any number is
emitted, so the engine refuses to score rather than guess. Every attribute the score
uses carries **provenance** (source, as-of, confidence); unknown stays unknown and
*widens the band* — it is never silently treated as a value.

### The gates (binary, must pass to be "clean")
- `SPEC_INCOMPLETE` — the county's ordinance rules aren't verified enough to trust.
- `GCD_PERMIT_MORATORIUM` — the groundwater district isn't issuing well permits.
- `NO_LEGAL_ACCESS` — landlocked (no road frontage, no recorded easement).
- `FLOODPLAIN_DOMINANT` — more than 60% in the FEMA Special Flood Hazard Area.
- County-specific — e.g. Travis aquifer lot floor, Comal WPAP + maintained-road access.

A curable gate (ETJ status, missing access) routes to a value-creation queue; a
terminal one (floodplain-dominant) kills it.

### The six sub-scores (each 0–100, each with its own confidence)

| Sub-score | What it measures | Fed live by | Key logic |
|---|---|---|---|
| **water** | can you legally get water, and is the source stressed | Edwards Aquifer + BSEACD drought feeds; TCEQ CCN; TWDB/TDLR drillers' reports | public-water CCN → 85; **no groundwater district ≠ abundant** → 45; drought stage caps (Stage 3 → 45, emergency → 15, moratorium → 5); unpolled districts cut confidence; a reading past its TTL counts no higher than one never read; where the parcel's own districts are known (TCEQ's layer, `parcel.gcds`) only they count, and a district on the layer that the county record does not name is scored as one not read; where they are not, the share of districts not read is a share of their area in the county; **drillers'-report evidence** — nearby completed SUPPLY wells and their median depth — is the only thing that moves a no-GCD county, and a permit moratorium still beats any amount of it |
| **physical** | is the dirt buildable | FEMA flood, USGS 3DEP slope, water-frontage geometry, GLO mineral leases | floodplain %, road frontage, slope deduction (>25% severe), **water-frontage premium** (≥200 ft → +16), usable-acre bonus, **active mineral lease → −14** (Texas mineral estate is dominant: the lessee may occupy the surface and the owner cannot refuse) |
| **entitlement** | how much regulatory friction to develop | the county ordinance spec | high score = low friction; −amendment in progress, −public meeting, −commissioner contact, −WPAP, −12-month building clock (what State law gives every county, the platting exemptions and vesting, scores nothing) |
| **financial** | does the deal pencil | **full cost stack** (`landcost`) + **required-price-vs-evidence test** (`landfinance`) | roads priced off the county cross-section and terrain band, wells off the aquifer, plus OSSF, soft costs and carry → all-in cost per lot → the lot price that clears target margin → is that price *inside the observed band for this county at this lot size*? Verdicts: PENCILS / TOP OF MARKET REQUIRED / DOES NOT PENCIL. Land basis comes from the parcel's own assessed land value where available. Confidence is capped by the price band (0.20–0.45) because those are **asking prices, not closed comps** — see Part 2 §A |
| **location** | access to jobs, schools, connectivity | OSRM routing, Census school district + TEA rating, FCC broadband, ACS tract medians | gravity accessibility over every Texas place of 5,000 jobs and more (201) × terrain friction, then points for the school district's letter (fitted to home values), broadband and corridor, and an exit-price nudge from the ACS tract median home value |
| **acquisition** | how likely the parcel becomes *available* | county CAD (owner, tenure, absentee, entity, ag) + distress signals | most land isn't for sale → starts at 25, earns up on absentee/out-of-state/expired-listing; **distress signals (probate, heirship, delinquency) route to a SENSITIVE conduct queue, never a ranked buy list** |

### From six numbers to one
- **Composite** = weighted mean over the sub-scores we can actually determine,
  with any missing weight redistributed (a missing sub-score doesn't zero the score —
  it widens the band).
- **Strategy weights** — the same parcel scores differently by exit plan:

  | Sub-score | develop_and_sell | hold_and_entitle | recreational_hold | ag_exempt_split |
  |---|---|---|---|---|
  | location | 0.22 | 0.28 | 0.12 | 0.18 |
  | physical | 0.18 | 0.12 | **0.30** | 0.20 |
  | water | 0.20 | 0.22 | 0.25 | 0.15 |
  | entitlement | 0.20 | 0.13 | 0.03 | **0.27** |
  | financial | 0.15 | 0.10 | 0.20 | 0.15 |
  | acquisition | 0.05 | 0.15 | 0.10 | 0.05 |

- **Confidence band** — half-width = `100 × (0.5·missing-weight + 0.4·confidence-penalty
  + 0.25·(1 − spec-confidence))`. Wide band = we don't know enough. A parcel in an
  unverified county (like Llano today) gets a very wide band on purpose.

### The yield solver (feeds financial)
`min_lot_acres = MAX(state floor 285.4, county minimum, GCD rule, city ETJ)` — and it
returns a **bound** (optimistic ceiling vs. underwritable), never a single number, with
per-county area-measurement rules.

### The data layer underneath (what fills the attributes)
Nine live connectors + a live-feed overlay, each stamping provenance and confidence, with
higher-confidence sources winning precedence automatically: **FEMA flood, USGS slope, TCEQ
water CCN, OSRM drive-time, Census school district, FCC broadband, county CAD** (Travis /
Hays / Williamson / Llano live + free-download path for the rest), plus the **Edwards
Aquifer / BSEACD drought feeds**. Hand-keyed values always override; unknown fields stay
unknown.

### Licensing (what we're allowed to do with a value)
Provenance says where a value came from; a **license** says what we may do with it, and
every connector declares one. The default fails closed — an untagged value is treated as
restricted, never as free, the same way an unknown attribute is never read as a value.

The split that matters: the **six sub-scores, the composite, the band and the conduct flag
are engine output — our own work product**, ours to deliver. Raw attribute values (owner,
APN, acres, assessor figures) belong to their source. So a restricted source doesn't mean
no export — it means an export that keeps every score and withholds the raw values, with
the required credits carried in the dataset manifest and shown on the map.

That makes three contract commitments demonstrable rather than promised: **purge on
termination** (`purge_licensed(prov, vendor=…)` selects one agreement's fields and leaves
public-source data standing), **export gating** (`redact()`), and **attribution**. Today
every live source is public-domain, public-record, ODbL or hand-keyed — **nothing licensed
is in the system** — and a test fails the build if a connector is added without a license,
or if a live connector ever carries restricted data. See `docs/data-licensing.md`.

---

## Part 2 — Everything still needed for a bid-grade engine

Ordered by how much it moves the result.

### A. The revenue gap (biggest — this is what makes "profitability" real)
The **cost** half is now real and wired: `landcost` prices roads off the county cross-section
and terrain band, wells off the aquifer, plus OSSF, soft costs and carry; `landfinance` turns
that into a required lot price and tests it against a per-county evidence band. In Burnet that
took `financial` from **2 distinct values across the county to 4,959** — it went from a
constant to the second-strongest discriminator.

**The revenue half is still the weakest input in the system.** The evidence bands are
hand-assembled *asking* prices with stated confidence of **0.20–0.45**, and the sub-score
carries that cap through rather than hiding it. Texas is non-disclosure, so closing it needs:
- a **broker MLS / IDX feed** (real closed prices — most accurate), or
- **title-company data** (DataTree / First American — non-public sale data), or
- an **AVM** (ATTOM / HouseCanary — 10%+ error here, a floor not a bid).

Regrid does **not** close it: `saleprice` comes from assessor data, and in Burnet 36,611 of its
37,997 non-null values are $0 or $1 administrative transfers — 1,364 usable prices in a
50,601-parcel county. Verified, not assumed.

**The pro forma runs in Burnet only, and that is deliberate.** It requires a real assessed land
value, and Burnet is the sole county carrying one (98% coverage, from the Regrid purchase).
Every other county sits at **0.0%**, so `financial` falls back to the yield heuristic there and
says so in its penalties.

**That fallback used to be a reward.** Measured as a paired comparison — the same 1,491 Burnet
parcels scored both ways — the heuristic opened at 60, climbed on density, and landed at a median
of **75.0** where the real pro forma scored **37.6**. It was higher on **100%** of them, by a mean
of 43.9 points, while reporting **0.60 confidence against the pro forma's 0.30**: the substitute
was both better and surer than the model it replaced. Since it is the path 13 of 14 counties run
on, the engine was most optimistic precisely where it had checked least.

The no-basis path is now anchored at `FINANCIAL_NO_BASIS_BASE` (25.0) and capped below the pro
forma's own confidence. Bias fell from +43.9 to +9.0 and the heuristic now scores higher on 54.8%
of parcels rather than 100% — near the coin-flip an uninformative prior should be. It costs 3–7
points of `financial` in Comal, Travis, Kendall and Bandera, and moves Burnet not at all.

Be clear about what that fixed: **the bias, not the signal.** This path emits only *two* distinct
values across 5,000 Burnet parcels, and it did before the re-anchor too — shifting a base moves
every parcel equally and cannot add buckets. A county running mostly on this path is ranking on a
near-constant. The cure is land values, not a better constant.

That guard exists because the alternative was silently worse. Land is the largest line in the
stack, so substituting `landfinance`'s flat $7,911/ac corridor default is not a wider band but a
**wrong number**: it priced Travis land at roughly a fifth of reality, flipped its verdict from
DOES NOT PENCIL to PENCILS, and lifted the county's exported scores from 61.3–64.1 to
66.1–67.7. A pro forma whose biggest input is invented is not a pro forma.

**So the way to switch on real economics in a county is to get its land values**, not to write
more code. Two further limits: **Medina, Atascosa and Real have only a 5-acre band**, so a
larger-lot parcel there would get a cost answer and no market test. And assessed value is fine
where the district publishes FULL MARKET (Burnet: median $18,472/ac, only 2% under $2,000/ac)
and dangerous where ag productivity valuation applies — **check `parvaltype` before trusting a
new county.**

### B. Property discovery / listing layer
The engine *scores* parcels; it doesn't *find* them or know what's **for sale**. We proved
the free path (county-viewer FeatureServers, like Llano) and have the paid path (Regrid API).
Still needed: a repeatable **candidate-enumeration + for-sale** source so a query like
"best 25 on the water" runs without hand-assembly. MLS is the only real "for sale" signal.

### C. County ordinance verification
Most counties' lot-size / OSSF / platting rules are **unverified** (Llano is fully
provisional; the corridor has ~22 open blocking gaps). This is the parsing + two-phone-calls
work. Until done, those counties score with wide bands and can't clear `SPEC_INCOMPLETE`.

### D. Exact parcel geometry — **done for flood + slope**, and the result was not what we predicted
FEMA flood and slope now **clip to the actual parcel polygon** when `ParcelRef.rings` is
supplied, falling back to the old box (labelled as an estimate, lower confidence) when it
isn't. Measured against the live layers on the 25 Kingsland parcels:

- **The geometry problem was real but modest.** A 40 m × 400 m waterfront lot was being
  sampled over a 126 m square: **3.2× too wide, reaching 43 m past each side line**. Clipping
  moves slope in **both** directions, which is what it should do — it samples different
  ground, sometimes the parcel's own steeper bank (7.2 → 10.2), sometimes without the
  neighbouring bluff (11.1 → 7.0).
- **The bigger bug was next door, and the A/B is what exposed it.** `UsgsSlopeConnector`
  asked 3DEP with `returnFirstValueOnly=false`, so the service answered from **every**
  overlapping raster — 4 rasters at 1 m, 3 m, 10 m and 30 m, **100 values for 25 points**.
  Max−min across that mixture is partly disagreement *between elevation products*: 2.99 m of
  spread collapsed to **1.68 m** on the 1 m raster alone (slope 7.2% → 4.1%). And since the
  answering raster set varies per call, slope **was not reproducible run to run**. Fixed; it
  now returns the same value on three consecutive fetches. This predates the clipping and hit
  the box path identically — slope has been biased against buildability on every parcel ever
  scored.
- **Flood barely moved**, contrary to the standing hypothesis: mean SFHA 0.750 → 0.704, and
  **17 parcels failed the terminal `FLOODPLAIN_DOMINANT` gate either way**. Those shoreline
  lots really are in the floodplain; small lots being the flooded ones was a fact about Lake
  LBJ, not an artifact. The clip is still right — it's the parcel's fraction, not a
  neighbourhood's, and it moves individual parcels a lot (0.506 → 0.196 on a 12-acre tract).
- **It found a data-quality bug worth more than either.** Parcel 14751 reports 0.271 acres
  while its own rings span 190 acres — a 701× disagreement. Dividing geometry-sampled relief
  by stated acreage reported **46% slope**; it now reports 3.3% with **confidence 0.35 and an
  explicit warning**, because when two sources disagree that badly the honest output is a
  wide band, not a confident pick.

Still box-estimated: **waterfront frontage** (computed from real geometry only in the deep
scan) and every connector on the bulk path, which has centroids but no polygons in PostGIS.

### E. Calibration (proving the number)
`landbacktest.py` runs 19 self-consistency checks today, but the **calibration half is empty**
— it needs a handful of **broker-verified 0–100 verdicts** to prove the band is honest and
measure error. This is the two phone calls, made concrete.

### F. Model dimensions still thin
- **Financial/revenue** rebuilt around real comps (see A).
- **Waterfront / surface-water** — a basic frontage premium exists; lake counties may warrant
  it as its own weighted component.
- **Populate the BYO tables** — TEA school ratings, FCC broadband availability (mechanisms
  built, data not loaded).

### G. Connectors still to wire
- **Paid:** Regrid API — declared, deliberately unwired: the standard license is
  non-sublicensable and bars processing the Data into derivative works outside the app
  without written approval, and a computed score is exactly that. It stays unavailable
  until an agreement says otherwise (`docs/regrid-call-playbook.md`). Also a comps/MLS
  source (revenue),
  distress + skip-trace (BatchData / PropStream) for the acquisition pipeline (SENSITIVE →
  conduct-gated).
- **Free:** RRC mineral/lease and **privately severed minerals from the county clerk** — the
  GLO connector now covers *state-owned* mineral interests only, so a `false` means "no state
  lease of record", not "minerals are clear" (the Atascosa severance gate needs the clerk side);
  remaining small-district drought feeds; and sweeping the other county viewers for public
  FeatureServers (the Llano technique).
- **Keyed but free:** Census ACS now requires an API key (it stopped answering keyless —
  verified 2026-08-07). `CENSUS_API_KEY` unlocks `census_acs`; the key is free and instant.

### H. Operational / scale
- **Batch scoring at volume** — the Kingsland run did 34 parcels; thousands needs rate-limit
  handling, a **self-hosted OSRM**, and result caching.
- **Carry parcel polygons into the bulk path** so D's clip applies there too — the deep scan
  has rings, PostGIS stores only centroids today, so every bulk parcel is still box-estimated.
- **Provenance TTLs / re-verification** on a schedule (drought 12–30 hr, ordinances 180 d).

---

### The one-line honest summary
The engine is strong on **constraints** — water, flood, slope, access, entitlement, ownership,
and conduct are real, data-fed, and gated. It is weak on **revenue** (comps) and **discovery**
(what's for sale), both of which are data-access problems, not modeling problems — and the
single most valuable next step remains the two phone calls, not more code.
