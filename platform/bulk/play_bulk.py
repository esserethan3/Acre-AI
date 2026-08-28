#!/usr/bin/env python3
"""
play_bulk — which oil & gas play does each parcel sit over?

    python3 platform/bulk/play_bulk.py --counties        # county membership report
    python3 platform/bulk/play_bulk.py --county Reeves   # tag one county's parcels

SOURCE. The EIA's own published play extents, as an ArcGIS feature service:
TightOil_ShaleGas_Plays_Lower48_EIA. 50 polygons for the lower 48, carrying
Shale_play, Basin, Lithology and Age_shale. Using the agency's boundary rather
than a county list from memory matters — "which counties are in the Permian" has
no single answer, and a hand-written list cannot be checked. A polygon can.

TEN TEXAS-RELEVANT PLAYS, and note they OVERLAP by design: the Permian is
stacked, so one Midland County section sits over Spraberry AND Wolfcamp-Midland,
and that stacking is the whole reason the acreage is valuable. Membership is
therefore a LIST per parcel, never a single label.

WHAT IS MISSING FROM THIS SOURCE. Austin Chalk is not in it. EIA's taxonomy is
tight oil and shale gas; the Chalk is a tight CARBONATE and is excluded, as is
the conventional Permian section (San Andres, Yates, Clear Fork) that still
produces heavily. So "not in a play" here does NOT mean "no oil" — Howard County
has 18,285 wellbores. This layer answers where the named unconventional plays
are, and nothing more.
"""

from __future__ import annotations
import argparse, glob, json, os, ssl, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

from landingest import _inside_any                                # noqa: E402

URL = ("https://services7.arcgis.com/FGr1D95XCGALKXqM/arcgis/rest/services/"
       "TightOil_ShaleGas_Plays_Lower48_EIA/FeatureServer/0/query")
_CA = "/root/.ccr/ca-bundle.crt"
CACHE = os.path.join(ROOT, "cad_local", ".plays_eia.json")

# Texas bbox — the service covers the lower 48 and we want the state's plays.
TX_BBOX = (-107.0, 25.5, -93.0, 36.8)


def _get(params: dict) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-play)"})
    with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def plays() -> list[dict]:
    """Play polygons over Texas: [{name, basin, lithology, age, rings}]."""
    if os.path.exists(CACHE):
        with open(CACHE) as fh:
            return json.load(fh)
    xmin, ymin, xmax, ymax = TX_BBOX
    d = _get({"geometry": f"{xmin},{ymin},{xmax},{ymax}",
              "geometryType": "esriGeometryEnvelope", "inSR": "4326",
              "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
              "outFields": "Shale_play,Basin,Lithology,Age_shale",
              "returnGeometry": "true", "outSR": "4326",
              "geometryPrecision": "5", "f": "json"})
    out = []
    for f in (d or {}).get("features", []):
        rings = (f.get("geometry") or {}).get("rings")
        a = f.get("attributes") or {}
        if rings:
            out.append({"name": a.get("Shale_play"), "basin": a.get("Basin"),
                        "lithology": a.get("Lithology"), "age": a.get("Age_shale"),
                        "rings": rings})
    with open(CACHE, "w") as fh:
        json.dump(out, fh)
    return out


def _bbox(rings):
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    return min(xs), min(ys), max(xs), max(ys)


def over(lon: float, lat: float, ps: list[dict]) -> list[str]:
    """Every play whose polygon contains this point. Plays OVERLAP — the
    Permian is stacked — so this is a list and the stacking is the point."""
    hit = []
    for p in ps:
        x0, y0, x1, y1 = p["_bb"]
        if x0 <= lon <= x1 and y0 <= lat <= y1 and _inside_any(lon, lat, [p["rings"]]):
            hit.append(p["name"])
    return hit


# Play boundaries are regional features drawn at basin scale, so two parcels a
# few hundred metres apart are inside or outside together except on the edge
# itself. Without this, tagging Tarrant's 689,838 parcels means 689,838 x 17
# polygon tests. Same reasoning, same cell size, as overlay_bulk and
# isopach_bulk — kept consistent so there is one number to argue about.
MEMO_CELL = 0.003          # ~330 m


def over_memo(lon: float, lat: float, ps: list, memo: dict) -> list:
    key = (round(lat / MEMO_CELL), round(lon / MEMO_CELL))
    if key not in memo:
        memo[key] = over(lon, lat, ps)
    return memo[key]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--counties", action="store_true",
                    help="report which counties touch which plays, and stop")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    ps = plays()
    for p in ps:
        p["_bb"] = _bbox(p["rings"])
    print(f"{len(ps)} EIA play polygons over Texas: "
          f"{', '.join(sorted({p['name'] for p in ps}))}\n")

    if args.counties:
        rows = []
        for path in sorted(glob.glob(os.path.join(args.cad_dir, "*.json"))):
            b = os.path.basename(path)
            if b.count(".") != 1 or b.startswith("."):
                continue
            county = b[:-5]
            try:
                with open(path) as fh:
                    d = json.load(fh)
            except Exception:
                continue
            recs = [r for r in d.values() if isinstance(r, dict)
                    and r.get("location.lat") is not None]
            if not recs:
                continue
            # sample rather than test every parcel: membership is a county-level
            # question and a 400-point sample resolves it to well under a percent
            step = max(1, len(recs) // 400)
            seen: dict[str, int] = {}
            n = 0
            for rec in recs[::step]:
                n += 1
                for nm in over(rec["location.lon"], rec["location.lat"], ps):
                    seen[nm] = seen.get(nm, 0) + 1
            if seen:
                rows.append((county, len(recs), n,
                             sorted(seen.items(), key=lambda kv: -kv[1])))
        rows.sort()
        print(f"{len(rows)} Texas counties intersect an EIA play\n")
        print(f"{'county':<16}{'parcels':>10}  plays (share of sampled parcels)")
        for county, tot, n, hits in rows:
            lab = ", ".join(f"{k} {v/n:.0%}" for k, v in hits)
            print(f"{county:<16}{tot:>10,}  {lab}")
        return

    if not args.county:
        sys.exit("--county <name> or --counties")
    path = os.path.join(args.cad_dir, f"{args.county}.json")
    data, _stamp = cadio.read(path)
    n = tagged = 0
    memo: dict = {}
    for rec in data.values():
        if not isinstance(rec, dict) or rec.get("location.lat") is None:
            continue
        n += 1
        hit = over_memo(rec["location.lon"], rec["location.lat"], ps, memo)
        if hit:
            rec["parcel.plays"] = hit
            tagged += 1
        else:
            rec.pop("parcel.plays", None)
    cadio.write(path, data, _stamp)
    print(f"{args.county}: {tagged:,} of {n:,} parcels sit over a named play "
          f"({len(memo):,} distinct cells)")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
