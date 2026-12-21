# Progress

## 2026-12-20

- 05:25 UTC. Brief received. Branch `feature/renovo-subsurface` cut from the integration's 84583324. Audit
  (REPOSITORY_AUDIT.md): the wells store, the dossier, the drillers' reports and the raw Commission downloads are
  held; no survey stations anywhere; completion packets barred to automated retrieval.
- DrillResults' public pages read as a functional reference only (camera, layers, sections, inspector, timeline,
  stories, share links); nothing copied.
- Phase 1: units, minimum curvature (matches wellpathpy to 3e-12 ft on 300 random surveys), the local frame, the four
  geometry classes, well ids, record-built paths with checks.
- The Commission's map service read for a 6-mile box round Section 70 (robots-checked): 56 survey polygons, 322
  drawn lines (194 with an API), 193 surface locations. Section 70's polygon: 639.6 acres.
- Phase 2: the scene builder, the API behind `ACRE_SUBSURFACE`, the 3D viewer (three.js 0.160, vendored), the
  inspector, layers, filters, colouring, timeline, sections, measurement, stories, reports and exports, the property
  page's "Explore underground".
- Record errors caught rather than drawn: an impossible FracFocus TVD, a mistyped elevation, two TVD records 300 ft
  or more apart, a depth below the deepest mapped top.
- A name leak caught by the suite and closed: the dossier's P-16 record lists leases by name; only its acres are read.
- Findings for the record: eight 2023 horizontals under Section 70 missing from the dossier's Commission list; two
  the list puts on the tract pass nowhere under it.
- Tests: the suite 78 of 78; pyright 0 errors; the browser check 32 of 32 with screenshots.

- 06:16 UTC. The first milestone committed locally (b7af74ed), not pushed. The gate on it: the ETL suite's three
  inherited rules-store quote failures (corrected on the water branch); every other block passes (TEST_RESULTS.md).
- Phase 5, production and operators: `prodmonthly.py` reads an area's months from the held dump (Section 70: 571
  leases, 75,944 filed months, agreeing with the wells store's own sums); `production.py` gives each well's figures
  on its basis, four decline fits with their quality and a modelled recovery (never reserves), a modelled
  allocation among a shared lease's bores by three rules reconciled to the lease, comparable groups, type curves and
  operator profiles by P-5 number. The viewer draws a well's months and fits, colours by production, decline,
  recovery, GOR, water cut and operator number, with percentiles within groups, and has a production tab.
- Found on the way: the Commission restated 42-317-44896's months onto a lease of its own between the two dumps,
  which the store (older) does not show; a well on production before 1993 has no first months in the dump.
- Tests: the suite 104 of 104; pyright 0 errors; the browser check 39 of 39.
- Reports: production in the report (operators by P-5, groups, fits with their grade); the months CSV, an Excel
  workbook and a PDF printed by the portal's headless browser. Each fit graded weak, fair or good; weak fits are shown
  and left out of colours and group figures (Section 70: 8 good, 8 fair, 2 weak). Committed 6bed6f80.
- Phase 3, surveys: a person's directional survey as text, read, computed and checked against the records, held for
  an administrator other than the uploader; once accepted the well is class A in that workspace alone. One table,
  `subsurface_surveys`, created on bind; `surveys.ROLLBACK` removes it. Suite 130 of 130; browser check 42 of 42.
- Phase 6, land: the property card links the county research by its counts (6 collections searched, 5 findings, 6
  documents checked) and opens the property workspace for the minerals, ownership and title tabs. Caught on the way:
  the research scope's prose names the survey (a grantee's name); it is not read, and the suite now checks the name
  reaches nothing. Suite 132; browser check 43.
- 07:35 UTC. The gate on fb09f7ce: the three inherited ETL failures, every later block passing. The build report
  written (FINAL_REPORT.md, and a page with the screenshots).

