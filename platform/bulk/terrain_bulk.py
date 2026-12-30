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

  Batching is what makes slope affordable and it is also where slope goes
  wrong: the service returns samples sorted BY VALUE, tagged with `locationId`,
  not in request order. See sample_batch. Use --shortlist to sample only the
  parcels a buyer would actually see before committing to a full county.

Both replicate the reference connectors' arithmetic exactly and are checked
against them parcel-for-parcel. See test_etl.py.
"""

from __future__ import annotations
import os, sys, json, math, time, argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landingest import (_http_get_json, _inside_any, _points_in_parcel,     # noqa: E402
                        _ring_area_m2, FemaNfhlConnector, UsgsSlopeConnector, outline_pieces, outline_rings)
from arcgis_pull import query as arcgis_query                             # noqa: E402  (the network rule)
from netrule import Refused                                               # noqa: E402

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
            "resultOffset": offset, "resultRecordCount": PAGE}, timeout=90, retries=6)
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


def pull_mapped_area(bbox: tuple) -> list:
    """Every NFHL flood hazard zone polygon in the box, of any zone, Zone X
    included, as ring lists: WHERE FEMA'S DIGITAL MAP HAS ZONES. A mapped area
    is tiled by zone polygons, so a point inside none of them was never mapped.

    Without this, "no SFHA polygon here" and "FEMA never mapped here" are the
    same answer, and the second one silently becomes sfha_fraction = 0.0: a
    measurement we did not make, feeding a gate that then passes. Measured on
    real counties: only 250 of Real's 473 leads and 67 of Gillespie's 240 sit
    inside any panel, against 473 of 473 in Llano.

    THE FIRM PANELS ARE NOT THE MAPPED AREA, though this pass read them as
    that until 2026-11-08. FEMA lays its panels on one statewide grid of
    rectangles, so a neighbouring county's panel reaches over the county line
    into ground FEMA never mapped. Gillespie, Blanco and Real have no digital
    map, yet the panel rule took 364 of their 757 large tracts in cad_local
    as mapped. FEMA's zones hold 2 of those centroids, both across the line
    in Hays and Kendall, and a third lies 1 m from the edge of Kendall's map.
    The other 361 were never mapped, and the flood pass stamped 359 of them
    dry, at 0.0; of 40 of them queried at FEMA one by one, not one had a
    zone. On a 500 m grid, 11.4% of the land of the 111 counties with no
    digital map lies inside some panel and outside FEMA's availability
    layer: 67% of Blanco, 53% of Gillespie, 35% of Real. That layer is no
    substitute for the zones: its polygon for Live Oak County's community
    map (481179) leaves out ground where that map's zones lie.

    Pulled at pull_sfha's generalisation (about 5 m). Paged by OBJECTID, and
    a partial pull is refused, as pull_sfha refuses one. Read under the
    network rule (arcgis_pull.query): a 403 or 407 stops the pass at once and
    is never retried.
    """
    xmin, ymin, xmax, ymax = bbox
    polys, offset, seen = [], 0, set()
    while True:
        try:
            d = arcgis_query(FemaNfhlConnector.source, {
                "geometry": f"{xmin},{ymin},{xmax},{ymax}",
                "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                "outFields": "OBJECTID", "orderByFields": "OBJECTID",
                "returnGeometry": "true", "outSR": "4326",
                # pull_sfha's own generalisation: a coarser one moves the map's
                # edge by as much.
                "maxAllowableOffset": "0.00005", "geometryPrecision": "6", "f": "json",
                "resultOffset": offset, "resultRecordCount": PAGE}, timeout=180)
        except Refused as e:
            raise SystemExit(f"FAILED: FEMA NFHL zones refused at offset {offset}: {e}")
        except RuntimeError as e:
            raise SystemExit(f"FEMA NFHL zones unreachable at offset {offset} ({e}) — "
                             "aborting rather than guessing at map coverage")
        feats = d.get("features")
        if feats is None:
            raise SystemExit(f"FEMA NFHL zones unreachable at offset {offset} — "
                             "aborting rather than guessing at map coverage")
        for f in feats:
            oid = (f.get("attributes") or {}).get("OBJECTID")
            rings = (f.get("geometry") or {}).get("rings")
            if rings and oid not in seen:
                seen.add(oid)
                polys.append(rings)
        if len(feats) < PAGE:
            return polys
        offset += PAGE
        time.sleep(0.2)


def _valid(g):
    """A valid polygonal geometry from an invalid one, or None. make_valid
    can return a collection with lines in it; only the polygons are kept."""
    import shapely
    try:
        v = shapely.make_valid(g)
    except Exception:
        try:
            v = g.buffer(0)
        except Exception:
            return None
    if v.geom_type in ("Polygon", "MultiPolygon"):
        return v
    parts = [p for p in getattr(v, "geoms", []) if p.geom_type in ("Polygon", "MultiPolygon")]
    if not parts:
        return None
    from shapely.ops import unary_union
    return unary_union(parts)


class FloodIndex:
    """Polygon index for point-in-polygon at county scale.

    Two implementations of one contract. The grid-bucketed pure-Python one
    (still here as `_slow_inside`) walked every ring of every candidate per
    sample point and took an hour on Travis's 380,000 parcels. The default is
    a prepared shapely union of the same polygons, tested for every sample
    point of every parcel in one vectorised contains_xy call. Same polygons,
    same sample points, same fraction formula — only the point test is
    different, and the two are checked against each other in test_etl.
    """

    def __init__(self, polys: list, cell: float = 0.01):
        import numpy as np
        import shapely
        from shapely.geometry import Polygon
        self.np, self.shapely = np, shapely
        self.cell = cell
        self.polys = polys
        geoms = []
        for rings in polys:
            shell = rings[0] if rings else None
            if not shell or len(shell) < 4:
                continue
            try:
                g = Polygon(shell, [r for r in rings[1:] if len(r) >= 4])
                if not g.is_valid:
                    g = _valid(g)
            except Exception:
                continue
            if g is not None and not g.is_empty:
                geoms.append(g)
        self.geoms = geoms
        # ONE prepared union, tested with contains_xy. Measured on Bell's 1,912
        # SFHA polygons and two million points: an STRtree query with a
        # 'within' predicate took 37.6 s, contains_xy on the prepared union
        # 4.8 s, same answers. Building the union costs under two seconds.
        self.union = None
        if geoms:
            from shapely.ops import unary_union
            try:
                u = unary_union(geoms)
            except Exception:
                # NFHL ships the odd ring set whose hole is not inside its
                # shell (Shelby County), and a union of one bad polygon
                # throws for the whole county; repair every polygon first
                # and union the ones that survive.
                u = unary_union([x for x in (_valid(g) for g in geoms) if x is not None and not x.is_empty])
            if not u.is_empty:
                shapely.prepare(u)
                self.union = u

    # A LARGE TRACT IS MEASURED BY AREA, NOT SAMPLED. The point ladder below stops at
    # a dozen interior points, which on a 1,500-acre ranch is a grid ~300 m apart: a
    # creek's 100 m floodplain strip falls between the points and reads 0%. On the
    # 2026-10-08 statewide screen the sample read 0% where the boundary held 86 acres
    # (5.7%) of SFHA, and 6.7% where it held 17.1%. Past AREA_MIN_ACRES the share is
    # the parcel polygon's intersection with the SFHA polygons, by area.
    AREA_MIN_ACRES = 100.0

    def _area_fraction(self, rings: list, parts: list | None = None) -> float | None:
        """Every piece of the tract (`rings` and `parcel.part_rings`), by area."""
        from shapely.geometry import Polygon
        from shapely.ops import unary_union as _uu
        try:
            pieces = []
            for rg in outline_pieces({"rings": rings, "parcel.part_rings": parts}):
                q = Polygon(rg[0], rg[1:])
                if not q.is_valid:
                    q = _valid(q)
                if q is not None and not q.is_empty:
                    pieces.append(q)
            p = _uu(pieces) if pieces else None
            if p is None or p.is_empty or p.area <= 0:
                return None
            if not self.geoms:
                return 0.0
            if getattr(self, "_tree", None) is None:
                from shapely.strtree import STRtree
                self._tree = STRtree(self.geoms)
            hits = [self.geoms[int(i)] for i in self._tree.query(p)]
            if not hits:
                return 0.0
            from shapely.ops import unary_union
            try:
                inter = unary_union(hits).intersection(p).area
            except Exception:
                inter = unary_union([h.buffer(0) for h in hits]).intersection(p.buffer(0)).area
            return round(min(1.0, inter / p.area), 3)
        except Exception:
            return None

    def inside_many(self, xs, ys):
        """Boolean array: is each (x, y) inside any indexed polygon."""
        np, shapely = self.np, self.shapely
        xs = np.asarray(xs, dtype=float); ys = np.asarray(ys, dtype=float)
        if self.union is None or not len(xs):
            return np.zeros(len(xs), dtype=bool)
        return shapely.contains_xy(self.union, xs, ys)

    def _slow_inside(self, lon: float, lat: float) -> bool:
        """The reference: even-odd ray casting over every polygon. Test use."""
        return _inside_any(lon, lat, self.polys)

    def covers(self, lon: float, lat: float) -> bool:
        """Is this point inside any indexed polygon?"""
        return bool(self.inside_many([lon], [lat])[0])

    @staticmethod
    def sample_points(rings: list | None, lon: float, lat: float,
                      acres: float | None) -> list:
        """The connector's sample points: clipped to the parcel polygon when we
        have one, the centroid box of the stated area when we do not."""
        pts = points_in_parcel_fast(rings) if rings else []
        if not pts:
            acres = acres or 40.0
            side = math.sqrt(max(acres, 1.0) * 4046.86)
            hlat = (side / 2) / 111320.0
            hlon = (side / 2) / (111320.0 * max(math.cos(math.radians(lat)), 0.1))
            n = FemaNfhlConnector.GRID
            pts = [(lon - hlon + 2 * hlon * (a + 0.5) / n,
                    lat - hlat + 2 * hlat * (b + 0.5) / n)
                   for a in range(n) for b in range(n)]
        return pts

    def fractions_many(self, items: list) -> list:
        """[fraction or None] for [(rings, lon, lat, acres), ...] — every
        parcel's sample points in ONE tree query. Per-parcel calls cost a
        millisecond of Python each; a county is hundreds of thousands."""
        np = self.np
        xs, ys, counts, by_area = [], [], [], {}
        for k, item in enumerate(items):
            rings, lon, lat, acres = item[:4]
            if rings and (acres or 0) >= self.AREA_MIN_ACRES:
                fr = self._area_fraction(rings, item[4] if len(item) > 4 else None)
                if fr is not None:
                    by_area[k] = fr
                    counts.append(0)
                    continue
            pts = self.sample_points(rings, lon, lat, acres)
            counts.append(len(pts))
            xs.extend(p[0] for p in pts); ys.extend(p[1] for p in pts)
        mask = self.inside_many(xs, ys)
        out, pos = [], 0
        for k, c in enumerate(counts):
            if k in by_area:
                out.append(by_area[k])
                continue
            if c == 0:
                out.append(None)
                continue
            out.append(round(int(mask[pos:pos + c].sum()) / c, 3))
            pos += c
        return out

    def fraction(self, rings: list | None, lon: float, lat: float,
                 acres: float | None) -> float | None:
        """Share of the parcel inside an SFHA. Clips to the polygon when we have
        one, and falls back to the connector's centroid box when we do not."""
        if rings and (acres or 0) >= self.AREA_MIN_ACRES:
            fr = self._area_fraction(rings)
            if fr is not None:
                return fr
        pts = self.sample_points(rings, lon, lat, acres)
        if not pts:
            return None
        mask = self.inside_many([p[0] for p in pts], [p[1] for p in pts])
        return round(int(mask.sum()) / len(pts), 3)


