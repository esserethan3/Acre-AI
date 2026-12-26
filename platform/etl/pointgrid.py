"""A bucket grid over a list of points for the render-time "nearest within a
radius" lookups the water layers share (PWS sources, outfalls, groundwater
contamination cases), and the one distance every water layer measures with.
Each layer module keeps its own file, meaning and site line; this only finds
the points.

DISTANCE. Metres along the GRS80 ellipsoid: the geodesic between two points,
by pyproj's Geod (Karney's algorithm, exact to the nanometre). Until round 7
(step 62) the layers measured on a sphere of the mean radius, which in Texas
makes north-south distances 0.20-0.37% too long and east-west ones about 0.2%
too short: up to about 30 m at 5 miles, enough to put a point on the wrong
side of a ring. The positions are NAD83 or WGS84, whose ellipsoids differ by
a tenth of a millimetre in the semi-minor axis, so GRS80 serves both.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from pyproj import Geod

GEOD = Geod(ellps="GRS80")
MILE_M = 1609.344
CELL = 0.1                      # degrees
# A metre bound for a latitude gap alone: no ellipsoidal distance is shorter than the latitude difference times the
# smallest meridian radius, a(1 - e^2), the equator's. A cheap pre-filter that uses it never drops a nearer point.
MERIDIAN_MIN_M = 6_335_439.327
# The same bound in metres per degree of latitude (110,574 m, the equator's): a box half-height of radius / this always
# reaches the ring due north and south. 111,320 m, which some boxes used, falls about 0.4% short in Texas.
M_PER_DEG_LAT_MIN = MERIDIAN_MIN_M * math.pi / 180.0
_A, _E2 = 6_378_137.0, 0.006_694_380_022_90          # GRS80's semi-major axis and first eccentricity squared


def distance_m(lat1, lon1, lat2, lon2) -> float:
    """Metres between two points (degrees) along the GRS80 ellipsoid."""
    return GEOD.inv(lon1, lat1, lon2, lat2)[2]


def distances_m(lat, lon, lats, lons):
    """Metres from one point to many (numpy arrays of degrees) along the GRS80 ellipsoid, as a numpy array."""
    import numpy as np
    lats, lons = np.asarray(lats, dtype=float), np.asarray(lons, dtype=float)
    if not lats.size:
        return np.asarray([], dtype=float)
    return np.asarray(GEOD.inv(np.full(lats.shape, float(lon)), np.full(lats.shape, float(lat)), lons, lats)[2], dtype=float)


def local_m_per_deg(lat) -> tuple[float, float]:
    """(east, north) metres per degree at a latitude on GRS80, from the radii of curvature: for a flat frame over a few
    miles, such as a point-to-segment or point-to-boundary distance, where it matches the geodesic to a fraction of a
    metre."""
    s = math.sin(math.radians(lat))
    w = math.sqrt(1.0 - _E2 * s * s)
    k = math.pi / 180.0
    return (_A / w) * math.cos(math.radians(lat)) * k, (_A * (1.0 - _E2) / w ** 3) * k


def nearest_side(ax, ay, dx, dy) -> float:
    """How near the origin of a flat frame the nearest of many sides comes, each from (ax, ay) along (dx, dy), all four
    as arrays; inf where there is none. The nearest one is measured by itself, as one side alone would be."""
    import numpy as np
    ll = dx * dx + dy * dy
    t = np.clip(np.divide(-(ax * dx + ay * dy), ll, out=np.zeros(len(ll)), where=ll != 0), 0.0, 1.0)
    px, py = ax + t * dx, ay + t * dy
    far = px * px + py * py
    near = np.nonzero(far <= far.min(initial=math.inf) * (1 + 1e-12))[0].tolist()
    return min((math.hypot(float(px[i]), float(py[i])) for i in near), default=math.inf)


def distance_rad_m(phi1, lam1, phi2, lam2) -> float:
    """The same, for modules that keep their points in radians."""
    return GEOD.inv(math.degrees(lam1), math.degrees(phi1), math.degrees(lam2), math.degrees(phi2))[2]


class Points:
    """Points held as two arrays of degrees, the row behind each read only when it is asked for: what grid and within
    take in place of a list of rows, for a store whose rows are kept packed (packedrows)."""

    def __init__(self, lats, lons, row):
        self.lats, self.lons, self._row = lats, lons, row

    def __len__(self) -> int:
        return len(self.lats)

    def __getitem__(self, i) -> Any:
        n = len(self)
        if isinstance(i, slice):
            return [self._row(j) for j in range(*i.indices(n))]
        if not -n <= i < n:
            raise IndexError(i)
        return self._row(i % n)

    def __iter__(self):
        return (self._row(i) for i in range(len(self.lats)))

    def __add__(self, other):
        """These points, and then the other's."""
        import numpy as np
        n = len(self)
        return Points(np.concatenate([self.lats, other.lats]), np.concatenate([self.lons, other.lons]),
                      lambda i: self[i] if i < n else other[i - n])

    @classmethod
    def of(cls, rows, lat="lat", lon="lon", keep=None):
        """The packed rows that have a place, and that keep (an array of true and false) keeps, in their order; none
        where the store has no such table."""
        import numpy as np
        if not rows:
            return cls(np.zeros(0), np.zeros(0), None)
        la, lo = rows.at[lat], rows.at[lon]
        ok = ~(np.isnan(la) | np.isnan(lo))
        ix = np.nonzero(ok if keep is None else ok & np.asarray(keep, dtype=bool))[0]
        return cls(la[ix], lo[ix], lambda i: rows[int(ix[i])])


