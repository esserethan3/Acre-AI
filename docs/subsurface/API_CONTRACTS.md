# API contracts: `/api/v1/subsurface` (version 1)

Mounted by the portal only when `ACRE_SUBSURFACE` is on. Every route needs the portal's session or bearer key and a
workspace on a plan the module is open to (`SUBSURFACE_PLANS`; all plans when unset): 401 without, 403 for a plan
without it. Errors: 422 for a malformed input (with the reason), 404 for an unknown property or a well not in the
scene. Only the survey queue writes to the portal's database (one table); the economics compute and keep nothing.

Each route, its parameters, then what it answers:

- `GET /health`: `flags` (on, brand, plans limited), `store` (version and dates), `scene_version`.
- `GET /properties`: the areas read from the map service, and the demonstration properties.
- `GET /scene?pid=&radius_mi=`: the scene (DATA_DICTIONARY.md); `radius_mi` 0.25-3, default 1.5; cached 15 minutes.
- `GET /scene/point?lat=&lon=&radius_mi=&county=`: the scene round a place in Texas (no property polygon).
- `GET /county?pid=`: every bore of the property's county as overview sticks in the scene's frame: `columns`
  (`api8`, surface and bottom-hole `sx sy bx by`, ground `z0`, depth `zd`, `kind`, `year`), `kinds`,
  `depths_set_aside` with why, `elevation`, `said_as`. 422 when the property's county is not known.
- `GET /well/{api}?pid=`: one well as its scene holds it.
- `GET /measure?pid=&a=&b=`:
  - `separation`: 3D, across, vertical, and the closest points;
  - `spacing`: heel to heel, toe to toe, plan spacing over the overlap, and the angle;
  - `qualifier` and `is_not`.
- `GET /water/demand?pid=&lateral_ft=&wells=&since=`: `intensity` (n, low, median and high gal/ft, by year,
  `by_unit` and `by_operator` with their bases), `comparables[]`, `planned`, `pads` (`within_ft`, `pads[]` with
  `wells`, `drilled`, `permitted`, `locations_only`, `reported_base_water_bbl`, `estimated` low, median and high bbl,
  `spread_ft`, `distance_ft`; `basis`), `estimate`.
- `GET /screen?pid=&...&sort=&limit=`: `filters`, `count`, `wells[]`, `notes`. The filters are `unit`, `klass`,
  `horizontal`, `completed_since`, `completed_before`, `under_property`, `min_lateral_ft` and `status`.
- `POST /screen` with `{"pid", "filters", "polygon" or "polygon_lonlat", "near", "limit", "fmt"}`: the same
  answer and `apis` (every match, not only the rows listed); `"fmt": "csv"` gives the rows as a CSV file. The
  filters add `operator` (P-5 numbers), `county` (the API number's three-digit code), `play`, `api` (digits),
  `permitted_since`, `permitted_before`, `min_tvd_ft`, `max_tvd_ft`, `min_cum_oil_bbl`, `min_water_gal` and
  `max_from_property_ft`. `polygon` is `[[x, y], ...]` in the scene's frame; `near` is `{lat, lon, miles}`. A well
  without the figure a filter needs is left out, never taken as nought; 422 for a filter stated wrongly.
  `lease` takes the Commission's lease or gas well id whole (the kind, the district and the number), as district
  and number, or as the number; `field` takes eight digits, or the first five for every reservoir of the field.
  Both are read as the monthly extract files them for each bore; rows and the CSV gain `lease_ids` and `field_nos`.
  `section`, `block` and `abstract` take a tract round the property on the Commission's survey drawing (a well whose
  surface lies in it or whose path crosses it in plan); rows gain `surface_tract` and the CSV its three numbers.
