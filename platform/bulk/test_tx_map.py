#!/usr/bin/env python3
"""
Offline tests for the map build — no network, no 12 GB GeoPackage.

    cd platform && python3 bulk/test_tx_map.py

The thing worth testing here is not "did it get smaller". Any bug that drops
half the vertices makes the file smaller. What matters is whether the shape is
still the shape: a simplifier that silently unwinds a ring or eats a hole
produces a map that looks fine and is wrong, and nobody notices until a parcel
boundary is used to price a tract. So the checks below pin AREA and CLOSURE
against known values, not byte counts.

The county boundary section runs only when tx/counties.geojson has been built,
and checks it against published county areas from the Census gazetteer.
"""

from __future__ import annotations
import os, sys, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tx_geom import (simplify_geometry, ring_area_m2, bbox, count_points,  # noqa: E402
                     thin_props, with_holes, _dp)
import build_tx_map as b                                                   # noqa: E402

_fails = []


def check(cond, label):
    print(f"  {'ok  ' if cond else 'FAIL'}  {label}")
    if not cond:
        _fails.append(label)


def square(lon, lat, d, n=1):
    """A closed square ring with n interpolated points per side — the collinear
    ones must all disappear, since removing a point that is exactly on the line
    changes nothing about the shape."""
    pts = []
    for a, bb in (((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (0, 1)), ((0, 1), (0, 0))):
        for i in range(n):
            t = i / n
            pts.append([lon + d * (a[0] + (bb[0] - a[0]) * t),
                        lat + d * (a[1] + (bb[1] - a[1]) * t)])
    pts.append(pts[0])
    return pts


print("douglas-peucker")
line = [[0, 0], [1, 0.0000001], [2, 0], [3, 0]]
check(len(_dp(line, 0.001)) == 2, "collinear points collapse to the endpoints")
spike = [[0, 0], [1, 0], [2, 5], [3, 0], [4, 0]]
check([2, 5] in _dp(spike, 0.5), "a real vertex survives its tolerance")
check(len(_dp([[0, 0], [1, 1]], 0.5)) == 2, "a two-point line is returned intact")
big = [[i * 0.0001, (i % 2) * 0.00001] for i in range(60000)]
check(len(_dp(big, 0.001)) < 100, "60k vertices simplify without a recursion error")

print("\npolygons")
g = simplify_geometry({"type": "Polygon", "coordinates": [square(-98, 30, 0.01, 25)]}, 50)
assert g is not None
ring = g["coordinates"][0]
check(g["type"] == "Polygon", "a Polygon stays a Polygon")
check(ring[0] == ring[-1], "the ring is re-closed after simplification")
check(len(ring) == 5, "a square keeps exactly its four corners")
check(abs(ring_area_m2(ring, 30) - ring_area_m2(square(-98, 30, 0.01, 25), 30)) /
      ring_area_m2(square(-98, 30, 0.01, 25), 30) < 0.001, "area is preserved to 0.1%")

holed = {"type": "Polygon", "coordinates": [square(-98, 30, 0.02, 8),
                                            square(-97.995, 30.005, 0.005, 8)]}
g = simplify_geometry(holed, 20)
assert g is not None
check(len(g["coordinates"]) == 2, "a hole big enough to matter is kept")
tiny_hole = {"type": "Polygon", "coordinates": [square(-98, 30, 0.02, 8),
                                                square(-97.99, 30.01, 0.00002, 4)]}
g = simplify_geometry(tiny_hole, 20, min_area_m2=400)
assert g is not None
check(len(g["coordinates"]) == 1, "a sub-tolerance hole is dropped, the parcel is not")

check(simplify_geometry({"type": "Polygon", "coordinates": [square(-98, 30, 0.00001, 4)]},
                        20, min_area_m2=400) is None,
      "a sliver below --min-area is dropped entirely")
# An ArcGIS server can write each ring of a shape of several pieces as a polygon of its own, its holes too. The rings
# round land run one way and the holes the other.
back = lambda ring: ring[::-1]                              # noqa: E731
town, park, isle = square(-98, 30, 0.1), back(square(-97.98, 30.02, 0.05)), square(-97.96, 30.04, 0.01)
piece, stray, pond = square(-97, 30, 0.02), back(square(-96, 30, 0.01)), back(square(-96.995, 30.005, 0.005))
esri = {"type": "MultiPolygon", "coordinates": [[park], [pond], [town], [isle], [piece], [stray]]}
g = simplify_geometry(esri, 0)
assert g is not None
check([[r[0] for r in p] for p in g["coordinates"]] == [
          [town[0], park[0]], [isle[0]], [piece[0], pond[0]], [stray[0]]],
      "a hole written as a piece stands in the polygon round it; an island in it, and a piece that merely runs the "
      "other way, stay land")
turned = [[back(r) for r in p] for p in esri["coordinates"]]
check([[back(r) for r in p] for p in with_holes(turned)] == [[town, park], [isle], [piece, pond], [stray]],
      "whichever way the land runs")
edge = back(square(-98, 30, 0.015))                         # it shares a corner of the town's own line
check(with_holes([[town], [edge]]) == [[town, edge]] and with_holes([[edge], [town, park]]) == [[town, park, edge]],
      "a hole that touches the line round it is one too")
inner = back(square(-97.975, 30.025, 0.02))
check(with_holes([[town, park], [inner]]) == [[town, park], [inner]] and with_holes([[town], [park, isle]]) == [
          [town], [park, isle]] and with_holes([[town], [piece]]) == [[town], [piece]] and with_holes([]) == [],
      "what lies in a hole already, or holds one itself, is left as it is")
check(with_holes([[square(-98, 30, 0.2)], [town], [park]])[1:] == [[town, park]],
      "of two polygons round it the smaller takes it")
check(with_holes([[town], [[[0, 0], [0, 0], [0, 0], [0, 0]]], [[]]])[0] == [town], "a ring without land is no hole")
slope = [[0, -10], [10, 0], [0, 10], [-10, 0], [0, -10]]
strip = [[0.5, 8.5], [0.5, 9], [9, 0.5], [8.5, 0.5], [0.5, 8.5]]
beyond = back([[5.6, 5.0], [6.2, 5.6], [5.6, 6.2], [5.0, 5.6], [5.6, 5.0]])
hook = back([[-6, -3], [0, -3], [0, 1], [-1, 1], [-1, -2], [-5.8, -2], [-5.8, 1], [-6, 1], [-6, -3]])
check(with_holes([[slope], [strip], [beyond], [hook]]) == [[slope, strip, hook], [beyond]],
      "along a slanted line too: a narrow strip inside it is a hole, a piece just beyond it is not")

check(simplify_geometry(None, 10) is None, "no geometry -> None, not a crash")
check(simplify_geometry({"type": "Polygon", "coordinates": []}, 10) is None,
      "an empty coordinate list -> None")

print("\nZ ordinates and rounding")
# StratMap parcels are MultiPolygon Z. The third ordinate must not survive.
z = {"type": "MultiPolygon", "coordinates": [[[[-98.123456789, 30.123456789, 341.2],
                                               [-98.1, 30.123456789, 341.2],
                                               [-98.1, 30.2, 341.2],
                                               [-98.123456789, 30.123456789, 341.2]]]]}
g = simplify_geometry(z, 5, nd=5)
assert g is not None
pt = g["coordinates"][0][0][0] if g["type"] == "MultiPolygon" else g["coordinates"][0][0]
check(len(pt) == 2, "Z is dropped from every vertex")
check(pt == [-98.12346, 30.12346], "coordinates round to 5 decimals (~1 m)")

print("\npoints and lines")
p = simplify_geometry({"type": "Point", "coordinates": [-98.123456789, 30.5, 12]}, 500)
assert p is not None
check(p["coordinates"] == [-98.12346, 30.5], "a well point is rounded, never simplified away")
ml = simplify_geometry({"type": "MultiLineString",
                        "coordinates": [[[0, 0], [1, 0.0000001], [2, 0]]]}, 100)
assert ml is not None
check(ml["type"] == "LineString", "a single surviving line degrades to LineString")

print("\nattribute thinning")
props = {"OBJECTID": 7, "Shape_Area": 1.2, "OWNER_NAME": "NALLE FAMILY LP",
         "GIS_AREA": 10376.0, "MKT_VALUE": None, "LEGAL_DESC": "A-123 SUR 4",
         "junk1": "x", "junk2": "y", "junk3": "", "SITUS_ADDR": "  "}
t = thin_props(props, b.PARCEL_FIELDS, 12)
check("OBJECTID" not in t and "Shape_Area" not in t, "GIS plumbing fields are dropped")
check("MKT_VALUE" not in t, "a null value is dropped, not shown as None")
check("junk3" not in t and "SITUS_ADDR" not in t, "empty and whitespace values are dropped")
check(list(t)[0] == "OWNER_NAME", "priority fields come first, in priority order")
check(len(thin_props({f"f{i}": i + 1 for i in range(40)}, [], 12)) == 12,
      "the field cap is honoured")
check(thin_props(None, [], 12) == {}, "no properties -> empty dict")
check("Lease_Status" in thin_props({"Lease_Status": "ACTIVE"}, ["LEASE_STATUS"], 12),
      "priority matching is case-insensitive (STRATMAP vs GLO casing)")

print("\ntheme + fips classification")
cases = [("Historical_Oil_&_Gas_Leases.geojson", "oil_gas_historical"),
         ("Oil_Gas_Leases___General_Land_Office.geojson", "oil_gas"),
         ("Hard_Mineral_Leases.geojson", "mineral"),
         ("Patent_Mineral_Lands_all.geojson", "mineral"),
         ("Groundwater_Lease.geojson", "water"),
         ("Wind_Leases.geojson", "wind"),
         ("Solar_Leases.geojson", "solar"),
         ("Renewable_Energy_Lease.geojson", "renewable"),
         ("Oyster_Leases___Private.geojson", "coastal"),
         ("GLO_Well_Inventory.geojson", "wells"),
         ("Some_Unlabelled_Service.geojson", "other")]
for fn, want in cases:
    check(b.theme_for(fn)[0] == want, f"{fn[:42]:<42} -> {want}")
# Historical must beat the bare oil/gas rule, or expired leases show as current.
check(b.theme_for("Historical_Oil_&_Gas.geojson")[0] != "oil_gas",
      "an expired lease is never classified as a current one")

check(b.fips_of("48053.geojson") == "48053", "<fips>.geojson")
check(b.fips_of("parcels_48299_lp.geojson") == "48299", "fips embedded in a longer name")
check(b.fips_of("centroids.geojson") is None, "a non-county file is not mistaken for one")
check(b.FIPS_NAME["48053"] == "Burnet" and b.FIPS_NAME["48299"] == "Llano",
      "the FIPS table names the corridor counties correctly")
check(len(b.FIPS_NAME) == 254, "all 254 Texas counties are in the FIPS table")

print("\nfeature capping")
feats = [{"geometry": {"type": "Polygon",
                       "coordinates": [square(-98, 30, 0.001 * (i + 1))]}} for i in range(50)]
kept = b.cap(feats, 5)
check(len(kept) == 5, "the cap is honoured")
check(kept[0] is feats[-1], "the LARGEST tract survives capping, not the first one written")
check(b.cap(feats, 500) is feats, "under the cap, the list is passed through untouched")

# ---- parcel schemas ---------------------------------------------------------
# Two of them, both real inputs. Neither may be assumed.
print("\nparcel field detection")
strat = [{"properties": {"OWNER_NAME": "SMITH", "GIS_AREA": 143.2}}]
short = [{"properties": {"owner": "SMITH", "acres": 143.2}}]
check(b.detect_field(strat, b.PARCEL_ACRE_ALIASES) == "GIS_AREA",
      "StratMap acreage is found under GIS_AREA")
check(b.detect_field(short, b.PARCEL_ACRE_ALIASES) == "acres",
      "the six-column export's acreage is found under 'acres'")
check(b.detect_field(short, b.PARCEL_OWNER_ALIASES) == "owner",
      "owner is found under either spelling")
check(b.detect_field([{"properties": {"FIPS": "48053"}}], b.PARCEL_ACRE_ALIASES) is None,
      "a county with no acreage reports None rather than a name that is not there")
check(b.detect_field([{"properties": {"acres": "  "}},
                      {"properties": {"acres": 12}}], b.PARCEL_ACRE_ALIASES) == "acres",
      "a blank on the first feature does not condemn the whole county")
check(thin_props({"owner": "SMITH", "acres": 5, "OBJECTID": 1},
                 b.PARCEL_FIELDS, 12) == {"owner": "SMITH", "acres": 5},
      "the short schema survives thinning with its fields intact")

# ---- the built county layer -------------------------------------------------
# Areas are from the Census gazetteer. These are the check that the whole
# pipeline — fetch, simplify, round, write — did not quietly deform the state.
APP = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
cpath = os.path.join(APP, "tx", "counties.geojson")
print("\ncounty boundaries")
if not os.path.exists(cpath):
    print("  not built yet — run bulk/build_tx_map.py (needs network)")
else:
    with open(cpath, encoding="utf-8") as fh:
        cty = json.load(fh)["features"]
    check(len(cty) == 254, f"254 counties present (got {len(cty)})")
    names = {f["properties"]["name"] for f in cty}
    check({"Burnet", "Llano", "Delta", "Harris", "Brewster"} <= names,
          "corridor, skipped and outlier counties all present")
    check(all(f["properties"]["fips"].startswith("48") for f in cty),
          "every feature carries a Texas FIPS")

    unclosed = degenerate = 0
    for f in cty:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in polys:
            for r in poly:
                unclosed += r[0] != r[-1]
                degenerate += len(r) < 4
    check(unclosed == 0, "no unclosed rings survive the simplifier")
    check(degenerate == 0, "no ring simplified down to a non-polygon")

    def area_sq_mi(f, lat):
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        return sum(ring_area_m2(p[0], lat) for p in polys) / 2.589988e6

    by = {f["properties"]["name"]: f for f in cty}
    for name, lat, truth in [("Burnet", 30.7, 1021), ("Harris", 29.8, 1777),
                             ("Brewster", 29.8, 6193), ("Llano", 30.7, 967)]:
        got = area_sq_mi(by[name], lat)
        check(abs(got - truth) / truth < 0.02,
              f"{name} County area {got:,.0f} sq mi vs published {truth:,} (<2%)")

    for name in ("Burnet", "Llano"):
        bb = bbox(by[name]["geometry"])
        assert bb is not None
        check(-107 < bb[0] < -93 and 25 < bb[1] < 37, f"{name} sits inside Texas")

    size = os.path.getsize(cpath)
    verts = sum(count_points(f["geometry"]) for f in cty)
    check(size < 2 << 20, f"counties.geojson is {size / (1 << 20):.1f} MB — "
                          f"small enough to ship in the repo")
    print(f"        {verts:,} vertices, {size / (1 << 20):.2f} MB")

    # ---- the viewer's data contract -----------------------------------------
    # minerals.html fetches tx/index.json, then every file it names. An entry
    # pointing at a file that isn't there is a silent 404 and a layer that never
    # appears, which looks identical to "that data doesn't exist".
    ipath = os.path.join(APP, "tx", "index.json")
    if os.path.exists(ipath):
        with open(ipath, encoding="utf-8") as fh:
            idx = json.load(fh)
        entries = (idx.get("minerals") or []) + (idx.get("counties") or [])
        if idx.get("county_boundaries"):
            entries = entries + [idx["county_boundaries"]]
        missing = [e["file"] for e in entries
                   if not os.path.exists(os.path.join(APP, "tx", e["file"]))]
        check(not missing, f"every index.json entry points at a file that exists "
                           f"({len(missing)} missing)")
        check(all(c.get("bbox") for c in (idx.get("counties") or [])),
              "every county entry carries a bbox — the viewer needs it to decide "
              "what to lazy-load")

    vpath = os.path.join(APP, "minerals.html")
    print("\nviewer")
    check(os.path.exists(vpath), "app/minerals.html is present")
    if os.path.exists(vpath):
        with open(vpath, encoding="utf-8") as fh:
            html = fh.read()
        js = html.split("<script>")[-1].split("</script>")[0]
        check(js.count("{") == js.count("}") and js.count("(") == js.count(")"),
              "the inline script is balanced (a syntax error here renders a blank map)")
        check("tx/index.json" in js, "the viewer reads tx/index.json")
        check("vendor/maplibre-gl.js" in html,
              "maplibre is loaded from vendor/, not a CDN — the map works offline")
        # The bug this file exists to prevent regressing: booting off map.on('load')
        # never fires when the tile CDN is unreachable, so nothing local loads.
        check("styleReady" in js and "map.getLayer('bg')" in js,
              "boot does not depend on the basemap finishing (styleReady probe present)")
        # Second measured regression: a symbol layer whose glyphs cannot be
        # fetched fails tile parsing for its whole source, so sharing a source
        # between the county lines and the county labels meant a blocked CDN
        # rendered zero boundaries. The labels must stay on their own source.
        check("map.addSource('county-labels'" in js and
              "source: 'county-labels'" in js,
              "county labels sit on their own source, so a glyph failure cannot "
              "take the boundaries down with them")
        check("type: 'symbol', source: 'counties'" not in js,
              "no symbol layer shares the counties source")

        # Third measured regression, and the quietest of the three: parcel
        # acreage is called GIS_AREA in a StratMap-derived county and "acres" in
        # one that came through the earlier six-column export. A filter naming
        # only GIS_AREA cannot match the second kind at all, so the minimum-acres
        # slider emptied the map rather than filtering it -- no error, no clue.
        check("ACRE_ALIASES" in js and "'acres'" in js,
              "the acreage filter knows both parcel spellings")
        check("acreFilter()" not in js,
              "the acreage filter is resolved per county, not globally")
        check("p.OWNER_NAME" not in js and "OWNER_ALIASES" in js,
              "the popup title resolves the owner field by alias")

# ---- the same rule, applied to the other viewer ------------------------------
# app/index.html is a different map on different data, but it draws a symbol
# layer over the same source as its fills, which is the defect above. The rule is
# a property of MapLibre, not of one file, so it is checked wherever it applies.
print("\nscored-parcel viewer (app/index.html)")
ipath = os.path.join(APP, "index.html")
check(os.path.exists(ipath), "app/index.html is present")
if os.path.exists(ipath):
    with open(ipath, encoding="utf-8") as fh:
        ihtml = fh.read()
    ijs = ihtml.split("<script>")[-1].split("</script>")[0]
    check(ijs.count("{") == ijs.count("}") and ijs.count("(") == ijs.count(")"),
          "the inline script is balanced")
    check("type: 'symbol', source: 'parcels'" not in ijs,
          "the rank labels do not share the parcels source — a glyph fetch that "
          "fails would otherwise drop the fills, outlines and dots with them")
    check("map.addSource('parcel-labels'" in ijs and
          "source: 'parcel-labels'" in ijs,
          "the rank labels sit on their own source")
    check(ijs.count("setData(fc)") == 2,
          "both sources are fed the same features")
    check("'parcels-fill', 'parcels-line', 'parcels-dot'" in ijs,
          "the score filter reaches the outline layer too, so an excluded parcel "
          "does not keep a ghost outline")

# ---- glyphs -------------------------------------------------------------
# Labels are text, text needs glyphs, and glyphs used to come from a cartocdn
# URL that is not merely offline-fragile but DEAD (the fonts moved hosts) — so
# the labels failed even with a network. They are vendored now. The contract:
# no viewer names a remote glyph server, and every font a text-font declares
# exists on disk as an uncompressed PBF, because http.server sends no
# Content-Encoding and MapLibre would choke on raw gzip bytes.
print("\nglyphs")
import re
GL = os.path.join(APP, "vendor", "glyphs")
for fname in ("minerals.html", "index.html"):
    fp = os.path.join(APP, fname)
    if not os.path.exists(fp):
        continue
    doc = open(fp, encoding="utf-8").read()
    check("cartocdn.com/gl/" not in doc.split("glyphs:")[1][:200]
          if "glyphs:" in doc else False,
          f"{fname}: glyphs do not point at the dead cartocdn template")
    check("vendor/glyphs/" in doc, f"{fname}: glyphs are vendored")
    for stacklist in re.findall(r"'text-font':\s*\[([^\]]*)\]", doc):
        fonts = re.findall(r"'([^']+)'", stacklist)
        check(len(fonts) == 1,
              f"{fname}: text-font names ONE font ({fonts}) — a multi-font "
              "stack is a comma-joined composite only a glyph server can serve")
        pbf = os.path.join(GL, fonts[0], "0-255.pbf")
        ok = os.path.exists(pbf)
        check(ok, f"{fname}: '{fonts[0]}' has a vendored 0-255.pbf")
        if ok:
            head = open(pbf, "rb").read(2)
            check(head != b"\x1f\x8b" and len(head) == 2,
                  f"{fname}: '{fonts[0]}' PBF is stored uncompressed")

# ---- the app's own JavaScript must PARSE ------------------------------------
# Four popup edits shipped in one night without the map ever being loaded. A
# broken template literal is silent in Python's eyes and fatal in a browser's:
# the whole page dies, and every export still looks perfect on disk. Extract
# each inline <script> and hand it to node --check.
print("\napp javascript")
import subprocess as _sp, tempfile as _tf, shutil as _sh
_node = _sh.which("node") or _sh.which("nodejs")
if not _node:
    print("  skip  no node runtime available to parse-check the inline scripts")
else:
    for _f in ("index.html", "minerals.html"):
        _p = os.path.join(APP, _f)
        if not os.path.exists(_p):
            continue
        _doc = open(_p, encoding="utf-8").read()
        _blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>",
                             _doc, re.S | re.I)
        check(bool(_blocks), f"{_f}: has an inline script to check")
        for _i, _code in enumerate(_blocks):
            with _tf.NamedTemporaryFile("w", suffix=".js", delete=False,
                                        encoding="utf-8") as _tmpf:
                _tmpf.write(_code)
                _path = _tmpf.name
            _r = _sp.run([_node, "--check", _path], capture_output=True, text=True)
            os.unlink(_path)
            # node prints "<file>:<line>", the offending source, a caret, the
            # SyntaxError, then a version banner. Report the error and the
            # line, not the banner.
            _lines = (_r.stderr or "").strip().splitlines()
            _msg = next((x for x in _lines if "Error:" in x), "")
            _loc = _lines[0].rsplit(":", 1)[-1] if _lines else ""
            check(_r.returncode == 0,
                  f"{_f}: inline script {_i} parses"
                  + (f" — {_msg.strip()[:80]} (near script line {_loc})"
                     if _r.returncode else ""))

