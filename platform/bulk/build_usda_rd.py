#!/usr/bin/env python3
"""
build_usda_rd — USDA Rural Development's INELIGIBLE areas for its single- and
multi-family housing programs (Rural Housing Service SFH/MFH), for the area
around Texas, read once from the public map service behind USDA's own
eligibility site (eligibility.sc.egov.usda.gov links the Experience app whose
web map draws this service):

    python3 platform/bulk/build_usda_rd.py

    data/incentives/usda_rd_housing_tx.json.gz
        {"meta": …, "areas": [{"bbox": [xmin, ymin, xmax, ymax], "rings": [[[lon, lat], …], …], "effective": "YYYY-MM-DD"}, …]}

WHAT THE MAP SAYS. USDA publishes where its rural housing programs do NOT
reach; everything outside those polygons is, by location, eligible. A parcel
whose centroid falls outside every ineligible polygon is in an area USDA's map
designates eligible for property location — which is not eligibility for a
loan: household income limits, the program's other tests and the lookup on the
day of application decide, and USDA says the layer "changes often". A centroid
inside a polygon is in an ineligible area. Near a polygon edge the answer is
reported as near the edge, to be confirmed in USDA's lookup.

The service's state fields are blank for this layer, so the features are
selected by a Texas envelope, not by a state code. Its EFFECTIVE_DATE goes in
each area and the meta; the retrieval date in the meta.

Terms: USDA Rural Development public map service (U.S. government work);
USDA's eligibility site is the authority for a determination.
"""
from __future__ import annotations
import datetime, gzip, hashlib, json, os, ssl, time, urllib.parse, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "incentives", "usda_rd_housing_tx.json.gz")
LAYER = "https://rdgdwe.sc.egov.usda.gov/arcgis/rest/services/Eligibility/Eligibility/MapServer/4"
SITE = "https://eligibility.sc.egov.usda.gov/eligibility/welcomeAction.do"
APP = "https://experience.arcgis.com/experience/3c2f6c9581bb4f06a4ab68df8f34b0be"
TX_BOX = {"xmin": -106.65, "ymin": 25.84, "xmax": -93.51, "ymax": 36.5, "spatialReference": {"wkid": 4326}}
_CA = "/root/.ccr/ca-bundle.crt"


def _get(params: dict) -> bytes:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    q = LAYER + "/query?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": "Mozilla/5.0 (acre-usda)"}), timeout=600, context=ctx) as r:
                b = r.read()
            if b'"error"' in b[:200]:
                raise OSError(b[:200].decode("utf-8", "replace"))
            return b
        except OSError as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"{LAYER}: {last}")


def main() -> None:
    sel = {"where": "1=1", "geometry": json.dumps(TX_BOX), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
           "spatialRel": "esriSpatialRelIntersects"}
    n = json.loads(_get({**sel, "returnCountOnly": "true", "f": "json"})).get("count")
    blob = _get({**sel, "outFields": "OBJECTID,EFFECTIVE_DATE", "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5, "f": "json"})
    d = json.loads(blob)
    if d.get("exceededTransferLimit") or not n or len(d.get("features") or []) != n:
        raise SystemExit(f"incomplete pull ({len(d.get('features') or [])} of {n}); the old store is kept")
    areas, dates = [], set()
    for f in d["features"]:
        rings = (f.get("geometry") or {}).get("rings") or []
        if not rings:
            continue
        xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
        eff = f["attributes"].get("EFFECTIVE_DATE")
        eff = datetime.datetime.fromtimestamp(eff / 1000, datetime.timezone.utc).date().isoformat() if eff else None
        dates.add(eff)
        areas.append({"bbox": [min(xs), min(ys), max(xs), max(ys)], "rings": rings, "effective": eff})
    meta = {"source": "USDA Rural Development — Rural Housing Service single- and multi-family housing INELIGIBLE areas (map service layer 'RHS SFH MFH')",
            "layer": LAYER, "site": SITE, "app": APP, "retrieved": date.today().isoformat(), "effective_dates": sorted(x for x in dates if x),
            "selection": "features intersecting a Texas envelope (the layer's state fields are blank)", "bytes": len(blob),
            "sha256": hashlib.sha256(blob).hexdigest(), "counts": {"areas": len(areas), "vertices": sum(len(r) for a in areas for r in a["rings"])},
            "meaning": "outside every polygon = a location USDA's map designates eligible for its rural housing programs; inside = ineligible area. "
                       "Property location only — household income limits and USDA's own lookup at application decide",
            "terms": "USDA public map service (U.S. government work); USDA's eligibility site is the authority"}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump({"meta": meta, "areas": areas}, fh, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"USDA RD housing ineligible areas → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.2f} MB): "
          f"{len(areas)} areas, {meta['counts']['vertices']:,} vertices, effective {', '.join(meta['effective_dates'])}")


if __name__ == "__main__":
    main()
