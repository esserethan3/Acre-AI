# Resume here — Renovo Subsurface

Last updated 2026-12-21 (UTC). Branch `feature/renovo-subsurface`, cut from `feature/renovo-acre-integration` at
84583324; the water branch merged in (24963afd) and **pushed** on Ethan's go-ahead of 2026-12-21, after every check
passed; not merged into main. Later commits are local until Ethan says to push them.

## Where it stands

- `platform/subsurface/`: the engine (see ARCHITECTURE.md), its suite (409 checks), its browser check (117 checks).
- Surveys (GEOMETRY_ENGINE.md): `surveys.py` and the Surveys tab; one table, `subsurface_surveys`, per workspace.
- Production (PRODUCTION_ENGINE.md): `prodmonthly.py` reads an area's months from the held dump into
  `data/subsurface/production/martin-sec70.json.gz`; `production.py` reads figures, fits, allocations, groups.
- Economics (PRODUCTION_ENGINE.md, WATER_INTELLIGENCE.md): `economics.py` and the Economics tab; computes and
  keeps nothing; every input stated or a labelled example.
- `platform/portal/static/subsurface.*`: the viewer at `/subsurface?pid=...`, mounted with the API only when
  `ACRE_SUBSURFACE` is on; `platform/app/vendor/three`: three.js 0.160.0 (VENDOR.md).
- `data/subsurface/rrcgis/martin-sec70.json`: the map-service read round Section 70.
- The Martin County demonstration runs end to end on real records (DEPLOYMENT.md has the five steps).
- FINAL_REPORT.md answers the brief's nineteen questions; FEATURE_MATRIX.md is the state of every feature.

## Rules that hold here

- No survey station, formation depth, production figure or interest is invented; each well's class says what its
  path rests on; measurements use the true geometry.
- No operator, lease, well, survey or party name is stored or shown; the suite checks the scene, report and exports.
- Fetches go through `platform/bulk/robotsrule.py`, a handful at a time, never retrying a 403 or 407; the
  Commission's completion packets are linked for a person, never read.
- Nothing is pushed or published without Ethan's go-ahead.

## Next steps

1. A pull request into main and its merge, on Ethan's go-ahead (MASTER_PLAN.md, "Next, in order"); leases and
   units from the county research when it resumes.
2. A scheduler for the operator build and the notices after each store refresh; infrastructure in the alerts'
   priority once a source is agreed.
3. Another area's production months: `python3 platform/subsurface/prodmonthly.py --name NAME --lat .. --lon ..`.
4. Another area's groundwater: `python3 platform/subsurface/groundwater.py --name NAME --lat .. --lon .. --miles 15`.
5. Another area's pipelines: `python3 platform/subsurface/pipelines.py --name NAME --lat .. --lon .. --miles 3`.

## Map

| Path | What |
|---|---|
| `platform/subsurface/mincurve.py` | minimum curvature |
| `platform/subsurface/trajectory.py` | paths from records, classes, checks |
| `platform/subsurface/formations.py` | crosswalk, picks, surfaces, benches |
| `platform/subsurface/scene.py` | the scene |
| `platform/subsurface/api.py` | the routes |
| `platform/subsurface/report.py` | report and exports |
| `platform/subsurface/screen.py` | screener and sentence reader |
| `platform/subsurface/water.py` | completion water |
| `platform/subsurface/prodmonthly.py` | an area's months from the held production dump |
| `platform/subsurface/groundwater.py` | an area's GWDB water levels and samples from the held tables |
| `platform/subsurface/districts.py` | the groundwater districts round a scene, on TCEQ's layer |
| `platform/subsurface/pipelines.py` | the Commission's pipelines round a scene, by number, never a name |
| `platform/subsurface/supply.py` | the tracts round a scene as supply leads near planned activity |
| `platform/subsurface/sources.py` | where completion water comes from, filed and estimated apart |
| `platform/subsurface/production.py` | figures, decline fits, allocation, groups, type curves, operators |
| `platform/subsurface/surveys.py` | a person's survey: read, checked, reviewed, drawn as class A |
| `platform/subsurface/economics.py` | well, new-well and water-supply scenarios on stated inputs |
| `platform/subsurface/articles.py` | activity drafts from the records, checked, revised, never published |
| `platform/subsurface/alerts.py` | a saved water supply's nearby permits, demand range and priority |
| `platform/subsurface/county.py` | every bore of a county as overview sticks |
| `platform/subsurface/gltf.py` | the scene as binary glTF |
| `platform/subsurface/measure.py` | distances, separation, footage |
| `platform/subsurface/rrcgis.py` | the map-service read |
| `platform/subsurface/test_subsurface.py` | the suite |
| `platform/subsurface/browser_check.js` | the browser check |
| `docs/subsurface/` | these documents |
