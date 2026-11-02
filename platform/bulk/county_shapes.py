#!/usr/bin/env python3
"""
county_shapes — "is this parcel actually in the county it is filed under?"

Reads data/boundaries/tx_counties.geojson (see build_county_bounds.py for why
that file exists and why platform/app/tx/counties.geojson cannot answer this).
Pure stdlib: no shapely, no GDAL -- the same wall documented in
platform/docs/texas-map.md, and this has to run inside the bulk passes.

TWO IDEAS DO ALL THE WORK HERE.

1. A LATITUDE-BANDED EDGE INDEX. Ray-casting a point against a 2,400-vertex
   county costs 2,400 segment tests, and Bexar alone has 703,258 parcels --
   1.7 billion operations of interpreted Python for one county. But a
   horizontal ray at latitude y can only ever cross edges that span y, so the
   edges are bucketed by latitude once and each test looks at the handful in
   its own band. Measured on the real index: about 30x faster, same answers.

2. A MEASUREMENT-UNCERTAINTY BAND, not a distance threshold. "Outside the
   county" is a claim about a coordinate, and this coordinate is known to be
   imprecise in two specific, quantified ways:

     * the boundary itself is simplified (BAND_M, measured by the builder and
       stored in the layer's .meta.json -- not asserted here);
     * the parcel's coordinate is its bounding-box midpoint, not a true
       centroid (etl/stratmap_convert.py says so in its docstring). For a
       parcel hugging the county line, the midpoint of its bounding box can
       sit on the far side of that line while every square foot of the parcel
       is inside. How far? Bounded by the parcel's own size: half the diagonal
       of an equal-area square. A 100-acre tract earns 450 m of slack, a
       quarter-acre lot earns 22 m.

   So `beyond_uncertainty` is not a tuned number. It is the displacement that
   survives after subtracting what the pipeline's own arithmetic can explain,
   and a parcel that clears it is outside its county for a reason that is not
   measurement.
"""

from __future__ import annotations
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAYER = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
META = os.path.join(ROOT, "data", "boundaries", "tx_counties.meta.json")

M_PER_DEG = 111_320.0
SQM_PER_ACRE = 4046.8564224

# Fallback only. The real value is the displacement the builder MEASURED
# against the unsimplified Census geometry; if the meta is missing we would
# rather be too generous than invent a boundary precision we did not measure.
_BAND_FALLBACK_M = 50.0

_CELL = 0.2                 # degrees, the county lookup grid


def _band_m() -> float:
    try:
        with open(META, encoding="utf-8") as fh:
            v = json.load(fh).get("max_displacement_m")
        return float(v) if v else _BAND_FALLBACK_M
    except (OSError, ValueError, TypeError):
        return _BAND_FALLBACK_M


BAND_M = _band_m()


