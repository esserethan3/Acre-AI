#!/usr/bin/env python3
"""
FEMA flood and USGS slope at BULK scale, written into cad_local/<County>.json.

    cd platform
    python3 bulk/terrain_bulk.py --county Burnet --flood     # minutes
    python3 bulk/terrain_bulk.py --county Burnet --slope     # hours, resumable

The bulk pass computes neither today, so `physical` carries only two distinct
values across all of Burnet while holding 18% of the composite. Both layers are
static — floodplains and hillsides do not move — so both can be resolved once
and reused, the same argument that made bulk well evidence work.

They need OPPOSITE treatments, because of what they are:

  FLOOD is POLYGONS. Pull every SFHA polygon in the county once (1,348 in
  Burnet), hold them locally, and test each parcel's interior sample points
  against them. Pure local computation after one paged download. Minutes.

  SLOPE is a RASTER. There is no polygon set to download; elevation must be
  sampled where the parcels are. The only lever is batching: 3DEP's getSamples
  accepts a multipoint, so instead of one request per parcel we send one
  request per ~150 POINTS spanning many parcels. Measured throughput is roughly
  7-11 points/sec regardless of batch size, so a county runs in hours, not the
  fifteen-plus a per-parcel loop would take. It checkpoints after every batch
  and resumes, because a five-hour job that cannot be interrupted is a job that
  gets run once and then avoided.

Both replicate the reference connectors' arithmetic exactly and are checked
against them parcel-for-parcel. See test_etl.py.
"""

from __future__ import annotations
import os, sys, json, math, time, argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from landingest import (_http_get_json, _inside_any, _points_in_parcel,     # noqa: E402
                        _ring_area_m2, FemaNfhlConnector, UsgsSlopeConnector)

PAGE = 1000
SLOPE_BATCH_POINTS = 150          # measured ceiling; 200+ is rejected outright
SLOPE_PTS_PER_PARCEL = 5          # enough for a min/max; every extra point costs hours


# ------------------------------------------------------------------- flood ---

def pull_sfha(bbox: tuple, verbose: bool = True) -> list:
    """Every Special Flood Hazard Area polygon in the box, as ring lists.

    orderByFields is mandatory, not tidiness: resultOffset paging with no sort
    lets the service reorder rows between requests, so pages overlap and skip.
    The well puller lost 6 of 11,006 records that way and reported nothing.
    """
    xmin, ymin, xmax, ymax = bbox
    want = (_http_get_json(FemaNfhlConnector.QUERY, {
        "geometry": f"{xmin},{ymin},{xmax},{ymax}", "geometryType": "esriGeometryEnvelope",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
        "where": "SFHA_TF='T'", "returnCountOnly": "true", "f": "json"}) or {}).get("count")

    polys, offset, seen = [], 0, set()
    while True:
        d = _http_get_json(FemaNfhlConnector.QUERY, {
            "geometry": f"{xmin},{ymin},{xmax},{ymax}",
            "geometryType": "esriGeometryEnvelope", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects", "where": "SFHA_TF='T'",
            "outFields": "OBJECTID", "orderByFields": "OBJECTID",
            "returnGeometry": "true", "outSR": "4326",
            # Same generalisation the per-parcel connector asks for, so the two
            # test against identical geometry rather than merely similar shapes.
            "maxAllowableOffset": "0.00005", "geometryPrecision": "6", "f": "json",
            "resultOffset": offset, "resultRecordCount": PAGE}, timeout=90)
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"FEMA NFHL unreachable at offset {offset} — aborting "
                             "rather than writing partial flood evidence")
        for f in feats:
            oid = (f.get("attributes") or {}).get("OBJECTID")
            rings = (f.get("geometry") or {}).get("rings")
            if rings and oid not in seen:
                seen.add(oid)
                polys.append(rings)
        if verbose:
            print(f"  pulled {len(polys):,} SFHA polygons", end="\r")
        if len(feats) < PAGE:
            break
        offset += PAGE
        time.sleep(0.2)
    if verbose:
        pct = (100.0 * len(seen) / want) if want else 0.0
        print(f"  pulled {len(polys):,} SFHA polygons"
              + (f" of {want:,} reported ({pct:.2f}%)" if want else " (count unavailable)")
              + "                    ")
    return polys


