# Oilfield water: enrichment from data already held

*Acre AI water stack · drafted 2026-10-28 from `acre-ai-water-data.md` (pack build `3196ce98`) · companion: `oilfield-water-new-sources.md`*

What the existing stores can already say for oilfield use (frac-water supply, oilfield demand, disposal context, district rules) with **no new download**. Every item keeps the platform's rules: measured, estimated and confirm-only stay in separate fields; permitted is not pumped; no holder or operator is carried; Acre never promises water.

## Why this matters

Most of the thinnest counties in the 111-dataset matrix are Permian oil counties: Glasscock (41), Crane (45), Upton (46), Sterling and Winkler (49), Cochran, Reagan and Yoakum (51). `water-county-coverage.md` reads them as places with no gauged stream, reservoir or discharger, which is true for surface water. For oilfield water they are thin because the stack has no oilfield columns. The items below cover part of that from data on disk; `oilfield-water-new-sources.md` covers the rest.

## Summary

| # | Enrichment | From (held) | New output | Effort |
|---|---|---|---|---|
| 1 | Oilfield supply wells | SDR `data/wells/wells.json`, `data/water/sdr_tech` shards, district registers | `oilfield_supply_wells` line | low |
| 2 | Frac-grade brackish band | `bracs_geology.json`, `bracs.json`, BGPZ layer | clause on `aquifer geology` / `brackish_evidence` | low |
| 3 | Oilfield demand context | `gw_pumpage.json`, `water_use_sources.json`, `swp_2027.json`, `mag_2021.csv` | `oilfield_demand` line | low |
| 4 | District rules: oilfield provisions | `district_rule_docs.json`, `district_rule_passages.json`, `district_rules.yaml` | `oilfield:` block per district | medium (hand encoding) |
| 5 | Export charges | `district_fees.json` (`charged_on`) | clause on the oilfield lines | low |
| 6 | Oilfield contamination cases | `gw_contamination.json` (reporting agency) | clause on `gw_contamination` | low |
| 7 | Oil and gas discharge permits | `npdes_permits.json`, `outfalls.json`, `dmr_flows.json` | flag | low to medium |
| 8 | Bookkeeping | `gaps.yaml`, freshness, `ref-site-fields.md` | declarations | low |

---

## 1. Oilfield supply wells (SDR "Rig Supply" and "Fracking Supply")

