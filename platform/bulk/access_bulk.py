#!/usr/bin/env python3
"""
access_bulk — how far is each lead from a mapped public road?

    python3 platform/bulk/access_bulk.py --county Llano --leads

WHAT THIS IS NOT. It is not road frontage, and it must never be mistaken for
it. Frontage requires the parcel BOUNDARY, and StratMap gives this pipeline a
centroid and an acreage — nothing more. So NO_LEGAL_ACCESS stays UNKNOWN in
the vet no matter what this measures. Nothing here can make that gate pass.

WHAT IT IS. The straight-line distance from the parcel centroid to the nearest
segment of TxDOT's 2023 Roadway Inventory. A parcel whose centroid sits two
kilometres from any mapped road is very probably landlocked, and that is worth
saying out loud to a buyer before they drive out. A parcel sitting on a road is
NOT thereby proven accessible — it may still lack a recorded easement across
the frontage — which is exactly why this only ever adds doubt, never removes
it.

WHY THIS LAYER. It carries local streets and county roads, not just state
highways: of 2,795 segments over Llano, 1,021 are CR and 1,033 are LS, and
2,086 are functional class 7 (local). A first 500-record sample showed only
RM/SH/PR and nearly led to this dataset being written off as on-system only —
the ordering, not the coverage, was the problem.

Output: parcel.nearest_road_m written into cad_local/<County>.json, plus a
cached road geometry file per county so a re-run costs nothing.
"""

from __future__ import annotations
import argparse, json, math, os, ssl, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

URL = ("https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/"
       "Roadway_Inventory_2023/FeatureServer/0/query")
PAGE = 2000                    # the layer's own maxRecordCount
CELL = 0.02                    # ~2.2 km index cell, same scheme as FloodIndex
_CA = "/root/.ccr/ca-bundle.crt"
# Beyond this the "nearest road" claim stops being useful and starts being an
# artifact of the county bbox edge; report it as "no road within".
FAR_M = 5000.0


def _get(params: dict, timeout: int = 60) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-access)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:                                      # noqa: BLE001
            if getattr(e, "code", None) in (403, 407):              # a refusal is never retried (round 6's network rule)
                raise RuntimeError(f"TxDOT roadway inventory: refused ({getattr(e, 'code', None)}), not retried") from e
            if attempt == 2:
                return None
    return None


# Simplification tolerance for the road centrelines, in degrees. 0.0002 is
# ~22 m, which is fine for "how far is the nearest road" against a 400 m
# threshold and useless for FRONTAGE: a county-road right-of-way half-width is
# about 9 m, so a 22 m displacement is more than twice the signal. Callers that
# measure against the parcel boundary must ask for the fine tolerance.
OFFSET_PROXIMITY = "0.0002"
OFFSET_FRONTAGE = "0.00002"          # ~2.2 m, matching the parcel rings
# A road cache's format. 2 (2026-11-10): {version, offset, paths}. A cache written before is a bare list, pulled
# while pull_roads' page counter stood in for its tolerance, so its pages after the first are straight chords.
ROAD_CACHE = 2


