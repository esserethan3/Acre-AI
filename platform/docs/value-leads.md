# Value leads — the deal-flow pipeline

The scored map answers "where could you subdivide?" This pipeline answers the
question the buyer actually starts with: **which parcels look mispriced right
now, in the areas worth being in?** It runs entirely on local data (the
StratMap attribute rows in `cad_local/`), so a full 14-county pass takes
minutes and regenerates on demand.

```
cad_local/<County>.json          (stratmap_convert.py / txgio_pull.py)
        │
        ▼
bulk/value_screen.py       →  cad_local/<County>.value_screen.json
bulk/vet_leads.py          →  cad_local/<County>.vet.json
bulk/terrain_bulk.py       →  parcel.sfha_fraction / avg_slope_pct (FEMA, USGS)
bulk/access_bulk.py        →  parcel.nearest_road_m (TxDOT)
bulk/refine_cad.py         →  cad_local/<County>.tcad_refine.json (improvement-blind counties)
        │
        ▼
etl/export_leads.py        →  app/leads_<county>.geojson + app/leads.json
```

Run it end to end:

```bash
python3 platform/bulk/value_screen.py --all        # the mispricing screen
python3 platform/bulk/vet_leads.py --all           # engine gates, local-only
python3 platform/bulk/terrain_bulk.py --county Llano --flood --leads   # FEMA SFHA + FIRM coverage
python3 platform/bulk/terrain_bulk.py --county Llano --slope --leads   # USGS 3DEP, ~2 min/county
python3 platform/bulk/access_bulk.py  --county Llano --leads           # TxDOT road proximity
python3 platform/bulk/refine_cad.py --county Travis --top 200   # live CAD, polite
                                                   # (vet FIRST — see below)
python3 platform/etl/export_leads.py --all         # onto the map
```

## The screen (`bulk/value_screen.py`)

A lead is a parcel assessed **45–95% below its own neighborhood**, where the
neighborhood is honest about both *place* and *kind*:

- **Place**: a 3×3 grid of 0.02° cells (~2 miles across) centered on the
  parcel. At least **8 comps** in the neighborhood or no claim is made.
- **Kind**: comps come from the parcel's own **size band** (6 bands, 2 ac →
  640+ ac), because $/acre falls with acreage and comparing a 5-acre lot to a
  ranch manufactures fake discounts.
- **Area quality**: only neighborhoods in the county's **top 30% by median
  $/acre** survive — cheap land in a cheap area is not a lead.

**Assessed is not asking.** The screen finds parcels the appraisal district
carries far below their surroundings. Sometimes that is a data artifact;
often it is an estate, an absentee owner, or an ag valuation nobody has
challenged. Every dot is a lead to pull comps on, not a price.

### Confession filters

CAD legal descriptions confess defects, and the screen believes them:
`UNDERWATER`, `RESERVE`, `EASEMENT`, `BELOW THE 1020` (submerged below a lake
contour) are excluded before ranking, as are token assessments (< $250/ac on
2+ acres), suspected ag-exemption artifacts, and ratios below 0.05 (a 95%+
"discount" is a data problem, not a deal). Exclusion counts ride into the
manifest so a thin county explains itself.

### Value basis, by county

Counties publish different value columns, and the screen says which mode it
ran in rather than pretending they are the same:

| Basis | Counties | Meaning |
|---|---|---|
| `assessed_land` | most | land value per acre — the clean case |
| `market_total_vacant_only` | Travis-style, with year-built | total market, restricted to parcels with no year built |
| `market_total_improvement_blind` | Travis, Williamson | total market, **no way to see houses** — discounts partly reflect the neighbors' improvements, and the manifest note says so |

### The play

Each lead is classified against the verified county spec (`county_rules.yaml`):

