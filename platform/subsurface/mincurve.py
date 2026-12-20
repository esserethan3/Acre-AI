"""The minimum curvature method: a wellbore's position from its directional survey stations.

Each pair of stations (measured depth, inclination, azimuth) is joined by the circular arc tangent to both station
directions, the industry's standard (SPE 84246, Sawaryn and Thorogood, "A Compendium of Directional Calculations
Based on the Minimum Curvature Method"). For stations 1 and 2 with unit tangents t1 and t2:

    dogleg   beta = the angle between t1 and t2
    ratio    RF   = (2 / beta) tan(beta / 2), and 1 as beta goes to 0
    step     (dN, dE, dV) = (dMD / 2) RF (t1 + t2)
    severity DLS  = beta / dMD, said in degrees per 100 ft

The method is exact for a hole that does follow a circular arc between stations, and every quantity here is derived
from the stations given: nothing is interpolated between them except along that arc, and no station is invented.

Angles come in degrees. Inclination is from vertical (0 straight down, 90 horizontal). Azimuth is clockwise from the
survey's north: TRUE north, GRID north (a projection's, which differs by the grid convergence) or MAGNETIC north
(which differs by the declination); each is turned to true north before any position is computed. Depths are in feet,
measured along the hole (MD) from the survey's depth reference (kelly bushing, derrick floor, rotary table or ground),
whose elevation above sea level the survey states.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import units

# A dogleg below this (radians) is computed by the series for RF, never by dividing by beta: tan(b/2)/(b/2) loses its
# digits as b goes to zero, and at b = 0 it is 0/0.
SMALL_BETA = 1e-4
MAX_DLS = 60.0  # degrees per 100 ft: above it a pair of stations is no hole that can be drilled
KOP_INC = 3.0  # degrees: the kickoff is the last station before the inclination first passes this
LANDING_INC = 80.0  # degrees: the landing is the first station at or past this, for a horizontal hole
DUPLICATE_TOL = 1e-6


@dataclass
class Station:
    md: float
    inc: float
    azi: float
    source_row: int | None = None


@dataclass
class Tie:
    """Where the survey ties on, and the hole's direction there: the surface, straight down, unless the survey says
    otherwise. A survey whose first station is deeper than the tie-in is joined to it by the arc from this direction."""

    md: float = 0.0
    tvd: float = 0.0
    north: float = 0.0
    east: float = 0.0
    inc: float = 0.0
    azi: float = 0.0


@dataclass
class Issue:
    level: str  # "error" stops the computation; "warning" and "note" travel with the result
    code: str
    message: str
    station: int | None = None


@dataclass
class Point:
    md: float
    inc: float
    azi: float  # true north
    tvd: float
    north: float
    east: float
    dls: float | None = None  # degrees per 100 ft over the segment ending here; None at the first station
    dogleg: float | None = None  # degrees, the same segment

    def as_dict(self) -> dict:
        return {
            "md": self.md,
            "inc": self.inc,
            "azi": self.azi,
            "tvd": self.tvd,
            "north": self.north,
            "east": self.east,
            "dls": self.dls,
            "dogleg": self.dogleg,
        }


@dataclass
class Trajectory:
    points: list[Point]
    issues: list[Issue] = field(default_factory=list)
    azimuth_reference: str = "true"
    azimuth_correction_deg: float = 0.0

    @property
    def ok(self) -> bool:
        return not any(i.level == "error" for i in self.issues)


def tangent(inc: float, azi: float) -> tuple[float, float, float]:
    """The unit vector along the hole, (north, east, down), for an inclination and a true azimuth in degrees."""
    i, a = math.radians(inc), math.radians(azi)
    return (math.sin(i) * math.cos(a), math.sin(i) * math.sin(a), math.cos(i))


def dogleg(inc1: float, azi1: float, inc2: float, azi2: float) -> float:
    """The angle between two station directions, in radians. Computed from the tangent vectors with atan2, which
    keeps its digits at a few hundredths of a degree and near 180 alike, where the cosine form loses them."""
    t1, t2 = tangent(inc1, azi1), tangent(inc2, azi2)
    d = math.sqrt(sum((b - a) ** 2 for a, b in zip(t1, t2)))
    s = math.sqrt(sum((b + a) ** 2 for a, b in zip(t1, t2)))
    return 2.0 * math.atan2(d, s)


def ratio_factor(beta: float) -> float:
    """RF = (2/beta) tan(beta/2), by its series below SMALL_BETA: 1 + b^2/12 + b^4/120 + 17 b^6/20160."""
    if beta < SMALL_BETA:
        b2 = beta * beta
        return 1.0 + b2 / 12.0 + b2 * b2 / 120.0 + 17.0 * b2 * b2 * b2 / 20160.0
    return (2.0 / beta) * math.tan(beta / 2.0)


def to_true(azi: float, reference: str, declination: float | None = None, convergence: float | None = None) -> float:
    """An azimuth turned to true north. MAGNETIC adds the declination (east positive); GRID adds the grid convergence
    (the angle from true north to grid north, positive where grid north lies east of true north)."""
    ref = reference.lower()
    if ref == "true":
        return units.wrap360(azi)
    if ref == "magnetic":
        if declination is None:
            raise ValueError("a magnetic azimuth needs the declination it was surveyed at")
        return units.wrap360(azi + declination)
    if ref == "grid":
        if convergence is None:
            raise ValueError("a grid azimuth needs the grid convergence of its projection at the well")
        return units.wrap360(azi + convergence)
    raise ValueError(f"azimuth reference is true, grid or magnetic, not {reference!r}")


def validate(stations: list[Station]) -> tuple[list[Station], list[Issue]]:
    """The stations a computation may use, and what was wrong with the rest. A repeated station (same depth and
    angles) is dropped once; the same depth with other angles, a depth that goes back, an angle out of range or a
    missing number stops the computation. A long gap between stations is kept and said: the arc assumed across it
    may not be the hole."""
    issues: list[Issue] = []
    out: list[Station] = []
    for k, s in enumerate(stations):
        vals = (s.md, s.inc, s.azi)
        if any(v is None or (isinstance(v, float) and math.isnan(v)) for v in vals):
            issues.append(Issue("error", "missing_value", f"station {k} lacks a depth or an angle", k))
            continue
        if not 0.0 <= s.inc <= 180.0:
            issues.append(
                Issue("error", "inclination_range", f"station {k}: inclination {s.inc} is outside 0-180", k)
            )
            continue
        if s.md < 0:
            issues.append(Issue("error", "negative_md", f"station {k}: measured depth {s.md} is below zero", k))
            continue
        azi = units.wrap360(s.azi)
        if azi != s.azi:
            issues.append(Issue("note", "azimuth_wrapped", f"station {k}: azimuth {s.azi} read as {azi}", k))
        cur = Station(float(s.md), float(s.inc), azi, s.source_row)
        if out:
            prev = out[-1]
            if abs(cur.md - prev.md) <= DUPLICATE_TOL:
                same = (
                    abs(cur.inc - prev.inc) <= DUPLICATE_TOL
                    and abs(units.azimuth_delta(prev.azi, cur.azi)) <= DUPLICATE_TOL
                )
                if same:
                    issues.append(
                        Issue("note", "repeated_station", f"station {k} repeats the one before it; dropped", k)
                    )
                    continue
                issues.append(
                    Issue(
                        "error",
                        "conflicting_station",
                        f"station {k} has the depth of the one before it and other angles",
                        k,
                    )
                )
                continue
            if cur.md < prev.md:
                issues.append(
                    Issue(
                        "error",
                        "nonmonotonic_md",
                        f"station {k}: measured depth {cur.md} goes back from {prev.md}",
                        k,
                    )
                )
                continue
        out.append(cur)
    if len(out) < 2:
        issues.append(Issue("error", "too_few_stations", "a trajectory needs at least two usable stations"))
    gaps = [(out[k].md - out[k - 1].md, k) for k in range(1, len(out))]
    for gap, k in gaps:
        if gap > 1000.0:
            issues.append(
                Issue(
                    "warning",
                    "survey_gap",
                    f"{gap:,.0f} ft between stations {k - 1} and {k}: the arc assumed across it may not be the hole",
                    k,
                )
            )
    return out, issues


def compute(
    stations: list[Station],
    tie: Tie | None = None,
    *,
    azimuth_reference: str = "true",
    declination: float | None = None,
    convergence: float | None = None,
) -> Trajectory:
    """Positions at every usable station by minimum curvature, from the tie-in (the surface unless given)."""
    tie = tie or Tie()
    usable, issues = validate(stations)
    corr = 0.0
    if azimuth_reference.lower() == "magnetic":
        corr = declination if declination is not None else float("nan")
    elif azimuth_reference.lower() == "grid":
        corr = convergence if convergence is not None else float("nan")
    if math.isnan(corr):
        issues.append(
            Issue("error", "azimuth_reference", f"a {azimuth_reference} azimuth needs its correction to true north")
        )
        return Trajectory([], issues, azimuth_reference, 0.0)
    if any(i.level == "error" for i in issues):
        return Trajectory([], issues, azimuth_reference, corr)
    st = [
        Station(s.md, s.inc, to_true(s.azi, azimuth_reference, declination, convergence), s.source_row)
        for s in usable
    ]
    if abs(st[0].md - tie.md) > DUPLICATE_TOL:
        issues.append(
            Issue(
                "warning",
                "tie_in",
                f"the survey starts at MD {st[0].md:,.1f} ft and ties on at MD "
                f"{tie.md:,.1f} ft (inclination {tie.inc:g}): the hole between is taken "
                f"as the arc from the tie-in's direction to the first station's",
            )
        )
        st = [Station(tie.md, tie.inc, units.wrap360(tie.azi))] + st
    pts = [Point(st[0].md, st[0].inc, st[0].azi, tie.tvd, tie.north, tie.east)]
    for k in range(1, len(st)):
        a, b = st[k - 1], st[k]
        dmd = b.md - a.md
        beta = dogleg(a.inc, a.azi, b.inc, b.azi)
        rf = ratio_factor(beta)
        t1, t2 = tangent(a.inc, a.azi), tangent(b.inc, b.azi)
        p = pts[-1]
        h = dmd / 2.0 * rf
        dls = math.degrees(beta) / dmd * 100.0 if dmd > 0 else 0.0
        if dls > MAX_DLS:
            issues.append(
                Issue(
                    "warning",
                    "dogleg_severity",
                    f"{dls:.1f} degrees per 100 ft between MD {a.md:,.0f} and {b.md:,.0f}: no drillable "
                    f"hole bends so fast, so a station is likely misread",
                    k,
                )
            )
        pts.append(
            Point(
                b.md,
                b.inc,
                b.azi,
                p.tvd + h * (t1[2] + t2[2]),
                p.north + h * (t1[0] + t2[0]),
                p.east + h * (t1[1] + t2[1]),
                dls,
                math.degrees(beta),
            )
        )
    return Trajectory(pts, issues, azimuth_reference, corr)


def at_md(traj: Trajectory, md: float) -> Point | None:
    """The position at a measured depth, along the arc between the stations either side: the same circular arc the
    method assumes, so a point between stations lies on the computed path, not on a chord. None outside the survey."""
    pts = traj.points
    if not pts or md < pts[0].md - DUPLICATE_TOL or md > pts[-1].md + DUPLICATE_TOL:
        return None
    for k in range(1, len(pts)):
        a, b = pts[k - 1], pts[k]
        if md <= b.md + DUPLICATE_TOL:
            if b.md - a.md <= DUPLICATE_TOL:
                return b
            f = (md - a.md) / (b.md - a.md)
            t1, t2 = tangent(a.inc, a.azi), tangent(b.inc, b.azi)
            beta = dogleg(a.inc, a.azi, b.inc, b.azi)
            if beta < SMALL_BETA:
                tm = tuple(x + f * (y - x) for x, y in zip(t1, t2))
            else:  # slerp: the direction a fraction f along the arc
                s = math.sin(beta)
                tm = tuple((math.sin((1 - f) * beta) * x + math.sin(f * beta) * y) / s for x, y in zip(t1, t2))
            n = math.sqrt(sum(x * x for x in tm))
            tm = tuple(x / n for x in tm)
            inc = math.degrees(math.acos(max(-1.0, min(1.0, tm[2]))))
            azi = units.wrap360(math.degrees(math.atan2(tm[1], tm[0]))) if inc > 1e-9 else a.azi
            part = Trajectory([a], [], traj.azimuth_reference)
            seg = (
                compute(
                    [Station(a.md, a.inc, a.azi), Station(md, inc, azi)],
                    Tie(a.md, a.tvd, a.north, a.east, a.inc, a.azi),
                )
                if md - a.md > DUPLICATE_TOL
                else part
            )
            return seg.points[-1] if seg.points else a
    return pts[-1]


@dataclass
class Derived:
    total_md: float
    total_tvd: float
    closure_ft: float
    closure_azi: float | None
    max_inc: float
    max_dls: float | None
    kickoff: Point | None
    landing: Point | None
    toe: Point | None
    lateral_md_ft: float | None
    lateral_horizontal_ft: float | None

    def as_dict(self) -> dict:
        d = {
            k: getattr(self, k)
            for k in (
                "total_md",
                "total_tvd",
                "closure_ft",
                "closure_azi",
                "max_inc",
                "max_dls",
                "lateral_md_ft",
                "lateral_horizontal_ft",
            )
        }
        for k in ("kickoff", "landing", "toe"):
            p = getattr(self, k)
            d[k] = p.as_dict() if p else None
        return d


def derive(traj: Trajectory, kop_inc: float = KOP_INC, landing_inc: float = LANDING_INC) -> Derived | None:
    """The points a reader asks for, each by a stated rule: the kickoff is the last station before the inclination
    first passes kop_inc; the landing (the heel) the first station at or past landing_inc; the toe the last station of
    a hole that landed. Lateral length is measured along the hole from the landing to the toe, and across the ground."""
    pts = traj.points
    if not pts:
        return None
    last = pts[-1]
    kick = None
    for k, p in enumerate(pts):
        if p.inc > kop_inc:
            kick = pts[k - 1] if k > 0 else p
            break
    land = next((p for p in pts if p.inc >= landing_inc), None)
    toe = last if land is not None else None
    lat_md = (toe.md - land.md) if land and toe else None
    lat_h = math.hypot(toe.north - land.north, toe.east - land.east) if land and toe else None
    closure = math.hypot(last.north, last.east)
    cazi = units.wrap360(math.degrees(math.atan2(last.east, last.north))) if closure > 1e-9 else None
    dls = [p.dls for p in pts if p.dls is not None]
    return Derived(
        last.md,
        last.tvd,
        closure,
        cazi,
        max(p.inc for p in pts),
        max(dls) if dls else None,
        kick,
        land,
        toe,
        lat_md,
        lat_h,
    )


def vertical_section(p: Point, azimuth: float) -> float:
    """The horizontal displacement projected on a vertical plane at the given true azimuth."""
    a = math.radians(azimuth)
    return p.north * math.cos(a) + p.east * math.sin(a)


def tvdss(tvd: float, reference_elevation_ft: float) -> float:
    """True vertical depth below sea level (positive down), for a depth measured from a reference point that stands
    reference_elevation_ft above sea level."""
    return tvd - reference_elevation_ft


def elevation(tvd: float, reference_elevation_ft: float) -> float:
    """The point's elevation above sea level (negative below it)."""
    return reference_elevation_ft - tvd
