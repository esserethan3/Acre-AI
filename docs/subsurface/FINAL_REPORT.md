# Renovo Subsurface: the build report

Written 2026-12-21 (UTC) for Ethan, from this machine's runs; branch `feature/renovo-subsurface`, pushed on
2026-12-21 with the water branch merged in, not merged into main. A page with the screenshots is kept beside the
session; every figure here is also in the other documents of `docs/subsurface/`, with its source.

## In brief

A working 3D subsurface viewer runs on real Martin County records and says what it does not know. Section 70, Block
B, Abstract 346: 112 well bores, the formations they cut, their production on its reporting basis, the water around
them and the land research behind the tract, in one scene that marks every estimate as one. No survey station is
held, so no well is drawn as surveyed until a person supplies one and it is reviewed.

Waiting on Ethan:

1. Merge: the branch is pushed with the water branch merged in and every check passing; a pull request into main
waits on Ethan's go-ahead.
2. Surveys: class A needs operators' or a licensed vendor's surveys; the upload and review path is built and
waiting.

Key figures:

- 112: well bores within 1.5 miles of Section 70, every one from the Commission's records.
- 0 of 112: drawn as surveyed: no survey stations are held, and none is invented.
- 18: paths under the property; 15 drilled horizontals and 3 permits.
- 75,944: filed production months for 571 leases; 210 of the 211 bores that can be checked match the wells store's
sums exactly.
- 8: formation surfaces from 1,501 filed tops, cross-validated to 17 to 57 ft.
- 11: horizontal permits within 3 miles with no completion on file; at the area's disclosed intensity about 7.8
million barrels of completion water, an estimate.
- 17,445: bores of Martin County drawn at county scale, 214 filed depths set aside as filing errors.
- 23,592: operator numbers profiled statewide; all 8,453 with twelve months reported agree with the operator store,
none differs.
- 91 / 65: wells round Section 70 with a protection letter / a surface shoe on file; 64 read against each other
under Rule 13's 200 ft, filed figures and never a finding.
- 85 / 3.4 ft: TWDB water wells within 10 miles of Section 70 / the median the water stood deeper at the 20 of them
read in both 2016 and 2026: measurements at those wells, never the property's water.
- 409 / 117: suite and browser checks passing, and every check of the repository on the pushed branch.

## 1. What existed before: strong records, no subsurface view

Acre-AI had a FastAPI portal with sessions, workspaces, plans and roles; a statewide wells store (oil-wells-12,
built 2026-11-17) from the Commission's Full Wellbore file, its production dump, its horizontal permits and the
FracFocus registry: 1,214,063 well bores, 149,998 horizontal, production summaries to 2026-08; TWDB's drillers'
reports; 2D maps; and, on the integration branch, the Martin County dossier for Section 70 with its property
workspace (minerals, ownership, title and water tabs) and its reports.

Renovo, imported earlier, holds PostGIS schemas for laterals, allocations, permits and production. It cannot run on
this machine (no PostGIS), and nothing here depends on it.

There was no 3D view, no survey station anywhere, no use of monthly production, and no formation surfaces.

## 2. What was implemented: a working 3D subsurface product, behind a flag

Phases 0 to 2: the audit and plan; minimum curvature (agreeing with wellpathpy to 2.7e-12 ft on 300 random surveys);
four geometry classes; paths built from records with their checks; the 3D viewer (three.js 0.160, vendored) with
inspector, layers, filters, colouring, timeline, sections, measurement, stories, sharing and saved views; the Martin
County scene; the property page's "Explore underground".

Phase 3: a person's directional survey, read from text, computed, checked against the records and reviewed by an
administrator other than the uploader before the well is drawn as surveyed, in that workspace alone.

Phase 4: a formation crosswalk, filed tops as picks, interpolated surfaces with cross-validation, landing benches as
inferences, cross-sections and measurements.

Phase 5: monthly production from the held dump on each well's basis; first months, peak, GOR, shut-ins, water cut
from tests, per-foot figures; four decline curves graded by fit; a modelled allocation of shared leases by three
rules; comparable groups, type curves and operator profiles by Commission number.

Phases 6 to 9: property relations and footage under the tract, P-16 acreage, the county research linked by its
counts; completion water and drillers' wells; the screener and a sentence-to-filters reader; reports in HTML,
Markdown, PDF and Excel; CSV, GeoJSON, KML, model points and monthly exports; plan limits.

