# Title and Easement Intelligence — the encumbrance layer

What sits on a tract before a buyer's deed does: the transmission line's
easement, the pipeline's, the regulatory floodway and the floodplain the
permit governs, the mapped wetlands, a drainage corridor along every mapped
stream, the building line off a road's right-of-way — and, from the data
room, what the title commitment's Schedule B says is of record. The layer
draws each of them on the parcel's own outline, states the acres each
takes and the acres they take together, matches the recorded exceptions
to the mapped corridors, and says which side of the ledger is missing
what: a corridor the commitment does not mention, an easement of record
no public layer locates.

`platform/portal/encumbrances.py`. Public corridors first, recorded
documents after — and every answer says the widths are typical, the
outline is the district's and the instruments govern.

## The mapped side

The layer is built from the geometry measurement the site already holds
(`platform/docs/geometry.md`) — nothing is fetched again except the
streams — so it exists only once the parcel is measured on its outline
with every layer answering.

| Kind | Drawn from | Width or extent | Excludes ground |
|---|---|---|---|
| Transmission-line easement | each HIFLD line crossing the outline, the crossing's own path | a typical easement by voltage (100 ft at 138 kV, 150 ft at 345 kV — the geometry's `row_m`) | yes |
| Pipeline easement | each Railroad Commission pipeline in service crossing the outline | 50 ft | yes |
| Regulatory floodway | FEMA NFHL, the floodway polygons clipped to the outline | as mapped | yes — no fill, no structures (44 CFR 60.3(d)) |
| 1% annual chance floodplain | FEMA NFHL, the SFHA outside the floodway | as mapped | no — fill needs a permit and a no-rise; insurance |
| Mapped wetland | the USFWS wetlands inventory clipped to the outline | as mapped | yes — Section 404 |
| Drainage corridor along a mapped stream | USGS NHD flowlines (perennial, intermittent, ephemeral, named artificial paths) crossing the outline | 50 ft each side, a typical county drainage easement | yes |
| Building line off the road right-of-way | the road frontage the geometry measured (TxDOT or OpenStreetMap centreline at the boundary) | 25 ft inside the boundary along the frontage — measured from the tract's own line, not the centreline | no — a rule, not an easement |

The 0.2% zone and the steep ground are constraints on the geometry card,
not encumbrances, and are left off. Each item carries its acres, its share
of the tract, a detail line ("345 kV, Oncor; 2,795 ft across the tract at
a 150 ft easement"), its source and its rings; the layer's `encumbered_acres`
is the union of the excluding kinds, so a pipeline under a transmission
line is counted once.

The streams are the one new read: `hydro.nationalmap.gov` (the NHD
flowline service the streams pass uses), asked once per site with the
outline's box padded by 200 m, cached beside the geometry as
`<apn>.streams.json`. A reach within 200 m of the boundary that does not
cross it is named with its distance — "the nearest, Colorado River
(perennial), runs 193 ft off the boundary" — because a riparian line is a
survey question and a navigable stream's bed is the State's. When the
service does not answer, the layer draws everything else and says the
streams were not read; the next look asks again.

## The recorded side

The data room's title commitment (`platform/docs/data-room.md`) is read for
its Schedule B, and each finding is placed against the map:

| Finding of record | Placed as |
|---|---|
| a pipeline easement; a transmission-line easement | **recorded and mapped** when a corridor of that kind crosses the outline; **recorded, not mapped** when none does — locate it on the survey |
| a utility, drainage or access easement; no access; an encroachment | recorded — on the whole tract; the survey and the instrument say where |
| a mineral reservation or severed estate; a surface-use waiver; an oil and gas lease; restrictive covenants; a lien | recorded — a condition of the tract, not a corridor |
| — | a mapped transmission line or pipeline with **no exception read** in the commitment: ask the title company for the instrument, or the line stands on a prescriptive claim |

Findings reach the layer by key and label only. An excerpt never leaves
the room; the layer, the site payload, the memo and the map carry the
labels.

## Where it shows

- **The site page.** Under the pads on the geometry card, "Title and
  easements": the layer drawn on the map in a colour per kind (dashed,
  under the pads), a table of the corridors with acres and detail, a
  second table of what the commitment says against what the map shows,
  and the facts. A click on a corridor names it.
- **The Site Readiness Engine.** The development read states the
  encumbered share as a fact — "encumbrance layer: 5% of the outline under
  a mapped corridor, floodway, wetland or drainage strip (transmission-line
  easement, pipeline easement, regulatory floodway) — typical widths on
  public layers; the instruments govern" — and asks for what the map and
  the commitment disagree on, or for the commitment itself when the room
  has none. No points move: the net developable acres already took the
  corridors out, and a recorded exception took its weight when the room
  read it.
- **The memo.** Section 11, "Encumbrances": the fact, the corridor table,
  the recorded table, the notes.
- **The API.** `GET /api/site/{county}/{apn}/encumbrances.json` — the
  summary, the GeoJSON `features` (a MultiPolygon per item with its colour),
  the facts and the legend; `fetch=0` reads the cached streams only. The
  site payload carries `encumbrances` (without rings) and
  `encumbrance_facts`; the monitor's re-score reads the cached layer.

## What it is not

A survey. The widths are typical, the outline is the appraisal district's,
the lines are HIFLD's and the Commission's, the flood polygons are FEMA's
and the reaches are 1:24,000 centrelines. The recorded instruments, the
survey and the jurisdiction's ordinance govern; a setback is a rule, not an
easement, and the floodplain is a permit, not a bar. A finding the data
room's reader did not catch is not absent — the commitment is read by
regular expression, and a corridor with no exception read is a question,
not a conclusion.

Tests: `platform/etl/test_etl.py` ("title and easement layer") draws every
kind on a synthetic square and checks the acres, the union, the matching
and the facts; `platform/portal/test_portal.py` runs the route on the
stubbed geometry after the data room's commitment and checks the payload,
the development read and the memo.
