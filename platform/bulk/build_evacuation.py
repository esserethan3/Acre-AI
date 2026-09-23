#!/usr/bin/env python3
"""
build_evacuation — TxDOT's designated hurricane evacuation routes, read once
from TxDOT's own public feature service (ArcGIS Online, owner TRF_GIS_TXDOT,
"TxDOT Evacuation Routes"):

    python3 platform/bulk/build_evacuation.py

    data/hazards/evacuation_routes_tx.json.gz
        {"meta": …, "routes": [{"route", "type", "bbox", "paths"}, …]}

WHAT IT IS. The statewide, public-facing set of roads TxDOT designates for
moving people out of the coastal evacuation zones, with the segments where
contraflow (inbound lanes reversed) or EvacuLanes (the shoulder used as a lane)
may be activated. A designation says the road is planned for evacuation
traffic; it says nothing about capacity on the day, and contraflow and
EvacuLanes exist only when the state activates them. For a site it answers two
questions: how far is the nearest designated route, and is the parcel's road
access on one (a road that fills with outbound traffic before a storm).

Geometry generalised to 2e-4 degrees (~20 m).

Terms (TxDOT's item licence, copied into the meta): copyright TxDOT; produced
for internal use and provided for informational purposes only; no warranty.
"""
from __future__ import annotations
import json, os, re, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "hazards", "evacuation_routes_tx.json.gz")
LAYER = "https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/TxDOT_Evacuation_Routes/FeatureServer/0"
ITEM = "f2e4fdd46b764af4a514ce6391900d21"
GEN = 0.0002
PREFIX = {"IH": "IH", "US": "US", "SH": "SH", "FM": "FM", "SL": "Loop", "SS": "Spur", "BU": "Business US", "BS": "Business SH"}


def main() -> None:
    feats, sha, n = restpull.complete(LAYER, {"where": "1=1", "outFields": "RTE_RB_NM,ROUTE_TYPE,MAP_LABEL,RTE_PRFX", "returnGeometry": "true",
                                              "outSR": 4326, "geometryPrecision": 5, "maxAllowableOffset": GEN}, page=2000)
    routes = []
    for f in feats:
        a, paths = f["attributes"], (f.get("geometry") or {}).get("paths") or []
        if not paths:
            continue
        label = f"{PREFIX.get(a.get('RTE_PRFX') or '', a.get('RTE_PRFX') or '')} {a.get('MAP_LABEL') or ''}".strip() or a.get("RTE_RB_NM")
        routes.append({"route": label, "type": a.get("ROUTE_TYPE"), "bbox": restpull.bbox(paths), "paths": paths})
    if len(routes) < 150:          # 207 on 2026-09-23
        raise SystemExit(f"implausibly few evacuation routes ({len(routes)}); the old store is kept")
    item = json.loads(restpull.fetch(f"https://www.arcgis.com/sharing/rest/content/items/{ITEM}?f=json"))
    lic = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", item.get("licenseInfo") or "")).replace("&nbsp;", " ").strip()
    meta = {"source": "Texas Department of Transportation — TxDOT Evacuation Routes (public, statewide hurricane evacuation routes)",
            "layer": LAYER, "item": f"https://www.arcgis.com/home/item.html?id={ITEM}", "retrieved": date.today().isoformat(),
            "item_modified": item.get("modified"), "generalised_deg": GEN,
            "counts": {"layer": n, "routes": len(routes), "by_type": {t: sum(1 for r in routes if r["type"] == t) for t in sorted({r["type"] for r in routes if r["type"]})}},
            "sha256": sha,
            "meaning": "roads TxDOT designates for coastal hurricane evacuation; contraflow and EvacuLanes exist only when activated; not a capacity statement",
            "terms": lic or "TxDOT item licence not published"}
    mb = restpull.write(OUT, {"meta": meta, "routes": routes})
    print(f"TxDOT evacuation routes → {os.path.relpath(OUT, ROOT)} ({mb:.2f} MB): {meta['counts']}")


if __name__ == "__main__":
    main()