- Economics (brief section 25): `economics.py` prices a well's fitted months, a new well on the area's type curve
  (a stated lateral and cost), or a water supply (the permits' demand, a stated share and rate). Every input is
  stated or a labelled example; the production-tax rates are cited; the gas-oil ratio and the lift come from the
  records and say so. Low, base and high, what moves the present value, break-evens, the base by year; refused
  for a weak fit, a shared lease, a royalty without its decimal, a curve already spent. The fit's code was split
  so the economics price exactly the forecast's months (all 1,203 bores' fits identical before and after). Suite
  160 of 160; browser check 46 of 46; pyright 0 errors.

- Formation maps (brief section 10): structure contours on every surface (drawn on the surfaces in 3D and on a map),
  the interval between two tops, and each node's distance to the nearest pick, from `GET /formations/map` and the
  Formations tab. Marching squares written here (no contouring library is installed) and checked on a plane, a
  cone, a hole and a saddle. Section 70: seven intervals, no crossing surfaces. Suite 172 of 172; browser check 49
  of 49.

- Activity articles (brief section 22): `articles.py` and the Activity tab. Around Section 70 (three miles, new since
  2025-11-08): two pads' completions (8 and 7 horizontals, April and May 2026, under one operator number) and the
  water the 11 permits of 2025 would take (32 older permits left out as likely lapsed). Facts checked before
  approval; duplicates, corrections and revisions by fingerprint; administrator approval kept in the workspace. One
  table, `subsurface_articles`, with its rollback. Suite 187 of 187; browser check 52 of 52.

- Water opportunity alerts (brief section 24): `alerts.py` and the Water tab. A saved supply's permits within its
  distance since a date, their planned laterals, the demand range at the nearby completions' intensity, the alert's
  sentences, a research priority with stated weights (infrastructure and district rules listed as not scored),
  permits marked seen, notes and a follow-up status. The operator filter is said not to apply (the held permit
  record carries no operator number). Nothing is sent. Suite 205 of 205; browser check 54 of 54.

- County scale: `county.py`, `GET /county` and the County button. Martin County's 17,445 bores as overview sticks in
  the scene's own frame (22,164 segments; 214 depths set aside as filing errors, counted with why), two levels of
  detail by camera distance; 12.7 frames a second zoomed out and 8.5 zoomed in on software rendering.

- The scene as a 3D model: `gltf.py` writes binary glTF 2.0 by hand (no library is installed): a node a well named by
  its API number, perforations, formation surfaces and the outline, in metres with Y up, the frame and the classes
  in the extras. Section 70: 823 KB, 121 nodes; the Khronos glTF validator (2.0.0-dev.3.10, in a scratch folder)
  reports no error, warning, info or hint. LAS stays blocked: no log curve is held.