# ---- popup <-> exporter contract --------------------------------------------
# The popup reads p.<name>; the exporters write props by name. Nothing links
# them, so a rename on either side shows a silently blank row instead of an
# error. Pin the lead-layer names both sides must agree on.
print("\npopup contract")
_doc = open(os.path.join(APP, "index.html"), encoding="utf-8").read()
# the popup body runs from setHTML to the next top-level function — bounded by the
# code's own structure, not a character count, so adding a row cannot push the
# rows after it out of view (a fixed 6,000-character window once did)
_pop = re.split(r"\n(?:async\s+)?function\s", _doc.split("function openPopup", 1)[1].split("setHTML", 1)[1], maxsplit=1)[0]
_read = set(re.findall(r"\bp\.([a-z_][a-z0-9_]*)", _pop))

_el = open(os.path.join(os.path.dirname(APP), "etl", "export_leads.py"),
           encoding="utf-8").read()
_written = set(re.findall(r'^\s*"([a-z_][a-z0-9_]*)":', _el, re.M))
_written |= set(re.findall(r'props\["([a-z_][a-z0-9_]*)"\]', _el))

# every lead-specific field the popup shows must be one export_leads emits
_LEAD_FIELDS = {"discount", "area_rank", "play", "vet", "vet_why", "vet_pending",
                "district", "tcad", "cluster", "held", "lots", "basis_per_lot",
                "comps", "flags", "land_val", "acres", "apn", "score", "rank",
                "legal", "vpa", "pgma", "terrain", "flood", "access",
                "stale", "notes", "price", "buyers", "wells", "if_public_water", "yield_basis", "ceiling",
                # the intake passes, rendered through sitelines on both products
                "utilities", "highway", "city", "soil", "project", "growth", "power",
                "rail", "airport", "environment", "zoning", "schools", "geology",
                "incentives", "air", "traffic", "tax", "floodzones", "protected",
                "groundwater", "habitat", "road", "streams", "wetlands", "landcover", "services"}
