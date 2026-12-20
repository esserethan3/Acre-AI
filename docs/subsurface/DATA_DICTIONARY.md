# Data dictionary: the scene (`subsurface-scene-1`)

Units: feet (international) for every length and depth; degrees; US gallons and 42-gallon barrels; dates ISO.
Local frame: x feet east, y feet north of `frame.lat0, frame.lon0`; z feet above mean sea level.

## Top level

| Field | Meaning |
|---|---|
| `frame` | the origin and projection (transverse Mercator on the origin, scale 1, WGS84) |
| `ground_ft`, `ground_basis` | the wells' median filed elevation; the ground is drawn flat at it |
| `property` | `pid`, `unit`, `county`, `dossier`, `accounts[]`, `acreage`, `notes` |
| `property.dossier` | the title, built from numbers; the Commission list's ids and acres only |
| `property.dossier.research` | the county research by count only (collections, findings, documents checked) |
| | and the property workspace's address; never its findings' quotes, its checkers or its scope's prose |
| `property.accounts[]` | number, roll acres, drawn acres, whether in the parcel inventory |
| `boundaries[]` | `kind` (survey, appraisal), `rings` (local), `rings_wgs84`, `acres` (measured), `source`, `read` |
| `wells[]` | see below |
| `formations` | `surfaces{unit}` (`grid`, `cross_validation`, `contours`), `picks[]`, `counts`, `method`, `is_not` |
| `water` | drillers' reports: `wells[]`, `source`, `z_basis`, `is_not` |
| `counts` | wells, by class, horizontal, under the property (all, drilled), surface on it, class A |
| `production` | wells with months held, fitted and allocated; the extracts read; the rules and assumptions |
| `legend`, `limitations`, `store` | the classes; what the scene cannot say; the wells store's dates |

## A well

