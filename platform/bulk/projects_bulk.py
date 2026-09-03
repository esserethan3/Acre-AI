#!/usr/bin/env python3
"""
projects_bulk — how close is each parcel to a funded TxDOT project, and which?

    python3 platform/bulk/projects_bulk.py --county Wise [--dry-run]
    python3 platform/bulk/projects_bulk.py --all

Source: TxDOT Projects (ArcGIS feature service; ~19,000 project lines with
phase, type of work, estimated let date and construction cost). Pulled once
statewide into cad_local/.txdot_projects.json, then measured per county with
the same vectorised segment search as highway_bulk.

Written per parcel:
    parcel.txdot_project_m      metres to the nearest project line within FAR_M
    parcel.txdot_project        "SH 114 · Widen Non-Freeway · Construction underway
                                or begins soon · let 2027-03 · $48.2M"
    parcel.txdot_project_phase  the PT_PHASE text, so a screen can keep only
                                projects that are funded and near-term

WHAT COUNTS. Every phase is kept, because "Planning, 10+ years" on a corridor
is itself a signal to a land banker; the phase field lets the consumer
choose. Preventive maintenance projects are real projects and are NOT
filtered here either — a seal coat is not growth, and a consumer that wants
growth should read TYPE_OF_WORK. The pass measures; it does not judge.
"""
from __future__ import annotations
import argparse, datetime, glob, json, math, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from highway_bulk import Index                                     # noqa: E402

URL = ("https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/"
       "TxDOT_Projects/FeatureServer/0/query")
FIELDS = "PROJECT_ID,HIGHWAY_NUMBER,COUNTY_NAME,TYPE_OF_WORK,PT_PHASE,PROJ_ESTMTD_LET_D,ACTUAL_LET_DATE,EST_CONSTRUCTION_COST,FREIGHT,ENERGY"
PAGE = 2000
FAR_M = 16000.0                    # ten miles
_CA = "/root/.ccr/ca-bundle.crt"


def _get(params: dict) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-projects)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 2:
                return None
            time.sleep(3)
    return None


def pull_all() -> list:
    """[{props..., 'paths': [[[lon,lat],...], ...]}, ...] statewide."""
    out, offset = [], 0
    while True:
        d = _get({"where": "1=1", "outFields": FIELDS, "returnGeometry": "true", "outSR": "4326",
                  "maxAllowableOffset": "0.0003", "geometryPrecision": "5",
                  "resultOffset": offset, "resultRecordCount": PAGE, "f": "json",
                  "orderByFields": "OBJECTID"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"TxDOT Projects unreachable at offset {offset}")
        for f in feats:
            a = f.get("attributes") or {}
            paths = [p for p in (f.get("geometry") or {}).get("paths", []) if len(p) >= 2]
            if paths:
                a["paths"] = paths
                out.append(a)
        if len(feats) < PAGE:
            return out
        offset += PAGE


def label(a: dict) -> str:
    let = a.get("ACTUAL_LET_DATE") or a.get("PROJ_ESTMTD_LET_D")
    when = ""
    if let:
        try:
            when = datetime.datetime.utcfromtimestamp(int(let) / 1000).strftime("%Y-%m")
        except Exception:
            when = ""
    cost = a.get("EST_CONSTRUCTION_COST")
    cost_s = f"${cost/1e6:,.1f}M" if isinstance(cost, (int, float)) and cost else ""
    parts = [str(a.get("HIGHWAY_NUMBER") or "").strip(), str(a.get("TYPE_OF_WORK") or "").strip(),
             str(a.get("PT_PHASE") or "").strip(), f"let {when}" if when else "", cost_s]
    return " · ".join(p for p in parts if p)


def load_projects(cad_dir: str) -> list:
    cache = os.path.join(cad_dir, ".txdot_projects.json")
    if os.path.exists(cache):
        with open(cache) as fh:
            return json.load(fh)
    projs = pull_all()
    with open(cache, "w") as fh:
        json.dump(projs, fh, separators=(",", ":"))
    return projs


def run(path: str, projs: list, dry: bool = False) -> dict:
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        return {"parcels": 0, "near": 0}
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    pad = FAR_M / 100000.0
    bb = (min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad)
    segs = []
    for i, a in enumerate(projs):
        for p in a["paths"]:
            xs = [q[0] for q in p]; ys = [q[1] for q in p]
            if max(xs) < bb[0] or min(xs) > bb[2] or max(ys) < bb[1] or min(ys) > bb[3]:
                continue
            segs.append((str(i), "", p))            # HSYS slot carries the project index
    idx = Index(segs, sum(lats) / len(lats))
    idx_far = FAR_M
    hits = idx.nearest_many(lons, lats)
    near = 0
    for rec, hit in zip(recs, hits):
        if hit is None or hit[0] > idx_far:
            for k in ("parcel.txdot_project_m", "parcel.txdot_project", "parcel.txdot_project_phase"):
                rec.pop(k, None)
            continue
        a = projs[int(hit[1])]
        rec["parcel.txdot_project_m"] = round(hit[0], 1)
        rec["parcel.txdot_project"] = label(a)
        # The phase is inside the label already; a second copy on 12 million
        # records is 540 MB of disk for nothing.
        rec.pop("parcel.txdot_project_phase", None)
        near += 1
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    return {"parcels": len(recs), "near": near, "segments": len(segs)}


_OWN_FIELDS = ('parcel.txdot_project', 'parcel.txdot_project_m', 'parcel.txdot_project_phase')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.txdot_project', 'parcel.txdot_project_m', 'parcel.txdot_project_phase')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    projs = load_projects(a.cad_dir)
    print(f"{len(projs):,} TxDOT projects loaded")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, projs, a.dry_run)
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  within 10 mi of a project {r['near']:9,d}  "
              f"({r.get('segments',0):,} project segments, {time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()