Since the first report: economics on a well's fitted curve or a type curve, every input stated, a labelled example
or statute (low, base and high cases, IRR, payout, break-even prices and a sensitivity tornado), and water-supply
scenarios; structure contours, isopachs and pick coverage from the formation surfaces; activity articles drafted
from new permits and completions, every figure worked out again before an administrator approves one, nothing
published; water opportunity alerts from new permits near a saved supply location; every bore of the county at once,
with two levels of detail; and a glTF export of the property scene, which the Khronos validator passes with no
errors or warnings.

Then: every operator number statewide (23,592), built from the held stores with each filed month credited to the
number that filed it, and held to the operator store (8,453 equal, none differs); a profile, two compared, a
number's wells isolated in 3D, a watchlist with what each refresh adds; notices of what the records add for a
workspace, kept once and sent nowhere by default; the Layers panel's order as the draw order; the basin: the
counties within 25 miles as tiles, nearest first, inside a drawing budget; and development corridors (brief section
16): hypothetical room in a landing unit at a stated spacing, never a drilling design, with a research report.

Then the screener (brief section 21): an operator's number, the county code, play, API number, status, permit and
completion dates, depth, oil to date on its basis, disclosed water, distance from the property or a point, and an
area drawn on the ground in 3D; the screened wells alone in 3D, a CSV of numbers and codes, and saved screens that
list the wells that entered and left since last marked seen. A well without the figure a filter needs is left out,
never taken as nought.

Since: lease and field numbers in the screener; the tracts round the property by section, block and abstract (the
survey drawing, numbers only); the injection and disposal wells (UIC) with their permitted intervals in 3D; a
person's own 3D stories, kept in the workspace and opened by a link (brief section 23); one well's report as a page,
Markdown, JSON or PDF (brief section 29); and groundwater protection at each well (brief section 19): the protection
depth its letters set and its surface shoe read against Rule 13's 200 ft, its casing strings, latest H-15 and W-3 as
filed, and the distance down to its completed interval, with a depth window and a shallow view (the surface to 3,000
ft at 4x) that leaves deeper surfaces undrawn. Filed figures side by side, never a finding about a well.

Then the timeline (brief section 17): a month to go to, a step of one year, and a period compared, each well
coloured by what its records say happened between two dates, by event date or by the record's arrival; operator
changes as events, where a lease's filed months change operator number (173 round Section 70, numbers only), listed
by the inspector and the well report; and the county and basin overviews drawn to the timeline's year, so a county's
or a basin's development can be watched. A redraw of the wells had left the water wells, injection wells and rings
without hover or click; it no longer does.

