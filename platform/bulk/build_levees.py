#!/usr/bin/env python3
"""
build_levees — the U.S. Army Corps of Engineers' National Levee Database (NLD)
for Texas, read once from USACE's own PUBLIC feature service
(geospatial.sec.usace.army.mil … /NLD/Public/FeatureServer; the "Private"
service beside it is not touched):

    python3 platform/bulk/build_levees.py

    data/hazards/levees_tx.json.gz
        {"meta": …,
         "areas":  [{"id", "name", "sponsors", "fema", "ace", "sources", "method", "sq_mi", "counties", "bbox", "rings"}, …],
         "routes": [{"id", "name", "fema", "bbox", "paths"}, …]}

WHAT IT IS. A levee system's LEVEED AREA is the land the system is meant to
reduce flooding for — mapped by USACE or its partner by one of several methods
(flood fill, flood study, projected profile, a FEMA 1% model …), recorded per
area. A levee reduces flood risk and never removes it: it can be overtopped or
breach, and the NLD's own "overtopping annual chance exceedance" (where one is
published) is USACE's estimate of how often water tops it. FEMA's
accreditation rating says whether FEMA's flood maps credit the levee; it is not
a safety rating. The NLD holds the levees in USACE programs plus those other
agencies have shared — a levee absent from it may still exist.

Selection: leveed areas and system routes whose STATES field names Texas
(including systems shared with New Mexico and Arkansas). Geometry generalised
to 1e-4 degrees (~10 m); the site line reports a centroid within 250 m of a
leveed-area edge as near it.

Terms: USACE National Levee Database public service; U.S. government work.
"""
from __future__ import annotations
import os, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "hazards", "levees_tx.json.gz")
SVC = "https://geospatial.sec.usace.army.mil/dls/rest/services/NLD/Public/FeatureServer"
AREAS, ROUTES = f"{SVC}/16", f"{SVC}/15"
SITE = "https://levees.sec.usace.army.mil"
WHERE = "STATES LIKE '%Texas%'"
GEN = 0.0001


def _ace(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if 0 < f < 1 else None


def main() -> None:
    common = {"where": WHERE, "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5, "maxAllowableOffset": GEN}
    af, asha, an = restpull.complete(AREAS, {**common, "outFields": "SYSTEM_ID,SYSTEM_NAME,COUNTIES,SPONSORS,FEMA_ACCREDITATION_RATING,OVERTOPPING_ACE,"
                                                                     "FLOOD_SOURCES,LEVEED_AREA_METHOD,LEVEED_AREA_SQ_MI"})
    rf, rsha, rn = restpull.complete(ROUTES, {**common, "outFields": "SYSTEM_ID,SYSTEM_NAME,FEMA_ACCREDITATION_RATING"})
    areas = []
    for f in af:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings") or []
        if not rings:
            continue
        areas.append({"id": str(int(a["SYSTEM_ID"])) if a.get("SYSTEM_ID") is not None else None, "name": a.get("SYSTEM_NAME"),
                      "sponsors": a.get("SPONSORS"), "fema": a.get("FEMA_ACCREDITATION_RATING"), "ace": _ace(a.get("OVERTOPPING_ACE")),
                      "ace_raw": a.get("OVERTOPPING_ACE"), "sources": a.get("FLOOD_SOURCES"), "method": a.get("LEVEED_AREA_METHOD"),
                      "sq_mi": round(a["LEVEED_AREA_SQ_MI"], 2) if a.get("LEVEED_AREA_SQ_MI") is not None else None,
                      "counties": a.get("COUNTIES"), "bbox": restpull.bbox(rings), "rings": rings})
    routes = []
    for f in rf:
        a, paths = f["attributes"], (f.get("geometry") or {}).get("paths") or []
        if not paths:
            continue
        routes.append({"id": str(int(a["SYSTEM_ID"])) if a.get("SYSTEM_ID") is not None else None, "name": a.get("SYSTEM_NAME"),
                       "fema": a.get("FEMA_ACCREDITATION_RATING"), "bbox": restpull.bbox(paths), "paths": paths})
    if len(areas) < 150 or len(routes) < 150:          # 193 and 193 on 2026-09-23
        raise SystemExit(f"implausibly few Texas levee systems ({len(areas)} areas, {len(routes)} routes); the old store is kept")
    meta = {"source": "USACE National Levee Database — public feature service (leveed areas, system routes)", "service": SVC, "site": SITE,
            "retrieved": date.today().isoformat(), "selection": WHERE, "generalised_deg": GEN,
            "counts": {"areas_layer": an, "routes_layer": rn, "areas": len(areas), "routes": len(routes),
                       "areas_with_overtopping_ace": sum(1 for a in areas if a["ace"] is not None)},
            "sha256": {"areas": asha, "routes": rsha},
            "meaning": "a leveed area is the land a levee system is meant to reduce flooding for; a levee reduces risk and never removes it; "
                       "FEMA's accreditation rating is about FEMA's maps, not a safety rating; the NLD is not an inventory of every levee",
            "terms": "USACE public service; U.S. government work"}
    mb = restpull.write(OUT, {"meta": meta, "areas": areas, "routes": routes})
    print(f"NLD levees Texas → {os.path.relpath(OUT, ROOT)} ({mb:.2f} MB): {meta['counts']}")


if __name__ == "__main__":
    main()
