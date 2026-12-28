# Acre AI demonstration: evidence and coverage note (2026-10-12)

This note records what the film's figures rest on: the reconciled counts, the sources
and their dates, why each parcel was chosen, what is a sample, and what is still
unresolved. Every figure was read back from the running portal on 2026-10-12. The
index snapshot is `cad_local/index`, built 2026-10-08 05:07, model dsl-2 (2026-10-08).

## 1. What "92,026 parcels · 252 counties" means

The portal header and Data / Exports show 92,026 parcels in 252 counties. The land
records desk shows 254 counties, because original surveys and wells are mapped for all
254. These are different datasets.

| Count | Value | What it is |
|---|---|---|
| Parcel records in the search index | **92,026** | `cad_local/index/*.parquet`: 252 county files (`.meta.json` row counts sum to 92,026; the list of October 2026, before it was built anew) |
| What each county holds | 500+ acre tracts | Every tract that reaches 500 acres by any measure: one record per tract, with 13,757 duplicate accounts on an identical boundary folded in (`data/inventory/statewide_large_tracts.csv.gz` as it stood in October 2026, TxGIO StratMap Land Parcels 2026) |
| Counties missing | 2 | **Donley County** is not in TxGIO's Land Parcels collection (`platform/bulk/deficit_repair.py`), so the index has no Donley rows. **Burnet County**'s enriched roll was built from a licensed Regrid export and was destroyed on 2026-10-12 under that licence (`docs/data-licensing.md`); Burnet's 500+ acre tracts from the state collection have not been loaded in its place |
| Fully measured on the slow layers | 1,214 | The statewide shortlist. Flood by area, 3DEP slope, SSURGO, TWDB wells and TxDOT roads. A tract left off it could not reach the cut even in its best case |
| Scored with dsl-2 in the index | 92,026 | Every row carries `score.dsl*`; no county reported a scoring error |
| Highest dsl-2 score in the index | 68.8 | Dallas 65003826510010000 (551 acres). No tract in the index scores 70 or more |
| Original surveys mapped (land records) | 311,195 | RRC public map service, Surveys layer, all 254 counties |
| Wells located (land records) | 1,397,367 | RRC public map service, statewide |
| County clerk indexes loaded | **0 of 254** | No recorded instruments are held. The instruments in the film are the labelled sample |

**What changed from the 11:30 film of 2026-10-08.** That film opened on a Burnet County
ask with a score floor strictly above 85, which returned a genuine zero, and then
widened to the Hill Country at a floor of 60. Two things changed:

- Burnet's roll is gone from the index (above), so the header now reads 92,026 parcels
  in 252 counties, not 142,582 in 253. The running portal's `.meta.json` still carried
  a Burnet entry after the purge; it was corrected on 2026-10-12 to match the files on
  disk.
- No tract anywhere in the index scores above 68.8, so a floor of 85 is unreachable by
  any ask. On the client's direction the film now asks for the best tracts and ranks
  them, with no score floor at all. Tier 1 is the top 25 of the ranking, not a pass mark,
  and the film says so.

**Not limited by paging or the viewport.** The search runs in SQL over the whole index
(`criteria.py`). The counts on screen are the funnel's counts, not the rows shown:

- 3,010 tracts met every hard requirement and passed the gates. The page lists Tier 1
  (25) and the next 75 qualified; the response carries 300 ranked rows.
- The map draws Tier 1 and the ranked rows it holds. It is not a search of the viewport
  unless "Search this view" is pressed, and the film does not press it.

## 2. The search shown

| Search (typed exactly) | Read as (chips) | Result |
|---|---|---|
| Hill Country, 500 acres or larger, develop and sell lots, show me the best | 500+ acres · region: Hill Country (16 counties) · strategy: develop and sell lots (ranked by its score) · use: master-planned residential (readiness shown beside the strategy score) | 92,026 analysed · **3,010** meet the hard requirements and pass the gates · 3,010 ranked · **Tier 1: 25**. Search time 2.2–2.7 s |

**The region.** The Hill Country region is defined as 16 counties (Bandera, Blanco,
Burnet, Comal, Edwards, Gillespie, Hays, Kendall, Kerr, Kimble, Llano, Mason, Medina,
Real, Travis, Uvalde). Burnet has no rows in the index (section 1), so 15 of the 16
contribute tracts. The chip reports the definition.

