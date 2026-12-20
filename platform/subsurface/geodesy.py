"""The scene's local frame: feet east, north and up from an origin near the property, tied to the earth.

A browser draws in 32-bit floats, which hold seven significant digits: a well placed in metres of a statewide
projection (millions of units) would jitter by a foot or more. The scene is therefore drawn about a local origin, in
feet, and every position keeps its geographic coordinates beside the local ones, so nothing loses its place on the
earth. The local frame is a transverse Mercator projection centred on the origin with unit scale there: within ten
miles of it the distortion stays below one part in a million (a hundredth of a foot a mile), and its grid north is
true north on the origin's meridian. A well's azimuth measured in this frame differs from true north by the frame's
convergence at the well, which convergence() gives, so a direction is never off by the projection.

Horizontal datum: positions are read as WGS84. The Railroad Commission's Full Wellbore file gives WGS84; its bottom
spots come as NAD83, which in Texas sits within two metres of WGS84 (realisation-dependent), a difference kept in the
data dictionary rather than hidden. Vertical datum: elevations are the filings' feet above mean sea level, on whatever
datum the operator's surveyor used (most often NGVD29 on older wells, NAVD88 on newer), which can differ by a few feet;
a depth below sea level is said with that limit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from . import units

FT = 0.3048


@lru_cache(maxsize=64)
def _transformers(lat0: float, lon0: float):
    from pyproj import CRS, Transformer

    local = CRS.from_proj4(
        f"+proj=tmerc +lat_0={lat0:.9f} +lon_0={lon0:.9f} +k=1 +x_0=0 +y_0=0 +ellps=WGS84 +units=m +no_defs"
    )
    wgs = CRS.from_epsg(4326)
    return (Transformer.from_crs(wgs, local, always_xy=True), Transformer.from_crs(local, wgs, always_xy=True), local)


@dataclass(frozen=True)
class Frame:
    """A local frame: x feet east, y feet north of (lat0, lon0); z feet above sea level."""

    lat0: float
    lon0: float

    def to_local(self, lon: float, lat: float) -> tuple[float, float]:
        fwd, _, _ = _transformers(self.lat0, self.lon0)
        x, y = fwd.transform(lon, lat)
        return x / FT, y / FT

    def to_geo(self, x_ft: float, y_ft: float) -> tuple[float, float]:
        _, inv, _ = _transformers(self.lat0, self.lon0)
        lon, lat = inv.transform(x_ft * FT, y_ft * FT)
        return lon, lat

    def convergence(self, lon: float, lat: float) -> float:
        """Degrees from true north to the frame's grid north at a point (positive where grid north lies east of
        true north): add it to a grid azimuth for the true one."""
        from pyproj import Proj

        _, _, local = _transformers(self.lat0, self.lon0)
        f = Proj(local).get_factors(lon, lat)
        # pyproj gives the meridian convergence as the angle from grid north to true north
        return -float(f.meridian_convergence)

    def azimuth(self, a: tuple[float, float], b: tuple[float, float]) -> float:
        """The true azimuth from a to b (lon, lat pairs), through the frame and its convergence at a."""
        ax, ay = self.to_local(*a)
        bx, by = self.to_local(*b)
        grid = units.wrap360(math.degrees(math.atan2(bx - ax, by - ay)))
        return units.wrap360(grid + self.convergence(*a))

    def to_dict(self) -> dict:
        return {
            "lat0": self.lat0,
            "lon0": self.lon0,
            "units": "ft",
            "projection": "transverse Mercator on the origin, scale 1, WGS84 ellipsoid",
            "z": "feet above mean sea level, as the filings give elevations",
        }


def geodesic_ft(a: tuple[float, float], b: tuple[float, float]) -> float:
    """The ellipsoidal distance between two (lon, lat) points, in feet: the check on the local frame's distances."""
    from pyproj import Geod

    _, _, d = Geod(ellps="WGS84").inv(a[0], a[1], b[0], b[1])
    return d / FT
