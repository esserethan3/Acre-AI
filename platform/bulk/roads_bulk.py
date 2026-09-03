#!/usr/bin/env python3
"""
roads_bulk — the nearest mapped public road under every parcel.
    python3 platform/bulk/roads_bulk.py --county Llano
    python3 platform/bulk/roads_bulk.py --all
Every segment of the TxDOT Roadway Inventory touching the county box — county
roads and local streets included, not only the state system highway_bulk
measures — is cached once per county in cad_local/.roadnet_<County>.json, then
one tree query measures every parcel centroid. Stamps:
    parcel.road_checked_m     FAR_M, on every parcel the pass measured
    parcel.nearest_road_m     metres from the centroid to the nearest centreline
    parcel.nearest_road       its name — "County Road 131", "FM 1980", "Iroquois Dr"
    parcel.nearest_road_sys   TxDOT's system code: CR county road, LS local
                              street, FM/RM farm/ranch-to-market, the state codes
WHAT THIS IS NOT. A centroid-to-centreline distance is not frontage and not
legal access: a parcel 40 m from a county road may sit behind a neighbour with
no recorded easement. NO_LEGAL_ACCESS stays UNKNOWN in the vet whatever this
says. What it can do is warn: a centroid two kilometres from any mapped public
road is very probably landlocked, and that is worth saying before the drive
out. (access_bulk measured the same thing for a few counties' value leads from
the 2023 snapshot; this is the statewide pass on the current layer.)
"""
from __future__ import annotations
import argparse, glob, json, math, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402
from highway_bulk import _get, Index, pretty, PAGE                 # noqa: E402

FAR_M = 5000.0              # beyond this "nearest road" is the county-box edge, not a fact
FIELDS = ("parcel.road_checked_m", "parcel.nearest_road_m", "parcel.nearest_road", "parcel.nearest_road_sys")
# TxDOT's highway-system codes, as the inventory carries them.
ROAD_SYS = {
    "CR": "county road", "LS": "local street",
    "FM": "farm-to-market road", "RM": "ranch-to-market road", "FS": "farm-to-market spur",
    "RS": "ranch-to-market spur", "PR": "park road", "RE": "recreational road", "RP": "recreational road spur",
    "IH": "interstate", "US": "US highway", "UA": "US highway alternate", "UP": "US highway spur",
    "SH": "state highway", "SA": "state highway alternate", "SL": "state loop", "SS": "state spur",
    "BI": "business interstate", "BU": "business US highway", "BS": "business state highway",
    "BF": "business FM road", "TL": "toll road", "FD": "federal road", "PV": "private road",
}
_KEEP_UPPER = {"N", "S", "E", "W", "NE", "NW", "SE", "SW", "US", "FM", "RM", "CR", "IH", "SH", "SL", "SS",
               "PR", "RR", "I", "II", "III", "IV", "TX"}


def pretty_street(name: str | None) -> str | None:
    """'COUNTY ROAD 131 ' -> 'County Road 131'; 'N WIRTZ DAM RD' -> 'N Wirtz Dam Rd'."""
    if not name or not str(name).strip():
        return None
    out = []
    for w in str(name).split():
        u = w.upper()
        if u in _KEEP_UPPER or any(c.isdigit() for c in u):
            out.append(u)
        else:
            out.append("-".join(p[:1].upper() + p[1:].lower() for p in u.split("-")))
    return " ".join(out)


def road_name(hsys: str | None, hwy: str | None, street: str | None) -> str:
    """The name a sign would carry: the route where there is one ('FM 1980'),
    else the street name, else the system class alone."""
    if hwy and str(hwy).strip():
        return pretty(str(hwy), str(hsys or ""))
    return pretty_street(street) or ROAD_SYS.get(str(hsys or ""), "road")


TILE_DEG = 0.25             # a county box is pulled in tiles this wide: the service sorts every
                            # matching segment before paging, and Dallas's whole box times out at page one


