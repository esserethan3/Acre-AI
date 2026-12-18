"""A project's water demand in every unit a water conversation uses, with average and peak kept apart.

The units: gallons a minute (gpm), gallons a day (gpd), barrels a day (bbl/d, 42 US gallons), acre-feet a year
(afy, 325,851.43 gallons) and the total over the operating period. A demand stated in one unit is converted to the
others by fixed factors; nothing here is estimated. A peak is what the supply must deliver at once; an average is
what a district's annual figures and a well's reported yield are compared with.

Nothing here says water is available. It sizes the question to put to a district, a driller and an engineer.
"""
from __future__ import annotations

GAL_PER_ACRE_FOOT = 43_560 * 7.480519480519481          # 325,851.4286 US gallons: an acre one foot deep
GAL_PER_BARREL = 42.0
MIN_PER_DAY = 1440.0
DAYS_PER_YEAR = 365.0

UNITS = {"gpm": "gallons a minute", "gpd": "gallons a day", "bbl_per_day": "barrels a day (42 gallons)",
         "afy": "acre-feet a year", "mgd": "million gallons a day"}


def to_gpd(value: float, unit: str) -> float:
    """A rate in gallons a day."""
    if value is None or value < 0:
        raise ValueError("a demand is a number at or above nought")
    if unit == "gpd":
        return float(value)
    if unit == "gpm":
        return value * MIN_PER_DAY
    if unit == "bbl_per_day":
        return value * GAL_PER_BARREL
    if unit == "afy":
        return value * GAL_PER_ACRE_FOOT / DAYS_PER_YEAR
    if unit == "mgd":
        return value * 1_000_000.0
    raise ValueError(f"unit is one of {sorted(UNITS)}")


def rates(gpd: float) -> dict:
    """One rate in every unit."""
    return {"gpd": gpd, "gpm": gpd / MIN_PER_DAY, "bbl_per_day": gpd / GAL_PER_BARREL,
            "afy": gpd * DAYS_PER_YEAR / GAL_PER_ACRE_FOOT, "mgd": gpd / 1_000_000.0}


def profile(value: float, unit: str, *, days: float | None = None, peak_factor: float = 1.0,
            hours_per_day: float = 24.0, well_yield_gpm: float | None = None) -> dict:
    """A demand sized for a project: the average rate in every unit, the peak the supply must meet, the volume
    over the operating period, and, where a well yield is given, how many wells of that yield the peak asks for.

    peak_factor: how much the highest day exceeds the average (1.0 when the demand is steady).
    hours_per_day: the hours the wells run; a demand met in fewer hours asks a higher pumping rate.
    well_yield_gpm: a yield to size against. It is the user's figure or a reported one, never a promise of what a
    new well will make."""
    if peak_factor < 1.0:
        raise ValueError("a peak factor is at least 1")
    if not 0 < hours_per_day <= 24:
        raise ValueError("hours a day are above nought and at most 24")
    avg = to_gpd(value, unit)
    peak_gpd = avg * peak_factor
    pumping_gpm = peak_gpd / (hours_per_day * 60.0)
    out = {"stated": {"value": value, "unit": unit, "unit_name": UNITS[unit]},
           "average": rates(avg), "peak": rates(peak_gpd), "peak_factor": peak_factor,
           "hours_per_day": hours_per_day, "pumping_rate_gpm": pumping_gpm, "basis": "measured"}
    if days is not None:
        if days <= 0:
            raise ValueError("an operating period is at least a day")
        total = avg * days
        out["period"] = {"days": days, "gallons": total, "barrels": total / GAL_PER_BARREL,
                         "acre_feet": total / GAL_PER_ACRE_FOOT}
    if well_yield_gpm:
        if well_yield_gpm <= 0:
            raise ValueError("a well yield is above nought")
        out["wells_at_yield"] = {"yield_gpm": well_yield_gpm,
                                 "wells": int(-(-pumping_gpm // well_yield_gpm)),
                                 "basis": "estimated",
                                 "note": "a count of wells of the stated yield, pumping the stated hours; a yield is "
                                         "not known until a well is drilled and tested"}
    return out
