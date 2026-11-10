#!/usr/bin/env python3
"""
landlocation — the location sub-score, built out.

Replaces the municipality-count proxy with a gravity accessibility model over
real job centers, plus school quality and connectivity.

WHAT IS REAL HERE vs WHAT IS INTERIM
------------------------------------
REAL:
  - job center coordinates (checkable against a map)
  - gravity/distance-decay accessibility math
  - county-level terrain friction ratios, which matter enormously in the Hill
    Country and are the single biggest source of error in naive distance models
  - school and broadband inputs plumbed through with honest confidence handling

INTERIM, and flagged as such at runtime:
  - EMPLOYMENT WEIGHTS are relative estimates. Replace with LEHD LODES WAC data
    (jobs by workplace census block). That is a free federal download.
  - TRAVEL TIME is haversine distance x a county friction multiplier. This is a
    defensible stand-in, NOT an isochrone. In Hill Country it is wrong in a
    specific, knowable direction: a parcel across a canyon or on the far side of
    a river with no crossing can be 2-3x the estimate. The friction multiplier
    absorbs the average case and cannot absorb the pathological one.
  - SCHOOL RATINGS must come from TEA accountability ratings, keyed by district
    boundary intersection. Not bundled here.

The `isochrone_minutes` field on LocationInputs is the integration seam. Supply
real drive times from any routing engine and the estimator is bypassed entirely,
and confidence rises accordingly. That is the whole point of the design: the
model degrades honestly rather than pretending.
"""

from __future__ import annotations
import math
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


# dsl-2: ONE RULE. Every Texas Census place with at least JOB_CENTER_MIN_JOBS
# LODES 2022 workplace jobs whose job-weighted centroid lies within
# JOB_CENTER_RADIUS_MI straight-line miles of a county this model covers
# (TERRAIN_FRICTION's counties). Weight = the place's jobs relative to Austin's,
# x 100 — the same "Austin = 100" scale as before, now from a published count
# instead of an estimate. data/market/lodes_place_jobs_2022.json is the source.
#
# The floor is the data file's own (5,000), not a choice made here. A gravity
# model should hold all the employment it can see; a first cut at 15,000 left
# out Marble Falls (6,996 jobs), Burnet County's own job centre and one the
# dsl-1 list carried, while keeping Killeen and Temple. On Burnet's 159
# candidates the floor moves median accessibility from 3.8 to 4.2 on the LINEAR
# gravity scale (the score's log scale magnifies that, which is why the major-
# centre rule below is separate). The dsl-1 -> dsl-2 drop in location (median
# 39.1 -> 34.2 there) comes from the weights: dsl-1's estimates gave Round Rock
# 34, Cedar Park 22 and Georgetown 20 where the published counts give 9.7, 3.4
# and 3.6, and from Marble Falls no longer counting as a major centre.
JOB_CENTER_MIN_JOBS = 5_000
# A "major employment center" for the proximity modifier in score_location_full
# (+6 within 25 minutes, -8 beyond 75) is a place with at least this many jobs.
# The gravity sum above weighs every centre by its jobs, so a 7,000-job town
# counts for what it is; the modifier is a yes/no about a MAJOR centre, and
# letting the nearest town of any size answer it gave a Marble Falls parcel the
# same +6 as one 20 minutes from Round Rock. dsl-1 had the same defect through
# its hand list.
MAJOR_CENTER_MIN_JOBS = 15_000
JOB_CENTER_RADIUS_MI = 100.0
_COUNTY_CENTROIDS = {          # county seats, for the radius test only
    "Travis": (30.2672, -97.7431), "Hays": (29.8833, -97.9414), "Comal": (29.7030, -98.1245),
    "Kendall": (29.7947, -98.7320), "Blanco": (30.0980, -98.4214), "Gillespie": (30.2752, -98.8720),
    "Bandera": (29.7266, -99.0737), "Real": (29.7280, -99.7620), "Burnet": (30.7582, -98.2283),
    "Medina": (29.3546, -99.1392), "Atascosa": (28.9128, -98.5476), "Guadalupe": (29.5688, -97.9647),
    "Williamson": (30.6333, -97.6772),
}