for _f in sorted(_LEAD_FIELDS):
    check(_f in _written, f"export_leads emits '{_f}' (the popup reads it)")
_orphans = sorted(_LEAD_FIELDS - _read)
check(not _orphans, f"every exported lead field is shown somewhere in the popup "
                    f"(unshown: {_orphans})")
# Product #4 writes the site card by name and the same popup must read every
# row of it, or the card is a blank table. The shared lines are checked through
# their registry rather than a copied list, so a line added there is caught.
_ie = open(os.path.join(os.path.dirname(APP), "etl", "export_industrial_leads.py"),
           encoding="utf-8").read()
_iw = set(re.findall(r'^\s*"([a-z_][a-z0-9_]*)":', _ie, re.M))
for _f in ("acq_est", "entitled_est", "flood", "angle", "why", "confidence", "flags"):
    check(_f in _iw, f"export_industrial_leads emits '{_f}'")
    check(_f in _read, f"the popup reads the industrial card row '{_f}'")
sys.path.insert(0, os.path.join(os.path.dirname(APP), "etl"))
import sitelines as _sl                                              # noqa: E402
for _f in sorted(_sl.LINES):
    check(_f in _read, f"the popup reads the shared site line '{_f}'")
check("i_' + s" in _pop or "'i_' + s" in _doc,
      "the popup picks up the i_-prefixed industrial sub-score bars")

# ---------------------------------------------------------------- geometry ---
# Parcel boundaries for the leads. The bulk path carried a centroid and a
# CAD-stated acreage and nothing else, so flood share came from a square of the
# stated area centred on the centroid. Measured on 954 Williamson leads: 72%
# identical, 17% moved >= 5 points in BOTH directions, and 28 crossed the 60%
# terminal gate — 15 newly blocked, 13 newly cleared. The aggregate barely moved
# (52 -> 54 blocked), which is precisely why nobody caught it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom_bulk as _gb                                              # noqa: E402

# a 1000 m x 1000 m box at the equator-ish latitude used, ~247 acres
_sq = [[[0.0, 30.0], [0.01, 30.0], [0.01, 30.01], [0.0, 30.01], [0.0, 30.0]]]
_m = _gb.measured_acres(_sq)
check(_m is not None and 200 < _m < 300,
      f"measured_acres shoelaces a ring into acres ({_m})")
check(_gb.measured_acres([[[0.0, 30.0], [0.00001, 30.0],
                           [0.00001, 30.00001], [0.0, 30.0]]]) is None,
      "a sliver under ~40 m2 is noise, not a parcel — no acreage claimed")

# The contract that matters when a service does not return a parcel: ABSENT,
# never an empty ring list. An empty list downstream reads as "a parcel with no
# area", which is a claim; absence is not.
class _FakeResp:
    @staticmethod
    def json():
        return None
_saved = _gb._post
try:
    _gb._post = lambda url, params, timeout=60: {"features": [
        {"attributes": {"PARCELID": "A"}, "geometry": {"rings": _sq}},
        {"attributes": {"PARCELID": "B"}, "geometry": {}},          # no geometry
    ]}
    _got = _gb.fetch_rings({"url": "x", "apn_field": "PARCELID"}, ["A", "B", "C"])
    check(list(_got) == ["A"],
          f"a parcel the service does not return is absent, not empty ({sorted(_got)})")
    _gb._post = lambda url, params, timeout=60: None
    check(_gb.fetch_rings({"url": "x", "apn_field": "PARCELID"}, ["A"]) == {},
          "a failed request yields no rings at all, never a fabricated one")
finally:
    _gb._post = _saved

check("Williamson" in _gb.COUNTIES and "Travis" in _gb.COUNTIES,
      "the two improvement-blind counties both have a geometry service registered")
check(_gb.BATCH <= 2000,
      "the APN batch stays under the service's own maxRecordCount")

# ---- a district's own published service ------------------------------------
# Gillespie CAD publishes 32,429 parcels on a public ArcGIS FeatureServer with
# land_val and imprv_val separate — against 11,954 in the StratMap copy, which
# carries no improvement value for this county at all. Joined on geo_id the two
# agree on acreage to a median ratio of 0.9997, which is what a healthy county
# looks like (Travis's was 10.7661).
import cad_service_pull as _csp                                      # noqa: E402
check("Gillespie" in _csp.COUNTIES, "Gillespie CAD service is registered")
_g = _csp.COUNTIES["Gillespie"]
check({"land_val", "imprv_val"} <= set(_g["fields"]),
      "the land/improvement split is pulled — it is the field StratMap drops")
check(_g["key"] in _g["fields"],
      "the join key is among the fields requested, or records cannot be keyed")
check(_csp.PAGE <= 2000, "paging stays within the layer's own maxRecordCount")

# ---- pay thickness and depth ------------------------------------------------
# EIA publishes isopach and structure as CONTOUR POLYLINES, so a parcel sits
# BETWEEN contours and the answer is a bound. bracket() must never quietly
# close the open side when only one contour is in reach.
import isopach_bulk as _iso                                          # noqa: E402

_line = lambda v, y: (v, [[-102.0, y], [-101.0, y]])
_cs = [_line(200.0, 32.00), _line(400.0, 32.05)]
_b = _iso.bracket(-101.5, 32.02, _cs)
check(_b and _b["lo"] == 200.0 and _b["hi"] == 400.0 and _b["confident"],
      f"a point between two contours brackets both ({_b})")
_one = _iso.bracket(-101.5, 32.00, [_line(200.0, 32.00)])
check(_one and _one["lo"] == _one["hi"] == 200.0 and not _one["confident"],
      "a single contour in range is reported open-ended, not as a closed interval")
check(_iso.bracket(-95.0, 29.0, _cs) is None,
      "no contour within reach claims nothing at all")
check(set(_iso.NO_CONTOURS) >= {"Barnett", "Haynesville-Bossier", "Delaware"},
      "the plays EIA does not contour are named, so absent never reads as thin")

# STRATIGRAPHY AS AN INVARIANT. Spraberry lies above Wolfcamp. The two come
# from separately published services queried independently, so if the tool
# reproduces that ordering it is evidence the geometry, units and sign are all
# right — and a service swap or a sign flip would show up here first.
_mid = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "cad_local", "Midland.json")
if os.path.exists(_mid):
    import cadio as _cadio                                             # noqa: E402
    _md = _cadio.load(_mid)                # county files are gzipped at rest once their passes finish
    _pairs = [(r["parcel.play_depth_ft"]["Spraberry"]["nearest"],
               r["parcel.play_depth_ft"]["Wolfcamp - Midland"]["nearest"])
              for r in _md.values() if isinstance(r, dict)
              and {"Spraberry", "Wolfcamp - Midland"} <= set(
                  (r.get("parcel.play_depth_ft") or {}))]
    if _pairs:
        _inv = sum(1 for sp, wc in _pairs if sp <= wc)
        check(_inv == 0,
              f"Spraberry tops above Wolfcamp on all {len(_pairs):,} Midland "
              f"parcels ({_inv} inverted)")

# ---- the electric grid, for solar/storage siting ----------------------------
# Interconnection cost dominates every other solar variable, and voltage decides
# whether a nearby line is usable at all: a 69 kV distribution tap will not take
# a utility-scale project however close it sits.
import grid_bulk as _grid                                            # noqa: E402

check(_grid._volt_class(345) == "345kV+" and _grid._volt_class(500) == "345kV+",
      "EHV classes together")
