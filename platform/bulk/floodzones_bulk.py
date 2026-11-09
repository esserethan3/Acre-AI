#!/usr/bin/env python3
"""
floodzones_bulk — the two flood facts the SFHA share does not carry: the
regulatory FLOODWAY and the 0.2% annual chance (500-year) zone.
    python3 platform/bulk/floodzones_bulk.py --county Wise
    python3 platform/bulk/floodzones_bulk.py --county Wise --dry-run
Stamps, per parcel inside FEMA's mapped area (the zone polygons the flood pass
already caches, never the FIRM panel rectangles: terrain_bulk.pull_mapped_area):
    parcel.flood_zones_checked   True — the pass ran here; absent fractions mean 0
    parcel.floodway_fraction     share of the parcel in a regulatory floodway
    parcel.flood_500yr_fraction  share in the 0.2% annual chance zone (X shaded)
    parcel.flood_ve_fraction     share in a coastal velocity (V/VE) zone
Why they are separate from parcel.sfha_fraction: the SFHA share says how
much of the tract floods in the 1% storm; the floodway is the part of it
that CANNOT be filled or built on at all (44 CFR 60.3(d)), and the 0.2%
zone is outside the SFHA but is where a lender asks for insurance and a
city applies freeboard. Same sampling, same FloodIndex, same map-coverage
rule as terrain_bulk --flood: outside FEMA's zones nothing is stamped.
"""
from __future__ import annotations
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landingest import FemaNfhlConnector, _http_get_json          # noqa: E402
from terrain_bulk import FloodIndex, MappedArea, pull_mapped_area, county_bbox, PAGE   # noqa: E402

ZONES = {
    "floodway": "ZONE_SUBTY LIKE '%FLOODWAY%'",
    "500yr": "FLD_ZONE='X' AND ZONE_SUBTY LIKE '0.2 PCT%'",
    "ve": "FLD_ZONE LIKE 'V%'",
}
FIELD = {"floodway": "parcel.floodway_fraction", "500yr": "parcel.flood_500yr_fraction",
         "ve": "parcel.flood_ve_fraction"}
FIELDS = ("parcel.flood_zones_checked",) + tuple(FIELD.values())


def pull_zone(bbox: tuple, where: str) -> list:
    """Every NFHL polygon matching `where` in the box, as ring lists — paged
    by OBJECTID, refusing a partial pull (terrain_bulk.pull_sfha's rule)."""
    xmin, ymin, xmax, ymax = bbox
    polys, offset, seen = [], 0, set()
    while True:
        d = _http_get_json(FemaNfhlConnector.QUERY, {
            "geometry": f"{xmin},{ymin},{xmax},{ymax}", "geometryType": "esriGeometryEnvelope",
            "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "where": where,
            "outFields": "OBJECTID", "orderByFields": "OBJECTID", "returnGeometry": "true",
            "outSR": "4326", "maxAllowableOffset": "0.00005", "geometryPrecision": "6", "f": "json",
            "resultOffset": offset, "resultRecordCount": PAGE}, timeout=90, retries=6)
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"FEMA NFHL unreachable at offset {offset} ({where}) — aborting "
                             "rather than writing partial flood evidence")
        for f in feats:
            oid = (f.get("attributes") or {}).get("OBJECTID")
            rings = (f.get("geometry") or {}).get("rings")
            if rings and oid not in seen:
                seen.add(oid); polys.append(rings)
        if len(feats) < PAGE:
            return polys
        offset += PAGE
        time.sleep(0.2)


def run(path: str, cad_dir: str, dry: bool = False) -> dict:
    county = os.path.basename(path)[:-5]
    # Streamed: the pass reads centroids, acreage and the parcel rings where
    # rings_bulk drew them; a giant loaded whole is eight gigabytes.
    data, st = cadio.read_lite(path, ("location.lon", "location.lat", "rings", "parcel.part_rings", "parcel.gross_acres") + FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    bb = county_bbox(data)
    pcache = os.path.join(cad_dir, f".mapped_{county}.json")
    if os.path.exists(pcache):
        with open(pcache) as fh:
            panels = json.load(fh)
    else:
        panels = pull_mapped_area(bb)
        with open(pcache, "w") as fh:
            json.dump(panels, fh)
    zcache = os.path.join(cad_dir, f".zones_{county}.json")
    if os.path.exists(zcache):
        with open(zcache) as fh:
            zones = json.load(fh)
    else:
        zones = {k: pull_zone(bb, w) for k, w in ZONES.items()}
        with open(zcache, "w") as fh:
            json.dump(zones, fh)
    covered = MappedArea(panels).inside_many([r["location.lon"] for r in recs], [r["location.lat"] for r in recs])
    mapped = [r for r, c in zip(recs, covered) if c]
    for r in recs:
        for k in FIELDS:
            r.pop(k, None)
    for r in mapped:
        r["parcel.flood_zones_checked"] = True
    counts = {k: 0 for k in ZONES}
    for key, polys in zones.items():
        idx = FloodIndex(polys)
        if idx.union is None:
            continue
        for s in range(0, len(mapped), 20000):
            part = mapped[s:s + 20000]
            fracs = idx.fractions_many([(r.get("rings"), r["location.lon"], r["location.lat"],
                                         r.get("parcel.gross_acres"), r.get("parcel.part_rings")) for r in part])
            for r, fr in zip(part, fracs):
                if fr:
                    r[FIELD[key]] = fr
                    counts[key] += 1
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": len(recs), "mapped": len(mapped), "unmapped": len(recs) - len(mapped),
            "polygons": {k: len(v) for k, v in zones.items()}, "touched": counts}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    t0 = time.time()
    try:
        r = run(os.path.join(a.cad_dir, f"{a.county}.json"), a.cad_dir, a.dry_run)
    except SystemExit as e:
        print(f"{a.county}: {e}"); return
    print(f"{a.county:16s} {r['parcels']:9,d} parcels  mapped {r['mapped']:9,d}  unmapped {r['unmapped']:7,d}  "
          f"polygons {r['polygons']}  touched {r['touched']}  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})",
          flush=True)


if __name__ == "__main__":
    main()