- **subdivide** — big enough to split by right; lot count and assessed basis
  per lot ride along. The count is computed on **buildable** acreage: where
  the flood pass has measured an SFHA share, that land leaves the pool, because
  no county plats lots inside a floodplain. It also respects the **Edwards
  zone**, which
  changes the governing rule in Hays and Medina — computing it without the
  zone reported more lots than the county allows, and the map now flags a
  recharge-zone parcel so the lower count explains itself
- **conforming_lot** — a legal homesite, too small to split
- **sub_minimum_lot** — below today's minimum; value depends on grandfathering
- **unknown** — county floor not verified; yield figures are floors, not law

## The vet (`bulk/vet_leads.py`)

Every lead runs through the engine's actual gates using local-only inputs:
the jurisdiction overlays (`data/overlays/` — GCD, Edwards zones, LCRA's septic zone,
and the **aquifer** polygons that Travis's 5-acre well floor keys on)
decide *where* the parcel is, today's feed overlay decides the moratorium
gate, and the county spec supplies the rest.

The verdict is deliberately **three-valued**. Gates whose inputs this pass
cannot supply are reported `UNKNOWN`, never silently passed — a gate fed a
default is not a gate that ran. Road frontage is starved permanently (the
attribute rows carry no boundary, so there is nothing to measure frontage
against); the FEMA flood share is starved *per parcel*, only where FEMA never
mapped. So:

- `CLEAR` — every gate that *could* run, passed; unknowns are listed in the
  popup as "unchecked: …" because *clear so far* and *clear* are different
  claims
- `BLOCKED` — a decisive gate failed on real data; the reason rides along,
  including the assumption behind it: every parcel is vetted as individual
  well + septic (the CCN connector is live, this pass is local), and for five
  gates that assumption *is* the verdict, so those blocks say so

### Blanco: verified against the adopted ordinance

Blanco was the last county gated out entirely — 427 leads, `SPEC_INCOMPLETE`,
because its lot minimums were recorded from a PDF whose cover said **DRAFT**
and the county site had 403'd every automated fetch.

It answers now, and the adopted text is a **different file on a different
path**: `…approved by CC.pdf` under `page/0125/2026`, linked from the county's
own Development page. Its cover reads *"APPROVED in Commissioners' Court on May
28, 2019 / Revised/Approved on April 27, 2021 / May 9, 2023 / January 23,
2024"* and the word DRAFT appears nowhere in its 132 pages. §300.180, §300.190
and Table 300.240 are **verbatim identical** to the draft — the numbers were
right all along; only their status was wrong.

(Its text layer has a broken ToUnicode CMap and extracts as mojibake — zero
readable words — so the pages were rendered and OCR'd, and the table was read
off the page image rather than trusted to OCR column alignment. A number that
enters a BLOCKING rule is worth looking at with your own eyes.)

Blanco: **0 clear / 427 blocked → 427 clear / 0 blocked**, and the map drops its
"county rules not yet verified" caveat.

**Table 300.240 carried a fact the prose omits, and it is a modeling bug.** The
lot-size column is headed *"Minimum Lot Size (Acres) **(outside of Flood
Plain)**"* while the density column reads *"Ratio of **Total Acres** to number
of lots"*. Two numbers, two bases, in one rule. Netting the floodplain out of
the divisor — the general proxy for "lots cannot sit in a floodplain" — then
double-counts it. The county's own arithmetic is

```
lots = min( total acres ÷ divisor,  non-floodplain acres ÷ minimum lot )
```

and `floor(usable ÷ divisor)` sits below *both*: on 60 acres half in the
floodplain the county permits 6 lots and the engine returned 5.

Applied **only where a rule declares the split**. `measured_on` is recorded on
31 other rules with four distinct values and **no code has ever read any of
them**, so none has been validated against behavior; switching them all on to
fix one county is the mistake the reverted overlay-qualifier change already
made. Every other rule keeps today's arithmetic exactly — verified by A/B over
252 county × water × acreage × flood combinations: 18 changed, all 18 Blanco,
all from `None` to a real number. On live data it moves 3 of the 295 Blanco
leads that have a measured floodplain, all upward.