Then the cross-sections and measurements (brief section 11): a section along a line drawn on the ground with two
clicks or at any azimuth, the plane moved across, kept in views and stories, and exported as a drawing (SVG), CSV
and JSON, each well clipped to the corridor and projected with its distance off the plane said; where a picked point
lies (its depth below the ground and its elevation, inside or outside the property and the distance to its edge, the
tract by number, the unit by the interpolated tops and that unit's thickness there); a well's path by tract in plan
with its perforated part, each figure said by the path's class (brief section 12, lateral footage by tract), a
research figure and never an allocation; and colour by gas, with the highest- or lowest-performing wells kept alone
by the colouring's percentile (brief section 14).

Then the water (brief sections 18 and 19): the area's completion water by landing unit and by the operator number of
record in the job's month, and pads read from surface locations (twelve round Section 70, of two to eight wells);
aquifer tops in 3D from TWDB's BRACS picks at 29 wells, interpolated with their cross-validated error, the Dockum's
base set beside the protection depths; the water wells TWDB's Groundwater Database holds round the property, each
with its water levels over the years and its latest samples of six analytes, a less-than kept as a limit, with the
change at the wells read in both years (at the 20 read in both 2016 and 2026 the water stood a median 3.4 ft deeper)
and every reading as CSV; and the groundwater districts on TCEQ's layer, their boundaries drawn on the ground under
the county and basin overviews (Section 70 lies wholly in Permian Basin UWCD; Mesa UWCD begins 6.5 miles north).
Each says what it is not: never the property's water, a supply, a connection between wells, or a place freed of
rules. Since: each surface shoe beside the deepest water well within a mile of the well (52 of the 65 with a shoe
have one, the shoe a median 1,299 ft below it, none reaching below a shoe: reported depths side by side, never a
finding about a well); the water round the property in the property report and its PDF, one sentence each from the
module that holds it; and the supply's district named beside each water alert, never scored. Then the Commission's
pipelines round the property, read from its map layer for the 6-mile box without any operator, contact or system
name: drawn on the ground by commodity, the nearest line in service of each (gas and crude lines cross Section 70;
an interstate highly volatile liquid line lies 2.25 mi SE), the 10 lines crossing the property's drawing by T-4
permit and P-5 number, a screen's distance from a line in service, a section in the property report, and the nearest
lines beside each alert, never scored. A map-scale drawing, not a survey or a locate; no water line is on the layer,
and nearness is not capacity or a right to connect. Then supply leads near planned activity: the 56 tracts of the
survey drawing round Section 70 by number, each with the horizontal permits within 6 mi of its centre and the demand
they would carry, its TWDB wells and drillers' reports, its district and the nearest pipeline in service, sorted by
that demand and never scored, with five questions and five things to verify for every lead. And where the completion
water comes from: FracFocus 4.0's water-source tables, weighted by each job's water, show Martin County's 2025 jobs
filing a table took 67.1% produced water and 32.0% groundwater under 1,000 TDS (387 of 656 filed one; the rest are
said as unknown, never as fresh); near Section 70 the tables since 2017 come to 52.1% groundwater under 1,000 TDS
and 47.9% produced water. The planned demand within 6 mi is set out in the 2025 mix as an estimate, and the sources
round the property are kept apart: 376 drillers' reports for rig and fracking supply within 5 mi, 14 disposal wells
within 5 mi reporting through TexNet (43,790,625 bbl from August 2025 to July 2026), two outfalls within 25 mi with
their reported discharge, one pending produced-water discharge application and University Lands' published charge.
None is a supply, a price paid or water available. Since: the property report and its PDF carry the supply leads and
where the completion water comes from, and say nothing they do not hold where a county files no table (near Austin
no share, split or well count is made up, and the outfall table stops at the nearest ten). And each operator
number's water sources as filed: the operator build joins each number's bores to FracFocus by API, so 1,149 numbers
carry the filed mix of their bores' jobs, 346 of them with at least one table (the largest, 1,499 tables of 6,967
jobs, 60.3% produced water); the operator card says it with what it is not, and the comparison sets two numbers'
produced-water shares side by side, empty where no table is filed. A number may not have completed a bore it
operates now. And the operator numbers on the county's bores by what their jobs filed, in the Water tab: 22 in
Martin County with FracFocus jobs since 2017, 15 with a table, some putting most of their tabled water down as fresh
groundwater and others all as produced water, each linked to its profile; numbers only, and a share is not what a
number will buy.

## 3. What was reused rather than rebuilt

The integration's adapters (property ids, the dossier, appraisal outlines); `robotsrule.py` for every fetch; the
wells store as built; the production rules of `oil_sources.py` (filed months only, lease keys), so the monthly
extract agrees with the store; the portal's sessions, roles, static serving, fonts and its headless browser for
PDFs; openpyxl, pyproj, numpy and scipy, already pinned in requirements.txt.

## 4. What is new

