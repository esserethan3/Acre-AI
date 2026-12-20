"""Units, and the conversions the subsurface module uses, each stated once.

Lengths are kept in international feet (0.3048 m exactly), the unit of the Railroad Commission's filings. A US survey
foot (1200/3937 m) differs by two parts in a million: 0.02 ft over a 10,000 ft well, below any figure here. Angles are
kept in degrees and converted to radians only inside a calculation. Volumes are kept as reported (FracFocus reports
base water in US gallons, the Railroad Commission oil in 42-gallon barrels) and converted only on display.
"""

from __future__ import annotations

import math

FT_PER_M = 1.0 / 0.3048
M_PER_FT = 0.3048
GAL_PER_BBL = 42.0  # US oil barrel
GAL_PER_ACRE_FT = 325_851.43188  # 43,560 cubic feet x 7.48051948 gallons a cubic foot
GAL_PER_M3 = 264.17205236  # 1 cubic metre in US gallons
MIN_PER_DAY = 1440.0
SQFT_PER_ACRE = 43_560.0


def ft(m: float) -> float:
    return m * FT_PER_M


def m(ft_: float) -> float:
    return ft_ * M_PER_FT


def rad(deg: float) -> float:
    return math.radians(deg)


def deg(rad_: float) -> float:
    return math.degrees(rad_)


def wrap360(a: float) -> float:
    """An azimuth on [0, 360)."""
    v = math.fmod(a, 360.0)
    if v < 0:
        v += 360.0
    return 0.0 if v == 360.0 else v


def azimuth_delta(a: float, b: float) -> float:
    """The signed change from azimuth a to b, on (-180, 180]: 359 to 1 is +2, never -358."""
    d = math.fmod(b - a, 360.0)
    if d <= -180.0:
        d += 360.0
    elif d > 180.0:
        d -= 360.0
    return d


# --- volumes -----------------------------------------------------------------------------------------------------
VOLUME_UNITS = {
    "gal": 1.0,
    "bbl": GAL_PER_BBL,
    "acre_ft": GAL_PER_ACRE_FT,
    "m3": GAL_PER_M3,
}
RATE_UNITS = {  # gallons a minute per unit
    "gpm": 1.0,
    "gpd": 1.0 / MIN_PER_DAY,
    "bpd": GAL_PER_BBL / MIN_PER_DAY,
    "acre_ft_per_yr": GAL_PER_ACRE_FT / (365.25 * MIN_PER_DAY),
    "m3_per_day": GAL_PER_M3 / MIN_PER_DAY,
}


def volume(value: float, frm: str, to: str) -> float:
    """A volume from one unit to another: gal, bbl, acre_ft, m3."""
    if frm not in VOLUME_UNITS or to not in VOLUME_UNITS:
        raise KeyError(f"volume units are {sorted(VOLUME_UNITS)}: {frm!r} -> {to!r}")
    return value * VOLUME_UNITS[frm] / VOLUME_UNITS[to]


def rate(value: float, frm: str, to: str) -> float:
    """A rate from one unit to another: gpm, gpd, bpd, acre_ft_per_yr, m3_per_day."""
    if frm not in RATE_UNITS or to not in RATE_UNITS:
        raise KeyError(f"rate units are {sorted(RATE_UNITS)}: {frm!r} -> {to!r}")
    return value * RATE_UNITS[frm] / RATE_UNITS[to]


def volumes_all(gallons: float) -> dict:
    """One volume in every unit, for a figure shown once and converted on the page."""
    return {u: gallons / f for u, f in VOLUME_UNITS.items()}


def rate_over(gallons: float, days: float) -> dict:
    """A volume delivered evenly over a number of days, as a rate in every unit: a stated assumption, not a
    schedule (a completion takes its water in a few days of pumping, and storage evens the draw)."""
    if not days or days <= 0:
        raise ValueError("days must be positive")
    gpm = gallons / (days * MIN_PER_DAY)
    return {u: rate(gpm, "gpm", u) for u in RATE_UNITS}
