# How deep will a well have to be drilled here

`platform/etl/well_depth_surface.py` estimates a **borehole depth** at a target
from the drillers' reports around it, and says how wrong that estimate is.

    python3 platform/etl/well_depth_surface.py --county Llano
    python3 platform/etl/well_depth_surface.py --county Llano --json out.json

## What the number is, and the four it is not

`BoreholeDepthFt` is how deep the hole was drilled. That is a drilling-**cost**
input. Read as a water-supply answer it is four different questions away from
one, and each of those four is held somewhere else:

| Quantity | What it means | Where it is |
|---|---|---|
| **Borehole depth** | how deep the hole was drilled | here, and `parcel.area_well_median_depth_ft` |
| Depth to standing water | where water stood in the hole while it was being made | `sdrwell.level_clause` |
| Screened interval | where water enters the well | `sdrwell.screen_clause`; `gwdb_construction` under the state well number |
| Test yield | gallons a minute during one test of one well, with the test's kind | `sdrwell.test_clause` — most of those tests are not pumping tests |
| Sustainable production | what a well can be pumped at year after year | **nothing here measures it**, and no figure in this module approximates it |

## The sample: supply wells, which is what it always claimed to be

`TwdbWellConnector.SUPPLY_USES` is the one definition, shared by the connector,
`twdb_wells_bulk` and this module, of a use that means somebody drilled here to
get water. The surface reimplemented its loader and kept neither that filter
nor the `LocationError` guard. Across the 185 cached counties, 537,448 reports:

| ProposedUse | reports | median depth |
|---|---:|---:|
| Domestic | 249,067 | 260 ft |
| Irrigation | 65,934 | 236 ft |
| Rig Supply | 39,591 | 320 ft |
| Stock | 39,141 | 233 ft |
| Test Well | 21,229 | 480 ft |
| Industrial | 10,445 | 360 ft |
| Fracking Supply | 7,180 | 400 ft |
| Public Supply | 4,461 | 490 ft |
| **Monitor** | **56,793** | **30 ft** |
| **Environmental Soil Boring** | **37,373** | **20 ft** |
| **Injection** | 1,745 | 48 ft |
| **Closed-Loop Geothermal** | 1,036 | 250 ft |
| **De-watering** | 716 | 57 ft |
| **Extraction** | 131 | 100 ft |

The bold rows are not wells drilled to supply water. A monitoring-well cluster
usually marks a contamination site, and sixteen of them beside a target dragged
the estimate towards 30 ft. `Test Well` is out too: it is drilled to find out
rather than to supply, and 480 ft against Domestic's 260 says it is a different
population. `Closed-Loop Geothermal` is a heat exchanger, not a water well.

### "Livestock" is a use this layer has never written

`SUPPLY_USES` named `"Livestock"`. The layer writes `"Stock"`. Every stock well
in Texas — 39,141 reports, the third-largest use — failed the membership test in
silence, in the connector, in the bulk pass and in the fixture the suite tested
them with, which had been written from the same wrong name. Nothing errored; the
count simply came back smaller everywhere, and `parcel.area_supply_well_count`
is the only water signal that varies parcel to parcel.

Corrected, measured on the held county files: the nearby supply-well count rises
on 16,027 of Llano's 37,564 parcels (42.7%) and 10,916 of Burnet's 49,988
(21.8%), **falls on none**, 118 parcels go from no nearby supply-well evidence at
all to some, and `parcel.existing_well` is newly asserted on 145.

`"Fracking Supply"` joined at the same time for consistency rather than reach:
the set already admitted `"Rig Supply"`, which is the same use — water produced
to supply an oil-field operation — under the older label.

**The re-stamp is done.** The corrected `SUPPLY_USES` changed stamped values, so
every county with a well cache had to be re-stamped from that cache (no
network). The run that followed the fix reached 131 of the 185 cached counties
before the container restarted under it; the remaining **54** were re-stamped
on 2026-09-21 with the change measured parcel by parcel: **277,571 parcels,
`parcel.area_supply_well_count` rose on 91,880 (33.1%), fell on none, and 19,408
went from no nearby supply-well evidence at all to some** — Motley 3,002 of
4,417 parcels up, Menard 2,926 of 5,697, McMullen 1,267 of 3,746 — in 133
seconds, no county failing. The statewide index was then rebuilt with
`build_index.py --stale`, which every one of the 253 counties needed anyway:
they had all been built under an older schema, and DuckDB widens each differing
column back to VARCHAR until the last one is redone.

## Two choices, both made by cross-validation

Leave-one-out cross-validation already chose the distance power. It now also
chooses the comparable rule, because measurement said the rule is not obvious.
Both arms are scored on the same wells, so the numbers compare.

