# The Texas minerals + parcels map

An offline, no-subscription map of Texas GLO mineral and energy leases drawn over
StratMap parcel ownership, with county boundaries and a click-through detail
window on every feature.

```
GLO downloads (data/agol_v2/*.geojson) ─┐
                                        ├─→ bulk/build_tx_map.py ─→ app/tx/ ─→ app/minerals.html
parcel slices (map_data/parcels/*.json) ┘         (thin + split)
                                                       ↑
                              Census TIGERweb ─────────┘  (county boundaries)
```

---

## Run it

Two commands. The first is slow and runs once; the second is instant.

```bash
# 1. Build. Point at wherever the two source directories actually live.
python3 platform/bulk/build_tx_map.py \
    --minerals "C:/Users/jacob/OneDrive/Desktop/Texas GLO Project/data/agol_v2" \
    --parcels  "C:/Users/jacob/OneDrive/Desktop/Texas GLO Project/map_data/parcels"

# 2. Serve. The map is at localhost:8080/minerals.html
python3 -m http.server -d platform/app 8080
```

On Windows PowerShell, use forward slashes or double the backslashes, and
remember that `&&` is not a statement separator — put the commands on two lines.

**It must be served over HTTP.** Double-clicking `minerals.html` opens it as
`file://`, where the browser blocks `fetch` and no layer can load. The map
detects this and tells you so rather than showing an empty rectangle.

Both source flags are optional and independent. `--minerals` alone builds the
lease layers; `--parcels` alone builds ownership; the manifest merges, so you can
run them on different days without losing the other half.

---

## What the build does, and why

Neither source is viewable as it stands. `map_data/parcels` is one GeoJSON per
county carved out of an 11.8 GB GeoPackage of 13.3 million parcels; `agol_v2` is
~26 dumps of GLO ArcGIS services. An early attempt at this map rendered 2,000
polygons per layer into a single page and produced **103 MB of HTML that would
not open** — browsers give up somewhere under 20 MB.

So the build does three things:

| | | |
|---|---|---|
| **Simplify** | Douglas-Peucker at a metre tolerance | Z dropped, coordinates rounded to 5 decimals (~1 m), rings under `--min-area` dropped instead of drawn as noise |
| **Thin** | 41 parcel columns → ~12 | Owner, acreage, value, legal description, lease status. The rest is GIS plumbing |
| **Split** | one file per county | Fetched only when that county scrolls into view |

The third is the one that matters. Nothing ever loads the state at once, which is
why 253 counties of parcels sit behind a map that opens instantly.

### Tolerances

Defaults are tuned to how each layer is actually looked at. Parcels are viewed
close in, where 8 m of error is invisible but 60 m would visibly move a boundary.
Lease blocks are viewed statewide.

| Flag | Default | |
|---|---|---|
| `--parcel-tolerance` | 8 m | |
| `--mineral-tolerance` | 60 m | |
| `--county-tolerance` | 200 m | verified to hold county area within 0.5% |
| `--min-area` | 400 m² | drop slivers |
| `--max-parcel-features` | 4000 | per county |
| `--max-mineral-features` | 12000 | per theme |
| `--max-mb` | 400 | skip source files bigger than this |

When a cap bites, the build keeps the **largest** features, not the first ones
written. The source files are in whatever order ArcGIS pagination returned, so
"the first 4,000 parcels" is an arbitrary corner of a county. Sorting by extent
keeps the tracts a land buyer is looking for — the same bias the engine already
has, since it scores 100+ acre dirt rather than city lots.

### Resumability

A county already built is skipped, so an interrupted run picks up where it
stopped. `--force` rebuilds. This matters at 253 counties.

---

## The map

Red on black, per spec. The palette is deliberately narrow: near-black basemap,
**bone** parcels, and every mineral theme a different red — themes are separated
by value and saturation because there is no second hue to spend.

- **Layer toggles** for every theme the build found, with feature counts.
- **Parcels load lazily** at zoom ≥ 11, one county at a time, with an 8-county
  LRU cap. Below that zoom they are noise and megabytes.
- **Minimum-acres filter.** A parcel with no recorded acreage is shown at the
  zero setting and hidden once a floor is set — an unknown acreage cannot be
  asserted to clear a threshold.
- **Click anything** for a detail window: owner, situs, acres, market/land/
  improvement value, legal description, mail state, acquisition date; or lease
  number, status, lessee, operator, term.
- **County search** jumps the viewport.

Parcels draw *under* the mineral layers. A lease is the thing being read here and
a parcel is the substrate it is read against; drawing ownership on top would hide
the exact overlap the map exists to show.

Clicks resolve in a fixed priority — points, then lease blocks, then parcels —
rather than by which layer registered its handler last. Parcel layers register
lazily as counties scroll into view, so handler order would otherwise mean
clicking a groundwater well on top of a parcel returned the parcel. Layers
toggled off do not swallow clicks.

---

## Things learned the hard way

