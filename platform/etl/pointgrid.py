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


def distance_rad_m(phi1, lam1, phi2, lam2) -> float:
    """The same, for modules that keep their points in radians."""
    return GEOD.inv(math.degrees(lam1), math.degrees(phi1), math.degrees(lam2), math.degrees(phi2))[2]


def grid(points: list) -> dict:
    """{(row, col): [index]} over points carrying lat and lon."""
    g: dict = {}
    for i, p in enumerate(points):
        try:
            g.setdefault((int(math.floor(p["lat"] / CELL)), int(math.floor(p["lon"] / CELL))), []).append(i)
        except (KeyError, TypeError, ValueError):
            continue
    return g


def within(points: list, g: dict, lat, lon, radius_m: float) -> list:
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
    out = []
    for r in range(r0 - span, r0 + span + 1):
        for c in range(c0 - span, c0 + span + 1):
            for i in g.get((r, c), ()):
                p = points[i]
                d = distance_m(la, lo, p["lat"], p["lon"])
                if d < radius_m:
                    out.append((i, d))
    out.sort(key=lambda t: t[1])
    return out
