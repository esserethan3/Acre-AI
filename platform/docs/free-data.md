# Free public data — what is integrated, how, and what it may not be read as

Every source here is free to use with no login or key, read in bulk from the
publisher's own files or feature services, stored once under `data/`, and
read at render time by a small module. Nothing on this page calls an upstream
service while a page renders, and nothing here rewrites the statewide county
files: each source joins at render time by the parcel's own 2020 census tract
(`parcel.tract_geoid`, the tract under the centroid) or by its centroid
(`location.lat`, `location.lon`).

**None of these rows feeds a score, a readiness component or the price card.**
The flood and wildfire reads the scores already use carry those hazards; an
area index or a program geography on top would count the same thing twice, or
turn eligible ground into money that does not exist.

Status words, used strictly: *documented* (named here) → *builder* (a script
exists) → *downloaded* (the store is built) → *joined* (a parcel reaches its
row) → *in the app* (a site line, the evidence register, the memo, the compare
table, the map popup and the lead exports carry it) → *validated* (fixture
tests pin the wording, the missing states and the arithmetic; the real store
was read on the demo tracts). A source counts as integrated only at the last.

## Wave 1 — integrated (all seven at *validated*)

| Source | Store (size) | Publisher route | Vintage / effective | Join | Units and meaning | Missing means |
|---|---|---|---|---|---|---|
| SPC severe-weather database: tornado tracks, hail and damaging-wind reports | `data/hazards/spc_severe.json.gz` (1.2 MB) — `build_spc_severe.py` | spc.noaa.gov/wcm/data/ (the directory listing answers 403; the files do not) | tornado 1950–2025 (16,302 tracks), hail 1955–2025 (98,637), wind 1955–2025 (70,751); retrieved 2026-09-23; file SHA-256 in the meta | centroid: reports within 10 mi (hail and wind since 1996, when reporting became comparable); tornado distance to the straight start–end line of SPC's whole-track record (segment 1 only, so no track is counted twice); a track without an end point is measured from its start and says so | hail inches; gust knots, "measured" only for MG/MS; F scale before 1 Feb 2007, EF after; loss fields dropped (their units change across eras); 17 wind rows without a position dropped and counted | no store, or a centroid outside the store's box → not evaluated (no row, an "unavailable" evidence record); an empty search → "no report is not no storm" |
| FEMA National Risk Index | `data/hazards/nri_tx.json.gz` (2.0 MB) — `build_nri.py` | FEMA's own ArcGIS Online feature services (hazards.fema.gov refuses automated clients at its CDN; not bypassed) | release "December 2025" read from the data (`NRI_VER`); 6,883 Texas tracts, 254 counties | `parcel.tract_geoid` (2020 tracts, zero-padded strings); a tract FEMA did not rate, or a parcel with no tract, reads the county, labelled as the county's | FEMA's ratings and expected annual loss in dollars per year for the whole area; the fifteen hazards a Texas site meets (inland flooding is `IFLD` in this release) | not evaluated; never "low risk" |
| HUD LIHTC Qualified Census Tracts and Difficult Development Areas, 2026 | `data/incentives/hud_lihtc_2026_tx.json.gz` (0.25 MB) — `build_hud_lihtc.py` | HUD's ArcGIS Online account `HUD.Official.Content` (third-party copies ignored) | 2026 lists, effective for allocations and bond issuances from 2026-01-01 per HUD's notice; 1,326 Texas QCTs (every one a 2020 tract GEOID), 252 DDAs touching Texas (217 metro small-area ZCTAs, 35 non-metro counties) | QCT by tract GEOID; DDA by point-in-polygon at the centroid against HUD's generalised polygons — within 250 m of an edge the row says "near the boundary, confirm on HUD's map" | basis-boost eligibility geography under IRC §42(d)(5)(B); never an allocation, credit amount or score | no tract → "QCT not evaluated", never "not a QCT" |
| CDFI Fund NMTC Low-Income Communities and Distress (2016–2020 ACS) | `data/incentives/nmtc_lic_tx.json.gz` (0.07 MB) — `build_nmtc.py` | cdfifund.gov → Documents → Geographic Reports, workbook `NMTC_LIC_Eligibility_Dataset_9_3_2026.xlsx` (page date 2026-09-09) | 6,896 Texas 2020 tracts; 3,155 LIC, 1,963 severe, 651 deep distress | tract GEOID | the Fund's own column-C answer and distress flags, never recomputed (two columns are Excel formulas and are not read); the MFI column is a ratio and is stored as a percentage | the workbook's NA → "not published (NA)", never zero; a tract absent from the file → not evaluated; "NO" names the targeted-populations route |
| USDA Rural Development housing (SFH/MFH) ineligible areas | `data/incentives/usda_rd_housing_tx.json.gz` (0.89 MB) — `build_usda_rd.py` | the public map service behind USDA's eligibility site (`rdgdwe.sc.egov.usda.gov/.../Eligibility/MapServer/4`, linked from eligibility.sc.egov.usda.gov through its Experience app) | map effective 2023-07-25 (the layer's own date); 189 polygons intersecting a Texas envelope (the layer's state fields are blank) | point-in-polygon at the centroid; near an edge (250 m) → confirm in USDA's lookup | a location screen only; household income limits and the lookup at application decide; USDA says the layer changes often | no store, or a centroid outside Texas → not evaluated |
| FHFA House Price Index, annual (developmental, not seasonally adjusted) | `data/market/fhfa_hpi_tx.json.gz` (0.69 MB) — `build_fhfa_hpi.py` | fhfa.gov/hpi/download/annual/ (`hpi_at_tract.csv`, `hpi_at_county.xlsx`, both linked from FHFA's datasets page) | tracts 1975–2025 (3,531 Texas tracts, every code a 2020 code; 2,394 with a 2025 value), 179 counties (file updated 2026-03-31) | tract series where FHFA publishes one; if it stops early the row says when and adds the county's current series, labelled | percentage change between years of one series (the level is on a base of 100 in the series' first year) — an area index of conforming single-family homes, never a valuation | "no FHFA index for tract …", never zero |
| ACS 2020–2024 5-year: value, rent, tenure, vacancy, year built, income | `data/market/acs5_2024_tx.json.gz` (0.39 MB) — `build_acs_housing.py` | www2.census.gov table-based Summary File (the Census API now requires a key; the files do not) | 2020–2024 period estimates, 2020 tract definitions; 6,896 tracts, 254 counties; 13 cells from B25077, B25064, B25003, B25004, B25035, B19013 | tract GEOID, else the county, labelled | estimate ± 90% MOE; CV > 30% marked low reliability; vacancy rates derived with the Census formula for proportions (a margin wider than ±20 points is said as "not reliable at this sample size") | the Summary File's annotation codes (−666666666 etc.) and jam values (2000001 = "$2,000,000 or more") are kept raw in the store and said in words, never printed as numbers |

Where they surface: the `severe_weather` and `hazard_index` rows (Development
section: the site page, the memo's "Hazard history and area risk" subsection,
the evidence register under the `hazard` domain); the `incentive_geography`
and `housing_market` rows (Commercial section; `incentives` and `market`
domains); two comparison rows each (`hazards`, `incentive_geography`,
`housing_market` in `/api/site`); the map popup and the lead exports and
digests. A row that does not render adds an "unavailable — not evaluated"
evidence record, so an absent row is never read as a clean one.

Measured on this host (500 random Texas points, warm): per-parcel render p50 /
p95 — severe weather 2.5 / 4.1 ms, hazard index 0.06 / 0.11 ms, incentive
geography 0.3 / 3.2 ms (max 36 ms inside the largest USDA polygon), housing
market 0.1 / 0.2 ms. First load of the four stores ≈ 1.8 s, paid by the
portal's existing store warm-up at start. 5.5 MB on disk for all seven.

## Already integrated before this wave (audited, not duplicated)

Fiber (FCC Form 477 blocks, the `fiber` row), RRC disposal and injection wells
(`disposal_wells`, `oil_gas`), dams (the `services` row), OSM freeway exits
(the `highway` row), EPA/TCEQ registries and enforcement (`environment`,
`enforcement`), EPA nonattainment (`air`) — all *validated* in earlier waves.
USDA Rural Development was a named, unmodelled program in the incentives
engine; this wave adds its housing-location screen and the engine's entry now
points there without claiming the program.

## Wave 2 — not started this session

CDL, NASS county statistics, USACE levees, NOAA coastal inundation, NRHP,
USGS MRDS, EPA radon zones, TxDOT evacuation routes and HUD FMR/SAFMR are
*documented* only. HUD publishes FMR and SAFMR on the same ArcGIS Online
account used for QCT/DDA (found, not pulled). Each keeps the constraint set
for it in the request: FMR is a payment standard, not a market rent; radon
zones are county-level screening; NRHP is a listing, not a determination of
effect; a levee is not flood protection certainty.
