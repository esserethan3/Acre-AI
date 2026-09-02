#!/usr/bin/env python3
"""
build_freight — Texas's intermodal rail terminals and port terminals from the
National Highway System's intermodal connector inventory (BTS/FHWA), pulled once:

    python3 platform/bulk/build_freight.py

    data/facilities/freight_terminals.geojson   points with KIND intermodal
                                                (truck/rail and port/rail
                                                facilities) or port (port
                                                terminals), NAME, FACILITY type

Public domain (BTS National Transportation Atlas Database, NHS intermodal
connectors 2024). A terminal on this list has an NHS connector road: the
places freight actually changes mode, not every rail siding.
"""
from __future__ import annotations
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, FACILITIES                # noqa: E402

NHS = ("https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/"
       "NHS_Intermodals_2024_05_08a/FeatureServer/0")
BOX = "-106.7,25.8,-93.5,36.5"
KINDS = {"Truck/Rail Facility": "intermodal", "Port/Rail Terminal": "intermodal", "Port Terminal": "port"}


def main() -> None:
    print("NHS intermodal connectors, Texas → data/facilities/freight_terminals.geojson")
    d = _get(NHS + "/query", {"geometry": BOX, "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                              "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                              "outFields": "STATE,INTERTYPE,FACLTYTYPE,FACNAME,FAC_ID", "returnGeometry": "true",
                              "outSR": "4326", "resultRecordCount": 2000, "f": "json"})
    got = d.get("features")
    if got is None:
        raise SystemExit(f"NHS intermodal layer: no features — {str(d)[:120]}")
    feats = []
    for f in got:
        a = f.get("attributes") or {}
        g = f.get("geometry") or {}
        kind = KINDS.get((a.get("FACLTYTYPE") or "").strip())
        if str(a.get("STATE")) != "TX" or not kind or g.get("x") is None:
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(g["x"], 6), round(g["y"], 6)]},
                      "properties": {"KIND": kind, "NAME": (a.get("FACNAME") or "").strip() or None,
                                     "FACILITY": a.get("FACLTYTYPE"), "FAC_ID": a.get("FAC_ID")}})
    _write(os.path.join(FACILITIES, "freight_terminals.geojson"), feats, {
        "source": "BTS National Transportation Atlas Database — NHS intermodal connectors (2024), public domain",
        "layer": NHS, "state": "TX", "kinds": KINDS,
        "note": "terminals with an NHS connector: where freight changes mode, not every siding; straight-line only"})
    from collections import Counter
    print("  ", dict(Counter(f["properties"]["KIND"] for f in feats)))


if __name__ == "__main__":
    main()
