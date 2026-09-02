#!/usr/bin/env python3
"""
build_traffic — TxDOT's annual traffic-count stations, pulled once for the
traffic pass:

    python3 platform/bulk/build_traffic.py

    data/facilities/aadt.geojson   every active annual station: the road, the
                                   latest AADT and its year, the count five
                                   years earlier, the county

AADT is annual average daily traffic on the road AT THE STATION — a
count on the highway a parcel is near, not on its frontage, and not a
truck share (TxDOT publishes truck percentages on a different product).
"""
from __future__ import annotations
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, FACILITIES                # noqa: E402
from build_geology import more                                     # noqa: E402

AADT = ("https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/"
        "TxDOT_AADT_Annuals_(Public_View)/FeatureServer/0")
PAGE = 2000
_ROAD = re.compile(r"^([A-Z]{1,3})0*(\d+)([A-Z]*)$")


def pretty_road(code: str | None) -> str | None:
    """TxDOT's route code -> the sign: SH0006 -> SH 6, US0287 -> US 287, FM1431 -> FM 1431."""
    if not code:
        return None
    m = _ROAD.match(str(code).strip().upper())
    return f"{m.group(1)} {int(m.group(2))}{m.group(3)}" if m else str(code).strip()


def build() -> None:
    feats, offset = [], 0
    while True:
        d = _get(AADT + "/query", {
            "where": "ACTIVE=1 AND AADT_RPT_QTY IS NOT NULL", "returnGeometry": "false", "f": "json",
            "outFields": "TRFC_STATN_ID,ON_ROAD,AADT_RPT_YEAR,AADT_RPT_QTY,AADT_RPT_HIST_05_QTY,CNTY_NM,LATITUDE,LONGITUDE",
            "orderByFields": "OBJECTID_1", "resultRecordCount": PAGE, "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"TxDOT AADT: no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            a = f.get("attributes") or {}
            lat, lon = a.get("LATITUDE"), a.get("LONGITUDE")
            if lat is None or lon is None or not (25 < lat < 37 and -107 < lon < -93):
                continue
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 5), round(lat, 5)]},
                          "properties": {"ID": a.get("TRFC_STATN_ID"), "ROAD": pretty_road(a.get("ON_ROAD")),
                                         "YEAR": a.get("AADT_RPT_YEAR"), "AADT": a.get("AADT_RPT_QTY"),
                                         "AADT5": a.get("AADT_RPT_HIST_05_QTY"), "CNTY": a.get("CNTY_NM")}})
        if not more(d, got):
            break
        offset += len(got)
    _write(os.path.join(FACILITIES, "aadt.geojson"), feats, {
        "source": "TxDOT Annual AADT stations (Public View), ArcGIS Online feature service — public",
        "layer": AADT,
        "fields": {"ROAD": "route sign", "YEAR": "year of the latest count", "AADT": "annual average daily traffic",
                   "AADT5": "the count five years earlier, where the station has one"},
        "note": "a count on the road at the station, not on the parcel's frontage; no truck share"})


if __name__ == "__main__":
    print("TxDOT traffic counts → local layer")
    build()