- `GET /stories?pid=`, `GET /stories/{id}`: a workspace's own stories over a property, each `steps[]` of a `view`
  (camera, target, exaggeration, colouring, layers and their order, formation tops shown, selected well, timeline, the
  period compared, depth window) and the author's `text`. `POST /stories` with `{pid, title, steps}`, `POST
  /stories/{id}` with `{title, steps}` and `POST /stories/{id}/remove` for analysts and administrators; 422 for a
  story stated wrongly; 404 from another workspace. A step keeps only the viewer's keys, each checked; formation tops
  by the crosswalk's names.
- `GET /report/well?pid=&api=&fmt=html|md|json|pdf`: one well's report from the scene's record of it: its numbers
  (API, P-5, the lease's Commission id, the field number, the surface tract), geometry and how the path was built,
  dates, completion, production on its basis with any fit said to be modelled, the tops filed nearby and the
  landing (inferred), the property round it, where its filings are, and the open questions; 404 for a well not
  in the scene, 422 for a format not offered. No name.
- `GET /uic?pid=`: the injection and disposal wells round the property from the Commission's UIC records:
  `wells[]` (UIC and API numbers, type, permit, dates, the permitted interval with the unit its top and bottom lie
  in, inferred; the permitted rate and pressure; what the H-10 reports carried in the store's window), `counts`,
  `window`, `is_not`. Numbers only. The screener's `max_from_disposal_ft` takes the distance from a well's surface
  to the nearest disposal well (UIC types 1 and 2); rows and the CSV gain `nearest_disposal_ft`.
- `GET /footage?pid=&api=`: the tracts of the Commission's survey drawing a well's path crosses in plan, by number
  (`section`, `block`, `abstract`), with `plan_ft` inside each and `perforated_plan_ft` where the completion's
  interval is placed on the path, longest first; the well's `class` and the `basis` that class gives the figure (on a
  surveyed path; approximate, on the record-built path; planned, on a permitted path never drilled; none for a well of
  locations only); `is_not`. 404 where no tract outline is held or the well is not in the scene. The well report
  carries the same rows.
- `GET /xsection?pid=&ax=&ay=&bx=&by=&corridor_ft=&fmt=`: a vertical cross-section from A to B in the scene's frame
  (feet east and north of its origin; 200 to 80,000 ft long; a corridor of 100 to 10,000 ft, its whole width). JSON:
  `line` (ends, `length_ft`, `azimuth_deg`), `corridor_ft`, `ground_ft`, `wells[]` (`api`, `class`, `geometry`,
  `status`, `pieces` and `perforated` as runs of [along, elevation, off], `off_ft` [least, most], `nearest_off_ft`,
  `landing` where the heel lies in the corridor, or `surface` for a well of locations only), `tops[]` (`unit`,
  `color`, `cross_validation_mae_ft`, `points` [along, elevation or null]), `tracts[]` (`from_ft`, `to_ft`, section,
  block, abstract), `property_on_line[]`, `counts`, `is_not`. `fmt=svg` draws it (`top_ft` and `base_ft`, feet below
  the scene's ground, narrow the drawing); `fmt=csv` gives every point. 422 for a line, corridor, range or format
  stated wrongly.
- `GET /point?pid=&x=&y=&z=&api=`: where a point lies, in the scene's frame (feet east and north of its origin; z an
  elevation, feet above sea level): `below_scene_ground_ft`, `well` (`below_its_ground_ft` from the picked well's
  filed ground, where `api` is given), `property` (`inside`, `edge_ft` in plan), `tract` (section, block, abstract),
  `unit` (formations.bench_at: the unit by the interpolated tops, `below_top_ft`, the next unit, `thickness_ft`
  between the two tops there, or why none is read), `is_not`. 422 for a coordinate stated wrongly; 404 for a well not
  in the scene.
- `GET /aquifers?pid=&within_mi=`: aquifer tops interpolated from TWDB BRACS picks at the wells within `within_mi`
  (5 to 30, default 15): `surfaces` (each with its grid, `picks`, `set_aside`, `cross_validation`, `color`, `said`),
  `summary[]` (`unit`, `said`, `picks`, `cross_validation_mae_ft`, `at_origin_elevation_ft`,
  `at_origin_below_ground_ft`, `elevation_range_ft`), `wells[]` by BRACS number only, `nearest_mi`, `source`,
  `is_not`.
- `GET /districts?pid=&within_mi=`: the groundwater conservation districts whose polygons reach within `within_mi`
  (2 to 60, default 20) on TCEQ's layer: `lies_in` (the districts holding the property's centre), `property` (each
  district's share of the property's drawing), `outside_every_district`, `districts[]` (the holding district first,
  then by nearest edge: `name`, `number`, `established`, `boundary_type`, `square_miles`, `counties`, `home_page`,
  `holds_centre`, `property_share`, `edge_ft`, `edge_bearing`, `lines` in the scene's frame), `source`, `vintage`,
  `is_not`. 422 for a radius outside 2 to 60 miles.
- `GET /pipelines?pid=&within_mi=&fmt=`: the Commission's pipelines in the square `within_mi` each way from the
  scene's origin (0.5 to 6; by default, and at most, as far as the area's read reaches), nearest first: `lines[]`
  (`oid`, `commodity`, `system_type`, `status`, `status_class`, `interstate`, `diameter_in`, `t4`, `t4_miles`, `p5`,
  `length_ft`, `to_property_ft`, `nearest_bearing`, `crosses_property`, `on_property_ft`, `draw` in the scene's
  frame), `summary` (`lines`, `miles`, `in_service`, `by_commodity`, `by_system_type`, `nearest_in_service`,
  `crossing`, `operators` with `in_index`), `read`, `source`, `not_asked`, `is_not`. `fmt=csv` gives a line a row.
  422 for a radius outside 0.5 to 6 miles or another format. `POST /screen` takes `max_from_pipeline_ft` with
  `pipeline_commodity` (natural gas, crude oil, highly volatile liquid; gas, crude or hvl for short) and gives each
  well's `nearest_pipeline_ft`.
- `GET /sources?pid=&fmt=`: where completion water comes from round the property. `filed` (`county`, `as_of`,
  `newest_full_year`, `first_table_year`, `county_by_year[]` and `near_by_year[]` with `year`, `full`, `jobs`,
  `with_table`, `base_water_gal`, `table_gal`, `shares[]` of `category`, `pct`, `gal`; `near_all`, `near_mi`,
  `source`, `rule`); `planned` (`permits`, `since`, `demand_bbl`, `year`, `rows[]` of `category`, `pct`, `low`,
  `median`, `high`; `fresh_pct`, `fresh_bbl`, `year_jobs`, `year_with_table`, `unknown_jobs_pct`, `said_as`);
  `round` (`supply_wells`, `produced_water`, `reclaimed_water` with `outfalls[]`, `discharge_applications`,
  `published_charge`, each with its `source` and `is_not`); `is_not`. `fmt=csv` gives the filed mix alone, a row per
  scope, year and category. 422 for another format.
- `GET /sources` also gives `operators`: `held`, `county`, `since`, `operators`, `with_table`, `jobs_unmatched`, and
  `rows[]` (the fifteen with the most tabled water) of `operator`, `in_index`, `jobs`, `with_table`, `table_gal`,
  `produced_pct`, `fresh_pct` (null where no table is filed), `shares`, `active_bores_in_county`; with `basis` and
  `is_not`. Numbers only.
- `GET /supply?pid=&planned_mi=&fmt=`: the tracts round the property on the survey drawing as supply leads near
  planned activity (`planned_mi` 2 to 10, default 6): `tracts[]` (`section`, `block`, `abstract`, `acres`,
  `is_property`, `from_property_mi`, `bearing`; `planned` with `permits`, `lateral_ft`, `nearest_mi`, `demand_bbl`,
  `intensity_wells`, `since`; `groundwater` with `wells`, `with_levels`, `latest_depth_ft`, `aquifers`,
  `tds_classes`; `drillers_reports`; `district`; `pipeline_ft`), sorted by the planned demand near each, then
  `summary`, `questions`, `verification`, `basis`, `is_not`. `fmt=csv` gives a tract a row. 422 for a radius outside
  2 to 10 miles or another format.
- `GET /groundwater?pid=&within_mi=&fmt=`: the water wells TWDB's Groundwater Database holds within `within_mi` (2
  to 15, default 10), nearest first, by state well number: each well's place in the frame, `distance_mi`, `aquifer`,
  `use`, `depth_ft`, `land_surface_ft` and how it was found, `located_by`, `levels` (`readings`, `usable`,
  `no_measurement`, `set_aside`, `first`, `last`, `latest`, `change_ft` positive where the water stood deeper,
  `years`, `ft_per_year`), `series` ([date, depth, status]) and `quality` (`samples`, `first`, `last`, `latest` by
  analyte with its date and code, a less-than as `lt` and `limit`, `tds_class`, `above` naming the standard);
  `summary` (counts, `windows` of change across wells read in both years, the latest TDS by class, the latest above a
  standard by analyte), `source`, `disclaimer`, `is_not`. `fmt=csv` gives every reading, one a row. 422 for a radius
  outside 2 to 15 miles or another format.
- `GET /protection?pid=`: groundwater protection at each well as the Commission's records give it, by API (eight
  digits): `letter` (the protection depth its Groundwater Advisory Unit letters set, their years, field rules), `shoe`
  (the surface shoe from the casing store, wells completed since 2014, and the completion year), `against` (where the
  depth lies against the shoe: `within` the 200 ft above it, `above` it by more, or `below` it, with the difference
  and a sentence), `dates_note`, `strings` (the casing rows as filed), `h15`, `w3` (the latest plugging record, where
  its plugs lie against its own usable-water depth and the letters'), `separation` (from the protection depth down to
  the completed interval, with the interpolated tops between); `summary`, `rule`, `sources`, `injection[]` (each UIC
  well's own letter against its permitted interval) and `is_not`. Numbers only. The well report carries the same
  figures in its own section. Each well with a shoe also carries `water_wells` (the deepest water well within a
  mile of its surface location: `source`, `id`, `depth_ft`, `distance_ft`, and `shoe_below_it_ft`), summed in
  `beside_water_wells` with its own `is_not`.
- `GET /tracts?pid=`: the tracts round the property by section, block and abstract, with their outlines in the
  scene's frame; `is_not` says the drawing is not a survey on the ground. A survey's name is never read.
- `POST /screens` with a `name` and the same body, `GET /screens`, `POST /screens/{id}/seen|remove`: saved screens,
  each with `count`, `entered` and `left` (API numbers) since it was saved or last marked seen; analysts and
  administrators save, mark and remove; a workspace sees its own.
- `POST /screen/parse` with `{"q": "..."}`: `filters`, `understood`, `not_understood`, `notes`. The sentence is read
  into filters, never answered.
- `GET /report?pid=&fmt=html|md|json|pdf`: the report; the PDF is printed by the portal's headless browser, and a
  host without one answers 501 with the way round it (print the HTML). Its "Water round the property" section
  says the district on TCEQ's layer, TWDB's water wells and their readings, the aquifer tops and the protection
  figures, one sentence each from the module that holds it (`report.water_lines`).
- `GET /export?pid=&fmt=csv|geojson|kml|points|months|xlsx|glb`: the wells table; paths and polygons in 3D; model
  points (never survey stations); every well's months on its basis (a shared lease once); a workbook (About, Wells,
  Production months, Fits, Operators, Groups, Formations; no name, no formula); the scene as binary glTF (one
  node a well named by its API number, perforations, formation surfaces, the outline; metres, Y up, the frame and
  the classes in the asset's extras).
- `GET /production?pid=&api=&bootstrap=`: one well's months (`series`: basis, leases with their bore counts and P-5
  numbers, `also_on`, `own_months_start_late`, `before_the_dump`, the months), `metrics`, `fit` (the four curves
  with their quality and forecasts), `curves` (each fitted curve month by month), `allocated` (for a horizontal on a
  shared lease: each rule's months and figures, the reconciliation), `events`, the store's `summary`; `bootstrap`
  adds the fit's P90, P50 and P10. A well with no extract holding it answers `state: "unavailable"` with why.
- `GET /production/area?pid=`: each well's months as `[yyyymm, oil and condensate, gas]`, a shared lease's once.
- `GET /production/compare?pid=&by=landing|vintage|lateral|operator|county&horizontal_only=`: the groups, each figure
  as P90, P50, P10 and n; 422 for another grouping.
- `GET /production/typecurve?pid=&unit=&since=&until=&min_lateral_ft=&max_lateral_ft=&months=&per_1000_ft=`: the
  curve by month from first production, with n each month; `months` 6 to 120, else 422.
- `GET /operators?pid=`: the wells by the P-5 number their lease reports under now; numbers only.
- `GET /formations/map?pid=&kind=structure|isopach|coverage&unit=&lower=&interval_ft=`: a grid drawn from the
  surfaces (a top, the interval to a deeper top, the distance to the nearest pick), its `contours`, the `picks` with
  `used`, `stats`, `said_as`, the property's `boundaries`; 422 for an unmapped unit, a `lower` not below `unit`, an
  interval outside 1 to 5,000 ft or another kind.
- `POST /articles/generate` with `{"pid", "since"}` (analyst or administrator): drafts from the records three miles
  round the property; `created`, `revised`, `unchanged` (ids). 422 for a malformed date.
- `GET /articles?status=draft|approved|rejected|superseded`, `GET /articles/{id}`: the workspace's queue, and one
  article with its body (headline, standfirst, paragraphs, facts with how each is worked out, wells, sources,
  limitations) and `check` (its facts worked out again now).
- `POST /articles/{id}/decision` with `{"decision": "approve|reject", "note"}`: an administrator; 403 otherwise, 409
  for an article not in draft, 422 to approve one whose facts no longer hold (with which).
- `POST /alerts` with `{"label", "lat", "lon", "max_miles", "supply_bpd", "counties", "operators", "min_demand_bbl",
  "since"}` (analyst or administrator): a supply to watch, and its `evaluation` (permits, demand range, message,
  `due`, `priority` with factors and weights). 422 for a statement out of range or a place outside Texas.
- `GET /alerts`, `GET /alerts/{id}`: the workspace's saved supplies with what the records hold near them now.
- `POST /alerts/{id}/acknowledge`, `/note` with `{"text"}`, `/status` with `{"status":
  "watching|researching|in discussion|closed"}`: the permits marked seen, a note, the follow-up; nothing is sent.
- `GET /operators/{no}?pid=`: a number's profile, statewide (operators.py), with `in_scene` (bores now and last,
  horizontal, under the property) when a property is given. 422 for a number that is not six digits; 404 for one no
  store holds.
- `GET /operators/compare?a=&b=`: two numbers' rows side by side, each with its unit, and both profiles; 422 for a
  number compared with itself.
- `GET /operators/bores?pid=`: the scene's bores with `[number, now|last]`.
- `GET /operators/watch`, `POST /operators/watch` with `{"operator_no", "since", "note"}` (analyst or administrator;
  409 if followed already, 422 for a start before 2000), `POST /operators/watch/{id}/seen`, `/remove`: the
  workspace's followed numbers with what the stores list since the date, new or seen. Nothing is sent.
- `POST /sweep` (analyst or administrator): one check of what the workspace follows (operator numbers, saved
  supplies not closed, the properties it has drafts for); `checked` counts, the `new` notices with their items, the
  provider. `GET /notices`: the workspace's notices, newest first, with `unread`. `POST /notices/{id}/read`. Nothing
  is sent by the default provider.
- `GET /basin?pid=&miles=`: the counties within miles (at most 60) of the property, nearest first, with their bore
  counts and the drawing budget; `GET /county?pid=&code=` reads one as a tile in the scene's frame (422 for a county
  beyond 60 miles).
- `POST /inventory` with `{"pid", "unit", "lateral_ft", "min_lateral_ft", "azimuth_deg", "spacing_ft", "buffer_ft",
  "clearance_ft", "exclude_unread_permits", "format"}`: the corridors kept and set aside with why, the area, the
  unit's development, the inputs with their sources and ten uncertainties; `format` md gives the research report.
  422 for an unmapped unit, a number out of range, or no spacing to state or read.
- `GET /economics/inputs`: each input of the well and the water scenarios with its unit, range, default and the
  default's source (`example`, `statute`, `records`, `not stated`).
- `POST /economics/well` with `{"pid", "api", "interest": "working|royalty", "inputs", "low", "high", "model",
  "monthly"}`: the bore's fitted months priced and costed (economics.py): `volumes`, `inputs` (each with its value
  and source), `examples_in_use`, `scenarios` (low, base, high: present value and its profile, undiscounted,
  `irr`, `payout_months`, `break_even`, totals, the base by year), `sensitivity`, `method`, `is_not`. 404 for a well
  no extract holds; 422 for an unknown or out-of-range input, a royalty without its `decimal`, a weak fit, a shared
  lease (never fitted) or a curve already below its rate limit.
- `POST /economics/typecurve` with `{"pid", "lateral_ft", "unit", "since", "until", "min_lateral_ft",
  "max_lateral_ft", "interest", "inputs", "low", "high", "monthly"}`: a new well on the area's type curve; the same
  answer, with the type curve's bores and fit; 422 for fewer than twelve months with five bores reporting.
- `POST /economics/water` with `{"pid", "demand": {"from": "permits|lateral|stated", ...}, "inputs", "low",
  "high"}`: three demand cases' served volume, revenue, costs, net cash flow and break-evens; 422 for an unknown
  demand source, no permit to size from, or no lift (stated or from a driller's report).
- `POST /surveys` with `{"api", "text", "azimuth_reference": "true|grid|magnetic", "declination_deg", "grid_crs",
  "depth_reference_ft", "depth_reference_point", "metres", "source_note"}`: an analyst or administrator gives a
  survey's stations as text; it is read, computed and checked, and kept `pending`. 422 for what cannot be read (no
  header, one station, a grid survey without its system), 404 for a well not in the store.
- `GET /surveys?status=&api=`, `GET /surveys/{id}`: the workspace's queue and one upload with its stations.
- `POST /surveys/{id}/decision` with `{"decision": "accept|reject", "note"}`: an administrator who is not the
  uploader; 403 otherwise, 409 for a survey already decided, 422 to accept one that did not compute. An accepted
  survey makes the well class A in that workspace's scenes; nothing is shared between workspaces.

Sorts: `cum_oil`, `first12_oil`, `lateral`, `completed`, `under_ft`, `water`, with `-` for descending; a well without
the value is listed last, never as nought.

The page: `GET /subsurface?pid=` (the viewer), behind the same flag. Its address holds a view after `#v=`
(camera, target, exaggeration, colour, layers, selection, timeline) for sharing within the workspace.
