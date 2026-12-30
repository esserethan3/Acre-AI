# Product #2 — the energy-rights scorer

A **separate engine**, not an enrichment pass over the subdivision product.

Product #1 asks *"can I subdivide this and sell lots?"* — OSSF floors, groundwater
districts, platting, road frontage. Its moat is 14 counties of hand-read
subdivision ordinances. **None of that prices a mineral interest.** A mineral
buyer does not care about the septic floor; they care about what is under the
land, whether anyone already owns it, and whether the lease on it has lapsed.

What DOES carry over is worth naming precisely, because it is more than it looks:

| Asset | Product #1 use | Product #2 use |
|---|---|---|
| 253 counties of parcels + owners | the inventory | the inventory |
| Connector/ETL architecture | — | unchanged |
| `landoverlay` aquifer / GCD / PGMA | water is a **constraint** | water is an **asset** |
| Verification discipline | caught a 10.76× state-data error | same |

**The water inversion is the sleeper.** In product #1 a groundwater district with
a permit moratorium blocks a subdivision. For an energy buyer, water availability
is revenue: frac-water sourcing and produced-water disposal are real businesses in
the Permian. The overlays were checked and are **already statewide** — they return
hits in Midland, Reeves, Karnes, Tarrant and Panola, not just the Hill Country.

It is a sleeper in a second way that cost real coverage. The engine reached for
`over_trinity_or_edwards`, which exists to fire Travis's 5-acre well floor and is
deliberately narrow — and it reads **False** over Ogallala, Pecos Valley, Carrizo
and Gulf Coast, which is most of the Permian, all of the Eagle Ford and all of
the Haynesville. Borrowing one engine's predicate for the other engine's question
turned "we have not named the aquifer here" into "there is no water here".

Product #2 now has its own fields: `parcel.aquifers` names them (Midland sits
over **Edwards-Trinity and Ogallala** — two sources, and two is a supply option
rather than a bigger number for the same water), and `parcel.gcd` names the
district. `"NONE"` is a *measured* absence — outside every district, pumping is
unregulated, which pays out — and is distinct from the field never being written.

Two things water does **not** claim, both stated on the parcel rather than left
to be assumed: an aquifer polygon says the formation is **present**, not that the
water is fresh, plentiful or permitted at rate (much Permian groundwater is
brackish, which suits frac and avoids competing for fresh supply, but is not the
same asset); and **disposal capacity has not been pulled**, so the score is
supply-side only.

## Scope: 109 counties, measured

`bulk/play_bulk.py` tags parcels against the EIA's own published play extents.
**109 Texas counties** intersect a named play. Of the 5,121,228 parcels in them,
**2,616,482 carry at least one play**; the rest sit inside a play county but
outside the play's mapped extent, which is a real distinction and is kept.

(The earlier figure of 81 counties / 4,785,379 parcels was taken before 51
counties were repaired out of Web Mercator. Karnes — core Eagle Ford — was
reporting no play at all at the time.)

Membership is a **list**, never one label — the Permian is stacked, and that
stacking is the value. Midland samples 100% Spraberry *and* 100% Wolfcamp-Midland.

Two documented blind spots: **Austin Chalk is not in EIA's dataset** (tight
carbonate, not shale), nor is the conventional Permian section (San Andres,
Yates, Clear Fork). "Not in a play" does not mean "no oil" — Howard County has
18,285 wellbores. And parcel COUNT is not opportunity: Barnett leads at 2.57M
parcels only because it underlies DFW, where Tarrant alone is 689,838 urban lots.

## The signal model

What the buyer is hunting: **an owner who does not know what they have.** That
decomposes into signals of different cost and availability.

### Available now, free and structured

| Signal | Source | Status |
|---|---|---|
| Play membership, stacked | EIA feature services | **built** (`play_bulk.py`) |
| Wells on/near parcel, with status | RRC public map service | **built** (`rrc_wells_bulk.py`) |
| Orphan wells | RRC layer 2 | **built** — liability AND re-entry candidate |
| Play thickness (isopach) + depth | EIA, per play | services located, not yet built |
| Aquifer / GCD / PGMA | `landoverlay` | **built, statewide** |
| Injection & disposal wells | RRC layers 3–4 | trivial extension |
| Pipelines, with operator + status | RRC layers 12–14 | takeaway capacity proxy |
| State-owned mineral leases | GLO | **built** (`glo_energy_bulk.py`) |

