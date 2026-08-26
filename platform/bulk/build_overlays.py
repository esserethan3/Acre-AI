#!/usr/bin/env python3
"""
build_overlays — convert agency boundary shapefiles to data/overlays/*.geojson.

    python3 platform/bulk/build_overlays.py <src_dir>

Reads each configured shapefile from <src_dir>, simplifies with tx_geom (the
same stdlib Douglas-Peucker the map build uses), computes per-feature bboxes
(landoverlay uses them to skip point-in-polygon work), and writes a .meta.json
sidecar carrying source, vintage, and retrieval date — the provenance rule from
county_rules.yaml applies to geometry too.

pyshp (pure Python) reads the shapefiles, so this runs where GDAL cannot.
"""

from __future__ import annotations
import json, os, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox  # noqa: E402

try:
    import shapefile  # pyshp
except ImportError:
    sys.exit("pip install pyshp")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "Acre-AI", "data", "overlays")
if not os.path.isdir(os.path.dirname(OUT)):
    OUT = os.path.join(os.getcwd(), "data", "overlays")

# name -> (shapefile relpath under src_dir, tolerance_m, metadata)
LAYERS = {
    "gcd": ("GCD_Shapefiles/TWDB_GCD_NOV2019.shp", 100, {
        "source": "Texas Water Development Board — Groundwater Conservation Districts",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/GCD_Shapefiles.zip",
        "vintage": "2019-11",
        "note": ("TWDB's published GCD layer. VINTAGE MATTERS: districts change by "
                 "annexation/creation elections; the Nov 2019 file predates any later "
                 "changes. It is used here to test ABSENCE claims (Williamson, Llano) "
                 "made independently by 2024-2026 sources, so staleness is corroborating "
                 "rather than load-bearing. Re-pull when TWDB publishes an update."),
    }),
    "aquifers": ("major_aquifers/NEW_major_aquifers_dd.shp", 200, {
        "source": "Texas Water Development Board — Major Aquifers",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/major_aquifers.zip",
        "vintage": "TWDB published major-aquifer delineation (undated file; stable geology)",
        "note": ("AQ_NAME values: TRINITY, EDWARDS, EDWARDS-TRINITY, CARRIZO, etc. "
                 "Feeds parcel.over_trinity_or_edwards. Aquifer OUTCROP/subcrop "
                 "boundaries move only when TWDB remaps them — treat as slow-moving, "
                 "not static."),
    }),
    "pgma": ("pgmas_DD_NAD83/pgma09_dd83.shp", 100, {
        "source": "TCEQ Priority Groundwater Management Areas (via TWDB GIS data page)",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/pgmas_DD_NAD83.zip",
        "vintage": "2009",
        "note": ("PGMA boundaries are statutory designations and have not changed since "
                 "the 2008 Central Texas designation; the 2009 file is current as of the "
                 "TCEQ PGMA program page. Drives Hays' Table 10-1 Note 8 six-acre "
                 "well-served override."),
    }),
}


def convert(src_dir: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    for name, (rel, tol, meta) in LAYERS.items():
        path = os.path.join(src_dir, rel)
        if not os.path.exists(path):
            print(f"  {name}: {rel} not found under {src_dir} — skipped")
            continue
        r = shapefile.Reader(path)
        fields = [f[0] for f in r.fields[1:]]
        feats = []
        for sr in r.shapeRecords():
            geom = sr.shape.__geo_interface__
            g = simplify_geometry(geom, tol, nd=5)
            if g is None:
                continue
            # DBF date fields come back as datetime.date; stringify anything
            # json cannot carry rather than crash on the first D-typed column.
            # DBF strings can carry trailing CR/whitespace (TWDB's GCD layer
            # ships "...DISTRICT\r") — strip, or every downstream comparison
            # and display carries the ghost.
            props = {k: (v.strip() if isinstance(v, str)
                         else v if isinstance(v, (int, float, bool, type(None)))
                         else str(v))
                     for k, v in zip(fields, sr.record)}
            f = {"type": "Feature", "properties": props, "geometry": g}
            bb = bbox(g)
            if bb:
                f["bbox"] = [round(v, 5) for v in bb]
            feats.append(f)
        out = {"type": "FeatureCollection", "features": feats}
        dest = os.path.join(OUT, f"{name}.geojson")
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(out, fh, separators=(",", ":"))
        meta = dict(meta, retrieved=date.today().isoformat(),
                    features=len(feats), simplify_tolerance_m=tol)
        with open(os.path.join(OUT, f"{name}.meta.json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=1)
        print(f"  {name}: {len(feats)} features -> {dest} "
              f"({os.path.getsize(dest)/1e6:.1f} MB)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    convert(sys.argv[1])