def _job_centers_from_lodes() -> dict[str, tuple[float, float, float]]:
    import json, os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "market", "lodes_place_jobs_2022.json")
    try:
        places = json.load(open(path))["places"]
    except (OSError, ValueError, KeyError):
        return dict(JOB_CENTERS_DSL1)          # the data file is part of the repo; this is a guard, not a mode
    austin = next((p["jobs"] for p in places.values() if p["name"].startswith("Austin city")), None) or 1
    out = {}
    for p in places.values():
        if p["jobs"] < JOB_CENTER_MIN_JOBS:
            continue
        near = min(_hav(p["lat"], p["lon"], la, lo) for la, lo in _COUNTY_CENTROIDS.values())
        if near <= JOB_CENTER_RADIUS_MI:
            name = p["name"].replace(" city, TX", "").replace(", TX", "")
            out[f"{name} ({p['jobs']:,} jobs)"] = (p["lat"], p["lon"], round(100.0 * p["jobs"] / austin, 2))
            if p["jobs"] >= MAJOR_CENTER_MIN_JOBS:
                MAJOR_CENTERS.add(f"{name} ({p['jobs']:,} jobs)")
    return out


MAJOR_CENTERS: set = set()


# STATEWIDE COVERAGE (2026-10-08). The radius test above runs from the 13
# counties the model was built for, so a tract in Denton or Fort Bend was
# scored against Austin and San Antonio and never saw Dallas or Houston — a
# coverage gap, not a judgement about those places. A county outside the 13
# now adds every place within the same radius of ITS OWN centre (the county
# polygon's centroid from data/boundaries/tx_counties.geojson; the radius test
# needs a point, not a seat). The 13 keep exactly the set they had, so no score
# published for them moves (test_dsl2 checks Burnet's).
_ALL_PLACES: dict[str, tuple[float, float, float, int]] = {}
_EXTRA: dict[str, dict] = {}


def _load_places() -> None:
    import json, os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "market", "lodes_place_jobs_2022.json")
    try:
        places = json.load(open(path))["places"]
    except (OSError, ValueError, KeyError):
        return
    austin = next((p["jobs"] for p in places.values() if p["name"].startswith("Austin city")), None) or 1
    for p in places.values():
        if p["jobs"] >= JOB_CENTER_MIN_JOBS:
            name = p["name"].replace(" city, TX", "").replace(", TX", "")
            _ALL_PLACES[f"{name} ({p['jobs']:,} jobs)"] = (p["lat"], p["lon"], round(100.0 * p["jobs"] / austin, 2), p["jobs"])


def _county_centre(county: str) -> tuple[float, float] | None:
    import json, os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "boundaries", "tx_counties.geojson")
    if "__centres" not in _EXTRA:
        cen = {}
        try:
            for f in json.load(open(path))["features"]:
                props = f.get("properties") or {}
                nm = str(props.get("CNTY_NM") or props.get("NAME") or props.get("name") or props.get("county") or "").replace(" County", "").strip()
                g = f.get("geometry") or {}
                polys = g["coordinates"] if g.get("type") == "MultiPolygon" else [g.get("coordinates") or []]
                pts = [pt for poly in polys for pt in (poly[0] if poly else [])]
                if nm and pts:
                    cen[nm.lower()] = (sum(pt[1] for pt in pts) / len(pts), sum(pt[0] for pt in pts) / len(pts))
        except (OSError, ValueError, KeyError):
            pass
        _EXTRA["__centres"] = cen
    return _EXTRA["__centres"].get(county.lower())


def job_centers_for(county: str) -> dict[str, tuple[float, float, float]]:
    """The job centres a parcel in `county` is scored against."""
    if not county or county in _COUNTY_CENTROIDS:
        return JOB_CENTERS
    if county not in _EXTRA:
        if not _ALL_PLACES:
            _load_places()
        c = _county_centre(county)
        add = {}
        if c is not None:
            for name, (la, lo, w, jobs) in _ALL_PLACES.items():
                if name not in JOB_CENTERS and _hav(la, lo, c[0], c[1]) <= JOB_CENTER_RADIUS_MI:
                    add[name] = (la, lo, w)
                    if jobs >= MAJOR_CENTER_MIN_JOBS:
                        MAJOR_CENTERS.add(name)
        _EXTRA[county] = {**JOB_CENTERS, **add}
    return _EXTRA[county]


def _hav(a_lat, a_lon, b_lat, b_lon) -> float:
    R = 3958.8
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    h = (math.sin(math.radians(b_lat - a_lat) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b_lon - a_lon) / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(h))