class MappedArea:
    """Is a point inside FEMA's digital flood map? The union of the zone
    polygons pull_mapped_area returns, grown by GROW (about 5 m, the pull's
    generalisation) so a point in a sliver that generalising opens between two
    neighbouring zones still counts, and prepared for one vectorised
    contains_xy call. Both are kept small because both move the map's outer
    edge outward, and a parcel just over that edge must stay unknown. A
    centroid in a wider sliver reads as unmapped and stays unknown too, the
    safe way round."""
    GROW = 0.00005

    def __init__(self, polys: list):
        fi = FloodIndex(polys)
        self.np, self.shapely = fi.np, fi.shapely
        self.zones = len(fi.geoms)
        self.union = None
        if fi.union is not None:
            g = fi.union.buffer(self.GROW, quad_segs=2)
            self.shapely.prepare(g)
            self.union = g

    def inside_many(self, xs, ys):
        """Boolean array: is each (x, y) inside FEMA's mapped area."""
        np = self.np
        xs = np.asarray(xs, dtype=float); ys = np.asarray(ys, dtype=float)
        if self.union is None or not len(xs):
            return np.zeros(len(xs), dtype=bool)
        return self.shapely.contains_xy(self.union, xs, ys)


def points_in_parcel_fast(rings: list, ladder=(9, 17, 33), want: int = 12) -> list:
    """landingest._points_in_parcel with the ring test vectorised.

    Same grid ladder, same `want`, same fallback to []; the inside test is
    even-odd across the parcel's rings exactly as the reference does it (a
    second ring may be a hole OR a second part, and parity handles both), but
    computed for the whole grid at once with shapely.contains_xy.
    """
    import numpy as np
    import shapely
    from shapely.geometry import Polygon
    from landingest import _ring_bbox
    xmin, ymin, xmax, ymax = _ring_bbox(rings)
    polys = []
    for r in rings:
        if len(r) >= 4:
            try:
                g = Polygon(r)
                polys.append(g if g.is_valid else g.buffer(0))
            except Exception:
                pass
    if not polys:
        return _points_in_parcel(rings, ladder, want)
    pts: list = []
    for n in ladder:
        gx = xmin + (xmax - xmin) * (np.arange(n) + 0.5) / n
        gy = ymin + (ymax - ymin) * (np.arange(n) + 0.5) / n
        X, Y = np.meshgrid(gx, gy, indexing="ij")
        X = X.ravel(); Y = Y.ravel()
        parity = np.zeros(len(X), dtype=int)
        for g in polys:
            parity += shapely.contains_xy(g, X, Y).astype(int)
        inside = (parity % 2) == 1
        pts = list(zip(X[inside].tolist(), Y[inside].tolist()))
        if len(pts) >= want:
            return pts
    return pts if len(pts) >= 4 else []


