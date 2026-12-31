# Electricity: who delivers, and the four things no paper carries

`platform/etl/elecprovider.py` — read into the `power` site line, the power
readiness, the load zone, the letters, the checklist and the property report

## Who delivers: what the papers say, and what they leave open (2026-12-31)

The designations pass stamps a tract with the names that the federal map draws
over its centre, two at most. Until 2026-12-31 the program read that stamp as the
answer. It held the first two names in the file's order, so downtown San Antonio
was told as two cooperatives', 30 of the 70 towns with a utility of their own lost
it somewhere inside its own area, and AEP Texas and SWEPCO, which the map does not
know, were named nowhere.

**No area on that map is a service area.** It draws every cooperative and company
over whole counties. Of the 66 areas of towns' own utilities, 44 are the Census
Bureau's urban area of 2010 of the same name (a likeness of 0.91 to 1.0 against
`cb_2018_us_ua10_500k` of www2.census.gov) and 22 are the town's limits. CPS
Energy's was drawn over 603 of the 1,515 square miles that it names itself, and
over 74 % of New Braunfels, which has a utility of its own; College Station's
covers 56 % of Bryan, which has one too. Nine territories lay in the wrong place
or belong to nobody who sells to customers: they are off the map now, with the
reason in the layer's meta (`off_the_map`), and so are a county that is not
Lyntegar's and the three pieces over New Braunfels.

**What the program reads instead** is `data/facilities/electric_areas.json`: who
works in each of the 254 counties and in 887 towns, made by
`python3 platform/bulk/build_electric.py --areas` from twenty papers on file in
`sources/electric/`. That run asks no server.

| whose areas | the paper | counties | towns with limits |
|---|---|---:|---:|
| Oncor | tariff, 2.1 and 2.2 (June 1, 2026) | 98 | 411 |
| CenterPoint Energy | tariff, sheet 2.2 | 12 | 88 |
| Texas-New Mexico Power | tariff, chapter 2 | 38 | 74 |
| AEP Texas | tariff, 2.2 and 2.3 | 92, nine of them in part | 203 |
| SWEPCO | tariff manual, sheets III-1 and III-2 | 24 | 65 |
| CPS Energy, Austin Energy, Bryan Texas Utilities | their own words | 8, 2 and 3 | |
| New Braunfels Utilities | a paper of its own: 161 square miles, the town 46 | the town's two | |
| six cooperatives with land beyond the State line | their own words, two of them in filings with the Commission | 2 to 6 each | |
| the other cooperatives, El Paso Electric, Southwestern Public Service, Entergy Texas | the federal map, by county (Entergy's own page counts 27 counties, as the map does) | | |

The Public Utility Commission's directories of municipal utilities and of
cooperatives give 74 towns their own utility and settle all types but one
(Livingston's). A cooperative of Clayton, New Mexico, stands in the State's
directory without its counties; no paper read names them, so it is told nowhere.

**What is said of a place.** `who(rec)` answers with all that may serve it and with
how much the papers settle:

| the place | what is told |
|---|---|
| a county with one utility on file (6 of 254) | that utility, "the only electric utility on file across Howard County" |
| a town with a utility of its own, or that a company's tariff lists | "probably CPS Energy (municipal), for a place in San Antonio", and who else works in the county |
| the built-up area round such a town, in no town on file | "probably CPS Energy (municipal), for a place beside San Antonio", and the others |
| elsewhere | "one of 2 on file here in Burnet County, Pedernales Electric Cooperative or Oncor" |
| a stamped name that no paper here knows, or no county | the stamp's own words |

Wherever more than one may serve, the State's own map of the certified areas is
named and linked: <https://www.puc.texas.gov/storm/map.aspx> (Utilities Code
37.157(b)). It decides, and a person has to open it: the server of its layers
declines programs. The grid and the load zone are read from all that may serve the
place (`ref-power-economics.md`), and utilities on two grids leave the grid open.

## The defect: a null rendered as a value

EIA-861 writes `"not available"` where it has no value. That string was passed
straight through:

    utility: City Of Lampasas (not available)

which is the source's null dressed as a utility type. Measured: **60 of the 141
Texas territories carry `TYPE = "not available"`**, and in Llano and Burnet alone
**4,263 parcels rendered it**. A null is now a null — the read reports the type as
unstated and names the registry that would state it.

Since 2026-12-31 the type comes from the State's directories and the tariffs, so
Lampasas is told as municipal, and only Livingston's stays unstated.

## What the layer actually states

| | 2026-09-21 | without the nine, 2026-12-31 |
|---|---:|---:|
| Territories | 141 | 132 |
| `TYPE` stated | 81 — cooperative 57, municipal 17, investor owned 6, political subdivision 1 | 75 — 55, 14, 6, 0 |
| `TYPE` not stated | 60 | 57 |
| `REGULATED` stated | 34 | 31 |

`REGULATED` was held in the layer and **never rendered at all**. It is now, where
the layer states it; where it does not, the line says so rather than going silent.

## The name lookup, and why it is not a name join

The parcel carries the utility's `NAME`, stamped from a territory feature.
Recovering `REGULATED` means finding that feature again — **a sibling attribute of
the same record**, not two sources matched by name.

It is safe only because **all names are distinct**, which the suite asserts as a
precondition. If a duplicate name ever appears, the lookup refuses rather than
picking one.

## The four things no paper carries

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

## Who may choose a seller

In ERCOT's competitive areas a wires company delivers under a regulated tariff and
a retail provider sells the energy; elsewhere the utility is bundled. That decides
how a project buys power. The Commission's 2025 report to the Legislature settles
it: customers choose in the areas of the investor-owned companies inside ERCOT
(AEP Texas, CenterPoint Energy, Oncor, Texas-New Mexico Power), and with the two
that opened their own, Nueces Electric Cooperative in 2004 and Lubbock Power &
Light in 2024. Nobody chooses outside ERCOT. A place is told as competitive only
where every utility that may serve it is one of these six, and otherwise which of
them is.

## What is not built

**Reading the Commission's own layers.** Its service areas stand on a server whose
`robots.txt` answers a program with 403, so no program here asks it. *Missing
input: the file itself, from the Commission, or a person's look at the map.*

**ERCOT's footprint.** The counties on its grid are published as a picture alone.
The grid is read from the utilities instead, and where theirs differ the record
says so. *Missing input: the list behind the picture.*

## Sources

- The twenty papers in `sources/electric/`, each with its address, the day it was
  read and its checksum; `electric_areas.json` names them again under `papers`.
- HIFLD Electric Retail Service Territories, built on EIA-861, NBAM-hosted public
  mirror, retrieved 2026-09-02. Fields read: `NAME`, `TYPE`, `REGULATED`,
  `HOLDING_CO`, `CUSTOMERS`. Its server declines programs too since 2026-12, so
  the layer stays as it was read.

Territories overlap where Texas dual-certificates ground, and the pass keeps two of
the names it finds, a town's own utility first.
