# Buildable pads — the largest rectangles on the developable ground

`platform/portal/geometry.py` leaves the net developable polygon: the
district's outline less the floodway, the 1% floodplain, the mapped
wetlands, the ground over 15% and the transmission and pipeline corridors
(`platform/docs/geometry.md`). `platform/portal/pads.py` answers the next
question: how big a building can stand on it?

## Method

For every contiguous piece of the net, largest first:

1. inset the piece by a **10 m setback** — a drainage strip, a fence line,
   a perimeter road;
2. rasterise it on a **5 m grid** (coarsened past 90,000 cells so a
   5,000-acre tract still answers in seconds) and, at each of **36 headings**
   five degrees apart, find the largest rectangle of free cells by the
   histogram method (O(rows × cols) per heading);
3. keep the largest over the headings as **pad 1** — its acres, its long and
   short sides in feet, the bearing of its long axis, its polygon;
4. take the pad out of the piece with a **15 m separation** — a fire lane, a
   swale — and look again for pad 2, 3 … until the next rectangle is under
   **2 acres** or narrower than 30 m, or six pads stand.

The answer reads "largest buildable pad 89.1 acres, 2,133 × 1,821 ft; second
22.4 acres (1,099 × 886 ft); third 5.1 acres … — 127.9 acres of pad on 205.6
developable (62%)" (Bastrop R71307). On a 1 km square the pad is the square
10 m inside its edge, 237.3 acres at 3,215 ft a side; on a rectangle turned
30° the pad is found at 30° and nearly filled; on an L the two arms come out
as two pads, the long arm first. The search is greedy — the largest first — so
a plan that splits the ground differently can fit more roof; the notes say so.

## Where it goes

- **The site page** — under the Parcel geometry card once every layer has
  answered: the fact line, a map (the outline in cyan, the ground taken out
  in red, the developable ground in green, the pads in amber with their rank
  and acres; a named region, with the same pads in a table beneath it), and
  the table — pad, acres, long × short, the long axis's bearing, the piece.
- **The readiness engine** — the development read states "largest buildable
  pad 89.1 acres (2,133 × 1,821 ft) inside the developable ground, 6 pads of
  two acres or more" as a fact once the pads are built.
- **The memo** — section 9, after the geometry table: the fact and the pads table.
- **`GET /api/site/{county}/{apn}/pads.json`** — builds the pads on the
  first call from the cached geometry (the measurement must be complete)
  and reads the cache after; the answer carries the pads as a GeoJSON
  FeatureCollection with the outline, the net and the excluded polygons.
  `{"pads": null, "why": ...}` until the parcel is measured.

The pads are cached beside the geometry (`cad_local/geometry/<County>/<apn>.pads.json`,
never in git) and rebuilt when the geometry is re-measured.

## What it is not

A pad is a rectangle of ground with nothing mapped against it. It is not a
graded site: the geotechnical read, the drainage design, the fire lanes,
parking, and a jurisdiction's setbacks and coverage limits all take from
it; the site concept lays those out for a program. Its inputs carry the
geometry's limits — the outline is the district's drawing, the wetlands an
inventory, the flood zones FEMA's map, the easement widths typical grants.
