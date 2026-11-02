#!/usr/bin/env python3
"""
build_protected — the Protected Areas Database (PAD-US 4.1) over Texas, pulled
once for the designations pass:

    python3 platform/bulk/build_protected.py

    data/overlays/protected_areas.geojson   every Texas polygon of the combined
                                            inventory: fee-owned public land,
                                            management designations, easements,
                                            proclamation boundaries — gitignored
                                            (tens of MB); the .meta.json is committed

Category is the field that matters and the pass reads it literally:
    Fee            the public owns the ground — a state park, a WMA, a refuge,
                   a city park: not for sale
    Designation    a management overlay (wilderness, wild and scenic river,
                   research natural area) — usually on public land
    Easement       a conservation easement on PRIVATE land: the owner can sell,
                   the buyer inherits the development restriction
    Proclamation   a national-forest proclamation boundary, which holds private
                   inholdings — says nothing about a parcel inside it
Source: USGS Gap Analysis Project, PAD-US 4.1 — public domain.
"""
from __future__ import annotations
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, _feature, OVERLAYS     # noqa: E402
from build_geology import more                                     # noqa: E402

PADUS = ("https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/"
         "Manager_Name_PADUS/FeatureServer/0")
PAGE = 2000
FIELDS = "Category,Unit_Nm,Mang_Type,Mang_Name,Own_Type,Des_Tp,Pub_Access,GAP_Sts,GIS_Acres"
MANG = {"FED": "federal", "STAT": "state", "LOC": "local government", "DIST": "district", "NGO": "nonprofit",
        "PVT": "private", "TRIB": "tribal", "JNT": "joint", "UNK": "unknown", "TERR": "territorial"}
DES = {"SP": "state park", "WMA": "wildlife management area", "NWR": "national wildlife refuge",
       "NF": "national forest", "NP": "national park", "NM": "national monument", "NRA": "national recreation area",
       "LP": "local park", "LREC": "local recreation area", "LCA": "local conservation area", "SRMA": "state resource management area",
       "SREC": "state recreation area", "SCA": "state conservation area", "SHCA": "state historic or cultural area",
       "NHP": "national historic park", "CONE": "conservation easement", "AGRE": "agricultural easement",
       "REA": "research or educational area", "WSR": "wild and scenic river", "WA": "wilderness area", "PROC": "proclamation boundary",
       "MIL": "military land", "ACC": "access area", "FOTH": "federal other", "SOTH": "state other", "LOTH": "local other",
       "POTH": "private other", "NCA": "national conservation area", "PUB": "public land", "UNK": "unknown",
       "RECE": "recreation easement", "OTHE": "other easement", "PCON": "private conservation land", "PPRK": "private park",
       "FORE": "forest stewardship easement", "RANE": "ranch easement", "HCA": "historic or cultural area",
       "LHCA": "local historic or cultural area", "NLS": "national lakeshore or seashore", "NS": "national scenic area",
       "MPA": "marine protected area", "NRSA": "natural resource area", "SW": "state wilderness", "TRIBL": "tribal land",
       "OTHR": "other", "ND": "not designated"}


def build() -> None:
    feats, offset = [], 0
    while True:
        d = _get(PADUS + "/query", {"where": "State_Nm='TX'", "outFields": FIELDS, "outSR": "4326", "f": "geojson",
                                    "maxAllowableOffset": "0.0003", "orderByFields": "OBJECTID",
                                    "resultRecordCount": PAGE, "resultOffset": offset}, timeout=300)
        got = d.get("features")
        if got is None:
            raise SystemExit(f"PAD-US: no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            p = f.get("properties") or {}
            ff = _feature(f.get("geometry"), {
                "CATEGORY": (p.get("Category") or "").strip(), "NAME": p.get("Unit_Nm"),
                "MANAGER": p.get("Mang_Name"), "MANAGER_TYPE": MANG.get(p.get("Mang_Type") or "", p.get("Mang_Type")),
                "OWNER_TYPE": MANG.get(p.get("Own_Type") or "", p.get("Own_Type")),
                "DESIGNATION": DES.get(p.get("Des_Tp") or "", p.get("Des_Tp")),
                "ACCESS": p.get("Pub_Access"), "GAP": p.get("GAP_Sts"), "ACRES": p.get("GIS_Acres")}, 30.0)
            if ff:
                feats.append(ff)
        print(f"  {len(feats):,} polygons", end="\r", flush=True)
        if not more(d, got):
            break
        offset += len(got)
    _write(os.path.join(OVERLAYS, "protected_areas.geojson"), feats, {
        "source": "USGS Gap Analysis Project, PAD-US 4.1 combined inventory (Manager_Name_PADUS), Texas — public domain",
        "layer": PADUS, "simplified_m": 30,
        "fields": {"CATEGORY": "Fee / Designation / Easement / Proclamation / Marine / Unknown", "NAME": "unit name",
                   "MANAGER": "managing agency", "MANAGER_TYPE": "federal / state / local government / nonprofit / private ...",
                   "DESIGNATION": "state park, wildlife management area, conservation easement ...",
                   "ACCESS": "Open / Restricted / Closed / Unknown", "GAP": "GAP status 1-4"},
        "note": "Fee is public ground and not for sale; Easement is private ground with the development right sold; "
                "Proclamation is a boundary that holds private inholdings and says nothing about a parcel inside it"})


if __name__ == "__main__":
    print("PAD-US 4.1 → Texas overlay")
    build()