Two more of the same class fell out of this:

- **`value_screen` read the stored `ready_to_score` flag** — the exact
  hand-maintained boolean `landspec` exists to recompute, and whose drift its
  own audit prints `!!` for. It disagreed on Hays and Medina. That boolean
  drives the map's "yield figures are floors, not law" caveat, so a stale True
  publishes lot counts as law and a stale False hides a ready county. It is
  derived from provenance now; the stored flag stays as a cross-check only.
- **`pct_verified` is decoration.** Hand-maintained, consumed by nothing, and
  wrong nearly everywhere (Llano stores 82 where its provenance says 100).
  Blanco's is now measured rather than guessed; the rest are left alone and
  flagged.

### Parcel boundaries (`bulk/geom_bulk.py`)

Every `cad_local` row carried a centroid and a CAD-stated acreage and nothing
about the parcel's *shape*. That single absence sat behind three compromises:
`NO_LEGAL_ACCESS` starved permanently, `sfha_fraction` measured on a proxy, and
an acreage nothing ever checked.

Both ends of the contract already existed — `landingest._points_in_parcel` and
`_ring_area_m2` consume the ring format, and `terrain_bulk` reads `rec["rings"]`
— and nothing had ever populated it. A designed slot left empty, like
`measured_on` and the `RUNTIME_DATA_MISSING` gate that was never written.

(Since 2026-12-30 a county file keeps the outline of every tract of 40 acres and
more from its conversion on, so this pass is for smaller leads. The A/B below
stands for them; over 2,020 tracts of 500 acres and more the tract's own land is
83% of the box at the median, and half of it or less at 101.)

It pulls **leads only** (~18.6k of 1.2M), batched 100 APNs per POST against the
county's own parcel service: 99 features in 1.3s for 36 KB, so a 987-lead county
is ten requests rather than a thousand. Re-downloading fourteen counties of
StratMap shapefiles to recover polygons for the leads would have been the wrong
trade against a fixed disk allowance.

**What the flood proxy was actually doing.** Without rings, `FloodIndex.fraction`
samples a grid over a *square of the parcel's stated area centred on the
centroid*. A/B on 954 Williamson leads, box vs real clipping:

| | box proxy | clipped |
|---|---|---|
| mean SFHA share | 0.091 | 0.100 |
| failing the 60% terminal gate | 52 | 54 |

The aggregate barely moves, **which is exactly why this went unnoticed**. The
per-parcel picture is different: 72% identical, 17% moved ≥5 points, and **28
leads crossed the gate — 15 newly blocked, 13 newly cleared**. R382266 read
0.728 and is really 0.115 (a lead being thrown away); R038854 read 0.333 and is
really 0.800 (a lead a buyer would have driven out to see). The moves go both
directions, which is the honest expectation and matches what clipping did to the
Kingsland parcels.

**The stated acreage is good, with a tail that isn't.** Median disagreement
against measured geometry is **0.12%** across 954 leads — the appraisal
districts are accurate. But 9 leads (0.9%) overstate by more than 10%, and the
worst are false leads outright, because the entire discount is computed from
$/acre:

| APN | stated | measured | $/ac as screened | $/ac real |
|---|---|---|---|---|
| R319283 | 7.26 ac | 0.17 ac | $46,268 | $1,952,880 |
| R392187 | 19.02 ac | 0.71 ac | $53,273 | $1,425,337 |
| R039852 | 17.32 ac | 3.27 ac | $37,816 | $200,211 |

On three of these the county's *own* `Acres` field agrees with the measured
geometry against StratMap, so the geometry is corroborated rather than merely
different. They do **not** cluster at the top — only one is inside the top 100 —
so this is a scattered tail of bad rows, not systematic corruption of the
rankings. `parcel.measured_acres` is recorded **alongside** the stated figure
and never silently substituted for it: which number is right is a question about
a specific parcel, and the consumer whose whole output is $/acre is better
placed to decide than a bulk puller.