check(_grid._volt_class(138) == "115-161kV" and _grid._volt_class(69) == "sub-100kV",
      "a 138 kV line and a 69 kV tap are NOT the same proposition")
check(_grid._volt_class(None) == "unknown" and _grid._volt_class("") == "unknown"
      and _grid._volt_class(-999999) == "unknown",
      "missing or sentinel voltage reads as unknown, never as low")
check(_grid.FAR_M >= 20000,
      "the search radius reaches far enough that a rural parcel gets an answer")


print()
print("energy_enrich resumability")

# Three bugs shipped in this file's bookkeeping, all the same shape: state that
# was correct when it was computed with no way to stay correct. The resume
# ledger exists so a failure costs one county instead of a 92-minute re-run
# against someone else's map service, so it is worth pinning what it promises.
import tempfile                                                      # noqa: E402
import energy_enrich as _ee                                          # noqa: E402

with tempfile.TemporaryDirectory() as _td:
    def _write(name, body: bytes):
        q = os.path.join(_td, name)
        with open(q, "wb") as fh:
            fh.write(body)
        return q

    tagged = _write("tagged.json", b'{"1": {"parcel.plays": ["Barnett"]}}')
    check(_ee.evidence_at(tagged) == {"plays"},
          "a step that wrote a field is found, whatever the ledger claims")
    check(_ee.evidence_at(os.path.join(_td, "nope.json")) == set(),
          "a county with no file yields no evidence, and does not raise")

    # The scan reads in 1 MB chunks. A field name straddling the seam is the
    # one input where a chunked matcher silently reports the step never ran,
    # and it is invisible in any fixture smaller than the chunk.
    CH = 1 << 20
    needle = b'"parcel.nearest_well_m"'
    pad = CH - (len(b'{"x":"') + 4)
    seam = _write("seam.json", b'{"x":"' + b"z" * pad + needle + b'"}')
    got = _ee.evidence_at(seam)
    check("wells" in got, "a field split across the 1 MB read boundary is still found")

    # A file with none of the three fields must scan to the end and say so,
    # rather than stopping early and guessing.
    blank = _write("blank.json", b'{"1": {"parcel.gross_acres": 4.0}}')
    check(_ee.evidence_at(blank) == set(),
          "a county carrying only base fields shows no energy evidence")

check(_ee.fully_done({"A": {"plays": "ok", "isopach": "ok", "wells": "ok"}}, "A"),
      "all three steps ok is done")
check(not _ee.fully_done({"A": {}}, "A"),
      "an EMPTY entry is not done — all() over nothing is True, and that lie "
      "reported a county complete that had never been touched")
check(not _ee.fully_done({}, "A"),
      "a county absent from the ledger is not done")
check(not _ee.fully_done({"A": {"plays": "ok", "isopach": "ok", "wells": "failed"}}, "A"),
      "one failed step is not done")

_st = {"A": {"plays": "ok"}, "B": {"plays": "ok"}, "C": {"plays": "ok"}}
_ee.forget(_st, ["B"])
check(set(_st) == {"A", "C"},
      "--redo forgets the named county and LEAVES the rest — retrying one "
      "county must not cost a re-run of the other hundred")
_ee.forget(_st, ["nosuch"])
check(set(_st) == {"A", "C"}, "forgetting a county that was never there is a no-op")

check(set(_ee.EVIDENCE) == {n for n, _ in _ee.STEPS},
      "every step has an evidence field — a step with none can never be "
      "recovered from the data and silently reverts to trusting the ledger")

print()
print("cad_local atomic IO")

# Nine bulk tools rewrite the same county files. Both failure modes below cost
# real data here before this module existed.
import cadio                                                        # noqa: E402

with tempfile.TemporaryDirectory() as _td:
    _p = os.path.join(_td, "County.json")
    cadio.write(_p, {"a": {"x": 1}})
    _d, _s = cadio.read(_p)
    check(_d == {"a": {"x": 1}} and _s is not None, "round-trips, and stamps what it read")

    _d["a"]["x"] = 2
    cadio.write(_p, _d, _s)
    check(cadio.read(_p)[0] == {"a": {"x": 2}}, "an unclobbered update goes through")

    # LOST UPDATE. A backfill marking 5.1M parcels as searched ran while an
    # overlay pass was writing aquifer names; three counties silently lost the
    # marker, nothing errored, and it took a field count afterwards to find.
    _d2, _s2 = cadio.read(_p)                 # reader A
    cadio.write(_p, {"a": {"x": 3}})          # writer B lands first
    _d2["a"]["x"] = 99
    try:
        cadio.write(_p, _d2, _s2)             # A must NOT win
        check(False, "a write over someone else's write is refused")
    except cadio.Clobbered as e:
        check("changed under us" in str(e), "a write over someone else's write is refused")
    check(cadio.read(_p)[0] == {"a": {"x": 3}},
          "...and the refusal leaves the OTHER writer's data intact, not a merge of both")

    # No stamp means "I am creating this", and must not be blocked.
    cadio.write(_p, {"a": {"x": 4}}, None)
    check(cadio.read(_p)[0] == {"a": {"x": 4}}, "passing no stamp writes unconditionally")

    # COMPRESSED AT REST. A done county is gzipped in place under the same
    # name; read() and load() sniff the magic bytes, so no caller can tell —
    # and a pass that rewrites it keeps it gzipped, unless the intake driver
    # (CADIO_PLAIN=1, several passes a turn, one compress at the end) asks
    # for plain.
    _cty = {"apn%d" % i: {"parcel.gross_acres": 12.5, "parcel.water_ccn": "NONE", "_situs": "700 CR 117"}
            for i in range(300)}
    cadio.write(_p, _cty)
    _before, _after = cadio.compress(_p)
    check(cadio.is_gzipped(_p) and _after < _before / 5,
          f"compress() gzips in place under the same name ({_before:,} -> {_after:,} bytes)")
    check(cadio.load(_p) == _cty and cadio.read(_p)[0] == _cty,
          "load() and read() sniff a gzipped county and parse it")
    _d5, _s5 = cadio.read(_p)
    _d5["apn0"]["parcel.gross_acres"] = 5
    cadio.write(_p, _d5, _s5)
    check(cadio.is_gzipped(_p) and cadio.load(_p)["apn0"]["parcel.gross_acres"] == 5,
          "a write over a gzipped county lands gzipped, stamped and unclobbered — a pass run by hand leaves the disk as it found it")
    os.environ[cadio.PLAIN_ENV] = "1"
    try:
        _d6, _s6 = cadio.read(_p); _d6["apn0"]["parcel.gross_acres"] = 6
        cadio.write(_p, _d6, _s6)
    finally:
        del os.environ[cadio.PLAIN_ENV]
    check(not cadio.is_gzipped(_p) and cadio.load(_p)["apn0"]["parcel.gross_acres"] == 6,
          "under the intake driver (CADIO_PLAIN) the same write lands plain, for the driver to compress once at the end of the county's turn")
    check(cadio.compress(_p)[1] == cadio.compress(_p)[1],
          "compressing twice is a no-op the second time")

    # TRUNCATE-THEN-WRITE. open(w) empties the file before writing a byte, and
    # Bexar is 283 MB — seconds of exposure. A kill in that window used to
    # destroy a county's entire enrichment, with no copy anywhere.
    _big = {"k%d" % i: {"v": i} for i in range(500)}
    cadio.write(_p, _big)
    class _Boom(Exception): pass
    _real = json.dump
    def _explode(obj, fh, *a, **k):
        _real({"partial": True}, fh)
        raise _Boom("killed mid-write")
    json.dump = _explode
    try:
        cadio.write(_p, {"replacement": True})
    except _Boom:
        pass
    finally:
        json.dump = _real
    check(cadio.read(_p)[0] == _big,
          "a crash mid-write leaves the ORIGINAL file whole — nothing is truncated")
    check(not [f for f in os.listdir(_td) if f.startswith(".cadio-")],
          "...and the failed attempt leaves no temp file behind")

# Every tool that rewrites a county file must go through it. A new bulk tool
# copying the old open(path,"w") idiom reintroduces both failures at once.
_bulk = os.path.dirname(os.path.abspath(__file__))
_offenders = []
for _f in sorted(os.listdir(_bulk)):
    if not _f.endswith(".py") or _f in ("cadio.py", "test_tx_map.py"):
        continue
    _src = open(os.path.join(_bulk, _f), encoding="utf-8").read()
    if "json.dump(data, fh)" in _src:
        _offenders.append(_f)
check(not _offenders,
      f"no bulk tool rewrites a county file with a plain truncating open{_offenders or ''}")

print()
print("acreage: the Web Mercator area factor")

import acreage_audit as _aa                                        # noqa: E402

# StratMap's GIS_AREA is a PLANAR area and for 51 counties the plane is Web
# Mercator, whose area scale is exactly 1/cos^2(lat). Measured on Karnes:
# GIS_AREA matches the Mercator planar shoelace to 0.02% and exceeds LEGAL_AREA
# by 1.3047 against a predicted 1.2990.
check(abs(_aa.mercator_factor(0.0) - 1.0) < 1e-9,
      "no inflation at the equator, where Mercator is true to scale")
check(abs(_aa.mercator_factor(28.671) - 1.2990) < 0.001,
      "1.299x at Karnes's latitude — the ratio measured against its own shapefile")
check(_aa.mercator_factor(36.0) > _aa.mercator_factor(26.0),
      "the error GROWS with latitude, so a single constant cannot correct it")
check(abs(_aa.mercator_factor(36.06) - 1.530) < 0.002,
      "1.53x in the Panhandle — half again the true ground acreage")

# ONE-SIDED ON PURPOSE. Matching the predicted factor within a tolerance sounds
# tighter and is strictly worse: Karnes, the county proven Mercator against its
# own shapefile, measures 1.647 against a predicted 1.301 because a second
# defect stacks on top. A two-sided window rejected exactly the county the
# whole finding rests on.
_k = _aa.mercator_factor(28.671)
check(1.647 >= _k * 0.9, "a county inflated BEYOND the projection factor still flags")
check(not (0.918 >= _k * 0.9), "a healthy county (Travis, 0.918) does not flag")
check(1.30 >= _k * 0.9, "a county inflated by exactly the factor flags")

print()
print("co-tenancy: acreage and POSITION")

import cotenancy_bulk as _ct                                       # noqa: E402

# The first cut keyed on legal text plus acreage and was wrong both ways.
# Crane carries 163 accounts on ONE section, all at the identical centroid and
# the identical 864.062733 acres, under 101 different renderings of the same
# legal and with 719 records carrying no legal at all. Frio has 405 parcels at
# exactly 0.161 acres scattered over 27 km — identical subdivision lots that
# share a SIZE, not a piece of land.
def _rec(ac, lat, lon, legal=""):
    return {"parcel.gross_acres": ac, "location.lat": lat,
            "location.lon": lon, "_legal": legal}

