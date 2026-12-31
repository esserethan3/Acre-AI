# Develop and sell lots — model dsl-2 (2026-10-08) and dsl-2.1 (2026-12-31)

The develop-and-sell-lots score (`landscore.py`, strategy `develop_and_sell_lots`)
is versioned. Every result carries `model_version`; the portal's search,
property page and memo show it beside the number.

| Version | In force | Where it lives |
|---|---|---|
| `dsl-1 (2026-07 to 2026-10-07)` | baseline | git history; the Burnet results were purged with the Regrid data (2026-10-09) |
| `dsl-2 (2026-10-08)` | until 2026-12-30 | this document; the Burnet results were purged with the Regrid data (2026-10-09) |
| `dsl-2.1 (2026-12-31)` | current | dsl-2 with the location part of "Location: 2026-12-31" below |

**The weights did not change**: location 0.22, physical 0.18, water 0.20,
entitlement 0.20, financial 0.15, acquisition 0.05. Nothing below was tuned
toward a score. Each change fixes an error the Burnet audit demonstrated, and
each one has a regression check in `platform/etl/test_dsl2.py`.

## What changed, and why

### Terrain: slope inside the polygon, not a relief proxy

- **dsl-1** read `parcel.avg_slope_pct` from `terrain_bulk --slope`. That is
  (highest − lowest of five sampled elevations) ÷ √(parcel area): an average
  grade across the tract, not a slope. On a 3,868-acre ranch (57333) it read
  0.8%. The 3DEP surface inside the same polygon averages 16.5%, and SSURGO
  calls the map unit "10 to 30 percent slopes". The error grows with parcel
  size, so it flattered exactly the large tracts a land screen looks for.
- **dsl-2** reads `parcel.slope_pct` from `platform/bulk/zonal_slope_bulk.py`:
  - 3DEP at 30 m (EPSG:5070), Horn 3×3 slope in per cent (metres both ways, so
    no z-factor).
  - Every polygon piece is rasterized; a cell counts when its centre is inside.
  - Outputs: mean, p90, share over 8%, share over 15%, cells, coverage, method.
  - Every Burnet candidate has coverage ≥ 0.996.
- The proxy stays on the record as the baseline. Nothing in the engine reads it.
- The 10 m slope from `outline_bulk.py` is kept as a cross-check, not an input,
  so one method applies county-wide.

### Financial: net developable acres, evidenced lot products, sell-out, carry

dsl-1 divided gross acres by the county's minimum lot size (one acre in
Burnet). It priced those lots against an asking-price band for **five-acre**
lots and assumed an 18-month sell-out. A 2,400-acre ranch became ~2,000
one-acre lots sold in a year and a half.

dsl-2 (`landfinance.analyse_development`) works through these steps:

1. **Net developable acres** = gross × (1 − 1% floodplain share, where FEMA has
   measured it) × (1 − share over 15% slope). Wetlands, easements and corridors
   are not subtracted county-wide; the outline measurement shows them where it
   ran.
2. **Lot products**: only those the price evidence is about (5-acre and 10-acre
   in Burnet), never below the legal minimum.
3. **Lots after streets**: net acres less street right-of-way. Right-of-way =
   the cost model's centreline length × the county's minimum ROW width.
4. **Sell-out** = lots × 1.6 months a lot. This is a model constant with no
   cited source, and it is labelled that way everywhere.
5. **Cost**: the cost stack over that sell-out, including carry. The land
   basis is the whole tract's assessed value.
6. **Required price per lot** at the target margin and selling cost, compared
   with the asking band. Verdicts: PENCILS, TOP OF MARKET REQUIRED, DOES NOT
   PENCIL.
7. **Supported only if the sell-out is within 18 months**, which is the hold
   the price evidence describes. Otherwise the verdict is **INSUFFICIENTLY
   SUPPORTED**: the sub-score is `None`, every figure is still shown, and the
   composite imputes the no-evidence prior of 25 and widens the band.

The lot counts and their assumptions appear in the evidence rows, on the
property page and in the memo.

### Water and wastewater: overlap is not service

- **CCN coverage.** `ccn_bulk --share` measures how much of the polygon each
  CCN covers. A tract plats on public water only when the CCN covers at least
  half of it; otherwise it is a well parcel (`load_cad_local.water_strategy_for`).
- **CCN path.** It is scored as service-area overlap: value 85, confidence 0.6.
  These stay unknown in the evidence:
  - a will-serve letter (confirmed service);
  - capacity for new connections;
  - line-extension distance and cost.
