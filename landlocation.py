#!/usr/bin/env python3
"""
landlocation — the location sub-score: how near the jobs are, and what a buyer finds there.

WHAT IT READS
-------------
  - JOBS: every Texas place with 5,000 and more workplace jobs (LEHD LODES 2022: 201 places), at any distance. A
    gravity sum: a place's jobs over the square of the drive to it.
  - DRIVE TIMES: straight-line miles x a county's friction ratio at 44 mph, unless a routing engine's minutes are
    supplied (`isochrone_minutes`), which stand in for the estimate place by place and raise the confidence. In Hill
    Country the estimate is wrong in a known direction: across a canyon, or a river with no crossing, the drive can
    be two or three times as long.
  - SCHOOLS: the State's A-F letter of the district the parcel lies in (platform/etl/schoolratings.py).
  - HOMES: the median value of the owner-occupied homes in the census tract (Census Bureau, ACS five-year).
  - BROADBAND, a growth corridor, the class of the frontage road: where a caller has them. The bulk path has none
    of the three. (The FCC's Form 477 of June 2021 says where a provider reported fiber somewhere in a census block:
    not whether the parcel is served, nor that one without fiber is not.)

WHAT IT IS HELD AGAINST
-----------------------
What homes are worth, by census tract: platform/qa/location_fit.py sets the value of owner-occupied homes beside the
access to jobs and the district's letter, over the tracts that are rural or at the edge of a town. The letters' points
and the rule that every place counts come from there (platform/docs/develop-score-dsl2.md, "Location: 2026-12-31").
Not counted: jobs across the state line (Texarkana, Shreveport, Hobbs, Las Cruces), and employment in no Census place.
"""

from __future__ import annotations
import math
import re
from dataclasses import dataclass

from landspec import attenuate


# --------------------------------------------------------------- geography ---
# (lat, lon, relative employment weight). Coordinates are real. Weights are
# ESTIMATES pending LEHD LODES. Austin CBD normalised to 100.

# dsl-1's hand-picked list, kept as the baseline the dsl-2 change is measured
# against. It had no inclusion rule: Marble Falls (weight 10) and Kerrville
# were in, while Killeen (30,658 LODES jobs), Temple (53,845) and Waco (89,032)
# were not — so a north Burnet parcel 22 km from Killeen scored as though its
# nearest employment were Austin, 115 minutes away.
JOB_CENTERS_DSL1: dict[str, tuple[float, float, float]] =  {
    "Austin CBD":            (30.2672, -97.7431, 100.0),
    "North Austin / Domain": (30.4013, -97.7259,  72.0),
    "Tesla Giga Texas":      (30.2237, -97.6183,  30.0),
    "Round Rock (Dell)":     (30.5083, -97.6789,  34.0),
    "Cedar Park":            (30.5052, -97.8203,  22.0),
    "Georgetown":            (30.6333, -97.6772,  20.0),
    "Samsung Taylor":        (30.5716, -97.4092,  26.0),
    "San Marcos":            (29.8833, -97.9414,  24.0),
    "New Braunfels":         (29.7030, -98.1245,  28.0),
    "San Antonio CBD":       (29.4241, -98.4936,  88.0),
    "Seguin":                (29.5688, -97.9647,  14.0),
    "Boerne":                (29.7947, -98.7320,  12.0),
    "Marble Falls":          (30.5782, -98.2728,  10.0),
    "Fredericksburg":        (30.2752, -98.8720,  11.0),
    "Kerrville":             (30.0474, -99.1403,  13.0),
}