### The expired-lease signal, and how far free data gets

A Texas oil-and-gas lease terminates without production or continuous drilling.
So the detectable pattern is: **a parcel with a drilled well and no recent
production.** That needs production history by lease, which the RRC publishes —
but the map service carries **no dates, no operator, no production** (Well
Locations has 14 fields, all location and symbol).

Production lives in the bulk downloads, and the formats are the obstacle:

- **`Production Data Query Dump` — CSV** (`PDQ_DSV.zip`). The accessible one.
- `Oil Well Status (26 Month W-10)` / `Gas Well Status (26 Month G-10)` — EBCDIC.
  These are literally the "is it still producing" datasets.
- `Statewide Production Data Oil/Gas`, `P5 Organization` (operators) — EBCDIC.

All of them sit behind `mft.rrc.texas.gov`, a Globalscape GoDrive session portal.
It is a **public dataset the agency intends to distribute**, but it resists
automation from a headless environment: plain fetches return the JSF page, and a
browser hits ERR_CONNECTION_RESET through this egress. **The cheap unblock is a
human downloading `PDQ_DSV.zip` once in an ordinary browser.** After that it is
ordinary CSV and the pipeline handles it.

Note the reversal from product #1: there I argued the bulk downloads were the
wrong door and the map service was the right one. For the energy product that is
inverted — the map service cannot answer the question, and the bulk data must be
acquired.

**A nearer blocker than production history was parcel boundaries — now cleared.**
The cheapest visible signature of a lapsed lease is *wells on the parcel, none of
them active* — it needs no production data at all. It needs a **boundary**,
because a well 300 m from a centroid may be on this parcel or the neighbour's.
`bulk/rings_bulk.py` recovers boundaries from the StratMap shapefiles — one
catalogue, one schema, rather than `geom_bulk`'s per-county services, of which
two are registered and each new one is its own research job. It is selective:
a boundary only changes an answer where a well is near enough to be arguably on
the parcel, and the reach **scales with the parcel**, because a fixed 400 m
radius would exclude exactly the large tracts a mineral buyer wants. (Since
2026-12-30 the converter itself keeps the outline of every tract of 40 acres
and more, wells or none, so this pass serves older county files and the
smaller parcels.)

108 of 109 counties, 1,340,301 boundaries. Collin is the exception and not for
want of trying: its 211 MB archive truncates at 195–204 MB on every attempt.

Recomputing wells-on-parcel afterwards costs **no network at all** — the wells
are already cached per county — 16 minutes for 108 counties.

### The hard problem, named honestly

> **Private mineral severance is not available as free structured data anywhere in Texas.**

What the State itself kept is, where a lease of it is on the General Land
Office's map: the site page's `state_minerals` line reads whose the minerals are
under each (2026-12-26), and its silence is no sign that the State kept nothing.
Whether a private owner severed them, when, to whom, and in what fraction lives
in **county clerk deed records** — county by county, often as scanned images
with no text layer. There is no API. This is exactly why Enverus and
DrillingInfo can charge what they charge.

Any tool claiming statewide severance is either licensing it or guessing. For a
mineral-buying business this is *the* problem, and the honest options are:

1. **License it** (Enverus, TGS, county-level title vendors).
2. **Build it county by county** — some clerks publish searchable online indexes,
   which is automatable per county. Start with the 12 Eagle Ford counties, not
   all 81, and prove the path on a handful before anyone budgets for it.
3. **Proxy it.** Where a parcel's CAD record shows a *separate mineral account*,
   severance is implied.

**Option 3 was tested and it does not work from the free layers. Measured, so
nobody has to spend on it twice.**

Reeves County (Delaware Basin) publishes its own CAD feature service — the same
True Automation schema as Gillespie's. Across all **23,501 records**:

