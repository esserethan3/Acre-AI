"""Re-read RRC's public viewer at each golden parcel, apart from the builder: envelope queries on layers 4 (Injection/
Disposal) and 3 (Commercial Disposal), distances measured here. Prints, per parcel: nearest layer-4 API and metres,
counts within 1 and 2 mi, nearest layer-3 API and miles. No names are read (only OBJECTID, API, geometry).

Since 2026-12-13 the row's map clause is written as the row gives it and held to the row text the golden file keeps
(qa_common); before, the reader printed what it measured and a person compared it. The clause's rule, as disposal.py
states it: every point of either layer less than 5 mi from the centroid; a well is its API number, counted once
within a mile or two by its nearest point; the nearest point names the clause, a well mapped on both layers at one
spot being the commercial facility it is; and the nearest commercial point follows where it is not the nearest.

    python3 platform/qa/viewer_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
import json, math, os, sys, time, urllib.parse, urllib.request
from pyproj import Geod as _Geod  # distances on the GRS80 ellipsoid, as the platform measures (round 7, step 62)
_GEOD = _Geod(ellps="GRS80")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

BASE = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{layer}/query"
MILE = 1609.344
ROW = "disposal_wells"
REACH_MI = 5


def hav(lat1, lon1, lat2, lon2):
    return _GEOD.inv(lon1, lat1, lon2, lat2)[2]     # metres along the GRS80 ellipsoid


def envelope(layer, lat, lon, miles):
    dlat = miles * MILE / 111_320.0
    dlon = dlat / math.cos(math.radians(lat))
    feats, offset = [], 0
    while True:
        q = {"where": "1=1", "geometry": f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat}", "geometryType": "esriGeometryEnvelope",
             "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "outFields": "OBJECTID,API", "returnGeometry": "true",
             "outSR": "4326", "orderByFields": "OBJECTID", "resultOffset": str(offset), "resultRecordCount": "1000", "f": "json"}
        url = BASE.format(layer=layer) + "?" + urllib.parse.urlencode(q)
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ACRE AI golden check"}), timeout=120) as r:
                    d = json.loads(r.read().decode())
                break
            except OSError as e:
                if getattr(e, "code", None) in (403, 407):           # a refusal is never retried (round 6's network rule)
                    raise SystemExit(f"refused ({getattr(e, 'code', None)}), not retried: {url[:200]}")
                print("retry", e, file=sys.stderr); time.sleep(3 * (attempt + 1))
        if "error" in d:
            raise SystemExit(d["error"])
        page = d.get("features") or []
        feats += page
        if not d.get("exceededTransferLimit") or not page:
            return feats
        offset += len(page)


def _dist(m):
    """Metres under a kilometre, miles to a tenth beyond, as the row writes a distance."""
    return ("under a metre" if m < 1 else f"{m:,.0f} m") if m < 1000 else f"{m / MILE:,.1f} mi"


def _api(a):
    return f"42-{a[:3]}-{a[3:]}" if len(a) == 8 and a.isdigit() else a


def phrases(l4, l3, county=None):
    """The row's map clause as the two layers give it ([(metres, API)] each): the clause, then the clause from the
    row's first word to its source note."""
    named = county and str(county).upper() != "NONE"
    where = " of the centroid" + (f" in {county} County" if named else "")
    pts = [(d, a, False) for d, a in l4 if d < REACH_MI * MILE] + [(d, a, True) for d, a in l3 if d < REACH_MI * MILE]
    if not pts:
        said = f"no RRC-mapped injection or disposal well point within {REACH_MI} mi{where}"
        return [said, f"disposal wells: {said} (RRC public viewer"]
    d0, a0, commercial = min(pts, key=lambda q: (q[0], q[1], not q[2]))
    n1 = len({a or d for d, a, _c in pts if d < MILE})          # wells by API number; a point with none is its own
    n2 = len({a or d for d, a, _c in pts if d < 2 * MILE})
    counts = (f"{n1} well{'s' if n1 != 1 else ''} within 1 mi, {n2} within 2 mi" if n1 else
              f"{n2} well{'s' if n2 != 1 else ''} within 2 mi, none within 1 mi" if n2 else "none within 2 mi")
    kind = "commercial disposal facility" if commercial else "injection/disposal well"
    said = f"nearest RRC-mapped {kind} point {_dist(round(d0, 1))}{where} (API {_api(a0)}; {counts})"
    com = min((q for q in pts if q[2]), default=None)
    if com is not None and not commercial:
        said += f"; nearest commercial disposal facility point {_dist(round(com[0], 1))}"
    return [said, f"disposal wells: {said} (RRC public viewer"]


def main():
    parcels = qa.parcels(sys.argv[1])
    results = []
    for name, p in parcels.items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        res = {}
        for layer, miles in ((4, 5.2), (3, 15.0)):
            pts = []
            for f in envelope(layer, lat, lon, miles):
                g = f.get("geometry") or {}
                if "x" not in g:
                    continue
                pts.append((hav(lat, lon, g["y"], g["x"]), str(f["attributes"].get("API") or "")))
            pts.sort()
            res[f"pts{layer}"] = pts
            res[layer] = {"n": len(pts), "nearest": pts[0] if pts else None,
                          "within_1mi": sum(1 for d, _ in pts if d < MILE), "within_2mi": sum(1 for d, _ in pts if d < 2 * MILE),
                          "within_5mi": sum(1 for d, _ in pts if d < 5 * MILE),
                          "edge_2mi": [round(d / MILE, 4) for d, _ in pts if 1.98 * MILE <= d <= 2.02 * MILE], "_pts": pts}
        both = {}
        for layer in (4, 3):
            for f in res[layer].pop("_pts"):
                both.setdefault(f[1], f[0])
                both[f[1]] = min(both[f[1]], f[0])
        res["wells_1mi"] = sum(1 for d in both.values() if d < MILE)
        res["wells_2mi"] = sum(1 for d in both.values() if d < 2 * MILE)
        res["edge_wells"] = sorted(round(d / MILE, 4) for d in both.values() if 1.98 * MILE <= d <= 2.02 * MILE or 0.98 * MILE <= d <= 1.02 * MILE)
        ph = phrases(res.pop("pts4"), res.pop("pts3"), p["record"].get("parcel.county"))
        results.append({**qa.compare(name, ROW, (p.get("lines") or {}).get(ROW), ph), "read": res})
        n4, n3 = res[4], res[3]
        print(f"{name}: L4 nearest {n4['nearest'][1] if n4['nearest'] else None} at {round(n4['nearest'][0]) if n4['nearest'] else None} m; "
              f"<1mi {n4['within_1mi']}, <2mi {n4['within_2mi']}, <5mi {n4['within_5mi']}, near-2mi {n4['edge_2mi']}; "
              f"L3 nearest {n3['nearest'][1] if n3['nearest'] else None} at {round(n3['nearest'][0] / MILE, 3) if n3['nearest'] else None} mi; "
              f"wells (by API, both layers) <1mi {res['wells_1mi']}, <2mi {res['wells_2mi']}, near a ring {res['edge_wells']}")
    qa.report(results, sys.argv[2])


if __name__ == "__main__":
    main()
