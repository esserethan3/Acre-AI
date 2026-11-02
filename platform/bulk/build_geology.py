#!/usr/bin/env python3
"""
build_geology — the statewide pieces of the Geologic Atlas of Texas that the
geology pass reads locally, pulled once from TxGIO's public service:

    python3 platform/bulk/build_geology.py

    data/facilities/rock_units.json           the 1:250,000 rock-unit lookup: id ->
                                              name, formation, period, epoch, and the
                                              sheet's lithologic description
    data/facilities/faults.geojson            mapped faults (polylines)
    data/overlays/collapse_structures.geojson collapse structures and salt diapirs
                                              (polygons; landoverlay reads it)

The rock-unit POLYGONS are not stored: 116,864 of them statewide, and a county's
worth costs one paged query at pass time (geology_bulk pulls per county bbox,
the way soil_bulk pulls SSURGO). Source: Bureau of Economic Geology, Geologic
Atlas of Texas, digitised by TNRIS/TxGIO — public domain, 1:250,000, i.e. a
line on the map is ±125 m on the ground. That is a geology, not a boring log.
"""
from __future__ import annotations
import json, os, sys
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, _feature, FACILITIES, OVERLAYS   # noqa: E402

SERVICE = ("https://feature.geographic.texas.gov/arcgis/rest/services/Geologic_Database/"
           "GeologicDatabaseofTexas_250k/MapServer")
ROCK_UNIT_TABLE = SERVICE + "/11"           # tblRockUnit250K
FAULTS = SERVICE + "/3"                     # Fault250K
COLLAPSE = SERVICE + "/7"                   # CollapseStructure_Diapir250K
ROCK_UNITS = SERVICE + "/9"                 # RockUnitPoly250K (queried per county by geology_bulk)
PAGE = 2000                                 # the service's maxRecordCount
CITATION = ("Bureau of Economic Geology, Geologic Atlas of Texas (1:250,000), "
            "GIS by TNRIS/TxGIO — public domain")


def _page(url: str, params: dict) -> list:
    """Every record of a query, paged by resultOffset; geojson or json rows."""
    out, offset = [], 0
    while True:
        d = _get(url + "/query", {**params, "resultRecordCount": PAGE, "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"Geologic Atlas service: no features at offset {offset} — {str(d)[:120]}")
        out += got
        if not more(d, got):
            return out
        offset += len(got)


def more(d: dict, got: list) -> bool:
    """Is there another page? The service caps a page by SIZE as well as by
    count — a county's rock-unit polygons come back 1,995 at a time with
    exceededTransferLimit set, so "fewer than the page" is not "the end"."""
    if not got:
        return False
    flag = d.get("exceededTransferLimit")
    if flag is None:
        flag = (d.get("properties") or {}).get("exceededTransferLimit")     # f=geojson puts it here
    return bool(flag) or len(got) >= PAGE


def build_rock_units() -> None:
    rows = _page(ROCK_UNIT_TABLE, {"where": "1=1", "f": "json",
                                   "outFields": "rockunit_id,rockunit_cd,short_nm,long_nm,description,"
                                                "period,epoch_or_series,group_,sheet_cd"})
    units = {}
    for r in rows:
        a = r.get("attributes") or {}
        uid = a.get("rockunit_id")
        if not uid or uid in units:
            continue
        units[uid] = {"cd": a.get("rockunit_cd"), "name": a.get("short_nm"), "formation": a.get("long_nm"),
                      "period": a.get("period"), "epoch": a.get("epoch_or_series"),
                      "group": a.get("group_"), "sheet": a.get("sheet_cd"),
                      "description": (a.get("description") or "").strip()}
    dest = os.path.join(FACILITIES, "rock_units.json")
    os.makedirs(FACILITIES, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"source": CITATION, "table": ROCK_UNIT_TABLE, "retrieved": date.today().isoformat(),
                   "units": units}, fh, separators=(",", ":"), sort_keys=True)
    print(f"  {os.path.basename(dest):<28} {len(units):>6,} rock units   {os.path.getsize(dest)/1e6:.1f} MB")


def build_faults() -> None:
    feats = []
    for f in _page(FAULTS, {"where": "1=1", "f": "geojson", "outSR": "4326", "outFields": "fault_cd",
                            "maxAllowableOffset": "0.0003"}):
        ff = _feature(f.get("geometry"), {"FAULT_CD": (f.get("properties") or {}).get("fault_cd")}, 30.0)
        if ff:
            feats.append(ff)
    _write(os.path.join(FACILITIES, "faults.geojson"), feats, {
        "source": CITATION, "layer": FAULTS, "simplified_m": 30,
        "note": "mapped surface faults, 1:250,000; Texas faults are aseismic — a grading and "
                "groundwater fact, not a shaking hazard"})


def build_collapse() -> None:
    feats = []
    for f in _page(COLLAPSE, {"where": "1=1", "f": "geojson", "outSR": "4326",
                              "outFields": "description", "maxAllowableOffset": "0.0003"}):
        ff = _feature(f.get("geometry"), {"NAME": (f.get("properties") or {}).get("description")}, 30.0)
        if ff:
            feats.append(ff)
    _write(os.path.join(OVERLAYS, "collapse_structures.geojson"), feats, {
        "source": CITATION, "layer": COLLAPSE, "simplified_m": 30,
        "fields": {"NAME": "collapse structure or diapir as the sheet labels it"},
        "note": "a mapped collapse structure or salt diapir under the parcel — geotechnical "
                "investigation before any pad"})


def main() -> None:
    print("Geologic Atlas of Texas → local layers")
    build_rock_units()
    build_faults()
    build_collapse()


if __name__ == "__main__":
    main()