class FloodIndex:
    """Grid-bucketed polygon index, keyed by each polygon's bounding box."""

    def __init__(self, polys: list, cell: float = 0.01):
        self.cell = cell
        self.grid: dict = {}
        for rings in polys:
            xs = [p[0] for r in rings for p in r]
            ys = [p[1] for r in rings for p in r]
            for i in range(int(min(xs) / cell), int(max(xs) / cell) + 1):
                for j in range(int(min(ys) / cell), int(max(ys) / cell) + 1):
                    self.grid.setdefault((i, j), []).append(rings)

    def fraction(self, rings: list | None, lon: float, lat: float,
                 acres: float | None) -> float | None:
        """Share of the parcel inside an SFHA. Clips to the polygon when we have
        one, and falls back to the connector's centroid box when we do not."""
        if rings:
            pts = _points_in_parcel(rings)
            if not pts:
                pts = []
        else:
            pts = []
        if not pts:
            acres = acres or 40.0
            side = math.sqrt(max(acres, 1.0) * 4046.86)
            hlat = (side / 2) / 111320.0
            hlon = (side / 2) / (111320.0 * max(math.cos(math.radians(lat)), 0.1))
            n = FemaNfhlConnector.GRID
            pts = [(lon - hlon + 2 * hlon * (a + 0.5) / n,
                    lat - hlat + 2 * hlat * (b + 0.5) / n)
                   for a in range(n) for b in range(n)]
        if not pts:
            return None
        hits = 0
        for px, py in pts:
            cand = self.grid.get((int(px / self.cell), int(py / self.cell)))
            if cand and _inside_any(px, py, cand):
                hits += 1
        return round(hits / len(pts), 3)


# ------------------------------------------------------------------- slope ---

def slope_points(rec: dict) -> list:
    """The points to sample for one parcel: inside its polygon when we have one."""
    rings = rec.get("rings")
    lon, lat = rec.get("location.lon"), rec.get("location.lat")
    if rings:
        pts = _points_in_parcel(rings, want=4)[:SLOPE_PTS_PER_PARCEL]
        if pts:
            return [[x, y] for x, y in pts]
    if lon is None:
        return []
    acres = rec.get("parcel.gross_acres") or 40.0
    side = math.sqrt(max(acres, 1.0) * 4046.86)
    h = side / 2
    dlat, dlon = h / 111320.0, h / (111320.0 * max(math.cos(math.radians(lat)), 0.1))
    n = 3
    return [[lon - dlon + 2 * dlon * a / (n - 1), lat - dlat + 2 * dlat * b / (n - 1)]
            for a in range(n) for b in range(n)][:SLOPE_PTS_PER_PARCEL]


def sample_batch(points: list) -> list | None:
    """Elevations for a multipoint batch, in request order. None on failure.

    returnFirstValueOnly MUST stay true: with it false the service answers from
    every overlapping raster (1 m, 3 m, 10 m and 30 m products), so max minus min
    measures disagreement BETWEEN elevation products as much as relief across the
    ground, and the answer is not even reproducible between calls.
    """
    d = _http_get_json(UsgsSlopeConnector.QUERY, {
        "geometry": json.dumps({"points": points, "spatialReference": {"wkid": 4326}}),
        "geometryType": "esriGeometryMultipoint",
        "returnFirstValueOnly": "true", "f": "json"}, timeout=120)
    s = (d or {}).get("samples")
    if s is None or len(s) != len(points):
        return None
    out = []
    for x in s:
        try:
            v = float(x["value"])
            out.append(v if -500 < v < 9000 else None)
        except (TypeError, ValueError, KeyError):
            out.append(None)
    return out


def run_slope(data: dict, cache_path: str, verbose: bool = True) -> int:
    """Sample every parcel's elevation, checkpointing so it can be resumed."""
    done: dict = {}
    if os.path.exists(cache_path):
        with open(cache_path) as fh:
            done = json.load(fh)
        if verbose:
            print(f"  resuming: {len(done):,} parcels already sampled")

    todo = [(a, r) for a, r in data.items()
            if isinstance(r, dict) and a not in done and r.get("location.lon") is not None]
    if verbose:
        print(f"  {len(todo):,} parcels to sample "
              f"(~{SLOPE_PTS_PER_PARCEL} points each, {SLOPE_BATCH_POINTS} per request)")

    batch_pts, batch_map, n_req, t0 = [], [], 0, time.time()

    def flush():
        nonlocal batch_pts, batch_map, n_req
        if not batch_pts:
            return
        vals = sample_batch(batch_pts)
        n_req += 1
        if vals is not None:
            for apn, lo, hi in batch_map:
                got = [v for v in vals[lo:hi] if v is not None]
                if len(got) >= 2:
                    done[apn] = [min(got), max(got)]
        batch_pts, batch_map = [], []

    for k, (apn, rec) in enumerate(todo, 1):
        pts = slope_points(rec)
        if not pts:
            continue
        if len(batch_pts) + len(pts) > SLOPE_BATCH_POINTS:
            flush()
            with open(cache_path, "w") as fh:
                json.dump(done, fh)
            if verbose:
                rate = k / max(time.time() - t0, 1e-9)
                left = (len(todo) - k) / max(rate, 1e-9) / 3600.0
                print(f"  {k:,}/{len(todo):,} parcels · {n_req:,} requests · "
                      f"~{left:.1f}h remaining", end="\r")
            time.sleep(0.2)
        batch_map.append((apn, len(batch_pts), len(batch_pts) + len(pts)))
        batch_pts.extend(pts)
    flush()
    with open(cache_path, "w") as fh:
        json.dump(done, fh)
    if verbose:
        print(f"  sampled {len(done):,} parcels in {n_req:,} requests"
              f" ({(time.time()-t0)/60:.1f} min)          ")
    return len(done)


