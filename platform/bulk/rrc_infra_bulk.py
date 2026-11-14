#!/usr/bin/env python3
"""
rrc_infra_bulk — takeaway and disposal, the two halves product #2 was missing.

    python3 platform/bulk/rrc_infra_bulk.py --county Reeves

energyscore says two things about itself that this fixes. score_water carries
the penalty "disposal capacity not pulled — supply side only", and takeaway —
whether the product can physically leave — was never built at all. Both are
public RRC layers on the same service the wells pass already uses.

PIPELINES ARE TAKEAWAY, and stranded gas is discounted gas. The Permian has
repeatedly flared or paid negative Waha prices when takeaway filled up, so a
parcel's distance to a gathering system is a real term in what the minerals are
worth. The layer carries operator, commodity, diameter and status, so the answer
is not just "how far" but "to what" — a 4-inch crude gathering line is not an
outlet for gas.

DISPOSAL IS THE OTHER HALF OF WATER. A Permian well produces several barrels of
water for every barrel of oil and that water has to go somewhere; trucking it
far enough turns a good well into a marginal one. Layers 3 and 4 give injection
and commercial disposal locations.

WHAT THE DISPOSAL LAYERS DO NOT CARRY, said plainly because the absence is
easy to paper over: they publish OBJECTID, API and geometry — no capacity, no
operator, no permitted daily volume, no remaining headroom. So this measures
DISTANCE TO A DISPOSAL WELL and never capacity. A disposal well next door that
is full is worth nothing, and nothing free says whether it is full.

COMMODITY MATTERS MORE THAN DISTANCE. A parcel 400 m from a natural gas
gathering line and 9 km from the nearest crude line is two different
propositions, so both the nearest line of any kind and the nearest GAS line are
kept separately, the same way grid_bulk keeps transmission voltage apart from
mere proximity.

PROXIMITY IS NOT ACCESS. A pipeline crossing a parcel is not a right to put
molecules in it: capacity is contracted, gathering systems are dedicated to
acreage, and an interconnect is a commercial negotiation. Short distance is a
necessary condition, never a sufficient one — the same asymmetry as road
frontage and grid proximity.
"""

from __future__ import annotations
import argparse, json, math, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402
from access_bulk import _seg_dist_m                                # noqa: E402
from grid_bulk import LineIndex                                   # noqa: E402

BASE = ("https://gis.rrc.texas.gov/server/rest/services/rrc_public/"
        "RRC_Public_Viewer_Srvs/MapServer")
PIPELINES, COMM_DISPOSAL, INJ_DISPOSAL = 13, 3, 4
_CA = "/root/.ccr/ca-bundle.crt"
PAGE = 1000                     # the service's own maxRecordCount
PAUSE = 0.4                     # someone else's server
CELL = 0.02
FAR_M = 25_000.0                # past this, trucking dominates and the number stops mattering
MEMO_CELL = 0.003               # ~330 m, as everywhere else in this pipeline

# What counts as a gas outlet. The layer's COMMODITY_DESCRIPTION is free text
# and varies by operator, so match on substrings rather than an enum that does
# not exist.
_GAS = ("GAS", "NGL", "NATURAL")
_NOT_GAS = ("GASOLINE",)        # a refined-products line is not a gas outlet


# An abandoned line is not takeaway. Reeves alone carries 209 of them against
# 5,790 in service, and counting them would be the same error as counting a
# plugged well as production — the pipe is in the ground and carries nothing.
# The right-of-way still exists, which is a surface-use fact rather than an
# outlet, so these are excluded here and not silently deleted from the cache.
def in_service(status: str | None) -> bool:
    s = (status or "").strip().upper()
    if not s:
        return True                 # unstated status: assume the line is live
    return "ABANDON" not in s and "REMOVED" not in s and "IDLE" not in s


def is_gas(desc: str | None) -> bool:
    d = (desc or "").upper()
    if any(k in d for k in _NOT_GAS):
        return False
    return any(k in d for k in _GAS)


def _get(url: str, params: dict) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-infra)"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 3:
                return None
            time.sleep(2.0 * (attempt + 1))
    return None


