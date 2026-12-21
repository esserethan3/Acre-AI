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
| Viewer | a section along a line drawn on the ground or any azimuth; the plane moved across | Verified end to end |
| Viewer | a depth window in feet, clipped both ways, surfaces wholly outside it not drawn | Verified end to end |
| Viewer | the shallow view: the surface to 3,000 ft at 4× or more, kept in views and stories | Verified end to end |
| Viewer | layer reordering: the panel's order is the draw order, kept in the address | Verified end to end |
| Geometry | minimum curvature engine, validation, derived points | Tested (exact and independent references) |
| Geometry | class A paths from a survey a person uploads, after review, per workspace | Verified end to end |
| Geometry | class A paths for every well | Blocked by external infrastructure (surveys not retrievable) |
| Geometry | class B constructions with checks; class C; class D | Verified end to end |
| Geometry | sidetracks, multiple laterals, survey revisions | Implemented in the id scheme; no data held |
| Surveys | upload as text, validation, checks against the records, review queue (four eyes) | Verified end to end |
| Surveys | true, grid (state plane convergence) and magnetic references; metres or feet | Tested |
| Surveys | reading scanned documents (OCR) | Blocked (OCR declined in this session) |
| Formations | crosswalk (Midland, Delaware), picks, surfaces, cross-validation, set-aside picks | Verified end to end |
| Formations | landing bench by depth, near-boundary and unread cases | Tested |
| Formations | structure contours (3D and map), thickness between tops, nearest-pick distance | Verified end to end |
| Measurement | point to point, well-to-well separation, lateral spacing | Tested; well-to-well in the browser |
| Measurement | footage under a polygon | Tested |
| Measurement | where a point lies: depth, elevation, property edge, tract, unit, thickness | Verified end to end |
| Inspector | identification, geometry, checks, completion, production | Verified end to end |
| Inspector | tops, relation to the property, documents | Verified end to end |
| Inspector | operator, lease and field by number, and the surface tract by number; names never | Verified end to end |
| Production | per-bore summaries on basis, comparisons, colouring by percentile | Verified end to end |
| Production | monthly series from the held dump, reconciled with the store's sums | Tested |
| Production | the inspector's chart: log or linear, monthly or cumulative, events | Verified end to end |
| Production | first months, peak, GOR, yield, shut-in runs, water cut from tests, per 1,000 ft | Verified end to end |
| Production | decline fits: exponential, harmonic, hyperbolic, modified hyperbolic, bootstrap | Verified end to end |
| Production | allocation among a shared lease's bores by three rules, reconciled (modelled) | Verified end to end |
| Production | comparable groups, type curves (P90, P50, P10) | Verified end to end |
| Production | colour by production, decline, recovery, GOR, water cut; percentile within groups | Verified end to end |
| Production | colour by gas (to date, first year, the month); the top or bottom kept alone | Verified end to end |
| Production | produced water volumes | Blocked by missing data (not reported in Texas) |
| Operators | profiles and comparison by P-5 number, in the scene and statewide (numbers only) | Verified end to end |
| Operators | isolate a number's wells in 3D | Verified end to end |
| Operators | watchlist: numbers a workspace follows, what each store refresh adds | Verified end to end |
| Operators | transfers of a lease between numbers, by month; current and historical numbers | Tested |
| Operators | water sources as filed: each number's FracFocus 4.0 tables, weighed by job | Verified end to end |
| Operators | corporate relationships between numbers | Blocked by missing data (no record links two numbers) |
| Land | survey polygon, roll and drawn acreage, footage under, P-16 tracts' acres | Verified end to end |
| Land | the county research linked: counts on the property card, a link to the workspace | Verified end to end |
| Land | the tracts round the property drawn by number; the one under the cursor read | Verified end to end |
| Land | a well's path by tract in plan, with its perforated part, by number | Verified end to end |
| Land | leases, units, depth-limited interests drawn in 3D | Not started (needs mapped instruments) |
| Timeline | replay by event date or by the record's arrival; play, step, speed | Verified end to end |
| Timeline | a month chosen, a year a step, and what happened between two dates | Verified end to end |
| Timeline | operator changes as events: a lease's number changing on its filed months | Verified end to end |
| Timeline | the county and basin overviews replay by each bore's completion or permit year | Verified end to end |
| Water | completion water intensity, estimates, planned demand, conversions | Verified end to end |
| Water | reported water by landing unit and operator number; pads from surface locations | Verified end to end |
| Water | drillers' reports in 3D with screens and levels | Verified end to end |
| Water | opportunity alerts round a saved supply: permits, demand range, priority, notes | Verified end to end |
| Water | injection and disposal wells (UIC) in 3D: each permitted interval, its unit inferred | Verified end to end |
| Water | the UIC wells in the Water tab: permit, interval, rate, H-10 reports | Verified end to end |
| Water | each well's protection depth and surface shoe, read against Rule 13's 200 ft | Verified end to end |
| Water | each surface shoe beside the deepest water well within a mile, reported depths | Verified end to end |
| Water | aquifer tops in 3D from TWDB BRACS picks, interpolated with their error | Verified end to end |
| Water | water levels over the years and quality samples at TWDB GWDB wells round the property | Verified end to end |
| Water | groundwater district boundaries round the property (TCEQ's layer), in 3D | Verified end to end |
| Infrastructure | the Commission's pipelines round the property in 3D, by commodity | Verified end to end |
| Infrastructure | the nearest line in service of each commodity; those crossing the property | Verified end to end |
| Infrastructure | a pipeline operator's P-5 number opened as that number's profile | Verified end to end |
| Infrastructure | existing pipelines beside a supply's alert, listed and never scored | Tested |
| Water | supply leads near planned activity: tracts round the property by number, with evidence | Verified end to end |
| Water | where completion water came from: FracFocus 4.0 source tables filed, by year | Verified end to end |
| Water | the planned demand in the newest full year's filed source mix, as an estimate | Verified end to end |
| Water | operator numbers on the county's bores by what their jobs filed, linked to profiles | Verified end to end |
| Water | sources round the property: supply wells, TexNet disposal, outfalls, applications | Verified end to end |
| Infrastructure | water transfer lines, pits and transfer routes | Blocked by missing data (not on the layer) |
| Water | casing strings, latest H-15 and W-3 as filed, in the inspector and the well report | Verified end to end |
| Water | from the protection depth down to the completed interval, the interpolated tops between | Tested |
| Water | an injection well's own letter against its permitted interval | Tested |
| Screener | structured filters, sorts, sentence to editable filters | Verified end to end |
| Screener | operator number, county, play, API, status, permit date, depth, oil, water, distance | Tested |
| Screener | filters combined with an area drawn on the ground in 3D; shown alone in 3D; CSV | Verified end to end |
| Screener | saved screens: the wells that entered and left since last marked seen | Verified end to end |
| Screener | a lease by the Commission's id, as the monthly extract files it for each bore | Verified end to end |
| Screener | a field by its number, or its first five digits for every reservoir of the field | Tested |
| Screener | a section, block or abstract round the property, on the Commission's survey drawing | Verified end to end |
| Screener | distance from a disposal well (UIC types 1 and 2), surface to surface | Tested |
| Screener | distance from a pipeline in service, any commodity or one, where the read reaches | Verified end to end |
| Stories | a demonstration story built from the scene's records | Verified end to end |
| Stories | two more from the scene's records: stacked pay, and water round the property | Verified end to end |
| Stories | a person's own: views and words, kept in the workspace, played with smooth moves | Verified end to end |
| Stories | a story's link, opening for members of the workspace alone | Verified end to end |
| Articles | drafts from permits, completions, open permits' water; checked before approval | Verified end to end |
| Notices | a sweep of followed numbers, supplies and drafted properties; each change once | Verified end to end |
| Notices | run on a schedule after each store refresh | Requires authorization (a scheduler; none set up) |
| Economics | a well's fitted months, or a new well on the type curve: three cases, sensitivity | Verified end to end |
| Economics | water supply: volume served, revenue, costs, break-evens, three demand cases | Verified end to end |
| Reports | HTML, Markdown, CSV, GeoJSON, KML, model points | Verified end to end |
| Reports | one well's report: page, Markdown, JSON, PDF; linked from the inspector | Verified end to end |
| Reports | a section's drawing (SVG), CSV, JSON: wells projected, each off-plane distance said | Verified end to end |
| Reports | production in the report: operators by P-5, groups, fits with their grade | Tested |
| Reports | the water round the property in the report: district, TWDB wells, aquifer tops, protection | Tested |
| Reports | the pipelines round the property in the report: commodities, the nearest, the crossings | Tested |
| Reports | supply leads and where the completion water comes from, in the report and its PDF | Tested |
| Reports | PDF (printed by the portal's browser), Excel workbook, production months CSV | Verified end to end |
| Reports | glTF (binary): wells by API number, perforations, surfaces, outline | Verified end to end |
| Reports | LAS | Blocked by missing data (no log curves are held) |
| Product | flag, brand, plan limits, property page action | Tested |
| Scale | county scale: every bore as overview sticks, two levels of detail | Verified end to end (software) |
| Scale | basin scale: counties within 25 miles as tiles, nearest first, in a drawing budget | Verified end to end |
| Scale | a GPU measurement of the county and basin scales | Blocked by external infrastructure (no GPU here) |
| Deployment | merge of this branch into main (pushed 2026-12-21, the water branch merged in) | Requires authorization |
| Inventory | hypothetical development corridors in a unit, at a stated or existing spacing | Verified end to end |
| Inventory | the development opportunity research report, with ten uncertainties | Tested |
| Inventory | lease and unit boundaries, regulatory spacing in the corridors | Blocked by missing data (not held) |