| probe | hits |
|---|---:|
| `legal_desc` contains MINERAL | **0** |
| contains ROYALTY | **0** |
| contains "MIN INT" | **0** |
| contains OIL or GAS | **0** |

The public GIS parcel layer is the **surface roll only**. Mineral accounts are
taxable property in Texas and certainly exist in the appraisal system — but they
carry no geometry, so they are never published to a *map* service. Looking for
them there is looking in the one place they cannot be.

What the CAD service *does* carry is the pointer: `Deed_Date`, `Volume`, `Page`
and `Number` — the county clerk reference for the instrument that conveyed the
surface. That is not severance, but it is the index entry a title search starts
from, and it is free.

So the live options reduce to **licence it** or **work the clerk records**, and
the remaining cheap experiment is the CAD's public *search portal* (the
`esearch.*` sites), which does expose mineral accounts because they are taxed.
That is a per-county portal, not an API — expensive, and worth testing on one
county before assuming it generalises.

## Scoring: what "profitable" decomposes into

Deliberately NOT a single number. The engine's existing discipline applies — a
bound, not a point estimate, and an unmeasured input reduces confidence rather
than scoring as zero.

**Built** (`energyscore.py`, seven sub-scores, weights in brackets):

- **Resource** [0.26] — plays present × thickness × depth. Stacked pay is worth
  more than a single bench. Thickness stays a *bracket*, because isopachs are
  contour lines and a midpoint would launder a contour map into a measurement.
- **Proven** [0.15] — offset wells and their status. Production history is not
  licensed, so this says so on every parcel.
- **Availability** [0.19] — visible encumbrance only. Private severance is
  unknown and reported as unknown; a high score here means *nothing visible
  holds it*.
- **Scale** [0.15] — how much land the interest covers, kept apart from how good
  it is.
- **Water** [0.09] — named aquifers, groundwater district, PGMA. An asset here,
  less 15 points in a management area. Until 2026-12-30 those were taken by a
  field that no pass of the intake chain writes; the stamp `parcel.pgma` is read
  now. That is 1.4 points of the whole where every part is measured, and 5.6 on a
  record that holds little besides its acres and its stamps.
- **Liability** [0.08] — orphan wells, inactive pads, and **contaminated
  sites**: the RRC's Operator Cleanup (3,432), Voluntary Cleanup (186) and
  Brownfield (42) registers, pulled once statewide rather than 109 times. Open
  and closed cases score separately — 549 open against 3,111 closed — because an
  open case is a live obligation and a closed one is contamination found,
  addressed and signed off, which is a far weaker signal than an open case and a
  much stronger one than nothing. Radius 1,000 m, chosen for soil and shallow
  groundwater rather than borrowed from the 1,600 m pooling radius. A register
  is not an assessment: absence means none reported, not clean ground.

- **Takeaway** [0.08] — distance to a pipeline, and to a **gas** pipeline
  separately. Stranded gas is discounted gas.

Weights sum to one and every weight has a sub-score, checked rather than
assumed. **Not built**: Surface (ownership concentration, existing pads).

### Takeaway, and why the commodity matters more than the distance

The Permian has repeatedly flared and paid negative Waha prices when takeaway
filled up, so distance to a gathering system is a real term in what the minerals
are worth — and the binding commodity is gas, because crude moves by truck at a
price and gas essentially does not. Reeves carries 4,200 natural-gas lines
against 1,600 crude, so a parcel 800 m from crude and 12 km from gas is not a
gas parcel; the two are tracked separately.

**An abandoned line is not takeaway.** Reeves publishes 209 of them against
5,790 in service. Counting them is the same error as counting a plugged well as
production — the pipe is in the ground and carries nothing. Excluding them moved
the county's median distance from 1,790 m to 1,834 m.

### Disposal, and the number that is not there

A Permian well makes several barrels of water per barrel of oil, and trucking it
far enough turns a good well marginal. RRC layers 3 and 4 give injection and
commercial disposal locations — and **nothing else**: OBJECTID, API, geometry.
No operator, no permitted volume, no remaining headroom. So the score measures
**distance to** a disposal well and says on the parcel that it is doing so. One
next door that is full is worth nothing, and nothing free says whether it is
full.

