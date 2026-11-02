# Coverage checklist (internal): what Acre AI has, and where the developer film uses it

Primary tract: Burnet County appraisal account **B0713-0000-00103-000**, 15,452.0 ac on the 2026 roll, 15,461.5 ac mapped.
Read from the running portal in developer presentation mode on 2026-10-27. "Shown" = scene id in `film.py`.
Status words: **implemented** (on a portal screen), **held** (in Acre AI's data but not on a tract screen), **missing**
(evidence Acre AI does not have), **planned** (stated as a plan only).

## Identity, acreage and ownership

| Feature | Status | Where in the portal | Source and vintage | Burnet tract | Missing inputs | In the film |
|---|---|---|---|---|---|---|
| County, account, centroid, jurisdiction | implemented | tract page header; Location and identity | TxGIO StratMap Land Parcels (Burnet AD, 2026 roll); TxDOT city limits and ETJ | unincorporated, outside every ETJ | — | c1_page |
| Roll acreage against the mapped outline | implemented | Location and identity; lot card walk; compare | StratMap LEGAL_AREA 2026; outline measured equal-area | 15,452.0 vs 15,461.5 ac (0.1%) | boundary survey | c1_page, c8_lot, c9_table (Blanco held at 22%) |
| Parcel-map vintages | implemented | site line (growth) | StratMap 2024-02 and 2026 editions | was 11,500.7 ac in 2024-02 | deeds, survey | c1_page callout, c11_next |
| Owner of record | implemented (flag only) | Location and identity | appraisal roll 2026 | "an entity"; names withheld by the product's rule | title commitment | c1_page |
| Outline pieces and gaps | implemented | geometry (lot card, encumbrances) | StratMap polygons, measured | 3 pieces; the two large ones ~40 ft apart | survey | c3_access (drawn) |
| Zoning | implemented | Location and identity | city zoning layers | "not read" (unincorporated: no zoning) | — | on screen only |

## Land and constraints

| Feature | Status | Where | Source and vintage | Burnet tract | Missing | In the film |
|---|---|---|---|---|---|---|
| FEMA floodplain and floodway | implemented | Usable acreage; wastewater card | FEMA NFHL | 292.2 ac in the 1%; no floodway | drainage study | c2_map, c2_geom |
| Mapped wetland | implemented | Usable acreage | USFWS NWI | 61.8 ac | delineation | c2_map |
| Grade over 15% | implemented | Usable acreage; identity (terrain) | USGS 3DEP 10 m | 2,209.2 ac | topographic survey | c2_map |
| Pipeline corridors | implemented | Usable acreage; encumbrances | RRC pipelines in service; 50 ft assumed width | 4 systems, ~17 mi, 87 ac | recorded grants | c2_map, c2_geom (assumption labelled) |
| Screened acreage, connected pieces | implemented | Usable acreage; lot card | the above, each acre once | 12,895.1 ac; 1,279 pieces; largest 7,604.0 | engineering | c2_map, c8_lot |
| Pads (largest rectangles) | implemented | Usable acreage; memo | the screened ground | 6 pads ≥ 2 ac, largest 654.3 ac | — | memo page 7 only (time) |
| Dams | held (nearest dam on the services line) | services line | USACE NID | 4 inside the outline; 3 high hazard, poor, 1951 | owner, inspection, breach study | c2_more (drawn, labelled) |
| LCRA water-quality zone | held, not on the tract page | — | LCRA lookup service, 2026-08-26 | ~1,997 ac, 12.9% | — | c2_more (labelled "held, not yet on the tract page") |
| NAIP aerial; 2012→2022 change | implemented | aerial card | USDA NAIP 2022-07-18, 0.6 m | 76.8 ac changed | site visit | flyover and maps; change not narrated (time) |
| Soils / septic suitability | implemented | wastewater card source line | USDA SSURGO dominant component | Hensley gravelly loam, very limited | site evaluation | c6_ww note |
| Geology, wildfire fuels, severe weather, NRI, radon, levees, historic, air | implemented | wastewater/hazards card, site lines | GAT, LANDFIRE 2024, NOAA SPC, FEMA NRI, EPA | context only | — | not narrated (time) |
| Environmental registries | implemented | hazards card; checklist | TCEQ, Groundwater Protection Committee | none within the radii read | Phase I ESA | c11_check (checklist row) |

## Access and roads

| Feature | Status | Where | Source and vintage | Burnet tract | Missing | In the film |
|---|---|---|---|---|---|---|
| Road frontage | implemented | Power, internet and access; compare | TxDOT roadway inventory; boundary within 20 m | RM 2341, 11,315 ft (both sides) | legal access: easements, dedications, plats | c3_access, c9_rest |
| Highway, nearest town | implemented (labelled straight-line) | access card; compare | TxDOT; Census places | SH 261 7.5 mi; Burnet 10.5 mi | routed drive times | c7_power, compare |
| County road standards; trip generation | rule book held | rules on file | Burnet County Subdivision Regulations, Appendix B (order of 2011-01-11, read 2026-08-07) | 2,293 five-acre lots → ~22,900 trips/day | traffic study | c3_roads |
| Traffic counts | implemented | site line | TxDOT count stations | none within 3 km | — | not narrated |

## County clerk real-property records

| Feature | Status | Where | Source and vintage | Burnet tract | Missing | In the film |
|---|---|---|---|---|---|---|
| Request status per county | implemented | records card; compare; home | clerk request tracker, 2026-10-17 | Burnet: quoted; nothing bought | the records | c1_rec, c9_rest, c10_texas |
| Original surveys crossing the outline | implemented | records desk overview | Texas GLO surveys via RRC | 41 surveys | — | c1_rec |
| Index matches (EXACT / ABSTRACT / NAME ONLY) | implemented | records desk Documents | county clerk index | none (no Burnet index) | Burnet index | c4_docs, c4_liens (Martin) |
| Recorded scan, machine reading, summary kept apart | implemented | instrument reader | Martin clerk's vendor delivery (Oct 2026) | — | — | c4_dedication, c4_liens (Martin) |
| Delivered-archive view (machine transcription, candidate links) | implemented | archive document view | Martin delivered archive | — | person's review | c4_rowdeed (Martin) |
| Copy request | implemented | Documents bar | clerk copy fee | — | — | visible, not demonstrated |
| Runsheet / chain-of-title check | implemented in normal mode; withheld in presentation | records desk Runsheet | instruments analysis | — | presentation scrub of the lease analysis | omitted (delivery note) |
| Archive tract history | implemented | Documents → history | machine-read archive | — | — | omitted: Martin's read instruments are mostly oil-and-gas assignments and financing |
| Archive stages (delivered → checked) | implemented | archive status | Martin archive summaries | — | — | c10_martin |
| Plan for 254 counties and beyond | planned | home records section | Acre AI's plan statement | — | — | c10_plan (labelled plan) |

## Water

| Feature | Status | Where | Source and vintage | Burnet tract | Missing | In the film |
|---|---|---|---|---|---|---|
| Water and sewer CCN | implemented | water and wastewater cards; compare | PUC CCN layers | none at the tract | will-serve | c5_desk, c6_ww |
| Drillers' reports within 2 mi | implemented | records desk Water tab | TWDB WellReports map service; SDR full download | 533 reports, 9 inside; 505 with test details | 28 newest not in the download | c5_desk, c5_map |
| Report as filed | external source opened | TWDB report viewer | TWDB, report 650304 (2023) | stock well inside | — | c5_report |
| Yield by test; pump-test duration and drawdown | implemented (desk) + film summary of the SDR download | Water tab | SDR full download | 244 jetted, 176 estimated, 44 pump (39 written as one number: the desk's "pumping tests"; 0.5–3 h, 3 with no time; 35 zero drawdown) | aquifer test | c5_yields |
| Depth and level by period | film summary of desk rows | Water tab | SDR | 200 → 300 ft; 50 → 210 ft | — | c5_period |
| Aquifers and formations | implemented | water card | TWDB aquifers; SDR strata | outside major aquifers; Ellenburger-San Saba, Hickory | — | c5_aquifer |
| Groundwater district rules | implemented (fact) + rule book | water card | CTGCD Rules as revised 2026-08-25 | exemptions, permit by rule, spacing, caps | district answers | c5_rules |
| Observation-well levels | held (GWDB download); tract-page line measured from the centre point | site line | TWDB GWDB, 2026-10-27 | 2 wells inside the outline | — | c5_levels (drawn) |
| County aquifer trend; MAG | implemented | site lines | TWDB levels; 2021 joint planning (GMA 8) | 18 falling, 0.61 ft/yr; MAG 10,835 / 3,415 af/yr | — | c5_levels |
| DFCs, storage, use, pumpage, plan needs | implemented | site lines | TWDB | county context | — | not narrated (county scale) |
| Water quality within 5 mi | held (GWDB chemistry); nearest well on the site line | site line | TWDB GWDB | TDS ~400, hardness ~370; Hickory radium 221 pCi/L (2016) | a test of the tract's own wells | c5_quality |
| Groundwater certification for platting | rule book held | rules on file | Burnet regs Appendix G (30 TAC 230) | 24-h aquifer test, PE/PG certification | the test | c5_plat |
| Creeks, water rights, drought | implemented | site lines | USGS NHD; TCEQ water rights 2026-09-14; USDM 2000–2026 | 3 named creeks; C2608 (780 af storage) | — | c5_surface |
| Gauge, springs, reservoir, BRACS, PWS sources, source-water protection | implemented | site lines | USGS, TWDB, TCEQ | context; no record nearby for several | — | not narrated |
| Utility demand, peak, loss; connection or impact fees | missing (no provider) | — | — | no provider | provider data | stated as missing |

## Wastewater, power, services, scenarios, comparison, handoff

| Feature | Status | Where | Source and vintage | Burnet tract | Missing | In the film |
|---|---|---|---|---|---|---|
| Outfalls within 5 mi | implemented | site line | TCEQ outfalls viewer, 2026-09-16 | none | capacity | c6_ww |
| Lot size by water and septic path; LCRA septic zone; permits before the plat | rule book held + lot card | rules on file; lot card | Burnet regs Art. 3 §C.2.b–c, §D; §7 | 1 ac wells/septic; 0.5 ac public water | site evaluation | c6_ww |
| Electric territory; transmission; substation | implemented | access card | HIFLD | Pedernales Electric Coop (only territory); 138 kV 4.8 mi | service response | c7_power |
| Broadband | missing on this server | access card | FCC BDC layer not loaded | not read | the layer | stated |
| Schools, services, growth | implemented | services card | TEA 2024-25; USGS structures; Census PEP | Burnet CISD C (72); +12.6% | — | c7_power |
| Lot card (walk, rule paths, products, conditions) | implemented | Lot scenarios card | county rules; screened acreage | 5,317 / 2,293 / 1,188 lots; public-water path not computed | water, access, plat | c8_lot |
| Plat fees | rule book held | rules on file | Burnet Appendix C (2011) | $23,430 + $11,565 at 2,293 lots | current schedule | c8_costs |
| Construction cost estimates | missing | — | no verified unit costs | — | engineer's estimate | stated |
| Assessed land value | implemented | compare; values | appraisal roll 2026 | $5,999/ac | — | c9_rest |
| Asking prices, comparable sales | withheld in presentation | — | — | — | — | not shown by design |
| Compare view | implemented | compare | each tract's own page | 5 tracts | — | c9_table, c9_rest |
| Evidence checklist | implemented | tract page | the above | 13 items | — | c11_check |
| Fact memo export | implemented | Fact memo button | the above | 31 pages, HTML/PDF/MD | — | c11_memo |
| Search, projects, notes, exports | implemented | search; projects; header buttons | index snapshot | — | — | not narrated (buttons visible) |
