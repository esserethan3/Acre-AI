# Zoning: how old it is, and what it does not say

`platform/etl/zoningauthority.py` — read into the `zoning` site line

The zoning pass stamps the city's own district code on a parcel and the line
prints it. Two things were missing, and both change what a reader should do.

## How old the layer is

The overlay carried only a **retrieval** date. Read against each city's own
ArcGIS service (`editingInfo`, 2026-09-21), **38 of the 46 layers publish when
the city last edited them** — and they are not all recent.

| | |
|---|---:|
| Cities with a zoning layer | 46 |
| Publishing a layer edit date | 38 |
| Service answered with no edit date | 8 |
| El Paso — service did not answer | 1 (counted in the 8) |
| **Layers 3+ years past their last edit when read** | **9** |

The nine: Bastrop, Beaumont, Buda, Killeen, Kyle, **League City**, Lubbock,
Royse City, Uvalde. League City's zoning layer has not been edited since
**2017-02-20** — nine and a half years before it was retrieved on 2026-09-02. A
reader seeing only "retrieved 2026-09-02" would have no way to know.

## A layer edit date is not an effective date

This caveat travels with every date the module reports, and the suite fails if
it stops:

> this is when the **city last edited the layer**, not when the ordinance took
> effect and not when it was last amended — a city can amend without
> republishing and republish without amending; the effective date is in the
> ordinance.

`is_effective_date` is a field, and it is always `False`. Effective ordinance
dates are not held.

## What a district code does not say

A district code is a pointer into a use table, not the table. The line now names
what it omits rather than letting a code look like an answer:

> the permitted and conditional uses, density, height, lot coverage, setbacks and
> parking are in the ordinance, and any pending rezoning case is on the city's
> docket — neither is held here.

## The city's own district vocabulary

Extracted from the held overlay: **1,921 district codes across 46 cities**, each
with the description the city publishes and the folded class. A tract zoned `LI`
in Austin now reads alongside that city's other three industrial districts —
`IP`, `MI`, `W/LO`. That is the shape of a rezoning question.

It is a list of codes the city uses. It is **not** a claim that any of them could
be obtained for this tract, and the line says so in those words.

## Current permissions are not a future land use plan

A comprehensive plan's future-land-use map looks like zoning, is published beside
it, and **grants nothing** — it is what a city says it would like the ground to
become. Publishing one as zoning would tell a buyer they may build something no
ordinance permits.

`reads_as_future_land_use()` refuses a layer whose service name or URL carries
future-land-use vocabulary (`future land use`, `FLUM`, `comprehensive plan`,
`land use plan`, `preferred scenario`). None of the 46 held layers trips it.

**A second test was measured and thrown away.** Scoring a layer by whether its
codes look like category phrases rather than short codes seemed like a stronger
signal. On the 46 held layers it flags:

| city | share of codes that are long or spaced | example codes |
|---|---:|---|
| Hutto | 1.00 | `Agriculture (AG)`, `General Commercial (B-2)` |
| Pflugerville | 0.96 | `Campus Industrial District` |
| Leander | 0.96 | `406 Hazelwood PUD` |
| San Antonio | 0.73 | `AE-1 S`, `AE-2` |

All four are genuine zoning layers — Hutto writes the description into the code
field, Leander's codes are PUD names, San Antonio's carry overlay suffixes. A
guard that refuses four real zoning layers out of 46 is worse than the risk it
addresses, so only the name test is kept. The suite asserts those four cities
still have their districts.

## Still not held

* **Effective and amendment dates** — in each city's ordinance.
* **Permitted uses, density, height, coverage, setbacks, parking** — in the use
  tables of each ordinance, 46 documents.
* **Pending rezoning cases** — on each city's case docket; some cities publish a
  case layer, most do not.
* **Counties do not zone in Texas**, so a tract outside a city has no zoning to
  read. The city line already says whether the parcel is in a city, in an ETJ
  (city platting, no zoning, LGC 212) or unincorporated.
* **A city with no layer is UNREAD, not unzoned** — the zoning line already said
  this and still does.

## Source

Each city's own ArcGIS service, listed per city in
`data/overlays/zoning.meta.json` with its source URL, code and description
fields, polygons pulled, district count, retrieval date and — new here — the
service layer name and the layer's last edit and schema edit dates.