- **Wells.** Nearby wells are described as nearby wells: "not a yield test or a
  permit".
- **Drought stage not polled.** This is a labelled **missing-data prior**
  (−10 × the share of the tract in the district, with confidence capped). It is
  not a reading.
- **Septic suitability** (SSURGO, dominant soil at the centroid map unit) is
  shown as measured but is not scored. The lot cost already assumes an aerobic
  OSSF. Sewer CCN presence is shown.

### Flood: unmapped is unknown

- A parcel with no FEMA reading keeps `sfha_fraction = 0.0` for the arithmetic
  but is marked `flood_measured = False`.
- The evidence says "not mapped by FEMA — unknown; no deduction", physical
  confidence ×0.85, and the net-acre arithmetic says it did not subtract a
  floodplain.
- Where the outline measurement found NFHL panels on a parcel the county pass
  left unmapped (12 Burnet candidates), the outline's figure is stamped with
  `parcel.sfha_source` naming it.

### Acquisition: an address match is not a homestead

- `owner_occupied` is a normalized mailing-address = situs-address match: an
  occupancy proxy.
- The −8 applies only to a non-entity owner, and is worded as an address match.
- An entity mailed at its own parcel takes no deduction.
- The homestead exemption is listed as unknown (not in the roll extract).

### Location: one job-centre rule (replaced on 2026-12-31, see below)

- **dsl-1** used a hand list of 15 centres with estimated weights (Round Rock
  34, Cedar Park 22, Georgetown 20). Killeen and Temple were absent.
- **dsl-2** uses every Texas Census place with at least 5,000 LODES 2022
  workplace jobs within 100 miles of a covered county seat. The 5,000 floor is
  the data file's own; the source is `data/market/lodes_place_jobs_2022.json`.
- Weight = jobs ÷ Austin's jobs × 100. Burnet's neighbourhood holds 44 centres.
- The "major employment center" proximity modifier (+6 within 25 minutes, −8
  beyond 75) counts places with 15,000+ jobs. A town of 7,000 jobs adds what it
  holds to the gravity sum, but does not earn the major-centre bonus.
- Drive times are labelled **ESTIMATED: straight-line × terrain friction at 44
  mph — not routed**.
- The dsl-1 list is preserved as `JOB_CENTERS_DSL1`.

### Missing data: one treatment, visible

`score()` returns:

- `missing_data`: every evidence row whose standing is `unknown`, with what the
  score did about it, plus each imputed sub-score;
- `weights`;
- `band_formula`.

The band is a heuristic uncertainty range: score ± 100 × (0.5 × weight of imputed
sub-scores + 0.4 × Σ weight × (1 − confidence) + 0.25 × (1 − county spec
confidence)). The coefficients are judgement, not fitted: it is **not** a
statistically calibrated confidence interval and **not** a best/worst-case bound.

Every evidence row is labelled one of:

- measured;
- estimated;
- assumed;
- unknown.

## Location: 2026-12-31 (dsl-2.1)

**What was wrong.** Outside the 13 counties the model was built for, a tract was scored against the places within 100
miles of a point of its county. The sum fades with the distance by itself, so the cut added nothing but an edge.
Houston's 1.85 million jobs lie about 100 miles from Tyler County and from Jasper County beside it: they counted in the
one and not in the other. The point itself was the mean of the corners that the county's boundary is drawn with, 6
miles off the middle of the land at the median county and 40 at most. And the location part was handed a tract's
position alone. The school district and the census tract that every parcel carries were never read, and each score
said "no TEA school rating wired".

**What counts now** (`landlocation.py`):

- **Jobs.** Every Texas place with 5,000 workplace jobs or more (201 places), at any distance, for every tract. The
  scale is as it was: Leakey is 0 and North Austin 100, both worked out by the same rule.
- **The school district's letter.** The State's A–F letter of the district the tract lies in, by the table on file
  (`schoolratings.py`): A +12, B +3, C 0, D and F −12 points of that scale.
- **The homes around it.** The median value of the census tract's owner-occupied homes (ACS): $500,000 and more +6,
  $300,000 and more +3, under $150,000 −6. A figure whose own margin makes it a guess is not read, and the county's is
  not taken in its place.
- **No longer counted:** +6 within 25 minutes of a place of 15,000 jobs and −8 beyond 75. The sum holds those jobs
  already. The nearest such place is still named.