Registered so far: Williamson and Travis.

### The Travis acreage was in the wrong unit, and had always been

The single largest data defect found in this project. **Every one of Travis's
380,870 parcels read 10.76× too large**, and the constant names the mistake:
43560 / 4046.8564 = 10.7639 — square feet per acre over square *metres* per
acre. An area measured in ft² was divided by the metric constant somewhere
upstream in StratMap's own `GIS_AREA` field. Both loaders take that field at
face value, correctly; the source was wrong.

Three independent confirmations, because a blanket division across 380k rows
needs more than a plausible ratio:

1. **Against the county's own `tcad_acres`** on 1,106 leads — median ratio
   **10.7661** against a constant of 10.7639, 0.02% apart, with p25–p75
   spanning 10.752 to 10.779.
2. **Against pulled parcel geometry** — the shoelaced rings agree with
   `tcad_acres` to **1.003×** while disagreeing with the stored acreage by that
   same 10.76×.
3. **The county-level tell.** Travis is the most urban county in the set and
   its median parcel read **2.233 acres**, against Williamson's 0.187 and
   Hays's 0.236. 2.233 / 10.7639 = 0.207. It now reads 0.207.

**Why it hid for so long.** The screen compares a parcel's $/acre against its
*own county's* neighbourhood median, computed the same wrong way — so the
discount ratio, which is what the map shows, was almost unaffected. The damage
was in the **size band**: a 0.24-acre Austin lot recorded as 2.57 acres was
compared against genuine small-acreage tracts instead of against city lots, and
that mis-banding manufactured discounts wholesale.

**The correction removes 7,937 false Travis leads: 9,174 → 1,237.** The new
figure is corroborated by the same peer comparison that exposed the bug —
Travis leads are now 0.3% of its parcels against Williamson's 0.35%; the old
rate was 2.4%, a clear outlier nobody had reason to look at. It also explains
the Travis confirmation collapse documented above: most of those leads were
mis-banded urban lots, which is why the live-CAD check kept finding houses.

The vet result moves the same way and for the same reason — 611 clear / 626
blocked, against 6,255 / 2,919 before. With true acreage, far more Travis
parcels fall under the county's 5-acre well floor over the Trinity/Edwards
aquifer, which is the gate doing its job on numbers that are finally right.

The fix lives in `landingest.STRATMAP_ACRE_FIX`, once, because both loaders
need it and a second copy would eventually disagree about which counties are
affected. Every other county was checked; none shows the defect. The stored
county file carries an `_area_unit_corrected` sentinel so it can never be
corrected twice.

*Since 2026-12-28* the converter measures each outline and reads no acreage
from the field: the State's 2026 file of Travis is right, so the correction
would have made it 10.76 times too small, and other counties are wrong in it
that were right before ([free-parcel-data.md](free-parcel-data.md)). The table
serves `bulk/acres_repair.py` alone, for county files made before that day.

**Still to redo:** the scored `scored_travis.geojson` dataset is built from the
same acreage and has not been regenerated yet.

### Frontage, and the gate that can finally run (`bulk/frontage_bulk.py`)

With a boundary in hand, frontage is walkable: the length of the exterior ring
lying within a right-of-way allowance of a TxDOT centreline. **484 of 987
Williamson leads now have `NO_LEGAL_ACCESS` actually running and passing** —
and `unknown_gates: []`, the first fully-resolved gate set in the product.

Two things had to be got right first, and the first cut of this got the second
one wrong.

**The cached roads were too coarse to use.** `access_bulk` pulls centrelines
simplified to ~22 m, which is fine against a 400 m "is it landlocked-ish"
threshold and worthless for frontage: a Texas county-road right-of-way
half-width is about 9 m, so the simplification error is more than twice the
signal. Frontage pulls its own copy at ~2.2 m — matching the parcel rings —
into a separate cache, leaving the proximity numbers untouched.

