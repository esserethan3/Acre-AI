# Acre AI demonstration: feature inventory and coverage (2026-10-12)

This inventory was audited against the running portal (`platform/portal/app.py` with the
`cad_local/index` snapshot of 2026-10-08 05:07, Burnet removed on 2026-10-12) and the code, not against progress notes.
Each feature was opened or called. A data file on its own does not count as a working
feature.

**Status key**

- **Real**: works today on real data.
- **Sample**: works on the clearly labelled sample instrument set.
- **Incomplete**: works, but with a stated gap.
- **Engine only**: computed by the scoring engine, but not exposed in the portal.
- **Proposed**: not built.

**Where it is used**

- **Main**: shown in the main film.
- **Deep dive**: shown in the separate optional film.
- **Deferred**: works but is left out of the films.
- **Future**: listed under future enhancements.

## Search and screening

| Feature | Where it lives | What works today | Data / source status | Existing video (9:23) | Demonstration now | Used |
|---|---|---|---|---|---|---|
| AI Search: a plain-language ask read back as filter chips, then the funnel | `#/search`; `criteria.py`, `/api/search` | Real. The chips show county or region, acreage, strategy and, when one is asked, a score floor; "show me the best" ranks with no floor. The funnel shows analysed, meet the requirements, ranked and Tier 1 (the top 25) | Index of 92,026 parcels in 252 counties (see the evidence note) | The 11:30 film opened on a Burnet ask (>85) that returned zero, then the Hill Country at 60 | The Hill Country ask is typed with no score floor: 3,010 qualify, the 25 best are Tier 1, the next 75 follow | Main, ch. 1 |
| Coverage counter "92,026 parcels · 252 counties" | App header; Data / Exports | Real | Every 500+ acre tract in 252 counties. Donley County is missing (not in TxGIO's collection); Burnet's licensed roll was removed on 2026-10-12 and its state-collection tracts are not loaded | The 11:30 film reconciled 142,582 in 253, with Burnet's full roll | Reconciled on screen in an audit callout | Main, ch. 1 |
| Develop and sell lots score (dsl-2): score, heuristic range, gates, financial status | Search rows, site page `#dslCard`, compare, site memo | Real | `strategyscore.py`. The index carries `score.dsl*` for all 92,026 rows | Shown | Components, the financial placeholder, the range basis, "Every input" and the unknowns | Main, ch. 5 |
| The edge of the ask | Search page card, `/api/search/edge` | Real. Shows the parcels one requirement short, the median miss and the nearest | Index | The 11:30 film: Burnet's 140 short on score; the Hill Country's 3,128 | Hill Country: 503 short on acreage only (nearest 0.19 acres) and 193 failing a gate | Main, ch. 2 |
| Why not this parcel? | Search page card, `/api/search/explain` | Real. Shows each hard requirement for a named account | Index | Shown in the 11:30 film (5 of 6) | Travis 0456080104 meets 4 of 5. It fails the gate; its page names the reason (a waste or landfill holder) | Main, ch. 2 |
| Scenario (search) | Search page card, `/api/search/scenarios` | Real. It changes the ask, not the parcels. The lists now show the lots score for a strategy search (fix in this change) | Index. The fields still include data-centre inputs (MW, AF/yr, kV) | Shown in the 11:30 film against the 22 | Acres ≥1,000: 231 qualify, 18 of the 25 leave Tier 1, the leaders stay. Floodplain ≤5%: 14 leave, and both leaders leave | Main, ch. 2 |
| Where they are (county group-by) and the counties memo | Search page card | Real | Index | Not shown | Not shown (time) | Deferred |
| Shortlist memo | Search page button | Works, but **ranks by readiness, not the lots score**. It named Comal 730386000100 "the leader" | Index and site payloads | Not shown | Not shown, because it would contradict the strategy ranking | Future (fix) |
| Export Tier 1 / all qualified (CSV, GeoJSON, KML, Excel) | Search page | Real | Index | Not shown | Not shown. The memo PDF and the runsheet Excel are the files opened | Deferred |
| Add to a project (selected rows or Tier 1) | Search page | Real | Workspace database | Not shown | Two tracts are ticked into a new project | Main, ch. 8 |
| Save search, with monitoring | Search page; Saved Searches | Real: saved with project and monitor flag. The monitor process (`monitor.py`) does not run in this demo deployment | Workspace database | "Can be saved" was said only | Saved into the project with monitoring on. The film says no re-run or alert has happened | Main, ch. 8 |
| Map: ranked results, popups, painting the ask by county, search this view | `#/map` | Real. The "every parcel" vector tiles are not built (`tiles.parcels: false`) | Index | Shown | Tier 1 is framed, then a fly to #1 and its popup | Main, ch. 3 |
| Assemble (contiguous parcels) | `#/assemble`, `/api/assemble` | **Incomplete**: it reads candidates from the index, and every county holds only its 500+ acre tracts, so most assemblages cannot form. Around the anchor at 2 mi it found 1 candidate | Index plus TxGIO outlines | Not shown | Not shown. It would need full county rolls to be fair. It also reports "owners on the roll", which must not be read as unified ownership | Future |
| Locate by address or coordinates | `#/locate` | Not exercised in this audit | — | Not shown | — | Deferred |

## The site page (one parcel)

| Feature | Where it lives | What works today | Data / source status | Existing video | Demonstration now | Used |
|---|---|---|---|---|---|---|
| Hero: score, range, gates, readiness, jurisdiction, acquisition acres | `#/site/...` | Real | Index and the overlay | Shown briefly | The anchor (66.7, gates passed). The excluded tract ("blocked by a gate") | Main, ch. 2–3 |
| Aerial (NAIP 2022) with the district outline | Site page | Real | USDA NAIP via the Planetary Computer; TxGIO outline | Not shown | Shown | Main, ch. 3 |
| What changed (NAIP 2012 vs 2022) | Site page | Real (an estimate; the page says "a fragile count") | NAIP | Not shown | Not shown | Deferred |
| Parcel geometry: constraints on the outline and net developable | Site page `#geomCard`, `/geometry.json` | Real. Each constraint has acres inside and **added** acres, so overlaps are counted once. Wetlands and transmission are not measured on this host (stated on the card) | FEMA NFHL, USGS 3DEP 10 m, RRC pipelines, TxDOT/OSM roads | "About 920 acres estimated developable" was said only | Floodway 0, 1% floodplain 87.8, >15% grade 3.8 (2.9 added), pipelines 5.3 (5.2 added), net 915.7 (estimate), frontage 1,254 ft on SH 45 | Main, ch. 3 |
| Buildable pads and encumbrances | Site page | **Incomplete** for the anchor: pads wait for every layer, and wetlands are missing on this host | — | Not shown | Not shown. No authoritative-looking buildable polygon is drawn | Future |
| Verification letters (water / sewer will-serve, zoning, title, access) | Site page `#verifyCard` | Real. Drafts with a letter. Nothing is sent from the portal; "mark requested" is manual | The site facts | Not shown | Water will-serve to Creedmoor-Maha WSC and sewer will-serve to the City of Austin, saved as drafts | Main, ch. 4 |
| Investigate (research plan; drafts letters and sets tasks) | Site page | Real. 20 questions on the anchor. Running it drafts 3 letters and 9 tasks (about 18 s) | — | Not shown | Not shown: too broad for the story. The two targeted letters and one task are used instead | Deferred |
| Acquisition card: deadlines (tasks) | Site page | Real | Workspace database | Not shown | A dated task: send the two will-serve requests | Main, ch. 8 |
| Acquisition card: offers / LOI and the "opening the evidence supports" figure | Site page | Works, but the opening anchor comes from **assessed (ag-use) value**: $128,000 for 1,012 acres | Appraisal roll; an assumption | Not shown | Not shown: an assessed value is not a price | Deferred |
| Notes on a pipeline site | Site page `#noteCard`, project drawer | Real | Workspace database | Not shown | The screening decision as a note | Main, ch. 8 |
| Development budget, residual land value, financial feasibility | Site page | Works as planning allowances (`data/costs/assumptions.yaml`) | Assumptions plus the assessed basis | Not shown | Not shown, to avoid implying returns | Deferred |
| Buyer fits, incentives, power economics, entitlement timeline, county gates | Site page | Real (estimates where labelled) | Various | Not shown | Not shown | Deferred |
| Site-page Scenario (MW / AF/yr lists) | Site page | Real, but data-centre shaped | — | Not shown | Not shown | Deferred |
| Data room (upload and reading of documents) | Site page | Real | Uploaded documents | Not shown | Not shown: no real deal documents are held | Deferred |
| Generate Report (site memo, HTML and PDF) | Site page; Reports | Real and strategy-aware. It leads with the screening result, the lots score, components, deductions and numbered next steps | Site payload | Opened briefly (HTML) | Generated, the PDF downloaded from Reports, and the file opened | Main, ch. 8 |

## Compare, projects and the team's work

| Feature | Where it lives | What works today | Data / source status | Existing video | Demonstration now | Used |
|---|---|---|---|---|---|---|
| Compare: Develop and sell lots screening comparison | `#/compare` | Real. Rows: score/range, gates (with reason), financial evidence, three acreages, water, wastewater, floodplain, slope, frontage, jurisdiction, open questions | Site payloads | Shown | Three cases: advance, hold, exclude | Main, ch. 6 |
| Comparison memo | Compare page button | Works, but **readiness-ranked**. It named the gate-blocked tract "the leader" and printed a power next step | — | Not shown | Not shown | Future (fix) |
| Projects: board by stage, site drawer (stage with a reason, note, follow, assign), saved searches, deadlines, reports, activity | `#/projects`, `#/project/{id}` | Real | Workspace database | Not shown | The board with two sites, the monitored search, the deadline and the memo | Main, ch. 8 |
| Pipeline memo, packet, re-score, import a list, copy, export pipeline | Project page | Real | — | Not shown | Not shown | Deferred |
| Tasks | `#/tasks` | Real | Workspace database | Not shown | The task created in ch. 8 (in the preview) | Main, preview |
| Reports (share links, PDF, Markdown, access and expiry) | `#/reports` | Real | — | Not shown | The memo PDF downloaded from here | Main, ch. 8 |
| Alerts, Digest | `#/alerts`, `#/digest` | Real; empty in a fresh demo workspace | — | Not shown | Not shown: no simulated alert | Deferred |
| Knowledge (the network of verified answers) | `#/knowledge` | Real; empty for these parcels | — | Not shown | Not shown | Deferred |
| Data / Exports (workspace export, licensed-feed import, API) | `#/data` | Real | — | Not shown | Not shown | Deferred |

## Land records and water

| Feature | Where it lives | What works today | Data / source status | Existing video | Demonstration now | Used |
|---|---|---|---|---|---|---|
| Matched tract overview: abstracts with EXACT/ABSTRACT, and a map of survey, tract, wells, laterals and pipelines | `#/records/tract/...` | Real | RRC Surveys layer (GLO), TxGIO, RRC wells and pipelines | Shown (Travis A-218, Midland) | The anchor: A-218 EXACT (99%), 24 pipeline segments, 1 plugged well, no clerk records | Main, ch. 3 and 7 |
| Abstract search and advanced search | Land records home | Real | RRC / GLO | Shown | Not shown again (already in the 9:23 film) | Deferred |
| Water desk: providers, drillers' wells, availability | Records tab Water, `waterdesk.py` | Real | PUC CCN, TWDB SDR, TCEQ, EPA NPDES, TWDB GAM/MAG/plan, USGS, Drought Monitor | Shown (Comal) as long text scrolls | The anchor, as a sequence: who serves it, what that proves, wastewater proximity, wells on the tract, then the open question and the letters. Only the source lines in question are opened | Main, ch. 4 |
| Well report popups or links to the TWDB report | Water tab | **Not available**: wells are tabulated, with no map popup or report link | — | — | The table rows (report number, depth, level, yield and test kind) are the record shown | Future |
| Constraint layers drawn on the parcel map (flood, floodway, slope, CCN) | — | **Not available**: measured and tabulated, not drawn | — | — | The geometry table carries them, with the measurement method stated | Future |
| Documents, match labels, copy request (draft at $1/page) | Records tab Documents | Sample. Clerk indexes loaded: 0 of 254 | `records_sample.py` (fictitious, watermarked) | Shown | The deed, lease and easement ticked; the copy request drafted | Main, ch. 7 (sample) |
| Page preview with OCR, confidences and "needs a human look" | Records doc view | Sample (pages drawn, then read by tesseract) | — | Shown | Mineral reservation at 96.2%; the 2010 lease's margin note (80%) and its missing reference | Main, ch. 7 (sample) |
| Analysis: chain of title, leases, flags | Records tab Analysis | Sample instruments plus live RRC well counts | — | Shown | The material flag "Minerals reserved in the 1974 deed" followed to its page | Main, ch. 7 (sample) |
| Runsheet with notes; CSV, Excel and PDF | Records tab Runsheet | Sample | — | Hovered only | A note added, Excel downloaded and opened (headed SAMPLE INSTRUMENTS) | Main, ch. 7 (sample) |
| Pay zones and wells (RRC W-1 permits) | Records tab | Real | RRC permits (webapps2), cached | Shown in the main film | Moved to the optional deep dive | Deep dive |

## Strategies

The four strategies are the weightings in `landscore.STRATEGIES`. The README calls
them "subdivide / land bank / recreational / ag split".

| Name in the code | Product label | In the portal? | Status |
|---|---|---|---|
| `develop_and_sell_lots` | Develop and sell lots | Yes: search, site page, compare, site memo (dsl-2) | Real |
| `hold_and_entitle` | (none in the portal) | No | Engine only |
| `recreational_hold` | (none in the portal) | No | Engine only |
| `ag_exempt_split` | (none in the portal) | No | Engine only |

The film says this in one line (chapter 5) and stays with Develop and sell lots.

**Not a strategy.** The site page's "target use" selector (data centre, industrial,
master-planned residential, land investment) sets the readiness target. Readiness is
shown as a second number beside the lots score.

## Prioritised future enhancements

None of these were built for this film. They are listed in priority order for land
developers.

1. **Strategy-aware shortlist and comparison memos.** They should rank by the lots score
   and carry the gates and their reasons. Today they rank by readiness and can name a
   gate-blocked tract the leader.
2. **County clerk ingestion** (0 of 254 loaded). The records desk would then run on real
   instruments instead of the sample.
3. **Constraint layers on the parcel map**: floodplain, floodway, slope >15%, CCN
   boundaries and pipeline corridors drawn over the outline, each with its source popup.
   Today the measurements exist but are only tabulated.
4. **Water-well popups and a link to each TWDB driller's report** from the water map.
5. **Wetlands on the host** (USFWS NWI), so that net developable acreage and pads can
   complete.
6. **Full county rolls** in the index, so that Assemble and the "every parcel" map
   tiles work statewide; and Burnet's 500+ acre tracts loaded from the state collection.
7. **The other three strategies** in the portal, behind the same evidence model, each with
   its own label.
8. **A strategy-shaped Scenario panel** (lot size, floodplain cap, frontage, wastewater
   path) instead of the data-centre fields.
9. **Run the monitor in the demo deployment**, so a saved search shows real alerts.
