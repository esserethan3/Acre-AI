#!/usr/bin/env python3
"""
streams_bulk — the nearest mapped stream under every parcel, from the USGS
National Hydrography Dataset.
    python3 platform/bulk/streams_bulk.py --county Llano
    python3 platform/bulk/streams_bulk.py --all
Pulls the county's NHD flowlines once — StreamRiver reaches, perennial,
intermittent and ephemeral, and the named artificial paths that carry a river
through its own polygon — into cad_local/.streams_<County>.json, then one tree
query measures every parcel centroid. Stamps:
    parcel.stream_checked_m   FAR_M, on every parcel the pass measured
    parcel.stream_m           metres from the centroid to the nearest reach
    parcel.stream_name        its GNIS name; absent on an unnamed draw
    parcel.stream_kind        perennial / intermittent / ephemeral
    parcel.perennial_m        the nearest PERENNIAL reach, when the nearest
    parcel.perennial_name     reach is not itself perennial (within FAR_M)
An NHD centreline is a 1:24,000 line, not a survey, and a creek is a
floodplain and a drainage setback as much as an amenity — the sentence
rendered from these fields says both. Public domain (USGS, The National Map).
"""
from __future__ import annotations
import argparse, glob, json, os, ssl, sys, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402
from highway_bulk import Index                                     # noqa: E402

NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/6"     # Flowline - Large Scale
PAGE = 2000                 # the layer's maxRecordCount
FAR_M = 5000.0              # past 5 km "nearest stream" is the county-box edge, not a fact
KIND = {46006: "perennial", 55800: "perennial", 46003: "intermittent", 46007: "ephemeral"}
WHERE = "fcode IN (" + ",".join(str(k) for k in KIND) + ")"
FIELDS = ("parcel.stream_checked_m", "parcel.stream_m", "parcel.stream_name", "parcel.stream_kind",
          "parcel.perennial_m", "parcel.perennial_name")
_CA = "/root/.ccr/ca-bundle.crt"


def _get(params: dict, timeout: int = 180, retries: int = 5) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{NHD}/query?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-streams)"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            if "error" not in d:
                return d
        except Exception:
            pass
        if attempt < retries - 1:
            time.sleep(min(30, 3 * 2 ** attempt))
    return None


def reach(kind: str | None, name: str | None, fcode) -> tuple | None:
    """(kind, name) for a flowline worth measuring, or None: an unnamed
    artificial path is the centreline of a stock pond and says nothing."""
    k = KIND.get(fcode)
    if not k:
        return None
    nm = (name or "").strip()
    if fcode == 55800 and not nm:
        return None
    return k, nm


def pull(bb: tuple) -> list:
    """[(kind, name, path), ...] for every NHD reach touching the box."""
    xmin, ymin, xmax, ymax = bb
    out, offset = [], 0
    while True:
        d = _get({"geometry": f"{xmin:.5f},{ymin:.5f},{xmax:.5f},{ymax:.5f}",
                  "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                  "spatialRel": "esriSpatialRelIntersects", "where": WHERE,
                  "outFields": "gnis_name,fcode", "orderByFields": "OBJECTID",
                  "returnGeometry": "true", "outSR": "4326",
                  "maxAllowableOffset": "0.0001", "geometryPrecision": "6",
                  "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"USGS NHD service unreachable at offset {offset} — aborting rather than "
                             f"measuring against half a drainage")
        for f in feats:
            a = f.get("attributes") or {}
            r = reach(None, a.get("gnis_name"), a.get("fcode"))
            if not r:
                continue
            for path in (f.get("geometry") or {}).get("paths", []):
                if len(path) >= 2:
                    out.append((r[0], r[1], path))
        if len(feats) < PAGE and not d.get("exceededTransferLimit"):
            return out
        offset += len(feats)


def run(path: str, cad_dir: str, dry: bool = False) -> dict:
    county = os.path.basename(path)[:-5]
    data, st = cadio.read(path)
    cache = os.path.join(cad_dir, f".streams_{county}.json")
    if os.path.exists(cache):
        with open(cache) as fh:
            segs = [tuple(s) for s in json.load(fh)]
    else:
        segs = pull(county_bbox(data))
        with open(cache, "w") as fh:
            json.dump(segs, fh)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = sum(lats) / len(lats)
    hits = Index(segs, lat0).nearest_many(lons, lats)            # (metres, kind, name)
    per = [s for s in segs if s[0] == "perennial"]
    hits_p = Index(per, lat0).nearest_many(lons, lats) if per else [None] * len(recs)
    far = near = perennial = 0
    vals = []
    for rec, h, hp in zip(recs, hits, hits_p):
        for k in FIELDS:
            rec.pop(k, None)
        rec["parcel.stream_checked_m"] = FAR_M
        if h is None or h[0] > FAR_M:
            far += 1
            continue
        d, kind, name = h
        rec["parcel.stream_m"] = round(d, 1)
        rec["parcel.stream_kind"] = kind
        if name:
            rec["parcel.stream_name"] = name
        vals.append(d)
        if d <= 100:
            near += 1
        if kind == "perennial":
            perennial += 1
        elif hp is not None and hp[0] <= FAR_M:
            rec["parcel.perennial_m"] = round(hp[0], 1)
            if hp[2]:
                rec["parcel.perennial_name"] = hp[2]
    if not dry:
        cadio.write(path, data, st)
    vals.sort()
    return {"parcels": len(recs), "segments": len(segs), "perennial_segments": len(per), "measured": len(vals),
            "far": far, "within_100m": near, "perennial_nearest": perennial,
            "median_m": vals[len(vals) // 2] if vals else None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.cad_dir, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  {r['segments']:7,d} reaches "
              f"({r['perennial_segments']:6,d} perennial)  measured {r['measured']:9,d}  none within 5 km {r['far']:6,d}  "
              f"within 100 m {r['within_100m']:8,d}  perennial nearest {r['perennial_nearest']:8,d}  "
              f"median {r['median_m'] or 0:5,.0f} m  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()
