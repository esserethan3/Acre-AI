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
         articles.py   activity drafts from the records by fixed templates; each fact checked again before
                       approval; revisions for corrections; never published
         economics.py  a well's fitted months, a new well on the type curve, or a water supply, priced on stated
                       inputs: three cases, sensitivity, break-evens; never a valuation
         screen.py     structured filters and the sentence reader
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

At property scale (a few hundred wells) every path is drawn as a tube with its perforations. County and basin scale
need tiled, aggregated answers (level of detail, instancing); the store's per-county files and the scene's radius
limit (3 miles) are the boundary today, said in FEATURE_MATRIX.md.