# ONE RULE: every Texas Census place with at least JOB_CENTER_MIN_JOBS LODES 2022 workplace jobs, for every parcel in
# the state, however far. Weight = the place's jobs relative to Austin's, x 100. The floor is the data file's own
# (5,000), not a choice made here: a gravity model should hold all the employment it can see.
#
# Until 2026-12-31 a parcel was scored against the places within 100 miles of a point of its COUNTY (the 13 counties
# the model was built for: of any of their seats). The sum fades with distance by itself, so the cut added nothing but
# an edge, and a high one: Houston's 1.85 million jobs lie 100 miles from Tyler County and from Jasper County, whose
# "centre" (the mean of the corners its boundary is drawn with, 6 miles off the middle at the median county) let one see
# them and not the other. Moving that point to the middle of the land would have moved Tyler's tracts by 18 points and
# Jasper's by 17 the other way. What homes are worth goes with the sum as well without the cut as with it.
JOB_CENTER_MIN_JOBS = 5_000
# A "major employment center", named in the drivers with the drive to it. It used to earn 6 points within 25 minutes and
# cost 8 beyond 75; once the sum above has counted a place's jobs, homes near a major center are worth no more, and
# homes far from every one no less, than the sum says, so it is told and no longer scored.
MAJOR_CENTER_MIN_JOBS = 15_000


def _job_centers() -> dict[str, tuple[float, float, float]]:
    """Every place of the file, by its name and its jobs: where they are and their weight."""
    import json, os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "market", "lodes_place_jobs_2022.json")
    try:
        with open(path, encoding="utf-8") as fh:
            places = [p for p in json.load(fh)["places"].values() if p["jobs"] >= JOB_CENTER_MIN_JOBS]
    except (OSError, ValueError, KeyError):
        return dict(JOB_CENTERS_DSL1)          # the data file is part of the repo; this is a guard, not a mode
    austin = next(p["jobs"] for p in places if p["name"].startswith("Austin city"))
    out = {}
    for p in places:
        name = f"{re.sub(r'( city| town| CDP)?, TX$', '', p['name'])} ({p['jobs']:,} jobs)"
        out[name] = (p["lat"], p["lon"], round(100.0 * p["jobs"] / austin, 2))
        if p["jobs"] >= MAJOR_CENTER_MIN_JOBS:
            MAJOR_CENTERS.add(name)
    return out


MAJOR_CENTERS: set[str] = set()
JOB_CENTERS: dict[str, tuple[float, float, float]] = _job_centers()

# Ratio of actual road distance to straight-line, by county. Hill Country
# terrain, river crossings and limited crossing points push this well above the
# flat-grid norm. These are engineering estimates; validate against a routing
# engine on a sample and refit.
TERRAIN_FRICTION: dict[str, float] = {
    "Travis": 1.45, "Hays": 1.50, "Comal": 1.45, "Kendall": 1.60,
    "Blanco": 1.62, "Gillespie": 1.58, "Bandera": 1.75, "Real": 1.85,
    "Burnet": 1.55, "Medina": 1.30, "Atascosa": 1.22, "Guadalupe": 1.25,
    "Williamson": 1.28,
}
DEFAULT_FRICTION = 1.45

# Average effective speed on rural/arterial mix, mph.
EFFECTIVE_MPH = 44.0

# How far a drive time worked out by the two figures above is trusted, against a routed one's 1.
ESTIMATED_CONF = 0.62


@dataclass
class LocationInputs:
    lat: float | None = None
    lon: float | None = None
    # Real drive times, {center: minutes} by the names of JOB_CENTERS: they stand in for the estimate, place by place
    isochrone_minutes: dict[str, float] | None = None
    school_district: str | None = None
    school_rating: str | None = None          # TEA A-F
    broadband_100_20_available: bool | None = None
    on_growth_corridor: bool | None = None    # IH-35, US-290, SH-130, IH-10
    frontage_road_class: str | None = None    # state_highway | fm_road | county_road
    median_home_value: float | None = None    # the census tract's (ACS), not the county's: exit-price context


# ------------------------------------------------------------------- math ----

