# Leads and screens: finding the land worth a call

The scoring engine says how good a parcel is; the screens find which parcels to look at first. The insight that shaped
them (2026-08-26, from the operator): sophisticated land buyers already know the rules — the rules engine is the
**filter** that makes a cheap-land screen trustworthy, and what buyers pay for is **deal flow**. Sources:
`platform/docs/value-leads.md`, `docs/statewide-develop-lots-screen-2026-10-08.md`, `platform/docs/energy-product.md`,
`product-evidence.md`, `priority-counties.md`, `submarket-williamson-data-center.md`, `calibration-protocol.md`,
`ROADMAP.md`, and the module docstrings.

## The value screen: parcels assessed far below their neighbourhood

`platform/bulk/value_screen.py` → `vet_leads.py` → (`terrain_bulk`, `access_bulk`, `refine_cad`) → `platform/etl/export_leads.py`
→ `platform/app/leads_<county>.geojson` (gitignored). Runs on local data in minutes.

- **A lead** is a parcel assessed **45–95% below its own neighbourhood**: place = a 3×3 grid of 0.02° cells (~2 miles)
  with at least 8 comps; kind = the same of 6 size bands (2 ac → 640+ ac), because $/acre falls with acreage; area
  quality = only the county's top 30% neighbourhoods by median $/acre ("cheap land in a cheap area is not a lead").
- **Confession filters**: legal descriptions that confess defects (`UNDERWATER`, `RESERVE`, `EASEMENT`, `BELOW THE
  1020`), token assessments (< $250/ac on 2+ ac), suspected ag-exemption artifacts and > 95% "discounts" are excluded
  first, with counts in the manifest (33k+ excluded across the first footprint).
- **Value basis per county** is stated: `assessed_land` (most), `market_total_vacant_only`, or
  `market_total_improvement_blind` (Travis, Williamson — the discount partly reflects neighbours' houses).
- **The play** against the county's rules: *subdivide* (lot count on buildable acres, respecting the Edwards zone),
  *conforming_lot*, *sub_minimum_lot* (value depends on grandfathering), *unknown* (floor not verified).
- **The vet** (`vet_leads.py`) runs the engine's real gates on local inputs and is **three-valued**: CLEAR (every gate
  that *could* run passed; the unchecked ones are listed), BLOCKED (a decisive gate failed on real data, with the
  assumption behind it), UNKNOWN (inputs absent — "a gate fed a default is not a gate that ran").
- **Clusters** (`lead_clusters.py`): 3+ leads in one subdivision are one negotiation; one owner holding ≥2 lots and half
  the cluster is flagged by *count only*; a 20+ cluster with no concentrated owner usually means the area is assessed
  low, and the popup says so. Motivation signals: tenure and the out-of-state flag.
- **The popup** tells what the site page tells of the same tract, row for row. Until 2026-12-30 the export handed the
  rows no position, and 65 of its 141 (levees, dams, springs, flood maps, wells, watersheds) never appeared. A lead
  takes 0.15 to 0.3 seconds since then, and 300 leads 0.3 to 0.8 MB on disk. The two rows at the property line are
  measured on the tract's outline where the county file holds it (40 acres and more, guide 06): the vet hands it over
  beside the lead's fields, and the map's file holds none of it. A smaller lead's are measured from a circle of its
  acres, and say so.
- **The maps of industrial, energy and solar leads** draw a tract with that outline, every piece and hole of it, and one
  without as a point.
- **Assessed is not asking.** Every output says "lead, not price". First run: ~6,400 leads across 13 counties.

Buyer-facing outputs: `digest_leads.py` (the morning call sheet — top gate-clear leads per county, `cad_local/digest.{csv,md}`),
`lead_delta.py` (what changed since the last snapshot; the first run makes no claims; "gone" means gone from the list),
`explain_parcel.py --county Llano --apn …` (why a parcel is a lead, or exactly which filter stopped it and by how much),
`refine_cad.py` (checks improvement-blind leads against the county's own CAD, politely, after the vet).

`platform/bulk/refresh_leads.sh` runs the chain; `refresh_exports.py` refreshes the value and industrial exports county
by county, resumably, atomically, memory- and disk-guarded.

## The other lead products

| Product | Engine → export | Count (README, Sept 2026) |
|---|---|---|
| Value leads | `value_screen` → `export_leads.py` | 82,249 |
| Industrial sites (10+ acres, the top 300 per county on the low end of the band) | `industrialscore.py` → `export_industrial_leads.py` | 75,891 |
| Energy (minerals: resource, proven, availability, water, liability) | `energyscore.py` → `export_energy_leads.py` | 43,600 |
| Solar lease | `solarscore.py` → `export_solar_leads.py` | 32,700 |
| **Total** | 724 lead datasets statewide | **234,440 leads** |

The energy product's twist: water is a **constraint** for subdivision and an **asset** for energy (frac supply, produced
water disposal), and a tract split across many heirs is a find for a mineral buyer and close to fatal for a 1,000-acre
solar array (`cotenancy_bulk.py` writes one field the two engines read in opposite directions).

