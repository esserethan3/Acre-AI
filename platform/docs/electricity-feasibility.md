# Electricity: who delivers, and the four things no map carries

`platform/etl/elecprovider.py` — read into the `power` site line

The grid pass stamps the utility's name and type on every parcel it reaches, and
the power line printed them. Two problems, one of them a correctness defect.

## The defect: a null rendered as a value

EIA-861 writes `"not available"` where it has no value. That string was passed
straight through:

    utility: City Of Lampasas (not available)

which is the source's null dressed as a utility type. Measured: **60 of the 141
Texas territories carry `TYPE = "not available"`**, and in Llano and Burnet alone
**4,263 parcels rendered it**. A null is now a null — the read reports the type as
unstated and names the registry that would state it.

## What the layer actually states, counted 2026-09-21

| | |
|---|---:|
| Territories | 141 |
| `TYPE` stated | 81 — cooperative 57, municipal 17, investor owned 6, political subdivision 1 |
| `TYPE` not stated | 60 |
| `REGULATED` stated | 34 |

`REGULATED` was held in the layer and **never rendered at all**. It is now, where
the layer states it; where it does not, the line says so rather than going silent.

## The name lookup, and why it is not a name join

The parcel carries the utility's `NAME`, stamped from a territory feature.
Recovering `REGULATED` means finding that feature again — **a sibling attribute of
the same record**, not two sources matched by name.

It is safe only because **all 141 names are distinct**, which the suite asserts as
a precondition. If a duplicate name ever appears, the lookup refuses rather than
picking one.

## The four things no territory map carries

A territory says who delivers. It does not say whether they *can* deliver what a
project needs, at what cost, or when. Each stays `None` with the document that
answers it, and **none is ever computed from distance to a line**:

| field | the document that answers it |
|---|---|
| `available_capacity_mw` | the transmission provider's or ERCOT's interconnection or large-load study for this specific point of interconnection |
| `interconnection_cost` | the transmission provider's facilities study and cost estimate |
| `will_serve` | a will-serve or service-availability letter naming the parcel and the load |
| `energy_price` | a retail contract where the area is open to competition, or the utility's filed tariff where it is not |

## Proximity is not interconnection

The nearest transmission line and substation are measured by the grid pass and
carried here unchanged, with the statement the power line has always made —
*proximity, not hosting capacity* — now joined by the stronger one:

> a line's distance is a distance: it is not hosting capacity, not a point of
> interconnection, and not permission to connect — a circuit crossing a tract may
> be fully subscribed, at the wrong voltage, or unavailable for a tap.

## What was considered and not built

**A competitive-versus-bundled read.** In ERCOT's competitive areas a wires
company delivers under a regulated tariff and a retail provider sells the energy;
elsewhere the utility is bundled. That distinction decides how a project buys
power, and it is the read this batch would most like to publish.

It is **not** built, because deriving it needs an ERCOT service-footprint boundary
this box does not hold. The only ERCOT geography here is
`data/ercot/queue_by_county.json` — **193 counties with a queued project**, which
is a count of projects, not a boundary. Using it as one would infer ERCOT's
footprint from where developers happen to have filed, which is not what it
measures. *Missing input: an ERCOT service-area boundary, or a per-utility
competitive-opt-in list.*

**Inferring the 60 unstated types from utility names.** "City Of Lampasas" reads
as municipal and "Kirbyville Light & Power Co" does not read as anything
reliable. Classifying a regulated entity from its trading name is the kind of
inference this repo does not make about regulatory status. *Missing input:
EIA-861's ownership field keyed by EIA utility id — which the HIFLD layer does
not carry, so there is no identifier to join on.*

## Source

HIFLD Electric Retail Service Territories, built on EIA-861, NBAM-hosted public
mirror — 141 Texas features, retrieved 2026-09-02. Fields read: `NAME`, `TYPE`,
`REGULATED`, `HOLDING_CO`, `CUSTOMERS`.

Territories overlap where Texas dual-certificates ground, and the pass keeps both.
