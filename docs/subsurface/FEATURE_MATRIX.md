# Feature matrix

States: Not started · In progress · Implemented · Tested · Verified end to end · Blocked by missing data ·
Blocked by external infrastructure · Requires authorization. "Verified end to end" means the browser check drove
it in a running portal with real records.

| Area | Feature | State |
|---|---|---|
| Viewer | orbit, zoom, pan, reset; presets (iso, top, north, east, side) | Verified end to end |
| Viewer | perspective and orthographic cameras | Verified end to end |
| Viewer | compass, scale bar, depth scale, coordinates on hover | Verified end to end |
| Viewer | vertical exaggeration, with measurements kept true | Verified end to end |
| Viewer | underground and surface opacity, dark and light, full screen | Verified end to end |
| Viewer | PNG image, share link, saved views (in the browser) | Verified end to end |
| Viewer | selection, hover, isolation by dimming, layer toggles and formation opacity | Verified end to end |
| Viewer | depth slice, cross-section along N-S, E-W or a selected lateral with corridor width | Verified end to end |
| Viewer | layer reordering | Not started |
| Geometry | minimum curvature engine, validation, derived points | Tested (exact and independent references) |
| Geometry | class A paths | Blocked by external infrastructure (surveys not retrievable) |
| Geometry | class B constructions with checks; class C; class D | Verified end to end |
| Geometry | sidetracks, multiple laterals, survey revisions | Implemented in the id scheme; no data held |
| Surveys | document extraction, OCR, review queue | Blocked (OCR declined; retrieval barred) |
| Formations | crosswalk (Midland, Delaware), picks, surfaces, cross-validation, set-aside picks | Verified end to end |
| Formations | landing bench by depth, near-boundary and unread cases | Tested |
| Formations | thickness maps, structure contours | Not started |
| Measurement | point to point, well-to-well separation, lateral spacing | Tested; well-to-well in the browser |
| Measurement | footage under a polygon | Tested |
| Inspector | identification, geometry, checks, completion, production | Verified end to end |
| Inspector | tops, relation to the property, documents | Verified end to end |
| Production | per-bore summaries on basis, comparisons, colouring by percentile | Verified end to end |
| Production | monthly series, charts by month, decline fits | Not started (dump held) |
| Operators | profiles, comparison, watchlist | Blocked by missing data (P-5 not in the store) |
| Land | survey polygon, roll and drawn acreage, footage under, P-16 tracts' acres | Verified end to end |
| Land | leases, units, depth-limited interests from the county research | Not started (integration holds instruments) |
| Timeline | replay by event date or by the record's arrival; play, step, speed | Verified end to end |
| Water | completion water intensity, estimates, planned demand, conversions | Verified end to end |
| Water | drillers' reports in 3D with screens and levels | Verified end to end |
| Water | opportunity alerts, supply properties near activity | Not started (integration's plan search exists) |
| Screener | structured filters, sorts, sentence to editable filters | Verified end to end |
| Stories | a demonstration story built from the scene's records | Verified end to end |
| Articles | activity feed with review queue | Not started |
| Economics | well and water scenarios | Not started |
| Reports | HTML, Markdown, CSV, GeoJSON, KML, model points | Verified end to end |
| Reports | PDF, Excel, glTF, LAS | Not started |
| Product | flag, brand, plan limits, property page action | Tested |
| Scale | county and basin scale (tiles, level of detail, instancing) | Not started |
| Deployment | push and merge of this branch | Requires authorization |
