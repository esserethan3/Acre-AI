#!/usr/bin/env python3
"""
stratmap_convert — StratMap parcel ZIP -> cad_local/<County>.json, pure Python.

    python3 platform/etl/stratmap_convert.py <county> <stratmap zip>

Same output shape as txgio_pull.py (dotted engine fields + _owner/_situs/_legal),
different engine room: txgio_pull needs fiona, and fiona needs GDAL, and GDAL
has no wheels on the operator's Python 3.14 box — the wall documented in
platform/docs/texas-map.md. This reads the shapefile inside the ZIP with pyshp
(pure Python) and never touches GDAL. The FGDB copy in the same ZIP is ignored.

Two deliberate differences from the fiona path:
  * centroid is the shape's bbox midpoint, not a true centroid — off by yards
    on an irregular tract, which is inside the error of every box-estimating
    connector that consumes it; noted in the record confidence, not hidden.
  * parcel.land_value rides along (LAND_VALUE), because the NO_ATTRIBUTE_DATA
    gate and the financial sub-score read it and the fiona path predates both.
"""

from __future__ import annotations
import io, json, os, sys, zipfile
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landingest import _looks_entity          # noqa: E402
from txgio_pull import tenure_years           # noqa: E402


def convert(county: str, zip_path: str) -> str:
    import shapefile
    z = zipfile.ZipFile(zip_path)
    shp = next(n for n in z.namelist() if n.endswith(".shp"))
    stem = shp[:-4]
    r = shapefile.Reader(shp=io.BytesIO(z.read(shp)),
                         dbf=io.BytesIO(z.read(stem + ".dbf")),
                         shx=io.BytesIO(z.read(stem + ".shx")))
    names = [f[0] for f in r.fields[1:]]
    ix = {n: i for i, n in enumerate(names)}

    def g(rec, field):
        i = ix.get(field)
        v = rec[i] if i is not None else None
        return v.strip() if isinstance(v, str) else v

    out, n, bad_geom = {}, 0, 0
    for i, rec in enumerate(r.iterRecords()):
        apn = (str(g(rec, "GEO_ID") or "").strip()
               or str(g(rec, "Prop_ID") or "").strip())
        if not apn:
            continue
        row = {"_owner": g(rec, "OWNER_NAME"), "_situs": g(rec, "SITUS_ADDR"),
               "_legal": g(rec, "LEGAL_DESC")}
        acres = g(rec, "GIS_AREA") or g(rec, "LEGAL_AREA")
        if isinstance(acres, (int, float)) and acres > 0:
            row["parcel.gross_acres"] = round(float(acres), 3)
        lv = g(rec, "LAND_VALUE")
        if isinstance(lv, (int, float)) and lv > 0:
            row["parcel.land_value"] = float(lv)
        owner = g(rec, "OWNER_NAME")
        if owner:
            row["ownership.owner_is_entity"] = _looks_entity(str(owner))
        st = str(g(rec, "MAIL_STAT") or "").strip().upper()
        if len(st) == 2:
            row["ownership.owner_out_of_state"] = st != "TX"
            if st != "TX":
                row["ownership.owner_occupied"] = False
        ty = tenure_years(g(rec, "DATE_ACQ"))
        if ty is not None:
            row["ownership.tenure_years"] = ty
        # Four of the fourteen county files carry records whose polygon is
        # written with no points at all; pyshp raises mid-iteration and one
        # bad shape used to cost the whole county. The RECORD is still good —
        # keep the attributes, skip only the centroid.
        try:
            shp_i = r.shape(i)
            bb = shp_i.bbox if shp_i.shapeTypeName != "NULL" else None
        except Exception:
            bb, bad_geom = None, bad_geom + 1
        if bb:
            row["location.lon"] = round((bb[0] + bb[2]) / 2, 6)
            row["location.lat"] = round((bb[1] + bb[3]) / 2, 6)
        out[apn] = row
        n += 1

    dest = os.path.join(ROOT, "cad_local", f"{county}.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    geom_note = f", {bad_geom} empty-geometry record(s) kept without centroid" if bad_geom else ""
    if n != len(out):
        # condo regimes and stacked accounts share a GEO_ID; last write wins.
        # Travis carries ~450k of these. Say so instead of reporting row count
        # as parcel count.
        geom_note += f", {n - len(out):,} duplicate-APN rows collapsed"
    n = len(out)
    print(f"{county}: {n:,} parcels -> {dest} "
          f"({os.path.getsize(dest)/1e6:.0f} MB, converted {date.today().isoformat()}{geom_note})")
    return dest


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2])