_a = _rec(864.062733, 31.4001, -102.3502, "AB 973 BLK B-27 SEC 2 PSL TOM BRINGHURST")
_b = _rec(864.062733, 31.4001, -102.3502, "SEC 2 BLK B-27 PSL ABST 973 1/2 INT IN U")
_c = _rec(864.062733, 31.4001, -102.3502, "")
check(_ct.group_key(_a) == _ct.group_key(_b) == _ct.group_key(_c),
      "one tract groups however its legal is worded, or if it has none at all")

_far1 = _rec(0.161, 28.6000, -99.1000, "S 1/2 OF 14 2 ORANGE GROVE")
_far2 = _rec(0.161, 28.8500, -99.4000, "N 1/2 OF 14 2 ORANGE GROVE")
check(_ct.group_key(_far1) != _ct.group_key(_far2),
      "identical lots 27 km apart are the same SIZE, not the same land")

_near = _rec(864.062733, 31.4002, -102.3502)
check(_ct.group_key(_a) != _ct.group_key(_near),
      "position is matched tightly — ~1 m, not a neighbourhood")
check(_ct.group_key(_rec(864.0, 31.4, None)) is None
      and _ct.group_key(_rec(None, 31.4, -102.3)) is None
      and _ct.group_key(_rec(0.0, 31.4, -102.3)) is None,
      "a record with no position or no acreage cannot be placed, and says so")

_g = _ct.analyse({"1": _a, "2": _b, "3": _c, "4": _far1, "5": _far2})
check(len(_g) == 1 and len(next(iter(_g.values()))) == 3,
      "only the genuinely shared tract is reported, and it carries all 3 accounts")

# ABSENCE IS COUNTY PRACTICE. Andrews and Angelina return zero shared tracts,
# and they are not counties where nobody shares land — they are counties whose
# appraisal district does not open an account per undivided interest.
check(_ct.analyse({"1": _far1, "2": _far2}) == {},
      "a county whose CAD does not split interests yields nothing, not a guess")
import energyscore as _esc                                         # noqa: E402
_bare = {"parcel.plays": ["Wolfcamp"], "parcel.wells_checked_m": 400.0,
         "parcel.wells_on_site": 0}
check(_esc.score_availability(_bare).value
      == _esc.score_availability({**_bare, "parcel.cotenant_accounts": 1}).value,
      "no cotenant field scores the same as one account — absence makes no "
      "claim about ownership, in either direction")

print()
print("acreage: the source probe")

# The ratio sections raise an alarm and refuse to name a cause, because a
# planar area field, a wrong unit and duplicated records all inflate a county
# sum the same way. Only measuring the published figure against the geometry it
# describes settles it — and it settled seven counties nobody knew about.
check(abs(_aa.FT2_PER_M2 - 10.7639) < 0.001,
      "the square-feet constant is ft2 per acre over m2 per acre")
import landingest as _li                                           # noqa: E402
check("Travis" in _li.STRATMAP_ACRE_FIX and len(_li.STRATMAP_ACRE_FIX) >= 8,
      f"the ft2 table holds every MEASURED county, not just the first one found "
      f"({len(_li.STRATMAP_ACRE_FIX)})")
check(all(abs(v - _aa.FT2_PER_M2) < 1e-6 for v in _li.STRATMAP_ACRE_FIX.values()),
      "every entry divides by the same constant — a per-county fudge factor "
      "would mean the diagnosis was guessed rather than measured")
check(_li.stratmap_acres("Harris", 10.7639) is not None
      and abs((_li.stratmap_acres("Harris", 107.639) or 0.0) - 10.0) < 0.01,
      "Harris — 536,505 parcels — is corrected, not just Travis")
check(_li.stratmap_acres("Midland", 100.0) == 100.0,
      "a county that was measured CLEAN is left alone")
check(_li.stratmap_acres("Travis", None) is None,
      "absence stays absence rather than becoming zero")

print()
print("acreage repair")

import acres_repair as _ar                                         # noqa: E402

check(abs(_ar.factor(28.671) * 1.2990 - 1.0) < 0.001,
      "the correction is exactly the inverse of the Mercator area factor")
check(abs(_ar.factor(0.0) - 1.0) < 1e-9, "nothing to remove at the equator")

with tempfile.TemporaryDirectory() as _td:
    def _county(body):
        q = os.path.join(_td, "C%d.json" % len(os.listdir(_td)))
        with open(q, "w") as fh:
            json.dump(body, fh)
        return q

    # Only reprojected counties. Motley claims 15x its own area and is NOT
    # reprojected — its inflation is overlapping records, and correcting it
    # here would replace one wrong number with a differently wrong one.
    plain = _county({"1": {"parcel.gross_acres": 100.0, "location.lat": 31.0}})
    check(_ar.plan(plain) is None,
          "a county with no _reprojected marker is not in scope at all")
    check(_ar.apply_to(plain) == (0, 0), "...and applying to it changes nothing")

    merc = _county({"_reprojected": True,
                    "1": {"parcel.gross_acres": 100.0, "location.lat": 31.0}})
    n, sk = _ar.apply_to(merc)
    got = json.load(open(merc))["1"]["parcel.gross_acres"]
    check(n == 1 and abs(got - 100.0 * _ar.factor(31.0)) < 0.01,
          f"a reprojected parcel is scaled by cos^2 of its OWN latitude ({got})")

    # APPLIED ONCE. Twice is worse than never: nothing downstream would look
    # wrong enough for anyone to notice a county 25% too small.
    again, _ = _ar.apply_to(merc)
    check(again == 0 and abs(json.load(open(merc))["1"]["parcel.gross_acres"] - got) < 1e-9,
          "a second pass is refused, so the correction can never compound")
    check((_ar.plan(merc) or {}).get("already"), "...and the plan reports it as already done")

    # The factor varies with latitude, so a parcel with no centroid cannot be
    # corrected at all. Left as published and COUNTED, never quietly guessed.
    nolat = _county({"_reprojected": True,
                     "1": {"parcel.gross_acres": 100.0},
                     "2": {"parcel.gross_acres": 50.0, "location.lat": 31.0}})
    n2, sk2 = _ar.apply_to(nolat)
    check(n2 == 1 and sk2 == 1,
          "a parcel with no latitude is left as published and reported, not guessed")
    check(json.load(open(nolat))["1"]["parcel.gross_acres"] == 100.0,
          "...and its acreage is untouched")

print()
print("index build: a parcel cannot be a large share of its own county")

# WHY THIS EXISTS. Six rows in the 12,122,481-parcel statewide index carried an
# acreage larger than their county can hold, and every one of them was
# contradicted by its own district record. Dawson apn 6877 was indexed at
# 491,499.962 acres — 85% of Dawson County — against a legal description reading
# "...OUT OF SW/4 144.870 ACRES"; the buildings pass had found 7,750 buildings
# "on" it, which is the city of Lamesa. Nolan 20968 (197,289 ac, legal "T&P BLK
# 22 SEC 062" — one section) carries 10,688 buildings, which is Sweetwater.
# Whatever polygon produced those figures was not the parcel the account
# describes, so the acreage taken from it is not this parcel's acreage.
#
# The invariant, not the incident: parcels TILE a county, so a parcel claiming a
# quarter of its county's PUBLISHED area is a record whose geometry is not its
# own. That is true of any county and any vendor, which is why it is tested this
# way and not by listing six apns.
import build_index as _bi                                            # noqa: E402
import tempfile as _tf3                                              # noqa: E402

# The denominator must not be the thing under suspicion. The first cut measured
# each parcel against its own county's SUMMED acreage — a total the corrupt
# parcel is itself part of — and Frio, Nolan and Kent inflated their own
# denominators enough to hide in them: three of the six escaped. The published
# county area cannot be moved by the roll.
_kenedy = _bi.county_acres("Kenedy")
check(_kenedy is not None and abs(_kenedy / 640.0 - 1945) / 1945 < 0.02,
      f"county areas come from the county layer the map already ships, and "
      f"Kenedy measures {(_kenedy or 0) / 640.0:,.0f} sq mi against a published "
      f"1,945 (<2%)")
check(_bi.county_acres("Nowhere") is None,
      "a name the layer does not carry has no denominator — and no denominator "
      "is no evidence, so nothing in it is refused")

try:
    import pyarrow                                                   # noqa: F401,E402
    _ARROW = True
except ImportError:                                                  # pragma: no cover
    _ARROW = False
check(_ARROW, "pyarrow is present to build an index (CI installs it before this "
              "suite; without it the index build cannot be tested at all)")