- **Points above the middle.** They count whole up to 50 and less and less above it, so that two good places stay apart
  instead of both ending at 100. They used to count as a share of what was missing to 100: an A district would have
  lifted a tract far from every job by 43 points.

Broadband at the parcel, the class of its frontage road and a growth corridor count where a caller knows them. The
bulk path knows none of the three, and broadband is listed as unknown.

**What it is held against.** `platform/qa/location_fit.py` sets the value of homes beside the access to jobs and the
district's letter, over the rural census tracts of Texas. The share of the spread of home values that goes with the
location part:

| Census tracts | Number | as it counted until 2026-12-30 | access to jobs alone | access and letter, as they count now | with the letters' best points |
|---|---|---|---|---|---|
| 5 square miles and more, under 250 homes a square mile | 1,550 | 32.3% | 36.0% | 38.2% | 38.3% (A 16, B 4, D −12) |
| 25 square miles and more, under 60 homes a square mile | 903 | 33.7% | 36.2% | 37.9% | 38.1% (A 10, B 3, D −12) |

- The points for a place of 15,000 jobs near or far made the match worse: 32.2% and 32.9%, against 36.0% and 36.2%
  without them.
- So did the letters, counted the way that was written down for them: 32.3% and 27.0%.
- The 100-mile cut makes no difference to the match (35.6% and 36.3% with it). It went because of the edge.
- The fall-off with distance (the square of the drive, softened by 15 minutes) was tried against eighteen others. None
  does better in both sets.
- Below Leakey's access homes get no cheaper, so the scale's foot stands where it stood.
- Seven of these census tracts lie in F districts: too few to tell an F from a D.

It is a correlation. Letters, incomes and home values go together, and a census tract's median home is not the price of
a lot. The points for the homes, the broadband, the road and the corridor are a judgment.

**What moved.** Over 2,020 tracts of 500 acres and more, about eight in each county, the lots score moves by +0.6 at the
median, by −2.3 to +3.8 for nine tenths of them, and by −7.2 to +6.6 at most. The location part was 0 for 693 of
them and is 0 for 366 now. No gate and no lot count depends on it. The range around a score is narrower by 1.4 points
on each side, since two of the unknowns are known.

## One acreage everywhere

The acquisition acreage is the district's legal acreage where recorded, else
the mapped polygon. `county_inventory.py --stamp-cad` writes it as
`parcel.acquisition_acres` with its basis, beside `parcel.legal_acres` and
`parcel.acres_discrepancy_pct`. The search's acreage terms
(`criteria.ACRES`), the result rows, the property page and the memo read it,
and a discrepancy of 10% or more is shown as material. The engine's net
developable estimate is measured on the polygon and labelled as such, so it
is never confused with the acreage being bought. No score depends on the
acquisition acreage.

## Financial: three states, never confused

The financial line is always one of three states:

- an **imputed placeholder** (25, insufficient evidence — not a finding);
- a **supported finding** (which can be "does not pencil");
- the **no-pro-forma heuristic**.

`strategyscore.financial_status` decides which, and every surface prints its
label. When the lot test is unsupported, the per-product verdicts are labelled
"indicative only at the assumed absorption rate — not a finding".

## One number everywhere

`strategyscore.py` is the single function. It is used by:

- `build_index.py --strategy-scores` (the `score.dsl*` columns the search
  filters and ranks by);
