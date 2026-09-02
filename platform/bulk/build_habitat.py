#!/usr/bin/env python3
"""
build_habitat — USFWS designated (and proposed) critical habitat over Texas,
pulled once for the designations pass:

    python3 platform/bulk/build_habitat.py

    data/overlays/critical_habitat.geojson   every final or proposed critical-
                                             habitat polygon touching Texas:
                                             species, status, unit

Critical habitat is the Endangered Species Act's mapped ground: inside it,
a project with a federal nexus (a Section 404 permit, federal money, a
federal licence) goes through Section 7 consultation, and on private land
without one the Section 9 take prohibition still applies to the species
itself. It is a permitting fact and a time fact, not a prohibition on
ownership. Source: USFWS ECOS critical habitat service — public domain.
"""
from __future__ import annotations
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, _feature, OVERLAYS     # noqa: E402
from build_geology import more                                     # noqa: E402

SERVICE = "https://services.arcgis.com/QVENGdaPbd4LUkLV/ArcGIS/rest/services/USFWS_Critical_Habitat/FeatureServer"
LAYERS = ((0, "final"), (2, "proposed"))
TEXAS = "-106.7,25.8,-93.5,36.6"
PAGE = 1000


def build() -> None:
    feats = []
    for layer, status in LAYERS:
        offset = 0
        while True:
            d = _get(f"{SERVICE}/{layer}/query", {
                "where": "1=1", "geometry": TEXAS, "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects", "outFields": "comname,sciname,unitname,status,effectdate",
                "outSR": "4326", "f": "geojson", "maxAllowableOffset": "0.0003",
                "resultRecordCount": PAGE, "resultOffset": offset}, timeout=300)
            got = d.get("features")
            if got is None:
                raise SystemExit(f"USFWS critical habitat layer {layer}: no features — {str(d)[:120]}")
            for f in got:
                p = f.get("properties") or {}
                ff = _feature(f.get("geometry"), {
                    "SPECIES": (p.get("comname") or "").strip(), "SCI": p.get("sciname"),
                    "STATUS": status, "UNIT": p.get("unitname"), "EFFECTIVE": p.get("effectdate")}, 30.0)
                if ff:
                    feats.append(ff)
            if not more(d, got):
                break
            offset += len(got)
        print(f"  layer {layer} ({status}): {len(feats):,} so far")
    _write(os.path.join(OVERLAYS, "critical_habitat.geojson"), feats, {
        "source": "USFWS ECOS critical habitat (final and proposed), polygons touching the Texas envelope — public domain",
        "layers": [f"{SERVICE}/{l}" for l, _ in LAYERS], "simplified_m": 30,
        "fields": {"SPECIES": "common name", "SCI": "scientific name", "STATUS": "final / proposed", "UNIT": "unit name"},
        "note": "inside one, a project with a federal nexus consults under ESA Section 7; without one, Section 9's "
                "take prohibition still applies to the species — a permitting fact, not a bar on ownership"})


if __name__ == "__main__":
    print("USFWS critical habitat → Texas overlay")
    build()
