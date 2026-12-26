# Oil and gas: twelve measured fields that no row had ever shown

`platform/etl/oilgas.py` · rendered on the `oil_gas` site line ·
measured 2026-09-21 across all 260 held county files (12,565,496 parcels)

Texas splits the surface estate from the mineral estate, and a producing well is
the most visible consequence of that split: a pad, a tank battery, an access road
and a lease road the surface owner did not choose and usually cannot move. Two
bulk passes have been measuring exactly this under every parcel they reach.

## The defect: measured, stored, and never rendered

`rrc_wells_bulk` stamps eight fields and `rrc_cleanup_bulk` stamps four. **None
of the twelve reached a site line or a popup row.** They fed `energyscore`'s
liability sub-score and `export_energy_leads`, and nothing else. A person opening
an ordinary parcel saw nothing about oil and gas — no well, no orphan well, no
cleanup site — on a tract where all three had been measured. The single place a
well surfaced outside the energy export was the value-lead popup, and only within
400 m.

The `oil_gas` row now renders them, and the marker audit agrees: before this
batch `wells_checked_m`, `live_well_checked_m` and `cleanup_checked_m` were the
only three of fourteen markers with no row at all, attributed to
`energyscore.score_liability`. All fourteen now name a row.

## The three radii, declared rather than implied

The passes deliberately chose a different distance for each, because they are
three different questions:

| search | radius | constant |
|---|---|---|
| wells, any status | 400 m | `rrc_wells_bulk.NEAR_M` — beyond it a well is the neighbourhood's |
| the nearest **producing** well | 1,600 m | `rrc_wells_bulk.POOL_M` — pooled-unit scale |
| RRC cleanup sites | 1,000 m | `rrc_cleanup_bulk.NEAR_M` — soil and shallow groundwater |

The suite asserts each against the pass's own constant, and asserts the three are
distinct, so the sentence a reader sees cannot drift from the search that
produced it.

The pooling radius earns its own treatment. Texas pools leases at roughly
1,600 m, so a **producing** well that far out can still be holding the lease over
this tract — which is why the row reports it separately from the nearest well of
any status, and says why. That explanation is dropped when the producing well is
inside the 400 m well radius, where it is simply the same well the previous
phrase named.

## Never searched is not searched-and-empty

Statewide, measured across every held county file:

| | |
|---|---|
| county files held | 260 |
| **counties where the wells pass has run** | **109** |
| counties where it has not | 151 |
| parcels in total | 12,565,496 |
| parcels carrying `wells_checked_m` | 5,121,228 (40.8%) |
| parcels carrying `live_well_checked_m` | 4,733,555 |
| parcels with a nearest well | 1,348,977 |
| parcels with a nearest **producing** well | 2,030,813 |
| parcels with an on-parcel count (a boundary was held) | 1,340,301 |
| parcels with an orphan well within 400 m | 16,201 |
| parcels carrying `cleanup_checked_m` | 5,121,228 |
| parcels with an **open** RRC cleanup site within 1 km | 11,608 |
| parcels with a **closed** one | 57,338 |

The cleanup pass and the wells pass have reached exactly the same 109 counties
and the same 5,121,228 parcels — they run in the same chain step — so a parcel
that has one search has both, and the part-searched wording below is the shape
of a future divergence rather than a state the held files are in today.

Burnet carries the wells pass on 49,242 of its 49,988 parcels; Llano on **0** of
37,564. Rendering both as a blank row would tell a reader that a Llano tract has
no wells near it, which is a claim nobody has made. So:

- a parcel no RRC pass has touched renders **no row at all**, rather than an
  empty neighbourhood;
- a parcel where one pass ran and another did not says which one did not, and
  names it: *"no Railroad Commission well pass has run on this parcel
  (platform/bulk/rrc_wells_bulk.py), so this is unsearched rather than empty"*;
- a searched parcel reports each absence at the radius it was searched at.

## On the parcel needs a boundary

