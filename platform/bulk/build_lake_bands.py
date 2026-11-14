#!/usr/bin/env python3
"""
build_lake_bands — the OSSF jurisdiction bands around reservoirs where a river
authority or water district, not the county, permits septic systems.

    python3 platform/bulk/build_lake_bands.py <dir with TWDB_SWP2012_Major_Reservoirs.shp>

Writes data/overlays/lake_bands.geojson (+ .meta.json). One feature per band:
the TWDB reservoir polygon buffered by the distance the authority's order or
the TCEQ authorized-agent register names. landoverlay reads the result with
the stdlib; THIS builder needs shapely + pyproj + pyshp because buffering is
real geometry work.

Why a buffer of the TWDB polygon and not the order's own contour: the orders
define their area from a pool contour (Richland-Chambers: 2,000 ft of the
320-ft-msl flood pool; Cedar Creek: 2,000 ft of the flood pool; Eagle
Mountain and Bridgeport: 2,000 ft of the conservation pool). TWDB's SWP2012
polygon is the normal-pool outline, so where the order runs from the flood
pool the band drawn here is narrower than the legal one by the horizontal
offset between the two contours — on those two lakes a parcel just outside
this band may still be inside the authority's. The direction of the error is
recorded in the meta file; nobody should read the band edge as a survey line.
"""
from __future__ import annotations
import json, os, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox  # noqa: E402

try:
    import shapefile  # pyshp
    from shapely.geometry import shape, mapping
    from shapely.ops import transform, unary_union
    from pyproj import CRS, Transformer
except ImportError as e:
    sys.exit(f"pip install pyshp shapely pyproj ({e})")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "overlays")
SHP = "TWDB_SWP2012_Major_Reservoirs"
FT = 0.3048

# One row per band. WELL_AC / PUBLIC_AC are the authority's minimum lot sizes
# for a septic lot inside the band, where its order has been read; None where
# the order is unread (the band is still worth flagging on a lead) or where
# the order was read and sets no lot minimum (not listed: it changes nothing).
BANDS = [
    dict(BAND="TRWD_RICHLAND_CHAMBERS", RES_NAME="RICHLAND-CHAMBERS RESERVOIR",
         LAKE="Richland-Chambers Reservoir", AGENT="Tarrant Regional Water District",
         DIST_FT=2000, POOL="flood pool (320 ft msl); drawn from the TWDB normal-pool outline, so narrow by the 315-320 ft contour offset",
         COUNTIES="Freestone, Navarro", WELL_AC=2.0, PUBLIC_AC=1.0, STATUS="order read",
         SOURCE="sources/districts/trwd-waste-control-orders-adopted-2010-12-21-tceq-2011-04-08/trwd-waste-control-order-richland-chambers-2011.pdf",
         RULE="Section 9(D): tracts platted after the effective date must contain 1.0 acre on a public water supply and 2.0 acres on private wells; every OSSF District-permitted regardless of tract size; surface irrigation prohibited"),
    dict(BAND="TRWD_CEDAR_CREEK", RES_NAME="CEDAR CREEK RESERVOIR TRINITY",
         LAKE="Cedar Creek Reservoir", AGENT="Tarrant Regional Water District",
         DIST_FT=2000, POOL="flood pool; drawn from the TWDB normal-pool outline, so narrow by the conservation-to-flood contour offset",
         COUNTIES="Henderson, Kaufman", WELL_AC=2.0, PUBLIC_AC=1.0, STATUS="order read",
         SOURCE="sources/districts/trwd-waste-control-orders-adopted-2010-12-21-tceq-2011-04-08/trwd-waste-control-order-cedar-creek-2011.pdf",
         RULE="Section 9(D): 1.0 acre on public water, 2.0 acres on private wells, for tracts platted after the effective date"),
    dict(BAND="TRWD_EAGLE_MOUNTAIN", RES_NAME="EAGLE MOUNTAIN LAKE",
         LAKE="Eagle Mountain Lake", AGENT="Tarrant Regional Water District",
         DIST_FT=2000, POOL="conservation pool (the order's own line)",
         COUNTIES="Tarrant, Wise", WELL_AC=2.0, PUBLIC_AC=1.0, STATUS="order read",
         SOURCE="sources/districts/trwd-waste-control-orders-adopted-2010-12-21-tceq-2011-04-08/trwd-waste-control-order-eagle-mountain-2011.pdf",
         RULE="Section 9(D): 1.0 acre on public water, 2.0 acres on private wells, for tracts platted after the effective date"),
    dict(BAND="TRWD_BRIDGEPORT", RES_NAME="LAKE BRIDGEPORT",
         LAKE="Lake Bridgeport", AGENT="Tarrant Regional Water District",
         DIST_FT=2000, POOL="conservation pool (the order's own line)",
         COUNTIES="Jack, Wise", WELL_AC=2.0, PUBLIC_AC=1.0, STATUS="order read",
         SOURCE="sources/districts/trwd-waste-control-orders-adopted-2010-12-21-tceq-2011-04-08/trwd-waste-control-order-bridgeport-2011.pdf",
         RULE="Section 9(D): 1.0 acre on public water, 2.0 acres on private wells, for tracts platted after the effective date"),
    dict(BAND="SRA_LAKE_FORK", RES_NAME="LAKE FORK RESERVOIR",
         LAKE="Lake Fork Reservoir", AGENT="Sabine River Authority",
         DIST_FT=2000, POOL="project boundary per the TCEQ register; drawn from the TWDB normal-pool outline",
         COUNTIES="Hopkins, Rains, Wood", WELL_AC=None, PUBLIC_AC=None, STATUS="order unread (sra.org captcha-walled)",
         SOURCE="TCEQ OARS authorized-agent register", RULE="unknown — SRA is the OSSF authorized agent; its lot terms have not been read"),
    dict(BAND="UNRMWA_LAKE_PALESTINE", RES_NAME="LAKE PALESTINE",
         LAKE="Lake Palestine", AGENT="Upper Neches River Municipal Water Authority",
         DIST_FT=525, POOL="355 ft msl take line per the TCEQ register; drawn from the TWDB normal-pool outline",
         COUNTIES="Anderson, Cherokee, Henderson, Smith", WELL_AC=None, PUBLIC_AC=None, STATUS="order unread",
         SOURCE="TCEQ OARS authorized-agent register", RULE="unknown — UNRMWA is the OSSF authorized agent in the water quality zone; its lot terms have not been read"),
    dict(BAND="ECWSD_LAKE_LEON", RES_NAME="LAKE LEON",
         LAKE="Lake Leon", AGENT="Eastland County Water Supply District",
         DIST_FT=1000, POOL="1375 ft msl per the TCEQ register; drawn from the TWDB normal-pool outline",
         COUNTIES="Eastland", WELL_AC=None, PUBLIC_AC=None, STATUS="order unread",
         SOURCE="TCEQ OARS authorized-agent register", RULE="unknown — ECWSD is the OSSF authorized agent within 1,000 ft; its lot terms have not been read"),
]