def haversine_mi(a_lat, a_lon, b_lat, b_lon) -> float:
    R = 3958.8
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp = math.radians(b_lat - a_lat)
    dl = math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def estimate_minutes(county: str, lat: float, lon: float) -> dict[str, float]:
    f = TERRAIN_FRICTION.get(county, DEFAULT_FRICTION)
    return {name: haversine_mi(lat, lon, clat, clon) * f / EFFECTIVE_MPH * 60.0
            for name, (clat, clon, _w) in JOB_CENTERS.items()}


def strongest(minutes: dict[str, float], most: int, least: float = 0.0) -> list[str]:
    """The centers that count most at a place, by their jobs over the square of the drive: `most` of them at most, and
    none that brings less than the share `least` of what all bring."""
    pull = {n: JOB_CENTERS[n][2] / (t * t + T0 * T0) for n, t in minutes.items()}
    floor = least * sum(pull.values())
    return [n for n in sorted(pull, key=lambda n: -pull[n])[:most] if pull[n] >= floor]


# Impedance softening constant, minutes. See gravity_accessibility().
T0 = 15.0
BETA = 2.0


def gravity_accessibility(minutes: dict[str, float]) -> float:
    """
    Gravity model: A = sum_j ( W_j / t_eff_j^beta ),
    with t_eff = sqrt(t^2 + T0^2).

    beta=2 is the conventional commuting exponent — accessibility falls with the
    SQUARE of travel time, which is why 20 vs 40 minutes matters far more than
    60 vs 80.

    BUGFIX 2026-07-21 — IMPEDANCE SOFTENING.
    A naive 1/t^2 with a hard floor has a singularity at short distances. Observed
    failure: a parcel 4.7 min from Seguin (weight 14) drew 81% of its total
    accessibility from that one small town, outscoring a Bee Cave parcel 24 min
    from Austin CBD (weight 100). Being adjacent to a minor employment center was
    beating genuine metro access, which is backwards.

    The softening term sqrt(t^2 + T0^2) makes impedance approach T0 rather than
    zero as t falls, so proximity stops paying unbounded returns. At t=60 the
    effect is negligible (61.8 vs 60); at t=5 it is decisive (15.8 vs 5). T0=15
    reflects that no real door-to-door commute is under ~15 minutes once local
    streets, parking and the last mile are counted.
    """
    return sum(JOB_CENTERS[n][2] / (t * t + T0 * T0) ** (BETA / 2) for n, t in minutes.items())


# Reference anchors for normalisation, computed from the model itself so the
# scale stays internally consistent if weights change.
def _anchor(county: str, lat: float, lon: float) -> float:
    return gravity_accessibility(estimate_minutes(county, lat, lon))


def _scale() -> tuple[float, float]:
    """
    Anchors define the 0-100 scale. Both must be REACHABLE-BUT-EXTREME, not
    typical, or real parcels saturate at the ceiling.

    RECALIBRATED 2026-07-21. The previous strong anchor (near-in western Travis)
    was itself a good exurban location, so three of eight sample parcels pinned
    at exactly 100.0 — the scale was compressed into its top end and had stopped
    discriminating. Strong is now central North Austin, which no exurban land
    parcel will ever match.

    Below the weak one homes get no cheaper as the jobs get farther (location_fit.py), so what lies beyond it is
    nought too.
    """
    strong = _anchor("Travis", 30.3600, -97.7300)  # North Austin core
    weak = _anchor("Real", 29.7280, -99.7620)      # Leakey — genuinely remote
    return weak, strong


WEAK_A, STRONG_A = _scale()


def base_score(access: float) -> float:
    """Access to jobs on the 0-100 scale, by its logarithm between the two anchors."""
    lo, hi = math.log(WEAK_A), math.log(STRONG_A)
    return max(0.0, min(100.0, 100.0 * (math.log(max(access, 1e-9)) - lo) / (hi - lo)))