`platform/subsurface/`: 40 Python modules with the suite (scene, trajectory, mincurve, formations, measure,
production, prodmonthly, economics, articles, alerts, county, basin, gltf, operators, notices, inventory, surveys,
report, screen, water, rrcgis, uic, stories, well_report, protection, xsection, aquifers, groundwater, districts,
pipelines, supply, sources, api and the rest); about 22,000 lines with the viewer and its browser check. The viewer:
`platform/portal/static/subsurface.{html,css,js}`. Vendored three.js. Data:
`data/subsurface/rrcgis/martin-sec70.json`, `data/subsurface/production/martin-sec70.json.gz` (419 KB) and
`data/subsurface/groundwater/martin-sec70.json.gz` (75 KB). `data/subsurface/operators/` (the operator profiles and
each county's bores by number, 6.1 MB). Seven portal tables: `subsurface_surveys`, `subsurface_articles`,
`subsurface_water_alerts`, `subsurface_operator_watch`, `subsurface_notices`, `subsurface_screens` and
`subsurface_stories`. Eighteen documents and this report in `docs/subsurface/`.

Fifty-five commits of this work on `feature/renovo-subsurface` (b7af74ed to 302230ab): 333 files (257 of them the
operator profiles data), about 26,500 lines added; then the water branch merged in (24963afd) and the branch pushed
on 2026-12-21; this report's own commit follows. Existing files touched: the portal's mount of the module
(`app.py`), one line of `checks.sh`, and the property page's link to the viewer (`property.html`, `property.js`): 26
lines in all.

## 5. What data is available

Statewide: the wells store above; any place in Texas opens as a scene by its coordinates.

Section 70 (1.5 miles): 112 bores (98 class B, 7 class C, 7 class D); 64 horizontal; 56 survey polygons, 322 drawn
lines (194 matched to an API, within 0 to 10 ft of the store's ends) and 193 surface locations from the Commission's
map service; 27 drillers' water wells; the dossier: the roll's 625.0 acres over four accounts against the parcel
drawing's 638.1, a 13.1-acre difference, and the survey polygon's 639.6.

Production: 571 leases, 515 with months, 75,944 filed months from 1993-01 to 2026-09; against the store's own sums
through 2026-08, 210 bores identical, one within 1 per cent, none apart. 98 of the 112 bores have months held: 30 on
a lease of their own, 68 on shared leases.

Martin County at county scale: 17,445 bores from the wells store (5,923 horizontal, 4,401 other, 4,214 plugged, 891
permitted, 2,016 locations only); 214 filed depths are set aside as filing errors and 47 elevations far from the
county's median are drawn at it, each counted.

Operators statewide: 23,592 numbers with months or bores; 8,257 current; 722,254 bores linked to a lease or gas
well, 583,928 with a number of record now; 741,675 changes of the number of record on file.

Groundwater round Section 70: TWDB's Groundwater Database (the nightly zip of 2026-12-12) holds 346 water wells
within 15 miles, with 6,928 water-level readings at 240 of them and 269 samples at 180, cut into a 75 KB extract
with the zip's hash; TWDB's BRACS release of 2026-10-28 gives picks at 29 wells within 15 miles; TCEQ's district
layer (read 2026-11-06) puts the property in Permian Basin UWCD.

Completion water's sources: FracFocus 4.0 water-source tables on 11,935 of the 122,084 Texas jobs in the held
registry download (1,028 in Martin County, 933 of them from 2024 on); a job without a table is unknown. Round the
property the stores the parcel lines read: TWDB drillers' reports for rig and fracking supply, TexNet's reported
disposal, TCEQ's mapped outfalls with EPA's discharge monitoring reports, TCEQ's pending produced-water discharge
applications and University Lands' published schedule.

## 6. Directional survey coverage: none held, by rule, with a reviewed way in

The Commission files surveys inside completion packets whose site bars automated retrieval; nothing here reads them,
and no survey is invented. Every drilled path is a construction from records (class B), with its estimated parts
named and checked: measured depth at the bottom-hole spot within -298 to +221 ft of the deepest casing shoe;
laterals within -231 to +325 ft of the perforated length; solved build rates of 6.6 to 12.1 degrees per 100 ft.

A survey a person holds is uploaded as text, computed, checked and, once an administrator other than the uploader
accepts it, drawn as class A in that workspace.

## 7. Geological coverage: eight surfaces from operators' filed tops

San Andres, Clear Fork, Spraberry, Lower Spraberry, Dean, Wolfcamp, Strawn and Mississippian, from 1,501 tops filed
on 365 wells within 4 miles, interpolated with leave-one-out errors of 17 to 57 ft, outliers set aside. Landing
benches are read against them and said to be inferences: Wolfcamp 30, Lower Spraberry 13, Dean 8, Spraberry 4.
Anywhere with six or more read tops a unit in the 8-mile box gets surfaces.

## 8. What works on actual records

Locations, depths, perforations and casing; the Commission's drawn lines as a check; the survey polygon and acreage;
production months, GOR and shut-ins as reported; water cut from filed tests; completion water from FracFocus;
drillers' water wells; event dates and the dates records reached the Commission; operator numbers. Two findings came
from them: eight 2023 horizontals pass about 5,340 ft under the section but are missing from the dossier's
Commission list, and two it puts on the tract pass nowhere under it.

## 9. What depends on estimates, and says so

Class B paths (kickoff, curve and lateral course); landing benches; footage under the property (on the constructed
path, never an allocation); the allocation of a shared lease (three rules, their spread shown); decline curves and
modelled recovery (graded fits; never reserves); water demand estimates and their split in a year's filed source mix
(an illustration, never a forecast or a purchase).

## 10. What remains blocked

Class A for every well (retrieval barred; needs operators' or a licensed vendor's surveys). Reading scanned
documents (OCR declined). Produced water volumes (not in Texas production reports). Terrain (no elevation model
held). Renovo's own tables (no PostGIS). LAS export (no well logs are held). Leases and units in 3D (the Martin
County title work is paused). Infrastructure scored in the alerts' priority (the Commission's pipelines are listed
beside each alert, unscored until a source is agreed; pits, transfer routes and water lines are not held). Corporate
relationships between operator numbers (no record links two). Lease and unit boundaries for the corridors (not
held). A scheduler for the builds and notices, and pushing and deploying (authorization).

