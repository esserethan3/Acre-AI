#!/usr/bin/env python3
"""
build_county_bounds — the county line ACRE is allowed to *test against*.

    python3 platform/bulk/build_county_bounds.py
    python3 platform/bulk/build_county_bounds.py --source /path/tx_counties_full.geojson

WHY THIS EXISTS SEPARATELY FROM platform/app/tx/counties.geojson

That file is the browser's layer. It is built by build_tx_map from TIGERweb's
*generalized* county service (layer 13) and then simplified again at 200 m, and
a test holds it under 2 MB because every visitor downloads it. Two stacked
generalizations is the right trade for drawing a line on a map and the wrong
one for asking "is this parcel inside this county": Atascosa is 10 vertices
there against 1,449 in the authoritative geometry, so its border cuts straight
across bends kilometres deep. Measured against the authoritative line, the
display layer sits a median 191 m and a maximum 204 m away -- faithful to its
own tolerance, and useless as an authority for a question whose whole answer is
"how far outside".

So: TIGERweb layer 1 (the full-resolution county geometry, public domain),
simplified ONCE at a tolerance small enough that the simplification cannot be
mistaken for a finding, written to data/boundaries/tx_counties.geojson. The
displacement the simplification actually costs is MEASURED against the
unsimplified fetch and written into the .meta.json as `max_displacement_m`.
Everything that tests containment reads that number and refuses to call
anything inside it a defect -- county_shapes.BAND_M.

This is a server-side reference layer. It is never served to a browser.
"""

from __future__ import annotations
import argparse, json, os, ssl, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tx_geom import simplify_geometry, count_points      # noqa: E402

# Layer 1, not layer 13: 1 is the county geometry as the Census holds it,
# 13 is the cartographic generalization meant for small-scale display.
TIGER1 = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
          "State_County/MapServer/1/query")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
DEST = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")

# 20 m of Douglas-Peucker. Chosen against what it has to survive, not for
# roundness: the parcel coordinate it will be tested against is a bbox
# midpoint (see etl/stratmap_convert.py), which on an irregular tract is
# already tens of metres from the true centroid, and the defect being hunted
# is kilometres wide. 20 m keeps the whole state at ~2 MB; 5 m costs 4.9 MB
# and buys precision the parcel side cannot use.
TOL_M = 20.0
ND = 5                  # 1.1 m of rounding; nd=4 would be 11 m and eat the tolerance


def _ctx():
    ca = os.environ.get("SSL_CERT_FILE") or "/root/.ccr/ca-bundle.crt"
    try:
        return ssl.create_default_context(cafile=ca) if os.path.exists(ca) else \
            ssl.create_default_context()
    except Exception:
        return ssl.create_default_context()


def fetch() -> dict:
    url = (f"{TIGER1}?where=STATE%3D%2748%27&outFields=NAME,GEOID"
           f"&returnGeometry=true&outSR=4326&f=geojson")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return json.loads(urllib.request.urlopen(req, context=_ctx(), timeout=300).read())


def _rings(geom: dict) -> list:
    """Every ring of a Polygon or MultiPolygon, flat."""
    if not geom:
        return []
    c = geom.get("coordinates") or []
    polys = [c] if geom.get("type") == "Polygon" else c
    return [r for poly in polys for r in poly]


