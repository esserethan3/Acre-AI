#!/usr/bin/env python3
"""
fiber_bulk — fiber under the parcel: does a provider report fiber-to-the-
premises in this census block, and if not, how far is the nearest block
where one does.
    python3 platform/bulk/fiber_bulk.py --county Collin
    python3 platform/bulk/fiber_bulk.py --all
Reads the per-county block layer build_fiber.py wrote (FCC Form 477, June
2021, on 2010 census blocks) and stamps, per parcel:
    parcel.fiber_checked_m  FAR_M, on every parcel the pass measured
    parcel.fiber_m          0 inside a block where a provider reports fiber to
                            the premises; else metres from the centroid to the
                            nearest such block's edge; absent when none within FAR_M
    parcel.fiber_block      the 2010 census block the report is for (GEOID)
    parcel.fiber_provider   the trade name of the provider reporting the highest
                            speed there — "AT&T Southwest", "Vexus"
    parcel.fiber_providers  how many distinct providers (by holding company)
                            report fiber in that block
    parcel.fiber_down_mbps  the highest advertised download / upload speeds
    parcel.fiber_up_mbps    any of them filed for the block
    parcel.fiber_business   True where a provider reports business service on
                            fiber in the block, False where only consumer
A block is served when one location in it is: in town that is a few houses,
in the country it can be square miles. The number says a fiber provider is
in the block — a drop at this parcel is a construction quote, not a fact. It
is mass-market and business broadband: a long-haul route or dark fiber past
the fence is not in the filing. June 2021 is the last block-level filing;
the popup says the date.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from polytree import PolyTree                                     # noqa: E402

BLOCKS = os.path.join(ROOT, "data", "broadband", "blocks")
META = os.path.join(ROOT, "data", "broadband", "fiber_blocks.meta.json")
COUNTIES = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
FAR_M = 10000.0
FIELDS = ("parcel.fiber_checked_m", "parcel.fiber_m", "parcel.fiber_block", "parcel.fiber_provider",
          "parcel.fiber_providers", "parcel.fiber_down_mbps", "parcel.fiber_up_mbps", "parcel.fiber_business")


def fips_for(county: str) -> str | None:
    """The county's FIPS from the map's county layer, by name."""
    with open(COUNTIES, encoding="utf-8") as fh:
        for f in json.load(fh)["features"]:
            p = f.get("properties") or {}
            if str(p.get("name", "")).lower() == county.lower():
                return str(p.get("fips"))
    return None


def fields_of(props: dict, dist_m: float) -> dict:
    """The stamp for a parcel inside (dist 0) or near a served block."""
    out = {"parcel.fiber_m": round(float(dist_m), 1), "parcel.fiber_block": props.get("GEOID"),
           "parcel.fiber_providers": int(props.get("N") or 0),
           "parcel.fiber_business": bool(props.get("BUS"))}
    prov = (props.get("PROV") or "").split(";")[0].strip()
    if prov:
        out["parcel.fiber_provider"] = prov
    if props.get("DOWN"):
        out["parcel.fiber_down_mbps"] = int(props["DOWN"])
    if props.get("UP"):
        out["parcel.fiber_up_mbps"] = int(props["UP"])
    return out


class EdgeTree:
    """Distance from each point to the nearest served block's edge, within a
    cutoff — the designations pass's NearTree, for blocks."""

    def __init__(self, feats: list, lat0: float):
        import math, numpy as np, shapely
        from shapely import STRtree
        from shapely.affinity import scale
        from shapely.geometry import shape
        self.np, self.sh = np, shapely
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.props, geoms = [], []
        for f in feats:
            try:
                g = shape(f["geometry"])
            except Exception:
                continue
            if g.is_empty:
                continue
            geoms.append(scale(g, xfact=self.kx, yfact=self.ky, origin=(0, 0))); self.props.append(f.get("properties") or {})
        self.tree = STRtree(geoms) if geoms else None

    def nearest_many(self, lons, lats, far_m: float) -> list:
        np, sh = self.np, self.sh
        out = [None] * len(lons)
        if self.tree is None or not len(lons):
            return out
        pts = sh.points(np.asarray(lons, dtype=float) * self.kx, np.asarray(lats, dtype=float) * self.ky)
        idx, dist = self.tree.query_nearest(pts, max_distance=far_m, return_distance=True, all_matches=False)
        for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
            out[a] = (float(d), self.props[b])
        return out


def layer_for(county: str) -> list:
    """The county's served blocks, plus its neighbours' within FAR_M of the
    county box — a parcel at the line is nearest to the block across it."""
    fips = fips_for(county)
    if fips is None:
        raise SystemExit(f"{county}: no FIPS in {os.path.relpath(COUNTIES, ROOT)}")
    path = os.path.join(BLOCKS, f"{fips}.geojson")
    own = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            own = json.load(fh)["features"]
    return own, fips


_BLOCKS: dict = {}


def _all_blocks() -> dict:
    """fips -> served blocks, every county's file read once per process."""
    if not _BLOCKS:
        for p in glob.glob(os.path.join(BLOCKS, "48*.geojson")):
            with open(p, encoding="utf-8") as fh:
                _BLOCKS[os.path.basename(p)[:-8]] = json.load(fh)["features"]
    return _BLOCKS


def run(path: str, dry: bool = False) -> dict:
    county = os.path.basename(path).split(".")[0]
    own, fips = layer_for(county)
    data, st = cadio.read_lite(path, ("location.lon", "location.lat"))
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit(f"{county}: no coordinates")
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    pad = FAR_M / 100000.0
    bb = (min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad)
    feats = list(own)
    for other, ofeats in _all_blocks().items():                       # neighbours' blocks near the line
        if other == fips:
            continue
        for f in ofeats:
            b = f.get("bbox")
            if b and not (b[2] < bb[0] or b[0] > bb[2] or b[3] < bb[1] or b[1] > bb[3]):
                feats.append(f)
    inside = PolyTree(feats, bb).all_many(lons, lats) if feats else [[] for _ in recs]
    near = EdgeTree(feats, sum(lats) / len(lats)).nearest_many(lons, lats, FAR_M) if feats else [None] * len(recs)
    n = served = nearby = 0
    for i, rec in enumerate(recs):
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        rec["parcel.fiber_checked_m"] = FAR_M
        if inside[i]:
            best = max(inside[i], key=lambda p: (p.get("DOWN") or 0, p.get("N") or 0))
            rec.update(fields_of(best, 0.0)); served += 1
        elif near[i] is not None:
            d, props = near[i]
            rec.update(fields_of(props, d)); nearby += 1
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": n, "served": served, "nearby": nearby, "blocks": len(own)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    if not os.path.isdir(BLOCKS) or not os.path.exists(META):
        raise SystemExit(f"{os.path.relpath(BLOCKS, ROOT)}/ missing — run build_fiber.py first")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        print(f"{os.path.basename(p)[:-5]:<14} {r['parcels']:>8,} parcels  {r['served']:>8,} in a fiber-served block  "
              f"{r['nearby']:>8,} within {FAR_M / 1000:.0f} km of one  ({r['blocks']:,} served blocks)  {time.time() - t0:.0f}s",
              flush=True)


if __name__ == "__main__":
    main()