if _ARROW:
    import pyarrow.parquet as _pq                                    # noqa: E402

    # parcel.land_value comes from the appraisal roll and is tied to the
    # ACCOUNT, not to a polygon, so it must survive a refusal untouched — the
    # rule is "what was measured at the wrong size", not "everything on the row".
    _FIELDS = ["parcel.gross_acres", "location.lat", "location.lon",
               "parcel.land_value", "parcel.county_offset_m",
               "parcel.county_geom"] + list(_bi.ACREAGE_WINDOWED)

    def _cols(t, names):
        return {n: t.column(n).to_pylist() for n in names}

    def _built(county, records):
        """Build a one-county index from records and read the acreage back.
        The directory goes with the function: this suite ends in os._exit, so
        nothing at exit would remove it, and six were left in /tmp per run."""
        with _tf3.TemporaryDirectory() as d:
            src = os.path.join(d, county + ".json")
            with open(src, "w", encoding="utf-8") as fh:
                json.dump(records, fh)
            meta = _bi.build_county(src, _FIELDS, out_dir=d)
            t = _pq.read_table(os.path.join(d, county + ".parquet"))
            apns = [str(x) for x in t.column("apn").to_pylist()]
            rows = {a: {} for a in apns}
            for f in _FIELDS:
                for a, v in zip(apns, t.column(f).to_pylist()):
                    rows[a][f] = v
            return meta, {a: r["parcel.gross_acres"] for a, r in rows.items()}, rows

    # The windowed fields are given real values on every parcel, so "cleared"
    # and "never stamped" cannot be confused with one another.
    _WINDOWED_VALS = {"parcel.bldg_checked_m": 700.0, "parcel.bldg_count": 3.0,
                      "parcel.bldg_footprint_m2": 400.0, "parcel.bldg_largest_m2": 200.0,
                      "parcel.bldg_nearest_m": 50.0, "parcel.bldg_source": "OpenStreetMap",
                      "parcel.burnable_pct": 90.0, "parcel.dem_res_m": 10.0,
                      "parcel.dem_slope_p90_pct": 3.0, "parcel.dem_slope_pct": 1.5,
                      "parcel.developed_pct": 2.0, "parcel.elev_m": 900.0,
                      "parcel.fuel_group": "grass", "parcel.fuel_model": "GR2 — low-load",
                      "parcel.high_fuel_pct": 1.0, "parcel.landcover": "pasture/hay",
                      "parcel.landcover_mix": "{}", "parcel.relief_m": 12.0,
                      "parcel.tree_pct": 4.0}
    _base = {"location.lat": 32.7, "location.lon": -101.9,
             "parcel.land_value": 123_456.0, **_WINDOWED_VALS}
    _ordinary = {str(i): {"parcel.gross_acres": 640.0, **_base} for i in range(100)}
    _meta, _got, _rows = _built("Dawson", {**_ordinary,
                                    "6877": {"parcel.gross_acres": 491_499.962, **_base}})
    check(_got["6877"] is None,
          "the parcel that claimed 85% of Dawson County indexes as UNKNOWN")
    # NOT CLAMPED, AND NOT READ OUT OF THE LEGAL TEXT. Either would write a
    # number nobody measured, and every screen downstream would read it as a
    # measurement. Unknown is the one honest value.
    check(all(_got[k] == 640.0 for k in _ordinary),
          "...and every other parcel in the county is untouched")
    check(_meta.get("acreage_refused") == 1,
          f"...and the rebuild says out loud how many it refused "
          f"({_meta.get('acreage_refused')})")

    # THE REFUSAL TRAVELS WITH THE CAUSE. The acreage is an INPUT to four passes,
    # each of which samples a circle whose radius it computes from the acreage.
    # 491,499.962 acres gave the buildings pass a 25,162-METRE radius, and inside
    # a 25 km circle around Dawson 6877 is the city of Lamesa — which is why the
    # index said 7,750 buildings on a tract whose deed says 144.870 acres. Those
    # numbers are the same corruption, multiplied by the radius, so they go with
    # it rather than being left behind to describe the wrong ground.
    _left = {f: _rows["6877"][f] for f in _bi.ACREAGE_WINDOWED if _rows["6877"][f] is not None}
    check(not _left,
          f"every field sampled over a window sized by that acreage goes with it "
          f"— a radius computed from a wrong number sampled the wrong ground "
          f"(left standing: {sorted(_left)})")
    check(len(_bi.ACREAGE_WINDOWED) >= 19
          and "parcel.bldg_count" in _bi.ACREAGE_WINDOWED
          and "parcel.developed_pct" in _bi.ACREAGE_WINDOWED
          and "parcel.dem_slope_pct" in _bi.ACREAGE_WINDOWED
          and "parcel.fuel_model" in _bi.ACREAGE_WINDOWED,
          f"the windowed set is taken from the four passes themselves, so adding "
          f"a field to one of them cannot leave it behind here "
          f"({len(_bi.ACREAGE_WINDOWED)} fields)")
    # ...AND NO FURTHER. The roll's own valuation belongs to the account, not to
    # a polygon, so a geometry failure is no reason to stop reporting it.
    check(_rows["6877"]["parcel.land_value"] == 123_456.0,
          "the appraisal roll's land value survives — it was never measured off "
          "the geometry that failed")
    check(all(_rows[k]["parcel.bldg_count"] == 3.0 for k in _ordinary),
          "...and no other parcel in the county loses anything")

    # THE FALSE POSITIVE THIS MUST NOT HAVE. Texas's largest legitimate parcel
    # is a King Ranch tract in Kenedy County — 172,331 acres, 13.8% of the
    # county — and the district's own legal states "ACRES 173277.3", agreeing
    # with the index to half a percent. Refusing that would delete exactly the
    # tracts this product exists to find. The threshold sits at twice its share.
    _meta2, _got2, _rows2 = _built("Kenedy", {**_ordinary,
                                      "131-1300-004-01-0-0-0-00": {
                                          "parcel.gross_acres": 172_331.466829,
                                          **{**_base, "location.lat": 26.9,
                                             "location.lon": -97.7}}})
    check(_got2["131-1300-004-01-0-0-0-00"] == 172_331.466829
          and "acreage_refused" not in _meta2,
          "the real 172,331-acre King Ranch tract is kept — the largest parcel "
          "in Texas is not the same thing as an impossible one")

    # THE TWO FIXES MUST NOT UNDO EACH OTHER. acres_repair nulls an impossible
    # acreage in the county file itself and records what it claimed in
    # _acres_impossible. A county repaired that way then arrives here with a
    # NULL acreage — nothing trips the cap — and without the second clause the
    # nineteen fields measured at the impossible size would come straight back
    # into the index looking perfectly ordinary.
    _meta4, _got4, _rows4 = _built("Dawson", {**_ordinary,
                                   "6877": {"parcel.gross_acres": None,
                                            "_acres_impossible": 491_500.0, **_base}})
    _left4 = {f for f in _bi.ACREAGE_WINDOWED if _rows4["6877"][f] is not None}
    check(not _left4 and _meta4.get("acreage_refused") == 1,
          f"a parcel already repaired at source still loses everything measured "
          f"at the size it no longer claims (left standing: {sorted(_left4)})")

    # A county the layer cannot name refuses nothing, however the roll reads.
    _meta3, _got3, _rows3 = _built("Testcounty", {"1": {"parcel.gross_acres": 9_000_000.0, **_base}})
    check(_got3["1"] == 9_000_000.0 and "acreage_refused" not in _meta3,
          "without a published area there is nothing to measure against, and a "
          "missing denominator never becomes a verdict")

    # The threshold read as a rule rather than a number, so changing the
    # constant has to change a test that says what it means.
    check(0 < _bi.IMPLAUSIBLE_COUNTY_SHARE < 1,
          f"the share is a fraction of the county's area, not a percentage or "
          f"an acre count ({_bi.IMPLAUSIBLE_COUNTY_SHARE})")
    check(_bi.IMPLAUSIBLE_COUNTY_SHARE > 0.138 * 1.5,
          "and it clears the largest REAL Texas parcel (13.8% of Kenedy) by "
          "half again, so the margin is deliberate rather than incidental")

print()
print("a parcel is filed under a county that does not contain it")

# WHY THIS EXISTS. 253 county files are built by handing stratmap_convert a
# county NAME and a StratMap ZIP, and the name is whatever the person who
# downloaded it typed. The source cannot check it: its FIPS and COUNTY columns
# are file-level constants, identical on all 17,581 rows of Comanche's download
# and all 709,541 of Bexar's, so they identify the file and say nothing about
# any row. Comanche's real download carries 458 rows whose geometry lies in
# Erath or Eastland, every one stamped COUNTY=COMANCHE, and 398 of those have no
# GEO_ID, no owner, no legal description and no situs.
#
# The invariant, not the incident. Nothing below names a parcel id, a county
# pair or a count from the current data: the tests are that the authority is
# the right authority, that the uncertainty subtracted is measured rather than
# chosen, that a record with no identity of its own is separable from a real
# border parcel, and that the index refuses the first and keeps the second.
import county_shapes as _cs                                           # noqa: E402

check(len(_cs.shapes()) == 254,
      f"the containment authority carries all 254 Texas counties "
      f"({len(_cs.shapes())}) — a missing county would report every parcel in "
      f"it as belonging nowhere")

# THE BAND IS MEASURED, NOT CHOSEN. build_county_bounds computes the worst
# vertex displacement its own simplification caused, on every county, against
# the unsimplified Census geometry, and writes it beside the layer. If that
# number ever stops being written, county_shapes falls back to something LARGER
# rather than to zero: an unmeasured boundary must not be allowed to accuse a
# parcel.
_BROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_bmeta = json.load(open(os.path.join(_BROOT, "data", "boundaries",
                                     "tx_counties.meta.json"), encoding="utf-8"))
check(_bmeta.get("counties_measured") == _bmeta.get("counties") == 254,
      f"the displacement is measured on every county, not sampled "
      f"({_bmeta.get('counties_measured')} of {_bmeta.get('counties')})")
check(0 < _cs.BAND_M <= 60,
      f"the band is a real measured displacement ({_cs.BAND_M} m), neither zero "
      f"— which would make the simplification itself a finding — nor wide "
      f"enough to swallow the defect")
check(abs(_cs.BAND_M - _bmeta["max_displacement_m"]) < 1e-9,
      "and county_shapes reads that measurement rather than restating it")

# THE SECOND HALF OF THE UNCERTAINTY IS THE PARCEL'S OWN COORDINATE.
# stratmap_convert stores the shape's BOUNDING-BOX MIDPOINT, not a centroid. For
# a tract hugging the county line that midpoint can legitimately sit on the far
# side of it, and how far is bounded by the tract's own size.
check(_cs.bbox_slack_m(None) == 0.0 and _cs.bbox_slack_m(0) == 0.0,
      "an unsized record earns no slack — inventing some for a record with no "
      "acreage would hide exactly the shells this measurement exists to find")
check(400 < _cs.bbox_slack_m(100) < 500,
      f"a 100-acre tract is ~636 m square, so its midpoint can be ~450 m off "
      f"({_cs.bbox_slack_m(100):.0f} m)")
check(_cs.bbox_slack_m(0.25) < 30,
      f"a quarter-acre lot earns almost none ({_cs.bbox_slack_m(0.25):.0f} m), "
      f"so the slack cannot be used as a blanket excuse")
check(_cs.bbox_slack_m(1000) > _cs.bbox_slack_m(100) > _cs.bbox_slack_m(1),
      "and it rises with the parcel, because that is what it is derived from")

# CONTAINMENT ITSELF, on real places rather than fixtures. These are city-hall
# coordinates: if the layer, the ray casting or the axis order were wrong, a
# county seat would not be in its own county.
for _cty, _lon, _lat in (("Travis", -97.7431, 30.2672),        # Austin
                         ("Bexar", -98.4936, 29.4241),         # San Antonio
                         ("El Paso", -106.4850, 31.7619),      # El Paso
                         ("Cameron", -97.4975, 25.9018)):      # Brownsville
    check(_cs.contains(_cty, _lon, _lat) is True and _cs.county_of(_lon, _lat) == _cty,
          f"{_cty}'s county seat is inside {_cty}, and no other county claims it")
check(_cs.contains("Travis", -98.4936, 29.4241) is False,
      "...and San Antonio is NOT in Travis County, so the test can fail")
check(_cs.contains("Nowhere", -97.7431, 30.2672) is None,
      "a county the layer cannot name gets no opinion, rather than a False that "
      "would accuse every parcel in it")
check(_cs.county_of(-90.0, 30.0) is None,
      "a point outside Texas belongs to no Texas county, and is not rounded "
      "into the nearest one")

