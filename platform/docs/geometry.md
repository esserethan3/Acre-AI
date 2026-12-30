# Parcel geometry — the tract measured on its own outline

Every statewide pass reads a parcel-sized circle on the centroid, and every
row says so: "within a parcel-sized circle of the centroid", "the circle is
not the parcel". Where the district's outline is held — `outline.py` caches
it on the site page's first look — `platform/portal/geometry.py` measures
the tract itself, and the headline is **net developable acres**.

The outline is asked of TxGIO's map service. Since 2026-12-30 the index holds
one of its own for every tract of 40 acres and more, thinned to within two
metres (`landingest.outline_pieces` sorts its rings into pieces and holes), and
it stands in where the service does not answer or draws another tract than this
one: a centroid that lies in a neighbour's bend used to leave the page with the
neighbour's polygon, or with none.

## What is measured

| Layer | Source | What the polygon gets | Subtracted from the net? |
|---|---|---|---|
| Regulatory floodway | FEMA NFHL, one envelope query at the site's bbox (`hazards.fema.gov`) | acres of floodway inside the outline | yes — no fill, no structures (44 CFR 60.3(d)) |
| 1% annual chance floodplain (SFHA) | the same query: `SFHA_TF = T` or zones A/AE/AH/AO/A99/AR/V/VE | acres inside, and the acres beyond the floodway | yes — fill needs a permit and a no-rise; a lender's insurance |
| 0.2% annual chance zone | the same query: zone X, "0.2 PCT" | acres inside | no — reported: freeboard and insurance, not a ban |
| FEMA's Base Level Engineering estimate, 1% and 0.2% — only where FEMA's zones leave the tract unmapped | FEMA Region 6's estimated base flood elevation service: the BLE pass's county cache where it covers the site's bbox, else the pass's own pull (`ble_bulk.pull_county`) there | acres in the estimated 1% floodplain on the unmapped ground and in the 0.2% beyond it; the studies read and the share of that ground they cover | no — reported under the class `estimate`: an approximate study, not a regulatory map (`usable-acreage.md`) |
| Mapped wetlands | the USFWS National Wetlands Inventory geodatabase on this host (the wetlands pass's `KEEP` types) | acres, count and types inside | yes — Section 404; not a jurisdictional determination |
| Ground over 15% grade | USGS 3DEP at 10 m, one `exportImage` window padded 60 m, Horn slope, cells over 15% vectorised | acres over 8% and over 15%, mean and p90 grade | the 15% cells, yes — cut and fill beyond a pad's budget |
| Transmission easements | the HIFLD lines the grid pass cached for the county (`.grid_<County>.json`) | each line's crossing length and a corridor at a typical easement width by voltage (345 kV 150 ft, 230 kV 125 ft, 138/115 kV 100 ft, 69 kV 80 ft, distribution 60 ft) | yes — the recorded grant governs |
| Pipeline easements | RRC pipelines in service in the bbox (`gis.rrc.texas.gov`), the pipeline pass's own pull | each line's commodity, operator, diameter, crossing length and a 50 ft corridor | yes — the recorded grant governs |
| Mapped building footprints | Overture centroids and areas inside the outline (`outline.footprints_inside`) | count, square feet, acres of roof | no — reported; a plan around them or a demolition line |
| Road frontage | the TxDOT state system from the highway pass's cache and OpenStreetMap's drivable ways from the drive-time extract | the boundary length within 20 m of a centreline, by road; the share of the boundary beside a road | — |

The outline is projected to a local azimuthal equidistant frame on its own
centre, so acres are true to a few parts in ten thousand across a tract. The
exclusions are unioned in the order of the table, and each constraint is
reported twice — its gross acres inside the outline and the acres it *adds*
beyond the constraints above it — so the table sums to the total excluded and
a reader sees where the acres went. The net polygon and the exclusion polygon
are kept (simplified to 2 m) for the pad generator (`platform/docs/pads.md`) and the map.

## What the answer looks like

> net developable 205.7 of 235.7 acres on the outline itself (87%) — taken
> out: regulatory floodway 3.0, 1% annual chance floodplain 21.4, ground over
> 15% grade 0.3, transmission easements 5.5, pipeline easements 3.5; the
> developable ground is in 5 pieces, the largest 174.6 acres
>
> 214.3 acres more in the 0.2% zone — freeboard and a lender's insurance, not a ban
>
> grade on the tract: mean 0.8%, p90 2.1%; 1.5 acres over 8% and 0.2 over 15% (3DEP at 10 m)
>
> a 345 kV line crosses the tract for 2,795 ft (Oncor); about 5.5 acres at a 150 ft easement
>
> a crude oil line (Magellan, 18 in) crosses for 3,005 ft; about 3.5 acres at a 50 ft easement
>
> no mapped road runs along the boundary — access is by easement or a private drive; the survey settles it

(Bastrop R71307 on 8 September, 5 seconds.)

## Where it goes

- **The site page** — the Parcel geometry card, filled after the outline
  arrives: the net as a verified fact, the constraints table, the crossings,
  the frontage, what was not measured.
- **The readiness engine** — `site_payload` overlays `geometry.*` on the
  record before the engine runs, so the development read states "net
  developable X of Y acres measured on the district's outline itself" as a
  fact and takes eight points off a tract under half developable.
- **The rows at the property line** — `property_line` and
  `property_line_wells` (`platform/etl/propertyline.py`) measure from the held
  outline as soon as it is there, whether or not its layers have answered, and
  only where its number or its acres tie it to this account
  (`outline.confirmed`); until then from the index's own outline, or from a
  circle of the acres for a tract under 40. A page drawn before the outline
  came draws the two rows again, and the evidence register's copy of them, from
  `outline.json`'s `lines`.
- **The budget** — the Development Cost Estimator's developed acres are
  capped at the net where it is measured, and the note says so.
- **The memo** — section 9 carries "Parcel geometry — net developable acres"
  with the table and the facts.
- **`GET /api/site/{county}/{apn}/geometry.json`** — `fetch=1` (default)
  measures on the first look and reads the cache after; `fetch=0` reads the
  cache only; `{"geometry": null, "why": ...}` without an outline. The answer
  carries the measurement, the facts, and the net and excluded polygons as
  GeoJSON MultiPolygons. `outline.json` and `pads.json` draw the outline as a
  Polygon, or as a MultiPolygon where the tract is drawn in several pieces.

## Cache and failure

The answer is cached under `ACRE_GEOMETRY` (default `cad_local/geometry/<County>/<apn>.json`, never in git)
**only when every layer answered**. A layer that did not — FEMA, 3DEP or the
RRC out of reach, the wetlands inventory not on this host — is named on the
answer ("not measured on this look: slope — nothing subtracted for it"), the
net is computed from what was measured, and the next look asks again. The
DEM window is fetched to a temporary file under the cache directory and
removed. One cache serves every customer of a portal, so an answer tells
the month in which the tract was measured and not the day: the day would
tell one customer when another had looked at it.

## What it is not

Not a survey: the outline is the district's drawing for the roll. Not a
delineation: the wetlands are an inventory drawn from imagery. Not a flood
study: the zones are FEMA's map at its own precision. Not a title search:
the easement widths are typical grants, and the recorded instruments govern.
The net subtracts the mapped constraints only — not setbacks, detention,
internal roads or a jurisdiction's buffers; the pad generator and the site
concept take those.
