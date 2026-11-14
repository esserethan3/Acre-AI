#!/usr/bin/env python3
"""
build_ccn — the PUC water and sewer Certificates of Convenience and Necessity
as two overlay layers: data/overlays/ccn_water.geojson, ccn_sewer.geojson.

    python3 platform/bulk/build_ccn.py <dir where PUCT_CCN_WATER_TXSP.zip and
                                        PUCT_CCN_SEWER_TXSP.zip were unzipped>

A CCN is the PUC's grant of an exclusive right (and duty) to serve retail
water or sewer in an area. A parcel inside a water CCN can be platted on
public water (the half-acre state floor instead of the acre); inside a sewer
CCN the lot floor is whatever the county says for sewered lots, and the OSSF
rules stop governing. That is why both layers matter to yield and why the
engine keys the public_water_ccn rules on the water one.

Source: PUCT's digital mapping data, "PUCT CCN Water/Sewer Data TXSP" — five
State Plane (feet) zones per utility type, polygons for Bounded Service Areas.
The facilities-only CCNs ("Facilities +200 Feet") are LINE files in the same
zip and are not converted here: a line is a pipe, not a service area, and a
parcel 200 feet from it is a question for the utility. Recorded in the meta
sidecar so nobody reads their absence as "no CCN".

Needs pyshp + pyproj (the zones are reprojected); landoverlay reads the
output with the stdlib.
"""
from __future__ import annotations
import json, os, sys, collections
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox  # noqa: E402

try:
    import shapefile  # pyshp
    from pyproj import CRS, Transformer
except ImportError as e:
    sys.exit(f"pip install pyshp pyproj ({e})")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "overlays")
ZONES = ("TXNorth", "TXNorthCentral", "TXCentral", "TXSouthCentral", "TXSouth")
KEEP = ("CCN_NO", "UTILITY", "COUNTY", "DBA_NAME", "STATUS", "CCN_TYPE")


def _reproject(geom: dict, tr) -> dict:
    def ring(r):
        xs, ys = tr.transform([p[0] for p in r], [p[1] for p in r])
        return [[x, y] for x, y in zip(xs, ys)]
    t = geom["type"]
    if t == "Polygon":
        return {"type": t, "coordinates": [ring(r) for r in geom["coordinates"]]}
    if t == "MultiPolygon":
        return {"type": t, "coordinates": [[ring(r) for r in poly] for poly in geom["coordinates"]]}
    return geom


# Tolerance 0 (coordinates to 5 decimals, ~1 m): the PUC's own vertices. At 30 m, measured against
# the source on 2026-09-23 (precision_audit.py, every indexed centroid), 7,560 parcels in 192 counties
# took a different water CCN and 3,714 in 147 a different sewer CCN — all within 30 m of an edge —
# and 12 water and 10 sewer service areas simplified to nothing and vanished from the layer.
def build(src: str, tol_m: float = 0.0) -> None:
    os.makedirs(OUT, exist_ok=True)
    for kind in ("WATER", "SEWER"):
        feats, types, dropped = [], collections.Counter(), 0
        for z in ZONES:
            base = os.path.join(src, f"PUCT_CCN_{kind}_{z}_for_CAD", f"PUCT_CCN_{kind}_{z}")
            if not os.path.exists(base + ".shp"):
                print(f"  {kind} {z}: missing — skipped")
                continue
            with open(base + ".prj", encoding="utf-8") as fh:
                crs = CRS.from_wkt(fh.read())
            tr = Transformer.from_crs(crs, CRS.from_epsg(4326), always_xy=True)
            r = shapefile.Reader(base)
            fields = [f[0] for f in r.fields[1:]]
            for sr in r.iterShapeRecords():
                assert sr.record is not None and sr.shape is not None
                props = {k: (v.strip() if isinstance(v, str) else v)
                         for k, v in zip(fields, sr.record) if k in KEEP}
                props["ZONE"] = z
                types[props.get("CCN_TYPE")] += 1
                g = simplify_geometry(_reproject(dict(sr.shape.__geo_interface__), tr), tol_m, nd=5)
                if g is None:
                    dropped += 1
                    continue
                f = {"type": "Feature", "properties": props, "geometry": g}
                bb = bbox(g)
                if bb:
                    f["bbox"] = [round(v, 5) for v in bb]
                feats.append(f)
        name = f"ccn_{kind.lower()}"
        dest = os.path.join(OUT, name + ".geojson")
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
        meta = {
            "source": f"Public Utility Commission of Texas — CCN {kind.title()} digital mapping data (TXSP, five State Plane zones)",
            "source_url": f"https://ftp.puc.texas.gov/public/puct-info/industry/water/utilities/PUCT_CCN_{kind}_TXSP.zip",
            "vintage": "PUCT files dated 2026-07-14 inside the zip; the PUC refreshes the export as CCNs are granted, amended and decertified",
            "note": ("Bounded Service Area polygons only. The 'Facilities +200 Feet' and 'Facilities Only' CCNs "
                     "ship as LINE files (PUCT_CCNFAC_*) and are not in this layer — a parcel near such a "
                     "utility's mains may still be entitled to service; absence here is not 'no CCN'. "
                     "STATUS is the PUC's ('Commission Approved' etc.); CCN_NO joins to the PUC docket. "
                     f"CCN_TYPE counts as converted: {dict(types)}."),
            "retrieved": date.today().isoformat(),
            "features": len(feats),
            "dropped_empty_after_simplify": dropped,
            "simplify_tolerance_m": tol_m,
        }
        with open(os.path.join(OUT, name + ".meta.json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=1)
        print(f"  {name}: {len(feats):,} polygons ({dropped} dropped) -> {dest} ({os.path.getsize(dest)/1e6:.1f} MB); types {dict(types)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(sys.argv[1])