def tiles(bb: tuple, size: float = TILE_DEG) -> list:
    """The county box cut into tiles no wider than size, in degrees."""
    xmin, ymin, xmax, ymax = bb
    nx = max(1, math.ceil((xmax - xmin) / size)); ny = max(1, math.ceil((ymax - ymin) / size))
    dx, dy = (xmax - xmin) / nx, (ymax - ymin) / ny
    return [(xmin + i * dx, ymin + j * dy, xmin + (i + 1) * dx, ymin + (j + 1) * dy) for i in range(nx) for j in range(ny)]


def pull(bb: tuple) -> list:
    """[(HSYS, name, path), ...] for every public road segment touching the box,
    pulled tile by tile and de-duplicated by OBJECTID (a segment crossing a
    tile edge is returned by both tiles)."""
    out, seen = [], set()
    for xmin, ymin, xmax, ymax in tiles(bb):
        offset = 0
        while True:
            d = _get({"geometry": f"{xmin:.5f},{ymin:.5f},{xmax:.5f},{ymax:.5f}",
                      "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                      "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                      "outFields": "OBJECTID,HSYS,HWY,STE_NAM", "orderByFields": "OBJECTID",
                      "returnGeometry": "true", "outSR": "4326",
                      "maxAllowableOffset": "0.0002", "geometryPrecision": "6",
                      "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"})
            feats = (d or {}).get("features")
            if feats is None:
                raise SystemExit(f"TxDOT roadway inventory unreachable at offset {offset} of tile "
                                 f"{xmin:.2f},{ymin:.2f} — aborting rather than measuring against half a network")
            for f in feats:
                a = f.get("attributes") or {}
                oid = a.get("OBJECTID")
                if oid in seen:
                    continue
                seen.add(oid)
                hsys = str(a.get("HSYS") or "")
                name = road_name(hsys, a.get("HWY"), a.get("STE_NAM"))
                for path in (f.get("geometry") or {}).get("paths", []):
                    if len(path) >= 2:
                        out.append((hsys, name, path))
            if len(feats) < PAGE and not d.get("exceededTransferLimit"):
                break
            offset += len(feats)
    return out


def run(path: str, cad_dir: str, dry: bool = False) -> dict:
    county = os.path.basename(path)[:-5]
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    cache = os.path.join(cad_dir, f".roadnet_{county}.json")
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
    hits = Index(segs, lat0).nearest_many(lons, lats)       # the highway tree, over every road
    far, vals, by_sys = 0, [], {}
    for rec, hit in zip(recs, hits):
        for k in FIELDS:
            rec.pop(k, None)
        rec["parcel.road_checked_m"] = FAR_M
        if hit is None or hit[0] > FAR_M:
            far += 1
            continue
        d, hsys, name = hit
        rec["parcel.nearest_road_m"] = round(d, 1)
        rec["parcel.nearest_road"] = name
        if hsys:
            rec["parcel.nearest_road_sys"] = hsys
            by_sys[hsys] = by_sys.get(hsys, 0) + 1
        vals.append(d)
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    vals.sort()
    return {"parcels": len(recs), "segments": len(segs), "measured": len(vals), "far": far,
            "over_400": sum(1 for v in vals if v > 400), "over_1km": sum(1 for v in vals if v > 1000),
            "median_m": vals[len(vals) // 2] if vals else None,
            "by_sys": dict(sorted(by_sys.items(), key=lambda kv: -kv[1])[:5])}


_OWN_FIELDS = ('parcel.nearest_road', 'parcel.nearest_road_m', 'parcel.nearest_road_sys', 'parcel.road_checked_m')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.nearest_road', 'parcel.nearest_road_m', 'parcel.nearest_road_sys', 'parcel.road_checked_m')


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
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  {r['segments']:7,d} road segs  "
              f"measured {r['measured']:9,d}  none within 5 km {r['far']:6,d}  over 400 m {r['over_400']:8,d}  "
              f"over 1 km {r['over_1km']:7,d}  median {r['median_m'] or 0:5,.0f} m  {r['by_sys']}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()