# What a school district's letter is worth, in points of the scale above: from what homes are worth in the census tracts
# of Texas (platform/qa/location_fit.py; 1,550 tracts of 5 square miles and more, 903 of 25 and more). At the same
# access to jobs an A district goes with homes worth as much as 16 and 10 more points of access would bring, a B 4 and
# 3, a D 12 fewer in both. Seven tracts lie in F districts, too few to tell an F from a D. The letters say what buyers
# pay, not why: incomes and letters go together. Until 2026-12-31 the points were a judgment (+14, +8, 0, -10, -18),
# counted as a share of what was missing to 100, which would have lifted a tract far from every job by 43 of 100
# points for lying in an A district; no caller of the bulk path handed the letter over, so they never counted there.
SCHOOL_POINTS = {"A": 12, "B": 3, "C": 0, "D": -12, "F": -12}


def with_points(base: float, points: float) -> float:
    """The access to jobs with the points of what else is known: whole up to the middle of the scale, less and less
    above it, so that two good places stay apart instead of both ending at 100 (Bee Cave and Liberty Hill did,
    2026-07-21). Never below 0."""
    return max(0.0, base + points * (min(1.0, (100.0 - base) / 50.0) if points > 0 else 1.0))


# ------------------------------------------------------------------ score ----

def drive_minutes(county: str, loc: LocationInputs) -> tuple[dict[str, float], dict[str, float]]:
    """(the drive to every center in minutes, those of them that a routing engine gave); both empty without a place."""
    routed = {n: float(t) for n, t in (loc.isochrone_minutes or {}).items() if n in JOB_CENTERS}
    return ({**estimate_minutes(county, loc.lat, loc.lon), **routed}
            if loc.lat is not None and loc.lon is not None else dict(routed)), routed


def score_location_full(county: dict, loc: LocationInputs):
    """Returns (value, drivers, penalties, confidence). Caller wraps in SubScore."""
    name = county["name"]
    drivers: list[str] = []
    pens: list[str] = []

    minutes, routed = drive_minutes(name, loc)
    if not minutes:
        return (None, [], ["no coordinates and no isochrones — location undeterminable"], 0.0)
    access = gravity_accessibility(minutes)
    share = gravity_accessibility(routed) / access
    conf = attenuate(1.0, ESTIMATED_CONF + (1.0 - ESTIMATED_CONF) * share)
    if routed:
        drivers.append(f"routed drive times for {len(routed)} of {len(JOB_CENTERS)} places, {share:.0%} of what counts")
    if share < 0.995:
        pens.append(f"drive times ESTIMATED: straight-line miles × {TERRAIN_FRICTION.get(name, DEFAULT_FRICTION)} "
                    f"terrain friction at {EFFECTIVE_MPH:g} mph — not routed")
    most = strongest(minutes, 3, 0.1) or strongest(minutes, 1)
    drivers.append("jobs that count most here: " + ", ".join(f"{n} ~{minutes[n]:.0f} min" for n in most))
    major = min(MAJOR_CENTERS & minutes.keys(), key=lambda n: minutes[n], default=None)
    if major:
        drivers.append(f"nearest place of {MAJOR_CENTER_MIN_JOBS:,}+ jobs: {major}, ~{minutes[major]:.0f} min")

    points = 0.0
    letter = (loc.school_rating or "").strip().upper()
    if letter in SCHOOL_POINTS:
        points += SCHOOL_POINTS[letter]
        (drivers if SCHOOL_POINTS[letter] >= 0 else pens).append(
            f"{loc.school_district or 'school district'}: the State's letter {letter}")
    else:
        conf = attenuate(conf, 0.78)
        pens.append(f"no State letter on file for {loc.school_district}" if loc.school_district else
                    "school district not known here — its State letter is not counted")

    if loc.broadband_100_20_available is True:
        points += 5; drivers.append("100/20 Mbps broadband available")
    elif loc.broadband_100_20_available is False:
        points -= 9; pens.append("no 100/20 broadband — material for exurban buyers")
    else:
        conf = attenuate(conf, 0.88)

    if loc.on_growth_corridor:
        points += 7; drivers.append("on a primary growth corridor")

    if loc.frontage_road_class == "state_highway":
        points += 4; drivers.append("state highway frontage")
    elif loc.frontage_road_class == "county_road":
        points -= 3; pens.append("county road frontage only")

    # Exit-price context. A finished lot sells into the surrounding housing market, so what the homes of the census
    # tract are worth is a check on what the land can support. It is coarse for a rural parcel: small points, by
    # judgment, and the confidence is trimmed where it is missing.
    mhv = loc.median_home_value
    if mhv is None:
        conf = attenuate(conf, 0.92)
    elif mhv >= 500_000:
        points += 6; drivers.append(f"median home ${mhv:,.0f} in the census tract — supports premium lots")
    elif mhv >= 300_000:
        points += 3; drivers.append(f"median home ${mhv:,.0f} in the census tract")
    elif mhv < 150_000:
        points -= 6; pens.append(f"median home ${mhv:,.0f} in the census tract — thin exit pricing")

    return (with_points(base_score(access), points), drivers, pens, conf)