def _seg_dist_deg(px, py, ax, ay, bx, by, kx) -> float:
    """Point-to-segment in degrees with longitude scaled to the local metre.

    kx is cos(latitude): without it a degree of longitude is counted as a
    degree of latitude and every east-west displacement is overstated by 15%
    at the Red River and 23% at Brownsville.
    """
    ax, bx, px = ax * kx, bx * kx, px * kx
    dx, dy = bx - ax, by - ay
    den = dx * dx + dy * dy
    if den == 0.0:
        return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
    t = ((px - ax) * dx + (py - ay) * dy) / den
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return ((px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2) ** 0.5


def displacement_m(full: dict, simp: dict) -> float:
    """The furthest any vertex of the authoritative ring ended up from the
    simplified line. This is the one-directional Hausdorff distance that
    matters here: it bounds how far *inside* the real county the simplified
    boundary can have moved, which is exactly the false-positive risk."""
    import math
    segs, lat0 = [], None
    for ring in _rings(simp):
        for i in range(len(ring) - 1):
            segs.append((ring[i][0], ring[i][1], ring[i + 1][0], ring[i + 1][1]))
        if lat0 is None and ring:
            lat0 = ring[0][1]
    if not segs:
        return float("inf")
    kx = math.cos(math.radians(lat0 or 31.0))
    worst = 0.0
    for ring in _rings(full):
        for px, py in ((p[0], p[1]) for p in ring):
            best = min(_seg_dist_deg(px, py, s[0], s[1], s[2], s[3], kx) for s in segs)
            if best > worst:
                worst = best
    return worst * 111_320.0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", help="a previously fetched TIGERweb layer-1 GeoJSON "
                                     "(skips the network)")
    ap.add_argument("--tolerance", type=float, default=TOL_M, help="metres (default 20)")
    ap.add_argument("--dest", default=DEST)
    ap.add_argument("--measure-every", type=int, default=1,
                    help="measure displacement on every Nth county (default: all)")
    args = ap.parse_args()

    if args.source:
        with open(args.source, encoding="utf-8") as fh:
            d = json.load(fh)
    else:
        print("fetching full-resolution county geometry from Census TIGERweb layer 1 ...")
        d = fetch()

    src = d.get("features") or []
    if len(src) < 254:
        sys.exit(f"expected 254 Texas counties, got {len(src)} — refusing to write a "
                 f"boundary authority with holes in it")

    feats, worst, worst_at, measured = [], 0.0, "", 0
    for i, f in enumerate(sorted(src, key=lambda f: str((f.get("properties") or {}).get("NAME")))):
        p = f.get("properties") or {}
        geom = f.get("geometry")
        # min_area_m2 = 0: a boundary authority keeps its slivers. build_tx_map
        # drops small rings because they are invisible at map scale; here a
        # dropped island is a parcel wrongly reported as in no county at all.
        g = simplify_geometry(geom, args.tolerance, nd=ND, min_area_m2=0.0)
        if g is None:
            sys.exit(f"{p.get('NAME')}: nothing survived simplification at "
                     f"{args.tolerance} m — refusing to write a county with no shape")
        name = str(p.get("NAME", "")).replace(" County", "").strip()
        feats.append({"type": "Feature", "properties": {
            "name": name, "fips": str(p.get("GEOID") or "")}, "geometry": g})
        if i % args.measure_every == 0:
            dm = displacement_m(geom, g)
            measured += 1
            if dm > worst:
                worst, worst_at = dm, name

    os.makedirs(os.path.dirname(args.dest), exist_ok=True)
    with open(args.dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats},
                  fh, separators=(",", ":"))
    size = os.path.getsize(args.dest)
    verts = sum(count_points(f["geometry"]) for f in feats)

    meta = {
        "source": "US Census TIGERweb, State_County MapServer layer 1 "
                  "(full-resolution county geometry)",
        "url": TIGER1,
        "license": "public domain (US Census Bureau)",
        "crs": "EPSG:4326, lon/lat",
        "simplification": f"Douglas-Peucker {args.tolerance:g} m, "
                          f"coordinates rounded to {ND} decimals, no ring dropped",
        "max_displacement_m": round(worst, 1),
        "max_displacement_county": worst_at,
        "counties_measured": measured,
        "counties": len(feats),
        "vertices": verts,
        "bytes": size,
        "note": "containment authority, not a display layer — platform/app/tx/"
                "counties.geojson is the one the browser downloads and is "
                "generalized twice over. Nothing inside max_displacement_m of "
                "this line is evidence of anything; see county_shapes.BAND_M.",
    }
    with open(args.dest.rsplit(".", 1)[0] + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"{args.dest}  {len(feats)} counties  {verts:,} vertices  {size/1e6:.2f} MB")
    print(f"worst vertex displacement: {worst:.1f} m ({worst_at}), "
          f"measured on {measured} counties")


if __name__ == "__main__":
    main()