| Field | Meaning |
|---|---|
| `uid`, `api`, `api8` | `tx:api:42xxxxxxxx`; display form; the Commission's eight digits |
| `class`, `class_name`, `construction` | A, B, C, D; how the path was made |
| `path[]`, `md[]` | vertices [x, y, z] and the measured depth at each (modelled for class B) |
| `segments[]` | each stretch's measured depths, basis and whether it is estimated |
| `perforations[]` | gross perforated interval: measured depths and its placed path |
| `surface`, `bottom`, `heel`, `toe` | locations (lon, lat, x, y; z where placed) |
| `derived` | kickoff TVD, build radius and rate, landing TVD, azimuth (true), model lengths, displacement |
| `checks[]` | the construction against records it did not use; records set aside |
| `assumptions[]`, `limitations[]` | what was assumed; what cannot be said |
| `depth_reference` | the elevation and its point (ground, kelly bushing, derrick floor; or the area's level) |
| `depths` | total depth, plug-back, perforations, lateral, displacement, permitted depth |
| `dates` | permit issued, spud (dossier), drilled, completed (original, current), filing received, first production |
| `survey_on_file` | directional survey or inclination report on file at the Commission; `held_here` false |
| `production` | the wells store's summary: basis, months, volumes, peak, shared, note, source |
| `production.monthly` | from the months held (PRODUCTION_ENGINE.md): `held`, `basis`, `leases`, `operators_now` |
| | each lease with its `operator_history`: [first month, last month, P-5 number] as the months were filed |
| | `metrics` (first months, peak, GOR, shut-in, water cut from a test, per 1,000 ft), `decline` (modelled) |
| | `allocated` (modelled; three rules, their range, the bores sharing), `also_on`, `dump`, `newest_month` |
| `completion` | FracFocus job, per-foot intensities, perforations, casing strings |
| `formations` | filed tops in canonical units with depth and subsea; the count of names not read |
| `landing` | the bench read against the surfaces, its distances, `near_boundary` or why none |
| `relation` | surface on the property; footage under it (plan, along hole, lateral, perforated) |
| | the dossier's flags; the P-16 tracts' acres; the check against the Commission's drawn line |
| `events[]` | kind, date, the date the record reached the Commission where known, source; an `operator_change` |
| | also carries the lease and the numbers before and after (`from_no`, `to_no`), with no arrival date |
| `documents[]` | links for a person (GIS viewer, W-1 query, wellbore query, completion records, P-16) |

## Operator profiles (`subsurface-operators-1`, `data/subsurface/operators/`)

| Field | Meaning |
|---|---|
| `no`, `p5` | the six-digit number; RRC's P-5 status code and last P-5 filed, as the operator store holds them |
| `current`, `reported_12` | operator of record in the twelve months; the operator store's twelve-month reading |
| `months` | first and last month filed under the number, and how many lease and gas well months |
| `production_by_year`, `production_before` | [liquids bbl, gas mcf] by year from 2005; the years before, summed |
| `entities` | leases and gas wells ever filed, now (oil, gas), transfers in and out |
| `counties{code}` | first and last month filed there, leases and gas wells now, active bores |
| `bores` | active, plugged on its current leases, historical (last number), horizontal |
| `completions_by_year`, `horizontals_by_year` | the bores' own completion dates |
| `lateral_ft`, `first12_liquids_per_1000_ft` | n, p10, median, mean, p90 (and medians by year from 2015) |
| `completion` | disclosures, fluid systems, acid, water and proppant a foot, disclosed water by year |
| `plays`, `landing_by_tops`, `landing_not_read` | the store's plays; units read where a filing brackets the depth |
| `concentration`, `expansion` | largest county's share of active bores; counties first filed in 36 months |
| `recent` | transfers [lease, month, in or out, other number] and completions [api, date, horizontal] |
| `bores/<county>.json.gz` | `now` and `last`: {api8: number} |
| table `subsurface_operator_watch` | workspace, number, since, items seen, note, user id, when |
| table `subsurface_notices` | workspace, kind (operator, alert, article), what it concerns, the items it reports, |
| | its summary, the provider and what became of it there, when it was read |
| table `subsurface_screens` | workspace, name, property id, the screen as stated (filters, a drawn area, a |
| | point), the API numbers matched when saved or last marked seen, user id, when, when seen |
| table `subsurface_stories` | workspace, property id, title, steps (each a view and the author's words), user id, |
| | when made and changed |

## Groundwater protection at a well (`GET /protection`, `protection.py`)

| Field | Meaning |
|---|---|
| `letter` | `depth_ft` (the latest dated letter's, else the deepest), `years` [first, last] or none, `field_rules` |
| `shoe` | the casing store's surface shoe `depth_ft` and `completion_year`; none before 2014 or without a record |
| `against` | `class` (within, above, below), `shoe_below_depth_ft` (shoe less depth), `said`; with both only |
| `dates_note` | a letter dated after the completion year, or undated letters, said so |
| `strings[]` | size in, weight lb/ft, depth set ft, stage tool ft, sacks, hole in, top of cement ft, as filed |
| `h15` | the latest H-15: `date`, `base_ft` (its base of usable water), `said` (its test) |
| `w3` | the latest W-3: date, its usable-water depth, total depth, plugs [top, bottom], where they lie against |
| | its own depth and the letters' (`against_its_depth`, `against_the_letter`), two flags, zones |
| `separation` | `to`, `how`, `interval_top_tvd_ft`, `distance_ft`, `tops_between[]` {unit, depth_ft}, `basis` |
| `injection[]` | a UIC well's `depth_ft` and `years` from its own letter, its interval's top and the distance |
| `water_wells` | the deepest water well within a mile of the surface location (drillers' report or TWDB), and |
| | `shoe_below_it_ft`: the shoe less its reported depth, negative where the water well reaches below the shoe |

## A cross-section (`GET /xsection`, `xsection.py`)

| Field | Meaning |
|---|---|
| `line` | `a`, `b` (feet east and north of the scene's origin), `length_ft`, `azimuth_deg` (A to B, from north) |
| `corridor_ft` | the corridor's whole width; a well's part within half of it either side is drawn |
| `wells[].pieces` | runs of [along ft from A, elevation ft above sea level, off ft], right of A to B positive |
| `wells[].perforated` | the completion's perforated part inside the corridor, the same way |
| `wells[].off_ft` | the least and most signed distance off the plane of the drawn part; `nearest_off_ft` |
| `wells[].geometry` | what the class makes the path: surveyed, approximate (estimated parts), planned |
| `wells[].landing` | the heel's unit (an inference from the interpolated tops), place and elevation |
| `wells[].surface` | a well of locations only: its surface location along the line and off it |
| `tops[]` | each interpolated surface sampled along the line; null outside its grid or its picks' hull |
| `tracts[]` | where the line runs in each tract of the survey drawing, by number; not ownership |
| `property_on_line[]` | where the line runs inside the property's survey polygon |

## Where a point lies (`GET /point`, `measure.place`)

| Field | Meaning |
|---|---|
| `point` | `x`, `y` (feet east and north of the scene's origin), `elevation_ft` (feet above sea level) |
| `below_scene_ground_ft` | below the scene's ground: the median of the filed elevations, no terrain model |
| `well.below_its_ground_ft` | below the picked well's own filed ground elevation |
| `property` | `inside` (on the edge counts as inside) and `edge_ft`, the distance in plan to the edge |
| `tract` | the survey drawing's tract holding the point, by section, block and abstract |
| `unit` | the unit by the interpolated tops, `below_top_ft`, the next unit, or `why` none is read |
| `unit.thickness_ft` | the unit's top less the next unit's top there: an isopach, not a measured thickness |

## Aquifer tops (`GET /aquifers`, `aquifers.py`)

| Field | Meaning |
|---|---|
| `surfaces` | each BRACS unit with six picks or more, its grid of elevations (feet above sea level), shallowest |
| | first; `said` says what the top is (the Dockum's base is the Permian redbeds' top) |
| `summary[].at_origin_below_ground_ft` | the surface below the scene's ground at its origin |
| `summary[].cross_validation_mae_ft` | the mean miss when each pick is left out and the rest predict it |
| `wells[]` | each BRACS well used: its number, place, land surface elevation, distance and its picks |

## Groundwater observations (`GET /groundwater`, `groundwater.py`)

| Field | Meaning |
|---|---|
| `well` | TWDB's state well number; the owner, the driller and other well numbers are not kept |
| `levels.usable` | readings a change is reckoned from: a depth, publishable, no remark against it |
| `levels.no_measurement` | rows TWDB holds with no depth (status No Measurement): counted, never nought |
| `levels.change_ft` | last usable depth to water less the first: positive where the water stood deeper |
| `series[]` | [date, depth to water ft, status]: P publishable, Q questionable, N none; r a remark |
| `quality.latest.<analyte>` | the latest result that says something: `v`, or `lt` with its `limit`, with `d` |
| `quality.tds_class` | the latest measured total dissolved solids in TWDB's class (BRACS lookup) |
| `quality.above[]` | a measured latest value above EPA's standard, with the standard and what it is |
| `summary.windows[]` | the change at wells read in both years: median, range, deeper at, shallower at |

## Groundwater districts (`GET /districts`, `districts.py`)

| Field | Meaning |
|---|---|
| `lies_in` | the districts whose polygons hold the property's centre on TCEQ's layer; empty outside them all |
| `property[].share` | the share of the property's drawing inside each district |
| `districts[].edge_ft`, `edge_bearing` | the nearest point of a district's boundary from the centre |
| `districts[].lines` | its boundary inside the square, in the scene's frame (feet), thinned 50 ft to draw |
| `vintage` | the layer as read, and the newest boundary change recorded on it |

## Pipelines (`GET /pipelines`, `pipelines.py`)

| Field | Meaning |
|---|---|
| `lines[].commodity`, `system_type`, `status` | as the layer gives them, where every word is a known one; else null |
| `lines[].status_class` | in service, abandoned, other (idle, removed and the like) or not stated: never assumed |
| `lines[].diameter_in` | the layer's diameter, inches (an outside diameter: 4.5 is a 4-inch line); null where none |
| `lines[].t4`, `t4_miles`, `p5` | the T-4 permit number and its miles, the operator's P-5 number; never a name |
| `lines[].length_ft` | its length inside the square, on the layer as held |
| `lines[].to_property_ft`, `nearest_bearing` | from the property's drawing (or its centre), and where |
| `lines[].crosses_property`, `on_property_ft` | the layer's drawing over the survey's, and its length on it |
| `lines[].draw` | its course inside the square in the scene's frame (feet), thinned 10 ft to draw |
| `summary.nearest_in_service` | the nearest line in service of each commodity |
| `summary.operators[].in_index` | whether the operator index (wells and leases) holds the number too |
| `nearest_pipeline_ft` (screener) | to the nearest line in service; null where the read does not reach all round |

## Supply leads (`GET /supply`, `supply.py`)

| Field | Meaning |
|---|---|
| `tracts[].section`, `block`, `abstract` | the tract on the Commission's survey drawing, by number; never a name |
| `tracts[].is_property`, `from_property_mi` | whether it holds the scene's centre; its gap from the property |
| `tracts[].planned` | horizontal permits within `planned_mi` of its centre, no completion on file, and their demand |
| `tracts[].groundwater` | TWDB wells within 2 mi: with levels, median latest depth to water, aquifers, salinity |
| `tracts[].drillers_reports` | drillers' reports within 1 mi, and the median tested yield where a test is filed |
| `tracts[].pipeline_ft` | the nearest line in service from its centre; null where the read does not reach |
| `questions`, `verification` | what every lead still needs; the same for each |

## Where completion water comes from (`GET /sources`, `sources.py`)

| Field | Meaning |
|---|---|
| `filed.*.jobs`, `with_table` | jobs with base water reported; how many file a FracFocus 4.0 water-source table |
| `filed.*.shares[]` | each category in FracFocus's own words: its share of the tabled water, weighted by job |
| `filed.*.full` | whether the year is complete in the held store; the newest year is a part year |
| `planned.rows[]` | the planned demand within 6 mi in the newest full year's filed county mix: an estimate |
| `planned.fresh_bbl`, `fresh_pct` | the part the tables class as under 1,000 mg/L TDS: an estimate, not a purchase |
| `planned.unknown_jobs_pct` | that year's jobs filing no table: their source is unknown, never taken as fresh |
| `round.supply_wells` | TWDB drillers' reports filed for rig supply and fracking supply within 5 mi, counts only |
| `round.produced_water` | disposal wells within 5 mi reporting daily injection through TexNet, and the barrels |
| `round.reclaimed_water.outfalls[]` | permit, outfall and NPDES numbers, distance, and the reported mean discharge |
| `round.discharge_applications` | pending applications to discharge treated produced water: numbers and dates |
| `round.published_charge` | University Lands' nearest section by number and its published charges for its land |
| `operators.rows[].operator` | a number on the county's bores (P-5), never a name |
| `operators.rows[].produced_pct`, `fresh_pct` | its jobs' tabled water as filed; null where none filed a table |
| `operators.jobs_unmatched` | jobs on bores the operator store does not place with any number |