**Held.** Across the 185 cached counties (537,448 driller's reports), 39,591 are filed as `Rig Supply` (median 320 ft) and 7,180 as `Fracking Supply` (median 400 ft). Both sit inside `TwdbWellConnector.SUPPLY_USES`, pooled with domestic, irrigation, stock and the rest, so no line says "oilfield supply" today. The `sdr_tech` shards add depth to water while drilling, yield tests, water-bearing strata and casing per located well; `wells.json` carries plugging status.

**Add** a render-time reader (`platform/etl/oilfieldsupply.py`) and an `oilfield_supply_wells` site line:

- count within 1, 2 and 5 mi, Rig Supply and Fracking Supply split, plus the county total;
- filing years (first, last, count by year), which shows where oilfield water is being sourced now versus ten years ago;
- median borehole depth and median depth to water while drilling;
- yield tests as the driller recorded them, with the test type (most are not pumping tests, per `ref-well-depth.md`);
- how many carry a plugging report.

**Don't** edit `SUPPLY_USES`. Changing it changes stamped values in every cached county (the Livestock fix needed a full re-stamp). Read at render time; stamp a `parcel.area_oilfield_supply_well_count` only if a score needs it.

**Also held.** Middle Pecos GCD's register carries `Rig Supply` and `Fracking Supply` among its 547 confidential rows, which are counted and not carried. Add those counts by use to the register roll-up; the rows stay uncarried.

**What the line is not:** a well producing today, a sale, a contract, or water available to the parcel. A driller's report says someone drilled for that use on that date.

**Gap semantics:** MEASURE (the count is a finding).

---

## 2. Frac-grade brackish band (BRACS)

**Held.**

- `bracs_geology.json` (TWDB GIS release 2026-07-29): 86,582 Texas wells; 49,101 log-interpreted TDS values on 3,436 wells; 4,153 lab analyses on 2,678 wells; 106,707 stratigraphic picks; 48,702 rows are oil or gas holes.
- `bracs.json` (Access release 2025-01-27): salinity zones by depth on 3,037 wells.
- BGPZ layer: 2019 and 2026 releases, read by `build_bgpz.py`.

**Add** a clause that answers the oilfield question directly: the nearest interval in TWDB's **slightly saline (1,000–2,999 mg/L)** and **moderately saline (3,000–9,999 mg/L)** classes, already stored as TWDB's own class table:

- depth to the top of that interval, the formation where picked (Rustler, Capitan Reef, Dockum/Santa Rosa, Pecos Valley and so on), and the distance;
- the evidence kind exactly as the store keeps it: measured, interpreted (with method), or picked;
- the depth-ladder rungs in that band from `bracs.json`;
- BGPZ status on the same line (already rendered elsewhere).

**Why.** Operators buy brackish water for fracs. Today that band only reads as worse-than-fresh.

**Not** a yield, a supply, or the parcel's water. Keep the caveat the store already prints.

**Gap semantics:** NOT_APPLICABLE outside the BRACS-studied aquifers.

---

## 3. Oilfield demand context

**Held.**

- `gw_pumpage.json`: county × aquifer × year (1980–2024) with a `mining` column (TWDB estimates).
- `water_use_sources.json`: each category's split into groundwater, surface water and reuse (2000–2024).
- `swp_2027.json`: mining water user groups with demand, supply and need by decade (2030–2080).
- `data/mag/mag_2021.csv`: county-aquifer modeled available groundwater.

**Add** an `oilfield_demand` line, first for counties in RRC Districts 7C, 8 and 8A (the Permian), then for any county where the pumpage store shows mining pumpage:

- mining pumpage trend (peak year, latest year) and the aquifer it is drawn from;
- mining's source split;
- the 2027 plan's mining demand and need;
- the MAG beside it, as a planning quantity.

**Caveats to print:** TWDB's mining category is an estimate and covers more than oil and gas (sand, gravel, frac sand and other mining). The plan's mining demand is a projection. The MAG is not an allocation.

**Gap semantics:** COMPLETE where TWDB reports a mining figure; NOT_APPLICABLE elsewhere.

---

## 4. District rules: oilfield provisions

**Held.** The rules of 71 authorities have been read (`district_rule_docs.json`, `district_rule_passages.json`). Values are hand-encoded in `district_rules.yaml` (VERIFIED / PARTIAL / NO_CAP), with raw text under `data/water/raw/district_rules/`.

**Statutory baseline.** Water Code §36.117(b)(2) requires a district to exempt a well used solely to supply water for a rig actively drilling or exploring for an RRC-permitted oil or gas well, on the same lease or field. Whether a frac-supply well fits that exemption has been treated as unsettled, and a 2013 Senate bill analysis noted that many districts already required permits for frac-supply wells. So the district's own rule is the answer, and it varies. Starr County GCD's Rule 3.2(E)(4) is the template: rig supply is exempt, but groundwater used for fracturing or production goes back under permitting.

**Add** new questions to `fetch_district_rules.py` (passages with page and heading, as now) and an `oilfield:` block per district in `district_rules.yaml`, encoded by hand with the rule number:

| field | values |
|---|---|
| `rig_supply_exempt` | YES / NO / SILENT, with rule number |
| `frac_supply_requires_permit` | YES / NO / SILENT |
| `production_water_requires_permit` | YES / NO / SILENT |
| `oilfield_well_registration` | REQUIRED / NOT_REQUIRED / SILENT |
| `meter_or_report` | REQUIRED / NOT_REQUIRED / SILENT |
| `export_permit_required` | YES / NO / SILENT |
| `term_or_temporary_permit` | the permit class the rules provide for short-term oilfield use, if any |

SILENT is not NO, the same convention as "a blank topic is unread, not absent".

**Priority districts** (oil and gas country; confirm each against `district_rules.yaml` and the contact-list queue before encoding):

- **Permian:** Middle Pecos (November 2025 rules), Reeves County (rules amended August 2026), Culberson County (2026 rules), Jeff Davis County, Crockett County, Glasscock, Sandy Land, South Plains.
- **Eagle Ford:** Wintergarden, Evergreen, McMullen, Bee, Gonzales County.
- **Done:** Starr.

Counties with no groundwater district have no district permit at all; the `gcd` overlay already says which.

---

## 5. Export charges on the oilfield lines

**Held.** `district_fees.json` classifies each finding by `charged_on`. Of 7 rates adopted in rules, three are charged on water transported out of the district, including Bee and McMullen at $0.025 per 1,000 gal with a quarterly transport report. 13 counties are reached by a district charging on export.

**Add** the export branch to the oilfield lines. Frac water usually leaves the tract and often the district, so the export charge matters more than a production rate. Keep surcharges and penalties excluded, as the store already does.

---

## 6. Oilfield contamination cases

**Held.** `gw_contamination.json` holds the Texas Groundwater Protection Committee's active (2,869) and inactive (1,850) cases. Each carries the reporting agency (TCEQ, RRC, TAGD and others) and a description; the operator is not carried.

**Add** a separate clause for RRC-reported cases: the nearest one, and the count within 1 and 2 mi. Optionally tag descriptions that name produced water, saltwater or brine. Those tags are counted, never turned into a finding.

---

## 7. Oil and gas discharge permits in the held NPDES and outfall stores

**Held.** `npdes_permits.json` (ICIS-NPDES design flows), `outfalls.json`, `dmr_flows.json`.

**Add** a flag for permits in the oil and gas SIC codes EPA named for review of produced-water discharges: 1311, 1381, 1382 and 1389. First check that the extract carries SIC codes; if it doesn't, ECHO's facility SIC table does.

Once permits issue, this feeds the produced-water permit watch list in `oilfield-water-new-sources.md` §10.

---

## 8. Bookkeeping

- **Thin counties.** Once oilfield stores exist, rewrite the "Reading the gaps" paragraph in `water-county-coverage.md`: the thin Permian counties are thin on surface water, not on oilfield water.
- **Required for every new derived line:**
  - a reader (no unread stores);
  - a `gaps.yaml` declaration of what absent counties mean (the builder refuses to write without one);
  - a cadence in `water_freshness.py`;
  - an entry in `ref-site-fields.md`.
- **Scoring.** Nothing here feeds the Readiness Water score. That score is about supplying development. The oilfield lens proposed at the end of `oilfield-water-new-sources.md` is where these lines combine.

---

## Sources

- `acre-ai-water-data.md`, this project's compiled water pack (build `3196ce98`).
- [Tex. Water Code §36.117 (FindLaw)](https://codes.findlaw.com/tx/water-code/water-sect-36-117/)
- [Natural Resources Journal: frac supply wells and §36.117(b)(2)](https://digitalrepository.unm.edu/nrj/vol55/iss2/3)
- [SB 873 (83R) bill analysis](https://www.lrl.texas.gov/scanned/srcBillAnalyses/83-0/SB873INT.PDF)
- [TCEQ produced-water permitting presentation (EPA review SIC list)](https://cdn.fs.pathlms.com/Qeic1NXeQu2aGk1sEEJe?dl=true)
- [RRC notice to operators, May 15, 2025 (Permian = Districts 7C, 8, 8A)](https://rrc.texas.gov/media/a5rlopdp/051525-nto-permian-swd-guidelines.pdf)