**A zero is not a finding.** The first version wrote zero frontage as
"landlocked". Sweeping the threshold across plausible right-of-way allowances
moved the zero share from **62% (at 6 m) to 31% (at 40 m)**, and a third of a
county being landlocked is not credible. Measuring the gap from each
zero-frontage boundary to the nearest centreline explains it:

| gap to nearest centreline | share of zero-frontage leads |
|---|---|
| ≤ 20 m | 20% |
| ≤ 40 m | 17% |
| ≤ 80 m | 20% |
| ≤ 160 m | 18% |
| ≤ 320 m | 14% |
| > 320 m | 11% |

A smooth spread with **no cliff where a right-of-way would put one**. That is
the signature of a road *layer* that does not carry every street these parcels
front on — not of landlocked parcels. So the measurement is asymmetric, the
same shape as `PUBLIC_OWNER`, where a name that matches gates the parcel out
and a name we do not have does not:

- **frontage > 0** → real, corroborated physical access; the gate runs and
  passes on the engine's own terms, and the popup still says *"560 ft on a
  mapped road — legal access still unverified"*, because an easement, a
  driveway permit on a controlled-access highway, and a road that is actually
  private are all outside what geometry can answer.
- **no frontage found** → **nothing is written** and the gate stays UNKNOWN. A
  stored `0.0` would be the one claim this cannot support.

`frontage_m` is unit-tested against synthetic geometry: 300 m of frontage on a
300 m edge at the right threshold, zero for a distant road, and zero for a road
running wholly *inside* the parcel — which is what vindicated the two live
parcels whose centroid sat 0–1 m from a road with no boundary frontage at all.

Updating this broke two guards, both correctly. The starved-gate invariant
caught `NO_LEGAL_ACCESS` reacting to a newly-supplied input, and its own
anti-vacuity tripwire then fired when removing that input left the probe unable
to move any gate at all. `recorded_access_easement` went back into the probe —
no layer here reads deed records, and it still drives Comal's stricter
*county-maintained* road gate, which stays starved always.

### Oil & gas (`bulk/rrc_wells_bulk.py`)

Texas splits the surface estate from the mineral estate, and a producing well is
the most visible consequence: a pad, a tank battery, an access road and a lease
road easement the surface owner did not choose and cannot move. The engine has
carried `mineral_lease_active` and priced it all along; nothing had ever
supplied it in bulk.

Pulled from the **RRC's own public map service**, by county bbox and paged — not
from its "data sets available for download" page, which serves this as **EBCDIC
mainframe records** (30 of that page's links; against 21 fixed-width ASCII and
just 2 CSV). A spatial query answers the question actually being asked, which is
*is there a well on THIS parcel*; a statewide fixed-width dump does not.

**It is worth doing for three counties, not fourteen.** Wells inside each
county's parcel bbox: Atascosa 18,083 · Guadalupe 12,844 · Medina 5,887 ·
Travis 2,095 · Gillespie 12 · **Llano 2**. The Hill Country counties sit outside
the plays; Atascosa and Guadalupe are Eagle Ford.

Leads with a well within 400 m of the centroid: **Atascosa 366 of 1,005 (36%)**,
Medina 197, Guadalupe 43. Eight Atascosa leads and five Medina leads sit near an
**orphan** well, which is a plugging-liability question of its own and gets its
own line.

**Status is kept, because a plugged well and a producing one are different facts
about a parcel.** In a 1,000-well Atascosa sample, 417 were `Oil Well` and 325
`Plugged Oil Well`. Both leave a pad and a road; only one brings an operator
onto the land and pays a royalty.

**What it is not, and the popup says so on every line:** *"surface use, not a
minerals answer"*. Whether the mineral estate under a parcel was severed, and to
whom, is a deed-records question no RRC layer answers. Same asymmetry as road
frontage — it adds doubt, it never clears title.