# A LEGITIMATE BORDER PARCEL MUST SURVIVE. Counties really do contain parcels
# whose geometry crosses the line, and a fix that swept those up would delete
# the large rural tracts this product exists to find.
_bex = _cs.shapes()["Bexar"]
_edge_lon, _edge_lat = _bex.minx - 0.0015, (_bex.miny + _bex.maxy) / 2   # ~140 m out
check(_cs.beyond_uncertainty("Bexar", _edge_lon, _edge_lat, 100.0) is None,
      "a 100-acre tract whose midpoint falls ~140 m outside its county is "
      "inside its own bounding-box slack and is not a finding")
check(_cs.beyond_uncertainty("Bexar", _bex.minx - 0.30, _edge_lat, 100.0) is not None,
      "...and the same tract 30 km out is, so the slack is a bound and not an "
      "amnesty")
check(_cs.beyond_uncertainty("Bexar", (_bex.minx + _bex.maxx) / 2,
                             (_bex.miny + _bex.maxy) / 2, None) is None,
      "a parcel inside its county is never a finding, whatever its acreage says")

# A COUNTY LINE THAT RUNS DUE EAST-WEST IS STILL A LINE. Containment skips horizontal edges (they never cross the ray),
# and distance once skipped them too: a point 0.67 mi south of Martin County's straight south line read 1.61 mi out, the
# distance to the next edge, so a FracFocus job there was flagged as filed in the wrong county.
_mar = _cs.shapes()["Martin"]
_mar_south = min(y for e in _mar._edges for y in (e[1], e[3]))
check(abs((_cs.distance_m("Martin", -101.83591, _mar_south - 0.0094) or 0.0) - 0.0094 * _cs.M_PER_DEG) < 25
      and any(e[1] == e[3] for e in _mar._edges),
      f"the distance to a county is measured to every edge, the due east-west ones included "
      f"({_cs.distance_m('Martin', -101.83591, _mar_south - 0.0094):.0f} m below Martin's south line)")

# WHAT MAKES A RECORD A SHELL is identity, not distance. Imported from the
# converter so the ingest check and the repair cannot drift apart.
sys.path.insert(0, os.path.join(_BROOT, "platform", "etl"))
from stratmap_convert import _no_identity as _noid                    # noqa: E402

check(_noid({"_owner": "SMITH JOHN"}, "12345") is False,
      "a record with an owner name is not a shell, wherever its geometry is")
check(_noid({"_legal": "T&P BLK 22 SEC 62"}, "12345") is False,
      "nor is one with a legal description")
check(_noid({"parcel.land_value": 4200.0}, "12345") is False,
      "nor is one the district has valued")
check(_noid({"_situs": " , "}, "12345") is True,
      "a situs made only of the punctuation left when number, street and city "
      "are all absent is not an address")
check(_noid({"_situs": "101 MAIN ST"}, "12345") is False,
      "...and a real one is")
check(_noid({}, "131-1300-004-01-0-0-0-00") is False,
      "a district-issued account number is identity by itself — an empty row "
      "under a real GEO_ID is a gap in the roll, not a phantom parcel")
check(_noid({}, "12345") is True,
      "a bare short Prop_ID is the converter's own fallback having fired, which "
      "means the row reached the shapefile with no account attached")

if _ARROW:
    # THE INDEX REFUSES A SHELL AND KEEPS EVERYTHING ELSE. Marked in the county
    # file by county_repair (or at ingest by stratmap_convert); kept out of the
    # statewide index because the defect is the record's identity, not any one
    # value; and never deleted — the record and its reason stay on disk.
    _mq, _gq, _rq = _built("Dawson", {**_ordinary,
                           "999": {"parcel.gross_acres": 12.0, **_base,
                                   "_quarantine": "county_shell",
                                   "parcel.county_offset_m": 4200.0,
                                   "parcel.county_geom": "Lynn"}})
    check("999" not in _gq,
          "a quarantined shell is absent from the statewide index")
    check(_mq.get("quarantined") == 1,
          f"...and the build says how many it kept out "
          f"({_mq.get('quarantined')}) rather than shrinking quietly")
    check(len(_gq) == len(_ordinary) and all(_gq[k] == 640.0 for k in _ordinary),
          "...and every other parcel in the county is indexed untouched")
    _mk, _gk, _rk = _built("Dawson", {**_ordinary,
                           "998": {"parcel.gross_acres": 12.0, **_base,
                                   "parcel.county_offset_m": 4200.0,
                                   "parcel.county_geom": "Lynn"}})
    check(_bi.kind("parcel.county_offset_m") == "double"
          and _bi.kind("parcel.county_geom") == "string"
          and "parcel.county_offset_m" in _bi.field_set(),
          "the offset is an INDEXED field, typed as a number. The launch gate's "
          "critical check is that every misfiled parcel in the index is marked "
          "as one, and it cannot read the identity fields — owner, legal and "
          "situs are deliberately not indexed — so the verdict has to travel "
          "as a column. A proxy built from land value and key shape was tried "
          "and flagged 231 real parcels")
    check(_rk["998"]["parcel.county_offset_m"] == 4200.0
          and _rk["998"]["parcel.county_geom"] == "Lynn",
          "...and it arrives in the index intact, so a stale county file or an "
          "unchecked county shows up as a missing mark rather than as silence")
    check("998" in _gk and "quarantined" not in _mk,
          "a record that is merely OUTSIDE its county — with an owner, a legal "
          "description, a value — is indexed with its provenance, not refused: "
          "a cross-county parcel is a real thing and the offset is evidence "
          "about the coordinate, not a verdict on the parcel")

print()
print("boundary recovery")

import rings_bulk as _rb                                           # noqa: E402

# REACH SCALES WITH THE PARCEL. A well 300 m from a centroid may be on this
# parcel or the neighbour's, and that is the whole reason boundaries matter —
# but a fixed radius decides which parcels to fetch them FOR, and a fixed 400 m
# would exclude exactly the large tracts a mineral buyer is most interested in.
check(_rb.reach_m({"parcel.gross_acres": 1.0}) == _rb.MIN_REACH_M,
      "a small parcel never searches less than the wells pass's own radius")
check(_rb.reach_m({"parcel.gross_acres": 600.0}) > 700,
      "a 600-acre tract is ~1.5 km across, so its reach is far past 400 m")
check(_rb.reach_m({}) == _rb.MIN_REACH_M and _rb.reach_m({"parcel.gross_acres": 0}) == _rb.MIN_REACH_M,
      "an unknown or zero acreage falls back to the floor, never to zero")

# A boundary only changes an answer where something is near enough to be
# arguably ON the parcel. Everything else costs bytes and buys nothing.
check(_rb.wants_rings({"parcel.gross_acres": 10.0, "parcel.nearest_well_m": 120.0}),
      "a parcel with a well inside its reach wants a boundary")
check(not _rb.wants_rings({"parcel.gross_acres": 10.0, "parcel.nearest_well_m": 9999.0}),
      "a parcel with no well within reach gets the same answer from its centroid")
check(not _rb.wants_rings({"parcel.gross_acres": 10.0}),
      "a parcel nothing has looked at is not fetched on spec")
check(_rb.wants_rings({"parcel.gross_acres": 600.0, "parcel.nearest_well_m": 700.0}),
      "...and a 700 m well DOES reach a 600-acre tract, where 400 m would have "
      "excluded it")
check(not _rb.wants_rings({"parcel.nearest_well_m": 100.0, "rings": [[[0, 0]]]}),
      "a parcel that already has a boundary is not re-fetched")

# 51 counties arrive in Web Mercator. A ring converted HALF way is worse than
# one not converted at all, because nothing downstream rejects it.
class _Shape:
    def __init__(self, points, parts=None):
        self.points = points
        self.parts = parts or [0]
_sq = [(-98.5, 30.2), (-98.4, 30.2), (-98.4, 30.3), (-98.5, 30.3), (-98.5, 30.2)]
check(_rb.rings_from(_Shape(_sq)) is not None, "a WGS84 ring converts")
import math as _math
_R = 6378137.0
def _to_merc(lon, lat):
    return (_R * _math.radians(lon),
            _R * _math.log(_math.tan(_math.pi / 4 + _math.radians(lat) / 2)))
_merc = _rb.rings_from(_Shape([_to_merc(x, y) for x, y in _sq]))
check(_merc is not None and len(_merc) == 1, "a Mercator ring converts rather than being refused")
assert _merc is not None
_back = _merc[0]
check(all(abs(_back[i][0] - _sq[i][0]) < 1e-4 and abs(_back[i][1] - _sq[i][1]) < 1e-4
          for i in range(len(_sq))),
      f"...and lands back on the same degrees it started from ({_back[0]} vs {list(_sq[0])})")
check(_rb.rings_from(_Shape([(4.2e7, 3.5e6)] * 5)) is None,
      "a coordinate that is STILL not degrees after conversion is refused, not "
      "passed on as something nothing downstream can use")
check(_rb.rings_from(_Shape([])) is None, "an empty shape yields no ring")

# THE APN, and the strip that has to come first. Tarrant publishes GEO_ID as
# blank padding and carries the key in PROP_ID; testing the raw value let a
# whitespace-only GEO_ID pass the emptiness check and then strip to nothing, so
# every one of its 340,480 parcels matched no boundary.
def _number(geo, prop):
    return _rb.source_apn({"GEO_ID": geo, "PROP_ID": prop})


check(_number("  ", "14437-2-1") == "14437-2-1",
      "a blank-padded GEO_ID falls through to PROP_ID rather than yielding ''")
check(_number("", "14437-2-1") == "14437-2-1", "so does an empty one")
check(_number(None, "14437-2-1") == "14437-2-1", "and a null one")
check(_number("62000", "9999") == "62000",
      "GEO_ID wins when it actually carries a value: the converter's own rule, read from there")
check(_number(" 62000 ", "") == "62000", "and it is returned stripped")
check(_number("", "") == "" and _rb.source_apn({"GEO_ID": "x"}) == "x",
      "no key at all yields empty, and a missing field is no fault")
check(_rb.rings_from(_Shape(_sq[:2])) is None,
      "two points are not a ring — a degenerate polygon is refused, not stored")
_multi = _rb.rings_from(_Shape(_sq + [(-98.3, 30.2), (-98.2, 30.2), (-98.2, 30.3),
                                      (-98.3, 30.3), (-98.3, 30.2)], parts=[0, 5]))
check(_multi is not None and len(_multi) == 2,
      "a multipart parcel keeps BOTH tracts — _inside_any is even-odd, so two "
      "disjoint rings each toggle once and a well on either is on the parcel")

# ---- who runs the septic rules -----------------------------------------------
# The queue's ranking now rests on whether a county holds its own TCEQ-approved
# OSSF order, parsed out of a state result page. The page is a tag soup with no
# table structure worth trusting, so the parser is the risk, not the fetch.

print("\nOSSF authorized agents")
import ossf_agents as _oa                                            # noqa: E402