### Fragmented ownership, which is not severance

Found because Motley claimed 15.4x its own county area after the projection and
broken-polygon defects were removed. Crane carries **163 accounts under 64
owners on one section** — 864.062733 acres each, at the identical centroid,
written up 101 different ways; one of those legal descriptions reads
"1/2 INT IN U". Statewide: **55,194 shared tracts, 166,969 accounts, 21.3M acres
counted more than once.**

Grouped on acreage and **position**, not legal text. The text is too strict
(Crane's 719 records carry no legal at all) and acreage alone is too loose (Frio
has 405 parcels at exactly 0.161 acres scattered over 27 km — identical
subdivision lots sharing a size, not a piece of land). A tract entered N times
is one polygon, so every record carries the same centroid.

**It is not proof of severance.** Fractional mineral interests and undivided
surface co-tenancy are indistinguishable in this data. It is worth having
anyway: a tract split among a dozen accounts is the "forgotten property" a
consolidating buyer is hunting — interests scattered across heirs, each too
small to be worth anyone's attention, and no single owner positioned to say no.
So `availability` scores it as what it is: **easier to buy into than to
assemble**. And it carries an arithmetic warning, because each account holds the
WHOLE tract's acreage — a $/acre from one account's value over the tract's full
acreage is wrong by that account's share, and the share is in the deed.

### Two things this got wrong, and what they cost

