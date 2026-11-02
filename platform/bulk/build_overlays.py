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
    "minor_aquifers": ("minor_aquifers/Minor_Aquifers.shp", 200, {
        "source": "Texas Water Development Board — Minor Aquifers",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/minor_aquifers.zip",
        "vintage": "Minor_Aquifers_100417 (file dated 2017-10-04; server Last-Modified 2017-12-15)",
        "note": "AQU_NAME is the minor aquifer; AQUIFER 1 = outcrop, 2 = subcrop (downdip), the coding the shipped Minor_Aquifers.lyr legend labels. Feeds parcel.minor_aquifer and parcel.minor_aquifer_zone (gwcontext_bulk)."}),
    "gma": ("gma/TWDB_GMAs_05212021.shp", 200, {
        "source": "Texas Water Development Board — Groundwater Management Areas",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/gma.zip",
        "vintage": "TWDB_GMAs_05212021 (2021-05-21)",
        "note": "GMAnum 1–16. The GMA is the planning area whose districts adopt desired future conditions and receive modeled available groundwater; it is context for a parcel, never an allocation. Feeds parcel.gma (gwcontext_bulk)."}),
    "precip_normals": ("precip/TX_Precip_1981_2010_NRCS.shp", 500, {
        "source": "Texas Water Development Board — Precipitation (NRCS/PRISM 1981–2010 annual normals, one-inch bands)",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/Precipitation_Shapefile.zip",
        "vintage": "TX_Precip_1981_2010_NRCS (file dated 2014-10-29; server Last-Modified 2014-10-29)",
        "note": "PrecipInch is the band's mean annual precipitation in whole inches (8 to 61) for the 1981–2010 normal period. A 30-year normal for the band the point falls in, never a measurement at a parcel. Read at render time by rainfall.py."}),
    "rwpa": ("rwpa/TWDB_RWPAs_2014.shp", 300, {
        "source": "Texas Water Development Board — Regional Water Planning Areas",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/RWPA_Shapefile.zip",
        "vintage": "TWDB_RWPAs_2014 (projected; reprojected to lon/lat on conversion)",
        "note": "LETTER (A–P) and REG_NAME are the regional water planning area whose group plans the state water plan's supplies and needs. Read at render time by rainfall.py for the planning line."}),
    "huc8": ("huc8/USGS_HUC_8_Subbasin.shp", 300, {
        "source": "Texas Water Development Board — USGS Watershed Boundary Dataset, 8-digit hydrologic units (subbasins)",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/USGS_HUC_8_Shapefile.zip",
        "vintage": "USGS_HUC_8_Subbasin as TWDB serves it (read 2026-09-15)",
        "note": "HUC_8 is the subbasin code, SUBBASIN its name, BASIN and REGION the units above it. The drainage unit a point lies in — never a permit boundary. Read at render time by rainfall.py for the watershed line."}),
    "brackish_aquifers": ("brackish/Texas_brackish_aquifers_2024_nad83.shp", 300, {
        "source": "Texas Water Development Board — BRACS, Texas brackish aquifers (polygons)",
        "source_url": "https://www.twdb.texas.gov/groundwater/bracs/doc/Texas_brackish_aquifers_polygons.zip",
        "vintage": "Texas_brackish_aquifers_2024_nad83 (server Last-Modified 2024-08-20)",
        "note": "TWDB_AQ names the aquifer the BRACS program maps as holding brackish (1,000–10,000 mg/L TDS) groundwater somewhere in the polygon; the salinity at a point is the nearest measured TDS (gwdb_bulk), not this extent. Feeds parcel.brackish_aquifer (gwcontext_bulk)."}),
    # Full precision (tolerance 0; coordinates rounded to 5 decimals, ~1 m, identically on both sides of a shared
    # edge). This layer ATTRIBUTES a parcel to a district by point-in-polygon, and simplifying each district on its
    # own at 100 m opened slivers between neighbours: Kendall 1-0472-0026-0020 sat in a 16 m gap between Comal
    # Trinity and Cow Creek and was stamped "no district". Districts overlap (the EAA over others), so a shared-edge
    # (coverage) simplification does not apply either.
    "gcd": ("GCD_Shapefiles/TWDB_GCD_NOV2019.shp", 0, {
        "source": "Texas Water Development Board — Groundwater Conservation Districts",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/GCD_Shapefiles.zip",
        "vintage": "2019-11",
        "note": ("TWDB's published GCD layer. VINTAGE MATTERS: districts change by "
                 "annexation/creation elections; the Nov 2019 file predates any later "
                 "changes. It is used here to test ABSENCE claims (Williamson, Llano) "
                 "made independently by 2024-2026 sources, so staleness is corroborating "
                 "rather than load-bearing. Re-pull when TWDB publishes an update."),
    }),
    # Full precision, as the districts above. At 200 m, measured 2026-09-23 (precision_audit.py):
    # 22,621 parcels in 179 counties took a different major aquifer (all within 200 m of an edge)
    # and 5 aquifer polygons simplified to nothing. Aquifers legitimately stack, so a point can
    # carry two; the designations pass stamps every one.
    "aquifers": ("major_aquifers/NEW_major_aquifers_dd.shp", 0, {
        "source": "Texas Water Development Board — Major Aquifers",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/major_aquifers.zip",
        "vintage": "TWDB published major-aquifer delineation (undated file; stable geology)",
        "note": ("AQ_NAME values: TRINITY, EDWARDS, EDWARDS-TRINITY, CARRIZO, etc. "
                 "Feeds parcel.over_trinity_or_edwards. Aquifer OUTCROP/subcrop "
                 "boundaries move only when TWDB remaps them — treat as slow-moving, "
                 "not static."),
    }),
    # Full precision: at 100 m, 829 parcels in 38 counties changed PGMA (measured 2026-09-23).
    "pgma": ("pgmas_DD_NAD83/pgma09_dd83.shp", 0, {
        "source": "TCEQ Priority Groundwater Management Areas (via TWDB GIS data page)",
        "source_url": "https://www.twdb.texas.gov/mapping/gisdata/doc/pgmas_DD_NAD83.zip",
        "vintage": "2009",
        "note": ("PGMA boundaries are statutory designations and have not changed since "
                 "the 2008 Central Texas designation; the 2009 file is current as of the "
                 "TCEQ PGMA program page. Drives Hays' Table 10-1 Note 8 six-acre "
                 "well-served override."),
    }),
}


