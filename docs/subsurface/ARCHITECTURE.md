# Architecture

```
browser  /subsurface?pid=...   platform/portal/static/subsurface.{html,js,css}  (three.js 0.160, vendored)
   |  fetch, same origin, the portal's session
portal   /api/v1/subsurface/*  platform/subsurface/api.py  (mounted only when ACRE_SUBSURFACE is on)
   |
engine   scene.py      the scene: property, wells, formations, water, events, in one local frame
         trajectory.py a well's path from its records, its class, its checks
         mincurve.py   minimum curvature from survey stations (class A, when stations are held)
         formations.py the crosswalk, picks, surfaces, cross-validation, bench reading
         measure.py    distances, separation, footage under a polygon, lateral spacing
         water.py      completion water intensity and estimates
         production.py a well's months on its basis, figures, four decline fits, allocation (modelled), groups,
                       type curves, operators by number
         prodmonthly.py an area's months read from the held production dump, kept small
         surveys.py    a person's directional survey: read, checked against the records, reviewed, then class A
         alerts.py     a saved water supply: the permits near it, their demand range, a research priority
         county.py     every bore of a county as overview sticks in the scene's frame, depth errors set aside
         gltf.py       the scene as binary glTF, built by hand (no library), checked by the Khronos validator
         basin.py      the counties within a distance of a property by their outlines, for basin tiles
         inventory.py  hypothetical development corridors in a landing unit; never a drilling design
         operators.py  every operator number statewide from the held stores: profiles, bores, transfers;
                       the workspace's followed numbers
         notices.py    one sweep of what a workspace follows: a notice of each change, once, through the
                       portal's provider (the outbox unless sending is set up and switched on)
         articles.py   activity drafts from the records by fixed templates; each fact checked again before
                       approval; revisions for corrections; never published
         economics.py  a well's fitted months, a new well on the type curve, or a water supply, priced on stated
                       inputs: three cases, sensitivity, break-evens; never a valuation
         screen.py     structured filters, a drawn area, tracts by number, saved screens, CSV, the sentence reader
         uic.py        the injection and disposal wells round a property from the held UIC store: numbers only
         protection.py each well's protection depth, surface shoe, casing, H-15 and W-3 side by side
         aquifers.py   aquifer tops interpolated from TWDB BRACS picks round a scene, with their error
         groundwater.py  TWDB GWDB wells round a scene: water levels over the years and quality samples
         districts.py  the groundwater districts round a scene on TCEQ's layer, their boundaries in its frame
         pipelines.py  the Commission's pipelines round a scene by number: drawn, nearest by commodity, screened
         supply.py  the tracts round a scene as supply leads near planned activity, with their evidence; unscored
         sources.py  where completion water comes from: FracFocus 4.0 tables filed, the planned split estimated,
                    the sources round a scene kept apart
         xsection.py   a vertical section along a line: wells clipped to a corridor and projected, tops, tracts
         stories.py    a person's own stories: steps of views and words, checked, kept in the workspace
         well_report.py  one well's report from the scene's record of it: numbers, never names
         report.py     the report (HTML, Markdown) and exports (CSV, GeoJSON, KML, model points)
         geodesy.py    the local frame (transverse Mercator on the origin, feet)
         rrcgis.py     the Commission's map service, read for an area under robots.txt and kept
         store.py      the wells store, by county
   |
stores   data/oil/wells/<county>.json.gz     (platform/bulk/build_oil_wells.py)
         data/water/sdr_tech/<County>.json.gz (drillers' reports)
         data/subsurface/rrcgis/<area>.json   (survey polygons and drawn lines)
         data/subsurface/production/<area>.json.gz (an area's monthly production: lease and P-5 numbers, months)
         data/records/<county>/dossiers/...   (county research, read only, through platform/integration)
```

## Decisions

- **One 3D engine, no framework.** The portal is plain HTML and scripts under a same-origin policy with no import
  map; three.js's module build and its orbit controls are vendored beside MapLibre (`platform/app/vendor/three`,
  VENDOR.md says the one change). No React, no Cesium: a property scene does not need a globe.
