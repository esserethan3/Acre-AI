"""
polytree — which polygon is each point in, for every point at once.

    tree = PolyTree(features)                # GeoJSON features (Polygon / MultiPolygon)
    tree.first_many(lons, lats)              # [properties or None] per point
    tree.all_many(lons, lats)                # [[properties, ...]] per point

The intake passes used to walk each candidate polygon's rings once per
parcel (landoverlay's grid, soil_bulk's Grid). That is fine for a county of
30,000 parcels and ten cities; it is thirteen minutes for Collin's soil and
most of an hour for Dallas's cities. shapely's STRtree answers the same
question in C for all points in one call — same polygons, same answer,
seconds. Where shapely is missing the ring walk is used instead, so a
machine without it is slow, not wrong.
"""
from __future__ import annotations
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class PolyTree:
    def __init__(self, features, bbox: tuple | None = None):
        """features: GeoJSON features. bbox (xmin, ymin, xmax, ymax) drops the
        ones that cannot touch the county before the tree is built."""
        self.props, self.geoms, self._fallback = [], [], []
        # Accounting: an invalid ring (a self-touching city limit, a bow-tie
        # wetland) is repaired with make_valid — buffer(0) can drop parts
        # silently — and counted; one that cannot be repaired is dropped and
        # counted too, so a county that lost polygons says so.
        self.repaired = self.dropped = 0
        try:
            from shapely import STRtree, make_valid
            from shapely.geometry import shape
        except ImportError:
            STRtree = shape = make_valid = None
        for f in features:
            g = f.get("geometry") if isinstance(f, dict) else None
            if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
                continue
            fb = f.get("bbox")
            if bbox and fb and (fb[2] < bbox[0] or fb[0] > bbox[2] or fb[3] < bbox[1] or fb[1] > bbox[3]):
                continue
            p = f.get("properties") or {}
            if shape is None or make_valid is None:
                self._fallback.append((p, g, fb))
                continue
            try:
                geom = shape(g)
                if not geom.is_valid:
                    geom = make_valid(geom)
                    self.repaired += 1
            except Exception:
                self.dropped += 1
                continue
            if geom.is_empty:
                self.dropped += 1
                continue
            self.props.append(p); self.geoms.append(geom)
        self.tree = STRtree(self.geoms) if (STRtree is not None and self.geoms) else None

    def all_many(self, lons, lats) -> list:
        n = len(lons)
        out = [[] for _ in range(n)]
        if self.tree is not None:
            import numpy as np, shapely
            pts = shapely.points(np.asarray(lons, dtype=float), np.asarray(lats, dtype=float))
            pi, gi = self.tree.query(pts, predicate="within")
            for a, b in zip(pi.tolist(), gi.tolist()):
                out[a].append(self.props[b])
            return out
        if self._fallback:                                  # no shapely: the ring walk
            from landoverlay import _in_geom
            for i, (lon, lat) in enumerate(zip(lons, lats)):
                for p, g, fb in self._fallback:
                    if fb and (lon < fb[0] or lon > fb[2] or lat < fb[1] or lat > fb[3]):
                        continue
                    if _in_geom(lon, lat, g):
                        out[i].append(p)
        return out

    def first_many(self, lons, lats) -> list:
        return [h[0] if h else None for h in self.all_many(lons, lats)]