def _to_lonlat(shp_path: str):
    """A transformer to WGS84 lon/lat when the shapefile's .prj is a PROJECTED
    system, else None. TWDB ships its GMA and minor-aquifer layers in its "GAM"
    Albers projection (feet); the overlays are lon/lat, and a projected layer
    written unconverted hits nothing — Comanche came back with no GMA."""
    prj = os.path.splitext(shp_path)[0] + ".prj"
    if not os.path.exists(prj):
        return None
    with open(prj, encoding="utf-8", errors="replace") as fh:
        wkt = fh.read().strip()
    if not wkt.upper().startswith("PROJCS"):
        return None
    from pyproj import CRS, Transformer
    return Transformer.from_crs(CRS.from_wkt(wkt), "EPSG:4326", always_xy=True)


def _reproject(geom: dict, tr) -> dict:
    def conv(coords):
        if coords and isinstance(coords[0], (int, float)):
            x, y = tr.transform(coords[0], coords[1])
            return [x, y]
        return [conv(c) for c in coords]
    return {"type": geom["type"], "coordinates": conv(geom["coordinates"])}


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
        to_dd = _to_lonlat(path)
        for sr in r.shapeRecords():
            geom = sr.shape.__geo_interface__
            if to_dd is not None:
                geom = _reproject(geom, to_dd)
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