class Cells(Mapping):
    """{(row, col): [index]}, the indexes in their order, held as two arrays: grid's answer for a Points."""
    WIDE = 1 << 20                               # more columns than any cell size here gives the globe

    def __init__(self, rows, cols, index=None):
        """rows and cols: the cell of each entry, whose index is its place, or as given."""
        import numpy as np
        key = np.asarray(rows, dtype=np.int64) * self.WIDE + np.asarray(cols, dtype=np.int64) + self.WIDE // 2
        order = np.argsort(key, kind="stable")
        self._key = key[order]
        self._at = (order if index is None else np.asarray(index)[order]).astype(np.int32)

    def box(self, r0: int, r1: int, c0: int, c1: int) -> list:
        """Every index in the rows r0 to r1 and the columns c0 to c1, row by row and column by column."""
        import numpy as np
        half = self.WIDE // 2                    # a cell off the globe holds nothing, and its key would be another's
        r0, r1, c0, c1 = max(r0, -half), min(r1, half), max(c0, -half), min(c1, half - 1)
        if r0 > r1 or c0 > c1:
            return []
        a = np.arange(r0, r1 + 1, dtype=np.int64) * self.WIDE + half
        first, last = self._key.searchsorted(a + c0), self._key.searchsorted(a + c1, side="right")
        return [i for x, z in zip(first.tolist(), last.tolist()) if x < z for i in self._at[x:z].tolist()]

    def __getitem__(self, k):
        got = self.box(k[0], k[0], k[1], k[1])
        if not got:
            raise KeyError(k)
        return got

    def _cells(self):
        import numpy as np
        return np.unique(self._key)

    def __iter__(self):
        return ((k // self.WIDE, k % self.WIDE - self.WIDE // 2) for k in self._cells().tolist())

    def __len__(self) -> int:
        return len(self._cells())


def grid(points) -> Mapping:
    """{(row, col): [index]} over points carrying lat and lon."""
    if isinstance(points, Points):
        import numpy as np
        return Cells(np.floor(points.lats / CELL), np.floor(points.lons / CELL))
    g: dict = {}
    for i, p in enumerate(points):
        try:
            g.setdefault((int(math.floor(p["lat"] / CELL)), int(math.floor(p["lon"] / CELL))), []).append(i)
        except (KeyError, TypeError, ValueError):
            continue
    return g


def within(points, g: Mapping, lat, lon, radius_m: float) -> list:
    """[(index, metres)] for every point inside the radius, nearest first;
    [] for bad coordinates."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    if not (math.isfinite(la) and math.isfinite(lo)):
        return []
    span = int(math.ceil(radius_m / (111_320.0 * CELL))) + 1
    r0, c0 = int(math.floor(la / CELL)), int(math.floor(lo / CELL))
    if isinstance(g, Cells):
        near = g.box(r0 - span, r0 + span, c0 - span, c0 + span)
    else:
        near = [i for r in range(r0 - span, r0 + span + 1) for c in range(c0 - span, c0 + span + 1)
                for i in g.get((r, c), ())]
    if isinstance(points, Points):
        out = [(i, d) for i, d in zip(near, distances_m(la, lo, points.lats[near], points.lons[near]).tolist())
               if d < radius_m] if near else []
    else:
        out = []
        for i in near:
            p = points[i]
            d = distance_m(la, lo, p["lat"], p["lon"])
            if d < radius_m:
                out.append((i, d))
    out.sort(key=lambda t: t[1])
    return out


def rows_within(points, g: Mapping, lat, lon, radius_m: float) -> list:
    """[(point, metres)]: what within finds, each point's row in place of its index. The rows are read in the order
    filed, so that a block of a packed table is read once, not again each time the nearest-first order returns to it."""
    hits = within(points, g, lat, lon, radius_m)
    rows = {i: points[i] for i in sorted(i for i, _d in hits)}
    return [(rows[i], d) for i, d in hits]