def pull_roads(bbox: tuple, offset: str = OFFSET_PROXIMITY) -> list:
    """Every road segment in the box as a list of (lon, lat) vertex lists, each simplified to `offset` degrees on
    every page. (From 2026-08-27 to 2026-11-10 the page counter took this argument's name, so the pages after the
    first asked for 2000, 4000 ... degrees and came back as straight chords between each road's ends.)"""
    xmin, ymin, xmax, ymax = bbox
    out, start = [], 0
    while True:
        d = _get({"geometry": f"{xmin},{ymin},{xmax},{ymax}",
                  "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                  "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                  "outFields": "OBJECTID", "orderByFields": "OBJECTID",
                  "returnGeometry": "true", "outSR": "4326",
                  "maxAllowableOffset": offset, "geometryPrecision": "6",
                  "resultOffset": start, "resultRecordCount": PAGE, "f": "json"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"TxDOT roadway inventory unreachable at offset "
                             f"{start} — aborting rather than reporting a "
                             f"distance measured against half a road network")
        for f in feats:
            for path in (f.get("geometry") or {}).get("paths", []):
                if len(path) >= 2:
                    out.append(path)
        if len(feats) < PAGE:
            return out
        start += PAGE


def cached_roads(path: str, bbox: tuple, offset: str) -> list:
    """The box's road paths at `offset`: from the cache at `path` when it was pulled at this version and tolerance,
    else pulled and cached with both."""
    try:
        with open(path) as fh:
            c = json.load(fh)
        if isinstance(c, dict) and c.get("version") == ROAD_CACHE and c.get("offset") == offset:
            print(f"road geometry from cache: {len(c['paths']):,} segments")
            return c["paths"]
        print(f"{os.path.basename(path)} was pulled at another tolerance, or before 2026-11-10 with its later "
              "pages as chords: pulled again")
    except (OSError, ValueError):
        pass
    paths = pull_roads(bbox, offset=offset)
    with open(path, "w") as fh:
        json.dump({"version": ROAD_CACHE, "offset": offset, "paths": paths}, fh)
    print(f"pulled {len(paths):,} road segments")
    return paths


def _seg_dist_m(px: float, py: float, ax: float, ay: float,
                bx: float, by: float) -> float:
    """Point-to-segment distance in metres, flat-earth at this latitude.

    Degrees are not metres and are not even the same size in x and y, so the
    comparison is done in a local metric frame before any arithmetic.
    """
    kx = 111320.0 * math.cos(math.radians(py))
    ky = 110540.0
    pxm, pym = px * kx, py * ky
    axm, aym = ax * kx, ay * ky
    bxm, bym = bx * kx, by * ky
    dx, dy = bxm - axm, bym - aym
    if dx == 0 and dy == 0:
        return math.hypot(pxm - axm, pym - aym)
    t = max(0.0, min(1.0, ((pxm - axm) * dx + (pym - aym) * dy) / (dx * dx + dy * dy)))
    return math.hypot(pxm - (axm + t * dx), pym - (aym + t * dy))


class RoadIndex:
    """Grid-bucketed polyline index; buckets hold whole segments by cell."""

    def __init__(self, paths: list, cell: float = CELL):
        self.cell = cell
        self.grid: dict = {}
        for path in paths:
            for a, b in zip(path, path[1:]):
                lo_x, hi_x = sorted((a[0], b[0]))
                lo_y, hi_y = sorted((a[1], b[1]))
                for i in range(int(lo_x / cell), int(hi_x / cell) + 1):
                    for j in range(int(lo_y / cell), int(hi_y / cell) + 1):
                        self.grid.setdefault((i, j), []).append((a, b))

    def nearest_m(self, lon: float, lat: float) -> float | None:
        """Distance to the closest segment, widening the search ring until one
        is found. None once the ring exceeds FAR_M — an honest 'nothing near'
        rather than a number invented from an empty neighbourhood."""
        ci, cj = int(lon / self.cell), int(lat / self.cell)
        best = None
        ring = 0
        while ring <= int(FAR_M / (self.cell * 100000)) + 2:
            for i in range(ci - ring, ci + ring + 1):
                for j in range(cj - ring, cj + ring + 1):
                    # only the new ring's cells
                    if ring and max(abs(i - ci), abs(j - cj)) != ring:
                        continue
                    for a, b in self.grid.get((i, j), ()):
                        d = _seg_dist_m(lon, lat, a[0], a[1], b[0], b[1])
                        if best is None or d < best:
                            best = d
            # a hit inside the searched ring is only safe once the ring is
            # wider than the best distance found, or a closer road in the next
            # ring could be missed
            if best is not None and best <= ring * self.cell * 100000:
                return round(best, 1)
            ring += 1
        return round(best, 1) if best is not None and best <= FAR_M else None


def county_bbox(data: dict) -> tuple:
    lats = [r["location.lat"] for r in data.values()
            if isinstance(r, dict) and r.get("location.lat") is not None]
    lons = [r["location.lon"] for r in data.values()
            if isinstance(r, dict) and r.get("location.lon") is not None]
    # pad so a lead near the county line still sees the road just outside it
    return (min(lons) - 0.05, min(lats) - 0.05, max(lons) + 0.05, max(lats) + 0.05)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--leads", action="store_true",
                    help="restrict to the county's value-screen targets")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    cad = os.path.join(args.cad_dir, f"{args.county}.json")
    # Streamed: centroids and the field it stamps; untouched records keep their value through the light read.
    data, _stamp = cadio.read_lite(cad, ("location.lon", "location.lat", "parcel.nearest_road_m"))

    paths = cached_roads(os.path.join(args.cad_dir, f".roads_{args.county}.json"), county_bbox(data), OFFSET_PROXIMITY)
    idx = RoadIndex(paths)

    scope = data
    if args.leads:
        scr = os.path.join(args.cad_dir, f"{args.county}.value_screen.json")
        if not os.path.exists(scr):
            raise SystemExit(f"--leads needs {os.path.basename(scr)}")
        with open(scr) as fh:
            apns = [t["apn"] for t in json.load(fh).get("targets", [])]
        scope = {a: data[a] for a in apns if a in data}
        print(f"leads: {len(scope):,} of {len(data):,} parcels")

    vals, far = [], 0
    for rec in scope.values():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        m = idx.nearest_m(rec["location.lon"], rec["location.lat"])
        if m is None:
            far += 1
            rec.pop("parcel.nearest_road_m", None)
            continue
        rec["parcel.nearest_road_m"] = m
        vals.append(m)

    vals.sort()
    if vals:
        def pct(p):
            return vals[min(len(vals) - 1, int(len(vals) * p))]
        print(f"\n{args.county} access: {len(vals):,} parcels measured, "
              f"{far:,} with no mapped road within {FAR_M:,.0f} m")
        print(f"  median {pct(0.5):,.0f} m · p90 {pct(0.9):,.0f} m · "
              f"max {vals[-1]:,.0f} m")
        print(f"  over 400 m from any mapped road: "
              f"{sum(1 for v in vals if v > 400):,}")
    cadio.stamp(cad, data, _stamp, drop=("parcel.nearest_road_m",))
    print(f"\nwrote {cad}")


if __name__ == "__main__":
    main()
