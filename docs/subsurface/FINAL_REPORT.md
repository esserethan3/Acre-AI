# Renovo Subsurface: the build report

Written 2026-12-20 (UTC) for Ethan, from this machine's runs; branch `feature/renovo-subsurface`, committed locally
and not pushed. A page with the screenshots is kept beside the session; every figure here is also in the other
documents of `docs/subsurface/`, with its source.

## In brief

A working 3D subsurface viewer runs on real Martin County records and says what it does not know. Section 70, Block
B, Abstract 346: 112 well bores, the formations they cut, their production on its reporting basis, the water around
them and the land research behind the tract, in one scene that marks every estimate as one. No survey station is
held, so no well is drawn as surveyed until a person supplies one and it is reviewed.

Waiting on Ethan:

1. Push: five commits sit on the local branch; the brief forbids pushing without the go-ahead.
2. Merge the water branch into it first, which should clear the three inherited ETL failures.
3. Surveys: class A needs operators' or a licensed vendor's surveys; the upload and review path is built and
waiting.

Key figures:

- 112: well bores within 1.5 miles of Section 70, every one from the Commission's records.
- 0 of 112: drawn as surveyed: no survey stations are held, and none is invented.
- 18: paths under the property; 15 drilled horizontals and 3 permits.
- 75,944: filed production months for 571 leases; 210 of the 211 bores that can be checked match the wells store's
sums exactly.
- 8: formation surfaces from 1,501 filed tops, cross-validated to 17 to 57 ft.
- 132 / 43: suite and browser checks passing; the only red is inherited (below).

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

## 3. What was reused rather than rebuilt

The integration's adapters (property ids, the dossier, appraisal outlines); `robotsrule.py` for every fetch; the
wells store as built; the production rules of `oil_sources.py` (filed months only, lease keys), so the monthly
extract agrees with the store; the portal's sessions, roles, static serving, fonts and its headless browser for
PDFs; openpyxl, pyproj, numpy and scipy, already pinned in requirements.txt.

## 4. What is new

`platform/subsurface/`: 21 Python modules with the suite (scene, trajectory, mincurve, formations, measure,
production, prodmonthly, surveys, report, screen, water, rrcgis, api and the rest); about 8,600 lines with the
viewer. The viewer: `platform/portal/static/subsurface.{html,css,js}`. Vendored three.js. Data:
`data/subsurface/rrcgis/martin-sec70.json` and `data/subsurface/production/martin-sec70.json.gz` (419 KB). One
portal table, `subsurface_surveys`. Eighteen documents in `docs/subsurface/`.

Five local commits on `feature/renovo-subsurface` (b7af74ed, b5bffcd7, 6bed6f80, bf2f50a9, fb09f7ce): 53 files,
about 11,200 lines added. Existing files touched: the portal's mount of the module (`app.py`), one line of
`checks.sh`, and the property page's link to the viewer (`property.html`, `property.js`).

## 5. What data is available

Statewide: the wells store above; any place in Texas opens as a scene by its coordinates.

Section 70 (1.5 miles): 112 bores (98 class B, 7 class C, 7 class D); 64 horizontal; 56 survey polygons, 322 drawn
lines (194 matched to an API, within 0 to 10 ft of the store's ends) and 193 surface locations from the Commission's
map service; 27 drillers' water wells; the dossier: the roll's 625.0 acres over four accounts against the parcel
drawing's 638.1, a 13.1-acre difference, and the survey polygon's 639.6.

Production: 571 leases, 515 with months, 75,944 filed months from 1993-01 to 2026-09; against the store's own sums
through 2026-08, 210 bores identical, one within 1 per cent, none apart. 98 of the 112 bores have months held: 30 on
a lease of their own, 68 on shared leases.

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
modelled recovery (graded fits; never reserves); water demand estimates.

## 10. What remains blocked

Class A for every well (retrieval barred; needs operators' or a licensed vendor's surveys). Reading scanned
documents (OCR declined). Produced water volumes (not in Texas production reports). Terrain (no elevation model
held). Renovo's own tables (no PostGIS). Pushing and deploying (authorization).

## 11. Tests: what passed and what failed

Passed: the subsurface suite, 132 of 132; the browser check, 43 of 43 against a running portal with software WebGL;
pyright, 0 errors; the independent minimum-curvature cross-check; the production extract's reconciliation; every
later block of the repository's gate (golden parcels, presentation, app smoke, engine regression, portal 637,
tenancy, integration 121, subsurface, portal browser smoke 92, and the rest).