# ------------------------------------------------------------------- demo ----

if __name__ == "__main__":
    print("=" * 74)
    print("LOCATION SUB-SCORE — sample parcels across the corridor")
    print("=" * 74)
    samples = [
        ("Travis",     "Bee Cave area",      30.3080, -97.9450, "A", True,  True),
        ("Comal",      "Bulverde",           29.7450, -98.4550, "B", True,  True),
        ("Hays",       "Wimberley",          29.9970, -98.0980, "B", False, False),
        ("Williamson", "Liberty Hill",       30.6650, -97.9220, "A", True,  True),
        ("Kendall",    "Comfort",            29.9700, -98.9050, "B", False, False),
        ("Bandera",    "Medina",             29.7300, -99.2450, "C", False, False),
        ("Real",       "Leakey",             29.7280, -99.7620, "C", False, False),
        ("Guadalupe",  "Seguin outskirts",   29.5950, -97.9300, "B", True,  True),
    ]
    for cname, place, lat, lon, sch, bb, corr in samples:
        loc = LocationInputs(lat=lat, lon=lon, school_rating=sch,
                             school_district=f"{place} ISD",
                             broadband_100_20_available=bb,
                             on_growth_corridor=corr,
                             frontage_road_class="fm_road")
        v, d, p, c = score_location_full({"name": cname}, loc)
        print(f"\n{cname:<11} {place:<18} score {v:5.1f}   conf {c:.2f}")
        for x in d[:2]:
            print(f"    + {x}")
        for x in p[:2]:
            print(f"    - {x}")

    print("\n" + "=" * 74)
    print("EFFECT OF REAL ISOCHRONES — same Wimberley parcel")
    print("=" * 74)
    base = LocationInputs(lat=29.9970, lon=-98.0980, school_rating="B",
                          broadband_100_20_available=False, on_growth_corridor=False)
    v1, _, _, c1 = score_location_full({"name": "Hays"}, base)
    real = LocationInputs(**{**base.__dict__, "isochrone_minutes": {
        n: t for n in JOB_CENTERS for place, t in {
            "Austin": 52, "Round Rock": 70, "Cedar Park": 63, "Georgetown": 78, "San Marcos": 24, "New Braunfels": 38,
            "San Antonio": 66, "Seguin": 52, "Boerne": 58, "Marble Falls": 62, "Fredericksburg": 71,
            "Kerrville": 64}.items() if n.startswith(f"{place} (")}})
    v2, _, _, c2 = score_location_full({"name": "Hays"}, real)
    print(f"  estimated : {v1:5.1f}  conf {c1:.2f}")
    print(f"  routed    : {v2:5.1f}  conf {c2:.2f}")
    assert v1 is not None and v2 is not None   # both printed above as numbers
    print(f"  delta     : {v2 - v1:+5.1f} points, confidence {c1:.2f} -> {c2:.2f}")