- **A local frame in feet.** A transverse Mercator projection centred on the scene keeps every coordinate small
  (float32 holds it to a thousandth of a foot) and true to a part in a million within ten miles; each position keeps
  its latitude and longitude, and the frame's convergence turns a grid azimuth to true north.
- **The scene is one JSON answer.** About 1.3 MB for 112 wells, built in about two seconds and cached 15 minutes; the
  page filters, colours and replays it without asking again. Measurements that must be exact (separation between
  paths) are also served by the API from the same geometry.
- **Exaggeration in the drawing only.** The page multiplies elevations when it draws; every readout inverts it, and
  the API never sees it.
- **Off by default.** `ACRE_SUBSURFACE` mounts the routes and the page; `SUBSURFACE_BRAND`, `SUBSURFACE_TAGLINE` and
  `SUBSURFACE_PLANS` configure the name and who has it. The property page shows "Explore underground" only when the
  module answers.
- **Independent of Renovo.** Renovo's database is not needed; its schema's laterals, allocations and permit pads are
  the same Commission records the store reads, and the adapter path (`platform/integration/sources/renovo.py`) is the
  route to Renovo's own when it runs.

## Activity articles

`articles.py` reads a scene (three miles round the property) for three kinds of story: horizontal permits filed on
one pad since a date (a year before the records were taken, unless stated), a pad's horizontal completions since
then, and the completion water the area's open permits would take (only permits from the two years before the
records were taken; older ones are counted and left out). A pad is the wells whose surface locations lie within
330 ft of one another. Each story is a set of facts, each worked out from the wells it names (counted, the least or
most of a field, summed, the distance and bearing from the property, operator numbers from the wells' own
production reports, the landing units inferred against the filed tops, the comparables' water intensity), set into
fixed sentences. No language model writes anything. Before an administrator can approve a draft its facts are
worked out again from the current records and its sentences set again; a fact that no longer holds stops the
approval and says which. Generating again adds new stories, leaves unchanged ones alone (their fingerprint is the
kind and the wells), and turns a changed one into a new revision carrying its corrections, the old one superseded.
Approval keeps an article in its workspace; nothing publishes, sends or posts. The Activity tab holds the queue.

## Scale

At property scale (a few hundred wells) every path is drawn as a tube with its perforations. At county scale
(`county.py`, `GET /county`, the County button) every bore the store holds for the property's county is drawn as an
overview stick in the scene's own frame: from its surface location straight down to its depth, then straight to its
bottom-hole spot. Where the wells are and how deep and long they run, never their paths; the property's scene keeps
its detailed paths inside its square. Depths a filing error gives are set aside and counted (a horizontal's depth at
or past its heel's measured depth, a depth outside nought to 30,000 ft, a horizontal permit deeper than 1.25 times
the county's drilled horizontals' 99th percentile), as are elevations 1,500 ft from the county's median. Two levels
of detail: farther than 60,000 ft from the target only the horizontals and permits are drawn. Martin County: 17,445
bores, 22,164 segments, built in about a second, about 1.1 MB of columns (320 KB compressed); on this machine's
software renderer 12.7 frames a second zoomed out and 8.5 zoomed in. A GPU was not available to measure. Basin
scale is below.

Basin scale (`basin.py`, `GET /basin`, `GET /county?code=`, the Basin button): the counties whose outline lies
within 25 miles of the property (by the portal's county map, in the scene's frame), nearest first, each a tile of
the same overview sticks, read one at a time until a drawing budget of 250,000 segments, the counties left out
named. A tile farther than 90,000 ft from the camera draws only its horizontals and permits. Section 70: 8 counties
(Martin, Dawson, Howard, Borden, Andrews, Gaines, Midland, Glasscock), 109,220 bores, 113,281 segments, read in 8.6
the first time (3.5 once the server holds the tiles) s; 12.5 to 14.6 frames a second on this machine's software
renderer. A GPU was not available to measure.
