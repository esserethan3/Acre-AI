#!/usr/bin/env python3
"""
build_dams — the map's dams layer, from the NID store:

    python3 platform/bulk/build_dams.py

    data/facilities/dams.geojson    every NID structure in Texas as a point, from data/water/nid_dams.json
                                    (build_nid_dams.py; run it first): the NID id and an associated structure's own
                                    id, the dam's name where every owner is public, the hazard potential, NID height
                                    and storage, primary purpose, river, condition assessment, primary owner type,
                                    year completed and county

The services pass (services_bulk.py) stamps the nearest dam within 2 km into parcel.dam; the dams line (nidams.py)
reads the store itself. Until 2026-11-08 this layer was read once from USACE's national CSV, which carries every
dam's owner and designer names, and it kept every dam's name. It now reads nothing from the network and follows the
store's rule: a dam with a private owner, or none listed, keeps no name, since such a dam is often named for its
owner. Its NID id, county and river identify it.

The hazard class is about what is DOWNSTREAM if the dam failed — High means probable loss of life — and says nothing
about the dam's condition; the condition assessment is a separate field and is usually "Not Rated" for a private
stock-tank dam.

STOPS THE BUILD. The store missing; a name on a record the store does not call public; a point missing; fewer
features than the store's structures.
"""
from __future__ import annotations
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

STORE = os.path.join(ROOT, "data", "water", "nid_dams.json")


def feature(r: dict) -> dict:
    """One store record as the layer's point, with the properties the services pass and the map read."""
    if r.get("name") and not r.get("public"):
        raise RuntimeError(f"NID {r.get('id')}: a name on a dam the store does not call public")
    if r.get("lat") is None or r.get("lon") is None:
        raise RuntimeError(f"NID {r.get('id')}: no point")
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
            "properties": {"KIND": "dam", "NAME": r.get("name") if r.get("public") else None, "NID_ID": r["id"],
                           "STRUCTURE": r.get("structure"), "HAZARD": r.get("hazard"),
                           "HEIGHT_FT": r.get("height_ft"), "STORAGE_AF": r.get("storage_af"),
                           "PURPOSE": r.get("purpose"), "RIVER": r.get("river"), "CONDITION": r.get("condition"),
                           "OWNER_TYPE": r.get("owner_type"), "YEAR": r.get("year"), "COUNTY": r.get("county")}}


def build(store: dict) -> tuple[list, dict]:
    """(features, meta) from the store's records; every record is kept, as the store keeps every structure."""
    recs = store.get("dams") or []
    sm = store.get("meta") or {}
    feats = [feature(r) for r in recs]
    if not feats or len(feats) != sm.get("structures"):
        raise RuntimeError(f"{len(feats)} features for the store's {sm.get('structures')} structures")
    named = sum(1 for f in feats if f["properties"]["NAME"])
    meta = {
        "source": "USACE National Inventory of Dams, from data/water/nid_dams.json (build_nid_dams.py: the Texas rows "
                  "as Esri's federal data team publishes them on ArcGIS Online, NID_v1)",
        "store_retrieved": sm.get("retrieved"), "records_updated_to": sm.get("records_updated_to"),
        "license": sm.get("license"), "state": "TX",
        "name_rule": "a dam's name only where every owner type is public (Federal, State, Local Government, Public "
                     "Utility, Tribe); a dam with a private owner, or none listed, keeps no name",
        "named": named, "unnamed_not_public": len(feats) - named,
        "fields": {"HAZARD": "High | Significant | Low — what is downstream, not the dam's condition",
                   "HEIGHT_FT": "NID height", "STORAGE_AF": "NID storage, acre-feet",
                   "CONDITION": "condition assessment, usually Not Rated for a private dam",
                   "STRUCTURE": "an associated structure's own id beside the dam's NID id"},
        "note": "a point, not an inundation map: nothing here says a parcel is downstream",
    }
    return feats, meta


def main() -> None:
    print("National Inventory of Dams (data/water/nid_dams.json) → data/facilities/dams.geojson")
    if not os.path.exists(STORE):
        raise SystemExit(f"{STORE} missing — run build_nid_dams.py first")
    with open(STORE, encoding="utf-8") as fh:
        store = json.load(fh)
    feats, meta = build(store)
    _write(os.path.join(FACILITIES, "dams.geojson"), feats, meta)
    from collections import Counter
    print("  hazard:", dict(Counter(f["properties"]["HAZARD"] for f in feats)),
          f" named {meta['named']:,}, not named {meta['unnamed_not_public']:,}")


if __name__ == "__main__":
    main()
