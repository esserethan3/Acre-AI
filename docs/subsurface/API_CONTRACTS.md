# API contracts: `/api/v1/subsurface` (version 1)

Mounted by the portal only when `ACRE_SUBSURFACE` is on. Every route needs the portal's session or bearer key and a
workspace on a plan the module is open to (`SUBSURFACE_PLANS`; all plans when unset): 401 without, 403 for a plan
without it. Errors: 422 for a malformed input (with the reason), 404 for an unknown property or a well not in the
scene. Nothing here writes to the portal's database.

Each route, its parameters, then what it answers:

- `GET /health`: `flags` (on, brand, plans limited), `store` (version and dates), `scene_version`.
- `GET /properties`: the areas read from the map service, and the demonstration properties.
- `GET /scene?pid=&radius_mi=`: the scene (DATA_DICTIONARY.md); `radius_mi` 0.25-3, default 1.5; cached 15 minutes.
- `GET /scene/point?lat=&lon=&radius_mi=&county=`: the scene round a place in Texas (no property polygon).
- `GET /well/{api}?pid=`: one well as its scene holds it.
- `GET /measure?pid=&a=&b=`:
  - `separation`: 3D, across, vertical, and the closest points;
  - `spacing`: heel to heel, toe to toe, plan spacing over the overlap, and the angle;
  - `qualifier` and `is_not`.
- `GET /water/demand?pid=&lateral_ft=&wells=&since=`: `intensity` (n, low, median and high gal/ft, by year),
  `comparables[]`, `planned`, `estimate`.
- `GET /screen?pid=&...&sort=&limit=`: `filters`, `count`, `wells[]`, `notes`. The filters are `unit`, `klass`,
  `horizontal`, `completed_since`, `completed_before`, `under_property`, `min_lateral_ft` and `status`.
- `POST /screen/parse` with `{"q": "..."}`: `filters`, `understood`, `not_understood`, `notes`. The sentence is read
  into filters, never answered.
- `GET /report?pid=&fmt=html|md|json`: the report.
- `GET /export?pid=&fmt=csv|geojson|kml|points`: the wells table; paths and polygons in 3D; model points (never
  survey stations).

Sorts: `cum_oil`, `first12_oil`, `lateral`, `completed`, `under_ft`, `water`, with `-` for descending; a well without
the value is listed last, never as nought.

The page: `GET /subsurface?pid=` (the viewer), behind the same flag. Its address holds a view after `#v=`
(camera, target, exaggeration, colour, layers, selection, timeline) for sharing within the workspace.