- the property page (`strategy_scores.develop_and_sell_lots`, which shows the
  index's copy beside it and says if they differ);
- the memo;
- `platform/bulk/strategy_scores.py` (the durable record).

The index keeps no owner names, so the inputs the gates need from one travel as
flags: `ownership.owner_public` and `ownership.owner_on_record`. An index row
therefore scores and gates exactly as the county record does.

A strategy search is a hard filter on county, acreage, the strategy's gates and
the score floor ("above N" is strict, "at least N" is not), ranked by the
score. The develop-and-sell-lots score is labelled apart from the readiness
"Acre score" and the "Industrial development score".

## Statewide coverage (2026-10-08)

The statewide screen (`docs/statewide-develop-lots-screen-2026-10-08.md`) ran
the model on every Texas county, and six defects surfaced that a single-county
run could not show. Each one is fixed, and each has a regression check:

1. **Job centres.** A county outside the 13 the model was built for added the
   places within 100 miles of its own centre, and the 13 kept the set they had.
   Since 2026-12-31 every place counts for every tract (above).
2. **Public owners.** The gate reads the statewide spellings: "U S A", a county
   without "of", port, transit and airport authorities, special districts and
   parks boards.
3. **Not a development holding.** A develop-and-sell-lots gate
   (`strategyscore.holding_class`) excludes two kinds of account:
   - accounts whose every state land-use code is commercial/industrial,
     utility, mineral or exempt;
   - accounts whose owner names a railroad, utility, landfill, quarry, refinery,
     church, conservation trust, school, airport or plant.
4. **No county minimum.** The financial line opens at the no-basis anchor (25),
   not 60.
5. **Flood share.** Tracts of 100+ acres are measured by area over every piece,
   not by a dozen sample points (`terrain_bulk.FloodIndex`, also used by
   `floodzones_bulk`).
6. **Label.** The no-pro-forma financial state says 25 is held as a placeholder.

In Burnet, only the new gate changes anything: two aggregate and lime holdings
(53.3 and 56.6) now fail it. No Burnet score moves. Burnet's flood shares predate
the area method; see the statewide report's limitations.

## Districts on TCEQ's layer where a county record names none (2026-11-15)

232 of the 254 county records in `county_rules.yaml` name no groundwater
district; Williamson's alone says, in its own words, that none covers it. The
water sub-score read every such record as the absence of a district: a well
parcel in Bexar or Lubbock was scored "NO GCD — unmanaged and unmeasured" at
45, though the Edwards Aquifer Authority and Trinity Glen Rose GCD, and High
Plains UWCD No. 1, govern their wells. TCEQ's district layer, as
`data/water/gcd_counties.json` reads it with slivers set aside, puts a district
in 156 of those counties.

- **Districts not read.** Where a record names no district, the districts the
  layer puts in the county are scored as districts not read: the missing-data
  prior and its confidence cap, with a line naming them and saying the county
  record does not.
- **No district on the layer.** In the other 76 the no-district path stands,
  and its evidence cites the layer.
- **A record that names its districts, or says none,** is read as it says.

Measured on a 40-acre well parcel in every county: the 156 move, each from 45
to 50 at the same confidence (0.45), and its develop-and-sell-lots score by
1.0; no other county's score moves. The engine suite holds it in three checks.

## A parcel's own districts (2026-11-15)

`parcel.gcd` keeps one district: `landingest` the Chapter 36 district where
the Edwards Aquifer Authority overlaps it, `overlay_bulk` the first hit. The
moratorium gate decided by it whether a district reaches the parcel, so the
EAA's moratorium could not reach a parcel inside both the EAA and a Chapter 36
district; and the water sub-score read every district a county record names
for every parcel in the county, so a parcel inside Barton Springs/Edwards
Aquifer CD alone was scored on Hays Trinity GCD's moratorium.

- **Every district at the parcel.** `parcel.gcds` holds every district
  boundary TCEQ's layer puts at the parcel, in the layer's own names: None
  where that is not known, [] where the layer puts the parcel outside every
  district. `landingest`, `overlay_bulk` and `vet_leads` fill it beside
  `parcel.gcd`.
- **Where it is known,** the water sub-score reads only the record's districts
  that reach the parcel and scores a district at the parcel that the record
  does not name as a district not read; outside every district it takes the
  no-district path, its evidence "TCEQ's district layer at the parcel: none".
  The moratorium gate reaches by it.
- **Where it is not,** both read as before: every district the record names,
  county-wide, and the gate by `parcel.gcd`.
- **"&" is "and".** The gate's name matcher did not pair Henderson's record,
  "Neches and Trinity Valleys Groundwater Conservation District", with the
  layer's "NECHES & TRINITY VALLEYS GROUNDWATER CONSERVATION DISTRICT"; it
  does now. Each district a county record names (28 names in 21 records)
  matches its own name on the layer there and no other, and the engine suite
  holds it.

Measured on a 40-acre well parcel. In every county a parcel whose districts
are not known scores as before, on the spec alone and through the overlay. On
the sets of districts the layer puts at points 0.02 degrees apart, 396 sets in
the 254 counties, the water sub-score of 70 sets moves on the spec alone (17
up, 53 down) and of 81 through the overlay (28 up, 53 down). Most of the fall
is outside every district: in 53 counties a district covers part of the county,
and a parcel the layer puts outside it takes the no-district path, below the
county's score. 97% of Aransas' points lie outside Corpus Christi ASRCD, the
one district the layer puts there. In Hays, inside Barton Springs/Edwards
Aquifer CD, the EAA or Plum Creek CD and not Hays Trinity GCD (45% of its
points), the moratorium gate passes and the water sub-score rises from 0 to
between 37.5 and 50 through the overlay; inside Hays Trinity GCD it stays at 0
and the gate does not pass.

`landingest` (behind `score_parcel.py`) and `vet_leads` fill `parcel.gcds`
when they assemble a parcel, and `overlay_bulk`'s stored fields carry it once
it is run again. It travels with the site document, and the database scoring
path (`score_to_db.py`) hands it to the engine; a row whose site document does
not carry it reads county-wide, as before. That path did not read the site's
`gcd` until 2026-12-30 (the last section): `designations_bulk` writes the layer's SHORTNAMs there, joined with
" / ", and the gate's matcher pairs 6 of the 28 names in the county records
with their SHORTNAMs, against all 28 with their DISTNAMEs. Measured on a
40-acre well row in every county, on the spec alone: a row whose site document
does not carry it does not move; a Hays row whose site document carries Barton
Springs/Edwards Aquifer CD and the EAA rises from a water sub-score of 0, held
at the moratorium gate, to 50, and its score from 46.5 to 56.5.

Plum Creek CD is on 160.2 km² of Hays on the layer (18.6% of the district) and
is not in Hays' record. A parcel there is scored as at a district not named.
Named in the record, it would have counted under the missing-data share
(districts not read over districts named) as one of four districts for every
Hays parcel whose districts are not known, so it was left out of the record.
Since the share is by area on such a parcel (below), it would weigh 160.2 of
2,316.2 km² there.

## The share not read, by area, where the parcel's districts are not known (2026-11-15)

A district the water sub-score cannot read caps its confidence at 1 − 0.55 ×
the share of the record's districts not read, and takes 10 × that share off
its value. The share counted districts, one vote each. Where the parcel's own
districts are known, each covers the parcel, and one vote each is right. Where
they are not, a parcel may lie anywhere in the county, and a district on a
corner of it is not half of what it may lie under. Atascosa's record names
Evergreen UWCD, 3,157.7 km² of the county on TCEQ's layer as the crosswalk
measures it, and the Edwards Aquifer Authority, 17.8 km²; with the EAA's stage
read and Evergreen's not, the share was one half.

- **By area.** On a county-wide read each district the record names weighs in
  the share by its area in the county, from the crosswalk
  (`data/water/gcd_counties.json`, slivers set aside), matched to the record's
  name by the gate's matcher. An evidence row gives the share and the km² it
  rests on.
- **One vote each, as before,** where the parcel's own districts are known,
  for the layer's districts in a county whose record names none (none of them
  is read), and wherever a named district has no one area there on the
  crosswalk.
