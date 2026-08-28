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

## Scope: 81 counties, measured

`bulk/play_bulk.py` tags parcels against the EIA's own published play extents.
81 Texas counties intersect a named play, covering **4,785,379 parcels**.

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

### The hard problem, named honestly

> **Mineral severance is not available as free structured data anywhere in Texas.**

Whether the minerals under a parcel were severed, when, to whom, and in what
fraction lives in **county clerk deed records** — county by county, often as
scanned images with no text layer. There is no API. This is exactly why Enverus
and DrillingInfo can charge what they charge.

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

- **Resource** — plays present × thickness × depth. Stacked pay is worth more
  than a single bench.
- **Proven** — offset well productivity nearby. Production data required.
- **Availability** — is it leased, and does the lease look alive? Expired or
  never-leased is the whole game.
- **Water** — aquifer beneath, GCD rules, distance to disposal. An asset here.
- **Takeaway** — pipeline proximity; stranded gas is discounted gas.
- **Surface** — acreage, ownership concentration, existing pads.
- **Liability** — orphan wells, cleanup sites, discharge permits (RRC layers
  33–37). These *reduce* value and must be scored, not ignored.

## Solar, which is a third scorer and not this one

Different physics, different data: ERCOT interconnection queue, HIFLD
transmission lines and substations, slope, contiguous acreage under single
ownership. Distance-to-interconnect dominates everything else. Worth building —
but it shares only the parcel inventory with the other two, so it should not be
bolted onto either.