- The gate on eb59ad93 (08:44 to 09:09 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21. The build report (FINAL_REPORT.md and its page) refreshed with the economics, maps, activity,
  alerts, county scale and glTF work, five new screenshots and the new counts.

- Operators statewide (brief section 20): `operators.py` builds 23,592 numbers' profiles from the held stores, held
  to the operator store (8,453 equal, none differ); the profile, comparison, bores and watchlist routes; the
  production tab's profile panel, the Operator filter, follow and compare. One table, `subsurface_operator_watch`,
  with its rollback. Suite 242 of 242; browser check 62 of 62.

- Layer reordering: up and down on each layer of the Layers panel, the formation surfaces among them; the panel's
  order is the draw order (the first drawn over the rest where they are see-through), kept in the address and saved
  views, with a way back to the default. Browser check 65 of 65.

- Notices (`notices.py`): one sweep of what a workspace follows (operator numbers, saved supplies, the properties it
  drafts articles for) keeps a notice of each change once, through the portal's provider, which sends nothing by
  default; the route, the command a scheduler would run, and the Activity tab's list. One table,
  `subsurface_notices`. Suite 253 of 253; browser check 66 of 66.

- Basin scale: the counties within 25 miles as tiles, nearest first, inside a drawing budget (8 counties, 113,281
  segments, 12.5 to 14.6 frames a second on software rendering). Development corridors (brief section 16):
  hypothetical room in a landing unit, its research report and ten uncertainties, the Inventory tab. Suite 277 of
  277; browser check 70 of 70.

- The gate on 0dd405ce (09:38 to 10:03 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.

- The build report (FINAL_REPORT.md and its page) refreshed again: operators, notices, the layer order, the basin
  and the development corridors, three new screenshots, seventeen commits, suite 277 and browser check 70.

- The screener (brief section 21): operator number, county code, play, API number, permit date, depth, oil to
  date, disclosed water, distance from the property or a point, and an area drawn on the ground in 3D; the
  screened wells alone in 3D, as CSV, and saved, with the wells that entered and left since last marked seen. A
  well without the figure a filter needs is left out, never taken as nought. One table, `subsurface_screens`,
  with its rollback. Suite 298 of 298; browser check 77 of 77.

- The gate on 43cdc71d (10:40 to 11:09 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.

- The build report (FINAL_REPORT.md and its page) refreshed a fourth time: the screener, two new screenshots,
  twenty commits, suite 298 and browser check 77.

- The screener takes a lease by the Commission's id (whole, as district and number, or as the number) and a
  field by its number or first five digits, as the monthly extract files them for each bore; rows and the CSV
  carry both, numbers only. Suite 302 of 302; browser check 78 of 78.

- The tracts round the property, by number: the 56 of the Commission's survey drawing that the property's outline
  came from (no name is held); the screener takes a section, block or abstract and gives each row its surface
  tract; a Tracts button draws them and reads the one under the cursor; the inspector gives a bore's operator,
  lease and field by number and its surface tract. Suite 310 of 310; browser check 81 of 81.

- Injection and disposal wells (`uic.py`, from the held UIC store, numbers only): each permitted interval drawn
  below the scene's ground with the unit its top and bottom lie in (inferred), a hover and an inspector, the
  Water tab's table, and the screener's distance from a disposal well. Round Section 70: four wells, two
  disposing into the San Andres. Suite 318 of 318; browser check 83 of 83.

- A person's own 3D stories (brief section 23, `stories.py`): steps of views (camera, layers and their order,
  formation tops, colouring, a selected well, the timeline) with the author's words, kept in the workspace, played
  with smooth moves, and opened by a link for members alone; two more demonstration stories from the scene's
  records. One table, `subsurface_stories`. Suite 331 of 331; browser check 85 of 85.

- One well's report (brief section 29, `well_report.py`, `GET /report/well`): its numbers, geometry, dates,
  completion, production on its basis, formations, the property round it, where its filings are and the open
  questions, as a page, Markdown, JSON or PDF, linked from the inspector. Suite 336 of 336; browser check
  86 of 86.

- Groundwater protection at each well (brief section 19, `protection.py`, `GET /protection`): the protection depth
  its letters set and its surface shoe, read against Rule 13's 200 ft; its casing strings, latest H-15 and W-3 as
  filed; and the distance down to its completed interval with the interpolated tops between: rings on each well's
  path, the inspector, the well report and the Water tab. Round Section 70: 91 letters, 65 shoes, 64 read against each
  other (24 within the 200 ft above the shoe, 39 more than 200 ft above it, 1 below it). Filed figures, never a
  finding. And a depth window in the viewer, from and to in feet with a Shallow preset (the surface to 3,000 ft at 4×
  or more), clipped both ways, the formation surfaces wholly outside it not drawn, kept in views and stories. Suite
  351 of 351; browser check 90 of 90.

- The gate on dd04b922 (12:47 to 13:10 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.

- The build report (FINAL_REPORT.md and its page) refreshed a fifth time: groundwater protection and the shallow
  view, the tracts, the injection wells and a person's story, four new screenshots, twenty-seven commits, suite 351
  and browser check 90.

- The timeline (brief section 17): a month chosen beside the slider, a step of one year (it had moved a twentieth of
  the record's span), and a period compared: from a month to the timeline's date, each well coloured by what its
  records say happened in between (permitted, drilled, plugged, or on record before it, or a new operator number on
  its lease), by event date or by the record's arrival; kept in views and stories. Operator changes are events: where
  a lease's filed months change operator number, each well on it gains the change, dated the new number's first month,
  numbers only; the inspector and the well report list a lease's numbers by month. The two demonstration stories are
  played in the browser check. A redraw of the wells no longer empties the hover and click list, which had left the
  water wells, the injection wells and the protection rings without hover or click after any selection. The timeline's
  row wraps where it runs out of width, so the legend never covers one of its controls. Suite 355 of 355; browser
  check 94 of 94.

- The county and basin overviews follow the timeline (brief section 17, a county's or a basin's development
  watched): each tile's sticks are drawn in order of the bore's year (its completion's, else its permit's) and the
  draw range stops at the timeline's year, so playing the timeline adds no work; a bore with no year is drawn only
  with every record, and the legend counts the kinds at the year and says the colours are each bore's kind today.
  Browser check 96 of 96.

- The gate on 37429023 (13:30 to 13:56 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.

- The build report (FINAL_REPORT.md and its page) refreshed a sixth time: the timeline, the period compared and the
  operator changes, the overviews drawn to the timeline's year, a new screenshot of the period, thirty commits,
  suite 355 and browser check 96.

- A well's path by tract in plan (brief section 12, lateral footage by tract; `GET /footage`): the tracts of the
  Commission's survey drawing the path crosses, by number, with the plan length inside each and the part the
  completion's perforated interval covers, in the inspector and the well report, each figure said by the well's
  geometry class: on a surveyed path, approximate on a path built from the records, planned on a permitted path never
  drilled, none for a well of locations only. A research figure: not an allocation, a unit share or a royalty
  entitlement, and the drawing is not a title survey. Suite 358 of 358; browser check 97 of 97.

- Cross-sections (brief section 11): a section along a line drawn on the ground with two clicks or at any azimuth,
  besides north-south, east-west and the selected lateral; the plane moved across; kept in views and stories. Its
  export (`GET /xsection`, `xsection.py`): the wells within the corridor clipped to it and projected onto the plane,
  each labelled with its distance off it, their perforated parts and landings, the interpolated tops along the line,
  the survey drawing's tract lines (not ownership) and the property's stretch; a drawing (SVG, narrowed to the
  viewer's depth window), CSV and JSON. A research and screening drawing, never a design or an anti-collision study.
  Ownership boundaries are not held. Suite 367 of 367; browser check 99 of 99.

- Where a picked point lies (brief section 11: depth below surface, elevation relative to sea level, distance to
  property boundaries, formation thickness; `GET /point`, `measure.place`): the measure tool says, for each point
  picked, its depth below the scene's ground and below its well's filed ground, its elevation, inside or outside the
  property and the distance in plan to its edge, the survey drawing's tract by number, and the unit it falls in by the
  interpolated tops with that unit's thickness there (an isopach, not a measured thickness), with what these are not.
  Suite 370 of 370; browser check 100 of 100.

- Production colouring (brief section 14): gas to date, in the first twelve months and in the timeline's month, a
  well's own, gas-well and casinghead gas together and unknown when either part is; and the highest- and
  lowest-performing wells kept alone, the top or bottom quarter or tenth by the colouring's percentile within its
  comparison group, the wells without a value hidden and said so, kept in views and stories. A view or step coloured
  by a month now loads the months it needs. Suite 372 of 372; browser check 101 of 101.

- The gate on b75285e9 (14:44 to 15:08 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.

- The build report (FINAL_REPORT.md and its page) refreshed a seventh time: the cross-sections and their export,
  where a point lies, footage by tract, gas colouring and the top or bottom kept alone, a new image of a section,
  thirty-five commits, suite 372 and browser check 101.

- Oilfield water by landing unit and operator number, and pads (brief section 18): the reported intensity again for
  each landing unit and each operator number of record in the month of the job, and pads read from surface locations
  within 300 ft (an inference, not a pad record), each with its drilled wells' reported water and its permits'
  estimated demand. Round Section 70: twelve pads of two to eight wells, 59 of the 64 horizontals, the same at any
  distance from 100 to 500 ft. Suite 373 of 373; browser check 102 of 102.

- Aquifer tops in 3D (brief section 19; `GET /aquifers`, `aquifers.py`): TWDB's BRACS stratigraphic picks at the
  wells within 15 miles, each turned to an elevation from its own land surface and interpolated like the formation
  tops, with leave-one-out error. Round Section 70: the Upper and Lower Dockum's tops and the Dockum's base from 29
  wells, 78, 344 and 1,282 ft below the scene's ground at its centre, within 42 to 49 ft. A layer in the viewer, and a
  Water tab section setting the Dockum's base beside the protection depths, never a finding. Suite 376 of 376; browser
  check 104 of 104.

- Groundwater observations (brief section 19; `GET /groundwater`, `groundwater.py`): the water wells TWDB's
  Groundwater Database holds round the property, cut from the held GWDB tables into a committed extract with the zip's
  hash (346 wells within 15 miles, 6,928 readings, 269 samples). Each well's levels over the years and its change from
  usable readings, the change across wells read in both years, and its latest samples of six analytes with their
  dates, a less-than kept as a limit. Round Section 70 within 10 miles: 85 wells; at the 20 read in both 2016 and 2026
  the water stood a median 3.4 ft deeper; the latest total dissolved solids 12 fresh, 23 slightly and 4 moderately
  saline. A layer in the viewer, and a Water tab section with a hydrograph and every reading as CSV; never the
  property's water, a supply, or a connection with any oil or gas well. Suite 381 of 381; browser check 106 of 106.

- Groundwater districts (brief section 19; `GET /districts`, `districts.py`): the districts whose polygons reach
  within 20 miles on TCEQ's layer, the one holding the property first, each with its nearest edge and its boundary
  drawn on the ground in the scene's frame, under the county and basin overviews. Section 70 lies wholly in Permian
  Basin UWCD; Mesa UWCD begins 6.5 miles north. A layer, and a Water tab section with the layer's vintage; a drawing,
  not a survey, and never a place freed of rules. Suite 384 of 384; browser check 108 of 108.

- The gate on b11a54c1 (16:05 to 16:27 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.

- The build report (FINAL_REPORT.md and its page) refreshed an eighth time: the area's completion water by landing
  unit and operator number with its pads, the aquifer tops, the groundwater observations and the groundwater
  districts; a new image of the Water tab's groundwater section; the counts brought to this commit, and section 11's
  test counts, which had been left at an earlier run, corrected.

- Each surface shoe beside the deepest water well (brief section 19; `protection.py`): the deepest water well within
  a mile of each well's surface location, from the drillers' reports and TWDB's database, and how far the shoe lies
  below its reported depth. Round Section 70: 52 of the 65 wells with a shoe have one, the shoe a median 1,299 ft
  below it, none reaching below a shoe. In the Water tab's protection section; reported depths side by side, never a
  finding about a well's casing, cement or integrity. Suite 386 of 386; browser check 109 of 109.

- The water round the property in the property report (brief section 29; `report.water_lines`): the district on
  TCEQ's layer, TWDB's water wells with the change at the wells read in both years and the latest salinity classes,
  the Dockum's base from the BRACS picks, and the protection figures with the shoes beside the water wells, one
  sentence each, each said as what it is; in the Markdown, the page and the PDF. Suite 387 of 387; browser check 109
  of 109.

- The supply's groundwater district in each water alert (`alerts.evaluate`, `districts.at_point`): the district on
  TCEQ's layer that holds the saved supply location, said in the alert's notes beside the priority and never scored,
  or that it lies outside every district, where the Commission's and TCEQ's rules still apply. Suite 388 of 388;
  browser check 109 of 109.

- The build report refreshed a ninth time: each surface shoe beside the deepest water well, the water round the
  property in the property report and the supply's district beside each alert; the counts brought to 7c3f5580 (suite
  388, browser check 109).

- Pipelines round the property (brief sections 18, 20 and 21; `pipelines.py`): the Commission's map-service layer 13
  read for the 6-mile box round Section 70 under robots.txt (340 lines; no operator, contact or system name asked
  for; a commodity, system type or status kept only where every word is a known one). Drawn on the ground by
  commodity, abandoned lines dashed, each with a tip. The Water tab: in the square 2.9 mi each way from the centre,
  303 lines and 170 mi of line, 265 in service; the nearest in service of each commodity (gas and crude lines cross
  the property; a highly volatile liquid line lies 2.2 mi SE); the 10 lines that cross the property's drawing; the
  10 operator numbers, each the operator index holds opening its profile. The screener's distance from a pipeline in
  service, of any commodity or one, a well too near the read's edge left out and said; the report's pipelines
  section; the nearest lines beside each alert, unscored. Suite 397 of 397; browser check 113 of 113.

- The gate on 9451d3e8 (18:40 to 19:02 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.
- The build report refreshed a tenth time: the pipelines round the property, with two figures; the counts brought to
  9451d3e8 (suite 397, browser check 113).

- Supply leads near planned activity (brief section 18; `supply.py`, `GET /supply`): the 56 tracts of the survey
  drawing round Section 70, by number, each with the horizontal permits within 6 mi of its centre and their demand
  range (the alerts' construction), the TWDB wells within 2 mi, the drillers' reports within 1 mi, its district and
  the nearest pipeline in service; sorted by the planned demand near each and never scored; five questions and five
  things to verify with every lead; the property's own tract always shown. The Water tab's section and CSV. Suite
  400 of 400; browser check 114 of 114.

- The gate on 6c11f26b (19:23 to 19:43 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.

- Where the completion water comes from (brief section 18; `sources.py`, `GET /sources`): what FracFocus 4.0 water-
  source tables file, weighted by each job's water, for Martin County by year and within 6 mi of Section 70 (2025:
  387 of 656 jobs filing a table, 67.1% produced water, 32.0% groundwater under 1,000 TDS), jobs filing none counted
  apart as unknown; the planned demand within 6 mi set out in that mix as a labelled estimate; and the water sources
  round the property kept apart and by number only: drillers' reports for rig and fracking supply, disposal reported
  through TexNet, wastewater outfalls with their reported discharge, produced-water discharge applications and
  University Lands' published charge. The Water tab's section, its CSV and JSON. Suite 405 of 405; browser check 115
  of 115.

- The gate on dd475ce5 (19:54 to 20:17 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.
- The build report refreshed an eleventh time: the supply leads near planned activity and where the completion
  water comes from, with two figures; the counts brought to dd475ce5 (suite 405, browser check 115).

- The property report (Markdown, HTML and its PDF) carries the supply leads near planned activity, the five with the
  most planned demand near them and the property's own, and where the completion water comes from in plain
  sentences: the filed mix, the planned split said as an estimate, and the sources round the property. Where a
  county files no table, or nothing is held nearby, the section says so and makes nothing up: no share, split, well
  count or zero; near a city the outfall table stops at the nearest ten. Suite 407 of 407.

- Water sources as filed, by operator number (brief sections 18 and 20): the operator build joins each number's
  bores to FracFocus by API and keeps the filed water-source mix of their jobs, each table weighed by its job's
  water (1,149 numbers with jobs, 346 with a table); the operator card says it beside the fluid systems, with what
  it is not, and the comparison adds the jobs filing a table and the produced-water share. The rebuilt profiles
  differ from the last build only by the new field. Suite 408 of 408; browser check 116 of 116.

- The gate on 1ba3156b (20:46 to 21:06 UTC): the three inherited ETL failures and nothing else; every later block
  passed, 21 of 21.
- The build report refreshed a twelfth time: the property report's supply leads and water sources, and each
  operator number's water sources as filed; the counts brought to 1ba3156b (suite 408, browser check 116).

- The operator numbers on the county's bores by what their jobs filed (brief sections 18, 20 and 24): in the Water
  tab's sources section, the numbers with FracFocus jobs since the county's first filed table, each with its jobs,
  the tables filed, the tabled water, the produced-water and under-1,000 TDS shares and its active bores in the
  county, linked to its profile (Martin County: 22 numbers, 15 with a table). A number may not have completed a bore
  it operates now; a share is not what it will buy. Suite 409 of 409; browser check 117 of 117.

- The water branch merged in (24963afd: its 93 commits since 5327d2ec, a clean merge) and the branch pushed on
  Ethan's go-ahead of 2026-12-21: `platform/checks.sh` ran in full on 24963afd, 00:36 to 00:56 UTC, and every check
  passed, the three ETL failures this branch had inherited cleared by the merge. The water branch's od20 went to
  main as #353 (smoke passed; merged with a merge commit, 6df90e61).

## Next

See MASTER_PLAN.md, "Next, in order".
