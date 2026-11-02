#!/usr/bin/env python3
"""
build_structures — the public-service points the services pass reads locally,
from the USGS National Structures Dataset (The National Map), pulled once:

    python3 platform/bulk/build_structures.py

    data/facilities/structures.geojson   Texas hospitals and medical centers,
                                         fire/EMS stations, schools and
                                         cemeteries — points with KIND, NAME, CITY

Public domain. Points from The National Map's structures service, which is
USGS's compilation of state and local lists; a hospital here is a hospital on
that list, not a verified emergency room, and a fire station is a building,
not a response time.
"""
from __future__ import annotations
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, FACILITIES                # noqa: E402

SERVICE = "https://carto.nationalmap.gov/arcgis/rest/services/structures/MapServer"
LAYERS = {"hospital": 14, "fire": 16, "school": 23, "cemetery": 2}
PAGE = 2000


def pull(kind: str, layer: int) -> list:
    feats, seen, offset = [], set(), 0
    while True:
        d = _get(f"{SERVICE}/{layer}/query", {
            "where": "STATE='TX'", "outFields": "PERMANENT_IDENTIFIER,NAME,CITY,FCODE", "returnGeometry": "true",
            "outSR": "4326", "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"USGS structures layer {layer} ({kind}): no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            a = f.get("attributes") or {}
            g = f.get("geometry") or {}
            pid = a.get("PERMANENT_IDENTIFIER") or a.get("permanent_identifier")
            name = (a.get("NAME") or a.get("name") or "").strip()
            x, y = g.get("x"), g.get("y")
            if x is None or y is None or (pid and pid in seen):
                continue
            seen.add(pid)
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(x, 6), round(y, 6)]},
                          "properties": {"KIND": kind, "NAME": name or None, "CITY": (a.get("CITY") or a.get("city") or None),
                                         "FCODE": a.get("FCODE") or a.get("fcode")}})
        if len(got) < PAGE and not d.get("exceededTransferLimit"):
            return feats
        offset += len(got)


def main() -> None:
    print("USGS National Structures Dataset → data/facilities/structures.geojson")
    feats = []
    for kind, layer in LAYERS.items():
        got = pull(kind, layer)
        print(f"  {kind:<9} layer {layer:>2}  {len(got):>6,} points")
        feats += got
    _write(os.path.join(FACILITIES, "structures.geojson"), feats, {
        "source": "USGS National Structures Dataset, The National Map structures service — public domain",
        "service": SERVICE, "layers": LAYERS, "state": "TX",
        "fields": {"KIND": "hospital | fire | school | cemetery", "NAME": "as listed", "CITY": "as listed",
                   "FCODE": "NSD feature code"},
        "note": "a listing, not a verification: a hospital is a hospital on USGS's compiled list, a fire "
                "station is a building, not a response time; straight-line distances only"})


if __name__ == "__main__":
    main()