JOB_CENTERS: dict[str, tuple[float, float, float]] = _job_centers_from_lodes()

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


@dataclass
class LocationInputs:
    lat: float | None = None
    lon: float | None = None
    # Supply real drive times to bypass the estimator entirely: {center: minutes}
    isochrone_minutes: dict[str, float] | None = None
    school_district: str | None = None
    school_rating: str | None = None          # TEA A-F
    broadband_100_20_available: bool | None = None
    on_growth_corridor: bool | None = None    # IH-35, US-290, SH-130, IH-10
    frontage_road_class: str | None = None    # state_highway | fm_road | county_road
    median_home_value: float | None = None    # ACS tract median — exit-price context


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
    out = {}
    for name, (clat, clon, _w) in job_centers_for(county).items():
        road_mi = haversine_mi(lat, lon, clat, clon) * f
        out[name] = (road_mi / EFFECTIVE_MPH) * 60.0
    return out


# Impedance softening constant, minutes. See gravity_accessibility().
T0 = 15.0
BETA = 2.0


def gravity_accessibility(minutes: dict[str, float]) -> tuple[float, list[str]]:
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
    total = 0.0
    contrib: list[tuple[float, str]] = []
    # the model's own centres in their fixed order, then any a statewide county adds
    extra = [(n, _ALL_PLACES[n][2]) for n in minutes if n not in JOB_CENTERS and n in _ALL_PLACES]
    for name, w in [(n, v[2]) for n, v in JOB_CENTERS.items()] + extra:
        t = minutes.get(name, 999.0)
        t_eff = math.sqrt(t * t + T0 * T0)
        c = w / (t_eff ** BETA)
        total += c
        contrib.append((c, name))
    contrib.sort(reverse=True)
    top = [f"{n} ~{minutes.get(n, 0):.0f}min" for _c, n in contrib[:3]]
    return total, top


# Reference anchors for normalisation, computed from the model itself so the
# scale stays internally consistent if weights change.
def _anchor(county: str, lat: float, lon: float) -> float:
    return gravity_accessibility(estimate_minutes(county, lat, lon))[0]


def _scale() -> tuple[float, float]:
    """
    Anchors define the 0-100 scale. Both must be REACHABLE-BUT-EXTREME, not
    typical, or real parcels saturate at the ceiling.

    RECALIBRATED 2026-07-21. The previous strong anchor (near-in western Travis)
    was itself a good exurban location, so three of eight sample parcels pinned
    at exactly 100.0 — the scale was compressed into its top end and had stopped
    discriminating. Strong is now central North Austin, which no exurban land
    parcel will ever match.
    """
    strong = _anchor("Travis", 30.3600, -97.7300)  # North Austin core
    weak = _anchor("Real", 29.7280, -99.7620)      # Leakey — genuinely remote
    return weak, strong


WEAK_A, STRONG_A = _scale()


SCHOOL_POINTS = {"A": 14, "B": 8, "C": 0, "D": -10, "F": -18}


# ------------------------------------------------------------------ score ----