**Product evidence** (`platform/etl/product_evidence.py`, 2026-09-05): the industrial ranking's six weights perturbed
±20% across 252 counties and 75,591 sites — median worst Spearman 0.966, median 93% of sites never change class (Leon
County the most fragile at 0.863); the value-lead discounts tested for spatial dependence. `industrial_sensitivity.py`
asks whether the ranking is "a result or an opinion with a legend".

## The statewide develop-and-sell-lots screen (2026-10-08, model dsl-2)

Every Texas county screened for tracts a lot developer would look at first (500+ acres): 92,026 tracts reached 500 acres
by some measure in that month's list (rebuilt on 2026-12-28, when 5,695 of its rows proved to be no tract of their own:
`platform/docs/large-tracts.md`); 80,276 outside Burnet were pre-scored on local inputs
(`data/statewide/prescore.csv.gz`); 1,214 shortlisted tracts were measured and scored with the full `strategyscore`
payload (`scores_shortlist.jsonl.gz`); example candidates were measured on their own boundaries (`outline_measure/`).
Result: **56 tracts statewide at a score of 65+** (35 around Dallas–Fort Worth, 9 near Houston, 7 near San Antonio, 3 near
Austin) and **22 in the 16-county Hill Country region at 60+**; highest 68.8 statewide, 66.7 in the Hill Country. The
financial sub-score is **25 on every tract** (imputed for insufficient evidence, or a placeholder where no pro forma could
run) — a screening result, never a finding of profitability, capacity, access or approval. Burnet's part of that run was
purged with the Regrid data the next day. Of the 57 measured tracts at 65 or more (one of them stopped by a gate), 47
stand in the list of 2026-12-28 with the same acres; three in Parker are one tract on ten accounts, four in Johnson are
parts of larger tracts whose acres the district records on each part, and three in Denton and Collin have been divided.

## Other screens and studies

- `criteria.py` — the plain-language statewide funnel (see `04-engine-and-scoring.md`), the portal's AI Search.
- `platform/bulk/statewide_screen.py`, `large_tracts.py` — every Texas tract of 500+ acres ranked for develop-and-sell-lots.
- `platform/bulk/priority_counties.py` (`ref-priority-counties.md`) — verify the highest-development counties first.
- `platform/docs/submarket-williamson-data-center.md` — a submarket study from the index (Williamson County for a 100 MW
  data center: supply by band, tenure, activity, power, water, the district's market values, the top site's condition screen).
  The repo's `submarket-study` skill produces these.
- `kingsland_scan.py` — the first live-market deep scan (Lake LBJ waterfront, Llano County, recreational_hold, top 25).
- `oil_counties.py`, `play_bulk.py`, `isopach_bulk.py` — the energy footprint.

## Calibration: proving the screens and scores

- `platform/etl/calibration_packet.py` builds a **blind** packet — real parcels, facts only, no engine score — for a
  broker; `calibration_score.py` scores the broker's answers against the engine's key (Spearman, permutation test,
  bootstrap, class agreement — `ref-calibration-protocol.md`). Not yet done: **no broker verdicts are recorded**.
- The roadmap's calibration-against-outcomes step: deed-transfer prices on parcels the screen flagged vs didn't, once
  clerk records are in hand (see `13-land-records-and-deeds.md`).

## Rules for every lead

- Distress signals (probate, heirship, delinquency) never enter a ranked list — they route to a SENSITIVE conduct queue.
- Owner names never enter any export; lead files are gitignored and never redistributed.
- A record makes its claim; an absent record makes none (no vet file is not CLEAR; no refinement is not vacancy).
