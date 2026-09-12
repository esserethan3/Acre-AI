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

THE COUNTY NAME IS AN ARGUMENT, AND THAT IS WHERE MISFILING BEGINS.

`county` comes from the caller — whoever downloaded the ZIP typed it. The
shapefile's own FIPS and COUNTY columns cannot check it: they are file-level
constants, identical on all 17,581 rows of Comanche's file and on all 709,541
of Bexar's, so they say which file this is and nothing about which county any
individual row belongs to. Measured on Comanche's real StratMap download: 458
of its rows carry geometry that lies in Erath or Eastland, every one of them
stamped FIPS=48093 COUNTY=COMANCHE, and 398 of those have no GEO_ID, no owner,
no legal description and no situs at all.

So the only evidence available per record is where its geometry is, and this
function now reads it. It does not reassign anything — a coordinate is evidence
about a coordinate, and a parcel's county is a legal fact the geometry alone
cannot settle. What it does is refuse to stay silent:

  parcel.county_offset_m  metres the centroid lies outside `county`, after
                     the boundary layer's own simplification and the parcel's
                     bounding-box slack are subtracted (county_shapes). Dotted,
                     so it reaches the statewide index and the launch gate can
                     check that a misfiled parcel is MARKED as one — a proxy
                     built from land value and key shape flagged 231 real
                     parcels when it was tried.
  parcel.county_geom the county that does contain the centroid, "" for none
  _quarantine        "county_shell" when the record ALSO carries no identity
                     of any kind — no owner, no legal description, no situs,
                     no land value, and a bare Prop_ID rather than a GEO_ID.
                     A geometry with no identity, filed under a county that
                     does not contain it, is not a parcel anyone can screen;
                     build_index keeps it out of the statewide index and says
                     how many it kept out. The record itself is never dropped,
                     never edited, and never given data it did not have.