**Tier 1.** The 25 run from 66.7 (Travis 0456180304, 1,012 acres) to 58.5 (Travis
0509670135, 1,258 acres), in Travis, Comal, Hays and Medina counties. The anchor ranks
21st in the statewide ask ("Texas, 500 acres or larger, develop and sell lots, show me
the best": 71,745 match, led by Dallas at 68.8).

**Edge of the ask** (69,431 parcels miss exactly one requirement; 68,735 of them only
the region):

- 503 Hill Country tracts miss only the acreage; 218 are within 25% of 500 acres; the
  median miss is 161.25 acres. The nearest is Uvalde A0766-0006-00 at 499.81 acres
  (0.19 short). It is shown as a near miss, not admitted.
- 193 tracts of 500 acres or more in the region fail only a gate.

**Why not this parcel.** Travis 0456080104, 1,107.5 acres: 4 of 5 hard requirements
met; "passes the develop-and-sell-lots gates" not met. Its score, 65.0, would have
placed it third, between Comal 780802000100 (66.6) and Travis 0464080504 (64.6).

**Scenario** (Tier 1 is always the top 25 of whatever qualifies, so the moving figures
are the hard-requirement count and who leaves):

| Change | Meet the hard requirements | Tier 1 | What happens |
|---|---|---|---|
| Acres ≥1,000 | 3,010 → 231 | 25 → 25 | 18 leave and 18 enter; 7 stay, among them both leaders (1,012 and 1,515 acres). The first to leave is Travis 0464080504 (64.6, 840 acres) |
| Floodplain ≤5% | 3,010 → 2,946 | 25 → 25 | 14 leave and 14 enter; 11 stay. Both leaders leave: Travis 0456180304 at 8.7% and Comal 780802000100 at 5.7% |

The scenario changes the search criteria, not any parcel's data or score.

## 3. The three tracts and why they were chosen

They were chosen for three different decisions, not for the three highest scores. Every
figure below was read from the portal before recording.

| Role | Parcel | Acquisition acres | Score (range) | Gates | Decisive evidence |
|---|---|---|---|---|---|
| **Advance** to diligence (the anchor, Tier 1 #1) | Travis 0456180304 | 1,012.2, district legal. Mapped polygon 1,008.0; outline as drawn 1,011.6 | 66.7 (49.1–84.3) | Passed | **Water.** Creedmoor-Maha WSC CCN covers 100%. The centroid is inside TWDB's mapped system boundary (updated 2024-07-01).<br>**Sewer.** City of Austin CCN covers 98%.<br>**Wastewater proximity.** Kyle's plant (NPDES TX0119466) is the largest within 10 mi, at 9.5 mi.<br>**Flood and grade.** 1% floodplain 87.8 ac (8.7%); no floodway; >15% grade 3.8 ac.<br>**Pipelines.** Enterprise natural-gas lines, 5.3 ac at a typical 50-ft easement; 24 RRC segments cross the tract.<br>**Access.** 1,254 ft of the boundary runs beside SH 45 (geometry card); the scoring record says 1,263 ft.<br>**Net developable.** 915.7 ac on the outline (geometry, an estimate). The scoring record's estimate is 920.<br>**Title.** Abstract 218, EXACT.<br>**Water wells.** 13 supply wells within 2 mi and 3 on the tract (2007–08; 520–600 ft; driller-estimated 5–8 gpm).<br>**Unknown.** Six inputs, including confirmed service, capacity and the mineral lease. |
| **Hold** pending evidence (Tier 1 #2) | Comal 780802000100 | 1,515.2 legal; 1,506.4 mapped | 66.6 (48.4–84.9) | Passed | **Water.** SJWTX CCN 100%, but the centroid lies outside every TWDB-mapped public water system area.<br>**Wastewater.** No sewer CCN, and the SSURGO septic absorption rating is "Very limited". The page's next step is for an engineer to scope on-site treatment or a package plant.<br>**Edwards recharge zone.** Brings the WPAP deduction.<br>**Flood and slope.** 5.7% floodplain; mean slope 5.8%.<br>**Financial.** 25, imputed for insufficient evidence. |
| **Exclude** from this search | Travis 0456080104 | 1,107.5 legal; 1,104.8 mapped | 65.0 (44.9–85.2) | **Blocked** | **Holder gate.** "The owner is a non-development holder (waste or landfill)". This is read from the owner name, which the portal never serves.<br>**Unmeasured.** Floodplain, slope and frontage were never measured (10 unknowns).<br>**Admission.** No ranking would admit it. Only a correction to the holder on the roll could. |

**Why these three and not the next ones.** The anchor carries the most complete
evidence. The Comal ranch has nearly the same score but a different, material open
question (wastewater). The excluded tract shows that the screen removes land a developer
cannot use, and that its score would have ranked it third.

Travis 0464080504 (#3) is the anchor's neighbour under the same holder. It was not
used.

## 4. Sources and dates

| Layer | Source | Date or vintage |
|---|---|---|
| Parcels, outlines, legal acres | TxGIO StratMap Land Parcels 2026; Travis Appraisal District outline | Roll 2026; outline fetched 2026-10-08 |
| Flood | FEMA NFHL | Measured on the outline 2026-10-08 |
| Grade | USGS 3DEP, 10 m (Horn slope) | Measured 2026-10-08 |
| Pipelines, wells, surveys | Railroad Commission of Texas public map service; GLO surveys via the RRC Surveys layer | Cached 2026-10-08 |
| Water and sewer CCNs | PUC CCN service areas | As held in the index |
| Water system boundary | TWDB provisional PWS boundaries (TX2270008) | Boundary updated 2024-07-01; read 2026-09-16 |
| Wastewater plants | EPA NPDES (effective permits) | As held |
| Water wells | TWDB Submitted Drillers' Reports (WellReports service and the SDR download) | Cached 2026-10-08; the digitised record begins about 2000 |
| Aerial | USDA NAIP, 0.6 m | 2022-06-08 |
| Soils | USDA SSURGO, dominant component at the centroid | As held |
| Roads and frontage | TxDOT roadway inventory and OpenStreetMap | As held |

No Regrid-derived data remains on the platform or in this film (`docs/data-licensing.md`).

## 5. What is a sample

- **The 14 Midland instruments are fictitious.** They are in `records_sample.py`.
  - Parties: Sample, Example, Demo, Specimen and Placeholder names.
  - Each page is drawn, watermarked "SAMPLE", then read back by OCR.
- **What is real on that Midland tract:**
  - the section itself;
  - its abstract (A-334);
  - the Railroad Commission's wells (32 on the tract, 30 active), pipelines and
    lateral.
- **How the film marks the switch.** A full-screen "SAMPLE INSTRUMENT SET" card says
  what is real and what is sample. Then:
  - the portal's own sample banner stays on every page;
  - the caption band reads "SAMPLE INSTRUMENTS · FICTITIOUS PARTIES" throughout;
  - the downloaded runsheet is headed "SAMPLE INSTRUMENTS — fictitious parties … not
    this tract's record".
- **Labels in the files.** The sample label is in the runsheet's header rows, not in
  each data row. Each row's parties are the fictitious names.

## 6. What the film does not claim

- **Tier 1 is not a pass mark.** It is the top 25 of a ranking. The film says that the
  highest score in the index is 68.8, so the leaders are near the top of the state, and
  it does not call any score "high" on an absolute scale.
- **A service area is not service.** CCN overlap is not a connection, capacity, a
  will-serve letter or an allocation.
- **Wells are context, not a forecast.**
  - Driller-reported depths to water were measured while each well was drilled.
  - Yields are mostly the driller's own estimates.
  - None of this predicts a new well's yield.
- **Frontage is not access.** Frontage on a mapped road is not legal access.
- **Net developable acreage is an estimate.**
  - It is measured on the mapped outline. Wetlands are not measured on this host.
  - No buildable polygon is drawn.
  - The acquisition acreage is the district's legal acreage.
- **Financial 25 is not a finding.**
  - On the Travis tracts no pro forma ran: Travis's county rules carry no minimum lot
    size for public-water lots.
  - On the Comal ranch, 25 is imputed for insufficient evidence.
- **An EXACT abstract match is not title.** It locates the tract in its survey. It is
  not proof of ownership or a chain of title.
- **The heuristic range is not a confidence interval.**
- **No prices or returns are shown.** The site page's offer anchor and development
  budget come from assessed (ag-use) value and planning allowances. The film shows
  neither.

## 7. Unresolved limitations

- **Donley County** is not covered, and **Burnet County** has no rows until its 500+
  acre tracts are loaded from the state collection.
- **Every county holds only its 500+ acre tracts.** Smaller parcels are absent, so
  Assemble and the "every parcel" map tiles are incomplete everywhere.
- **Shortlist and comparison memos rank by readiness**, not the lots score. They were
  not shown; see the future list in `feature-coverage.md`.
- **Wetlands and transmission** are not measured on this host, so pads and encumbrances
  do not complete for the anchor.
- **The monitor** does not run in the demo deployment. The saved search is set to
  monitor, but no re-run or alert has happened.
- **No county clerk index is loaded.** The records desk's documents, reading, analysis
  and runsheet run on the sample set until one is.
- **Recorded speed.** The film was recorded at half speed and played at double speed.
  Cursor motion therefore looks natural, while portal responses appear twice as fast as
  they were. The search times the portal prints ("2.7s" and so on) are the real ones.