def score_location_full(county: dict, loc: LocationInputs):
    """Returns (value, drivers, penalties, confidence). Caller wraps in SubScore."""
    name = county["name"]
    drivers: list[str] = []
    pens: list[str] = []
    conf = 1.0

    if loc.isochrone_minutes:
        minutes = loc.isochrone_minutes
        drivers.append("real isochrone drive times supplied")
    elif loc.lat is not None and loc.lon is not None:
        minutes = estimate_minutes(name, loc.lat, loc.lon)
        conf = attenuate(conf, 0.62)
        f = TERRAIN_FRICTION.get(name, DEFAULT_FRICTION)
        pens.append(f"drive times ESTIMATED: straight-line miles × {f} terrain friction at {EFFECTIVE_MPH:g} mph — not routed")
    else:
        return (None, [], ["no coordinates and no isochrones — location undeterminable"], 0.0)

    access, top = gravity_accessibility(minutes)

    # log-scale normalisation between the weak and strong anchors
    lo, hi = math.log(max(WEAK_A, 1e-9)), math.log(max(STRONG_A, 1e-9))
    lg = math.log(max(access, 1e-9))
    base = 100.0 * (lg - lo) / (hi - lo)
    base = max(0.0, min(100.0, base))
    drivers.append("nearest employment: " + ", ".join(top))

    # Modifiers accumulate as a signed point delta, then get applied against
    # REMAINING HEADROOM rather than added straight on.
    #
    # BUGFIX 2026-07-21. Additive modifiers saturated the ceiling: a Bee Cave
    # parcel with base 79.2 earned +32 in bonuses (fast commute, A-rated school,
    # broadband, growth corridor) and clamped to exactly 100.0, as did Liberty
    # Hill at base 71.2. Two parcels eight base-points apart became
    # indistinguishable, which is the scale failing at precisely the top end
    # where the money is. Headroom scaling preserves ordering, keeps every
    # modifier meaningful, and never pins.
    delta = 0.0

    major = {k: v for k, v in minutes.items() if not MAJOR_CENTERS or k in MAJOR_CENTERS} or minutes
    best_name = min(major, key=lambda k: major[k])
    best = major[best_name]
    if best <= 25:
        delta += 6; drivers.append(f"{best:.0f} min to a major employment center ({best_name}, {MAJOR_CENTER_MIN_JOBS:,}+ jobs)")
    elif best >= 75:
        delta -= 8; pens.append(f"nearest major employment center ({MAJOR_CENTER_MIN_JOBS:,}+ jobs) is {best_name}, {best:.0f} min away")

    if loc.school_rating:
        pts = SCHOOL_POINTS.get(loc.school_rating.upper()[:1], 0)
        delta += pts
        tag = f"{loc.school_district or 'district'} TEA rating {loc.school_rating}"
        (drivers if pts >= 0 else pens).append(tag)
    else:
        conf = attenuate(conf, 0.78)
        pens.append("no TEA school rating wired")

    if loc.broadband_100_20_available is True:
        delta += 5; drivers.append("100/20 Mbps broadband available")
    elif loc.broadband_100_20_available is False:
        delta -= 9; pens.append("no 100/20 broadband — material for exurban buyers")
    else:
        conf = attenuate(conf, 0.88)

    if loc.on_growth_corridor:
        delta += 7; drivers.append("on a primary growth corridor")

    if loc.frontage_road_class == "state_highway":
        delta += 4; drivers.append("state highway frontage")
    elif loc.frontage_road_class == "county_road":
        delta -= 3; pens.append("county road frontage only")

    # Exit-price context. A finished lot sells into the surrounding housing
    # market, so the tract median is a floor-level sanity check on what the land
    # can support. A tract median is coarse for a rural parcel — hence the small
    # weights and the confidence trim when it's missing.
    mhv = loc.median_home_value
    if mhv is None:
        conf = attenuate(conf, 0.92)
    elif mhv >= 500_000:
        delta += 6; drivers.append(f"area median home ${mhv:,.0f} — supports premium lots")
    elif mhv >= 300_000:
        delta += 3; drivers.append(f"area median home ${mhv:,.0f}")
    elif mhv < 150_000:
        delta -= 6; pens.append(f"area median home ${mhv:,.0f} — thin exit pricing")

    if delta >= 0:
        s = base + (100.0 - base) * (1.0 - math.exp(-delta / 25.0))
    else:
        s = base * math.exp(delta / 40.0)

    return (max(0.0, min(100.0, s)), drivers, pens, conf)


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
    real = LocationInputs(**{**base.__dict__,
                            "isochrone_minutes": {"Austin CBD": 52, "North Austin / Domain": 61,
                                                  "San Marcos": 24, "New Braunfels": 38,
                                                  "San Antonio CBD": 66, "Tesla Giga Texas": 55,
                                                  "Round Rock (Dell)": 70, "Cedar Park": 63,
                                                  "Georgetown": 78, "Samsung Taylor": 84,
                                                  "Seguin": 52, "Boerne": 58,
                                                  "Marble Falls": 62, "Fredericksburg": 71,
                                                  "Kerrville": 64}})
    v2, _, _, c2 = score_location_full({"name": "Hays"}, real)
    print(f"  estimated : {v1:5.1f}  conf {c1:.2f}")
    print(f"  routed    : {v2:5.1f}  conf {c2:.2f}")
    assert v1 is not None and v2 is not None   # both printed above as numbers
    print(f"  delta     : {v2 - v1:+5.1f} points, confidence {c1:.2f} -> {c2:.2f}")