**Nothing examined is not "nothing wrong".** The first cut scored a parcel with
no data at all at **57.1**, because liability started at 75 ("no visible
liability") and availability at 50. An unlooked-at tract ranked beside a checked
one. Both now return `None` until something has actually looked.

**Measuring more must not look like knowing less.** The composite chained
`attenuate()` across the five sub-scores — a conjunction operator, documented for
composing unknowns *inside* one claim, applied to a weighted **mean** of five. So
every sub-score that resolved dragged confidence down: a Reeves tract went from
two of five at 0.21 confidence to five of five at **0.15**. Ranked on the
defensible lower bound, that sorts unexamined parcels *above* the ones we know
most about. `landscore` already had the right shape — how much of the picture is
missing, *plus* how shaky the parts we hold are, added rather than multiplied.
The same tract now moves 0.31 → 0.68 and its band narrows from 66 points to 26.

## The angle is the product

Measured across 72,126 Midland parcels, the composite spans **52 to 60** — eight
points for an entire county. That is not a bug: 35% of the weight is resource,
and every parcel in a county sits over the same rock. **The rock is the county's;
the angle is the parcel's.**

So ranking on the number alone puts 400 indistinguishable tracts on a map. What
a mineral buyer sorts on is the acquisition thesis, and those are categorical.
`etl/export_energy_leads.py` carries one per parcel and ranks *within* it:

| angle | statewide | what it says |
|---|---:|---|
| `UNDRILLED` | 3,772,448 | searched, no well within 400 m — proven play, nobody drilled it |
| `OFFSET` | 669,006 | live well within 400 m — proven, and very likely already held |
| `NEAR-DEAD` | 489,356 | plugged or dry well within 400 m of the **centroid** — the neighbourhood's well until a boundary says whose it is |
| `HELD` | 88,143 | active well **on** the parcel — a ROYALTY purchase, not a worse parcel |
| `POOLED?` | 70,508 | dead wells on it, but a live well within 1,600 m holding the unit; or, since 2026-12-26, a unit mapped over its center as producing or held by production |
| `ORPHAN` | 16,196 | operator gone; interest often stranded, plugging liability attached |
| `LAPSED?` | **15,571** | dead wells on it and **no** live well within 1,600 m, nor such a unit over its center |

`LAPSED?` and `HELD` were both zero when this was written, because both need a
parcel boundary and boundaries existed for two parcels statewide. `rings_bulk`
now carries **1,340,301** of them, recovered from StratMap rather than from 109
separate county services.

### The correction that stopped `LAPSED?` from being a lie

Shipping "wells on it, none active" as a lapsed lease was wrong for nine
parcels in ten, and only measurement caught it.

Texas horizontals are drilled on **pooled units of 640–1,280 acres** — 1.6 to
2.3 km across — and a single producer holds the lease over every tract in the
unit. An operator who plugs the old vertical well and produces from a
horizontal half a mile away leaves exactly the pattern, with the lease alive.

Measured on 86,079 statewide parcels whose own wells are all dead: **82% have
an active well within 1,600 m.** In Howard County — the most heavily drilled in
the Permian — it is 99%: 440 of 443. So the wells pass records the distance to
the nearest *live* well at **unit scale** rather than parcel scale, and the two
cases are separate angles. Where that pass has not run, the weaker claim
(`POOLED?`) is the one made: absent evidence is not evidence of a lapse.

A radius is a stand-in for the unit itself, and some units are drawn. The
General Land Office maps those the State has a part in, for a road or a river
as for a tract. Since 2026-12-26 a parcel whose center lies in one filed as
producing, or as held by production, is `POOLED?` (`pooledunits.produces`)
unless it carries a live well of its own (`HELD`) or has an orphan near
(`ORPHAN`): with dead wells alone, with another's well within 400 m, and with
none, for `UNDRILLED` would tell a buyer that the ground is open where a well
farther off may hold it. The counts in the table are of the export before that.
A parcel in no such unit is told by the radius, as before: a unit with no State
land in it is not on that map.

The export is **round-robin across angles**, not top-N by score: `UNDRILLED` is
58.8% of the inventory *and* scores highest, so a straight sort would bury all
9,455 orphan-well parcels — the ones where the interest is most likely stranded.

Ranking inside an angle uses the **low end of the band**, never the headline
score. The band is widest exactly where least was measured, so ranking on the
midpoint floats unexamined parcels to the top on the strength of what nobody
checked. A solid 70 outranks a might-be-90-might-be-40.

`water` exists in **both** engines and means opposite things — a constraint in
product #1, an asset in product #2. Energy sub-scores therefore export prefixed
`e_`, and the map swaps the whole bar set rather than merging them.

## Solar, which is a third scorer and now exists

`solarscore.py` + `etl/export_solar_leads.py`. Different physics, different
data: HIFLD transmission lines and substations, slope, contiguous acreage under
single ownership. Distance-to-interconnect dominates and carries **half** the
weight; a parcel with no grid pass scores `None` rather than being ranked on its
acreage, because a parcel is not a solar site for being big and cheap.

| sub-score | weight | |
|---|---:|---|
| `interconnect` | 0.50 | distance to a line worth landing on, **and its voltage** |
| `assembly` | 0.25 | contiguous acreage under ONE owner |
| `cost` | 0.15 | land basis |
| `buildable` | 0.10 | slope, floodplain |

**The inversion is the argument for a separate engine.** A tract split across a
dozen undivided interests is a *find* for a mineral buyer — scattered heirs,
interests too small for anyone to watch, nobody positioned to say no. For a
solar developer the identical fact is close to fatal: a 100 MW array needs
700–1,000 contiguous acres and every extra signature is another chance for the
site to die on a queue deadline. `cotenancy_bulk` writes one field and the two
engines read it in opposite directions; a test pins both directions at once.

Water inverts across all three: a constraint in landscore, an asset in
energyscore, and here mostly an irrelevance — panels need no groundwater and a
district that will not issue a permit does not stop an array.

**Two absences, stated on every parcel rather than once in a legend.** The
**ERCOT queue** — spare bay, hosting capacity, queue position, curtailment
history — is what actually decides a project and is in no layer here, so
proximity is necessary and never sufficient. And **slope**: it needs a
per-parcel elevation call and has run on 4 of 109 counties, so `buildable`
returns `None` nearly everywhere and names the input it wanted.

**The county list is borrowed.** These are the 109 counties intersecting an EIA
oil or gas play — an oil-and-gas construct with no bearing on where solar
belongs. It happens to cover most of West Texas; the Panhandle and the lower Rio
Grande are under-represented for no reason connected to solar. Extending
`grid_bulk` past this list is what widens it.
