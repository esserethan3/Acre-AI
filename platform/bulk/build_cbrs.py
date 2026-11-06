#!/usr/bin/env python3
"""
build_cbrs — the John H. Chafee Coastal Barrier Resources System (CBRS) in Texas, read from the CBRS Mapper's map
service (USFWS's data, served by USGS):

    python3 platform/bulk/build_cbrs.py

    data/overlays/cbrs.geojson   every CBRS prohibition-date polygon in Texas: the unit, its name, its type (System Unit
                                 or Otherwise Protected Area), the date the federal flood insurance prohibition took
                                 effect there and, for a System Unit, the date the other federal spending prohibitions did

WHAT IT IS. The Coastal Barrier Resources Act (16 U.S.C. 3501 et seq.) designated undeveloped coastal barriers. In a
System Unit "most new Federal expenditures and financial assistance, including Federal flood insurance, are
prohibited"; in an Otherwise Protected Area "the only Federal spending prohibition ... is the prohibition on Federal flood
insurance" (FWS's metadata). FWS's prohibitions layer dates each area: FI_Date, "the date on which the prohibition on
Federal flood insurance first took effect for a given area" (a structure built, or permitted and under construction,
before it may be insured; a policy cannot be renewed once the structure is substantially improved or damaged), and
SU_Date, the date "prohibitions on Federal expenditures besides flood insurance (e.g., dredging and disaster
assistance) went into effect".

WHAT IT IS NOT. The polygons "are representations of the CBRS boundaries shown on the official CBRS maps", which control;
the data set "is NOT a survey document" and "is NOT to be used for definitive in/out determinations within 20 feet of a
CBRS boundary" (FWS's use constraints, kept in the meta). The reader measures the centroid's distance to the boundary
and says when it is inside those 20 feet.

Texas units are those whose numbers start with T (the 1982 units T01 to T12 and the 1990 units TX-…). Names come from
the service's units layer. Geometry is kept to 0.5 m and six decimals, well inside the 20-foot buffer. A date that is
not a UTC midnight, a polygon whose unit has no record, a type outside the two, a missing flood insurance date, a System
Unit without its establishment date, or fewer than 60 polygons or 30 units (67 and 35 on 2026-11-06) stops the build.
Queries follow the network rule (arcgis_pull.query): a 403 or 407 stops the build at once and is never retried.
Public domain (U.S. Government work).
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import query                                      # noqa: E402
from build_facilities import _write, _feature, OVERLAYS            # noqa: E402
from build_geology import more                                     # noqa: E402

SERVICE = "https://gis1.wim.usgs.gov/server/rest/services/CBRSMapper/CoastalBarrierResourcesSystem/MapServer"
PROHIBITIONS, UNITS = 1, 3
WHERE = "Unit LIKE 'T%'"
TYPES = ("System Unit", "Otherwise Protected Area")
PAGE = 1000
METADATA = ("https://www.fws.gov/sites/default/files/documents/20230816-CBRS-Prohibitions-Metadata.txt",
            "https://www.fws.gov/sites/default/files/documents/20230816-CBRS-Polygons-Metadata.txt")
USE_CONSTRAINTS = (
    "User must read and fully comprehend the metadata prior to data use. User must acknowledge the U.S. Fish and "
    "Wildlife Service as the originator when using the data set as a source. User must share data products developed "
    "using this source data set with the U.S. Fish and Wildlife Service. Data should not be used beyond the limits of the "
    "source scale. The data set is NOT a survey document and should not be utilized as such. The data set is NOT to be "
    "used for definitive in/out determinations within 20 feet of a CBRS boundary (i.e., the area within the “CBRS "
    "Buffer Zone” available as a separate shapefile).")


def day(ms) -> str | None:
    """An ArcGIS date (epoch milliseconds, UTC) as an ISO date; None for none. A time of day other than midnight would
    mean the service shifted the date, so it stops the build."""
    if ms in (None, ""):
        return None
    d = datetime.fromtimestamp(int(ms) / 1000, timezone.utc)
    if (d.hour, d.minute, d.second, d.microsecond) != (0, 0, 0, 0):
        raise RuntimeError(f"a CBRS date {ms} is not a UTC midnight ({d.isoformat()}); nothing is written")
    return d.date().isoformat()


def _pages(layer: int, fields: str, geometry: bool = True) -> list[dict]:
    out: list[dict] = []
    offset = 0
    while True:
        params = {"where": WHERE, "outFields": fields, "orderByFields": "OBJECTID", "resultRecordCount": PAGE,
                  "resultOffset": offset}
        if geometry:
            params.update({"outSR": "4326", "f": "geojson"})
        else:
            params.update({"returnGeometry": "false", "f": "json"})
        d = query(f"{SERVICE}/{layer}", params)
        got = d.get("features")
        if got is None:
            raise SystemExit(f"CBRS layer {layer}: no features — {str(d)[:160]}")
        out.extend(got)
        if not more(d, got):
            break
        offset += len(got)
    return out


def features(prohib: list[dict], names: dict[str, str]) -> list[dict]:
    """The overlay's features from the prohibition polygons (GeoJSON) and the units' names."""
    feats = []
    for f in prohib:
        p = f.get("properties") or {}
        unit = str(p.get("Unit") or "").strip()
        typ = str(p.get("CBRS_Type") or "").strip()
        if not unit or unit not in names:
            raise RuntimeError(f"a prohibition polygon of unit {unit!r} has no unit record; nothing is written")
        if typ not in TYPES:
            raise RuntimeError(f"unit {unit}: type {typ!r} is neither of {TYPES}; nothing is written")
        fi = day(p.get("FI_Date"))
        if not fi:
            raise RuntimeError(f"unit {unit}: a polygon with no flood insurance prohibition date; nothing is written")
        su = day(p.get("SU_Date"))
        if typ == "System Unit" and not su:
            raise RuntimeError(f"unit {unit}: a System Unit polygon with no establishment date; nothing is written")
        ff = _feature(f.get("geometry"), {"UNIT": unit, "NAME": names[unit], "TYPE": typ, "FI_DATE": fi, "SU_DATE": su},
                      0.5, nd=6)
        if ff:
            feats.append(ff)
    return feats


def build() -> dict:
    prohib = _pages(PROHIBITIONS, "OBJECTID,Unit,CBRS_Type,FI_Date,SU_Date")
    units = _pages(UNITS, "OBJECTID,Unit,Name,Unit_Type", geometry=False)
    names = {str((u.get("attributes") or {}).get("Unit") or "").strip(): str((u.get("attributes") or {}).get("Name") or "").strip()
             for u in units}
    names.pop("", None)
    if len(prohib) < 60 or len(names) < 30:
        raise RuntimeError(f"the service holds {len(prohib)} Texas prohibition polygons and {len(names)} units, fewer than "
                           "on 2026-11-06 (67, 35); nothing is written")
    feats = features(prohib, names)
    by: dict[str, int] = {}
    for f in feats:
        k = f"{f['properties']['TYPE']}, flood insurance from {f['properties']['FI_DATE']}"
        by[k] = by.get(k, 0) + 1
    meta = {
        "source": "USFWS John H. Chafee Coastal Barrier Resources System — prohibition-date polygons in Texas, from the CBRS "
                  "Mapper's map service (served by USGS); public domain (U.S. Government work)",
        "layers": [f"{SERVICE}/{PROHIBITIONS}", f"{SERVICE}/{UNITS}"],
        "metadata": list(METADATA),
        "where": WHERE,
        "simplified_m": 0.5,
        "fields": {"UNIT": "CBRS unit number (a P suffix: an Otherwise Protected Area)", "NAME": "unit name",
                   "TYPE": "System Unit / Otherwise Protected Area",
                   "FI_DATE": "the date the federal flood insurance prohibition first took effect for the area",
                   "SU_DATE": "for a System Unit, the date the other federal spending prohibitions took effect"},
        "units": len(names),
        "by_type_and_date": dict(sorted(by.items())),
        "use_constraints": USE_CONSTRAINTS,
        "note": "the official CBRS maps control; FWS makes the official determination, and its data are not for an in/out "
                "determination within 20 feet of a boundary",
    }
    _write(os.path.join(OVERLAYS, "cbrs.geojson"), feats, meta)
    return meta


if __name__ == "__main__":
    print("USFWS Coastal Barrier Resources System → Texas overlay")
    m = build()
    print(f"  {m['units']} units; {m['by_type_and_date']}")