**Dropping the non-supply reports from the comparable pool is not a choice.**
Measured across 183 counties with enough wells, holding the evaluation set fixed
at the supply wells: RMSE falls in 161 counties, rises in **none** (worst case
−0%), median 4.8% better.

**Purpose-matching is a choice, and the county makes it.** Asking that a
comparable share the target's `ProposedUse`, against the supply-only pool:
better in 110 counties, **worse in 48**. Median 2.4% better; Johnson 33% better,
Gray 13% worse.

| County | every well | supply only | + same purpose | baseline |
|---|---:|---:|---:|---:|
| Kleberg | 344 ft | — | **164 ft** | — |
| Jim Wells | 165 | — | **95** | — |
| Wise | 111 | 104 | **89** | 136 |
| DeWitt | 251 | 244 | **184** | 272 |
| Burnet | 109 | **100** | 103 | 206 |
| Llano | 83 | **83** | 83 | 108 |
| Gaines | 48 | **47** | 47 | 64 |

A tie goes to the whole pool: a smaller pool is a stronger claim and has to earn
it, not merely match it. A purpose group under `MIN_GROUP` (30) falls back to the
whole supply pool rather than reaching for a nominal match. `analyse()` reports
which rule won and what the other scored.

## The aquifer is an uncertainty flag, not a filter

TWDB's major and minor aquifer polygons carry an outcrop / downdip code, which
looks like the obvious comparable rule. Measured, it is not. Adding "same
aquifer zone" to purpose-matching:

| County | purpose | + aquifer zone |
|---|---:|---:|
| Llano | 83 ft | 84 ft |
| Burnet | 103 | 102 |
| Wise | 89 | 90 |
| DeWitt | 184 | 225 |

Restricted to the wells whose sixteen nearest actually **straddle** a mapped
contact — where the geology has something to say — it still does not work:
Burnet 120 → 118, Llano 112 → 112, Wise 111 → 113, DeWitt 461 → 624. At this
spacing the sixteen nearest wells are nearly always on the target's own side of
a contact anyway, so the filter mostly thins the pool.

Those same numbers say something worth publishing, though: **a straddling
neighbourhood is harder.**

| County | interior | straddling a contact | share straddling |
|---|---:|---:|---:|
| Llano | 71 ft | 112 ft | 26.3% |
| Burnet | 85 | 120 | 46.8% |
| Wise | 84 | 111 | 16.2% |
| DeWitt | 145 | 461 | 6.8% |
| Gaines | 45 | 63 | 8.9% |

So the contact is a reason to widen the interval and never a reason to choose
comparables.

## The county line is not bounding this answer

It was bounding `sdrwell`'s, so it was checked here too. It is not, for a reason
particular to this cache: `twdb_wells_bulk.county_bbox` pads the county's extent
by 1.5 × `AREA_DEG` deliberately *"so a parcel on the county line still sees the
wells across it"*. The cache already reaches past the boundary.

Measured after de-duplicating by ObjectId: only 2.1%–5.1% of a county's wells
draw any comparable from a neighbouring cache, 7–28 per county get a **nearer**
one, and RMSE moves by 0–2 ft. The neighbour pool is not built.

### These caches must never be summed

That check found what the padding costs: **132,304 of the 537,448 cached records
(24.6%) are a well another county's cache already holds.** 2,335 ObjectIds are in
both Llano's and Burnet's; 67% of Kleberg's are in Jim Wells'; 825 wells appear
in four caches. 432 cache pairs share at least one well.

`dedupe()` keys on the ObjectId where the cache carries one. The first attempt at
the cross-county measurement above did not, and showed a 56 → 8 ft "gain" that
was every shared well being predicted from its own duplicate at zero distance.

## What a target gets

| Field | What it is |
|---|---|
| `well_depth_idw_ft` | the estimate, from the rule and power the county's cross-validation chose |
| `loocv_rmse_ft`, `plausible_range_ft` | the county's own leave-one-out error. IDW has no error model; this is not a model standard error |
| `nearest_comparable_m` | how far to the nearest well in the pool the estimate used |
| `nearest_well_m`, `nearest_well_use` | the nearest supply well of **any** purpose, and what it was drilled for |
| `beyond_support` | the nearest comparable is farther than `SUPPORT_M` (3 km). The surface is extrapolating; do not read the number |

The nearest hole in the ground and the most relevant comparable are different
facts and a reader is entitled to both.

## What this is not, as a method

Inverse-distance weighting on log depth, back-transformed by the median — no
lognormal bias correction is claimed. IDW has no error model and bullseyes
around extremes; the LOOCV RMSE is the error to carry. Kriging with a fitted
variogram is the professional step up, and it needs a variogram the sampling
supports — drillers' reports cluster where the subdivisions are.