`parcel.wells_on_site` counts wells inside the parcel polygon and is stamped only
where a polygon is held — 1,340,301 parcels, against 5,121,228 searched. Absent,
it means **no boundary was available, not zero wells**. A centroid cannot answer
"on this parcel". The read keeps `on_site_known` separate from the count so the
two can never collapse into one falsy value, and where no boundary is held the
line says the question is unanswered rather than implying a clean tract.

## Open and closed cleanups are different facts

An **open** case is a live remediation obligation with someone still working it.
A **closed** one is neither clean ground nor never-contaminated: it is
contamination that was found, addressed and signed off, which counsel will want
to see and which is a far weaker signal. Closed sites outnumber open ones nearly
five to one in the held files — 57,338 parcels against 11,608 — so collapsing the
two would drown the strong signal in the weak one. They are never collapsed into
"a cleanup site nearby", and a parcel with a cleanup site is not also told there
are none.

A site register is not a site assessment: an absent listing means none was
reported, not that the ground is clean.

## What none of it answers

**A well location is not a minerals answer.** Whether a private owner severed the
mineral estate under a tract from the surface, and to whom, is a county
deed-records question that no Railroad Commission layer answers. The row can say
"there is a producing well on it", which is real and worth knowing before a drive
out, and it can never say the minerals are intact. The line carries that sentence
on every parcel it renders. What the State itself owns or keeps under a tract,
where a lease of it is on the General Land Office's map, the state_minerals line
tells (`platform/etl/stateleases.py`).

**A tract with no well on it may still be held.** Its lease can be pooled with
others into a unit, and a well anywhere in the unit then counts as one on each
tract committed to it, for the land and the depths inside the unit. Where the
State has a part in the unit, the pooled_units line tells whether the parcel's
center lies in it (`platform/etl/pooledunits.py`).

## What renders

A searched parcel with nothing found:

> no well within 400 m · no producing well within 1.6 km · no RRC cleanup site
> listed within 1.0 km — a well location is not a minerals answer … no parcel
> boundary is held here, so what is ON the tract cannot be told from what is near
> it — a missing on-parcel count is an unanswered question, not a count of zero …

A real Burnet parcel:

> no well inside the parcel boundary · nearest well 300 m (dry hole) · no
> producing well within 1.6 km · no RRC cleanup site listed within 1.0 km — …

A tract at pooled-unit scale:

> nearest well 388 m (plugged) · nearest producing well 1.4 km — pooled-unit
> scale: a producing well this far out can still be holding the lease over this
> tract — …

## Blocked

**The 151 counties where the wells pass has never run.** This is not a missing
input but unspent time: `rrc_wells_bulk` queries the RRC's public map service by
county bbox and pages it, and orphan wells and wellbores run to hundreds of
thousands of features, so the pass is slow and has only reached 109 counties. The
row is honest about it today; the fix is to finish the run, not to change the
read.

**Mineral severance.** The deed-records question above is blocked on the same
input as deeds #219: recorded instrument images from an endpoint that is not
robots-disallowed, login-walled or copy-order-gated, or authorized customer
uploads.

## Tests

`platform/etl/test_etl.py`, block `oilgas`:

- every declared radius equals its RRC pass's constant, and the three are
  asserted distinct
- an untouched parcel renders no row; a searched-and-empty one reports each
  absence at its own radius; a part-searched one names the pass that never ran
- no boundary and a measured zero are different states, not the same falsy value
- the pooling explanation appears beyond 400 m and is dropped inside it
- an open case and a closed one both render, and a parcel with sites is not also
  told there are none
- an orphan well is named with its radius and its plugging liability
- the not-a-minerals-answer and not-a-site-assessment statements are present
- an unmeasured distance is `None`, never `0.0`

And in the marker-audit block: all fourteen markers now name a row, the three RRC
markers name `row:oil_gas`, `energyscore` still reads them itself so its card
keeps its backing, and the engine fallback stays in the audit for the next marker
written before a row renders it.