On-parcel outranks nearby, and *on-parcel is only answerable with a boundary*.
Without rings the field is left absent rather than guessed from a centroid: a
well 300 m from a centroid may be on the parcel or on the neighbour's. The run
report says so out loud rather than printing a zero that would read as "no wells
found" when it means "no parcel had a boundary to test".

### A stale reading is not an incomplete county

The largest single correction this pipeline has made to itself. Hays Trinity
GCD put its drought page behind a bot challenge; the moratorium reading aged
past its 30-day TTL; and **all 741 Hays value leads came back BLOCKED with the
reason "4 blocking issue(s)"**. A buyer reading that would conclude Hays has no
usable subdivision rules. What had actually happened was one webpage going
unreadable.

Two separate faults, both of the same shape — *a gate fed by the wrong input*:

1. `SPEC_INCOMPLETE` counted a stale **condition** as an incomplete **spec**.
   Those mean opposite things. A stale rule says we do not know the county's
   ordinance well enough to make any claim. A stale condition says we know the
   rule perfectly and have lost sight of today's reading — one gate going
   unknown, not the county's regulations. Provenance now carries
   `kind: live_condition` (and anything under a `live_feed` node is one by
   construction, so it cannot drift out of the category), and readiness skips
   those. A stale *rule* still blocks; an `UNVERIFIED` live reading still
   blocks, because never-confirmed is a spec gap whatever it describes.
2. Worse, the moratorium gate went on **asserting the stale value** — telling
   188 buyers "HTGCD is not issuing permits" as fact, from a page nobody had
   read in five weeks. A reading past its TTL is not a reading. The gate now
   returns `starved=True` with `passed` still `False`, so any caller that has
   never heard of the flag fails closed exactly as before, and a three-valued
   caller reports UNKNOWN.

Unknown alone would have been its own downgrade — a district that was refusing
permits five weeks ago is not the same unknown as one that was issuing them —
so the gate carries the last reading and its age, and the popup and call sheet
show it: *"Hays Trinity GCD permit status not confirmed for 36d (was refusing
new permits when last seen)."*

Result: Hays goes from **0 clear / 741 blocked** to **676 clear / 65 blocked**
(the 65 are real, measured floodplain), with the 188 parcels actually inside
HTGCD carrying the unknown. No other county moved.

One thing found on the way: `county_rules.yaml` had a note promising that a
null live reading was "checked separately at scoring time via the
`RUNTIME_DATA_MISSING` gate." **No such gate was ever written.** An earlier fix
had downgraded that one node's severity to silence the symptom and nothing
picked up the slack. Per-gate starvation is that check, done at the gate that
reads the data — a general "runtime data missing" gate cannot say which
decision it spoils.

Two signals ride along regardless of verdict:

- **Aquifer** — Travis's 5-acre well floor asks "over Trinity or Edwards?",
  which is the aquifer polygon, not the Edwards recharge zone. Using the zone
  as a stand-in published 2,551 Travis leads as gate-clear on land the county
  blocks.
- **PGMA** — a TCEQ Priority Groundwater Management Area is designated
  groundwater stress, independent of any district's drought stage; it costs
  the engine's water sub-score 12 points. 5,487 leads (30%) sit inside one,
  and for a lead whose play is "drill a well and split it" the buyer should
  see that before the drive out.
- **Terrain** — `bulk/terrain_bulk.py --slope --leads` samples USGS 3DEP
  (5 points per parcel, 150 points per request) and the popup reports the
  band `landscore` prices earthwork on: flat / rolling / hilly / steep. All
  18,591 leads resolved at 100%; 19% are hilly or steep, which is real
  development cost that was invisible before. Slope feeds no gate — it moves
  the physical sub-score — so it changes no verdict, only what the buyer sees.
