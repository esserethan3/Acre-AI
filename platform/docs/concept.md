# The Site Concept Generator — a program on the measured ground, conceptually

`geometry.py` measures the tract on its own outline and `pads.py` finds the
rectangles a building can stand on (`platform/docs/geometry.md`,
`platform/docs/pads.md`). `platform/portal/concept.py` takes a program and
lays it out on that ground: the buildings on the pads with their courts,
yards and parking, an on-site substation by the transmission corridor that
crosses the tract, detention sized to the impervious area and placed by the
flood ground, a perimeter buffer, an entrance drive from the road frontage,
and the acres left over. **Every answer is labelled conceptual** — a
program placed by planning rules of thumb, not a site plan.

## Programs and their rules of thumb

| Program | Size | Building | Bands | Parking | Substation | Detention | Buffer |
|---|---|---|---|---|---|---|---|
| Data center | MW | 9,000 sq ft of hall and support per MW, in halls of up to 300,000 sq ft at 3:1 | a generator and mechanical yard along one long side, 45% of the hall's short side | 0.5 spaces per 1,000 sq ft | 3 acres + 0.03 an MW, on the free ground nearest the transmission corridor | 12% of the impervious area | 100 ft |
| Distribution building | sq ft | one cross-dock of up to 1.5M sq ft at 2.5:1 | 185 ft truck courts on both long sides | 1.0 per 1,000 | none | 10% | 50 ft |
| Manufacturing plant | sq ft | one plant of up to 800,000 sq ft at 1.8:1 | a 120 ft shipping yard on one long side | 1.5 per 1,000 | 1 acre | 10% | 75 ft |
| Solar array | MWac (blank: the ground's capacity) | arrays at 6.5 acres an MWac on the buffered net less the roads | — | — | 3 acres by the corridor, plus a 6-acre O&M yard and laydown | — | 50 ft |

The rules are in `PROGRAMS` with their basis in a comment beside each; a
number a customer's engineer wants changed is one line.

## The layout, in order

1. The net polygon is inset by the program's buffer; the pads are found
   again at that setback (`pads.generate`).
2. Each building block — the hall with its bands and 33 ft end aprons — goes
   on the first pad that holds it, either way round, at the pad's end
   nearest the road frontage; parking is cut from the free ground nearest
   the access point; what is left of the pad is its largest remaining
   rectangle, so blocks never overlap.
3. If a block finds no pad the program does not fit; the note says how big
   a building the largest pad holds at this layout, and what all the pads
   hold together.
4. A plant keeps an expansion pad half its footprint beside it.
5. The substation is a square of its acres cut from the largest free
   rectangle's corner nearest the transmission corridor (the frontage, or
   the centre, when none crosses).
6. Detention, sized to the impervious area plus internal roads, is cut from
   the free ground nearest the flood exclusion.
7. The entrance drive runs from the frontage point nearest the parking (or
   the building) as a 40 ft strip; without mapped frontage no drive is
   drawn and the note says access is by easement.
8. The buffer ring and the acres left over close the table.

On a 1 km square: a 150 MW data center places five 949 × 316 ft halls with
a 4.5-acre substation on the corridor's side and a drive from the south
road; a 1.2M sq ft cross-dock is one 1,732 × 693 ft building with two
185 ft courts and 1,200 spaces; 6M sq ft does not fit and the note says what
does; solar reads about 32 MWac. Bastrop R71307: a 150 MW campus in five
halls with the substation short of its acres (the note says so), a 1.2M sq
ft cross-dock with 123 acres left over, about 25 MWac of solar.

## Where it goes

- **The site page** — under the pads: a program picker and a size, "Lay it
  out"; the verdict, the elements table with a colour swatch per kind, the
  notes; the elements drawn on the pads map (buildings blue, yards grey,
  parking light grey, substation red, detention blue, drive dark, buffer
  green, arrays amber, expansion lilac) with a popup per element.
- **`GET /api/site/{county}/{apn}/concept.json?program=&value=`** —
  computed on request from the cached geometry in about a second, not
  cached; the answer carries the concept, the elements without their rings,
  the elements as a GeoJSON FeatureCollection, and the program list.
  `{"concept": null, "why": ...}` until the parcel is measured; a program
  outside the four or a size that is not positive is a 400.

The concept is not written to the memo: it is a what-if a user draws, not a
fact about the parcel.

## What it is not

A concept: no civil design, no grading, no utility routing, no zoning,
setback or coverage determination, no fire-access review. The layout is
greedy and deterministic — the largest pad first, the block at the end
nearest the road — and an engineer will find more roof with a different
split. Its inputs carry the geometry's limits: the outline is the
district's drawing; the flood zones, wetlands and easements are maps, not
surveys.