def build(src_dir: str, tol_m: float = 25.0) -> None:
    os.makedirs(OUT, exist_ok=True)
    base = os.path.join(src_dir, SHP)
    r = shapefile.Reader(base)
    fields = [f[0] for f in r.fields[1:]]
    with open(base + ".prj", encoding="utf-8") as fh:
        crs = CRS.from_wkt(fh.read())
    to_wgs = Transformer.from_crs(crs, CRS.from_epsg(4326), always_xy=True).transform
    by_name: dict[str, list] = {}
    for sr in r.shapeRecords():
        assert sr.record is not None and sr.shape is not None
        props = dict(zip(fields, sr.record))
        by_name.setdefault(str(props.get("RES_NAME", "")).strip(), []).append(shape(dict(sr.shape.__geo_interface__)))
    feats = []
    for b in BANDS:
        polys = by_name.get(b["RES_NAME"])
        if not polys:
            print(f"  {b['BAND']}: {b['RES_NAME']} not in the shapefile — skipped")
            continue
        pool = unary_union(polys)
        band = pool.buffer(b["DIST_FT"] * FT, quad_segs=12)   # metres: the TWDB CRS is LCC in metres
        wgs = transform(to_wgs, band)
        g = simplify_geometry(mapping(wgs), tol_m, nd=5)
        if g is None:
            print(f"  {b['BAND']}: nothing survived simplification — skipped")
            continue
        props = {k: v for k, v in b.items() if k != "RES_NAME"}
        props["POOL_ACRES"] = round(pool.area / 4046.8564, 0)
        props["BAND_ACRES"] = round((band.area - pool.area) / 4046.8564, 0)
        f = {"type": "Feature", "properties": props, "geometry": g}
        bb = bbox(g)
        if bb:
            f["bbox"] = [round(v, 5) for v in bb]
        feats.append(f)
        print(f"  {b['BAND']}: pool {props['POOL_ACRES']:,.0f} ac, band {props['BAND_ACRES']:,.0f} ac, "
              f"{b['DIST_FT']} ft, bbox {f.get('bbox')}")
    out = {"type": "FeatureCollection", "features": feats}
    dest = os.path.join(OUT, "lake_bands.geojson")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    meta = {
        "source": "Texas Water Development Board — Existing Reservoirs (SWP2012 major reservoirs), buffered per each authority's OSSF order / the TCEQ authorized-agent register",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/Existing_Reservoirs.zip",
        "vintage": "TWDB SWP2012 reservoir outlines (file dated 2014-10-29); band distances from the 2011 TRWD orders and the 2026-09-02 OARS register",
        "note": ("Each feature is a reservoir's TWDB normal-pool outline buffered by DIST_FT in the layer's own "
                 "Lambert Conformal Conic metres, then reprojected. Where the order runs from a FLOOD-pool "
                 "contour (Richland-Chambers 320 ft msl, Cedar Creek) the true band is wider than this one by "
                 "the horizontal distance between the normal and flood contours — the error is toward "
                 "UNDER-flagging lakeside parcels, never toward flagging one that is outside. WELL_AC / "
                 "PUBLIC_AC are the authority's septic lot minimums where its order was read; null where "
                 "unread (STATUS says which). A parcel is 'in the band' by its centroid."),
        "retrieved": date.today().isoformat(),
        "features": len(feats),
        "simplify_tolerance_m": tol_m,
        "crs_source": crs.to_string()[:80],
    }
    with open(os.path.join(OUT, "lake_bands.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  wrote {dest} ({os.path.getsize(dest)/1e6:.2f} MB), {len(feats)} bands")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(sys.argv[1])