# ------------------------------------------------------------------- slope ---

def slope_points(rec: dict) -> list:
    """The points to sample for one parcel: inside its polygon when we have one."""
    rings = outline_rings(rec)
    lon, lat = rec.get("location.lon"), rec.get("location.lat")
    if rings:
        pts = _points_in_parcel(rings, want=4)[:SLOPE_PTS_PER_PARCEL]
        if pts:
            return [[x, y] for x, y in pts]
    if lon is None or lat is None:
        return []
    acres = rec.get("parcel.gross_acres") or 40.0
    side = math.sqrt(max(acres, 1.0) * 4046.86)
    h = side / 2
    dlat, dlon = h / 111320.0, h / (111320.0 * max(math.cos(math.radians(lat)), 0.1))
    n = 3
    return [[lon - dlon + 2 * dlon * a / (n - 1), lat - dlat + 2 * dlat * b / (n - 1)]
            for a in range(n) for b in range(n)][:SLOPE_PTS_PER_PARCEL]


def sample_batch(points: list) -> list | None:
    """Elevations for a multipoint batch, re-indexed to REQUEST order.

    The service does NOT answer in request order. It returns samples sorted by
    VALUE, and identifies each one only by its `locationId` -- the index of the
    input point it belongs to. Reading the array positionally hands every parcel
    in the batch a contiguous slice of the batch's sorted elevations instead of
    its own points, so a 1.5-acre lot came back with 156 m of relief and a 201%
    slope. Verified directly: five points spread across Burnet returned
    locationIds 3, 2, 0, 4, 1, values ascending.

    This is invisible to any test that batches ONE parcel at a time. min/max of
    a set does not care about order, so a single-parcel batch is exactly right
    and a multi-parcel batch is exactly wrong -- the corruption only appears at
    the scale the tool exists for. Same family as ArcGIS paging without
    orderByFields: the service is free to reorder, and silence is not agreement.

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
    if s is None:
        return None
    out: list = [None] * len(points)
    seen = 0
    for x in s:
        try:
            i = int(x["locationId"])
            v = float(x["value"])
        except (TypeError, ValueError, KeyError):
            continue
        if not 0 <= i < len(points):
            return None                  # unusable answer; do not guess an index
        out[i] = v if -500 < v < 9000 else None
        seen += 1
    # A point over NoData is legitimately absent, so a short answer is fine --
    # but an answer that covers almost nothing means something else went wrong.
    return out if seen >= max(1, len(points) // 2) else None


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
    lost = {"batch": 0, "thin": 0}

    def flush():
        """Send the pending batch. Retries, because one dropped request loses
        every parcel in it -- 40 of 400 vanished from a shortlist run this way,
        and the only sign was a total that nobody had a reference to compare
        against. A resume would have picked them up, but only if someone noticed
        to re-run."""
        nonlocal batch_pts, batch_map, n_req
        if not batch_pts:
            return
        vals = None
        for attempt in range(3):
            vals = sample_batch(batch_pts)
            n_req += 1
            if vals is not None:
                break
            time.sleep(1.5 * (attempt + 1))
        if vals is None:
            lost["batch"] += len(batch_map)
        else:
            for apn, lo, hi in batch_map:
                got = [v for v in vals[lo:hi] if v is not None]
                if len(got) >= 2:
                    done[apn] = [min(got), max(got)]
                else:
                    lost["thin"] += 1        # too few valid points to bound relief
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
        # Reconcile unconditionally against what was asked for. A bare total is
        # a number with nothing to disagree with, which is how 40 missing
        # parcels read as a successful run.
        # Count what THIS run resolved, not the cache total: on a resume the
        # cache already holds earlier parcels, and comparing the two produced a
        # cheerful "resolved 410 of 40 (1025%)".
        want = len(todo)
        got_now = sum(1 for a, _ in todo if a in done)
        print(f"  sampled {got_now:,} parcels in {n_req:,} requests"
              f" ({(time.time()-t0)/60:.1f} min)          ")
        print(f"  requested {want:,} · resolved {got_now:,} "
              f"({100.0*got_now/max(want,1):.1f}%) · {len(done):,} in cache")
        if lost["batch"] or lost["thin"]:
            print(f"  unresolved: {lost['batch']:,} lost to failed requests, "
                  f"{lost['thin']:,} with too few valid points "
                  f"— re-run to retry (the cache resumes)")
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
        rings = outline_rings(rec)
        if rings:
            m2 = _ring_area_m2(rings, rec["location.lat"])
        else:
            m2 = (rec.get("parcel.gross_acres") or 40.0) * 4046.86
        side = math.sqrt(max(m2, 100.0))
        rec["parcel.avg_slope_pct"] = round((hi - lo) / side * 100, 1)
        n += 1
    return n


# --------------------------------------------------------------------- cli ---

def shortlist_apns(county: str, data: dict, n: int, cad_dir: str) -> list:
    """The N highest-scoring parcels that currently pass every gate.

    Slope over a whole county is hours; over the parcels a buyer would actually
    look at it is minutes. Running the shortlist first answers the question that
    decides whether the full pass is worth it -- does slope move the ranking? --
    at 1% of the cost.

    The selection deliberately uses the score as it stands BEFORE slope, so it
    is a fair 'what would we have shown you' set. Parcels already gated out are
    excluded: slope cannot un-fail a terminal gate, so sampling them buys
    nothing.
    """
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "etl")))
    from load_cad_local import record_to_row, COLUMNS       # noqa: E402
    from landfeeds import load_live                         # noqa: E402
    import score_to_db as s2d                               # noqa: E402

    spec = load_live(os.path.abspath(os.path.join(cad_dir, "..", "county_rules.yaml")))
    ranked = []
    for apn, rec in data.items():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        row = dict(zip(COLUMNS, record_to_row(county, apn, rec)))
        sc = s2d.score_row(spec, row, "develop_and_sell_lots")
        if sc.get("score") is None or sc.get("gates_passed") is False:
            continue
        if sc.get("conduct") == "SENSITIVE":
            continue
        ranked.append((sc["score"], apn))
    ranked.sort(reverse=True)
    return [apn for _, apn in ranked[:n]]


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
    ap.add_argument("--leads", action="store_true",
                    help="restrict to the county's value-screen leads — the "
                         "parcels the product actually shows. A full county is "
                         "~20 min of flood alone (12 h statewide); the leads "
                         "are minutes, and they are what the map serves.")
    ap.add_argument("--shortlist", type=int, metavar="N",
                    help="sample slope for only the N best-scoring passing "
                         "parcels (minutes, not hours). Shares the same cache "
                         "as a full run, so a later --slope resumes from it.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    args = ap.parse_args()
    if not (args.flood or args.slope):
        ap.error("pick --flood, --slope, or both")

    cad = os.path.abspath(os.path.join(args.cad_dir, f"{args.county}.json"))
    # Streamed, not loaded: the pass reads centroids, rings, acreage and its
    # own two fields; a giant county loaded whole is eight gigabytes. Only
    # the mode's own field is dropped first, so a flood run never erases the
    # slope a shortlist run sampled, and untouched records keep their values.
    if args.slope or args.shortlist:
        data, _stamp = cadio.read(cad)          # the shortlist scores whole records; it is a hand-run mode on one county
    else:
        data, _stamp = cadio.read_lite(cad, ("location.lon", "location.lat", "rings", "parcel.part_rings", "parcel.gross_acres",
                                             "parcel.avg_slope_pct", "parcel.sfha_fraction"))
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
        # FEMA's mapped area is its zone polygons, never the panel rectangles
        # (pull_mapped_area). The old rule's panel caches are not read.
        mcache = os.path.join(os.path.dirname(cad), f".mapped_{args.county}.json")
        if os.path.exists(mcache):
            with open(mcache) as fh:
                zones = json.load(fh)
        else:
            zones = pull_mapped_area(county_bbox(data))
            with open(mcache, "w") as fh:
                json.dump(zones, fh)
        pidx = MappedArea(zones)
        print(f"FEMA zone polygons (the mapped area): {len(zones):,}")
        # Same scope rule as slope: a full county is ~20 minutes of pure
        # point-in-polygon and the product only shows the leads.
        scope = data
        if args.leads:
            scr = os.path.join(os.path.dirname(cad), f"{args.county}.value_screen.json")
            if not os.path.exists(scr):
                raise SystemExit(f"--leads needs {os.path.basename(scr)} — "
                                 "run bulk/value_screen.py first")
            with open(scr) as fh:
                lead_apns = [t["apn"] for t in json.load(fh).get("targets", [])]
            scope = {a: data[a] for a in lead_apns if a in data}
            print(f"leads: {len(scope):,} of {parcels:,} parcels")
        vals, clipped, unmapped = [], 0, 0
        # Map coverage for every parcel in one vectorised query, not one
        # point-in-polygon call per parcel.
        recs = [rec for rec in scope.values()
                if isinstance(rec, dict) and rec.get("location.lon") is not None]
        covered = pidx.inside_many([r["location.lon"] for r in recs],
                                   [r["location.lat"] for r in recs])
        mapped = []
        for rec, cov in zip(recs, covered):
            # Outside FEMA's zones there is no measurement to make. Leave
            # the field ABSENT so the gate reports UNKNOWN rather than passing
            # on a zero nobody measured.
            if not cov:
                unmapped += 1
                rec.pop("parcel.sfha_fraction", None)
                continue
            mapped.append(rec)
        # Every mapped parcel's sample points in one query, in chunks that keep
        # the point array around a few million entries.
        CHUNK = 20000
        for s in range(0, len(mapped), CHUNK):
            part = mapped[s:s + CHUNK]
            fracs = idx.fractions_many([(rec.get("rings"), rec["location.lon"], rec["location.lat"],
                                         rec.get("parcel.gross_acres"), rec.get("parcel.part_rings")) for rec in part])
            for rec, fr in zip(part, fracs):
                if fr is not None:
                    rec["parcel.sfha_fraction"] = fr
                    vals.append(fr)
                    if rec.get("rings"):
                        clipped += 1
        vals.sort()
        print(f"\n{args.county} flood: {len(vals):,} parcels measured, "
              f"{unmapped:,} outside FEMA's mapped area (left UNKNOWN)")
        print(f"  clipped to the actual polygon : {clipped:,} ({100*clipped/max(len(vals),1):.0f}%)")
        print(f"  any floodplain at all         : {sum(1 for v in vals if v > 0):,}")
        print(f"  over 60% (terminal gate)      : {sum(1 for v in vals if v > 0.60):,}")
        if vals:
            print(f"  median {vals[len(vals)//2]:.3f} · p90 {vals[9*len(vals)//10]:.3f}")

    if args.slope:
        cache = os.path.join(os.path.dirname(cad), f".elev_{args.county}.json")
        target = data
        if args.leads:
            scr = os.path.join(os.path.dirname(cad), f"{args.county}.value_screen.json")
            if not os.path.exists(scr):
                raise SystemExit(f"--leads needs {os.path.basename(scr)} — "
                                 "run bulk/value_screen.py first")
            with open(scr) as fh:
                apns = [t["apn"] for t in json.load(fh).get("targets", [])]
            target = {a: data[a] for a in apns if a in data}
            print(f"leads: {len(target):,} of {parcels:,} parcels")
        elif args.shortlist:
            apns = shortlist_apns(args.county, data, args.shortlist,
                                  os.path.dirname(cad))
            target = {a: data[a] for a in apns}
            print(f"shortlist: {len(target):,} of {parcels:,} parcels "
                  f"(top scorers that pass every gate)")
        run_slope(target, cache)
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
    cadio.stamp(cad, data, _stamp, drop=(("parcel.sfha_fraction",) if args.flood else ()) + (("parcel.avg_slope_pct",) if args.slope else ()))
    print(f"\nwrote {cad}")


if __name__ == "__main__":
    main()
