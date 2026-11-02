# The Parcel Assembly Engine

> "Build me a contiguous 400–700 acre site within 5 miles of the Navo substation."

The index holds every Texas parcel's centroid, acreage and engine fields, but
no outline, and a site of several hundred acres is seldom one account. The
assembly engine (`platform/etl/assembly.py`; the portal's Assemble page and
`POST /api/assemble`) turns that ask into ranked assemblages of adjoining
tracts, each with its union outline, the parcels it takes and the issues a
buyer would raise.

## How it reads contiguity

1. **Candidates.** Every parcel of five acres or more inside the radius, from
   the index, with its flood, floodway, slope, wetland, road, transmission,
   substation, footprint, city, homestead, exemption, rollback and tenure
   fields. Fee-owned public land is left out.
2. **Outlines.** TxGIO's most-recent StratMap parcel service (the 2025 rolls)
   answers an envelope with every polygon inside it, 2,000 at a time. The
   radius is walked in cells of about two kilometres, only the cells that
   hold a candidate's centroid are asked, and a cell that hits the cap is
   tiled finer. Each cell is cached on disk (`cad_local/outlines/cells`) so
   the second search of an area is instant. The record's owner name is
   hashed with a secret kept on the box and the hash is all that is kept —
   enough to count distinct owners inside one assemblage, useless to anyone
   as a name.
3. **Matching.** A polygon meets its index record by county and account
   digits; where the 2025 layer writes the account differently, the polygon
   under the centroid stands in when its size agrees within a factor of two.
   A candidate with no polygon at all becomes a circle of its own acreage and
   every assemblage that uses it says so.
4. **The touching graph.** Polygons within four metres touch; polygons within
   forty-five metres but not touching are "across a road" — a county road
   between tracts is not contiguity, and the assemblage counts it as a road
   gap to cross with a permit or a bridge.
5. **Growth.** From every worthwhile seed (the largest, least-flooded tracts
   first) the engine adds the touching neighbour with the best acres × quality
   until the window is reached — a road-gap neighbour only when nothing
   touches — and keeps a set that lands inside the window or overshoots the
   ceiling by under fifteen percent on its last parcel.
6. **Ranking.** Fit to the window (30%), acquisition complexity (20%: owners,
   tracts, road gaps), flood and floodway share (15%), road frontage (10%),
   substation distance (10%), compactness (10%) and built footprint (5%).
   An assemblage that shares half its acreage with a better one is a
   variation and is not listed twice.

## What comes back

Rank, score, acres, tracts, owners, a complexity label (low: one owner and no
road gap; medium: up to three owners and one gap; high: more), the tracts with
a public road within their own radius, the area-weighted flood and floodway
shares, the mean grade, the mapped building footprint, the nearest substation
and transmission line, the compactness, the facts and the issues in the
engine's voice, the parcels with links to their Site Intelligence pages, and
the union outline as GeoJSON for the map.

On the real index the ask above reads 982 candidates within five miles of
Navo, 879 of them with the district's outline, grows 298 assemblages and
keeps ten; the best is 516 acres in two tracts from two owners, both with a
road at the line, 8% in the floodplain, in about a hundred seconds the first
time.

## What it is not

Every input is a screen. The outlines are the appraisal districts' drawings
for the 2025 roll, not surveys; the flood, slope and footprint shares are the
passes' centroid reads weighted by acreage, not clipped to the polygon (that
is the next item on the roadmap); "owners" counts distinct names on the roll,
not a title search; a road gap is a mapped gap between polygons, and an
easement or a private crossing may already exist. The engine says which
tracts stand in as circles and where the roads are, and the aerial on each
tract's page shows the rest.