Recorded so they are not rediscovered.

**Parcel field names are not one thing.** A county carved out of the StratMap
GeoPackage carries the state's own names (`OWNER_NAME`, `GIS_AREA`, `SITUS_ADDR`);
a county that came through an earlier six-column export carries `owner`, `acres`,
`address` instead. Code that names only the first set does not degrade — the
minimum-acres filter has to name the acreage field to compare against it, so
against the second kind it matches nothing and the slider empties the map rather
than filtering it, silently. The build detects which spelling each county actually
carries and records it in `index.json` as `acre_field` / `owner_field`; the viewer
resolves by alias and falls back to the full list for older manifests.

**GDAL is not available on Python 3.14.** `pip install fiona` fails with
`A GDAL API version must be specified`, and geopandas follows it down. There are
no wheels. `pyogrio` (0.13.0) works and is what carved the GeoPackage into
per-county files. Everything in `build_tx_map.py` and `tx_geom.py` is **pure
stdlib** — no shapely, no GDAL — specifically so this step cannot break again.

**`pyogrio.list_layers()` returns a numpy array,** so `if not layers` raises
`ValueError: truth value of an array with more than one element is ambiguous`.
Use `len(layers) > 0`.

**The basemap must not be able to block the data.** MapLibre's `load` event waits
for the first visually complete render, which includes basemap raster tiles — so
behind a proxy that blocks the tile CDN, `load` never fires and the local layers
never load either, leaving the map on "Loading…" with every file it needs sitting
on disk. `map.isStyleLoaded()` is no better: it reports false while any source
still has tiles in flight. The viewer instead probes for a layer it declared
itself, which depends on nothing over the network. This was observed, not
theorised, and `bulk/test_tx_map.py` pins it.

**The label glyphs were a second, quieter CDN dependency — and a dead one.**
Symbol layers render from glyph atlases named by the style's `glyphs` template,
and the cartocdn template both viewers used returns 404 (the fonts moved hosts):
the county names and rank numbers were failing online, not just offline, with
nothing but a console line to say so. The two atlases the viewers need are now
vendored at `app/vendor/glyphs/` (provenance in the README beside them), stored
uncompressed because `http.server` sends no `Content-Encoding`. Each `text-font`
names exactly one font — a multi-font stack requests a comma-joined composite
that only a glyph *server* can assemble.

**Emoji in logging dies on a cp1252 console** (`UnicodeEncodeError`). Run
`python -X utf8 script.py`, or set `$env:PYTHONIOENCODING="utf-8"`. No script
here prints emoji.

**Delta County (FIPS 48119) parcels were never downloaded** — repeated connection
resets, then a 403, and the run was deliberately continued without it. The county
appears in the boundary layer, as it should; it simply has no parcels. Everything
here handles a missing county without special-casing.

---

## Sources and licence

Endpoint-level detail — which services answer, which are captcha-walled, what each
GLO layer holds and how full each StratMap column actually is — lives in
[`texas-data-sources.md`](texas-data-sources.md).

| Layer | Source | Terms |
|---|---|---|
| Mineral / energy leases | Texas GLO ArcGIS services | public record |
| Parcels | TxGIO / TNRIS StratMap Land Parcels | StratMap terms — see [`docs/data-licensing.md`](../../docs/data-licensing.md) |
| County boundaries (display) | US Census TIGERweb layer 13 | public domain |
| County boundaries (containment) | US Census TIGERweb layer 1 | public domain |

`app/tx/parcels/` carries **raw owner names** and is gitignored. It stays on the
machine that built it — do not forward it. Only `counties.geojson` and the
manifest are committed, which is what lets a fresh clone open on a working map of
Texas rather than a black rectangle.

**Two county layers, and they are not interchangeable.** `app/tx/counties.geojson`
is the one the browser downloads: TIGERweb's generalized service simplified again
at 200 m and held under 2 MB, which is right for drawing a line and wrong for
asking whether a point is inside it — Atascosa is 10 vertices there against 1,449
in the authoritative geometry, and the display line sits a measured median 191 m
and maximum 204 m from the real one. `data/boundaries/tx_counties.geojson` is the
containment authority: TIGERweb layer 1 at full resolution, simplified once at
20 m, 94,555 vertices, 2.0 MB, with the displacement that simplification cost
measured on all 254 counties and recorded in its `.meta.json`. Read it through
`bulk/county_shapes.py`, never by hand — the module subtracts both that measured
displacement and the parcel's own bounding-box slack before it will call anything
misfiled.

---

## Tests

```bash
cd platform && python3 bulk/test_tx_map.py
```

No network, no GeoPackage. The checks that matter are not "did it get smaller" —
any bug that drops half the vertices makes the file smaller. They pin **area and
closure**: a simplifier that silently unwinds a ring or eats a hole produces a map
that looks fine and is wrong, and nobody notices until a boundary is used to price
a tract. County areas are checked against the Census gazetteer to within 2%.