"""

from __future__ import annotations
import io, json, math, os, re, sys, zipfile
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landingest import (_looks_entity, stratmap_acres,   # noqa: E402
                        normalise_lonlat)
from txgio_pull import tenure_years           # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
from tx_geom import ring_area_m2              # noqa: E402
import county_shapes                          # noqa: E402

SQM_PER_ACRE = 4046.8564224


def legal_acres(v) -> float | None:
    """LEGAL_AREA is a CHARACTER field — '68.691 a', not 68.691.

    Only a fallback for rows with no GIS_AREA; taking it as a number without
    parsing silently yields a string, which every downstream isinstance check
    then rejects, sending the row to a geometry fallback that is itself wrong
    on a Mercator file.
    """
    if isinstance(v, (int, float)):
        return float(v)
    m = re.match(r"\s*([0-9]*\.?[0-9]+)", str(v or ""))
    return float(m.group(1)) if m else None


def _no_identity(row: dict, apn: str) -> bool:
    """True when nothing in this record identifies a property.

    Four attribute fields and the key. `_situs` needs the alphanumeric test
    rather than a truthiness test: 371 of Comanche's shells carry a situs three
    characters long made entirely of the punctuation left over when street
    number, name and city are all absent, and read as truthy that placeholder
    dressed every shell in the county as an addressed parcel.

    The key matters as much as the fields. A GEO_ID is a district-issued
    account number; a bare short integer is stratmap_convert's own fallback to
    Prop_ID having fired, which happens when the row reached the shapefile with
    no appraisal-roll account attached to it.
    """
    if any(any(c.isalnum() for c in str(row.get(k) or ""))
           for k in ("_owner", "_legal", "_situs")):
        return False
    if isinstance(row.get("parcel.land_value"), (int, float)) and row["parcel.land_value"] > 0:
        return False
    s = str(apn)
    return s.startswith("_row:") or (s.isdigit() and len(s) <= 8)


def convert(county: str, zip_path: str, dest: str | None = None, keep_unkeyed: bool = False) -> str:
    """The county's parcels in the dotted cad_local shape, written to `dest`
    (default cad_local/<County>.json — a roll diff passes a scratch path so an
    older vintage never lands on the enriched file).

    Field names are matched without regard to case: Hood's 2019 file says
    PROP_ID where Denton's says Prop_ID, and a lookup that missed the first
    converted 47,758 records to nothing. A row with neither GEO_ID nor Prop_ID
    is dropped from a county file — nothing downstream can address it — but
    kept as `_row:N` when `keep_unkeyed` is set, for the roll diff: Denton's
    2022 vintage carries no id on any of its 327,632 rows and still matches
    today's roll parcel by parcel on centroid and acreage."""
    import shapefile
    z = zipfile.ZipFile(zip_path)
    shp = next((n for n in z.namelist() if n.endswith(".shp")), None)
    if shp is None:
        z.close()
        raise ValueError(f"{county}: no shapefile inside {os.path.basename(zip_path)}")
    stem = shp[:-4]
    r = shapefile.Reader(shp=io.BytesIO(z.read(shp)),
                         dbf=io.BytesIO(z.read(stem + ".dbf")),
                         shx=io.BytesIO(z.read(stem + ".shx")))
    try:
        names = [f[0] for f in r.fields[1:]]
        ix = {n.upper(): i for i, n in enumerate(names)}

        # Read the projection rather than inferring it per record: the coordinate
        # range test that normalise_lonlat uses is right for coordinates, but the
        # ACREAGE field has to be chosen once for the whole file, before any
        # geometry is read.
        try:
            prj = next((n for n in z.namelist() if n.endswith(".prj")), None)
            mercator_src = bool(prj) and "Mercator" in z.read(prj).decode("utf-8", "replace")
        except Exception:
            mercator_src = False
        if mercator_src:
            print(f"  {county}: source is Web Mercator — using LEGAL_AREA, "
                  f"since GIS_AREA is planar and overstates ground acreage")

        def g(rec, field):
            i = ix.get(field.upper())
            v = rec[i] if i is not None else None
            return v.strip() if isinstance(v, str) else v

        out, n, bad_geom, unkeyed = {}, 0, 0, 0
        misfiled, shells = 0, 0
        for i, rec in enumerate(r.iterRecords()):
            apn = (str(g(rec, "GEO_ID") or "").strip()
                   or str(g(rec, "Prop_ID") or "").strip())
            if not apn:
                unkeyed += 1
                if not keep_unkeyed:
                    continue
                apn = f"_row:{i}"
            row = {"_owner": g(rec, "OWNER_NAME"), "_situs": g(rec, "SITUS_ADDR"),
                   "_legal": g(rec, "LEGAL_DESC")}
            # GIS_AREA IS PLANAR, AND IN 51 COUNTIES THE PLANE IS WEB MERCATOR.
            # Mercator's area scale factor is exactly 1/cos²(latitude), so a field
            # measured in it overstates ground acreage by 30% at the Rio Grande and
            # 53% in the Panhandle. Measured on Karnes: GIS_AREA equals the
            # Mercator planar shoelace to within 0.02%, and exceeds LEGAL_AREA by
            # 1.3047 where 1/cos²(28.671°) is 1.2990.
            #
            # The fix is to REMOVE the scale factor, not to substitute a different
            # quantity. Measured against 4,622 Karnes parcels whose true ground area
            # was computed from their own reprojected boundaries:
            #
            #     GIS_AREA as published        median 1.3047x truth, 0.9% within 10%
            #     GIS_AREA * cos^2(latitude)   median 1.0001x truth, 92.2% within 2%
            #     LEGAL_AREA parsed            median 0.9958x truth, 92.2% within 2%
            #
            # LEGAL_AREA is nearly as good and is a different measurement — the
            # district's stated acreage rather than the geometry's — so correcting
            # GIS_AREA keeps one source of truth instead of mixing two.
            acres = g(rec, "GIS_AREA") or legal_acres(g(rec, "LEGAL_AREA"))
            from_geometry = False
            if not (isinstance(acres, (int, float)) and acres > 0.001):
                from_geometry = True
                # Williamson publishes GIS_AREA as ~1e-11 on every row (unit-
                # conversion wreckage upstream). The geometry is the authority the
                # field was derived from -- shoelace the rings (holes subtracted)
                # instead of declaring 282k parcels sizeless.
                acres = None
                try:
                    geo = r.shape(i).__geo_interface__
                    polys = ([geo["coordinates"]] if geo["type"] == "Polygon"
                             else geo["coordinates"])
                    m2 = 0.0
                    for rings in polys:
                        for j, ring in enumerate(rings):
                            m2 += ring_area_m2([list(pt) for pt in ring],
                                               ring[0][1]) * (1 if j == 0 else -1)
                    if m2 > 40:                    # under ~40 m2 is noise, not a parcel
                        acres = m2 / SQM_PER_ACRE
                except Exception:
                    acres = None
            # Through the per-county correction: Travis's source field is in the
            # wrong unit by exactly ft2/m2. The shoelace fallback above is already
            # metric and correct, so it is NOT re-corrected — only a value taken
            # from the published area field is.
            if acres and acres > 0.001:
                acres = (stratmap_acres(county, float(acres))
                         if not from_geometry else round(float(acres), 3))
                row["parcel.gross_acres"] = acres
            # Deferred until the centroid is known, below — the correction needs
            # the parcel's own latitude, and in a Mercator file the record's
            # coordinates are not degrees until normalise_lonlat has run.
            lv = g(rec, "LAND_VALUE")
            if isinstance(lv, (int, float)) and lv > 0:
                row["parcel.land_value"] = float(lv)
            # Travis (and some others) publish ONLY total market value to StratMap —
            # LAND_VALUE and IMP_VALUE are all zero. Carry market value and the
            # improvement evidence as raw fields; consumers that want a land basis
            # must decide for themselves whether the parcel is vacant enough for
            # market to stand in for land. value_screen does exactly that.
            mv = g(rec, "MKT_VALUE")
            if isinstance(mv, (int, float)) and mv > 0:
                row["_mkt_value"] = float(mv)
            yb = g(rec, "YEAR_BUILT")
            if isinstance(yb, (int, float)) and yb > 1500:
                row["_year_built"] = int(yb)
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
                # StratMap publishes 51 of 253 counties in Web Mercator rather
                # than degrees, and a Mercator "latitude" of 3,334,134 is rejected
                # by nothing downstream — it just makes every spatial pass find
                # nothing. Normalised at the boundary, once.
                _lon, _lat = normalise_lonlat((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)
                if _lon is not None:
                    row["location.lon"] = round(_lon, 6)
                    row["location.lat"] = round(_lat, 6)
                    if mercator_src and not from_geometry and row.get("parcel.gross_acres"):
                        row["parcel.gross_acres"] = round(
                            row["parcel.gross_acres"]
                            * math.cos(math.radians(_lat)) ** 2, 3)
                    # Acreage last, so the bounding-box slack is computed from
                    # the acreage this record will actually carry.
                    over = county_shapes.beyond_uncertainty(
                        county, _lon, _lat, row.get("parcel.gross_acres"))
                    if over is not None:
                        row["parcel.county_offset_m"] = over
                        row["parcel.county_geom"] = county_shapes.county_of(_lon, _lat) or ""
                        if _no_identity(row, apn):
                            row["_quarantine"] = "county_shell"
                            shells += 1
                        misfiled += 1
            out[apn] = row
            n += 1

        dest = dest or os.path.join(ROOT, "cad_local", f"{county}.json")
        with open(dest, "w", encoding="utf-8") as fh:
            json.dump(out, fh)
        geom_note = f", {bad_geom} empty-geometry record(s) kept without centroid" if bad_geom else ""
        if unkeyed:
            geom_note += (f", {unkeyed:,} row(s) without a GEO_ID or Prop_ID kept as _row:N" if keep_unkeyed
                          else f", {unkeyed:,} row(s) without a GEO_ID or Prop_ID dropped")
        if misfiled:
            geom_note += (f", {misfiled:,} record(s) whose geometry is outside "
                          f"{county} by more than the measurement can explain"
                          + (f" ({shells:,} of them carrying no identity at all, "
                             f"quarantined)" if shells else ""))
        if n != len(out):
            # condo regimes and stacked accounts share a GEO_ID; last write wins.
            # Travis carries ~450k of these. Say so instead of reporting row count
            # as parcel count.
            geom_note += f", {n - len(out):,} duplicate-APN rows collapsed"
        n = len(out)
        print(f"{county}: {n:,} parcels -> {dest} "
              f"({os.path.getsize(dest)/1e6:.0f} MB, converted {date.today().isoformat()}{geom_note})")
        return dest
    finally:
        try:
            r.close()
        except Exception:
            pass
        z.close()
        _forget_readers(shapefile)


def _forget_readers(shapefile) -> None:
    """pyshp 3.1 decorates Reader methods with functools.cache, a class-level
    cache keyed by the instance: every Reader ever opened stays alive with
    its shapefile bytes — about 20 MB a county, 12 GB after ninety, the
    growth that restarted the box twice. Cleared after every conversion."""
    for cls_name, meth in (("Reader", "_get_shp_reader"), ("Reader", "_get_shx_reader"), ("Reader", "_get_dbf_reader"),
                           ("Reader", "_set_encoding"), ("ShxReader", "_read_shxRecords")):
        fn = getattr(getattr(shapefile, cls_name, None), meth, None)
        if fn is not None and hasattr(fn, "cache_clear"):
            fn.cache_clear()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2])