## 11. Tests: what passed and what failed

Passed: the subsurface suite, 409 of 409; the browser check, 117 of 117 against a running portal with software
WebGL; pyright, 0 errors; the independent minimum-curvature cross-check; the production extract's reconciliation;
every later block of the repository's gate (golden parcels, presentation, app smoke, engine regression, portal,
tenancy, integration, subsurface, portal browser smoke, and the rest); the Khronos glTF validator on the scene's
export: no errors, warnings, notes or hints.

Failed: none on the pushed branch. Before the merge, 3 checks of the ETL suite failed, all one kind: the water rules
store quoted four passages (Rolling Plains GCD, Pineywoods GCD) that the rulebooks now held on this machine no
longer bear; the water branch had corrected all four, and with it merged in they pass. The full checks on the pushed
branch (24963afd, 2026-12-21 00:36 to 00:56 UTC) passed: every block, the ETL suite included.

## 12. External resources needed

Directional surveys from operators or a licensed vendor; a GPU workstation to measure rendering (only software
rendering was available: the property scene at 9 to 13 frames a second, the county's 17,445 bores at 12.7 zoomed out
and 8.5 close in, the basin's 113,281 segments at 12.5 to 14.6); well logs, for LAS; an elevation model, if a source
is agreed; a PostGIS instance for Renovo; a hosting environment; the go-ahead to push.

## 13. Launching it locally

`ACRE_INTEGRATION=on ACRE_SUBSURFACE=on ACRE_PORTAL_DB=/tmp/portal.sqlite3 ACRE_DEMO_PASSWORD=... python3
platform/portal/app.py --port 8411`, sign in with the demo account, and open `/subsurface?pid=tx:48317:a346:bB:s70`.
DEPLOYMENT.md has the details.

## 14. Demonstrating Martin County

Open the scene; select a horizontal under the section (its class, checks, landing and production); turn on the
formation surfaces; cut a section along its lateral; replay the timeline to 2015 and forward; colour by first twelve
months a 1,000 ft within each landing unit; open the production tab; open the report and its PDF; open the property
workspace from the property card for the county's land research. Then the newer tabs: Economics (a well's or the
type curve's scenarios), the Formations tab's maps, Activity (generate drafts, check one, approve it as an
administrator, check the notices), the Water tab's alerts, groundwater wells and districts, an operator's profile
from the Production tab, the Inventory tab's corridors, and the County and Basin buttons.

## 15. Expanding to more counties

`rrcgis.py --name <area> --lat .. --lon .. --miles 3` reads an area's survey polygons and drawn lines under
robots.txt; `prodmonthly.py` reads its production months from the held dump in two minutes; a property opens where a
dossier exists, and any place opens by coordinates.

## 16. Operating the data pipelines

The wells store is rebuilt from the Commission's downloads by `platform/bulk/build_oil_wells.py`; the monthly
extract is re-run when a newer production dump is held; map-service reads are small, recorded and never retried on a
refusal. Formation surfaces and scenes are computed on request and cached 15 minutes. After a store is rebuilt,
`operators.py --build` (about three minutes) and `notices.py --db` bring the operator profiles and each workspace's
notices up to date; a scheduler may run them, none is set up, and nothing is sent by default.

## 17. Deploying

Set `ACRE_SUBSURFACE=on` where the portal runs; the module creates its six tables if missing; unset the flag to roll
back, and run the `ROLLBACK` of `surveys`, `articles`, `alerts`, `operators`, `notices` or `screen` to drop what
people saved there too. `SUBSURFACE_BRAND`, `SUBSURFACE_TAGLINE` and `SUBSURFACE_PLANS` set the name and who has it.

## 18. What commercialization requires

Licensed survey data for class A coverage; basin-scale performance (several counties at once by tile and view;
county scale is built but measured only on a software renderer) measured on real GPUs; a hosted, monitored
environment with refresh automation; legal review of data licences and of the disclaimers (not a title opinion, not
reserves, not an engineering design, not certified economics); an editor for the activity drafts before anything is
published; a security review; and customer pilots. The evidence today is a single-machine demonstration: it is not
described as production-ready.

## The feature matrix

See FEATURE_MATRIX.md, which this report counts: 83 of 114 verified end to end, 20 tested or implemented, 1 not
started, 10 blocked or awaiting authorization.

## Remaining work, in order

1. A pull request and its merge: The branch is pushed (24963afd, the water branch merged in, every check passing); a
pull request into main and its merge wait on Ethan's go-ahead, then CI.
2. Surveys for the wells that matter: Operators' or a vendor's surveys for the 15 drilled horizontals under Section
70, uploaded and reviewed, so the section's own wells are class A.
3. A GPU measurement: The county and basin scales measured on real graphics hardware; only a software renderer was
available here.
4. Leases and units in 3D: From mapped instruments, with depth limits where the instruments state them, once the
Martin County title work resumes.
5. A scheduler for the builds and notices: operators.py --build and notices.py after each store refresh; both exist,
and setting one up is a deployment decision.
6. Infrastructure in the alerts: The Commission's pipelines, listed beside each alert now, scored in the priority
once a source is agreed; pits and transfer routes once a layer of them is held.
7. Another place's pipelines: pipelines.py reads the Commission's layer for any place under robots.txt; the
screener's distance from a pipeline works wherever a read is held.
8. Reuse authorisations: TCEQ does not publish who holds a Chapter 210 reuse authorisation; with a register of them,
the outfalls round a property could be read against it. None is held, so none is shown.

## Screenshots

Taken by the browser check (headless Chromium, software WebGL, a throwaway database): A Wolfcamp horizontal
selected: class B, its estimated parts named, its checks against the records it did not use, and the formation tops
it lands among. A cross-section along the selected lateral, the corridor clipped from the scene. The timeline at
2015: only what had been drilled or permitted by then. Wells coloured by their first twelve months a 1,000 completed
ft, a well's own production only; shared leases stay grey unless the modelled allocation is asked for. A well on its
own lease: its months, four fitted decline curves (dashed, modelled), and the completion and first-production marks.
A well on a shared lease: the lease's months, and this well's share drawn as a model with the spread of three
allocation rules. The production tab: comparable groups by landing unit, the type curve with P90 to P10, and
operators by Commission number. The water tab: completion water intensity from FracFocus disclosures by year, what a
10,000 ft lateral would take at it (an estimate), and the drillers' water wells in the scene. Economics for a new
10,000 ft lateral on the Wolfcamp type curve: every input shown and the prices and costs a labelled example until a
person states their own; low, base and high cases, payout, break-even prices and the cumulative cash. Never called
verified. An isopach, Wolfcamp to Strawn: the difference of two interpolated surfaces, contoured, with the picks it
rests on, the property's square and an error indication. Where surfaces cross, the node is left empty and counted.
Activity: a draft from the records, approved only after every figure was worked out again from the current records.
Each fact says how it was worked out; nothing is published. A water opportunity alert: horizontal permits near a
stated supply location, their demand from the disclosed completions' intensity, and a research priority from stated
weights, not a valuation. County scale: Martin County's 17,445 bores as overview sticks; zoomed out only the
horizontals and permits are drawn. Basin scale: 8 counties round the property, a tile each, read nearest first:
113,281 stick segments. An operator number's profile, statewide: standing, its P-5 code, production credited month
by month to the number that filed it, its bores' own figures; isolate, follow or compare. Numbers only. The
screener: an area of about 826 acres drawn on the ground in 3D holds 30 wells. Every filter is a field the records
hold; a well without the figure is left out, never taken as nought; operators are numbers. The 30 screened wells
alone in 3D under the drawn area; the legend counts only what is shown (26 approximate, 4 permitted). The shallow
view: the surface to 3,000 ft at 4x exaggeration, the formation surfaces below it not drawn; each well's protection
depth from its letters (blue) and its surface shoe from the casing store (amber) as rings on its own path. Filed
figures side by side, never a finding about a well. The period compared, January 2022 to the latest record: each
well coloured by what its records say happened in between (drilled, permitted, plugged, a new operator number on its
lease, or on record before it), counted in the legend, by event date or by the record's arrival. A cross-section
exported from a line drawn on the ground, north to south through the property with a 1,000 ft corridor, drawn from
7,000 to 10,000 ft below the scene's ground at 4.6x: each well's part in the corridor projected onto the plane and
labelled with the farthest it lies off it, perforated parts in red, landings, the interpolated tops with their
cross-validated error, the survey drawing's tracts above and the property's stretch in green. A research drawing,
never a design. The same line in 3D: drawn on the ground between its two ends, the scene clipped to the 1,000 ft
corridor and turned to face it. Gas to date, gas-well and casinghead together and a well's own, with only the top
quarter kept: 8 of the 30 wells with a value, by the percentile in the whole scene; the 82 without a value hidden
and said so on the legend. The Water tab's groundwater observations from TWDB's Groundwater Database: 85 water wells
within 10 miles, the change in depth to water at the wells read in both years of each span (each well's first usable
reading of the year), a hydrograph of the nearest wells with five or more usable readings, readings more than three
years apart left unjoined, and the wells nearest first with their latest samples. Measured at those wells, never the
property's water, a supply or a connection with any oil or gas well. The Commission's pipelines round Section 70
from above, on the ground in the scene's frame: natural gas yellow, crude oil brown, highly volatile liquid red,
abandoned lines dashed; 511 pieces of the 303 lines in the square 2.9 mi each way from the centre. A map-scale
drawing of the lines the Commission permits: not a survey or a locate, and no water line is on it. The Water tab's
pipelines section: lines, miles and status by commodity; the nearest line in service of each (crude and gas lines
cross the property; the nearest highly volatile liquid line, interstate, 2.25 mi SE); the 10 lines crossing the
property's drawing by T-4 permit and P-5 number; the operator numbers, each the operator index holds linked to its
profile. Never a name. The Water tab's supply leads near planned activity: the tracts of the Commission's survey
drawing round Section 70 by number, sorted by the demand the horizontal permits within 6 mi of each would carry,
with the TWDB wells, the district and the nearest pipeline in service; the property's own row; the five questions
every lead still needs. Research leads, never a supply, a seller or a price. Where the completion water comes from:
the share of the tabled water in each FracFocus 4.0 category, Martin County by year and within 6 mi (2025: 387 of
656 jobs filed a table, 67.1% produced water, 32.0% groundwater under 1,000 TDS); the planned demand set out in that
mix as an estimate, with 41.0% of jobs filing no table said as unknown; then the drillers' reports for rig and
fracking supply, the disposal reported through TexNet, the outfalls' reported discharge, a discharge application and
University Lands' published charge, each kind apart and by number only. An injection well inspected by its UIC
number: the permitted interval drawn below the ground and read against the interpolated tops, said to be a permit
and not what was injected; a cancellation on file is said beside the permit's flag. The 56 tracts of the
Commission's survey drawing round the property, by number; the one under the cursor read as Section 73, Block B,
Abstract 349. Survey names are not kept. A person's own story, opened by its link and played to its second step: the
selected well restored, the words shown as written, never as markup. Development corridors in the Strawn at a stated
880 ft: hypothetical room in plan, said not to be reserves or a drilling design, with the ten things the records
cannot settle. The survey queue: a person's upload, checked against the records, waits for an administrator other
than the uploader. The viewer at phone width.

_Research and screening only: not a title opinion, an engineering design, a reserves estimate or anti-collision
analysis. No operator, lease, well or survey name appears in the product or this report._