def pull(layer: int, bbox: tuple, fields: str, geom: bool = True) -> list[dict]:
    """Page a layer over a bbox, refusing to return a partial network.

    A half-pulled pipeline layer produces confident distances to the pipes that
    happened to arrive, which is worse than no answer — so a page that fails
    aborts rather than truncating.
    """
    xmin, ymin, xmax, ymax = bbox
    out, offset = [], 0
    while True:
        d = _get(f"{BASE}/{layer}/query",
                 {"geometry": f"{xmin},{ymin},{xmax},{ymax}",
                  "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                  "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                  "outFields": fields, "orderByFields": "OBJECTID",
                  "returnGeometry": str(geom).lower(), "outSR": "4326",
                  "geometryPrecision": "6", "resultOffset": offset,
                  "resultRecordCount": PAGE, "f": "json"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"RRC layer {layer} stopped answering at offset {offset} "
                             f"— aborting rather than measuring against half a network")
        out += feats
        if not _more(d or {}, feats):
            return out
        offset += len(feats)
        time.sleep(PAUSE)


def _more(d: dict, feats: list) -> bool:
    """Another page? The server caps a page by size as well as by count, and
    says so with exceededTransferLimit — "fewer than PAGE" alone is not the end."""
    return bool(feats) and (bool(d.get("exceededTransferLimit")) or len(feats) >= PAGE)


class PointIndex:
    """Grid-bucketed nearest-point, with a bbox reject before the hypot."""

    def __init__(self, feats, cell=CELL):
        self.cell, self.grid = cell, {}
        for f in feats:
            g = f.get("geometry") or {}
            x, y = g.get("x"), g.get("y")
            if x is None or y is None:
                continue
            self.grid.setdefault((int(x / cell), int(y / cell)), []).append((x, y))

    def nearest(self, lon: float, lat: float, far_m: float = FAR_M) -> float | None:
        kx = 111320.0 * max(math.cos(math.radians(lat)), 0.1)
        rings = int(far_m / (self.cell * 100000)) + 2
        ci, cj = int(lon / self.cell), int(lat / self.cell)
        best = None
        for ring in range(rings + 1):
            for i in range(ci - ring, ci + ring + 1):
                for j in range(cj - ring, cj + ring + 1):
                    if ring and max(abs(i - ci), abs(j - cj)) != ring:
                        continue
                    for x, y in self.grid.get((i, j), ()):
                        d = math.hypot((x - lon) * kx, (y - lat) * 110540.0)
                        if best is None or d < best:
                            best = d
            if best is not None and best <= ring * self.cell * 100000:
                break
        return best if best is not None and best <= far_m else None


class CommodityLineIndex(LineIndex):
    """LineIndex, but carrying the commodity rather than the voltage.

    Reuses the segment bucketing wholesale; only what rides along each segment
    and what counts as the second answer differ. A 4-inch crude gathering line
    is not an outlet for gas, so the nearest GAS line is tracked separately
    from the nearest line of any kind.
    """

    def __init__(self, feats, cell=CELL):
        self.cell, self.grid = cell, {}
        for f in feats:
            a = f.get("attributes") or {}
            if not in_service(a.get("STATUS")):
                continue
            tag = (a.get("COMMODITY_DESCRIPTION"), a.get("DIAMETER"),
                   a.get("OPERATOR"), a.get("STATUS"))
            for path in (f.get("geometry") or {}).get("paths", []):
                for p, q in zip(path, path[1:]):
                    for i in range(int(min(p[0], q[0]) / cell), int(max(p[0], q[0]) / cell) + 1):
                        for j in range(int(min(p[1], q[1]) / cell), int(max(p[1], q[1]) / cell) + 1):
                            self.grid.setdefault((i, j), []).append((p, q, tag))

    def nearest_many(self, lons, lats, lat0=None):
        """[((m, tag) nearest line, (m, tag) nearest GAS line)] per point, from
        two shapely trees — every point's nearest segment in one C call each.
        The ring search below is the fallback without shapely, and the suite
        pins the two against each other."""
        try:
            import numpy as np, shapely
            from shapely import STRtree
        except ImportError:
            return [self.nearest(lon, lat) for lon, lat in zip(lons, lats)]
        n = len(lons)
        if not n:
            return []
        lat0 = lat0 if lat0 is not None else sum(lats) / n
        kx, ky = 111320.0 * math.cos(math.radians(lat0)), 110540.0
        if not hasattr(self, "_trees"):
            segs, tags, gas_i = [], [], []
            for bucket in self.grid.values():
                for p, q, tag in bucket:
                    key = (p[0], p[1], q[0], q[1])
                    segs.append(((p[0] * kx, p[1] * ky), (q[0] * kx, q[1] * ky))); tags.append(tag)
            # a segment sits in every cell it crosses; dedupe by coordinates
            uniq = {}
            for sg, tag in zip(segs, tags):
                uniq.setdefault(sg, tag)
            segs = list(uniq); tags = [uniq[sg] for sg in segs]
            lines = np.asarray(shapely.linestrings(np.array(segs))) if segs else np.array([])
            gas_i = [i for i, t in enumerate(tags) if is_gas(t[0])]
            self._trees = (STRtree(lines) if len(segs) else None, tags,
                           STRtree(lines[gas_i]) if gas_i else None, gas_i)
        tree, tags, gtree, gas_i = self._trees
        pts = shapely.points(np.asarray(lons, dtype=float) * kx, np.asarray(lats, dtype=float) * ky)
        out = [(None, None)] * n
        best: list = [None] * n
        best_gas: list = [None] * n
        if tree is not None:
            idx, dist = tree.query_nearest(pts, max_distance=FAR_M, return_distance=True, all_matches=False)
            for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
                best[a] = (float(d), tags[b])
        if gtree is not None:
            idx, dist = gtree.query_nearest(pts, max_distance=FAR_M, return_distance=True, all_matches=False)
            for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
                best_gas[a] = (float(d), tags[gas_i[b]])
        return list(zip(best, best_gas))

    def nearest(self, lon, lat):
        """((m, tag) nearest line, (m, tag) nearest GAS line)."""
        best = best_gas = None
        rings = int(FAR_M / (self.cell * 100000)) + 2
        ci, cj = int(lon / self.cell), int(lat / self.cell)
        for ring in range(rings + 1):
            for i in range(ci - ring, ci + ring + 1):
                for j in range(cj - ring, cj + ring + 1):
                    if ring and max(abs(i - ci), abs(j - cj)) != ring:
                        continue
                    for p, q, tag in self.grid.get((i, j), ()):
                        d = _seg_dist_m(lon, lat, p[0], p[1], q[0], q[1])
                        if best is None or d < best[0]:
                            best = (d, tag)
                        if is_gas(tag[0]) and (best_gas is None or d < best_gas[0]):
                            best_gas = (d, tag)
            # Stop only when BOTH answers are settled: the nearest line of any
            # kind within this ring's reach, and the nearest gas line too — or
            # the ring has passed FAR_M. Breaking on the first answer alone
            # left best_gas None for a gas line a few rings further out, and
            # 578 of 3,000 Andrews cells lost their gas distance to it.
            reach = ring * self.cell * 100000
            if best and best[0] <= reach and ((best_gas and best_gas[0] <= reach) or reach >= FAR_M):
                break
        if best and best[0] > FAR_M:
            best = None
        if best_gas and best_gas[0] > FAR_M:
            best_gas = None
        return best, best_gas


PIPE_FIELDS = ("parcel.pipeline_checked_m", "parcel.pipeline_m", "parcel.pipeline_commodity", "parcel.pipeline_diameter_in",
               "parcel.pipeline_operator", "parcel.gas_pipeline_m", "parcel.gas_pipeline_commodity", "parcel.disposal_well_m")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--refresh", action="store_true", help="re-pull the cached layers")
    args = ap.parse_args()

    path = os.path.join(args.cad_dir, f"{args.county}.json")
    # Streamed, not loaded: centroids are all the pass reads, and a giant
    # county loaded whole is eight gigabytes the box kills.
    data, _stamp = cadio.read_lite(path, ("location.lon", "location.lat"))
    la = [r["location.lat"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lat") is not None]
    lo = [r["location.lon"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lon") is not None]
    if not la:
        raise SystemExit(f"{args.county}: no coordinates")
    # A pipeline or disposal well just over the county line still serves a
    # parcel next to it, so the pull reaches past the county's own extent.
    bbox = (min(lo) - 0.25, min(la) - 0.25, max(lo) + 0.25, max(la) + 0.25)

    cache = os.path.join(args.cad_dir, f".infra_{args.county}.json")
    if os.path.exists(cache) and not args.refresh:
        with open(cache) as fh:
            blob = json.load(fh)
        pipes, disp = blob["pipes"], blob["disposal"]
        print(f"infra from cache: {len(pipes):,} pipeline(s), {len(disp):,} disposal well(s)")
    else:
        print("pulling pipelines", flush=True)
        pipes = pull(PIPELINES, bbox,
                     "OBJECTID,OPERATOR,COMMODITY_DESCRIPTION,DIAMETER,STATUS,SYSTEM_TYPE")
        print("pulling disposal wells", flush=True)
        disp = pull(COMM_DISPOSAL, bbox, "OBJECTID,API") + pull(INJ_DISPOSAL, bbox, "OBJECTID,API")
        with open(cache, "w") as fh:
            json.dump({"pipes": pipes, "disposal": disp}, fh)
        print(f"pulled {len(pipes):,} pipeline(s), {len(disp):,} disposal well(s)")

    live_pipes = [f for f in pipes if in_service((f.get("attributes") or {}).get("STATUS"))]
    if len(live_pipes) != len(pipes):
        print(f"  {len(pipes) - len(live_pipes):,} abandoned line(s) excluded from takeaway")
    pidx = CommodityLineIndex(pipes)
    didx = PointIndex(disp)

    n = memo_hit = 0
    memo: dict = {}
    # One memo cell (~330 m) per neighbourhood, as before; the cells' nearest
    # lines come from one bulk tree query instead of a ring search each.
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lat") is not None]
    cell_of = {}
    for rec in recs:
        key = (round(rec["location.lat"] / MEMO_CELL), round(rec["location.lon"] / MEMO_CELL))
        cell_of.setdefault(key, (rec["location.lon"], rec["location.lat"]))
    keys = list(cell_of)
    lines_at = pidx.nearest_many([cell_of[k][0] for k in keys], [cell_of[k][1] for k in keys])
    for key, (best, best_gas) in zip(keys, lines_at):
        lon, lat = cell_of[key]
        memo[key] = (best, best_gas, didx.nearest(lon, lat))
    for rec in recs:
        n += 1
        lon, lat = rec["location.lon"], rec["location.lat"]
        key = (round(lat / MEMO_CELL), round(lon / MEMO_CELL))
        memo_hit += 1
        best, best_gas, dm = memo[key]
        # A MEASURED absence, as everywhere else: searched-and-found-nothing has
        # to be distinguishable from never-searched, or every parcel in open
        # country reads as unexamined.
        rec["parcel.pipeline_checked_m"] = FAR_M
        if best:
            rec["parcel.pipeline_m"] = round(best[0], 1)
            rec["parcel.pipeline_commodity"] = best[1][0]
            rec["parcel.pipeline_diameter_in"] = best[1][1]
            rec["parcel.pipeline_operator"] = best[1][2]
        else:
            for k in ("parcel.pipeline_m", "parcel.pipeline_commodity",
                      "parcel.pipeline_diameter_in", "parcel.pipeline_operator"):
                rec.pop(k, None)
        if best_gas:
            rec["parcel.gas_pipeline_m"] = round(best_gas[0], 1)
            rec["parcel.gas_pipeline_commodity"] = best_gas[1][0]
        else:
            rec.pop("parcel.gas_pipeline_m", None)
            rec.pop("parcel.gas_pipeline_commodity", None)
        if dm is not None:
            rec["parcel.disposal_well_m"] = round(dm, 1)
        else:
            rec.pop("parcel.disposal_well_m", None)

    cadio.stamp(path, data, _stamp, drop=PIPE_FIELDS)     # the light records carry the stamps

    def med(field):
        v = sorted(r[field] for r in data.values()
                   if isinstance(r, dict) and r.get(field) is not None)
        return v[len(v) // 2] if v else None
    got_p = sum(1 for r in data.values()
                if isinstance(r, dict) and r.get("parcel.pipeline_m") is not None)
    got_g = sum(1 for r in data.values()
                if isinstance(r, dict) and r.get("parcel.gas_pipeline_m") is not None)
    got_d = sum(1 for r in data.values()
                if isinstance(r, dict) and r.get("parcel.disposal_well_m") is not None)
    print(f"\n{args.county}: {n:,} parcels ({len(memo):,} cells, "
          f"{memo_hit / max(n, 1):.0%} of lookups memoised)")
    print(f"  within {FAR_M/1000:.0f} km of any pipeline   {got_p:,}"
          + (f"   median {med('parcel.pipeline_m'):,.0f} m" if got_p else ""))
    print(f"  ...of a GAS pipeline              {got_g:,}"
          + (f"   median {med('parcel.gas_pipeline_m'):,.0f} m" if got_g else ""))
    print(f"  ...of a disposal well             {got_d:,}"
          + (f"   median {med('parcel.disposal_well_m'):,.0f} m" if got_d else ""))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