- **Access** — `bulk/access_bulk.py --leads` measures the straight-line
  distance from the parcel centroid to the nearest segment of TxDOT's 2023
  Roadway Inventory, and the popup speaks up only past **400 m**: every rural
  parcel is some distance from a road, and a row reading "80 m" on nine leads
  in ten buries the one at 2.9 km. 2,635 leads (14%) carry the row; Bandera
  and Burnet lead, Travis's median is 47 m and Williamson's 129 m — the urban
  counties, as expected.

  **This is not frontage, and it never becomes frontage.** Frontage needs the
  parcel *boundary*; StratMap gives this pipeline a centroid and an acreage.
  So the measurement only ever adds doubt — a centroid 2.9 km from any mapped
  road is very probably landlocked and worth saying before someone drives out
  — and never removes it: `NO_LEGAL_ACCESS` stays `UNKNOWN` in the vet no
  matter what the distance says, and a test asserts exactly that. Verdicts
  were unchanged in every county after the pass, which is the point.

  One near-miss worth recording: a first 500-record sample of the TxDOT layer
  returned only RM/SH/PR and nearly got the dataset written off as
  state-highway-only. Full enumeration over Llano found 1,021 CR and 1,033 LS
  segments, 2,086 of them functional class 7 (local). The *ordering* was the
  problem, not the coverage — a sample of an ordered feed is a sample of the
  ordering.
- **Flood** — `bulk/terrain_bulk.py --flood --leads` measures each lead's
  share inside a FEMA Special Flood Hazard Area, and the 60% terminal gate
  then blocks on it: 965 leads statewide. Crucially it also pulls where
  FEMA's map has zones, because "no SFHA polygon here" and "FEMA never mapped
  here" are different facts. Outside the map the measurement is left absent
  and the gate reports UNKNOWN — 528 leads in Real, Gillespie and Blanco,
  which would otherwise have been cleared as dry on a zero nobody measured.
  Until 2026-11-08 the pass read the map's extent from the **FIRM panels**,
  whose rectangles reach across county lines, and it still stamped 359 of
  the 757 large tracts in those three counties at 0.0, on ground FEMA never
  mapped. It now reads the extent from the zones themselves
  (`water-evidence.md`, "FEMA's mapped area").

## The live refinement (`bulk/refine_cad.py`)

Travis is improvement-blind in StratMap, but TCAD's own public MapServer
carries the land/improvement split. This pass point-queries the **top leads
only**, one request per 0.8s — it is someone else's server, and 200 careful
queries beat 8,645 rude ones. Each checked lead becomes one of:

- `confirmed_vacant_cheap` — no structure ≥ $10k **and** land value alone
  still clears the 0.55 bar against the market-basis neighborhood median.
  Conservative by construction: land never exceeds market, so clearing the
  bar on land is cheap *a fortiori*.
- `demoted_improved` — a real house was hiding in the market value
- `demoted_land_basis` — vacant, but land value alone can't prove the
  discount (near-misses; still leads, labeled as unproven)

Results are resumable (re-running skips checked APNs) and land in
`cad_local/<County>.tcad_refine.json`.

**Vet before you refine.** The refiner skips leads the engine already blocks,
so a stale vet spends queries on parcels that will be thrown away — 511 Travis
queries went exactly that way when the aquifer and flood gates landed after
the refinement had run. `refine_cad` now warns when the vet is older than the
screen, and treats a missing vet as stale.

**Refine the top, and read the result as a verdict on the list.** Bucketing
2,400 checked Travis leads by rank shows the confirmation rate collapsing and
the house rate climbing:

| rank | confirmed vacant + cheap | carries a house |
|---|---|---|
| 0–399 | 6.3% | 15% |
| 800–1199 | 0.0% | 27% |
| 1600–1999 | 0.4% | 46% |
| 2400–2799 | 0.0% | 66% |

28 of the 34 confirmations were in the top 400. Sweeping linearly past that
spends someone else's server capacity re-proving a settled point.

**The two improvement-blind counties are not equally unreliable**, and the
difference is structural rather than a matter of degree. Williamson's full
935-lead run:

| rank band | confirmed | carries a house |
|---|---|---|
| 0–299 | 24.5% | 46% |
| 300–599 | 28.0% | 42% |
| 600–899 | 23.4% | 47% |
| 900–1199 | 15.3% | 55% |

Overall **30% confirmed vacant and still cheap** (282 of 935), and the rate
does *not* collapse with rank the way Travis's does. Travis is worth its top
few hundred; Williamson's list is workable end to end. Those are different
products and should be worked differently.

## Assemblage and motivation

Several leads in the **same subdivision** are one negotiation and one
development, not N separate finds. Every member of a 3+ lead cluster
carries the cluster's size, combined acreage, and combined assessed basis.
Two refinements keep the signal honest:

- **Owner concentration** — when one owner holds ≥2 lots and ≥half the
  cluster, the popup says "one owner holds N of them": developer inventory
  or an estate, a single counterparty. Only the *count* is exported; owner
  names never leave the screen.
- **The diffuse-cluster warning** — a 20+ lead cluster with *no*
  concentrated owner usually means the whole area is assessed low (the
  assessment practice showing through), not twenty separate bargains. The
  popup says to verify against real comps.

Motivation signals ride along where the CAD publishes them: **tenure**
("held 31 yrs" — deed-year derived) and the **out-of-state owner** flag.
Long tenure plus absentee ownership is the classic profile of a seller who
hasn't looked at the market in years.

## The export (`etl/export_leads.py`)

One Point per lead; the map's `score` **is the discount** (percent below the
neighborhood median), so the existing slider becomes "minimum discount" the
moment a leads dataset is selected. Vet verdicts, pending unknowns, TCAD
refinements, the play, and the honesty flags all ride into the popup. The
merge rule everywhere: **a record makes its claim; an absent record makes
none** — no vet file is not `CLEAR`, no refinement is not vacancy.

## The buyer-facing outputs

Two files turn the map layer into something a person works from; both read the
exported geojson, so they can never disagree with what the map shows.

**`etl/digest_leads.py` — the morning call sheet.** Top N gate-clear leads per
county as `cad_local/digest.csv` (machine-sortable) and `digest.md` (readable).
BLOCKED leads never appear — a call sheet with blocked parcels wastes the
morning. Flood share, hilly/steep terrain and "nearest road 2.9 km" ride in
the notes column; the access note is *cut from the map's own string* rather
than recomputed from the metres, so the sheet cannot disagree with the popup
about which leads are flagged.

**`etl/lead_delta.py` — what changed.** A standing list of 18,000 leads is a
database; what a subscriber works is the delta. It diffs today's leads against
the last snapshot (`cad_local/lead_history.json`) and writes `delta.md`: leads
that entered the list, leads that left, and discounts that moved 5+ points
(below that is assessment noise). Two honesty rules are built in:

- **The first run makes no claims.** With no prior snapshot there is no delta,
  and calling 18,000 standing leads "new this week" is a lie a buyer catches
  immediately. It records the baseline and says so.
- **"Gone" means gone from the list.** A lead leaves because it sold, because
  the county reassessed it, or because *our own filters changed* — this pass
  cannot tell those apart, and the report says which claim it is making.

**`bulk/explain_parcel.py` — show your work.** For any APN it prints the CAD
facts, then each screen stage with the actual number against the threshold
that governs it, then the vet's verdict with its unchecked gates and the TCAD
result if there is one. A parcel that is *not* a lead gets the same treatment
in reverse — which filter stopped it and by how much. It imports the screen's
own constants and predicates rather than restating them, so it cannot drift
into defending a decision the screen never made.

```bash
python3 platform/bulk/explain_parcel.py --county Llano --apn 20838-000-0020-1
```

## The license line, drawn on purpose

`scored_*.geojson` exports are committed. `leads_*.geojson`, `leads.json`,
and everything under `cad_local/` are **gitignored** — derived from StratMap
attribute rows, local use only, never redistributed. Owner names never enter
any export. The app treats a missing `leads.json` as "no leads yet", never
as an error.