- Six county records name two districts or more (Travis, Hays, Medina,
  Atascosa, Comal and Guadalupe), and each district in them has its area on
  the crosswalk; the engine suite holds that.

Measured on a 40-acre well parcel in every county, on the spec alone and
through the overlay of 2026-11-15. Through the overlay six counties move: in
Atascosa Evergreen's share is 0.994, and the water sub-score falls from 47.5 to
42.6, its confidence from 0.725 to 0.453, the score from 57.3 to 56.3. In
Travis Southwestern Travis County GCD's share is 553.6 of 857.4 km² (water 40.0
to 38.5, confidence 0.725 to 0.645, score 53.6 to 53.3); in Comal Comal Trinity
GCD's 1,483.3 of 2,090.5 (water 47.5 to 45.4, confidence 0.725 to 0.610, score
51.9 to 51.5); in Guadalupe Guadalupe County GCD's 1,125.8 of 2,115.8 (water
47.5 to 47.2, confidence 0.725 to 0.707, score 54.0 to 53.9). In Hays, where
Hays Trinity GCD's reading past its TTL is scored as never read, its 965.0 of
2,156.0 km² takes the confidence from 0.81 to 0.754 and widens the band by half
a point a side; the water sub-score stays at 0. In Medina the two districts'
areas differ by 1.4 km² (3,454.7 and 3,456.1), and no figure moves at the
precision it is printed. On the spec alone only Hays' lines move (its two
districts not read weigh 0.552 of its area, against two of three) and Medina's
sub-score, by less than a thousandth of a point; no other county moves.