Failed: 3 checks of the ETL suite, all one kind: the water rules store quotes four passages (Rolling Plains GCD,
Pineywoods GCD) that the rulebooks now held on this machine no longer bear. This branch inherits that store; the
water branch has corrected all four, and its own gate passed on this machine the same morning. Merging it in should
clear them. Both results are from the gate run on the latest commit, fb09f7ce, between 07:09 and 07:36 UTC on
2026-12-20.

## 12. External resources needed

Directional surveys from operators or a licensed vendor; a GPU workstation to measure rendering (only software
rendering was available: 9 to 13 frames a second); an elevation model, if a source is agreed; a PostGIS instance for
Renovo; a hosting environment; the go-ahead to push.

## 13. Launching it locally

`ACRE_INTEGRATION=on ACRE_SUBSURFACE=on ACRE_PORTAL_DB=/tmp/portal.sqlite3 ACRE_DEMO_PASSWORD=... python3
platform/portal/app.py --port 8411`, sign in with the demo account, and open `/subsurface?pid=tx:48317:a346:bB:s70`.
DEPLOYMENT.md has the details.

## 14. Demonstrating Martin County

Open the scene; select a horizontal under the section (its class, checks, landing and production); turn on the
formation surfaces; cut a section along its lateral; replay the timeline to 2015 and forward; colour by first twelve
months a 1,000 ft within each landing unit; open the production tab; open the report and its PDF; open the property
workspace from the property card for the county's land research.

## 15. Expanding to more counties

`rrcgis.py --name <area> --lat .. --lon .. --miles 3` reads an area's survey polygons and drawn lines under
robots.txt; `prodmonthly.py` reads its production months from the held dump in two minutes; a property opens where a
dossier exists, and any place opens by coordinates.

## 16. Operating the data pipelines

The wells store is rebuilt from the Commission's downloads by `platform/bulk/build_oil_wells.py`; the monthly
extract is re-run when a newer production dump is held; map-service reads are small, recorded and never retried on a
refusal. Formation surfaces and scenes are computed on request and cached 15 minutes.

## 17. Deploying

Set `ACRE_SUBSURFACE=on` where the portal runs; the module creates its one table if missing; unset the flag to roll
back, and run `surveys.ROLLBACK` to drop uploaded surveys too. `SUBSURFACE_BRAND`, `SUBSURFACE_TAGLINE` and
`SUBSURFACE_PLANS` set the name and who has it.

## 18. What commercialization requires

Licensed survey data for class A coverage; basin-scale performance (tiles, level of detail, instancing) measured on
real GPUs; a hosted, monitored environment with refresh automation; legal review of data licences and of the
disclaimers (not a title opinion, not reserves, not an engineering design); a security review; and customer pilots.
The evidence today is a single-machine demonstration: it is not described as production-ready.

## The feature matrix

See FEATURE_MATRIX.md, which this report counts: 31 of 53 verified end to end, 9 tested or implemented, 9 not
started, 4 blocked or awaiting authorization.

## Remaining work, in order

1. Push and merge: Ethan's go-ahead to push `feature/renovo-subsurface`, with the water branch merged in to clear
the inherited ETL failures; then CI.
2. Surveys for the wells that matter: Operators' or a vendor's surveys for the 15 drilled horizontals under Section
70, uploaded and reviewed, so the section's own wells are class A.
3. Basin scale: County tiles with level of detail, measured on a GPU.
4. Economics: Scenarios on the fitted curves with every input stated and never called verified.
5. Activity articles: Drafts from new permits and completions, held for review, never published.
6. Structure contours and isopachs: From the existing formation surfaces.
7. Leases and units in 3D: From mapped instruments, with depth limits where the instruments state them.
8. Water alerts: Opportunity alerts from new completions near water supply.

## Screenshots

Taken by the browser check (headless Chromium, software WebGL, a throwaway database): A Wolfcamp horizontal
selected: class B, its estimated parts named, its checks against the records it did not use, and the formation tops
it lands among.; A cross-section along the selected lateral, the corridor clipped from the scene.; The timeline at
2015: only what had been drilled or permitted by then.; Wells coloured by their first twelve months a 1,000
completed ft, a well's own production only; shared leases stay grey unless the modelled allocation is asked for.; A
well on its own lease: its months, four fitted decline curves (dashed, modelled), and the completion and
first-production marks.; A well on a shared lease: the lease's months, and this well's share drawn as a model with
the spread of three allocation rules.; The production tab: comparable groups by landing unit, the type curve with
P90 to P10, and operators by Commission number.; Water: completion water intensity from FracFocus and the drillers'
water wells in 3D.; The survey queue: a person's upload, checked against the records, waits for an administrator
other than the uploader.; The viewer at phone width.

_Research and screening only: not a title opinion, an engineering design, a reserves estimate or anti-collision
analysis. No operator, lease, well or survey name appears in the product or this report._
