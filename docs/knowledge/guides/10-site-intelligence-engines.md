# Site intelligence: the engines behind one parcel's page and memo

When a customer opens a parcel, the portal runs a stack of engines over the stamped fields and the stores, each one
labelled with what it measures, what it estimates and what only a professional can confirm. Each has its own method
page in the repository (copied into `extended/` as `ref-<name>.md`). Code: `platform/portal/*.py` and
`platform/etl/*.py` (descriptions in `extended/code-portal.md` and `code-etl.md`).

## Measuring the tract itself

| Engine | File | What it answers |
|---|---|---|
| **Geometry** | `platform/portal/geometry.py` (`ref-geometry.md`) | The tract on its own outline (cached by `outline.py` from TxGIO; the county file's own stands in where TxGIO does not answer or draws another tract): floodway, 1% floodplain, 0.2% zone (FEMA NFHL), mapped wetlands (NWI), ground over 8% and 15% (3DEP 10 m, Horn), transmission easements by voltage (345 kV 150 ft, 230 kV 125 ft, 138/115 kV 100 ft, 69 kV 80 ft, distribution 60 ft), pipeline corridors (50 ft), building footprints, road frontage. Headline: **net developable acres**. |
| **Usable acreage** | `geometry.py` `CONSTRAINT_CLASS` / `PROFILES` (`ref-usable-acreage.md`) | Four classes instead of one subtraction: only some constraints forbid building (the floodway); a 1% floodplain is buildable with fill and a LOMR, an NWI polygon is an inventory not a jurisdictional determination, steep ground is gradeable; FEMA's Base Level Engineering estimate, read only where FEMA has no digital map, is listed and never subtracted. |
| **Pads** | `platform/portal/pads.py` (`ref-pads.md`) | The largest rectangles a building can stand on: 10 m setback, 5 m grid, 36 headings, 15 m separation between pads — "largest pad 89 acres, 2,133 × 1,821 ft; second 22". |
| **Concept** | `platform/portal/concept.py` (`ref-concept.md`) | A data center (9,000 sq ft per MW), distribution building, manufacturing plant or solar array (6.5 acres per MWac) laid out on the pads with yards, parking, an on-site substation by the transmission corridor, detention, buffer and drive — **always labelled conceptual**. |
| **Encumbrances** | `platform/portal/encumbrances.py` (`ref-encumbrances.md`) | Transmission and pipeline easements, floodway/floodplain, wetlands, a drainage corridor along each mapped stream, the building line off the road, drawn at stated typical widths; the data room's title commitment (Schedule B) matched against them — a corridor the commitment does not mention, an easement of record no layer locates. |
| **Change detection** | `platform/portal/changes.py` (`ref-changes.md`) | Two NAIP years (USDA orthophotos via the Planetary Computer, about 2010 on) co-registered, normalised and differenced: what was cleared, built or paved, dug or drained, or grew back — with the shift, fits, threshold, sensitivity and season stated beside the count. |
| **Aerial** | `platform/portal/aerial.py` | One NAIP image per site. |
| **Assembly** | `platform/etl/assembly.py` (`ref-assembly.md`) | "Build me a contiguous 400–700 acre site within 5 miles of the Navo substation": ranked assemblages of adjoining tracts (parcels of 5+ acres in the radius), each with its union outline, the parcels it takes and the issues a buyer would raise. |

## Money

| Engine | File | What it answers |
|---|---|---|
| **Development cost estimator + residual land value** | `platform/etl/costs.py` (`ref-costs.md`) | A preliminary site budget, every line a low/high from `data/costs/assumptions.yaml` (2026 Texas planning allowances, versioned): land (the price card's estimate, else assessed × 1.3–2.5), closing 2–4%, the open-space rollback (Tax Code 23.55), clearing by tree share, grading by mean grade, roads, utilities, detention, soft costs … and the **residual**: the most the land can cost for the program. Memo section 14. |
| **Underwriting** | `platform/etl/underwrite.py` (`ref-underwriting.md`) | A land play (exit at a share of the residual land value) or a build-and-hold (18-month build, 55% loan at 8.5% interest-only, 6-month lease-up, 3-year hold; data center $140–190/kW-month NNN at 6.0–7.5% cap, industrial $7.50–10.50/sf NNN at 5.5–7.0%) as monthly cash flows with IRR, equity multiple, NPV and a three-case sensitivity table. |
| **Values ledger + price card** | `platform/etl/values.py`, `pricecard.py`, `market.py`, `market_import.py` (`ref-values.md`) | Four kinds of value **never averaged**: *assessed* (a valuation, not a sale), *asking* (licensed feed or hand entry), *transaction* (verified only on a licence or a recorded instrument), *modeled* (Acre's arithmetic, labelled). Is the parcel undervalued, and how sure can we be? |
| **Incentives** | `platform/etl/incentives.py` + `data/incentives/programs.yaml` (`ref-incentives.md`) | Chapter 312 abatements, JETI, the data-center sales-tax exemption, Enterprise Zone, Texas Enterprise Fund, training and rural infrastructure grants, Chapter 380/381, EDCs, freeport, Opportunity Zones — each with its statute, who decides, what it needs, a confidence (*encoded / typical / discretionary / expired*) and the net effective development cost after them. |
| **Power economics** | `platform/etl/power_econ.py` (`ref-power-economics.md`) | The ERCOT load zone a meter settles in and its real-time prices year by year, congestion, the generation mix and nearby plants, the county's queue, and the annual cost of the program's load: each year's market, a 4CP-managed load, a renewable PPA. |
| **Taxes** | `landtax.py` | The known taxing units' total rate (county, school district, city) from the Comptroller's report; MUDs, ESDs, hospital and water districts are not counted and the answer says so. |

## Time and process

| Engine | File | What it answers |
|---|---|---|
| **Entitlement and permitting timeline** | `platform/etl/timeline.py` (`ref-timeline.md`) | Every step the program goes through — title/survey/Phase I/geotech, rezoning or SUP (LGC 211), plat (LGC 212 / 232, ETJ agreements), water will-serve or district permit or test well or a surface contract, sewer will-serve or TPDES or OSSF, the large-load study (75 MW+: ERCOT's next batch, counted from the day, or the utility's own outside ERCOT), a county's own rules on data centers, substation, line extension (PURA 37.056) — with best / expected / difficult months, scheduled on a dependency graph, and the critical path in one line ("energised in about 57 months expected; best 35, difficult 89; the long pole is ERCOT large-load interconnection"). |
| **Scenario engine** | `POST /api/search` overrides, `POST /api/search/scenarios` (`ref-scenarios.md`) | Change the load, water, acres, miles to transmission, floodplain or slope ceiling on a search or a site and see the funnel, scores, budget and residual move against the base. |

## Utilities, environment and context (render-time)

- **Electricity** (`platform/etl/elecprovider.py`, `ref-electricity-feasibility.md`): who may serve the tract, by the
  companies' tariffs, the utilities' own words and the State's directories (settled only where a county has one utility
  on file, "probably" the town's own in or beside a town, else all of the county, with the State's own map linked), and
  the four things no paper carries (hosting capacity, spare bay, queue position, the utility's own answer).
- **Wastewater capacity** (`wwcapacity.py`): five capacity concepts in separate fields (see `09-water.md`).
- **CCN provider** (`ccnprovider.py`, `ref-ccn-provider.md`): who is certificated, who regulates them, what is unresolved.
- **Environmental screen** (`envscreen.py`, `ref-environmental-screen.md`): what was searched, how far, what was found,
  what each registry is not — written after finding the old line silently dropped 77.7% of petroleum-tank findings
  beyond 500 m.
- **At the property line** (`propertyline.py`, `ref-environmental-screen.md`): what the public registers place on the
  tract and beside it, measured from the tract's own line at the distances a buyer's environmental review searches (40
  CFR 312.26), with cemeteries, public supply wells, springs, dams, outfalls, quarries, towers and, in a row of its own,
  oil and gas wells. A tract of 40 acres and more is measured from its outline on the first look, since the index holds
  it (guide 06). The other rows measure from the centroid: of 2,020 tracts of 500 acres and more, 89 have a leaking-tank
  release within half a mile of their line, and 30 of those were told of none within 2 km.
- **Measured from the tract's own line, as plain data** (`tractfacts.py`, 2026-12-30): how much of the tract each mapped
  area holds (a town, a water certificate, a district, an aquifer's zone) and how far the next one is; the nearest
  roads, towns, schools and projects; the drillers' reports within half a mile, one and two; the neighbours' parcels by
  size. The property report (guide 11) is written from it. A drawing whose rings cross is mended before it is cut, and
  a share under a tenth of a percent is a touch, not a part. The passes' stamps, which the scores read, are taken at
  the centre as before: of 2,020 tracts of 500 acres and more, 141 have land inside a water certificate that their
  centre does not name.
- **Oil and gas** (`oilgas.py`, `ref-oil-and-gas.md`): twelve RRC well and cleanup fields that had been measured and
  never shown, now on the `oil_gas` site line.
- **Zoning authority** (`zoningauthority.py`, `ref-zoning-authority.md`): what a zoning read can and cannot tell you and
  how old the city's layer is (38 of 46 city layers publish their last edit date).
- **Hazards, levees, heritage, program geographies, market, rainfall, drought, subsidence** — one reader each in
  `platform/etl/` (see `08-public-data-layers.md` and `09-water.md`).
- **Site memo from the command line**: `platform/etl/site_memo.py --county Llano --apn 12345` writes every fact the
  platform holds on one parcel as a memo; `priority_memos.py` does it for the top leads of the counties that matter.

## The rules these engines share

- Every figure is **fact**, **estimate** or **confirm**, and says which.
- Typical widths, planning allowances and rules of thumb are stated as such, with their basis beside them in code.
- A conceptual layout is never a site plan; a corridor at a typical width is never the recorded easement; an assessed
  value is never a price; a registry hit is never a Phase I.
- Nothing promises power or water; the engines say who must answer and what to ask.
