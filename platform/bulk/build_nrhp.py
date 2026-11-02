#!/usr/bin/env python3
"""
build_nrhp — the National Register of Historic Places in Texas, read once from
the National Park Service's own public map service (Cultural Resources GIS,
mapservices.nps.gov … /cultural_resources/nrhp_locations/MapServer):

    python3 platform/bulk/build_nrhp.py

    data/heritage/nrhp_tx.json.gz
        {"meta": …,
         "points": [[lon, lat, refnum, name, type, city, listed "YYYY-MM", nhl 0|1], …],
         "areas":  [{"ref", "name", "type", "listed", "nhl", "bbox", "rings"}, …]}

WHAT IT IS. A listing: the property is on the federal register. It is not a
determination of effect and imposes no restriction on a private owner using
private money; review under Section 106 of the National Historic Preservation
Act attaches only to a federal undertaking (federal funding, permit or
licence), and a city's landmark ordinance or the Texas Historical Commission's
own designations (Recorded Texas Historic Landmarks, State Antiquities
Landmarks) are separate registers NOT read here. NPS's layer carries only
NON-SENSITIVE locations — restricted archaeological sites are withheld — so an
empty search is never "no historic resources".

GEOMETRY. Points are NPS's "arbitrary point" per property (stated accuracy
±12 m for almost every Texas point); polygons are "circumscribed" boundaries
that enclose the resource and may overstate it. Both are kept; the site line
says which it used. Removed listings (STATUS 'Removed') are counted and
dropped.

Terms: NPS Cultural Resources GIS; U.S. government work. The layer's own
constraint text is copied into the meta: "Its use does not constitute,
replace, or satisfy consultation, review, or compliance requirements under
Section 106 of the NHPA."
"""
from __future__ import annotations
import collections, os, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "heritage", "nrhp_tx.json.gz")
SVC = "https://mapservices.nps.gov/arcgis/rest/services/cultural_resources/nrhp_locations/MapServer"
FIELDS = "NRIS_Refnum,RESNAME,ResType,City,County,CertDate,Is_NHL,STATUS,SRC_ACCU,CONSTRANT"


def _listed(v) -> str | None:
    s = str(v or "").strip().rstrip("-")
    return s[:7] if len(s) >= 7 and s[:4].isdigit() else (s[:4] if s[:4].isdigit() else None)


def main() -> None:
    where = {"where": "State = 'TEXAS'"}
    pf, psha, pn = restpull.complete(f"{SVC}/0", {**where, "outFields": FIELDS, "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5}, page=2000)
    af, asha, an = restpull.complete(f"{SVC}/1", {**where, "outFields": FIELDS, "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5,
                                                   "maxAllowableOffset": 0.00005}, page=1000)
    removed = collections.Counter()
    accuracy = collections.Counter()
    constraint = set()
    points = []
    for f in pf:
        a, g = f["attributes"], f.get("geometry") or {}
        constraint.add(a.get("CONSTRANT"))
        if str(a.get("STATUS") or "").lower() != "listed":
            removed["points"] += 1
            continue
        if g.get("x") is None:
            continue
        accuracy[a.get("SRC_ACCU") or "Unknown"] += 1
        points.append([round(g["x"], 5), round(g["y"], 5), a.get("NRIS_Refnum"), a.get("RESNAME"), a.get("ResType"), a.get("City"),
                       _listed(a.get("CertDate")), 1 if a.get("Is_NHL") == "X" else 0])
    areas = []
    for f in af:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings") or []
        if str(a.get("STATUS") or "").lower() != "listed":
            removed["areas"] += 1
            continue
        if not rings:
            continue
        areas.append({"ref": a.get("NRIS_Refnum"), "name": a.get("RESNAME"), "type": a.get("ResType"), "listed": _listed(a.get("CertDate")),
                      "nhl": 1 if a.get("Is_NHL") == "X" else 0, "bbox": restpull.bbox(rings), "rings": rings})
    if len(points) < 2500 or len(areas) < 450:          # 2,831 and 507 on 2026-09-23
        raise SystemExit(f"implausibly few Texas listings ({len(points)} points, {len(areas)} areas); the old store is kept")
    meta = {"source": "National Park Service, Cultural Resources GIS — National Register of Historic Places locations (non-sensitive)",
            "service": SVC, "retrieved": date.today().isoformat(), "selection": "State = 'TEXAS'",
            "counts": {"points_layer": pn, "areas_layer": an, "points": len(points), "areas": len(areas), "removed": dict(removed),
                       "national_historic_landmarks": sum(p[7] for p in points)},
            "point_accuracy": dict(accuracy), "sha256": {"points": psha, "areas": asha},
            "geometry": "points: NPS 'arbitrary point' per property; areas: 'circumscribed' boundaries (may overstate the resource), "
                        "generalised to 5e-5 degrees (~5 m)",
            "constraint": sorted(x for x in constraint if x),
            "meaning": "a listing, not a determination of effect; Section 106 review attaches only to a federal undertaking; "
                       "restricted archaeological locations are withheld by NPS; local landmarks and THC designations are not read",
            "terms": "NPS Cultural Resources GIS; U.S. government work"}
    mb = restpull.write(OUT, {"meta": meta, "points": points, "areas": areas})
    print(f"NRHP Texas → {os.path.relpath(OUT, ROOT)} ({mb:.2f} MB): {meta['counts']}")


if __name__ == "__main__":
    main()
