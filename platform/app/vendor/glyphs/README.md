# Vendored glyph atlases

MapLibre symbol layers render text from SDF glyph atlases (`{fontstack}/{range}.pbf`),
not from system fonts. These two are all the viewers need:

| Font | Used by | For |
|---|---|---|
| `Open Sans Semibold/0-255.pbf` | `minerals.html` | county names |
| `Open Sans Bold/0-255.pbf` | `index.html` | rank numbers |

Fetched 2026-08-25 from `tiles.basemaps.cartocdn.com/fonts/` — the server the
live CARTO styles actually declare. The template both viewers previously named
(`basemaps.cartocdn.com/gl/<style>-gl-style/…`) returns 404: the labels were
broken online, not just offline.

Range `0-255` is Latin-1 — every Texas county name and every digit, including
accented characters. MapLibre requests ranges per codepoint actually used, so no
other range is ever asked for by the current labels. If a label ever needs more
(a fontstack request 404s in the console), fetch that range from the same host
into the same directory.

**Stored uncompressed on purpose.** The CDN serves these gzip-encoded;
`python3 -m http.server` sends no `Content-Encoding` header, so raw gzip bytes
would reach MapLibre as an unparseable protobuf. `bulk/test_tx_map.py` checks the
magic bytes.

Open Sans is Apache License 2.0 (Steve Matteson / Google). The atlases are
mechanical renderings of it and carry the same terms.