_page = """<html><body>
<div>Search Results</div>
<table><tr><th>Authorized Agent</th><th>Area Served</th></tr>
<tr><td>CITY OF MINERAL WELLS AUTHORIZED AGENT</td><td>City limits, administered by Palo Pinto Co</td></tr>
<tr><td>PARKER COUNTY AUTHORIZED AGENT</td><td>unincorporated County + City of Millsap</td></tr>
<tr><td>CITY OF WEATHERFORD AUTHORIZED AGENT</td><td>City limits</td></tr>
<tr><td>REGION 04 - DFW METROPLEX</td><td></td></tr>
</table><a>Return to top of page</a></body></html>"""
_r = _oa.parse(_page)
check(_r["parsed"] and len(_r["agents"]) == 3,
      "three agent rows come out of the result page, region excluded")
check(_r["region"] == "REGION 04 - DFW METROPLEX",
      "the TCEQ region is pulled out separately, not counted as an agent")
_c = _oa.classify("Parker", _r)
check(_c["county_is_agent"] and _c["other_agents"] == 2,
      "the COUNTY's own row is told apart from the cities inside it")
# The trap: a city whose name contains the county's. "CITY OF PARKER" must not
# be mistaken for "PARKER COUNTY" — that would report a local septic order the
# county does not have, and promote an unread county to verified.
_r2 = _oa.parse(_page.replace("PARKER COUNTY AUTHORIZED AGENT",
                              "CITY OF PARKER AUTHORIZED AGENT"))
check(not _oa.classify("Parker", _r2)["county_is_agent"],
      "a CITY sharing the county's name is not the county — no order is invented")
check(_oa.classify("Parker", _r2)["other_agents"] == 3,
      "...and it still counts as an agent, just not the county's")
# A page that came back as an error, a login wall, or an empty result must say
# so rather than reporting a county with no agents — absence of a parse is not
# absence of an order.
_bad = _oa.parse("<html><body>Service temporarily unavailable</body></html>")
check(_bad["parsed"] is False,
      "an unparseable page reports parsed=False, never 'this county has none'")
# NAME FOLDING. TCEQ writes MCLENNAN and DE WITT; this platform writes McLennan
# and DeWitt; .title() produces Mclennan and De Witt and matches neither. Four
# counties read as "not checked" in the research queue because of it — a silent
# hole in a register that reports 254 of 254 resolved.
check(_oa._canon("McLennan") == _oa._canon("MCLENNAN")
      == _oa._canon("Mclennan") == "mclennan",
      "county names fold to letters, so TCEQ's spelling and ours agree")
check(_oa._canon("DeWitt") == _oa._canon("DE WITT") == "dewitt",
      "...including the ones that differ by an internal space")
_mc = _oa.parse("""<div>Search Results</div><table>
<tr><td>MCLENNAN COUNTY AUTHORIZED AGENT</td><td>entire County</td></tr>
<tr><td>CITY OF WACO AUTHORIZED AGENT</td><td>City limits</td></tr></table>""")
check(_oa.classify("McLennan", _mc)["county_is_agent"],
      "and MCLENNAN COUNTY is recognised as McLennan's own agent row")
check(not _oa.classify("McLennan", _oa.parse(
          """<div>Search Results</div><table>
          <tr><td>CITY OF MCLENNAN AUTHORIZED AGENT</td><td>City limits</td></tr>
          </table>"""))["county_is_agent"],
      "...while folding does NOT loosen the city-versus-county test that keeps "
      "a same-named city from inventing an order")

# ---- the roster, and the two errors a glob makes -----------------------------
print("\ncounty roster")
import counties as _cty                                              # noqa: E402
check(len(_cty.ROSTER) == 254 and "Donley" in _cty.ROSTER,
      "the roster is derived from the map's FIPS table, not a second copy")
import tempfile as _tf2
with _tf2.TemporaryDirectory() as _d:
    for _n in ("Travis", "Hays", "lead_history"):
        open(os.path.join(_d, _n + ".json"), "w").close()
    open(os.path.join(_d, "Travis.vet.json"), "w").close()
    _found, _strange, _missing = _cty.discover(_d, ".json")
    check(_found == ["Hays", "Travis"] and _strange == ["lead_history"],
          "a ledger file named like a county is refused — lead_history.json "
          "reached the product map's dropdown as a county before this")
    check("Travis.vet" not in _strange,
          "a derived file is skipped quietly, so the one real impostor is "
          "not buried under forty of them")
    check("Donley" in _missing,
          "and a county with NO file is named — the error a glob cannot make, "
          "and the reason Donley went missing since the statewide pull")

# ---------------------------------------------------- septic classification ---
# "The county holds no order" and "no order exists" are different claims, and
# septic_col returned the second for both. An authorized agent need not BE the
# county: river authorities and cities hold TCEQ-approved orders that bind the
# same ground. Angelina found it — ANRA is the agent for the whole county and
# its 2021 order adopts rules expressly more stringent than ch. 285 — and nine
# counties carried the wrong cell.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from research_queue import septic_col as _sc                         # noqa: E402

_aa = {
    "McLennan": {"county_is_agent": True,
                 "agents": [{"agent": "MCLENNAN COUNTY AUTHORIZED AGENT"}]},
    "Angelina": {"county_is_agent": False,
                 "agents": [{"agent": "ANGELINA AND NECHES RIVER AUTHORITY "
                                      "AUTHORIZED AGENT"}]},
    "Stephens": {"county_is_agent": False,
                 "agents": [{"agent": "BRAZOS RIVER AUTHORITY AUTHORIZED "
                                      "AGENT BILLING"}]},
    "Nowhere":  {"county_is_agent": False, "agents": []},
    "Broken":   {"error": "fetch failed"},
}
check(_sc("McLennan", _aa) == "own order",
      "a county that is its own agent still reads 'own order'")
check(_sc("Nowhere", _aa) == "30 TAC only",
      "and only a county with NO agent of any kind reads '30 TAC only' — "
      "that cell settles the septic question, so it has to be earned")
check(_sc("Angelina", _aa).endswith(" order")
      and _sc("Angelina", _aa) != "own order"
      and "Angelina And Neches River Authority" in _sc("Angelina", _aa),
      "a county whose agent is a river authority names that body rather than "
      "reporting no order at all")
check("Billing" not in _sc("Stephens", _aa)
      and "Brazos River Authority" in _sc("Stephens", _aa),
      "...and the register's 'AUTHORIZED AGENT BILLING' suffix is stripped, "
      "since the identity is the part that has to survive into a table cell")
check(_sc("Broken", _aa) == "?" and _sc("Absent", _aa) == "?",
      "an errored or missing register entry stays unknown — a gate fed a "
      "default is not a gate that ran")

# ------------------------------------------------ spec / screen staleness ---
# A county encoded as ready_to_score whose stored screen still says
# _spec_verified false is a county the product is showing as provisional while
# the rules file says otherwise. It is silent: the map just keeps the old
# caveat and the old lot counts.
#
# Navarro hit it. value_screen --all loads county_rules.yaml ONCE at process
# start; Navarro was encoded while a statewide run was in flight, so the run
# wrote a pre-Navarro screen over the verified one forty minutes later. The
# rules file and the product disagreed and nothing said so.
import yaml as _yaml                                                 # noqa: E402
from landspec import recompute_readiness as _rr                      # noqa: E402

ROOT2 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_spec = _yaml.safe_load(open(os.path.join(ROOT2, "county_rules.yaml"), encoding="utf-8"))
_stale, _noscreen = [], []
for _c in _spec["counties"]:
    _p = os.path.join(ROOT2, "cad_local", f"{_c['name']}.value_screen.json")
    if not os.path.exists(_p):
        _noscreen.append(_c["name"])
        continue
    try:
        with open(_p, encoding="utf-8") as _fh:
            _sv = json.load(_fh).get("_spec_verified")
    except (OSError, json.JSONDecodeError):
        continue
    if _rr(_c)[0] and not _sv:
        _stale.append(_c["name"])

check(not _stale,
      f"every encoded county's stored screen agrees the spec is verified "
      f"(stale: {_stale}) — a statewide run started before an encode will "
      f"overwrite that county's screen with the older spec")
if _noscreen:
    print(f"  note  {len(_noscreen)} encoded county(ies) have no screen file "
          f"yet: {_noscreen[:6]}")

print()
print("local checks mirror CI")
# Running "the suites" from memory means running the ones you remember. Three
# commits went in green on the ETL, portal and engine suites and red in CI,
# because each added a row to sitelines.LINES and none ran THIS suite — the one
# that owns the popup contract. platform/checks.sh is the list; this check is
# what stops the list drifting from the workflow it copies.
_WF = os.path.join(os.path.dirname(APP), "..", ".github", "workflows", "tests.yml")
_CHECKS = os.path.join(os.path.dirname(APP), "checks.sh")
if os.path.exists(_WF) and os.path.exists(_CHECKS):
    with open(_WF, encoding="utf-8") as _fh:
        _wf = _fh.read()
    with open(_CHECKS, encoding="utf-8") as _fh:
        _sh = _fh.read()
    # Every "run: python <script>.py" step in the workflow, by script path.
    _steps = sorted(set(re.findall(r"run:\s*python3?\s+(\S+\.py)\b", _wf)))
    _absent = [x for x in _steps if x not in _sh]
    check(_steps and not _absent,
          f"every suite the workflow runs is in platform/checks.sh, so running "
          f"the checks locally runs what CI runs ({len(_steps)} steps; missing: "
          f"{_absent})")
    check("test_tx_map.py" in _sh,
          "...this suite included — it is the one that was skipped")

print()
print("every builder is written down")
import glob
# A puller nobody can find is a puller nobody re-runs, and a layer that is
# never re-pulled goes quietly stale under a product that still cites it.
# Ten builders had accumulated with no line in either document. README.md owns
# the standalone map build; RUN.md owns the intake layers; a builder in
# neither is the drift this check exists to catch.
_DOCS = [os.path.join(os.path.dirname(APP), "RUN.md"),
         os.path.join(os.path.dirname(APP), "..", "README.md")]
_prose = ""
for _d in _DOCS:
    if os.path.exists(_d):
        with open(_d, encoding="utf-8") as _fh:
            _prose += _fh.read()
_builders = sorted(os.path.basename(x)
                   for x in glob.glob(os.path.join(os.path.dirname(APP), "bulk", "build_*.py")))
_undocumented = [b for b in _builders if b not in _prose]
check(_builders and not _undocumented,
      f"every platform/bulk/build_*.py has a line in RUN.md or README.md "
      f"({len(_builders)} builders; undocumented: {_undocumented})")

print()
if _fails:
    print(f"{len(_fails)} FAILED")
    sys.exit(1)
print("all map build tests passed")
