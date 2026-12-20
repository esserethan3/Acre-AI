# Resume here — Renovo Subsurface

Last updated 2026-12-20 (UTC). Branch `feature/renovo-subsurface`, cut from `feature/renovo-acre-integration` at
84583324; committed locally, **not pushed** (the brief: no push without authorization).

## Where it stands

- `platform/subsurface/`: the engine (see ARCHITECTURE.md), its suite (104 checks), its browser check (39 checks).
- Production (PRODUCTION_ENGINE.md): `prodmonthly.py` reads an area's months from the held dump into
  `data/subsurface/production/martin-sec70.json.gz`; `production.py` reads figures, fits, allocations, groups.
- `platform/portal/static/subsurface.*`: the viewer at `/subsurface?pid=...`, mounted with the API only when
  `ACRE_SUBSURFACE` is on; `platform/app/vendor/three`: three.js 0.160.0 (VENDOR.md).
- `data/subsurface/rrcgis/martin-sec70.json`: the map-service read round Section 70.
- The Martin County demonstration runs end to end on real records (DEPLOYMENT.md has the five steps).

## Rules that hold here

- No survey station, formation depth, production figure or interest is invented; each well's class says what its
  path rests on; measurements use the true geometry.
- No operator, lease, well, survey or party name is stored or shown; the suite checks the scene, report and exports.
- Fetches go through `platform/bulk/robotsrule.py`, a handful at a time, never retrying a 403 or 407; the
  Commission's completion packets are linked for a person, never read.
- Nothing is pushed or published without Ethan's go-ahead.

## Next steps

1. A survey upload and review queue (stations keyed or uploaded by a person) to make class A paths.
2. County-scale tiles; formation thickness and contours; leases and units from the county research.
3. Activity articles held for review; water opportunity alerts; economics scenarios on the fitted curves.
4. Another area's production months: `python3 platform/subsurface/prodmonthly.py --name NAME --lat .. --lon ..`.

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
| `platform/subsurface/production.py` | figures, decline fits, allocation, groups, type curves, operators |
| `platform/subsurface/measure.py` | distances, separation, footage |
| `platform/subsurface/rrcgis.py` | the map-service read |
| `platform/subsurface/test_subsurface.py` | the suite |
| `platform/subsurface/browser_check.js` | the browser check |
| `docs/subsurface/` | these documents |