**The km² on the ellipsoid (later on 2026-11-15).** The crosswalk measured an
overlap's km² as square degrees at one latitude (111.32 × 111.32 × 0.84 km² a
square degree), which its builder called crude and never a published area:
about 6 per cent short at the state's southern edge and 4 per cent over at its
northern, 3.7 per cent short in Atascosa. Since the evidence row prints them,
the crosswalk (`gcd-counties-4`) gives each overlap's km² on the WGS84
ellipsoid, and the figures above are on it. Summed over its counties, each
district's km² come within 2 per cent of the acreage TCEQ's layer prints for
it, and 100 of 101 within 1 (the square degrees came within 1 per cent for
27). No district's counties moved, nor any share at three decimals; of the
figures above only Guadalupe's confidence moved, to 0.707 from 0.708.

## The rule of the place a tract lies in (2026-12-29)

The legal minimum that steps 2 and 3 of the financial test rest on is the rule
of the place where the tract lies: the county's own row for its aquifer zone,
lake band or management area, held together with the groundwater district's
minimum tract for a new lot's well (`landspec.lot_rules_at`,
`landspec.yield_bound`; `docs/knowledge/guides/04-engine-and-scoring.md`). A cap
on the number of lots (Kendall's one lot to ten acres) holds every product's
count, and the evidence row names the rule that binds.

**A tract that may hold no lot.** A tract smaller than the least the rule asks
of a lot used to be scored by a rule of thumb on lots to the acre, "large-lot
economics", at 48 with full confidence, while a tract that may hold one lot took
the no-evidence prior of 25. Both now go through the same test. No product fits,
so the sub-score is `None` with its rows shown, 25 is held in its place, the
band widens, and the page says "no new lot by right". Without a land value such
a tract takes the anchor of 25 less 12 for its lots an acre, at a quarter of the
confidence.

## The districts and the management area of a tract, from its stamps (2026-12-30)

Every county file carries two stamps of `designations_bulk`, read at the tract's
centre: `parcel.gcd`, TCEQ's short names of the districts there, and
`parcel.pgma`, the Priority Groundwater Management Area. The lots score read
neither. `parcel.gcds` and `parcel.in_pgma`, which it asked for, come from
`overlay_bulk`, which the intake chain does not run, so in every county file
each district that the county's record names counted everywhere in the county,
and no tract ever lost the 12 water points that the engine takes in a management
area.

- **The districts** are now read from the stamp by their legal names
  (`gcdnames.stamped`; TCEQ's layer holds 101 districts, no two under one name).
  "NONE" is the layer's word for a tract outside them all.
- **The area's 12 points** are taken of the water sub-score of a tract on wells,
  in a district and outside them all (`landscore._management_area`). A tract on a
  certificated public supply loses none.
- **Measured** on 2,020 tracts of 253 counties, eight a county: 246 scores move
  and no verdict does. 179 lose 2.4 points (the area), 62 lose 1.0 (tracts outside
  every district in a county that has one, which now take the no-district path).
  Three of the eight in Hays gain 10.0: they lie in Barton Springs/Edwards Aquifer
  CD, and Hays Trinity GCD's moratorium had blocked them. One in Liberty gains 1.0
  and one in Robertson 0.5, whose lot ceiling goes from 269 to 539 with Brazos
  Valley GCD's rule off it.
- **The energy score** takes 15 points of its own water part in a management area
  and asked the same unwritten field. It reads the stamp now: the 233 of those
  tracts that lie in one lose 5.6 to 5.7 points there, and no other tract moves
  (`platform/docs/energy-product.md`).
- **By the centre.** Of 24 tracts outside every district that lie within 3 km of
  one, about 11 have the district's line inside a circle of their own acreage.

## Reproduce

The Burnet run below was built on the Regrid export. That export and everything derived from it were
purged on 2026-10-09 (see `docs/data-licensing.md`), so these commands no longer have inputs; they are kept as the
record of how the run was made. Burnet can be rebuilt from TxGIO's public StratMap file instead.

```sh
python3 platform/etl/regrid_pull.py cad_local/regrid/burnet/tx_burnet.geojson --county Burnet   # the licensed export, not in git
python3 platform/bulk/enrichment_snapshot.py apply --county Burnet --snapshot data/burnet/enrichment_public.jsonl.gz
python3 platform/bulk/strategy_scores.py --county Burnet --apns data/inventory/burnet_candidate_apns.txt \
    --inventory data/inventory/burnet_candidates.csv --out data/burnet/scores_dsl2.jsonl
python3 platform/bulk/build_index.py --county Burnet --redo --strategy-scores
python3 platform/etl/test_dsl2.py
```