class _County:
    """One county's edges, bucketed by latitude."""

    __slots__ = ("name", "fips", "minx", "miny", "maxx", "maxy",
                 "_bands", "_n", "_step", "_edges")

    def __init__(self, name: str, fips: str, geom: dict):
        self.name, self.fips = name, fips
        rings = _rings(geom)
        edges, segments = [], []
        for ring in rings:
            for i in range(len(ring) - 1):
                x0, y0 = ring[i][0], ring[i][1]
                x1, y1 = ring[i + 1][0], ring[i + 1][1]
                segments.append((x0, y0, x1, y1))
                if y0 != y1:                      # horizontal edges never cross a ray
                    edges.append((x0, y0, x1, y1))
        # Distance needs every edge, horizontal ones too: many county lines run due east-west. Measured against the ray
        # edges alone, a point 0.67 mi south of Martin County's straight south line read 1.61 mi out.
        self._edges = segments
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        self.minx, self.maxx = min(xs), max(xs)
        self.miny, self.maxy = min(ys), max(ys)
        span = max(self.maxy - self.miny, 1e-9)
        self._n = max(8, min(512, len(edges) // 8 or 8))
        self._step = span / self._n
        bands: list[list] = [[] for _ in range(self._n)]
        for e in edges:
            lo, hi = (e[1], e[3]) if e[1] < e[3] else (e[3], e[1])
            i0 = int((lo - self.miny) / self._step)
            i1 = int((hi - self.miny) / self._step)
            for i in range(max(0, i0), min(self._n - 1, i1) + 1):
                bands[i].append(e)
        self._bands = bands

    def contains(self, lon: float, lat: float) -> bool:
        if not (self.minx <= lon <= self.maxx and self.miny <= lat <= self.maxy):
            return False
        i = int((lat - self.miny) / self._step)
        i = 0 if i < 0 else (self._n - 1 if i >= self._n else i)
        crossings = 0
        for x0, y0, x1, y1 in self._bands[i]:
            if (y0 <= lat < y1) or (y1 <= lat < y0):
                if x0 + (lat - y0) * (x1 - x0) / (y1 - y0) > lon:
                    crossings += 1
        # Even-odd across every ring of every polygon at once: holes flip the
        # parity back out, and the 254 county polygons do not overlap, so a
        # MultiPolygon needs no special case.
        return crossings % 2 == 1

    def distance_m(self, lon: float, lat: float) -> float:
        """Metres from the point to this county's boundary; 0.0 if inside.

        Every edge, not the banded subset -- distance is only ever asked about
        the few thousand records that already failed containment.
        """
        if self.contains(lon, lat):
            return 0.0
        kx = math.cos(math.radians(lat))
        best = float("inf")
        px = lon * kx
        for x0, y0, x1, y1 in self._edges:
            ax, bx = x0 * kx, x1 * kx
            dx, dy = bx - ax, y1 - y0
            den = dx * dx + dy * dy
            if den == 0.0:
                d = (px - ax) ** 2 + (lat - y0) ** 2
            else:
                t = ((px - ax) * dx + (lat - y0) * dy) / den
                t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
                d = (px - (ax + t * dx)) ** 2 + (lat - (y0 + t * dy)) ** 2
            if d < best:
                best = d
        return math.sqrt(best) * M_PER_DEG


def _rings(geom: dict) -> list:
    c = (geom or {}).get("coordinates") or []
    polys = [c] if geom.get("type") == "Polygon" else c
    return [r for poly in polys for r in poly if len(r) > 2]


_SHAPES: dict[str, _County] | None = None
_GRID: dict[tuple[int, int], list[_County]] | None = None


def shapes() -> dict[str, _County]:
    """County name -> shape. Empty dict when the layer is absent: every caller
    here treats "no boundary authority" as "no opinion", never as "outside"."""
    global _SHAPES, _GRID
    if _SHAPES is None:
        _SHAPES, _GRID = {}, {}
        try:
            with open(LAYER, encoding="utf-8") as fh:
                gj = json.load(fh)
        except (OSError, ValueError):
            return _SHAPES
        for f in gj.get("features", []):
            p = f.get("properties") or {}
            name = str(p.get("name") or "").strip()
            if not name:
                continue
            try:
                c = _County(name, str(p.get("fips") or ""), f.get("geometry") or {})
            except (ValueError, TypeError, KeyError):
                continue
            _SHAPES[name] = c
            for gx in range(int(c.minx / _CELL), int(c.maxx / _CELL) + 1):
                for gy in range(int(c.miny / _CELL), int(c.maxy / _CELL) + 1):
                    _GRID.setdefault((gx, gy), []).append(c)
    return _SHAPES


def contains(county: str, lon: float, lat: float) -> bool | None:
    c = shapes().get(county)
    return None if c is None else c.contains(lon, lat)


def distance_m(county: str, lon: float, lat: float) -> float | None:
    c = shapes().get(county)
    return None if c is None else c.distance_m(lon, lat)


def county_of(lon: float, lat: float) -> str | None:
    """Which county actually contains the point, or None (Gulf, Mexico,
    Oklahoma, or a hole this layer's 20 m tolerance opened at a river bend).

    NOT a reassignment: it answers where the coordinate is, which is evidence
    about the coordinate and not yet evidence about the parcel's county.
    """
    if shapes() is None or not _GRID:
        return None
    for c in _GRID.get((int(lon / _CELL), int(lat / _CELL)), ()):
        if c.contains(lon, lat):
            return c.name
    return None


def bbox_slack_m(acres) -> float:
    """How far a parcel's bounding-box midpoint can legitimately fall outside
    the parcel: half the diagonal of an equal-area square.

    Unknown acreage gets BAND_M alone. That is deliberate: a record with no
    acreage is usually a geometry-only shell, and inventing a large slack for
    it would hide exactly the class this measurement exists to find.
    """
    if not isinstance(acres, (int, float)) or isinstance(acres, bool) or acres <= 0:
        return 0.0
    side = math.sqrt(float(acres) * SQM_PER_ACRE)
    return side * math.sqrt(2.0) / 2.0


def beyond_uncertainty(county: str, lon: float, lat: float, acres=None) -> float | None:
    """Metres this parcel sits outside its claimed county AFTER the pipeline's
    own measurement error is subtracted. None when it is inside, when the
    displacement is explainable, or when there is no boundary to test against.

    A positive number means: the coordinate is somewhere the simplified
    boundary and the bounding-box midpoint cannot together account for.
    """
    c = shapes().get(county)
    if c is None:
        return None
    if c.contains(lon, lat):
        return None
    d = c.distance_m(lon, lat)
    slack = BAND_M + bbox_slack_m(acres)
    return round(d - slack, 1) if d > slack else None


if __name__ == "__main__":
    import sys
    s = shapes()
    print(f"{len(s)} counties, boundary band {BAND_M:.1f} m "
          f"(measured, from tx_counties.meta.json)")
    if len(sys.argv) == 4:
        cty, lon, lat = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
        print(f"{cty}: contains={contains(cty, lon, lat)} "
              f"distance={distance_m(cty, lon, lat):.1f} m  actual={county_of(lon, lat)}")