def apply_slope(data: dict, elev: dict) -> int:
    """relief / sqrt(parcel area) — the connector's own definition.

    The divisor comes from the POLYGON's area when we have rings and the stated
    acreage otherwise. Mixing the two is what put a 29 m relief over a 33 m
    divisor on a parcel claiming 0.271 acres across 2.8 km of geometry.
    """
    n = 0
    for apn, rec in data.items():
        if not isinstance(rec, dict) or apn not in elev:
            continue
        lo, hi = elev[apn]
        rings = rec.get("rings")
        if rings:
            m2 = _ring_area_m2(rings, rec["location.lat"])
        else:
            m2 = (rec.get("parcel.gross_acres") or 40.0) * 4046.86
        side = math.sqrt(max(m2, 100.0))
        rec["parcel.avg_slope_pct"] = round((hi - lo) / side * 100, 1)
        n += 1
    return n


# --------------------------------------------------------------------- cli ---

def county_bbox(data: dict, pad: float = 0.02) -> tuple:
    xs = [r["location.lon"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lon") is not None]
    ys = [r["location.lat"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lat") is not None]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def main():
    ap = argparse.ArgumentParser(description="Bulk FEMA flood / USGS slope.")
    ap.add_argument("--county", required=True)
    ap.add_argument("--flood", action="store_true")
    ap.add_argument("--slope", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    args = ap.parse_args()
    if not (args.flood or args.slope):
        ap.error("pick --flood, --slope, or both")

    cad = os.path.abspath(os.path.join(args.cad_dir, f"{args.county}.json"))
    with open(cad) as fh:
        data = json.load(fh)
    parcels = sum(1 for r in data.values() if isinstance(r, dict))

    if args.flood:
        cache = os.path.join(os.path.dirname(cad), f".sfha_{args.county}.json")
        if os.path.exists(cache):
            with open(cache) as fh:
                polys = json.load(fh)
            print(f"SFHA polygons from cache: {len(polys):,}")
        else:
            polys = pull_sfha(county_bbox(data))
            with open(cache, "w") as fh:
                json.dump(polys, fh)
        idx = FloodIndex(polys)
        vals, clipped = [], 0
        for apn, rec in data.items():
            if not isinstance(rec, dict) or rec.get("location.lon") is None:
                continue
            fr = idx.fraction(rec.get("rings"), rec["location.lon"], rec["location.lat"],
                              rec.get("parcel.gross_acres"))
            if fr is not None:
                rec["parcel.sfha_fraction"] = fr
                vals.append(fr)
                if rec.get("rings"):
                    clipped += 1
        vals.sort()
        print(f"\n{args.county} flood: {len(vals):,} parcels")
        print(f"  clipped to the actual polygon : {clipped:,} ({100*clipped/max(len(vals),1):.0f}%)")
        print(f"  any floodplain at all         : {sum(1 for v in vals if v > 0):,}")
        print(f"  over 60% (terminal gate)      : {sum(1 for v in vals if v > 0.60):,}")
        if vals:
            print(f"  median {vals[len(vals)//2]:.3f} · p90 {vals[9*len(vals)//10]:.3f}")

    if args.slope:
        cache = os.path.join(os.path.dirname(cad), f".elev_{args.county}.json")
        run_slope(data, cache)
        with open(cache) as fh:
            elev = json.load(fh)
        n = apply_slope(data, elev)
        sl = sorted(r["parcel.avg_slope_pct"] for r in data.values()
                    if isinstance(r, dict) and r.get("parcel.avg_slope_pct") is not None)
        print(f"\n{args.county} slope: {n:,} of {parcels:,} parcels")
        if sl:
            print(f"  p10 {sl[len(sl)//10]:.1f}% · median {sl[len(sl)//2]:.1f}% · "
                  f"p90 {sl[9*len(sl)//10]:.1f}%")

    if args.dry_run:
        print("\ndry run — county file not written")
        return
    with open(cad, "w") as fh:
        json.dump(data, fh)
    print(f"\nwrote {cad}")


if __name__ == "__main__":
    main()
