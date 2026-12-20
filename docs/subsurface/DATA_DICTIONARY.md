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
| | `metrics` (first months, peak, GOR, shut-in, water cut from a test, per 1,000 ft), `decline` (modelled) |
| | `allocated` (modelled; three rules, their range, the bores sharing), `also_on`, `dump`, `newest_month` |
| `completion` | FracFocus job, per-foot intensities, perforations, casing strings |
| `formations` | filed tops in canonical units with depth and subsea; the count of names not read |
| `landing` | the bench read against the surfaces, its distances, `near_boundary` or why none |
| `relation` | surface on the property; footage under it (plan, along hole, lateral, perforated) |
| | the dossier's flags; the P-16 tracts' acres; the check against the Commission's drawn line |
| `events[]` | kind, date, the date the record reached the Commission where known, source |
| `documents[]` | links for a person (GIS viewer, W-1 query, wellbore query, completion records, P-16) |
