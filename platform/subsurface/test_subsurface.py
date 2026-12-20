#!/usr/bin/env python3
"""The subsurface module's suite: the calculations against exact and independent references, the record rules, the
crosswalk, the measurements, the screener, a real Martin County scene, the exports and the API.

    python3 platform/subsurface/test_subsurface.py
"""

from __future__ import annotations

import datetime as _dt
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from subsurface import (
    formations as F,
    geodesy,
    measure as M,
    mincurve as mc,
    quality,
    report as REP,  # noqa: E402
    screen as SCR,
    trajectory as T,
    units as U,
    water as W,
    wellid,
)

_fails: list[str] = []
_n = 0


def check(ok, what: str) -> None:
    global _n
    _n += 1
    print(("[PASS] " if ok else "[FAIL] ") + what)
    if not ok:
        _fails.append(what)


def close(a, b, tol=1e-6) -> bool:
    return abs(a - b) <= tol


# ------------------------------------------------------------------------------------------- minimum curvature --
print("minimum curvature")
S = mc.Station
t = mc.compute([S(0, 0, 0), S(5000, 0, 0)])
check(
    t.ok and close(t.points[-1].tvd, 5000) and close(t.points[-1].north, 0) and close(t.points[-1].east, 0),
    "a vertical hole: true vertical depth equals measured depth",
)
t = mc.compute([S(0, 30, 45), S(1000, 30, 45)], mc.Tie(inc=30, azi=45))
h = 1000 * math.sin(math.radians(30))
check(
    close(t.points[-1].tvd, 1000 * math.cos(math.radians(30)), 1e-9)
    and close(t.points[-1].north, h * math.cos(math.radians(45)), 1e-9)
    and close(t.points[-1].east, h * math.sin(math.radians(45)), 1e-9),
    "a straight hole at constant inclination: TVD = MD cos(i), displacement = MD sin(i)",
)
B = 10.0
R = 18000.0 / (math.pi * B)
kop = 5000.0
st = [S(0, 0, 90), S(kop, 0, 90)] + [S(kop + k * 100.0, min(90.0, k * B), 90) for k in range(1, 10)]
st.append(S(kop + 90 / B * 100.0, 90.0, 90))
t = mc.compute(st)
last = t.points[-1]
check(
    close(last.tvd, kop + R, 1e-7) and close(last.east, R, 1e-7) and close(last.north, 0, 1e-7),
    "a circular build from vertical to horizontal is exact: TVD = KOP + R, displacement = R",
)
check(
    all(p.dls is None or close(p.dls, B, 1e-9) or p.md <= kop for p in t.points),
    "dogleg severity of a 10 degree per 100 ft build reads 10",
)
md_q = kop + 437.0
p = mc.at_md(t, md_q)
phi = (md_q - kop) / R
check(
    p is not None
    and close(p.tvd, kop + R * math.sin(phi), 1e-7)
    and close(p.east, R * (1 - math.cos(phi)), 1e-7)
    and close(p.inc, math.degrees(phi), 1e-7),
    "a point between stations lies on the arc, not on the chord",
)
t = mc.compute([S(0, 90, 359), S(100, 90, 1)], mc.Tie(inc=90, azi=359))
chord = 100 * math.sin(math.radians(1)) / math.radians(1)
check(
    close(t.points[-1].dogleg, 2.0, 1e-9)
    and close(t.points[-1].east, 0.0, 1e-9)
    and close(t.points[-1].north, chord, 1e-9),
    "azimuth 359 to 1 is a 2 degree turn through north, not 358 the other way",
)
t = mc.compute([S(0, 30, 45), S(100, 30.0000001, 45)], mc.Tie(inc=30, azi=45))
check(
    t.ok and close(t.points[-1].tvd, 100 * math.cos(math.radians(30)), 1e-6),
    "a dogleg near zero is computed by its series",
)
check(
    close(mc.ratio_factor(1e-6), 1.0, 1e-12) and close(mc.ratio_factor(1.0), 2 * math.tan(0.5), 1e-12),
    "the ratio factor: 1 at a vanishing dogleg, (2/b) tan(b/2) otherwise",
)
# reference positions from an independent implementation (wellpathpy 0.5.0, minimum curvature), fixed here
REFS = {
    "horizontal": (
        [
            (0, 0, 0),
            (500, 0, 0),
            (5000, 0, 0),
            (5500, 10, 45),
            (6000, 30, 47),
            (6500, 60, 50),
            (7000, 90, 52),
            (12000, 90, 52),
        ],
        (6442.448605, 3755.931974, 4728.960958),
    ),
    "wraparound": (
        [(0, 0, 0), (1000, 0, 0), (1500, 20, 350), (2000, 40, 355), (2500, 45, 5), (3000, 45, 12), (4000, 44, 358)],
        (3358.49409, 1712.593409, 70.980707),
    ),
    "s_shape": (
        [(0, 0, 0), (1000, 0, 0), (2000, 25, 120), (4000, 25, 120), (5000, 0, 120), (8000, 0, 120)],
        (7749.754994, -637.344997, 1103.913916),
    ),
}
for name, (stations, (tvd, n, e)) in REFS.items():
    t = mc.compute([S(*x) for x in stations])
    q = t.points[-1]
    check(
        close(q.tvd, tvd, 2e-6) and close(q.north, n, 2e-6) and close(q.east, e, 2e-6),
        f"agrees with an independent implementation to a millionth of a foot: {name}",
    )
t = mc.compute([S(0, 0, 0), S(1000, 10, 10)], azimuth_reference="magnetic", declination=7.0)
check(close(t.points[-1].azi, 17.0, 1e-12), "a magnetic azimuth is turned to true north by the declination")
t = mc.compute([S(0, 0, 0), S(1000, 10, 10)], azimuth_reference="grid")
check(
    not t.ok and any(i.code == "azimuth_reference" for i in t.issues),
    "a grid azimuth without its convergence is refused",
)
t = mc.compute([S(0, 0, 0), S(1000, 5, 10), S(900, 6, 10)])
check(not t.ok and any(i.code == "nonmonotonic_md" for i in t.issues), "a depth that goes back stops the computation")
t = mc.compute([S(0, 0, 0), S(1000, 5, 10), S(1000, 5, 10), S(2000, 6, 12)])
check(
    t.ok and any(i.code == "repeated_station" for i in t.issues) and len(t.points) == 3,
    "a repeated station is dropped once, said",
)
t = mc.compute([S(0, 0, 0), S(1000, 5, 10), S(1000, 7, 10)])
check(
    not t.ok and any(i.code == "conflicting_station" for i in t.issues), "the same depth with other angles stops it"
)
t = mc.compute([S(0, 0, 0), S(1000, 190, 10)])
check(not t.ok and any(i.code == "inclination_range" for i in t.issues), "an inclination out of range stops it")
t = mc.compute([S(0, 0, 0), S(1000, float("nan"), 10)])
check(not t.ok and any(i.code == "missing_value" for i in t.issues), "a missing angle stops it; none is invented")
t = mc.compute([S(1500, 2, 40), S(2500, 30, 45)])
check(
    t.ok and any(i.code == "tie_in" for i in t.issues) and t.points[0].md == 0,
    "a survey starting below the tie-in says so",
)
t = mc.compute([S(*x) for x in REFS["horizontal"][0]])
d = mc.derive(t)
assert d is not None and d.kickoff and d.landing and d.toe and d.lateral_md_ft is not None
check(
    d.kickoff.md == 5000 and d.landing.md == 7000 and d.toe.md == 12000 and close(d.lateral_md_ft, 5000),
    "kickoff, landing (heel), toe and lateral length by their stated rules",
)
check(
    close(mc.tvdss(9000, 2700), 6300) and close(mc.elevation(9000, 2700), -6300), "TVD below sea level and elevation"
)
random.seed(7)
worst = 0.0
for _ in range(40):
    st = [S(0, 0, 0)]
    for k in range(1, 30):
        st.append(
            S(
                st[-1].md + random.uniform(20, 300),
                min(179, max(0, st[-1].inc + random.uniform(-6, 9))),
                (st[-1].azi + random.uniform(-20, 20)) % 360,
            )
        )
    t = mc.compute(st)
    for k in range(1, len(t.points)):  # each step's length never exceeds its course length (an arc's chord)
        a, b = t.points[k - 1], t.points[k]
        worst = max(worst, math.dist((a.tvd, a.north, a.east), (b.tvd, b.north, b.east)) - (b.md - a.md))
check(worst <= 1e-9, "no step between stations is longer than the hole between them")

# ------------------------------------------------------------------------------------------------------ units --
print("units")
check(
    U.volume(1, "bbl", "gal") == 42 and close(U.volume(1, "acre_ft", "bbl"), 7758.367, 1e-3),
    "a barrel is 42 gallons; an acre-foot 7,758.37 barrels",
)
check(close(U.volume(U.volume(12345.6, "m3", "acre_ft"), "acre_ft", "m3"), 12345.6, 1e-9), "volumes round-trip")
check(close(U.rate(1, "bpd", "gpm"), 42 / 1440, 1e-12) and close(U.rate(1440, "gpd", "gpm"), 1, 1e-12), "rates")
check(close(U.ft(1), 3.28083989, 1e-8) and U.m(1) == 0.3048, "feet and metres")
check(U.azimuth_delta(359, 1) == 2 and U.azimuth_delta(1, 359) == -2 and U.wrap360(-10) == 350, "azimuth arithmetic")
check(close(U.rate_over(42 * 1440, 1)["bpd"], 1440, 1e-9), "a volume over a stated number of days as a rate")

# ---------------------------------------------------------------------------------------------------- well ids --
print("well identity")
forms = ["31743570", "4231743570", "42-317-43570", "42-317-43570-00", "42317435700000"]
check(
    {wellid.api10(f) for f in forms} == {"4231743570"} and wellid.display("31743570") == "42-317-43570",
    "every common form of an API number is one well",
)
check(
    wellid.well_uid("31743570") == "tx:api:4231743570"
    and wellid.wellbore_uid("42-317-43570-01") == "tx:api:4231743570-01"
    and (wellid.parse_uid("tx:api:4231743570-01") or {}).get("sidetrack") == "01",
    "canonical well and wellbore ids",
)
check(
    wellid.api10("43-317-43570") is None
    and wellid.api10("123") is None
    and wellid.county_fips("31743570") == "48317",
    "a number that is not a Texas API is not one; the county is the API's",
)

# ------------------------------------------------------------------------------------------------ trajectories --
print("trajectories from records")
fr = geodesy.Frame(32.43, -101.89)
base = {
    "api": "31799999",
    "lat": 32.44,
    "lon": -101.89,
    "blat": 32.412,
    "blon": -101.888,
    "td": 9000,
    "elev": [2700, "GR"],
    "horizontal": True,
    "perf_top": 9300,
    "perf_bottom": 19100,
    "lateral_ft": 9800,
    "compl": "2021-01-01",
    "frac": {"tvd": 9020.0, "water_gal": 2.0e7},
    "casing": [[5.5, None, 19200, None, 2000, 8.5, "0"]],
}
g = T.build(base, fr, default_ground=2700)
check(
    g["class"] == "B" and g["construction"].startswith("horizontal"),
    "a horizontal with its records is class B, constructed",
)
check(
    close(g["derived"]["heel_md_model_ft"], 9300, 0.11) and T.R_MIN <= g["derived"]["build_radius_ft"] <= T.R_MAX,
    "the curve is solved so the heel falls at the first perforation's measured depth",
)
check(
    all(s["estimated"] for s in g["segments"]) and any("casing shoe" in c["what"] for c in g["checks"]),
    "every constructed segment is marked estimated, and the construction is checked against the casing shoe",
)
g2 = T.build({**base, "frac": {"tvd": 11000.0}}, fr, default_ground=2700)
check(
    g2["derived"]["landing_tvd_ft"] == 9000 and any("cannot be" in c["what"] for c in g2["checks"]),
    "a vertical depth deeper than the first perforation's measured depth is set aside, and said",
)
g3 = T.build({**base, "elev": [247, "KB"]}, fr, default_ground=2700)
check(
    g3["depth_reference"]["elevation_ft"] == 2700 and any("filing error" in a for a in g3["assumptions"]),
    "an elevation far from the area's ground is set aside as a filing error, and said",
)
g4 = T.build(
    {
        "api": "31799998",
        "lat": 32.44,
        "lon": -101.89,
        "blat": 32.41,
        "blon": -101.88,
        "horizontal": True,
        "hz_permit": {"issued": "2024-01-02", "permitted_td": 9500},
        "elev": [2700, "GR"],
    },
    fr,
    default_ground=2700,
)
check(
    g4["class"] == "D" and g4["construction"] == "permit", "a permit with no completion is drawn as planned (class D)"
)
g5 = T.build(
    {"api": "31799997", "lat": 32.44, "lon": -101.89, "compl": "1985-01-01", "elev": [2700, "GR"]},
    fr,
    default_ground=2700,
)
check(g5["class"] == "C" and not g5["path"], "a drilled hole without a depth is locations only: no path is invented")
g6 = T.build(
    {
        "api": "31799996",
        "lat": 32.44,
        "lon": -101.89,
        "blat": 32.44,
        "blon": -101.89,
        "td": 9100,
        "compl": "1984-01-01",
        "elev": [2700, "GR"],
        "perf_top": 8100,
        "perf_bottom": 9050,
    },
    fr,
    default_ground=2700,
)
check(
    g6["class"] == "B" and len(g6["path"]) == 2 and close(g6["path"][1][2], 2700 - 9100) and g6["perforations"],
    "a vertical hole is drawn straight down to its total depth, its perforations placed by depth",
)
check(
    set(quality.CLASSES) == {"A", "B", "C", "D"}
    and quality.allows("C", "separation") is False
    and quality.allows("B", "separation") == "indicative",
    "the four geometry classes and what each allows",
)

# ------------------------------------------------------------------------------------------------ formations --
print("formations")
cases = {
    "SPRAYBERRY": "Spraberry",
    "LOWER SPRABERRY": "Lower Spraberry",
    "WOLFCAMP B": "Wolfcamp B",
    "DEAN": "Dean",
    "SAN ANDRES": "San Andres",
    "CLEARFORK": "Clear Fork",
    "JO MILL": "Jo Mill",
    "ELLENBURGER": "Ellenburger",
}
check(all(F.read_name(k) == v for k, v in cases.items()), "filed names read into canonical units")
check(
    F.read_name("2ND BONE SPRING", "delaware") == "Second Bone Spring"
    and F.read_name("2ND BONE SPRING", "midland") is None,
    "a Delaware Basin name is read in the Delaware framework only",
)
check(F.read_name("SOME RANCH SAND") is None, "a name no pattern reads stays unread, never guessed")
picks = []
random.seed(3)
for k in range(40):
    x, y = random.uniform(-8000, 8000), random.uniform(-8000, 8000)
    picks.append(F.Pick(f"9{k:07d}", "Dean", "k", 0.0, -6000 + 0.01 * x, x, y, "GR"))
picks.append(F.Pick("99999999", "Dean", "k", 0.0, -9000.0, 10.0, 10.0, "GR"))
s = F.surface("Dean", picks, 500.0, (-8000, -8000, 8000, 8000))
assert s is not None
check(
    s is not None and any(a["api"] == "99999999" for a in s["set_aside"]) and s["cross_validation"]["mae_ft"] < 30,
    "a surface sets a wild pick aside and states its leave-one-out error",
)
picks2 = [F.Pick(p.api, "Wolfcamp", "k", 0.0, p.subsea_ft - 250, p.x, p.y, "GR") for p in picks[:40]]
s2 = F.surface("Wolfcamp", picks2, 500.0, (-8000, -8000, 8000, 8000))
assert s2 is not None
b = F.bench_at(-6100.0, 0.0, 0.0, {"Dean": s, "Wolfcamp": s2})
check(b["unit"] == "Dean" and b["next_unit"] == "Wolfcamp", "a depth between two tops lies in the upper unit")
top0 = F.surface_at(s, 0.0, 0.0)
assert top0 is not None
b2 = F.bench_at(top0 - 0.5 * s["cross_validation"]["mae_ft"], 0.0, 0.0, {"Dean": s, "Wolfcamp": s2})
check(
    b2.get("near_boundary") is not None,
    "a depth within a surface's own error of its top is said to be near the boundary",
)
b3 = F.bench_at(-7500.0, 0.0, 0.0, {"Dean": s, "Wolfcamp": s2})
check(b3["unit"] is None and "not mapped" in b3["why"], "a depth far below the deepest mapped top gets no bench")

def _maps() -> None:
    """Contours on exact shapes, an isopach that crosses, and the distance to a pick."""
    g = {"x0": 0.0, "y0": 0.0, "dx": 100.0, "dy": 100.0, "nx": 11, "ny": 6,
         "z": [[float(i * 100) for i in range(11)] for _j in range(6)]}
    c = F.contour_lines(g, levels=[250.0])
    xs = {p[0] for path in c["lines"][0]["paths"] for p in path}
    check(len(c["lines"][0]["paths"]) == 1 and xs == {250.0}, "a plane's contour is a straight line where it should be")
    n = 41
    cone = {"x0": -2000.0, "y0": -2000.0, "dx": 100.0, "dy": 100.0, "nx": n, "ny": n,
            "z": [[math.hypot(-2000 + i * 100, -2000 + j * 100) for i in range(n)] for j in range(n)]}
    ring = F.contour_lines(cone, levels=[1000.0])["lines"][0]["paths"]
    rr = [math.hypot(*q) for q in ring[0]]
    check(len(ring) == 1 and ring[0][0] == ring[0][-1] and min(rr) > 990 and max(rr) < 1001,
          "a cone's contour is one closed ring at its radius")
    holed = dict(cone, z=[row[:] for row in cone["z"]])
    holed["z"][20][20] = None
    check(not F.contour_lines(holed, levels=[50.0])["lines"], "no contour is drawn where the surface is missing")
    saddle = {"x0": 0.0, "y0": 0.0, "dx": 1.0, "dy": 1.0, "nx": 2, "ny": 2, "z": [[1.0, 0.0], [0.0, 1.0]]}
    sl = F.contour_lines(saddle, levels=[0.5])["lines"][0]["paths"]
    check(len(sl) == 2, "a saddle cell gives two lines, read by its centre")
    check(F.contour_interval(-6636, -5959) == 100.0 and F.contour_interval(0, 40) == 5.0,
          "the contour interval is a round step giving about ten lines")
    up = {"unit": "A", "grid": {**{k: g[k] for k in ("x0", "y0", "dx", "dy", "nx", "ny")},
                                "z": [[-1000.0, -1000.0], [-1000.0, None]]}, "cross_validation": {"rmse_ft": 30.0}}
    up["grid"]["nx"] = up["grid"]["ny"] = 2
    lo = {"unit": "B", "grid": dict(up["grid"], z=[[-1200.0, -900.0], [-1100.0, -1100.0]]),
          "cross_validation": {"rmse_ft": 40.0}}
    iso = F.isopach(up, lo)
    check(iso["grid"]["z"] == [[200.0, None], [100.0, None]] and iso["crossed_nodes"] == 1 and iso["nodes"] == 2
          and iso["error_ft_indication"] == 50.0,
          "an isopach: upper top less lower; a crossing left empty and counted; the error an indication")
    try:
        F.isopach(up, dict(lo, grid=dict(lo["grid"], dx=50.0)))
        ok = False
    except ValueError:
        ok = True
    check(ok, "two surfaces on different grids are not differenced")
    cov = F.coverage({"unit": "A", "grid": dict(up["grid"], z=[[1.0, 1.0], [1.0, None]])}, [(0.0, 0.0)])
    check(cov["grid"]["z"] == [[0, 100], [100, None]] and cov["distance_ft"]["max"] == 100,
          "coverage: each node's distance to the nearest pick, none outside the surface")


_maps()


# ----------------------------------------------------------------------------------------------- measurements --
print("measurements")
d, _, _ = M.segment_distance([0, 0, 0], [1000, 0, 0], [0, 660, 0], [1000, 660, 0])
check(close(d, 660), "parallel segments: their separation")
d, _, _ = M.segment_distance([0, 0, 0], [1000, 0, 0], [500, -500, 100], [500, 500, 100])
check(close(d, 100), "skew segments: the common perpendicular")
d, _, _ = M.segment_distance([0, 0, 0], [0, 0, 0], [3, 4, 0], [3, 4, 0])
check(close(d, 5), "two points")
sep = M.min_separation([[0, 0, -100], [5000, 0, -100]], [[0, 660, -150], [5000, 660, -150]])
assert sep is not None
check(
    close(sep["horizontal_ft"], 660) and close(sep["vertical_ft"], 50),
    "minimum separation of two paths, across and in depth",
)
sq = [[[0, 0], [1000, 0], [1000, 1000], [0, 1000], [0, 0]]]
fi = M.footage_inside([[-500, 500, 0], [1500, 500, -10]], sq)
check(
    close(fi["plan_ft"], 1000, 1e-6) and fi["along_hole_ft"] > 1000,
    "footage under a polygon, in plan and along the hole",
)
fi2 = M.footage_inside([[500, 500, 0], [500, 500, -9000]], sq)
check(
    fi2["plan_ft"] == 0 and close(fi2["along_hole_ft"], 9000), "a vertical hole has no plan footage, all of it under"
)
ls = M.lateral_spacing(
    {"heel": {"x": 0, "y": 0, "z": -100}, "toe": {"x": 0, "y": 10000, "z": -100}},
    {"heel": {"x": 880, "y": 500, "z": -100}, "toe": {"x": 880, "y": 9500, "z": -100}},
)
check(
    ls is not None and close(ls["plan_spacing_ft"], 880) and close(ls["overlap_ft"], 9000),
    "lateral spacing over the overlap",
)

# ----------------------------------------------------------------------------------------------- the screener --
print("the screener")
today = _dt.date(2026, 12, 20)
p = SCR.parse(
    "Show me all Wolfcamp A horizontal wells completed in Martin County during the last three years.", today
)
check(
    p["filters"].get("unit") == "Wolfcamp A"
    and p["filters"].get("horizontal") is True
    and p["filters"].get("completed_since") == "2023-12-20",
    "a question read into editable filters",
)
p = SCR.parse("Find the highest-producing wells within five miles of this property", today)
check(
    p["filters"].get("sort") == "-cum_oil" and p["filters"].get("radius_mi") == 3.0,
    "highest-producing, within a radius held",
)
p = SCR.parse("Show me every lateral passing beneath this section", today)
check(
    p["filters"].get("under_property") is True and p["filters"].get("horizontal") is True,
    "laterals beneath the section",
)
p = SCR.parse("Find operators with at least four new horizontal permits", today)
check(
    any("operators cannot be screened" in n for n in p["notes"]) and p["filters"].get("class") == "D",
    "an operator question is answered with what cannot be screened, never guessed",
)

# --------------------------------------------------------------------------------------------- water estimates --
print("water")
ws = [
    {
        "api": "a",
        "horizontal": True,
        "depths": {"lateral_ft": 10000},
        "completion": {"frac": {"base_water_gal": 2.0e7, "start": "2021-01-01"}},
    },
    {
        "api": "b",
        "horizontal": True,
        "depths": {"lateral_ft": 10000},
        "completion": {"frac": {"base_water_gal": 3.0e7, "start": "2022-01-01"}},
    },
    {"api": "c", "horizontal": False, "depths": {"lateral_ft": None}, "completion": None},
]
i = W.intensity(ws)
check(
    i["n"] == 2 and close(i["median_gal_per_ft"], 2500),
    "reported intensity per perforated foot, from disclosures only",
)
hp = [["2020-01", "2021-12", 1111], ["2022-01", "2024-01", 3333]]
ws2 = [{"api": a, "horizontal": True, "class": "B", "depths": {"lateral_ft": 10000}, "landing": {"unit": u},
        "surface": {"x": x, "y": 0.0},
        "completion": {"frac": {"base_water_gal": g, "start": "2021-03-05"}},
        "production": {"monthly": {"leases": [{"operator_history": h}]} if h else {}}}
       for a, u, g, x, h in (("p", "Wolfcamp", 2.0e7, 0.0, hp),
                             ("q", "Wolfcamp", 3.0e7, 150.0, [["2021-06", "2024-01", 2222]]),
                             ("r", "Spraberry", 4.0e7, 2000.0, None))]
ws2.append({"api": "s", "horizontal": True, "class": "D", "surface": {"x": -100.0, "y": 50.0},
            "derived": {"lateral_horizontal_model_ft": 10000.0}})
i2 = W.intensity(ws2)
pd = W.pads(ws2, i2)
check(
    {k: v["n"] for k, v in i2["by_unit"].items()} == {"Wolfcamp": 2, "Spraberry": 1}
    and close(i2["by_unit"]["Wolfcamp"]["median_gal_per_ft"], 2500)
    and list(i2["by_operator"]) == ["1111", "2222", W.NOT_ON_FILE]
    and len(pd["pads"]) == 1 and pd["pads"][0]["wells"] == ["p", "q", "s"] and pd["pads"][0]["drilled"] == 2
    and pd["pads"][0]["permitted"] == 1 and pd["pads"][0]["locations_only"] == 0
    and pd["pads"][0]["reported_base_water_bbl"] == round(5.0e7 / 42)
    and pd["pads"][0]["estimated"]["median_bbl"] == round(3000 * 10000 / 42),
    "water by landing unit and by the operator number of record in the job's month (the first after it, or none "
    "on file); a pad of three read from surface locations within 300 ft, its reported water and its permit's estimate",
)
e = W.estimate(10000, i)
check(
    close(e["median"]["gal"], 2.5e7)
    and close(e["median"]["bbl"], 2.5e7 / 42, 1e-3)
    and "not freshwater" in e["basis"],
    "an estimate in every unit, and never called freshwater demand",
)

# ------------------------------------------------------------------------------------------ a real Martin scene --
print("the Martin County scene")
try:
    from subsurface import scene as SC

    sc = SC.for_property("tx:48317:a346:bB:s70")
    c = sc["counts"]
    check(
        c["wells"] > 50 and c["class_a"] == 0 and c["under_property"] >= 10,
        f"real wells, none surveyed, paths under ({c})",
    )
    check(
        sc["property"]["acreage"]["drawn_minus_roll"] == 13.1
        and sc["property"]["acreage"]["roll_acres_total"] == 625.0,
        "the roll's 625.0 acres and the drawing's 638.1: a 13.1-acre difference, derived from the records",
    )
    check(
        any(b["kind"] == "survey" and 600 < b["acres"] < 680 for b in sc["boundaries"]), "the survey polygon is held"
    )
    rrc = json.load(open(os.path.join(SC.RECORDS, "martin", "dossiers", "sec70-blk-b", "rrc.json"), encoding="utf-8"))
    names = {str(w.get(k)).strip().upper() for w in rrc["wells"] for k in ("operator", "lease") if w.get(k)}
    blob = json.dumps(sc).upper()
    check(names and not any(n in blob for n in names if len(n) > 3), "no operator or lease name reaches the scene")
    blob_r = REP.html(sc).upper() + REP.markdown(sc).upper() + REP.wells_csv(sc).upper()
    check(not any(n in blob_r for n in names if len(n) > 3), "nor the report or its exports")
    scope_p = os.path.join(SC.RECORDS, "martin", "dossiers", "sec70-blk-b", "scope.json")
    scope = json.load(open(scope_p, encoding="utf-8"))
    sv_name = str((scope.get("survey") or {}).get("survey") or "").strip().upper()
    check(len(sv_name) > 3 and sv_name not in blob and sv_name not in blob_r
          and sv_name not in REP.months_csv(sc).upper(),
          "the survey's name (a grantee's) reaches neither the scene nor the report and exports")
    res = (sc["property"]["dossier"] or {}).get("research") or {}
    check(res.get("collections_searched") and res.get("workspace", "").startswith("/property?uid=")
          and all(not isinstance(v, str) or k in ("workspace", "said_as") for k, v in res.items()),
          "the county research is linked by its counts and the property workspace, never by its prose")
    q = REP.questions(sc)
    check(
        any("does not name" in x for x in q),
        "the report asks about wells under the land the county list does not name",
    )
    gj = REP.geojson(sc)
    check(
        gj["type"] == "FeatureCollection" and any(f["geometry"]["type"] == "LineString" for f in gj["features"]),
        "GeoJSON export carries the paths in three dimensions",
    )
    check(
        "<kml" in REP.kml(sc) and "not a survey station" in REP.points_csv(sc),
        "KML export, and model points said as such",
    )
    lands = [w["landing"]["unit"] for w in sc["wells"] if w.get("landing") and w["landing"].get("unit")]
    check(lands and set(lands) <= set(F.MIDLAND_ORDER), "every landing read is a Midland Basin unit")
except Exception as exc:  # noqa: BLE001
    check(False, f"the Martin County scene builds ({type(exc).__name__}: {exc})")

_surf = (sc.get("formations") or {}).get("surfaces") or {}
check(_surf and all((s.get("contours") or {}).get("lines") for s in _surf.values())
      and all(ln["z"] % s["contours"]["interval_ft"] == 0 for s in _surf.values() for ln in s["contours"]["lines"]),
      f"every surface of the real scene carries its structure contours ({len(_surf)} surfaces)")

# ------------------------------------------------------------------------------------------------ production --
print("production")
import numpy as np  # noqa: E402

from subsurface import prodmonthly as PM, production as PR  # noqa: E402

qi, di, bq = 800.0, 2.0, 0.9
r0 = PR.rate("hyperbolic", [0.0, 1.0], qi, di, bq)
check(close(float(r0[0]), qi) and close(float(r0[1]), qi / (1 + bq * di) ** (1 / bq), 1e-9),
      "Arps' hyperbolic curve")
_h0 = float(PR.rate("hyperbolic", [1.0], qi, di, 1e-6)[0])
_e1 = float(PR.rate("exponential", [1.0], qi, di, 0)[0])
_h1 = float(PR.rate("hyperbolic", [2.0], qi, di, 1.0)[0])
_hm = float(PR.rate("harmonic", [2.0], qi, di, 1)[0])
check(
    close(_h0, _e1, 1e-2) and close(_h1, _hm, 1e-9),
    "the hyperbolic tends to the exponential as b falls to nought, and is the harmonic at b of one",
)
ts = (di / PR.D_MIN - 1) / (bq * di)
qa, qb = (float(v) for v in PR.rate("modified_hyperbolic", [ts - 1e-7, ts + 1e-7], qi, di, bq))
d_at = di / (1 + bq * di * ts)
check(
    close(qa, qb, 1e-6) and close(d_at, PR.D_MIN, 1e-12),
    "the modified hyperbolic turns exponential where the decline reaches its terminal rate, without a step",
)


def _synthetic(months, f, start=202001):
    out, ym = [], start
    for i in range(months):
        q = f(i / 12.0)
        out.append([ym, int(round(q * PR.days_in(ym))), 0, 0, int(round(q * PR.days_in(ym) * 1.5))])
        ym = PR.ym_add(ym, 1)
    newest = PR.ym_str(PR.ym_add(start, months - 1))
    return {"basis": "well", "months": out, "leases": [], "newest_month": newest}


syn = _synthetic(36, lambda t: float(PR.rate("hyperbolic", [t], qi, di, bq)[0]))
fz = PR.fit(syn)
hy = fz["models"]["hyperbolic"]
check(
    fz["state"] == "fitted" and abs(hy["qi_bpd"] / qi - 1) < 0.01 and abs(hy["di_nominal_a_year"] / di - 1) < 0.02
    and abs(hy["b"] - bq) < 0.03 and hy["r2_log"] > 0.999,
    f"a fit recovers a known hyperbolic decline (qi {hy['qi_bpd']}, Di {hy['di_nominal_a_year']}, b {hy['b']})",
)
check(fz["best_by_aic"] in ("hyperbolic", "modified_hyperbolic") and fz["models"]["exponential"]["aic"] > hy["aic"],
      "and the hyperbolic fits it better than the exponential by AIC")
fc = hy["forecast"]
check(fc["modelled_recovery_bbl"] > fc["reported_to_date_bbl"] and "not reserves" in fc["said_as"],
      "a forecast adds modelled months to the reported ones and says it is not reserves")
gap = _synthetic(14, lambda t: 300.0)
gap["months"] = [m for i, m in enumerate(gap["months"]) if i != 5]
gap["months"][7] = [gap["months"][7][0], 0, 0, 0, 0]
sh = PR.metrics(gap)["shut_in"]
check(sh["months_without_a_report"] == 1 and sh["months_shut_in"] == 1,
      "a month with no filed report is unknown, a filed nought is a shut-in month: neither is taken for the other")
check(
    PR.fit_quality({"r2_log": 0.3, "at_bound": [], "b": 1.0}) == "weak"
    and PR.fit_quality({"r2_log": 0.9, "at_bound": ["b"], "b": 2.0}) == "weak"
    and PR.fit_quality({"r2_log": 0.9, "at_bound": ["b"], "b": 0.01}) == "good"
    and PR.fit_quality({"r2_log": 0.6, "at_bound": [], "b": 0.8}) == "fair",
    "a fit is weak when it misses most of the spread or runs out of room, and b at its floor is an exponential",
)
short = _synthetic(6, lambda t: 300.0)
check(PR.fit(short)["state"] == "not fitted" and "too few" in PR.fit(short)["reason"], "too few months are not fitted")
lease = dict(syn, basis="lease")
check(PR.fit(lease)["state"] == "not fitted" and PR.metrics(lease, completed_ft=10000)["per_1000_ft"] is None,
      "a shared lease's months are not fitted and give no per-foot figure")
check(PM.lease_key("O", "10", "59378") == "O-10-059378" and PM.lease_key("X", "10", "1") is None
      and PM._runs([(202001, "1"), (202002, "1"), (202003, "2")]) == [[202001, 202002, "1"], [202003, 202003, "2"]],
      "the extract's lease keys and its operator runs")
ex = PM.load_all()
rec = ex[0]["meta"]["reconciled_with_store"] if ex else {}
check(bool(ex) and rec["differ"] == 0 and rec["same"] > 100,
      f"the months held add up to the wells store's own sums ({rec})")
al = PR.allocate("O-10-059378")
check(al.get("state") == "modelled" and al["reconciled"]["largest_miss"] < 1e-6 and set(al["methods"]) ==
      set(PR.ALLOC_METHODS), "an allocation gives out a lease's months by three rules, each adding back to the lease")
moved = [x for x in al["bores"] if x["moved_to_own_lease"]]
check(bool(moved) and all(x["end"] is not None for x in moved),
      "a bore's share of a lease ends when it reports on a lease of its own")
old = PR.series("31732783")
check(old is not None and old["before_the_dump"] and PR.fit(old)["state"] == "not fitted"
      and all(v is None for v in PR.metrics(old)["first_months"].values()),
      "a well on production before the dump begins has no first months and no fitted decline")
try:
    wp = [w for w in sc["wells"] if ((w.get("production") or {}).get("monthly") or {}).get("held")]
    dec = [w for w in wp if w["production"]["monthly"].get("decline")]
    alw = [w for w in wp if w["production"]["monthly"].get("allocated")]
    check(len(wp) > 50 and len(dec) >= 10 and len(alw) >= 20,
          f"the scene's wells carry their months' figures ({len(wp)}), fits ({len(dec)}) and allocations ({len(alw)})")
    check(all(w["production"]["monthly"]["basis"] == "well" for w in dec),
          "only a well's own months are fitted")
    check(all(w["production"]["monthly"]["metrics"].get("per_1000_ft") is None
              for w in wp if w["production"]["monthly"]["basis"] == "lease"),
          "a shared lease gives no well a per-foot figure")
    weak = [w for w in dec if w["production"]["monthly"]["decline"].get("quality") == "weak"]
    cmpd = PR.compare(sc["wells"], "landing")
    n_dec = sum(g["first_year_decline_pct"].get("n", 0) for g in cmpd["groups"].values())
    hz_fit = [w for w in dec if w["horizontal"] and w["class"] in ("A", "B") and (w.get("landing") or {}).get("unit")]
    check(n_dec == len([w for w in hz_fit if w not in weak]),
          f"a weak fit is left out of the group figures ({len(weak)} weak of {len(dec)})")
    check(cmpd["groups"] and all(g["well_basis"] + g["lease_basis"] + g["without_months"] <= g["bores"]
                                 for g in cmpd["groups"].values()), "the groups count their bores by basis")
    ops = PR.operators(sc["wells"])
    o1 = ops["operators"][0]
    keys = {L["lease"] for w in sc["wells"] for L in (((w.get("production") or {}).get("monthly") or {}).get("leases")
                                                       or []) if L.get("operator_no") == o1["operator_no"]}
    tots = [PR.lease_total(k) for k in keys]
    tot = sum(t[0] + t[2] for t in tots if t)
    check(o1["leases_liquids_bbl"] == tot and all(str(r["operator_no"]).isdigit() for r in ops["operators"]),
          "an operator's figure sums its leases once each, and the operator is a number")
    items = []
    for w in dec:
        se = PR.series(w["api8"]) if w["horizontal"] else None
        if se is not None:
            items.append((se, SC.completed_length(w)[0]))
    tcv = PR.type_curve(items, months=24)
    ordered = all((c["n"] == 0) or (c["p90"] <= c["p50"] <= c["p10"]) for c in tcv["curve"])
    check(tcv["bores"] > 0 and ordered and all(c["n"] <= tcv["bores"] for c in tcv["curve"]),
          "the type curve's P90, P50 and P10 are in order")
    blob = json.dumps([PR.operators(sc["wells"]), PR.compare(sc["wells"], "operator"),
                       [PR.series(w["api8"]) for w in wp[:30]]]).upper()
    check(not any(n in blob for n in names if len(n) > 3), "no operator or lease name reaches the production figures")
    md = REP.markdown(sc)
    mc_csv = REP.months_csv(sc)
    check("## Production" in md and "not reserves" in md and "| P-5 |" in md,
          "the report carries production on its basis, the operators by number and the fits as modelled")
    check("## Water round the property" in md and "lies in Permian Basin UWCD" in md
          and "not the property's water" in md and "never a finding about a well" in md
          and "Water round the property" in REP.html(sc),
          "the report carries the water round the property: the district, TWDB's wells and readings, the aquifer "
          "tops and the protection figures, each said as what it is")
    lines = mc_csv.splitlines()
    kinds = {ln.split(",")[0] for ln in lines[1:]}
    check(len(lines) > 1000 and kinds <= {"well", "lease"} and "lease" in kinds,
          "the months export gives each well's own months, and a shared lease's once")
    import io as _io

    from openpyxl import load_workbook

    wb = load_workbook(_io.BytesIO(REP.workbook(sc)), read_only=True)
    check(set(wb.sheetnames) >= {"About", "Wells", "Production months", "Fits", "Operators", "Groups", "Formations"},
          "the workbook holds the wells, months, fits, operators, groups and formations")
    cells = " ".join(str(c) for ws_ in wb.worksheets for row in ws_.iter_rows(values_only=True) for c in row if c)
    check(not any(n in cells.upper() for n in names if len(n) > 3) and not any(
        str(c).startswith("=") for ws_ in wb.worksheets for row in ws_.iter_rows(values_only=True) for c in row if c),
        "no name and no formula in the workbook")
except Exception as exc:  # noqa: BLE001
    check(False, f"the scene's production figures ({type(exc).__name__}: {exc})")

# ---------------------------------------------------------------------------------------------------- surveys --
print("surveys")
try:
    import sqlite3

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, store as STORE, surveys as SV

    API._cache.clear()
    rec = STORE.well("31744895")
    assert rec is not None
    fr = geodesy.Frame(round(rec["lat"], 6), round(rec["lon"], 6))
    azi = fr.azimuth((rec["lon"], rec["lat"]), (rec["blon"], rec["blat"]))
    land = float((rec.get("frac") or {}).get("tvd") or rec["td"])
    R = 18000.0 / math.pi / 10.0  # a 10 degree per 100 ft build
    kop = land - R
    reach = geodesy.geodesic_ft((rec["lon"], rec["lat"]), (rec["blon"], rec["blat"]))
    # A SYNTHETIC survey, made here for the test only: straight down, a 10 degree build to horizontal, then a lateral
    # on the azimuth from the surface location to the bottom-hole spot. It is not this well's survey.
    st = [mc.Station(0.0, 0.0, 0.0), mc.Station(kop, 0.0, azi)]
    md = kop
    while md < kop + R * math.pi / 2 - 1e-6:
        md = min(md + 100.0, kop + R * math.pi / 2)
        st.append(mc.Station(md, (md - kop) / R * 180 / math.pi, azi))
    end_md = md + reach - R
    while md < end_md - 1e-6:
        md = min(md + 100.0, end_md)
        st.append(mc.Station(md, 90.0, azi))
    tj = mc.compute(st)
    txt = "Synthetic survey for the suite\nMD,INC,AZI,TVD,NS,EW\n" + "\n".join(
        f"{p.md:.2f},{p.inc:.4f},{p.azi:.4f},{p.tvd:.2f},{p.north:.2f},{p.east:.2f}" for p in tj.points)
    pz = SV.parse(txt)
    check(len(pz["stations"]) == len(st) and pz["header_row"] == 2 and pz["own_columns"],
          "a survey's text is read from its header: measured depth, inclination, azimuth and its own columns")
    for bad, why in (("depth,angle\n1,2", "no header"), ("MD,INC,AZI\n100,0,0", "one station")):
        try:
            SV.parse(bad)
            check(False, f"a survey with {why} is refused")
        except ValueError:
            check(True, f"a survey with {why} is refused, not guessed")
    ev = SV.evaluate(rec, fr, pz, azimuth_reference="true")
    by = {c["what"]: c for c in ev["checks"]}
    own_c = by["the survey's own TVD, north and east against this computation"]
    check(ev["fit_for_review"] and own_c["largest_ft"] < 0.05,
          f"the stations compute, and agree with the survey's own columns ({own_c['largest_ft']} ft)")
    bhl = by["the last station against the bottom-hole spot on file, in plan"]
    check(bhl["distance_ft"] < 300, f"the synthetic lateral ends near the bottom-hole spot ({bhl['distance_ft']} ft)")
    evm = SV.evaluate(rec, fr, pz, azimuth_reference="magnetic")
    check(not evm["fit_for_review"], "a magnetic survey without its declination does not compute")
    try:
        SV.evaluate(rec, fr, pz, azimuth_reference="grid")
        check(False, "a grid survey needs its projected system")
    except ValueError:
        check(True, "a grid survey without its projected system is refused")
    cg = SV.grid_convergence("EPSG:32139", rec["lon"], rec["lat"])
    check(abs(cg) < 3, f"the grid convergence of a Texas state plane zone at the well ({cg:.3f} degrees)")

    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row
    SV.ensure(con)

    def _sq(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def _sq1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def _sx(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    users = {"analyst": {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "admin": {"id": 2, "role": "admin", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "other": {"id": 3, "role": "admin", "workspace_id": 2, "workspace": {"plan": "pro"}}}

    def req_roles(u, *roles):
        from fastapi import HTTPException

        if u["role"] not in roles:
            raise HTTPException(403, "role")

    app2 = FastAPI()
    API.bind(current=lambda req: users[req.headers.get("x-test-user", "analyst")], require=req_roles, q=_sq, q1=_sq1,
             x=_sx, con=con)
    app2.include_router(API.router)
    c2 = TestClient(app2)
    body = {"api": "42-317-44895", "text": txt, "azimuth_reference": "true", "source_note": "synthetic, the suite"}
    r1 = c2.post("/api/v1/subsurface/surveys", json=body, headers={"x-test-user": "analyst"})
    j1 = r1.json()
    check(r1.status_code == 200 and j1["status"] == "pending", "an analyst's upload waits in the queue")
    r2 = c2.post(f"/api/v1/subsurface/surveys/{j1['id']}/decision", json={"decision": "accept"},
                 headers={"x-test-user": "analyst"})
    check(r2.status_code == 403, "an analyst cannot accept a survey")
    r3 = c2.post("/api/v1/subsurface/surveys", json=body, headers={"x-test-user": "admin"})
    r4 = c2.post(f"/api/v1/subsurface/surveys/{r3.json()['id']}/decision", json={"decision": "accept"},
                 headers={"x-test-user": "admin"})
    check(r4.status_code == 403, "nobody accepts their own upload")
    pid = "tx:48317:a346:bB:s70"
    before = c2.get("/api/v1/subsurface/scene", params={"pid": pid}, headers={"x-test-user": "admin"}).json()
    r5 = c2.post(f"/api/v1/subsurface/surveys/{j1['id']}/decision", json={"decision": "accept", "note": "checked"},
                 headers={"x-test-user": "admin"})
    check(r5.status_code == 200 and r5.json()["status"] == "accepted", "an administrator accepts another's upload")
    r6 = c2.post(f"/api/v1/subsurface/surveys/{j1['id']}/decision", json={"decision": "reject"},
                 headers={"x-test-user": "admin"})
    check(r6.status_code == 409, "a decided survey is not decided again")
    after = c2.get("/api/v1/subsurface/scene", params={"pid": pid}, headers={"x-test-user": "admin"}).json()
    wa = next(w for w in after["wells"] if w["api8"] == "31744895")
    wb = next(w for w in before["wells"] if w["api8"] == "31744895")
    check(wb["class"] == "B" and wa["class"] == "A" and wa["survey"]["id"] == j1["id"]
          and after["counts"]["class_a"] == 1 and before["counts"]["class_a"] == 0,
          "once accepted, the well is drawn as surveyed in that workspace, with where the survey came from")
    check(wa["perforations"] and all(not sg["estimated"] for sg in wa["segments"]),
          "its perforations sit on the survey, and no part of its path is estimated")
    other = c2.get("/api/v1/subsurface/scene", params={"pid": pid}, headers={"x-test-user": "other"}).json()
    wo = next(w for w in other["wells"] if w["api8"] == "31744895")
    check(wo["class"] == "B" and other["counts"]["class_a"] == 0, "another workspace still sees the record-built path")
    lst = c2.get("/api/v1/subsurface/surveys", params={"status": "pending"}, headers={"x-test-user": "admin"}).json()
    check(len(lst["surveys"]) == 1 and lst["surveys"][0]["id"] == r3.json()["id"], "the queue lists what waits")
    con.executescript(SV.ROLLBACK)
    check(not _sq("select name from sqlite_master where name='subsurface_surveys'"), "the rollback drops the table")
    API._cache.clear()
except Exception as exc:  # noqa: BLE001
    check(False, f"the survey queue ({type(exc).__name__}: {exc})")

# -------------------------------------------------------------------------------------------------- economics --
print("economics")
from subsurface import economics as EC  # noqa: E402


def _economics() -> None:
    """The economics: inputs and their sources, a month by hand, the limit, the rate of return, a synthetic well, a
    type curve and the water. Synthetic series here are for the test only."""

    try:
        EC.resolve(EC.WELL_INPUTS, {"oil_price": 70})
        _ok = False
    except ValueError as e:
        _ok = "unknown inputs" in str(e)
    check(_ok, "an unknown input is refused")
    for _bad in ({"royalty": 1.2}, {"oil_price_usd_bbl": -5}, {"discount_rate": True}, {"opex_usd_month": "lots"}):
        try:
            EC.resolve(EC.WELL_INPUTS, _bad)
            _ok = False
        except ValueError:
            _ok = True
        check(_ok, f"an input out of its range, or not a number, is refused: {_bad}")
    ev, esaid = EC.resolve(EC.WELL_INPUTS, {"oil_price_usd_bbl": 65})
    esrc = {r["input"]: r["source"] for r in esaid}
    check(esrc["oil_price_usd_bbl"] == "stated" and esrc["gas_price_usd_mcf"] == "example"
          and esrc["oil_tax"] == "statute" and esrc["decimal"] == "not stated" and ev["decimal"] is None,
          "each input says where it comes from: stated, an example to replace, statute; a royalty's decimal is never "
          "assumed")
    ev = dict(ev, oil_price_usd_bbl=70.0, gor_scf_bbl=1000.0)
    erows, _end = EC.months([("m1", 1000.0)], ev, "working")
    _want = (69500 * 0.75 - (68000 * 0.046 + 1500 * 0.075) * 0.75 - 69500 * 0.75 * 0.025
             - (6000 + 4 * (1000 + 1000 / 6) + 0.4 * 1000))
    check(close(erows[0]["gross_revenue"], 69500, 1e-6) and close(erows[0]["net_revenue"], 52125, 1e-6)
          and close(erows[0]["net_cash_flow"], _want, 1e-6),
          f"a month by hand: gross, net revenue interest, taxes, ad valorem, costs ({erows[0]['net_cash_flow']:,.2f})")
    erows, _end = EC.months([("m1", 1000.0)], dict(ev, decimal=0.01), "royalty")
    check(close(erows[0]["net_revenue"], 695, 1e-6) and erows[0]["operating_costs"] == 0
          and close(erows[0]["net_cash_flow"], 695 - (68000 * 0.046 + 1500 * 0.075) * 0.01 - 695 * 0.025, 1e-6),
          "a royalty takes its decimal of the gross and bears no cost")
    erows, _end = EC.months([("a", 1000.0), ("b", 10.0), ("c", 1000.0)], ev, "working")
    check(len(erows) == 1 and _end == "economic limit",
          "the months end at the first that does not cover the operator's costs")
    _fl = [(0.0, -100.0), (12.0, 110.0)]
    check(close(EC.irr(_fl), 0.10, 1e-6) and close(EC.npv(_fl, 0.10), 0.0, 1e-6),
          "the rate of return: 110 a year after 100 is ten per cent")
    # a synthetic decline, for the test only: a known hyperbolic with gas at 1,500 scf a barrel
    esyn = _synthetic(36, lambda t: float(PR.rate("hyperbolic", [t], 600.0, 1.5, 0.9)[0]))
    ew = EC.well(esyn)
    _mh = PR.fit(esyn, models=["modified_hyperbolic"])["models"]["modified_hyperbolic"]
    check(ew["volumes"]["oil_bbl"] == _mh["forecast"]["modelled_remaining_bbl"],
          "the economics price exactly the months the fit's forecast counts")
    _sc3 = ew["scenarios"]
    check(_sc3["low"]["pv"] < _sc3["base"]["pv"] < _sc3["high"]["pv"] and _sc3["base"]["irr"] is None
          and "not a valuation" in ew["is_not"] and "oil_price_usd_bbl" in ew["examples_in_use"],
          "low, base and high; no outlay, no rate of return; never a valuation; the examples in use are listed")
    _g = {r["input"]: r for r in ew["inputs"]}["gor_scf_bbl"]
    check(_g["source"] == "records" and _g["value"] == 1500,
          "the gas-oil ratio is the bore's own last twelve months', said so")
    ew2 = EC.well(esyn, inputs={"capex_usd": 1_000_000})
    _bb = ew2["scenarios"]["base"]
    _be = _bb["break_even"]["for_outlay_usd_bbl"]
    ew3 = EC.well(esyn, inputs={"capex_usd": 1_000_000, "oil_price_usd_bbl": _be})
    check(_bb["irr"] is not None and _bb["payout_months"] and abs(ew3["scenarios"]["base"]["pv"]) < 2000,
          f"with an outlay: a rate of return, a payout, and an oil price (${_be}) at which the present value is nought")
    check([r["input"] for r in ew2["sensitivity"]["rows"]][:1] in (["oil_price_usd_bbl"], ["volume_multiplier"]),
          "the sensitivity ranks what moves the present value most")
    try:
        EC.well(_synthetic(30, lambda t: 300.0 * (1.0 if int(round(t * 12)) % 2 else 0.2)))
        _ok = False
    except ValueError as e:
        _ok = "weak" in str(e)
    check(_ok, "a weak fit is not priced: economics on it would mislead")
    try:
        EC.well(esyn, interest="royalty")
        _ok = False
    except ValueError as e:
        _ok = "never assumed" in str(e)
    check(_ok, "a royalty without its stated decimal is refused")
    _tcs = {"per_1000_ft": True, "bores": 10,
            "curve": [{"month": i + 1, "n": 10, "p50": 1500 if i == 0 else round(3000 * math.exp(-0.06 * i))}
                      for i in range(36)]}
    _tv = EC.typecurve_volumes(_tcs, 10000)
    check(_tv["peak_month"] == 2 and _tv["volumes"][0] == ("month 1", 15000.0) and _tv["fit"]["quality"] == "good",
          "a type curve's months before its peak as given, then its curve fitted from the peak")
    try:
        EC.typecurve_volumes(dict(_tcs, curve=[dict(c, n=3) for c in _tcs["curve"]]), 10000)
        _ok = False
    except ValueError:
        _ok = True
    check(_ok, "a type curve with too few bores a month is not fitted")
    _lift = EC.lift_evidence([
        {"levels": [{"ft_below_surface": 80, "date": "2001"}, {"ft_below_surface": 100, "date": "2010"}],
         "tests": [{"drawdown_ft": 20}]},
        {"levels": [{"ft_below_surface": 120, "date": "2005"}]},
    ])
    check(_lift is not None and _lift["level_ft"] == 110 and _lift["drawdown_ft"] == 20 and _lift["lift_ft"] == 130,
          "the lift: the reports' latest levels' median plus their drawdowns' median")
    _wc = EC.water({"low": 800000, "median": 1000000, "high": 1200000, "basis": "stated"},
                   inputs={"supply_bpd": 1000, "share_supplied": 0.5, "lift_ft": 100})["cases"]["base"]
    _kwh = 0.158987294928 * 1000 * 9.80665 * 30.48 / 0.6 / 3.6e6
    check(_wc["served_bbl"] == 365000 and _wc["limited_by"] == "the source's stated rate"
          and close(_wc["energy_kwh_per_bbl"], round(_kwh, 4), 1e-9) and _wc["gross_revenue"] == 182500
          and close(_wc["break_even_price_usd_bbl"], round(_kwh * 0.1 + 0.1, 4), 1e-9),
          "the water: the stated rate limits the share served; energy from the lift; the break-even price")
    try:
        EC.water({"low": 1, "median": 1, "high": 1})
        _ok = False
    except ValueError as e:
        _ok = "lift_ft" in str(e)
    check(_ok, "no lift stated and no report's level: refused, never a lift of nought")
    _w2 = EC.water({"low": 1e5, "median": 2e5, "high": 3e5}, inputs={"lift_ft": 50})["cases"]["base"]
    check(not _w2["capacity_checked"] and "checked against no supply" in _w2["capacity_said_as"],
          "an unstated source rate is said to be unstated, never assumed")


_economics()

# --------------------------------------------------------------------------------------------------- articles --
print("articles")
from subsurface import articles as AR  # noqa: E402


def _articles() -> None:
    """Pads, bearings, the words of one well, and the queue on the real records: drafts, duplicates, the check
    before approval, corrections as revisions, roles, and no name."""
    import sqlite3

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API

    wl = [{"api": a, "surface": {"x": x, "y": y}} for a, x, y in
          (("42-001-00001", 0, 0), ("42-001-00002", 200, 0), ("42-001-00003", 400, 0), ("42-001-00004", 5000, 0))]
    g = AR.pads(wl)
    check([len(x) for x in g] == [3, 1], "a pad: surface locations chained within 330 ft; a well apart is its own")
    check(AR.bearing(0, 1000) == "north" and AR.bearing(1000, 0) == "east" and AR.bearing(-900, -1000) == "south-west",
          "the compass point from the property")
    one = {"count": 1, "first": "2026-01-02", "last": "2026-01-02", "spudded": 0, "lat_min": 10000, "lat_max": 10000,
           "under": 0, "dist_mi": 1.5, "bearing": "north", "water_low": None, "water_median": None,
           "water_high": None, "comparables": 0}
    words = AR.render("permits", {k: {"value": v} for k, v in one.items()}, "the tract")
    check(words["headline"] == "A horizontal permit filed 1.5 miles north of the property"
          and "1 horizontal drilling permit issued on 2026-01-02" in words["paragraphs"][0]
          and "the lateral runs 10,000 ft" in words["paragraphs"][1] and len(words["paragraphs"]) == 2,
          "one permit said as one; no water sentence without comparables")
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def q1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def x(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    users = {"analyst": {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "admin": {"id": 2, "role": "admin", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "other": {"id": 3, "role": "admin", "workspace_id": 2, "workspace": {"plan": "pro"}}}

    def roles(u, *rs):
        from fastapi import HTTPException

        if u["role"] not in rs:
            raise HTTPException(403, "role")

    app = FastAPI()
    API.bind(current=lambda req: users[req.headers.get("x-test-user", "analyst")], require=roles, q=q, q1=q1, x=x,
             con=con)
    app.include_router(API.router)
    c = TestClient(app)
    H = {"x-test-user": "analyst"}
    A = {"x-test-user": "admin"}
    pid = "tx:48317:a346:bB:s70"
    g1 = c.post("/api/v1/subsurface/articles/generate", json={"pid": pid}, headers=H).json()
    check(len(g1["created"]) >= 2 and not g1["revised"], f"drafts from the records ({len(g1['created'])} stories)")
    g2 = c.post("/api/v1/subsurface/articles/generate", json={"pid": pid}, headers=H).json()
    check(not g2["created"] and not g2["revised"] and sorted(g2["unchanged"]) == sorted(g1["created"]),
          "generating again makes no duplicate")
    lst = c.get("/api/v1/subsurface/articles", headers=H).json()["articles"]
    check(len(lst) == len(g1["created"]) and all(a["status"] == "draft" for a in lst), "the queue holds the drafts")
    first = lst[-1]["id"]
    one = c.get(f"/api/v1/subsurface/articles/{first}", headers=H).json()
    check(one["check"]["ok"] and one["check"]["facts_checked"] >= 7, "every fact of a draft holds against the records")
    rrc = json.load(open(os.path.join(SC.RECORDS, "martin", "dossiers", "sec70-blk-b", "rrc.json"), encoding="utf-8"))
    nm = {str(w.get(k)).strip().upper() for w in rrc["wells"] for k in ("operator", "lease") if w.get(k)}
    blob = json.dumps(q("select headline, body_json from subsurface_articles")).upper()
    check(nm and not any(n in blob for n in nm if len(n) > 3), "no operator or lease name in any article")
    r = c.post(f"/api/v1/subsurface/articles/{first}/decision", json={"decision": "approve"}, headers=H)
    check(r.status_code == 403, "an analyst does not approve")
    r = c.post(f"/api/v1/subsurface/articles/{first}/decision", json={"decision": "approve", "note": "read"},
               headers=A)
    check(r.status_code == 200 and r.json()["status"] == "approved",
          "an administrator approves a draft whose facts hold")
    r = c.post(f"/api/v1/subsurface/articles/{first}/decision", json={"decision": "reject"}, headers=A)
    check(r.status_code == 409, "a decided article is not decided again")
    second = lst[0]["id"]
    row = q1("select * from subsurface_articles where id=?", (second,))
    assert row is not None
    body = json.loads(row["body_json"])
    k = next(iter(body["facts"]))
    body["facts"][k]["value"] = -1
    x("update subsurface_articles set body_json=?, facts_hash='altered' where id=?", (json.dumps(body), second))
    r = c.post(f"/api/v1/subsurface/articles/{second}/decision", json={"decision": "approve"}, headers=A)
    check(r.status_code == 422 and "no longer holds" in r.json()["detail"],
          "a draft whose fact no longer holds is not approved, and says which")
    g3 = c.post("/api/v1/subsurface/articles/generate", json={"pid": pid}, headers=H).json()
    rev = q1("select * from subsurface_articles where id=?", (g3["revised"][0],)) if g3["revised"] else None
    old = q1("select status from subsurface_articles where id=?", (second,)) or {}
    check(rev is not None and rev["revision"] == 2 and json.loads(rev["corrections_json"])[0]["fact"] == k
          and old.get("status") == "superseded",
          "the changed story becomes revision 2 with its correction; the old one is superseded")
    other = c.get("/api/v1/subsurface/articles", headers={"x-test-user": "other"}).json()["articles"]
    check(other == [], "another workspace sees none of them")
    con.executescript(AR.ROLLBACK)
    check(not q("select name from sqlite_master where name='subsurface_articles'"), "the rollback drops the table")
    API._cache.clear()


try:
    _articles()
except Exception as exc:  # noqa: BLE001
    check(False, f"the articles ({type(exc).__name__}: {exc})")


# ----------------------------------------------------------------------------------------------- water alerts --
print("water alerts")
from subsurface import alerts as AL  # noqa: E402


def _alerts() -> None:
    """What a person states, checked; the permits near a supply on the real records; the alert's sentences, its
    priority, acknowledgement and the routes."""
    import sqlite3

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API

    base = {"label": "a test supply", "lat": 32.42992, "lon": -101.890252, "max_miles": 6}
    for bad, why in (({"label": ""}, "label"), ({"lat": 40.0}, "lat"), ({"operators": ["ABC"]}, "operators"),
                     ({"counties": ["999"]}, "county"), ({"max_miles": 90}, "max_miles")):
        try:
            AL.check_inputs({**base, **bad})
            ok = False
        except ValueError as e:
            ok = why in str(e)
        check(ok, f"a supply stated wrongly is refused, and says why ({why})")
    a = AL.check_inputs({**base, "supply_bpd": 20000})
    ev = AL.evaluate(a)
    d = ev["demand_bbl"]
    check(ev["count"] > 0 and d and d["low"] <= d["median"] <= d["high"] and ev["due"]
          and "remain unverified" in ev["message"] and 0 <= ev["priority"]["score"] <= 100,
          f"permits near a supply on the real records ({ev['count']}), a demand range, the alert due")
    check(all(p["new"] for p in ev["permits"]) and all(p["distance_mi"] <= 6 for p in ev["permits"])
          and all(p["issued"] >= ev["since"] for p in ev["permits"]),
          "each permit within the distance, issued since the date, new until acknowledged")
    seen = AL.evaluate({**a, "acknowledged": [p["api"] for p in ev["permits"]]})
    check(seen["new"] == 0 and not seen["due"], "acknowledged permits are no longer new, and the alert is not due")
    high = AL.evaluate({**a, "min_demand_bbl": 1e12})
    check(not high["due"], "a least demand above the estimate keeps the alert from being due")
    ops = AL.evaluate({**a, "operators": ["217012"]})
    check(any("operator filter cannot be applied" in n for n in ops["notes"]) and ops["count"] == ev["count"],
          "an operator filter the permits cannot carry is said not to apply, not applied")
    nos = AL.evaluate({**a, "supply_bpd": None})
    check(nos["priority"]["factors"]["demand_vs_supply"] is None and any("No supply rate" in n for n in nos["notes"]),
          "without a stated supply, demand against supply is not scored")
    check(set(ev["priority"]["not_scored"]) == {"existing_infrastructure", "regulatory"},
          "what the records cannot score is listed, never given a value")
    check(any("supply location lies in Permian Basin UWCD" in n and "not scored" in n for n in ev["notes"]),
          "the supply's groundwater district on TCEQ's layer said beside the alert, never scored")
    check(any("pipeline layer (read" in n and "Listed, not scored" in n and "natural gas" in n for n in ev["notes"])
          and "not scored until a source is agreed" in ev["priority"]["not_scored"]["existing_infrastructure"],
          "the nearest pipeline in service of each commodity said beside the alert from the area's read, never scored")
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def q1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def x(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    users = {"analyst": {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "other": {"id": 3, "role": "admin", "workspace_id": 2, "workspace": {"plan": "pro"}}}

    def roles(u, *rs):
        from fastapi import HTTPException

        if u["role"] not in rs:
            raise HTTPException(403, "role")

    app = FastAPI()
    API.bind(current=lambda req: users[req.headers.get("x-test-user", "analyst")], require=roles, q=q, q1=q1, x=x,
             con=con)
    app.include_router(API.router)
    c = TestClient(app)
    r = c.post("/api/v1/subsurface/alerts", json={**base, "supply_bpd": 20000})
    j = r.json()
    check(r.status_code == 200 and j["status"] == "watching" and j["evaluation"]["count"] == ev["count"],
          "a supply saved, and what the records hold near it read at once")
    aid = j["id"]
    check(c.post("/api/v1/subsurface/alerts", json={**base, "lat": 50}).status_code == 422,
          "the route refuses a place outside Texas")
    c.post(f"/api/v1/subsurface/alerts/{aid}/note", json={"text": "ask about timing"})
    c.post(f"/api/v1/subsurface/alerts/{aid}/status", json={"status": "researching"})
    k = c.post(f"/api/v1/subsurface/alerts/{aid}/acknowledge").json()
    lst = c.get("/api/v1/subsurface/alerts").json()["alerts"]
    check(k["acknowledged_now"] == ev["count"] and lst[0]["status"] == "researching" and lst[0]["notes"][0]["text"]
          == "ask about timing" and lst[0]["evaluation"]["new"] == 0,
          "a note, a follow-up status and the permits marked seen are kept with the alert")
    check(c.post(f"/api/v1/subsurface/alerts/{aid}/status", json={"status": "sold"}).status_code == 422,
          "an unknown follow-up status is refused")
    check(c.get(f"/api/v1/subsurface/alerts/{aid}", headers={"x-test-user": "other"}).status_code == 404,
          "another workspace cannot see the alert")
    con.executescript(AL.ROLLBACK)
    check(not q("select name from sqlite_master where name='subsurface_water_alerts'"), "the rollback drops the table")


try:
    _alerts()
except Exception as exc:  # noqa: BLE001
    check(False, f"the water alerts ({type(exc).__name__}: {exc})")


# ---------------------------------------------------------------------------------------------- county scale --
print("county scale")
from subsurface import county as CO  # noqa: E402


def _county() -> None:
    """Every bore of Martin County as overview sticks: counted by kind, with depths a filing error cannot reach."""
    o = CO.overview("317", 32.429671, -101.890383)
    cols = o["columns"]
    n = len(cols["api8"])
    check(n == o["bores"] > 10000 and all(len(v) == n for v in cols.values())
          and sum(o["kinds"].values()) == n, f"the county's {n:,} bores as columns of equal length, counted by kind")
    deep = [z0 - zd for z0, zd in zip(cols["z0"], cols["zd"])]
    check(all(0 <= d <= CO.MAX_DEPTH_FT for d in deep), "no stick deeper than a well can be, none above its ground")
    loc = CO.KINDS.index("location")
    check(all(d == 0 for d, k in zip(deep, cols["kind"]) if k == loc)
          and all(d > 0 for d, k in zip(deep, cols["kind"]) if k != loc), "a location only has no depth; the others do")
    hz = sorted(d for d, k in zip(deep, cols["kind"]) if k == CO.KINDS.index("horizontal"))
    check(hz and hz[-1] < 15000, f"no drilled horizontal is drawn at a measured depth (deepest {hz[-1]:,} ft)")
    sa = o["depths_set_aside"]
    check(sa["measured_depth"] > 0 and "measured depth" in sa["why"], "depths set aside are counted, with why")
    check("not their paths" in o["said_as"], "the sticks are said to be an overview, not paths")


_county()


# ---------------------------------------------------------------------------------------------- basin scale --
print("basin scale")


def _basin() -> None:
    """The counties round a property by their outlines, nearest first; distances out of range refused."""
    from subsurface import basin as BA

    rows = BA.near(32.42992, -101.890252, 25.0)
    codes = [r["code"] for r in rows]
    check(codes[0] == "317" and rows[0]["distance_mi"] == 0 and {"115", "227", "329"} <= set(codes)
          and all(a["distance_mi"] <= b["distance_mi"] for a, b in zip(rows, rows[1:]))
          and all(r["distance_mi"] <= 25 for r in rows) and all(r["bores"] for r in rows),
          f"the counties within 25 miles by their outlines, nearest first ({len(rows)}, the property's own first)")
    for bad in (0, -1, 61):
        try:
            BA.near(32.42992, -101.890252, bad)
            ok = False
        except ValueError:
            ok = True
        check(ok, f"a basin distance out of range is refused ({bad})")


_basin()


# ------------------------------------------------------------------------------------- development corridors --
print("development corridors")


def _corridors() -> None:
    """Corridors in a square worked out by hand; the real section's units; what is refused; what it never says."""
    from shapely.geometry import LineString, Polygon

    from subsurface import api as API, inventory as INV, scene as SCN

    sq = Polygon([(0, 0), (10000, 0), (10000, 10000), (0, 10000)])
    kept, aside, _ = INV.corridors(sq, 0.0, 1000.0, 10000.0, 5000.0, 0.0, [], 1000.0)
    check(len(kept) == 10 and all(c["length_ft"] == 10000 for c in kept) and not aside,
          "a 10,000 ft square, north-south at 1,000 ft: ten corridors of 10,000 ft, none set aside")
    ob = [LineString([(5000, 0), (5000, 10000)])]
    kept, aside, _ = INV.corridors(sq, 0.0, 1000.0, 10000.0, 5000.0, 0.0, ob, 1000.0)
    check(len(kept) == 8 and len(aside) == 2 and all("within 1,000 ft" in s["why"] for s in aside),
          "an existing lateral down the middle sets aside the two corridors within the clearance")
    kept, aside, inner = INV.corridors(sq, 0.0, 1000.0, 9000.0, 5000.0, 500.0, [], 1000.0)
    check(all(c["length_ft"] == 9000 for c in kept) and abs(inner.area - 9000.0 ** 2) < 1 and len(kept) == 9,
          "a 500 ft buffer: the area 9,000 ft square, nine corridors of 9,000 ft")
    kept, aside, _ = INV.corridors(sq, 0.0, 1000.0, 12000.0, 11000.0, 0.0, [], 1000.0)
    check(not kept and all(s["why"] == "shorter than the least length" for s in aside),
          "room shorter than the least length is set aside, said why")
    k90, _, _ = INV.corridors(sq, 90.0, 1000.0, 10000.0, 5000.0, 0.0, [], 1000.0)
    check(len(k90) == 10 and all(abs(c["ends"][0][1] - c["ends"][1][1]) < 1 for c in k90),
          "east-west corridors run east-west")
    sc = API.scene_for("tx:48317:a346:bB:s70", SCN.DEFAULT_RADIUS_MI)
    r = INV.evaluate(sc, INV.check_inputs({"unit": "Wolfcamp"}, sc))
    e = r["existing"]
    check(e["unit_laterals_in_scene"] >= 20 and e["spacing_median_ft"] and "same bench" in r["inputs"]["sources"]
          ["spacing_ft"] and r["inputs"]["sources"]["azimuth_deg"] == "the unit's existing laterals' median"
          and len(r["uncertainties"]) == 10 and "not evidence of reserves" in r["is_not"],
          f"the section's Wolfcamp: {e['unit_laterals_in_scene']} laterals, same-bench spacing "
          f"{e['spacing_median_ft']} ft read from them, {len(r['corridors'])} corridors kept, ten uncertainties")
    s = INV.evaluate(sc, INV.check_inputs({"unit": "Strawn", "spacing_ft": 880}, sc))
    check(s["existing"]["unit_laterals_in_scene"] == 0 and "none lands in the unit" in s["inputs"]["sources"]
          ["azimuth_deg"] and s["corridors"] and all(c["unit_top_depth_ft"][1] for c in s["corridors"]),
          "a unit with no laterals: the scene's horizontals' orientation, said so; corridors at its interpolated top")
    for bad, why in (({"unit": "Granite Wash"}, "unit"), ({"unit": "Dean", "spacing_ft": 50}, "spacing_ft"),
                     ({"unit": "Dean", "lateral_ft": 3000, "min_lateral_ft": 4000}, "min_lateral_ft"),
                     ({"unit": "Dean", "buffer_ft": True}, "buffer_ft")):
        try:
            INV.check_inputs(bad, sc)
            ok = False
        except ValueError as ex:
            ok = why in str(ex)
        check(ok, f"a scenario stated wrongly is refused, and says why ({why})")
    try:
        INV.evaluate(sc, INV.check_inputs({"unit": "Strawn"}, sc))
        ok = False
    except ValueError as ex:
        ok = "no spacing stated" in str(ex)
    check(ok, "no spacing stated and none to read: refused, never assumed")
    words = json.dumps(r).lower() + INV.markdown(r, "t").lower()
    check(not any(w in words for w in ("kickoff", "build rate", "casing", "mud", "target tvd")),
          "no drilling step anywhere in the scenario or its report")
    md = INV.markdown(s, "Section 70")
    check("not evidence of reserves" in md and "## What the records cannot settle" in md and "- Corridor " in md
          and "Statewide Rule 37" in md, "the research report says what a corridor is not and what is unsettled")


_corridors()


# ------------------------------------------------------------------------------------- the screener, saved --
print("the screener, section 21")


def _screener() -> None:
    """The filters a form can state on the real section, a drawn area, CSV, and saved screens through the routes."""
    import sqlite3

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, operators as OP, scene as SCN, screen as SCR

    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    wells, rings = sc["wells"], API._rings(sc)
    assert rings, "the section's scene holds its survey polygon"

    def n(f):
        return SCR.run(wells, f, rings=rings)["count"]

    mine = sum(1 for w in wells if OP.of_bore(w["api"])[0] == "217012")
    check(n({"operator": "217012"}) == mine > 0 and n({"county": "317"}) == len(wells) and n({"county": "003"}) == 0,
          f"by operator number ({mine} bores of 217012 now or last) and by county code")
    late = sum(1 for w in wells if (w["dates"].get("permit_issued") or "") >= "2025-01-01")
    check(n({"permitted_since": "2025-01-01"}) == late and n({"api": "4231743576"}) == 1
          and n({"play": "midland"}) == len(wells), "by permit date, API number and play")
    one = next(L for w in wells for L in SCR._leases(w) if (L.get("bores_on_it") or 0) > 1)
    on = {w["api"] for w in wells if any(L.get("lease") == one["lease"] for L in SCR._leases(w))}
    _k, dist, num = one["lease"].split("-")
    got = [set(SCR.run(wells, {"lease": x}, rings=rings)["apis"]) for x in (one["lease"], f"{dist}-{num}", num)]
    check(len(on) > 1 and got[0] == on and got[1] >= on and got[2] >= on,
          f"by lease id, written whole, as district and number, and as the number ({len(on)} bores on one lease)")
    fno = str(one["field_no"])
    in_f = {w["api"] for w in wells if any(str(L.get("field_no")) == fno for L in SCR._leases(w))}
    in_5 = {w["api"] for w in wells if any(str(L.get("field_no") or "").startswith(fno[:5]) for L in SCR._leases(w))}
    check(set(SCR.run(wells, {"field": fno}, rings=rings)["apis"]) == in_f
          and set(SCR.run(wells, {"field": fno[:5]}, rings=rings)["apis"]) == in_5 >= in_f,
          f"by field number ({len(in_f)} bores) and by its first five digits for every reservoir ({len(in_5)})")
    out = SCR.run(wells, {"min_tvd_ft": 9000, "max_tvd_ft": 9500}, rings=rings)
    check(all(9000 <= r["depth_ft"] <= 9500 for r in out["wells"]) and "not counted as nought" in out["notes"][-1],
          "by depth: a horizontal's landing or a well's total depth; one without is left out, said so")
    out = SCR.run(wells, {"min_cum_oil_bbl": 300000, "min_water_gal": 1}, rings=rings)
    check(all(r["cum_oil_bbl"] >= 300000 and r["water_gal"] >= 1 for r in out["wells"]),
          "by oil to date on its basis and by disclosed water")
    told = sum(1 for w in wells if SCR.SORTS["water"](w) is not None)
    out = SCR.run(wells, {"min_water_gal": 0}, rings=rings)
    check(out["count"] == told < len(wells) and "not counted as nought" in out["notes"][-1],
          f"water at least nought keeps the {told} wells with a disclosure, not the {len(wells) - told} without")
    on = sum(1 for w in wells if w["relation"].get("surface_on_property"))
    check(n({"max_from_property_ft": 0}) == on and n({"near": {"x": 0, "y": 0, "ft": 5280}}) <= len(wells),
          f"by distance from the property's polygon ({on} surfaces on it) and from a point")
    under = {w["api"] for w in wells if (w["relation"].get("path_under_property_plan_ft") or 0) > 0
             or w["relation"].get("surface_on_property")}
    got = set(SCR.run(wells, {"polygon": [[p[0], p[1]] for p in rings[0]]}, rings=rings)["apis"])
    check(got == under, f"a drawn area the property's own outline holds the {len(under)} wells under it or on it")
    tr = API._tracts(sc)
    assert tr, "the tracts round the section"
    check(len(tr) == 56 and all(set(t) == {"section", "block", "abstract", "ring"} for t in tr),
          "the tracts round the property: the 56 of the Commission's survey drawing, by number only")
    s70 = set(SCR.run(wells, {"section": "70", "block": "b"}, rings=rings, tracts=tr)["apis"])
    a346 = set(SCR.run(wells, {"abstract": "A-346"}, rings=rings, tracts=tr)["apis"])
    check(s70 == under == a346, f"Section 70, Block B, and Abstract 346 hold the {len(under)} wells under it or on it")
    from shapely.geometry import LineString as _LS, Point as _Pt, Polygon as _Pg

    t73 = next(t for t in tr if t["section"] == "73" and t["block"] == "B")
    p73 = _Pg(t73["ring"])
    ind = {w["api"] for w in wells if (w.get("surface") and p73.intersects(_Pt(w["surface"]["x"], w["surface"]["y"])))
           or (len(w.get("path") or []) > 1 and p73.intersects(_LS([(p[0], p[1]) for p in w["path"]])))}
    o73 = SCR.run(wells, {"section": "73", "block": "B"}, rings=rings, tracts=tr)
    check(set(o73["apis"]) == ind and len(ind) > 0 and "survey names are not kept" in o73["notes"][-1],
          f"a neighbouring tract, Section 73, Block B, holds {len(ind)} wells, worked out again from its outline")
    for bad, why in (({"section": "999"}, "no tract held"), ({"abstract": "A-"}, "abstract is a number")):
        try:
            SCR.run(wells, bad, rings=rings, tracts=tr)
            msg = ""
        except ValueError as e:
            msg = str(e)
        check(why in msg, f"a tract not held, or stated wrongly, is refused ({why})")
    try:
        SCR.run(wells, {"section": "70"}, rings=rings, tracts=None)
        msg = ""
    except ValueError as e:
        msg = str(e)
    check("no tract outlines are held" in msg, "where no outlines are held, a tract cannot be screened, and says so")
    rows = SCR.run(wells, {}, rings=rings, tracts=tr, limit=500)["wells"]
    on70 = {r["api"] for r in rows if (r["surface_tract"] or {}).get("section") == "70"}
    check(on70 == {w["api"] for w in wells if w["relation"].get("surface_on_property")} and "surface_section" in
          SCR.to_csv({"wells": rows}).splitlines()[0], f"each row's surface tract: the {len(on70)} surfaces on the "
          "property read as Section 70")
    for bad in ({"operator": "abc"}, {"county": "x1"}, {"polygon": [[0, 0], [1, 1]]}, {"min_tvd_ft": "deep"},
                {"lease": "lease one"}, {"field": "12"}):
        try:
            SCR.run(wells, bad, rings=rings)
            ok = False
        except ValueError:
            ok = True
        check(ok, f"a filter stated wrongly is refused ({sorted(bad)[0]})")
    csv_text = SCR.to_csv(SCR.run(wells, {"operator": "217012"}, rings=rings))
    head = csv_text.splitlines()[0].split(",")
    check(head == list(SCR.CSV_COLUMNS) and len(csv_text.splitlines()) == mine + 1 and "name" not in head,
          "the screened wells as CSV: numbers and codes, no name")
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def q1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def x(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    users = {"analyst": {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "viewer": {"id": 2, "role": "viewer", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "other": {"id": 3, "role": "admin", "workspace_id": 2, "workspace": {"plan": "pro"}}}

    def roles(u, *rs):
        from fastapi import HTTPException

        if u["role"] not in rs:
            raise HTTPException(403, "role")

    app = FastAPI()
    API.bind(current=lambda req: users[req.headers.get("x-test-user", "analyst")], require=roles, q=q, q1=q1, x=x,
             con=con)
    app.include_router(API.router)
    cl = TestClient(app)
    b = "/api/v1/subsurface"
    r = cl.post(f"{b}/screen", json={"pid": pid, "filters": {"operator": "217012"}, "fmt": "csv"})
    check(r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "attachment" in
          r.headers.get("content-disposition", ""), "the screen route gives the CSV as a file")
    lonlat = [list(geodesy.Frame(sc["frame"]["lat0"], sc["frame"]["lon0"]).to_geo(p[0], p[1])) for p in rings[0]]
    r = cl.post(f"{b}/screen", json={"pid": pid, "filters": {}, "polygon_lonlat": lonlat})
    check(r.status_code == 200 and set(r.json()["apis"]) == under, "a drawn area in longitude and latitude")
    check(cl.post(f"{b}/screen", json={"pid": pid, "filters": {"county": "zz"}}).status_code == 422,
          "the route refuses a filter stated wrongly")
    s = cl.post(f"{b}/screens", json={"name": "Wolfcamp horizontals", "pid": pid,
                                      "filters": {"unit": "Wolfcamp", "horizontal": True}}).json()
    check(s["count"] > 0 and s["entered"] == [] and s["left"] == [], "a screen saved with the wells it matches")
    keep = SCR.row_to_screen(q1("select * from subsurface_screens where id=?", (s["id"],)))["apis"]
    x("update subsurface_screens set apis_json=? where id=?", (json.dumps(keep[1:]), s["id"]))
    lst = cl.get(f"{b}/screens").json()["screens"]
    check(lst[0]["entered"] == keep[:1] and lst[0]["left"] == [], "a well that entered since is listed as entered")
    seen = cl.post(f"{b}/screens/{s['id']}/seen").json()
    check(seen["entered"] == [] and seen["left"] == [] and seen["seen_at"],
          "marked seen: nothing entered or left until the records change")
    check(cl.post(f"{b}/screens", json={"name": "", "pid": pid, "filters": {}}).status_code == 422
          and cl.post(f"{b}/screens", json={"name": "x", "pid": pid, "filters": {}},
                      headers={"x-test-user": "viewer"}).status_code == 403
          and not cl.get(f"{b}/screens", headers={"x-test-user": "other"}).json()["screens"],
          "a screen needs a name and the role; another workspace sees none")
    cl.post(f"{b}/screens/{s['id']}/remove")
    uj = cl.get(f"{b}/uic?pid={pid}").json()
    check(len(uj["wells"]) == 4 and "not what was injected" in uj["is_not"], "the UIC route, with what it is not")
    tj = cl.get(f"{b}/tracts?pid={pid}").json()
    check(tj["count"] == 56 and all(set(t) == {"section", "block", "abstract", "ring"} for t in tj["tracts"])
          and "not kept" in tj["is_not"], "the tracts route: by number only, said not to be a survey on the ground")
    check(not cl.get(f"{b}/screens").json()["screens"], "a saved screen removed")
    con.executescript(SCR.ROLLBACK)
    check(not q("select name from sqlite_master where name='subsurface_screens'"), "the rollback drops the table")


try:
    _screener()
except Exception as exc:  # noqa: BLE001
    check(False, f"the screener ({type(exc).__name__}: {exc})")


# ------------------------------------------------------------------------------ injection and disposal wells --
print("injection and disposal wells (UIC)")


def _uic() -> None:
    """A store worked out by hand (a test fixture, not records), then the real store round Section 70."""
    import gzip
    import tempfile

    from subsurface import api as API, scene as SCN, screen as SCR, uic as UIC

    meta = {"type_codes": {"1": "disposal into a nonproductive zone (W-14)", "3": "secondary or tertiary recovery"},
            "h10_window": {"first": "2024-09", "last": "2025-08"}, "not_read": ["operator_number", "lease_name"]}

    def row(uic, a8, t, lat, lon, top, bot, bbl=None, months=0):
        return [uic, a8, t, 1, "2019-01-01", None, None, None, 5000, 1500, top, bot, lat, lon, 0, months, bbl, None,
                "2025-08" if months else None]

    rows = [row("000001", "31700001", "1", 32.001, -102.001, 4500, 5200, 120000, 12),
            row("000002", "31700000", "3", 31.999, -101.999, 8000, 7900),
            row("000003", "31700003", "1", 32.5, -102.0, 4000, 4100),
            row("000004", "31700004", "1", None, None, 4000, 4100)]
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "uic.json.gz")
        with gzip.open(p, "wt", encoding="utf-8") as fh:
            json.dump({"meta": meta, "wells": rows}, fh)
        out = UIC.near(32.0, -102.0, 5280.0, path=p)
    ws = out["wells"]
    check([w["uic"] for w in ws] == ["000001", "000002"] and ws[0]["api"] == "42-317-00001"
          and ws[0]["interval"] == {"top_ft": 4500, "bottom_ft": 5200} and ws[1]["interval"] is None
          and "upside down" in (ws[1]["interval_set_aside"] or "") and out["counts"]["interval_set_aside"] == 1,
          "a fixture store: the wells in the square, nearest first; an interval stated upside down set aside, said so")
    check(ws[0]["reported"] == {"months": 12, "bbl": 120000, "max_psi": None, "latest": "2025-08"}
          and ws[1]["reported"]["bbl"] is None and ws[0]["type_label"].startswith("disposal") and ws[1]["api"] is None,
          "what the H-10 reports carried, as carried: a missing volume stays missing, never nought; an API of five "
          "noughts is the store's blank, kept blank")
    sc = API.scene_for("tx:48317:a346:bB:s70", SCN.DEFAULT_RADIUS_MI)
    inj = API._injection(sc)
    ws = inj["wells"]
    keys = {k for w in ws for k in w}
    check(len(ws) == 4 and all(w["interval"] for w in ws) and not any("name" in k for k in keys)
          and inj["counts"]["disposal"] == 3 and inj["counts"]["recovery"] == 1,
          "round Section 70: 4 UIC wells (3 disposal, 1 recovery), each with its permitted interval; no name held")
    sa = [w for w in ws if (w["interval"].get("unit_at_top") or {}).get("unit") == "San Andres"]
    deep = [w for w in ws if w["interval"]["top_ft"] >= 11000]
    check(len(sa) == 2 and all(w["type"] == "1" for w in sa)
          and "inference" in (sa[0]["interval"]["unit_at_top"].get("basis") or ""),
          "two disposal intervals read in the San Andres, an inference from the interpolated tops")
    check(len(deep) == 1 and deep[0]["interval"]["unit_at_top"]["unit"] is None
          and deep[0]["interval"]["unit_at_top"].get("why"), "a disposal interval below the deepest mapped top is "
          "given no unit, and says why")
    disp = [(w["x"], w["y"]) for w in ws if w["type"] in ("1", "2")]
    near1 = {w["api"] for w in sc["wells"] if (w.get("surface") or {}).get("x") is not None
             and min(math.hypot(w["surface"]["x"] - x, w["surface"]["y"] - y) for x, y in disp) <= 5280}
    o = SCR.run(sc["wells"], {"max_from_disposal_ft": 5280}, rings=API._rings(sc), injection=inj)
    check(set(o["apis"]) == near1 and "surface to surface" in o["notes"][-1],
          f"by distance from a disposal well: {len(near1)} wells within a mile, worked out again")
    try:
        SCR.run(sc["wells"], {"max_from_disposal_ft": 100}, injection={"wells": []})
        msg = ""
    except ValueError as e:
        msg = str(e)
    rows2 = SCR.run(sc["wells"], {}, injection=inj, limit=500)["wells"]
    check("no disposal well is held" in msg and all(r["nearest_disposal_ft"] is None or r["nearest_disposal_ft"] >= 0
                                                    for r in rows2)
          and "nearest_disposal_ft" in SCR.to_csv({"wells": rows2}).splitlines()[0],
          "each row's distance to the nearest disposal well; none held, the filter is refused")


try:
    _uic()
except Exception as exc:  # noqa: BLE001
    check(False, f"injection and disposal wells ({type(exc).__name__}: {exc})")


# -------------------------------------------------------------------------------------------------- stories --
print("stories")


def _stories() -> None:
    """A person's own stories: steps checked and kept to the viewer's keys; the routes within a workspace."""
    import sqlite3

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, stories as ST

    view = {"c": [100, 2000, 300], "t": [0, 0, 0], "ve": 1, "cb": "landing", "sel": "31743576", "o": 0,
            "L": ["boundary", "wellsB"], "tl": 1000, "f": ["wolfcamp", "Spraberry", "Not A Unit"], "junk": "<script>"}
    title, steps = ST.clean({"title": " A walk ", "steps": [{"view": view, "text": " The land. "}]})
    v = steps[0]["view"]
    check(title == "A walk" and steps[0]["text"] == "The land." and "junk" not in v
          and v["f"] == ["Spraberry", "Wolfcamp"] and v["sel"] == "31743576" and v["o"] == 0,
          "a step keeps the viewer's keys, each checked; formation tops by the crosswalk's names; the rest dropped")
    dw = ST.clean({"title": "x", "steps": [{"view": {**view, "dw": [None, 3000]}}]})[1][0]["view"]["dw"]
    check(dw == [None, 3000.0] and "dw" not in v, "a depth window kept with an open end, and none where none was set")
    tf = ST.clean({"title": "x", "steps": [{"view": {**view, "tf": "2021-06-01"}}]})[1][0]["view"]["tf"]
    check(tf == "2021-06-01" and "tf" not in v, "a period compared from a month kept, and none where none was set")
    xs = [ST.clean({"title": "x", "steps": [{"view": {**view, "xs": x}}]})[1][0]["view"]["xs"] for x in
          ({"m": "line", "w": 800, "o": 0, "a": [0, -1000, 0, 1000]}, {"m": "az", "az": 45, "w": 1000, "o": -300})]
    check(xs == [{"m": "line", "w": 800.0, "o": 0.0, "a": [0.0, -1000.0, 0.0, 1000.0]},
                 {"m": "az", "w": 1000.0, "o": -300.0, "az": 45.0}] and "xs" not in v,
          "a section kept (a drawn line; an azimuth moved across), and none where none was set")
    xk = ST.clean({"title": "x", "steps": [{"view": {**view, "x": "top10"}}]})[1][0]["view"]["x"]
    check(xk == "top10" and "x" not in v,
          "the top tenth by the colouring kept in a step, and nothing where none was set")
    for bad, why in (({"title": "", "steps": [{"view": view}]}, "a title"), ({"title": "x", "steps": []}, "from 1 to"),
                     ({"title": "x", "steps": [{"view": {**view, "c": [1, 2]}}]}, "three numbers"),
                     ({"title": "x", "steps": [{"view": {**view, "sel": "abc"}}]}, "eight-digit"),
                     ({"title": "x", "steps": [{"view": view, "text": "w" * 1201}]}, "at most 1200"),
                     ({"title": "x", "steps": [{"view": {**view, "ve": 99}}]}, "0.1 to 20"),
                     ({"title": "x", "steps": [{"view": {**view, "dw": [3000, 1000]}}]}, "top lies above"),
                     ({"title": "x", "steps": [{"view": {**view, "dw": [None, None]}}]}, "has an end"),
                     ({"title": "x", "steps": [{"view": {**view, "tf": "2021-13-01"}}]}, "first day of a month"),
                     ({"title": "x", "steps": [{"view": {**view, "xs": {"m": "diag"}}}]}, "a section's mode"),
                     ({"title": "x", "steps": [{"view": {**view, "xs": {"m": "line", "a": [0, 0, 10, 10]}}}]},
                      "at least 200 ft"),
                     ({"title": "x", "steps": [{"view": {**view, "x": "best"}}]}, "kept by the colouring")):
        try:
            ST.clean(bad)
            msg = ""
        except ValueError as e:
            msg = str(e)
        check(why in msg, f"a story stated wrongly is refused ({why})")
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def q1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def x(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    users = {"analyst": {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "viewer": {"id": 2, "role": "viewer", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "other": {"id": 3, "role": "admin", "workspace_id": 2, "workspace": {"plan": "pro"}}}

    def roles(u, *rs):
        from fastapi import HTTPException

        if u["role"] not in rs:
            raise HTTPException(403, "role")

    app = FastAPI()
    API.bind(current=lambda req: users[req.headers.get("x-test-user", "analyst")], require=roles, q=q, q1=q1, x=x,
             con=con)
    app.include_router(API.router)
    cl = TestClient(app)
    b, pid = "/api/v1/subsurface", "tx:48317:a346:bB:s70"
    s = cl.post(f"{b}/stories", json={"pid": pid, "title": "Under the land", "steps": [{"view": view, "text": "One"},
                                                                                      {"view": view, "text": "Two"}]})
    sid = s.json().get("id")
    lst = cl.get(f"{b}/stories?pid={pid}").json()["stories"]
    check(s.status_code == 200 and len(s.json()["steps"]) == 2 and lst and lst[0]["id"] == sid and lst[0]["steps"] == 2,
          "a story kept in the workspace and listed for its property")
    u2 = cl.post(f"{b}/stories/{sid}", json={"title": "Under the land, again",
                                              "steps": [{"view": view, "text": "Only"}]})
    check(u2.status_code == 200 and u2.json()["title"] == "Under the land, again" and len(u2.json()["steps"]) == 1,
          "a story changed")
    check(cl.get(f"{b}/stories/{sid}", headers={"x-test-user": "viewer"}).status_code == 200
          and cl.post(f"{b}/stories", json={"pid": pid, "title": "x", "steps": [{"view": view}]},
                      headers={"x-test-user": "viewer"}).status_code == 403
          and cl.get(f"{b}/stories/{sid}", headers={"x-test-user": "other"}).status_code == 404
          and not cl.get(f"{b}/stories?pid={pid}", headers={"x-test-user": "other"}).json()["stories"],
          "a member plays a story, a viewer cannot keep one, and another workspace finds none (404)")
    check(cl.post(f"{b}/stories", json={"pid": pid, "title": "", "steps": [{"view": view}]}).status_code == 422,
          "the route refuses a story stated wrongly")
    cl.post(f"{b}/stories/{sid}/remove")
    check(not cl.get(f"{b}/stories?pid={pid}").json()["stories"], "a story removed")
    con.executescript(ST.ROLLBACK)
    check(not q("select name from sqlite_master where name='subsurface_stories'"),
          "the stories rollback drops the table")


try:
    _stories()
except Exception as exc:  # noqa: BLE001
    check(False, f"stories ({type(exc).__name__}: {exc})")


# ------------------------------------------------------------------------------------------- the well report --
print("the well report")


def _well_report() -> None:
    """One well's report from the scene's record of it: its numbers, figures on their basis, the open questions."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, operators as OP, scene as SCN, screen as SCR, well_report as WR

    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    w = API._well(sc, "42-317-43576")
    tr = API._tracts(sc)
    assert tr, "the tracts round the section"
    f = WR.facts(sc, w, tract=SCR._surface_tracts([w], tr).get(w["api"]), operator=OP.of_bore(w["api"]),
                 nearest_disposal_ft=SCR._nearest(w, SCR._disposal(API._injection(sc))))
    i = f["identification"]
    check(i["operator_no"] == "628658" and i["lease_ids"] == ["O-10-056703"] and i["field_nos"] == ["85280300"]
          and (i["surface_tract"] or {}).get("section") == "73" and f["nearest_disposal_ft"] > 0,
          "a well's report: its operator, lease and field by number, its surface tract and nearest disposal well")
    md, ht = WR.markdown(f), WR.html(f)
    check("323,674 bbl oil" in md and "not reserves" in md and "on file at the Commission but not held here" in md
          and "Two records disagree on the true vertical depth" in md and "<script" not in ht,
          "its production on its basis, the decline said to be modelled, the survey and a disagreement raised")
    rrc = json.load(open(os.path.join(SCN.RECORDS, "martin", "dossiers", "sec70-blk-b", "rrc.json"), encoding="utf-8"))
    names = {str(x.get(k)).strip().upper() for x in rrc["wells"] for k in ("operator", "lease") if x.get(k)}
    scope = json.load(open(os.path.join(SCN.RECORDS, "martin", "dossiers", "sec70-blk-b", "scope.json"),
                           encoding="utf-8"))
    sv_name = str((scope.get("survey") or {}).get("survey") or "").strip().upper()
    blob = (md + ht).upper()
    check(names and len(sv_name) > 3 and not any(n in blob for n in names if len(n) > 3) and sv_name not in blob,
          "no operator, lease or survey name reaches the well report")
    d = API._well(sc, next(x["api"] for x in sc["wells"] if x["class"] == "D"))
    md_d = WR.markdown(WR.facts(sc, d))
    check("**Total depth:** not on file" in md_d and "**Operator (P-5):** none on file" in md_d,
          "a permit's report says a missing figure is not on file, never nought")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    b = "/api/v1/subsurface/report/well"
    r_h = cl.get(f"{b}?pid={pid}&api=42-317-43576")
    r_m = cl.get(f"{b}?pid={pid}&api=4231743576&fmt=md")
    check(r_h.status_code == 200 and "Well 42-317-43576" in r_h.text and r_m.status_code == 200
          and r_m.headers["content-type"].startswith("text/markdown")
          and cl.get(f"{b}?pid={pid}&api=42-317-43576&fmt=doc").status_code == 422
          and cl.get(f"{b}?pid={pid}&api=42-317-99999").status_code == 404,
          "the route: a page, Markdown, 422 for a format not offered, 404 for a well not in the scene")


try:
    _well_report()
except Exception as exc:  # noqa: BLE001
    check(False, f"the well report ({type(exc).__name__}: {exc})")


# ---------------------------------------------------------------------------------- groundwater protection --
print("groundwater protection, as filed")


def _protection() -> None:
    """Each rule on figures worked out by hand (fixtures, not records), then the real stores round Section 70,
    held to the readers' own functions."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, protection as PROT, scene as SCN, well_report as WR

    a = [PROT.against(d, s) for d, s in ((350, 507), (307, 507), (306, 507), (507, 507), (600, 507))]
    check([x["class"] for x in a] == ["within", "within", "above", "within", "below"]
          and [x["shoe_below_depth_ft"] for x in a] == [157, 200, 201, 0, -93]
          and "at the shoe" in a[3]["said"] and "93 ft below the shoe" in a[4]["said"],
          "a protection depth against a shoe: within the 200 ft above it at its edge, more than 200 ft, below it")
    check(PROT._dates_note([2021, 2021], 2022) is None
          and "every letter" in (PROT._dates_note([2023, 2024], 2022) or "")
          and "latest letter on file (2023)" in (PROT._dates_note([2018, 2023], 2022) or "")
          and "no date" in (PROT._dates_note(None, 2022) or "") and PROT._dates_note([2021, 2021], None) is None,
          "a letter dated after the completion is said so; undated letters are said undated")
    s = PROT.strings({"casing": [[9.625, None, 6915, None, 390, 12.25, "4918"], [None] * 7,
                                 [13.375, 54.5, 507, None, 515, 17.5, "0"]]})
    check([x["depth_ft"] for x in s] == [507, 6915, None] and s[0]["cement_top_ft"] == 0
          and s[0]["weight_lb_ft"] == 54.5 and s[2]["size_in"] is None and s[2]["sacks"] is None
          and PROT.strings(None) == [], "casing strings as filed, shallowest first; a blank stays blank")
    w = {"md": [0.0, 1000.0, 2000.0], "path": [[0, 0, 2700.0], [0, 0, 1700.0], [100, 0, 700.0]],
         "surface": {"x": 0.0, "y": 0.0, "z": 2700.0}, "perforations": [{"md_top": 1800.0}, {"md_top": 1500.0}],
         "class": "B", "horizontal": False}
    flat = {"x0": -1000.0, "y0": -1000.0, "dx": 1000.0, "dy": 1000.0, "nx": 3, "ny": 3}
    surf = {"Upper": {"grid": {**flat, "z": [[2500.0] * 3] * 3}}, "Middle": {"grid": {**flat, "z": [[2000.0] * 3] * 3}},
            "Deep": {"grid": {**flat, "z": [[500.0] * 3] * 3}}}
    sep = PROT.separation(w, 300, surf)
    assert sep is not None
    check(PROT._tvd_at_md(w, 1500.0) == 1500.0 and PROT._tvd_at_md(w, 2500.0) is None
          and sep["interval_top_tvd_ft"] == 1500 and sep["distance_ft"] == 1200
          and [t["unit"] for t in sep["tops_between"]] == ["Middle"] and sep["tops_between"][0]["depth_ft"] == 700
          and sep["to"] == "the shallowest perforation",
          "down to the completed interval: the shallowest perforation by measured depth, and the tops between")
    d = dict(w, perforations=[], horizontal=True, heel={"z": 0.0}, **{"class": "D"})
    sd = PROT.separation(d, 300, None)
    assert sd is not None
    check(sd["to"] == "the landing" and "estimated" in sd["how"] and sd["distance_ft"] == 2400
          and PROT.separation(dict(w, perforations=[]), 300, None) is None,
          "a permit's landing is said estimated; a vertical well with no perforation on file gives none")
    rows = {"1": {"letter": {"depth_ft": 300, "years": [2020, 2020]}, "shoe": {"depth_ft": 450}, "strings": [],
                  "against": PROT.against(300, 450), "separation": {"distance_ft": 7000}, "h15": None, "w3": None},
            "2": {"letter": None, "shoe": None, "against": None, "strings": [{}], "separation": None, "h15": None,
                  "w3": {"date": None}}}
    sm = PROT.summary(rows)
    check(sm["with_letter"] == 1 and sm["with_shoe"] == 1 and sm["against"] == {"within": 1, "above": 0, "below": 0}
          and sm["w3"] == 1 and sm["separation_ft"] == {"wells": 1, "least": 7000, "median": 7000}
          and sm["letters"] == [2020, 2020], "the summary counts what is on file and leaves the rest uncounted")

    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    out = PROT.for_scene(sc)
    PD, CS = PROT._etl()
    recs = out["wells"]
    both = [(int(k), r["shoe"]["depth_ft"]) for k, r in recs.items() if r["shoe"]]
    ac = PD.against_casing([k for k, _ in both], [s for _, s in both]) or {}
    sm = out["summary"]
    letters = [k for k, r in recs.items() if r["letter"]]
    dep = PD.depths([int(k) for k in letters])
    check(sm["wells"] == len(sc["wells"]) and sm["with_letter"] > 0 and sm["with_shoe"] > 0
          and sm["with_both"] == ac.get("n") and sm["against"] == {c: ac.get(c) for c in PROT.CLASSES}
          and [r["letter"]["depth_ft"] for k, r in recs.items() if r["letter"]] == [int(x) for x in dep],
          f"round Section 70: {sm['with_letter']} letters, {sm['with_shoe']} shoes, {sm['with_both']} read against "
          "each other, the counts protectiondepths.against_casing gives over the same wells")
    none = [r for r in recs.values() if not r["letter"]]
    check(none and all(r["against"] is None and r["separation"] is None for r in none)
          and all(r["against"] is None for r in recs.values() if not r["shoe"]),
          "a well with no letter or no shoe is read against nothing: missing, never nought")
    w = API._well(sc, "42-317-43576")
    r = recs["31743576"]
    top = min(p["md_top"] for p in w["perforations"])
    k = next(i for i, m in enumerate(w["md"]) if m >= top)
    z = w["path"][k - 1][2] + (top - w["md"][k - 1]) / (w["md"][k] - w["md"][k - 1]) * (w["path"][k][2]
                                                                                         - w["path"][k - 1][2])
    check(r["shoe"]["depth_ft"] == r["strings"][0]["depth_ft"] and r["against"]["shoe_below_depth_ft"]
          == r["shoe"]["depth_ft"] - r["letter"]["depth_ft"]
          and r["separation"]["distance_ft"] == round(w["surface"]["z"] - z) - r["letter"]["depth_ft"]
          and all(t["unit"] in sc["formations"]["surfaces"] for t in r["separation"]["tops_between"]),
          "42-317-43576: its shoe is its shallowest string as filed, and its distance to the perforations worked "
          "out again from its path")
    rrc = json.load(open(os.path.join(SCN.RECORDS, "martin", "dossiers", "sec70-blk-b", "rrc.json"), encoding="utf-8"))
    names = {str(x.get(k)).strip().upper() for x in rrc["wells"] for k in ("operator", "lease") if x.get(k)}
    blob = json.dumps(out).upper()
    check(names and not any(n in blob for n in names if len(n) > 3) and "NEVER A FINDING" in blob,
          "no operator or lease name in the protection figures, and every answer says what they are not")
    f = WR.facts(sc, w, protection=r)
    md = WR.markdown(f)
    check("## Groundwater protection, as filed" in md and "within the 200 ft above the shoe" in md
          and "What these are not" in md and "none of this well's protection records is held here"
          in WR.markdown(WR.facts(sc, w)), "the well report's protection section, and a report without the records")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    got = cl.get(f"/api/v1/subsurface/protection?pid={pid}")
    j = got.json() if got.status_code == 200 else {}
    inj = j.get("injection") or []
    check(got.status_code == 200 and j.get("summary") == json.loads(json.dumps(sm))
          and all(q["distance_ft"] is None or q["distance_ft"] == q["interval_top_ft"] - q["depth_ft"] for q in inj)
          and "Groundwater protection" in cl.get(f"/api/v1/subsurface/report/well?pid={pid}&api=42-317-43576").text,
          f"the route, with {len(inj)} injection well{'' if len(inj) == 1 else 's'} read against a letter of its own; "
          "the report carries it")


try:
    _protection()
except Exception as exc:  # noqa: BLE001
    check(False, f"groundwater protection ({type(exc).__name__}: {exc})")


def _beside() -> None:
    """Each surface shoe beside the deepest water well within a mile: by hand, then round Section 70."""
    from subsurface import api as API, protection as PROT, scene as SCN

    ww = [{"source": "drillers' report", "id": "a", "x": 1000.0, "y": 0.0, "depth_ft": 300.0},
          {"source": "drillers' report", "id": "b", "x": 0.0, "y": 2000.0, "depth_ft": 450.0},
          {"source": "TWDB GWDB", "id": "TWDB c", "x": 6000.0, "y": 0.0, "depth_ft": 900.0}]
    b, none, deep = PROT.beside(1200, 0, 0, ww), PROT.beside(1200, 0, 0, []), PROT.beside(400, 0, 0, ww)
    check(b["count"] == 2 and b["deepest"]["id"] == "b" and b["deepest"]["distance_ft"] == 2000
          and b["shoe_below_it_ft"] == 750 and none == {"within_ft": 5280.0, "count": 0}
          and deep["shoe_below_it_ft"] == -50,
          "a shoe beside water wells by hand: the deepest within a mile (a deeper one beyond it left out), the shoe "
          "750 ft below it; none within a mile said as none; a water well reaching below the shoe as a negative")
    sc = API.scene_for("tx:48317:a346:bB:s70", SCN.DEFAULT_RADIUS_MI)
    s = PROT.for_scene(sc)["beside_water_wells"]
    g = s["shoe_below_it_ft"] or {}
    check(s["with_a_shoe"] >= 60 and s["with_a_water_well"] >= 40 and g.get("least", 0) > 0
          and s["water_well_reaches_below_the_shoe"] == 0 and "integrity" in s["is_not"],
          f"round Section 70: {s['with_a_water_well']} of the {s['with_a_shoe']} shoes have a water well within a "
          f"mile, the shoe a median {g.get('median')} ft below the deepest (from {g.get('least')}), none reaching "
          "below a shoe; reported depths side by side, never a finding about a well")


try:
    _beside()
except Exception as exc:  # noqa: BLE001
    check(False, f"shoes beside water wells ({type(exc).__name__}: {exc})")


def _operator_changes() -> None:
    """A lease's operator numbers by month as events of its wells: worked out by hand, then round Section 70."""
    from subsurface import api as API, scene as SCN, well_report as WR

    ls = [{"lease": "O-10-000001", "operator_history": [["1993-01", "2000-03", "416330"], ["2000-04", "2006-04",
                                                         "760599"], ["2006-05", "2026-09", "760599"]]},
          {"lease": "O-10-000002", "operator_history": [["2001-01", "2026-09", "628658"]]}]
    ev = SCN.operator_changes(ls)
    check(len(ev) == 1 and ev[0]["date"] == "2000-04-01" and (ev[0]["from_no"], ev[0]["to_no"]) == ("416330", "760599")
          and ev[0]["available"] is None and ev[0]["lease"] == "O-10-000001",
          "a change of number on a lease's months is one event, dated its first month; a run of the same number is not")
    sc = API.scene_for("tx:48317:a346:bB:s70", SCN.DEFAULT_RADIUS_MI)
    want = got = 0
    for w in sc["wells"]:
        leases = (((w.get("production") or {}).get("monthly") or {}).get("leases")) or []
        want += sum(1 for L in leases for a, b in zip(L["operator_history"], L["operator_history"][1:]) if a[2] != b[2])
        got += sum(1 for e in w.get("events") or [] if e["kind"] == "operator_change")
    oc = [e for w in sc["wells"] for e in w.get("events") or [] if e["kind"] == "operator_change"]
    w = API._well(sc, "42-317-43576")
    md = WR.markdown(WR.facts(sc, w))
    check(got == want and got > 0 and all(str(e["from_no"]).isdigit() and str(e["to_no"]).isdigit() for e in oc)
          and "**Operators of record by month (P-5):**" in md,
          f"round Section 70: {got} operator changes on the wells' leases, numbers only; the well report lists them")


try:
    _operator_changes()
except Exception as exc:  # noqa: BLE001
    check(False, f"operator changes ({type(exc).__name__}: {exc})")


def _footage() -> None:
    """A path by tract in plan: worked out by hand on two squares, then 42-317-43576 against the survey drawing."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, measure as M, scene as SCN, screen as SCR, well_report as WR

    sq = lambda x0: [[x0, -500.0], [x0 + 1000.0, -500.0], [x0 + 1000.0, 500.0], [x0, 500.0]]  # noqa: E731
    tracts = [{"ring": sq(0.0), "section": "1", "block": "B", "abstract": "317001"},
              {"ring": sq(1000.0), "section": "2", "block": "B", "abstract": "317002"}]
    w = {"path": [[0.0, 0.0, 100.0], [0.0, 0.0, -9000.0], [1500.0, 0.0, -9000.0]],
         "perforations": [{"path": [[500.0, 0.0, -9000.0], [1500.0, 0.0, -9000.0]]}]}
    ft = SCR.footage_by_tract(w, tracts)
    check([(t["section"], t["plan_ft"], t["perforated_plan_ft"]) for t in ft] == [("1", 1000, 500), ("2", 500, 500)]
          and ft[0]["abstract"] == "001" and SCR.footage_by_tract({"path": w["path"][:2]}, tracts) == [],
          "a path by tract in plan, worked out by hand: 1,000 and 500 ft, each with its perforated part; a vertical "
          "path crosses none")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    w = API._well(sc, "42-317-43576")
    tr = API._tracts(sc)
    assert w is not None and tr is not None
    ft = SCR.footage_by_tract(w, tr)
    plan = sum(x for x in (M.footage_inside(w["path"], [t["ring"]])["plan_ft"] for t in tr) if x >= 1)
    check(ft and abs(sum(t["plan_ft"] for t in ft) - plan) <= len(ft)
          and all(t["perforated_plan_ft"] is None or t["perforated_plan_ft"] <= t["plan_ft"] + 1 for t in ft)
          and not any(k in t for t in ft for k in ("name", "survey")),
          f"42-317-43576 crosses {len(ft)} tracts in plan, {sum(t['plan_ft'] for t in ft):,} ft, by number only")
    md = WR.markdown(WR.facts(sc, w, tract_footage=ft))
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get(f"/api/v1/subsurface/footage?pid={pid}&api=42-317-43576")
    d = cl.get(f"/api/v1/subsurface/footage?pid={pid}&api=42-317-42212").json()
    c = cl.get(f"/api/v1/subsurface/footage?pid={pid}&api=42-317-10251").json()
    check(r.status_code == 200 and r.json()["tracts"] == ft and "not an allocation" in r.json()["is_not"]
          and r.json()["basis"].startswith("approximate") and d["basis"].startswith("planned: on the permitted path")
          and c["tracts"] == [] and c["basis"].startswith("none") and "**Path by tract, in plan:** Section" in md
          and "(approximate: on the path built" in md
          and cl.get(f"/api/v1/subsurface/footage?pid={pid}&api=42-317-99999").status_code == 404,
          "the route and the well report give the same tracts, each said by its class (a permitted path as planned, "
          "a well of locations only as none); a well not in the scene is not found")


try:
    _footage()
except Exception as exc:  # noqa: BLE001
    check(False, f"footage by tract ({type(exc).__name__}: {exc})")


def _xsection() -> None:
    """A cross-section: worked out by hand on a small scene, then a north-south line through Section 70."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, scene as SCN, xsection as XS

    sq = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]  # noqa: E731
    grid = {"x0": -5000.0, "y0": -5000.0, "dx": 1000.0, "dy": 1000.0, "nx": 11, "ny": 11}
    flat = {"grid": {**grid, "z": [[-6500.0] * 11 for _ in range(11)]}, "color": "#123456",
            "cross_validation": {"mae_ft": 20.0}}
    half = {"grid": {**grid, "ny": 6, "z": [[-6000.0] * 11 for _ in range(6)]}, "color": "#654321"}
    sc = {"ground_ft": 3000.0, "boundaries": [{"kind": "survey", "rings": [sq(-1000, 0, 1000, 2000)]}],
          "formations": {"surfaces": {"Wolfcamp": flat, "Dean": half}},
          "wells": [{"api": "42-000-00001", "class": "B", "path": [[100, 500, 3000], [100, 500, -5000]]},
                    {"api": "42-000-00002", "class": "D", "path": [[-1000, -1000, -6000], [1000, -1000, -6000]],
                     "perforations": [{"path": [[-500, -1000, -6000], [500, -1000, -6000]]}]},
                    {"api": "42-000-00003", "class": "B", "path": [[500, 0, 3000], [500, 0, -5000]]},
                    {"api": "42-000-00004", "class": "C", "path": [], "surface": {"x": -50, "y": 1500, "z": 3010}},
                    {"api": "42-000-00005", "class": "C", "path": [], "surface": {"x": 300, "y": 0}},
                    {"api": "42-000-00006", "class": "A", "path": [[0, -3000, -7000], [0, 3000, -7000]],
                     "heel": {"x": 0, "y": -1500, "z": -7000}, "landing": {"unit": "Wolfcamp", "basis": "inferred"}}]}
    tracts = [{"ring": sq(-1000, -2000, 1000, 0), "section": "1", "block": "B", "abstract": "317001"},
              {"ring": sq(-1000, 0, 1000, 2000), "section": "2", "block": "B", "abstract": "317002"}]
    line = XS.line_from(0, -2000, 0, 2000)
    sec = XS.section(sc, line, 400, tracts=tracts)
    by = {w["api"][-1]: w for w in sec["wells"]}
    check([w["api"][-1] for w in sec["wells"]] == ["6", "2", "1", "4"]
          and by["1"]["pieces"] == [[[2500.0, 3000.0, 100.0], [2500.0, -5000.0, 100.0]]]
          and by["2"]["pieces"] == [[[1000.0, -6000.0, -200.0], [1000.0, -6000.0, 200.0]]]
          and by["2"]["perforated"] == by["2"]["pieces"] and by["2"]["geometry"].startswith("planned")
          and by["6"]["pieces"] == [[[0.0, -7000.0, 0.0], [4000.0, -7000.0, 0.0]]]
          and by["6"]["landing"]["along_ft"] == 500.0 and by["4"]["surface"] == {"along_ft": 3500.0, "off_ft": -50.0,
                                                                                 "elevation_ft": 3010},
          "a section worked out by hand: a vertical well 100 ft right of the line, a permitted lateral clipped to the "
          "corridor (planned), a lateral along it with its landing, a location only; two wells beyond the corridor "
          "left out")
    tops = {t["unit"]: t for t in sec["tops"]}
    dean = [p for p in tops["Dean"]["points"] if p[1] is not None]
    check(all(p[1] == -6500.0 for p in tops["Wolfcamp"]["points"]) and dean and max(p[0] for p in dean) <= 2000
          and len(dean) < len(tops["Dean"]["points"]) and tops["Wolfcamp"]["cross_validation_mae_ft"] == 20.0,
          "the tops sampled along the line: a flat surface throughout, one held only to the south with its gap kept")
    check(sec["tracts"] == [{"from_ft": 0.0, "to_ft": 2000.0, "section": "1", "block": "B", "abstract": "001"},
                            {"from_ft": 2000.0, "to_ft": 4000.0, "section": "2", "block": "B", "abstract": "002"}]
          and sec["property_on_line"] == [{"from_ft": 2000.0, "to_ft": 4000.0}],
          "the line's tracts by number and the property's stretch of it")
    svg, csv_ = XS.svg(sec), XS.csv_text(sec)
    rows = csv_.splitlines()
    check(svg.startswith("<svg") and "≤200 ft off" in svg and "location only, 50 ft off" in svg
          and "vertical exaggeration" in svg and "not a geological interpretation" in svg
          and rows[0].startswith("kind,api,class") and sum(r.startswith("perforated,") for r in rows) == 2
          and any(r.startswith("tract (survey drawing),") for r in rows) and "name" not in csv_,
          "the drawing labels each well with its distance off the plane and says what it is not; the CSV holds "
          "every point, numbers only")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    line = XS.line_from(0, -12000, 0, 12000)
    sec = XS.section(sc, line, 1000, tracts=API._tracts(sc))
    offs = [abs(p[2]) for w in sec["wells"] for r in w.get("pieces") or [] for p in r]
    keys = {k for w in sec["wells"] for k in w}
    s70 = [t for t in sec["tracts"] if (t["section"], t["block"], t["abstract"]) == ("70", "B", "346")]
    check(sec["counts"]["wells"] == len(sec["wells"]) > 0 and max(offs) <= 500.0
          and keys <= {"api", "class", "geometry", "status", "pieces", "perforated", "off_ft", "nearest_off_ft",
                       "landing", "surface"}
          and len(s70) == 1 and sec["property_on_line"] == [{"from_ft": s70[0]["from_ft"], "to_ft": s70[0]["to_ft"]}],
          f"a north-south line through Section 70: {sec['counts']['wells']} wells within 500 ft either side, numbers "
          f"only; the property's stretch is Section 70's, {s70[0]['to_ft'] - s70[0]['from_ft']:,.0f} ft"
          if s70 else "a north-south line through Section 70")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    q = f"/api/v1/subsurface/xsection?pid={pid}&ax=0&ay=-12000&bx=0&by=12000&corridor_ft=1000"
    r, rs, rc = cl.get(q), cl.get(q + "&fmt=svg&top_ft=7000&base_ft=10000"), cl.get(q + "&fmt=csv")
    bad = [cl.get(q + x).status_code for x in ("&fmt=pdf", "&corridor_ft=50", "&fmt=svg&top_ft=9000&base_ft=8000")]
    bad.append(cl.get(f"/api/v1/subsurface/xsection?pid={pid}&ax=0&ay=0&bx=10&by=10").status_code)
    check(r.status_code == 200 and r.json()["counts"] == sec["counts"]
          and rs.headers["content-type"].startswith("image/svg+xml") and "Drawn from 7,000 to 10,000 ft" in rs.text
          and rc.headers["content-type"].startswith("text/csv") and bad == [422] * 4,
          "the route gives the same section as JSON, the drawing narrowed to a depth range, and the CSV; a format, "
          "a corridor, a range and a line stated wrongly are refused")


try:
    _xsection()
except Exception as exc:  # noqa: BLE001
    check(False, f"cross-section ({type(exc).__name__}: {exc})")


def _place() -> None:
    """Where a picked point lies: worked out by hand on a small scene, then a lateral's middle through the route."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, measure as M, scene as SCN

    sq = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]  # noqa: E731
    grid = {"x0": -5000.0, "y0": -5000.0, "dx": 1000.0, "dy": 1000.0, "nx": 11, "ny": 11}
    surf = lambda z: {"grid": {**grid, "z": [[z] * 11 for _ in range(11)]}}  # noqa: E731
    sc = {"ground_ft": 3000.0, "boundaries": [{"kind": "survey", "rings": [sq(-1000, 0, 1000, 2000)]}],
          "formations": {"surfaces": {"Wolfcamp": surf(-6000.0), "Strawn": surf(-7000.0)}}}
    tracts = [{"ring": sq(-1000, -2000, 1000, 0), "section": "1", "block": "B", "abstract": "317001"},
              {"ring": sq(-1000, 0, 1000, 2000), "section": "2", "block": "B", "abstract": "317002"}]
    well = {"api": "42-000-00001", "surface": {"z": 3010.0}}
    a = M.place(sc, 0, 500, -6500, tracts=tracts, well=well)
    b = M.place(sc, 0, -500, -6500, tracts=tracts)
    c = M.place(sc, 0, 500, 2000, tracts=tracts)
    check(a["below_scene_ground_ft"] == 9500.0 and a["well"]["below_its_ground_ft"] == 9510.0
          and a["property"] == {"inside": True, "edge_ft": 500.0} and a["tract"]["abstract"] == "002"
          and a["unit"]["unit"] == "Wolfcamp" and a["unit"]["below_top_ft"] == 500.0
          and a["unit"]["thickness_ft"] == 1000.0
          and b["property"] == {"inside": False, "edge_ft": 500.0} and b["tract"]["section"] == "1"
          and c["unit"]["unit"] is None and "no interpolated top" in c["unit"]["why"],
          "where a point lies, worked out by hand: 9,500 ft below the ground, inside the property 500 ft from its "
          "edge, in the Wolfcamp 500 ft below its top, the Wolfcamp 1,000 ft thick there; outside, and above every "
          "top")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    w = API._well(sc, "42-317-43576")
    ld = w["landing"]
    h = {"x": (w["heel"]["x"] + w["toe"]["x"]) / 2, "y": (w["heel"]["y"] + w["toe"]["y"]) / 2, "z": w["heel"]["z"]}
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    q = f"/api/v1/subsurface/point?pid={pid}&x={h['x']}&y={h['y']}&z={h['z']}"
    d = cl.get(q + "&api=42-317-43576").json()
    check(d["unit"]["unit"] == ld["unit"] and d["unit"]["below_top_ft"] == ld["below_top_ft"]
          and d["unit"]["thickness_ft"] > 0 and d["tract"] and "name" not in str(d)
          and d["well"]["below_its_ground_ft"] == round(w["surface"]["z"] - h["z"], 1),
          f"the middle of 42-317-43576's lateral through the route: in the {d['unit']['unit']}, "
          f"{d['unit']['below_top_ft']:,.0f} ft below its top as the scene's landing says, the unit "
          f"{d['unit']['thickness_ft']:,.0f} ft thick there")
    bad = [cl.get(f"/api/v1/subsurface/point?pid={pid}&x={v}&y=0&z=0").status_code for v in ("abc", "inf", "1e9")]
    check(bad == [422, 422, 422] and cl.get(q + "&api=42-317-99999").status_code == 404,
          "a point stated wrongly is refused, and a well not in the scene is not found")


try:
    _place()
except Exception as exc:  # noqa: BLE001
    check(False, f"a point's place ({type(exc).__name__}: {exc})")


def _aquifers() -> None:
    """Aquifer tops from BRACS picks: worked out by hand on six wells, then round Section 70 through the route."""
    import math

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, aquifers as AQ, geodesy, scene as SCN

    fr = geodesy.Frame(32.0, -102.0)
    hits = []
    for k in range(6):
        lon, lat = fr.to_geo(5280 * math.cos(k * math.pi / 3), 5280 * math.sin(k * math.pi / 3))
        hits.append({"well": {"id": 100 + k, "lat": lat, "lon": lon, "elev_ft": 3000.0},
                     "strat": [{"unit": "Ogallala Aq", "top_ft": 0.0}, {"unit": "Upper Dockum Group", "top_ft": 100.0},
                               {"unit": "Permian - Dewey Lake or Rustler", "top_ft": 1200.0 + 10 * k}]
                     + ([{"unit": "Santa Rosa", "top_ft": 400.0}] if k else [])})
    hits.append({"well": {"id": 999, "lat": 32.0, "lon": -102.0, "elev_ft": None},
                 "strat": [{"unit": "Upper Dockum Group", "top_ft": 90.0}]})
    picks, wells = AQ.picks_from(hits, fr)
    s = AQ.surfaces_from(picks, (-5280.0, -5280.0, 5280.0, 5280.0), 1000.0)
    z_up, z_base = AQ.at(s["Upper Dockum Group"], 0, 0), AQ.at(s["Permian - Dewey Lake or Rustler"], 0, 0)
    assert z_up is not None and z_base is not None
    check(len(picks) == 17 and len(wells) == 6 and list(s) == ["Upper Dockum Group", "Permian - Dewey Lake or Rustler"]
          and abs(z_up - 2900.0) < 0.5 and abs(z_base - 1775.0) < 5
          and "Dockum's base" in s["Permian - Dewey Lake or Rustler"]["said"],
          "aquifer tops worked out by hand: a top at the land surface and a well with no elevation left out, a unit "
          "of five picks not drawn, the surfaces shallowest first, 2,900 ft and the six bases' mean at the centre")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    d = AQ.for_scene(sc)
    rows = {r["unit"]: r for r in d["summary"]}
    z = [rows[u]["at_origin_elevation_ft"] for u in ("Upper Dockum Group", "Lower Dockum Group",
                                                      "Permian - Dewey Lake or Rustler") if u in rows]
    keys = {k for w in d["wells"] for k in w}
    check(len(z) == 3 and z[0] > z[1] > z[2] and all(r["picks"] >= 6 and r["cross_validation_mae_ft"] < 100
                                                      for r in d["summary"])
          and keys <= {"bracs", "x", "y", "land_surface_ft", "distance_mi", "picks"} and d["nearest_mi"] > 1,
          f"round Section 70: the Upper and Lower Dockum and the Dockum's base from {len(d['wells'])} BRACS wells, "
          f"in order down, the base {rows.get('Permian - Dewey Lake or Rustler', {}).get('at_origin_below_ground_ft')} "
          "ft below the scene's ground at its centre, each within 100 ft cross-validated; wells by number only")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get(f"/api/v1/subsurface/aquifers?pid={pid}")
    check(r.status_code == 200 and r.json()["summary"] == d["summary"] and "usable-quality water" in r.json()["is_not"]
          and cl.get(f"/api/v1/subsurface/aquifers?pid={pid}&within_mi=50").status_code == 422,
          "the route gives the same surfaces, said never to be the base of usable-quality water; a radius past 30 mi "
          "refused")


try:
    _aquifers()
except Exception as exc:  # noqa: BLE001
    check(False, f"aquifer tops ({type(exc).__name__}: {exc})")


def _groundwater() -> None:
    """Groundwater observations from the GWDB extract: worked out by hand on readings and samples, then round
    Section 70 through the route."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, groundwater as GW, scene as SCN

    rows = [["2000-01-10", 50.0, 2950.0, "P", "Steel Tape", 0, "TWDB"], ["2005-01-12", None, None, "N", None, 0, None],
            ["2010-01-11", 55.5, 2944.5, "P", "Steel Tape", 1, "TWDB"], ["2020-01-09", 60.0, 2940.0, "P", "Steel Tape",
                                                                          0, "TWDB"],
            ["2021-01-08", 58.0, 2942.0, "Q", "Unknown", 1, "TWDB"]]
    ls = GW.level_summary(rows)
    check(ls["readings"] == 4 and ls["usable"] == 2 and ls["no_measurement"] == 1 and ls["set_aside"] == 2
          and ls["change_ft"] == 10.0 and abs(ls["ft_per_year"] - 0.5) < 0.01 and ls["latest"]["status"] == "Q"
          and ls["first"]["date"] == "2000-01-10" and ls["last"]["date"] == "2020-01-09",
          "a well's readings worked out by hand: a row with no measurement counted and never read as nought, a "
          "reading with a remark and a questionable one set aside, 10 ft deeper over 20 years from the usable two")
    ser = {str(k): [[f"{y}-01-15", 40.0 + k + (y - 2016) * 0.5 * k, 0.0, "P", "Steel Tape", 0, "TWDB"]
                    for y in (2016, 2021, 2026)] for k in (1, 2, 3)}
    ser["9"] = [["2026-01-15", 30.0, 0.0, "P", "Steel Tape", 0, "TWDB"]]
    wn = GW.windows(ser)
    check([(w["from"], w["to"], w["wells"], w["median_ft"], w["least_ft"], w["most_ft"]) for w in wn]
          == [(2021, 2026, 3, 5.0, 2.5, 7.5), (2016, 2026, 3, 10.0, 5.0, 15.0)]
          and GW.windows({k: ser[k] for k in ("1", "2")}) == [],
          "changes across wells over common years by hand: from the latest year at least three wells were read, a "
          "well read in one year only left out, and nothing said from fewer than three wells")
    res = GW._sample_results([("71851", None, 50.0), ("00941", None, 100.0), ("70301", None, 1500.0),
                              ("01000", "<", 2.0), ("00950", "not detected", None)])
    classes = [{"low": 0, "high": 999, "term": "Fresh"}, {"low": 1000, "high": 2999, "term": "Slightly Saline"}]
    limits = {"tds": {"smcl": 500.0}, "nitrate_n": {"mcl": 10.0}, "arsenic": {"mcl": 1.0}, "chloride": {"smcl": 250.0}}
    qs = GW.quality_summary([{"d": "2001-06-01", "a": res}], limits, classes)
    ab = {a["analyte"]: a["said"] for a in qs["above"]}
    check(res["nitrate_n"].get("conv") and abs(res["nitrate_n"]["v"] - 11.2952) < 0.001
          and res["arsenic"] == {"code": "01000", "lt": True, "limit": 2.0} and res["fluoride"].get("nd")
          and qs["tds_class"] == "Slightly Saline" and set(ab) == {"tds", "nitrate_n"} and "health" in ab["nitrate_n"],
          "a sample by hand: nitrate as NO3 turned to nitrogen, a less-than kept as its limit and never compared with "
          "a standard, a non-detect kept as that, TDS in TWDB's class, and only measured values above a standard")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    d = GW.for_scene(sc, 10)
    s = d["summary"]
    keys = {k for w in d["wells"] for k in w}
    allowed = {"well", "x", "y", "distance_mi", "aquifer", "classification", "use", "type", "depth_ft",
               "land_surface_ft", "land_surface_by", "located_by", "drilled", "county", "measured_now",
               "sampled_now", "levels", "series", "quality"}
    ex = GW.load_all()[0]["meta"]
    dist = [w["distance_mi"] for w in d["wells"]]
    check(d["held"] and keys <= allowed and dist == sorted(dist) and max(dist) <= 10 and s["with_levels"] >= 10
          and s["with_samples"] >= 10 and s["windows"] and "Owner" in ex["not_kept"] and len(ex["zip_sha256"]) == 64
          and "not verified" in (d["disclaimer"] or "") and "hydraulically connected" in d["is_not"],
          f"round Section 70: {s['wells']} GWDB wells within 10 mi, {s['with_levels']} with levels and "
          f"{s['with_samples']} sampled, the nearest {s['nearest_mi']} mi; by state well number, no owner or driller "
          "kept; TWDB's location disclaimer and what the readings are not, with them")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get(f"/api/v1/subsurface/groundwater?pid={pid}&within_mi=10")
    c = cl.get(f"/api/v1/subsurface/groundwater?pid={pid}&within_mi=10&fmt=csv")
    check(r.status_code == 200 and r.json()["summary"] == s and c.status_code == 200
          and c.text.startswith("state_well_number,distance_mi,aquifer,date,depth_to_water_ft,status")
          and c.text.count("\n") - 1 == sum(len(w["series"]) for w in d["wells"])
          and cl.get(f"/api/v1/subsurface/groundwater?pid={pid}&within_mi=40").status_code == 422
          and cl.get(f"/api/v1/subsurface/groundwater?pid={pid}&fmt=xml").status_code == 422,
          "the route gives the same wells, and every reading as CSV, one a row; a radius past 15 mi or another "
          "format refused")


try:
    _groundwater()
except Exception as exc:  # noqa: BLE001
    check(False, f"groundwater observations ({type(exc).__name__}: {exc})")


def _districts() -> None:
    """Groundwater districts round a property: worked out by hand on three squares, then Section 70 on TCEQ's layer."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from shapely.geometry import box as _box

    from subsurface import api as API, districts as GCD, geodesy, scene as SCN

    fr = geodesy.Frame(32.0, -102.0)

    def sq(x0, y0, x1, y1):
        a, b = fr.to_geo(x0, y0)
        c, d = fr.to_geo(x1, y1)
        return _box(a, b, c, d)

    feats = [({"name": "A"}, sq(-5280, -5280, 5280, 5280)), ({"name": "B"}, sq(-5280, 5280, 5280, 3 * 5280)),
             ({"name": "C"}, sq(30 * 5280, 30 * 5280, 32 * 5280, 32 * 5280))]
    ring = [[-500, 4780], [500, 4780], [500, 5780], [-500, 5780], [-500, 4780]]
    ds = GCD.districts_in(feats, fr, 5, [ring])
    by = {d["name"]: d for d in ds}
    check([d["name"] for d in ds] == ["A", "B"] and by["A"]["holds_centre"] and not by["B"]["holds_centre"]
          and abs(by["A"]["edge_ft"] - 5280) < 5 and by["A"]["edge_bearing"] in ("N", "E", "S", "W")
          and abs(by["A"]["property_share"] - 0.5) < 0.01 and abs(by["B"]["property_share"] - 0.5) < 0.01
          and by["B"]["edge_bearing"] == "N" and by["A"]["lines"] and by["B"]["lines"],
          "districts by hand: the one holding the centre first, a property astride two boundaries half in each, the "
          "nearest edge a mile off, a district beyond the square left out, each boundary drawn inside the square")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    d = GCD.for_scene(sc, 20)
    names = [x["name"] for x in d["districts"]]
    mesa = next((x for x in d["districts"] if x["name"] == "Mesa UWCD"), {})
    keys = {k for x in d["districts"] for k in x}
    check(d["held"] and d["lies_in"] == ["Permian Basin UWCD"] and d["property"] == [{"name": "Permian Basin UWCD",
                                                                                     "share": 1.0}]
          and names[0] == "Permian Basin UWCD" and mesa.get("edge_bearing") == "N" and 5 < mesa["edge_ft"] / 5280 < 8
          and all(x["lines"] for x in d["districts"]) and "TCEQ" in d["source"] and "2025-12-17" in d["vintage"]
          and keys <= {"name", "number", "established", "boundary_type", "square_miles", "counties", "home_page",
                       "holds_centre", "property_share", "edge_ft", "edge_bearing", "lines"},
          f"Section 70 on TCEQ's layer: wholly in Permian Basin UWCD, Mesa UWCD's edge "
          f"{round(mesa.get('edge_ft', 0) / 5280, 1)} mi north, {len(names)} districts within 20 mi, the layer's "
          "vintage said")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get(f"/api/v1/subsurface/districts?pid={pid}&within_mi=20")
    check(r.status_code == 200 and r.json()["lies_in"] == d["lies_in"] and "not a survey" in r.json()["is_not"]
          and "still under" in r.json()["is_not"]
          and cl.get(f"/api/v1/subsurface/districts?pid={pid}&within_mi=100").status_code == 422,
          "the route gives the same districts, said to be TCEQ's drawing and never to free a place of rules; a "
          "radius past 60 mi refused")


try:
    _districts()
except Exception as exc:  # noqa: BLE001
    check(False, f"groundwater districts ({type(exc).__name__}: {exc})")


def _pipelines() -> None:
    """Pipelines round a property: the layer's fields kept by hand, lines measured against a square property and a
    distance at the read's edge by hand; then Section 70 on the held read, the route, the screen and the report."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from shapely import STRtree
    from shapely.geometry import MultiLineString, Polygon

    from subsurface import api as API, geodesy, pipelines as PL, report as REP, scene as SCN, screen as SCR

    check(PL.worded("NATURAL GAS") == ("NATURAL GAS", True)
          and PL.worded(" Highly Volatile Liquid  Transmission ") == ("Highly Volatile Liquid Transmission", True)
          and PL.worded("Example Midstream Gathering") == (None, False) and PL.worded("") == (None, True),
          "a commodity, system type or status is kept only where every word of it is a known one; a filer's other "
          "words are not shown")
    fr = geodesy.Frame(32.0, -102.0)

    def geo(pts):
        return [list(fr.to_geo(x, y)) for x, y in pts]

    feat = {"attributes": {"OBJECTID": 7, "COMMODITY": "NATURAL GAS", "DIAMETER": 0, "T4PERMIT": "09393",
                           "T4PERMIT_MILES": None, "INTERSTATE": "No", "SYSTEM_TYPE": "Example Gathering",
                           "STATUS": "In Service", "COUNTY_FIPS": "317", "P5_NUM": "2017"},
            "geometry": {"paths": [geo([(-2000, 0), (2000, 0)])]}}
    c = PL.clean(feat)
    assert c is not None
    check(c["diameter_in"] is None and c["system_type"] is None and c["not_shown"] == ["system_type"]
          and c["interstate"] is False and c["p5"] == "002017" and c["t4"] == "09393"
          and PL.clean({"attributes": {}, "geometry": {"paths": [geo([(0, 0)])]}}) is None
          and [PL.status_class(s) for s in ("In Service", "Abandoned", "Idle", None)]
          == ["in service", "abandoned", "other", "not stated"],
          "a feature kept by hand: a diameter of nought kept as not stated, a system type with a word not known not "
          "shown, the P-5 number as six digits, a one-point path dropped, a status never assumed to be in service")

    def line(oid, com, status, pts):
        return {"oid": oid, "commodity": com, "system_type": None, "status": status, "interstate": None,
                "diameter_in": 4.5, "t4": None, "t4_miles": None, "p5": "000001", "paths": [geo(pts)]}

    ex = {"lines": [line(1, "NATURAL GAS", "In Service", [(-2000, 0), (2000, 0)]),
                    line(2, "CRUDE OIL", "Abandoned", [(2500, -500), (2500, 500)]),
                    line(3, "CRUDE OIL", "In Service", [(-500, 3500), (500, 3500)]),
                    line(4, "CRUDE OIL", "In Service", [(9000, 9000), (9500, 9500)])]}
    prop = Polygon([(-500, -500), (500, -500), (500, 500), (-500, 500)])
    rows = PL.lines_in(ex, fr, 1.0, prop)
    s = PL.summary(rows, "the property's drawing")
    by = {r["oid"]: r for r in rows}
    crude = s["by_commodity"]["CRUDE OIL"]
    check(set(by) == {1, 2, 3} and by[1]["crosses_property"] and abs(by[1]["on_property_ft"] - 1000) <= 2
          and abs(by[1]["length_ft"] - 4000) <= 2 and abs(by[2]["to_property_ft"] - 2000) <= 2
          and abs(by[3]["to_property_ft"] - 3000) <= 2 and s["nearest_in_service"]["NATURAL GAS"]["to_property_ft"] == 0
          and abs(s["nearest_in_service"]["CRUDE OIL"]["to_property_ft"] - 3000) <= 2
          and (crude["lines"], crude["in_service"], crude["abandoned"]) == (2, 1, 1) and len(s["crossing"]) == 1,
          "lines by hand round a square property: the one crossing it and its length on it, an abandoned line never "
          "the nearest in service, a line past the square left out")
    g = MultiLineString([[(-2000.0, 0.0), (2000.0, 0.0)]])
    pl = {"read": "test", "box_ft": (-10000.0, -10000.0, 10000.0, 10000.0), "commodities": ["NATURAL GAS"],
          "trees": {"NATURAL GAS": (STRtree([g]), [g]), "*": (STRtree([g]), [g])}}
    a1, r1 = PL.nearest_ft(pl, 0.0, 300.0)
    a2, r2 = PL.nearest_ft(pl, 9900.0, 5000.0)
    check(a1 is not None and abs(a1 - 300) < 0.01 and abs(r1 - 9700) < 0.01 and r2 == 100 and a2 is not None
          and a2 > r2 and PL.nearest_ft(pl, 20000.0, 0.0) == (None, 0.0)
          and SCR._pipe_row({"surface": {"x": 0.0, "y": 300.0}}, pl) == 300
          and SCR._pipe_row({"surface": {"x": 9900.0, "y": 5000.0}}, pl) is None,
          "the distance to a line by hand, with the room to the read's edge: a distance past that room is not given, "
          "since a nearer line could lie beyond the read")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    d = PL.for_scene(sc)
    s = d["summary"]
    held = PL.load_all()[0]
    kept = {k for r in held["lines"] for k in r}
    allowed = {"oid", "commodity", "system_type", "status", "interstate", "diameter_in", "t4", "t4_miles", "p5",
               "county_fips", "not_shown", "paths"}
    words_ok = all(r[k] is None or PL.worded(r[k]) == (r[k], True) for r in held["lines"]
                   for k in ("commodity", "system_type", "status"))
    check(d["held"] and kept <= allowed and words_ok
          and {"OPERATOR", "CONTACT_PHONE_NUMBER", "SYSTEM_NAME", "SUBSYSTEM_NAME"} <= set(held["meta"]["not_asked"])
          and all(r["p5"] is None or (len(r["p5"]) == 6 and r["p5"].isdigit()) for r in held["lines"])
          and s["lines"] >= 100 and s["crossing"] and s["nearest_in_service"]["NATURAL GAS"]["to_property_ft"] == 0
          and "not a survey" in d["is_not"] and "Water lines" in d["is_not"],
          f"round Section 70 on the held read: {s['lines']} lines within {d['within_mi']:g} mi ({s['miles']:.0f} mi of "
          f"line), {len(s['crossing'])} crossing the property, by P-5 and T-4 numbers; no operator, contact or system "
          "name asked for, and what the layer is not said with it")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get(f"/api/v1/subsurface/pipelines?pid={pid}")
    cv = cl.get(f"/api/v1/subsurface/pipelines?pid={pid}&fmt=csv")
    check(r.status_code == 200 and r.json()["summary"]["lines"] == s["lines"] and cv.status_code == 200
          and cv.text.startswith("objectid,commodity,system_type,status,interstate,diameter_in,t4_permit")
          and cv.text.count("\n") - 1 == s["lines"]
          and cl.get(f"/api/v1/subsurface/pipelines?pid={pid}&within_mi=9").status_code == 422
          and cl.get(f"/api/v1/subsurface/pipelines?pid={pid}&fmt=xml").status_code == 422,
          "the route gives the same lines, one a row as CSV; a radius past 6 mi or another format refused")
    near = cl.post("/api/v1/subsurface/screen", json={"pid": pid, "filters": {"max_from_pipeline_ft": 500}}).json()
    every = cl.post("/api/v1/subsurface/screen", json={"pid": pid, "filters": {}, "limit": 1000}).json()
    bad = cl.post("/api/v1/subsurface/screen",
                  json={"pid": pid, "filters": {"max_from_pipeline_ft": 500, "pipeline_commodity": "water"}})
    check(0 < near["count"] < every["count"]
          and all(w["nearest_pipeline_ft"] is None or w["nearest_pipeline_ft"] <= 500 for w in near["wells"])
          and any("Commission's layer" in n for n in near["notes"]) and bad.status_code == 422
          and "nearest_pipeline_ft" in SCR.to_csv(near).splitlines()[0],
          f"the screener keeps the {near['count']} of {every['count']} wells within 500 ft of a line in service, says "
          "whose layer, and refuses a commodity the read does not hold")
    md = REP.markdown(sc)
    check("## Pipelines round the property" in md and "cross the property's drawing" in md
          and "not a finding of an easement" in md and "numbers only, never a name" in md,
          "the report carries the pipelines round the property: by commodity, the nearest in service, the crossings, "
          "and what the layer is not")


try:
    _pipelines()
except Exception as exc:  # noqa: BLE001
    check(False, f"pipelines round a property ({type(exc).__name__}: {exc})")


def _supply() -> None:
    """Supply leads near planned activity round Section 70: every tract of the survey drawing by number, the property's
    own marked, sorted by the planned demand near each, with the evidence and the questions; the route and its CSV."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, scene as SCN, supply as SUP

    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    tracts = API._tracts(sc) or []
    d = SUP.candidates(sc, tracts)
    ts = d["tracts"]
    med = [((t["planned"]["demand_bbl"] or {}).get("median") or 0) for t in ts]
    keys = {k for t in ts for k in t}
    prop = [t for t in ts if t["is_property"]]
    check(d["held"] and len(ts) == len(tracts) and med == sorted(med, reverse=True)
          and keys == {"section", "block", "abstract", "acres", "is_property", "from_property_mi", "bearing", "planned",
                       "groundwater", "drillers_reports", "district", "pipeline_ft"}
          and [(t["section"], t["block"], t["abstract"]) for t in prop] == [("70", "B", "346")]
          and prop[0]["from_property_mi"] == 0 and len(d["questions"]) == 5 and len(d["verification"]) == 5
          and "not a supply" in d["is_not"] and "ranks a tract by value" in d["is_not"],
          f"supply leads round Section 70: {len(ts)} tracts by number, {d['summary']['with_planned']} with permits "
          "within 6 mi, sorted by the planned demand near each and never scored, the property's own tract marked, "
          "five questions and five things to verify with each")
    check(all(t["planned"]["demand_bbl"] is None
              or t["planned"]["demand_bbl"]["low"] <= t["planned"]["demand_bbl"]["median"]
              <= t["planned"]["demand_bbl"]["high"] for t in ts)
          and all(t["groundwater"]["wells"] >= t["groundwater"]["with_levels"] for t in ts)
          and all(t["pipeline_ft"] is None or t["pipeline_ft"] >= 0 for t in ts)
          and all(t["district"] == ["Permian Basin UWCD"] for t in prop),
          "each lead's demand runs low to median to high, its wells with levels are among its wells, a pipeline "
          "distance only where the read reaches, and the property's district on TCEQ's layer")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get(f"/api/v1/subsurface/supply?pid={pid}")
    cv = cl.get(f"/api/v1/subsurface/supply?pid={pid}&fmt=csv")
    check(r.status_code == 200 and len(r.json()["tracts"]) == len(ts) and cv.status_code == 200
          and cv.text.startswith("section,block,abstract,acres,is_property") and cv.text.count("\n") - 1 == len(ts)
          and cl.get(f"/api/v1/subsurface/supply?pid={pid}&planned_mi=20").status_code == 422
          and cl.get(f"/api/v1/subsurface/supply?pid={pid}&fmt=xml").status_code == 422,
          "the route gives the same leads, a tract a row as CSV; a radius past 10 mi or another format refused")


try:
    _supply()
except Exception as exc:  # noqa: BLE001
    check(False, f"supply leads near planned activity ({type(exc).__name__}: {exc})")


def _sources() -> None:
    """Where completion water comes from: the filed mix weighs each table by its job's water and keeps jobs without a
    table apart; the planned split adds back to the demand; the sources round the property carry numbers, no name."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, scene as SCN, sources as SRC

    # A fixture, made up for the test: two tabled jobs and one without a table.
    jobs = [("X", 2025, None, None, 100.0, [["Produced Water", 50.0], ["Groundwater, < 1000TDS", 50.0]]),
            ("X", 2025, None, None, 300.0, [["Produced Water", 100.0]]),
            ("X", 2025, None, None, 100.0, None),
            ("X", 2025, None, None, 200.0, [["Groundwater, > 1000TDS", 90.0]])]
    m = SRC.mix(jobs)
    sh = {s["category"]: s["pct"] for s in m["shares"]}
    check(m["jobs"] == 4 and m["with_table"] == 3 and m["table_gal"] == 600
          and sh == {"Produced Water": 58.3, "Groundwater, < 1000TDS": 8.3, "Groundwater, > 1000TDS": 30.0,
                     SRC.NOT_STATED: 3.3} and SRC.fresh_pct(m) == 8.3 and SRC.mix([])["shares"] == [],
          "the filed mix weighs each table by its job's water, counts a job without a table apart and shows what "
          "a table short of 100% leaves out as not stated")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    d = SRC.for_scene(sc)
    f, p, rd = d["filed"], d["planned"], d["round"]
    years = {r["year"]: r for r in f["county_by_year"]}
    full = f["newest_full_year"]
    check(f["county"] == sc["property"]["county"] and full == int(f["as_of"][:4]) - 1 and years[full]["full"]
          and not years[full + 1]["full"]
          and all(r["with_table"] <= r["jobs"] for r in [*f["county_by_year"], f["near_all"]])
          and all(abs(sum(s["pct"] for s in r["shares"]) - 100.0) <= 0.5 for r in f["county_by_year"]
                  if r["with_table"])
          and any(s["category"] == "Produced Water" for s in years[full]["shares"]),
          f"filed round Section 70: {len(years)} years of the county's tables, {years[full]['with_table']} of "
          f"{years[full]['jobs']} jobs filing one in {full}, the shares adding to 100% where a table is filed")
    dem = p["demand_bbl"]
    fresh = sum(r["median"] for r in p["rows"] if SRC.FRESH_MARK in r["category"])
    check(dem and p["rows"] and abs(sum(r["median"] for r in p["rows"]) - dem["median"]) <= len(p["rows"])
          and all(r["low"] <= r["median"] <= r["high"] for r in p["rows"]) and p["fresh_bbl"]["median"] == fresh
          and p["unknown_jobs_pct"] == round(100.0 * (p["year_jobs"] - p["year_with_table"]) / p["year_jobs"], 1)
          and "estimated" in p["said_as"].lower() and "not a forecast" in p["said_as"],
          f"estimated: {p['permits']} permits' demand set out in the {p['year']} filed mix adds back to the demand, "
          f"the fresh share is the tables' under-1,000 TDS rows, and {p['unknown_jobs_pct']}% of jobs said unknown")

    def keys(v, out):
        if isinstance(v, dict):
            for k, x in v.items():
                out.add(k)
                keys(x, out)
        elif isinstance(v, list):
            for x in v:
                keys(x, out)
        return out

    ks = keys(rd, set())
    ow = rd["reclaimed_water"]["outfalls"]
    check(not ks & {"permittee", "applicant", "holder", "name", "operator", "route", "confirmed_by"}
          and rd["supply_wells"]["reports"] > 0 and rd["produced_water"]["wells"] > 0
          and all(o["distance_mi"] <= SRC.OUTFALL_MI for o in ow)
          and all(o["mean_mgd"] is None or o["mean_bbl_per_day"] == round(o["mean_mgd"] * 1e6 / 42.0) for o in ow)
          and "not" in rd["reclaimed_water"]["is_not"] and "Chapter 210" in rd["reclaimed_water"]["is_not"],
          f"round the property, by number only: {rd['supply_wells']['reports']} drillers' reports for oilfield "
          f"water, {rd['produced_water']['wells']} TexNet disposal wells, {len(ow)} outfalls with their reported "
          "discharge, each kind with what it is not")
    app = FastAPI()
    API.bind(current=lambda req: {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get(f"/api/v1/subsurface/sources?pid={pid}")
    cv = cl.get(f"/api/v1/subsurface/sources?pid={pid}&fmt=csv")
    check(r.status_code == 200 and r.json()["filed"]["newest_full_year"] == full and cv.status_code == 200
          and cv.text.startswith(",".join(SRC.CSV_COLS))
          and cl.get(f"/api/v1/subsurface/sources?pid={pid}&fmt=xml").status_code == 422,
          "the route gives the same, the filed mix as CSV; another format refused")
    # The operator numbers on the county's bores, by what their jobs filed: every job in the county since the first
    # table goes to one number or is counted as not placed.
    allo = SRC.county_operators(sc, f, top=10_000)
    import gzip as _gz
    with _gz.open(SRC.FF_PATH, "rt", encoding="utf-8") as fh:
        ffd = json.load(fh)
    ix = {k: i for i, k in enumerate(ffd["meta"]["fields"])}

    def _yr(j):
        e = str(j[ix["job_end"]] or j[ix["job_start"]] or "")
        return int(e[:4]) if e[:4].isdigit() else 0

    n_cty = sum(1 for j in ffd["jobs"] if j[ix["county"]] == f["county"] and (j[ix["water_gal"]] or 0) > 0
                and _yr(j) >= f["first_table_year"])
    ro = allo["rows"]
    check(allo["held"] and sum(r["jobs"] for r in ro) + allo["jobs_unmatched"] == n_cty
          and [r["table_gal"] for r in ro] == sorted((r["table_gal"] for r in ro), reverse=True)
          and all(r["with_table"] <= r["jobs"] and (r["produced_pct"] is None) == (r["with_table"] == 0)
                  and len(r["operator"]) == 6 and r["operator"].isdigit() for r in ro)
          and len(d["operators"]["rows"]) <= SRC.TOP_OPERATORS and "Numbers only" in allo["is_not"],
          f"operator numbers on the county's bores: {allo['operators']} with jobs since {f['first_table_year']}, "
          f"{allo['with_table']} with a table, every job placed or counted as not placed, a share only where a "
          "table is filed")
    # A place in a county that files no table: nothing is said that is not held.
    ed = SRC.for_scene({"property": {"pid": "test:travis", "county": "Travis"}, "built": "t",
                        "frame": {"lat0": 30.2672, "lon0": -97.7431}})
    check(ed["filed"]["county_by_year"] == [] and ed["filed"]["first_table_year"] is None
          and ed["planned"]["rows"] == [] and ed["planned"].get("why")
          and ed["round"]["supply_wells"] is None and ed["round"]["produced_water"] is None
          and SRC.csv_text(ed).strip() == ",".join(SRC.CSV_COLS),
          "where a county files no table and nothing is held nearby, no share, split, well count or zero is made up")
    md = REP.markdown(sc)
    hm = REP.html(sc)
    check("## Supply leads near planned activity" in md and "Section 70, Block B, Abstract 346" in md
          and "What every lead still needs" in md and "## Where the completion water comes from" in md
          and "never taken as fresh water" in md and "Estimated, not a forecast" in md
          and "None of these is a supply" in md and "Where the completion water comes from" in hm
          and "Supply leads near planned activity" in hm,
          "the report carries the supply leads by number, the property's own among them, and where the completion "
          "water comes from: filed, estimated and the sources round the property, each said for what it is")


try:
    _sources()
except Exception as exc:  # noqa: BLE001
    check(False, f"where the completion water comes from ({type(exc).__name__}: {exc})")


# ----------------------------------------------------------------------------------- operators, statewide --
print("operators by number")


def _op_fixture(root: str, tamper: bool = False) -> dict:
    """Stores small enough to work out by hand: a lease that changes hands inside the twelve months, a lease whose
    last month is not filed, a gas well that left the cycle in 2018, and bores with and without a bracketed top."""
    import gzip as _gz

    def wj(p, o):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if p.endswith(".gz"):
            with _gz.open(p, "wt", encoding="utf-8") as fh:
                json.dump(o, fh)
        else:
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(o, fh)

    pr = os.path.join(root, "production")
    wj(os.path.join(pr, "meta.json"), {"latest_month": "2026-08", "closed_through": "2024-12",
                                       "recent_from": "2025-01", "version": "t", "built": "2026-11-10"})
    wj(os.path.join(pr, "index.json.gz"), {"entities": {
        "O-08-000001": {"cc": "317", "first": "2020-01", "last": "2026-08", "wells": ["31700001", "31700002"]},
        "O-08-000002": {"cc": "317", "first": "2023-01", "last": "2026-08", "wells": ["31700003"]},
        "G-08-000003": {"cc": "003", "first": "2000-01", "last": "2018-06", "wells": ["00300001"]}}})
    wj(os.path.join(pr, "closed", "317.json.gz"), {"county_code": "317", "closed_through": "2024-12", "entities": {
        "O-08-000001": {"s": "2020-01", "f": "Y" * 60, "oil": [100] * 60, "op": [["2020-01", "111111"]]},
        "O-08-000002": {"s": "2023-01", "f": "Y" * 24, "oil": [50] * 24, "csg": [10] * 24,
                        "op": [["2023-01", "222222"]]}}})
    wj(os.path.join(pr, "closed", "003.json.gz"), {"county_code": "003", "closed_through": "2024-12", "entities": {
        "G-08-000003": {"s": "2000-01", "f": "Y" * 221 + "N", "gas": [1000] * 221 + [None],
                        "op": [["2000-01", "222222"]]}}})
    wj(os.path.join(pr, "recent.json.gz"), {"from": "2025-01", "to": "2026-08", "entities": {
        "O-08-000001": {"s": "2025-01", "f": "Y" * 20, "oil": [80] * 20,
                        "op": [["2025-01", "111111"], ["2026-02", "333333"]]},
        "O-08-000002": {"s": "2025-01", "f": "Y" * 19 + "N", "oil": [40] * 19 + [None],
                        "op": [["2025-01", "222222"]]}}})
    rep = {"111111": [400, 0, 0, 0], "222222": [440, 0, 0, 0], "333333": [560 + (1 if tamper else 0), 0, 0, 0]}
    wj(os.path.join(root, "operators.json.gz"), {"operators": {
        no: {"p5": ["A", "2026-01-05", "Y", "Y", "02"], "reported": {"last12": v}} for no, v in rep.items()}})
    wj(os.path.join(root, "operators.meta.json"), {"version": "t", "built": "2026-11-11",
                                                   "codes": {"p5_status": {"values": {"A": "active"}}}})
    wj(os.path.join(root, "wells", "317.json.gz"), {"wells": [
        {"api": "31700001", "horizontal": True, "compl": "2025-03-01", "lateral_ft": 10000, "fluid_bbl_per_ft": 40.0,
         "proppant_lb_per_ft": 2000, "play": "Permian (Midland)",
         "frac": {"tvd": 9500, "water_gal": 16800000, "fluid": "slickwater", "acid": True},
         "forms": [["SPRABERRY", 8000], ["DEAN", 9300], ["WOLFCAMP", 9600]],
         "production": {"basis": "lease", "months": 18, "m12": [9000, 10, 0, 5]}},
        {"api": "31700002", "horizontal": True, "compl": "2026-06-01", "lateral_ft": 12000, "play": "Permian (Midland)",
         "frac": {"tvd": 9800, "water_gal": 20000000, "fluid": "slickwater"},
         "forms": [["DEAN", 9300], ["WOLFCAMP", None]]},
        {"api": "31700003", "horizontal": True, "compl": "2023-02-01", "lateral_ft": 8000, "play": "Permian (Midland)",
         "frac": {"tvd": 9000}, "forms": [["SPRABERRY", 8000], ["DEAN", 9300]],
         "production": {"basis": "well", "months": 30, "m12": [60000, 1000, 0, 500]}},
        {"api": "31799999", "horizontal": False, "play": "other"}]})
    wj(os.path.join(root, "wells", "003.json.gz"), {"wells": [
        {"api": "00300001", "horizontal": False, "plugged": "2018-07-01", "compl": "2009-12-01", "play": "Barnett"}]})
    wj(os.path.join(root, "wells.meta.json"), {"version": "t", "built": "2026-11-17"})
    # FracFocus, made up for the test: a tabled job on 31700001, an untabled one on 31700002, a short table on 31700003
    fields = ["api10", "job_end", "water_gal", "sources"]
    wj(os.path.join(root, "fracfocus.json.gz"), {"meta": {"fields": fields, "retrieved": "t", "as_of": "t"}, "jobs": [
        ["4231700001", "2025-03-01", 16800000.0, [["Produced Water", 75.0], ["Groundwater, < 1000TDS", 25.0]]],
        ["4231700002", "2026-06-01", 20000000.0, None],
        ["4231700003", "2023-02-01", 4000000.0, [["Groundwater, < 1000TDS", 90.0]]]]})
    return {"wells_dir": os.path.join(root, "wells"), "production": pr,
            "fracfocus": os.path.join(root, "fracfocus.json.gz"),
            "operators_store": os.path.join(root, "operators.json.gz"),
            "operators_meta": os.path.join(root, "operators.meta.json"),
            "wells_meta": os.path.join(root, "wells.meta.json")}


def _operators() -> None:
    """The builder on stores worked out by hand; the real build's checks; the profile, the comparison, the bores of
    the scene and the watchlist through the routes."""
    import sqlite3
    import tempfile

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, operators as OP, scene as SCN

    with tempfile.TemporaryDirectory() as tmp:
        src = _op_fixture(os.path.join(tmp, "in"))
        m = OP.build(out_dir=os.path.join(tmp, "out"), log=lambda *a: None, **src)
        OP.build(out_dir=os.path.join(tmp, "again"), log=lambda *a: None, **src)
        same = all(open(os.path.join(tmp, "out", f), "rb").read() == open(os.path.join(tmp, "again", f), "rb").read()
                   for f in ("profiles.json.gz", "bores/317.json.gz", "bores/003.json.gz"))
        P = OP._read_gz(os.path.join(tmp, "out", "profiles.json.gz"))["operators"]
        b317 = OP._read_gz(os.path.join(tmp, "out", "bores", "317.json.gz"))
        b003 = OP._read_gz(os.path.join(tmp, "out", "bores", "003.json.gz"))
        check(m["held_to"]["operator_store_last12"] == {"equal": 3, "differing": 0, "differing_numbers": []}
              and m["held_to"]["state_by_year_equals_the_numbers_sum"] and same,
              "each filed month credited to the number that filed it: the twelve months equal the operator store's, "
              "the numbers' years add up to the state's, and a rebuild is the same bytes")
        a, b, c = P["111111"], P["222222"], P["333333"]
        check(a["production_by_year"]["2025"][0] == 12 * 80 and a["production_by_year"]["2026"][0] == 80
              and c["production_by_year"]["2026"][0] == 7 * 80 and c["months"] == {"first": "2026-02",
                                                                                     "last": "2026-08", "filed": 7},
              "a lease that changed hands in 2026-02 gives each number its own months, never both")
        check(not a["current"] and c["current"] and b["current"] and a["entities"]["transferred_out"] == 1
              and c["entities"]["transferred_in"] == 1 and c["recent"]["transfers"] == [["O-08-000001", "2026-02",
                                                                                          "in", "111111"]],
              "standing: the number that gave the lease up is historical, the one that took it current, the "
              "transfer kept with its month and the other number")
        check(b["production_by_year"]["2026"][0] == 7 * 40 and b["production_before"] == [0, 5 * 12 * 1000]
              and b["production_by_year"]["2018"][1] == 5 * 1000 and b["months"]["filed"] == 221 + 24 + 19,
              "a month not filed is not credited, nought or otherwise; years before 2005 are summed apart")
        check(b317["now"] == {"31700001": "333333", "31700002": "333333", "31700003": "222222"}
              and b003 == {"now": {}, "last": {"00300001": "222222"}} and "31799999" not in json.dumps(b317),
              "bores: the number of record now, the last number of a gas well that left the cycle, and none for a "
              "bore on no lease with a month")
        check(c["completion"].get("water_sources") == {"jobs": 2, "with_table": 1, "shares": [
                  ["Produced Water", 75.0], ["Groundwater, < 1000TDS", 25.0]]}
              and b["completion"].get("water_sources") == {"jobs": 1, "with_table": 1, "shares": [
                  ["Groundwater, < 1000TDS", 90.0], [OP.NOT_STATED, 10.0]]}
              and "water_sources" not in a["completion"] and m["built_from"]["fracfocus"]["retrieved"] == "t",
              "water sources as filed: each table weighed by its job's water, a job with no table counted and said "
              "unknown, a short table's rest not stated, and nothing for a number with no job on file")
        check(c["bores"] == {"active": 2, "plugged_on_current": 0, "historical": 0, "horizontal": 2}
              and b["bores"]["historical"] == 1 and b["bores"]["active"] == 1,
              "active and historical bores counted apart")
        check(c["landing_by_tops"] == {"Dean": 1} and c["landing_not_read"] == {"unbracketed": 1}
              and b["landing_by_tops"] == {"Spraberry": 1},
              "landing by filed tops only where the filing brackets the depth; an unbracketed one counted, not read")
        check(b["first12_liquids_per_1000_ft"]["median"] == 7500 and c["first12_liquids_per_1000_ft"] == {"n": 0},
              "first twelve months a 1,000 ft only for a horizontal on a lease of its own")
        check(c["expansion"] == ["317"] and b["expansion"] == [] and c["concentration"]["share"] == 1.0
              and [x[0] for x in c["recent"]["completions"]] == ["31700001", "31700002"],
              "a county first filed in the last 36 months is an expansion; recent completions listed with dates")
        check("name" not in json.dumps(P).lower(), "no name anywhere in what the builder writes")
        m2 = OP.build(out_dir=os.path.join(tmp, "t2"), log=lambda *a: None,
                      **_op_fixture(os.path.join(tmp, "in2"), tamper=True))
        check(m2["held_to"]["operator_store_last12"]["differing_numbers"] == ["333333"],
              "a twelve-month figure that differs from the operator store is reported by its number")
        saved = OP.OUT_DIR
        OP.OUT_DIR = os.path.join(tmp, "out")
        try:
            act = OP.activity(OP.profile("333333"), "2026-01-01")
            seen = OP.activity(OP.profile("333333"), "2026-01-01", OP.item_keys(act))
            check(act["new"] == 2 and len(act["transfers_in"]) == 1 and seen["new"] == 0 and seen["listed"] == 2,
                  "what is new for a followed number since a date, and nothing once marked seen")
            check(OP.of_bore("42-317-00001") == ("333333", "now") and OP.of_bore("4200300001") == ("222222", "last")
                  and OP.of_bore("31799999") == (None, None), "a bore's number by its API number, in any form")
        finally:
            OP.OUT_DIR = saved
    for bad in ("12345", "abcdef", "1234567", None):
        try:
            OP.valid(bad)
            ok = False
        except ValueError:
            ok = True
        check(ok, f"an operator number that is not six digits is refused ({bad!r})")

    m = OP.meta()
    if not m:
        check(False, "the operator profiles are built (python3 platform/subsurface/operators.py --build)")
        return
    h = m["held_to"]["operator_store_last12"]
    check(h["differing"] == 0 and h["equal"] > 8000 and m["held_to"]["state_by_year_equals_the_numbers_sum"],
          f"the statewide build: {h['equal']} numbers' twelve months equal the operator store's, none differ")
    p = OP.profile("217012")
    check(p["current"] and p["counties"]["317"]["name"] == "Martin" and p["counties"]["317"]["bores_active"] > 100
          and p["p5"]["status"] and p["p5"]["means"] and p["lateral_ft"]["n"] > 100,
          "a number's profile: standing, its P-5 code said by an RRC document, counties by name, its bores' figures")
    pid = "tx:48317:a346:bB:s70"
    sc = API.scene_for(pid, SCN.DEFAULT_RADIUS_MI)
    agree = total = off = 0
    for w in sc["wells"]:
        now = (((w.get("production") or {}).get("monthly") or {}).get("operators_now")) or []
        if len(now) == 1:
            no, how = OP.of_bore(w["api"])
            total += 1
            agree += no == now[0]
            off += no != now[0] and how == "last"
    check(total > 50 and agree + off == total and off <= 3,
          f"the statewide numbers agree with the area's own monthly extract for {agree} of {total} bores; the {off} "
          "apart are on leases off the cycle, where the extract keeps the last filed month's number and the "
          "statewide build the number of record at the last month on the cycle")
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def q1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def x(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    users = {"analyst": {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "viewer": {"id": 2, "role": "viewer", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "other": {"id": 3, "role": "admin", "workspace_id": 2, "workspace": {"plan": "pro"}}}

    def roles(u, *rs):
        from fastapi import HTTPException

        if u["role"] not in rs:
            raise HTTPException(403, "role")

    app = FastAPI()
    API.bind(current=lambda req: users[req.headers.get("x-test-user", "analyst")], require=roles, q=q, q1=q1, x=x,
             con=con)
    app.include_router(API.router)
    cl = TestClient(app)
    base = "/api/v1/subsurface/operators"
    j = cl.get(f"{base}/217012", params={"pid": pid}).json()
    check(j["in_scene"]["now"] > 0 and j["no"] == "217012", "the profile route, with the number's bores in the scene")
    check(cl.get(f"{base}/abc123").status_code == 422 and cl.get(f"{base}/000001").status_code == 404,
          "a malformed number is refused; one no store holds is a 404")
    bo = cl.get(f"{base}/bores", params={"pid": pid}).json()["bores"]
    other = next(v[0] for v in bo.values() if v[0] != "217012" and v[1] == "now")
    r = cl.get(f"{base}/compare", params={"a": "217012", "b": other})
    j = r.json()
    check(r.status_code == 200 and len(j["rows"]) >= 15 and j["a"]["no"] == "217012" and j["b"]["no"] == other,
          "two numbers compared row by row, statewide")
    check(cl.get(f"{base}/compare", params={"a": "217012", "b": "217012"}).status_code == 422,
          "a number compared with itself is refused")
    r = cl.post(f"{base}/watch", json={"operator_no": "217012", "since": "2025-01-01"})
    j = r.json()
    check(r.status_code == 200 and j["activity"]["listed"] > 0 and j["activity"]["new"] == j["activity"]["listed"],
          "a number followed: what the stores list for it since the date, all new at first")
    check(cl.post(f"{base}/watch", json={"operator_no": "217012"}).status_code == 409
          and cl.post(f"{base}/watch", json={"operator_no": "217012"}, headers={"x-test-user": "viewer"}).status_code
          == 403 and cl.post(f"{base}/watch", json={"operator_no": other, "since": "1990-01-01"}).status_code == 422,
          "following twice, following without the role, and a start before 2000 are refused")
    s = cl.post(f"{base}/watch/{j['id']}/seen").json()
    lst = cl.get(f"{base}/watch").json()["watching"]
    check(s["activity"]["new"] == 0 and s["seen_count"] == j["activity"]["listed"] and len(lst) == 1
          and not cl.get(f"{base}/watch", headers={"x-test-user": "other"}).json()["watching"],
          "marked seen: nothing new until the stores add something; another workspace sees none of it")
    cl.post(f"{base}/watch/{j['id']}/remove")
    check(not cl.get(f"{base}/watch").json()["watching"], "a number no longer followed")
    con.executescript(OP.ROLLBACK)
    check(not q("select name from sqlite_master where name='subsurface_operator_watch'"),
          "the rollback drops the table")


try:
    _operators()
except Exception as exc:  # noqa: BLE001
    check(False, f"the operators ({type(exc).__name__}: {exc})")


# ------------------------------------------------------------------------------------------------- notices --
print("notices")


def _notices() -> None:
    """A sweep over what a workspace follows: a notice of each change two reads observed, once; nothing sent by the
    default provider; the routes, another workspace, and the command a scheduler would run."""
    import sqlite3
    import tempfile

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from subsurface import api as API, notices as NO

    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in con.execute(sql, args)]

    def q1(sql, args=()):
        r = con.execute(sql, args).fetchone()
        return dict(r) if r else None

    def x(sql, args=()):
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid

    users = {"analyst": {"id": 1, "role": "analyst", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "viewer": {"id": 2, "role": "viewer", "workspace_id": 1, "workspace": {"plan": "pro"}},
             "other": {"id": 3, "role": "admin", "workspace_id": 2, "workspace": {"plan": "pro"}}}

    def roles(u, *rs):
        from fastapi import HTTPException

        if u["role"] not in rs:
            raise HTTPException(403, "role")

    app = FastAPI()
    API.bind(current=lambda req: users[req.headers.get("x-test-user", "analyst")], require=roles, q=q, q1=q1, x=x,
             con=con)
    app.include_router(API.router)
    cl = TestClient(app)
    b = "/api/v1/subsurface"
    for k in ("ACRE_INTEGRATION_NOTIFY", "ACRE_INTEGRATION_NOTIFY_LIVE"):
        os.environ.pop(k, None)
    w = cl.post(f"{b}/operators/watch", json={"operator_no": "217012", "since": "2025-06-01"}).json()
    a = cl.post(f"{b}/alerts", json={"label": "a test supply", "lat": 32.42992, "lon": -101.890252, "max_miles": 6,
                                      "supply_bpd": 20000}).json()
    s1 = cl.post(f"{b}/sweep").json()
    kinds = {n["kind"]: n for n in s1["new"]}
    check(set(kinds) == {"operator", "alert"} and len(kinds["operator"]["items"]) == w["activity"]["listed"]
          and len(kinds["alert"]["items"]) == a["evaluation"]["count"],
          "a sweep: a notice for the followed number's listed items and one for the supply's new permits")
    check(all(n["provider"] == "outbox" and "nothing sent" in n["status"] for n in s1["new"]),
          "the default provider keeps notices in the outbox and sends nothing")
    check(not cl.post(f"{b}/sweep").json()["new"], "a second sweep finds nothing it has not noticed before")
    x("update subsurface_notices set items_json=? where kind='operator'", (json.dumps(kinds["operator"]["items"][1:]),))
    s3 = cl.post(f"{b}/sweep").json()["new"]
    check(len(s3) == 1 and s3[0]["items"] == kinds["operator"]["items"][:1],
          "an item not noticed before is noticed alone, not the list again")
    cl.post(f"{b}/operators/watch/{w['id']}/seen")
    cl.post(f"{b}/alerts/{a['id']}/acknowledge")
    x("delete from subsurface_notices")
    check(not cl.post(f"{b}/sweep").json()["new"], "items marked seen, and permits acknowledged, make no notice")
    pid = "tx:48317:a346:bB:s70"
    g = cl.post(f"{b}/articles/generate", json={"pid": pid}).json()
    n0 = len(cl.post(f"{b}/sweep").json()["new"])
    x("delete from subsurface_articles where id=?", (g["created"][0],))
    s4 = cl.post(f"{b}/sweep").json()
    check(n0 == 0 and s4["checked"]["properties"] == 1 and len(s4["new"]) == 1 and s4["new"][0]["kind"] == "article"
          and "nothing is published" in s4["new"][0]["summary"],
          "a property's drafts: none to notice while the records stand; a story made again is noticed for review")
    lst = cl.get(f"{b}/notices").json()
    nid = lst["notices"][0]["id"]
    check(lst["unread"] == len(lst["notices"]) > 0 and lst["provider"] == "outbox",
          "the workspace's notices, newest first, unread")
    check(cl.post(f"{b}/notices/{nid}/read", headers={"x-test-user": "viewer"}).status_code == 403
          and cl.post(f"{b}/notices/{nid}/read").status_code == 200
          and cl.get(f"{b}/notices").json()["unread"] == lst["unread"] - 1
          and not cl.get(f"{b}/notices", headers={"x-test-user": "other"}).json()["notices"]
          and cl.post(f"{b}/sweep", headers={"x-test-user": "viewer"}).status_code == 403,
          "marked read by an analyst; a viewer can neither sweep nor mark; another workspace sees none")
    os.environ["ACRE_INTEGRATION_NOTIFY"] = "webhook"
    try:
        st = NO.provider().deliver({"kind": "operator"})
    finally:
        os.environ.pop("ACRE_INTEGRATION_NOTIFY", None)
    check(st.startswith("not sent"), f"a webhook provider without its address and live switch sends nothing ({st})")
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "portal.sqlite3")
        c2 = sqlite3.connect(db)
        from subsurface import operators as OP

        OP.ensure(c2)
        c2.execute("insert into subsurface_operator_watch (workspace_id, operator_no, since, seen_json, created_at) "
                   "values (7, '217012', '2025-06-01', '[]', 0)")
        c2.commit()
        c2.close()
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = NO.main(["--db", db])
        c3 = sqlite3.connect(db)
        n = c3.execute("select count(*) from subsurface_notices where workspace_id=7").fetchone()[0]
        c3.close()
        check(rc == 0 and n == 1 and "workspace 7: 1 new notice by outbox" in buf.getvalue(),
              "the command a scheduler would run sweeps every workspace in a portal database")
    con.executescript(NO.ROLLBACK)
    check(not q("select name from sqlite_master where name='subsurface_notices'"), "the rollback drops the table")


try:
    _notices()
except Exception as exc:  # noqa: BLE001
    check(False, f"the notices ({type(exc).__name__}: {exc})")


def _api_extra(cl, pid: str, sc: dict) -> None:
    """The routes added since the first commit: the glTF export, the county, the formation maps, the economics."""
    r = cl.get("/api/v1/subsurface/export", params={"pid": pid, "fmt": "glb"})
    from subsurface import gltf as GL

    gdoc, gbin = GL.read_glb(r.content)
    wn = [n["name"] for n in gdoc["nodes"] if n.get("extras", {}).get("class")]
    check(r.status_code == 200 and r.headers["content-type"].startswith("model/gltf-binary")
          and len(wn) == len(sc["wells"]) and all(wellid.api10(n) for n in wn)
          and all(v["byteOffset"] + v["byteLength"] <= len(gbin) for v in gdoc["bufferViews"])
          and "metres" in gdoc["asset"]["extras"]["units"],
          f"the scene as binary glTF: {len(wn)} wells named by API number only, in metres, its chunks in order")
    r = cl.get("/api/v1/subsurface/county", params={"pid": pid})
    j = r.json()
    check(r.status_code == 200 and j["county"] == "Martin" and j["bores"] > 10000
          and j["frame"]["lat0"] == sc["frame"]["lat0"], "the county overview in the scene's own frame")
    r = cl.post("/api/v1/subsurface/inventory", json={"pid": pid, "unit": "Strawn", "spacing_ft": 880})
    j = r.json()
    check(r.status_code == 200 and j["corridors"] and j["inputs"]["sources"]["spacing_ft"] == "stated",
          "the corridors route on a stated spacing")
    r = cl.post("/api/v1/subsurface/inventory", json={"pid": pid, "unit": "Strawn", "spacing_ft": 880, "format": "md"})
    check(r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
          and "research only" in r.text, "the research report as Markdown")
    check(cl.post("/api/v1/subsurface/inventory", json={"pid": pid, "unit": "Nowhere"}).status_code == 422,
          "an unmapped unit is refused")
    r = cl.get("/api/v1/subsurface/basin", params={"pid": pid})
    j = r.json()
    check(r.status_code == 200 and j["tiles"][0]["code"] == "317" and j["budget_segments"] > 0,
          "the basin's tiles round the property, nearest first, with the drawing budget")
    r = cl.get("/api/v1/subsurface/county", params={"pid": pid, "code": "227"})
    j = r.json()
    check(r.status_code == 200 and j["county"] == "Howard" and j["frame"]["lat0"] == sc["frame"]["lat0"]
          and j["bores"] > 10000, "a neighbouring county's tile in the property scene's own frame")
    check(cl.get("/api/v1/subsurface/county", params={"pid": pid, "code": "001"}).status_code == 422
          and cl.get("/api/v1/subsurface/basin", params={"pid": pid, "miles": 500}).status_code == 422,
          "a county beyond the basin's reach, and a basin wider than it, are refused")
    r = cl.get("/api/v1/subsurface/formations/map", params={"pid": pid, "kind": "isopach", "unit": "Dean"})
    j = r.json()
    check(r.status_code == 200 and j["lower"] and j["contours"]["lines"] and j["stats"]["crossed_nodes"] is not None
          and all(p["unit"] in ("Dean", j["lower"]) for p in j["picks"]),
          "an isopach map from the Dean top to the next mapped top, with contours and both units' picks")
    r = cl.get("/api/v1/subsurface/formations/map", params={"pid": pid, "kind": "isopach", "unit": "Wolfcamp",
                                                            "lower": "Dean"})
    check(r.status_code == 422, "an isopach to a shallower unit is refused")
    r = cl.get("/api/v1/subsurface/formations/map", params={"pid": pid, "kind": "coverage", "unit": "Wolfcamp"})
    check(r.status_code == 200 and r.json()["stats"]["distance_ft"]["max"] > 0, "a coverage map")
    _eapi = next(w["api"] for w in sc["wells"]
                 if ((w.get("production") or {}).get("monthly") or {}).get("basis") == "well"
                 and (((w.get("production") or {}).get("monthly") or {}).get("decline") or {}).get("quality")
                 in ("good", "fair")
                 and (((w.get("production") or {}).get("monthly") or {}).get("decline") or {}).get("months_forecast"))
    r = cl.post("/api/v1/subsurface/economics/well", json={"pid": pid, "api": _eapi,
                                                           "inputs": {"oil_price_usd_bbl": 65}})
    j = r.json()
    check(r.status_code == 200 and j["scenarios"]["base"]["months"] > 0
          and {x["input"]: x["source"] for x in j["inputs"]}["oil_price_usd_bbl"] == "stated",
          "a real well's economics on a stated price, the other inputs said as examples")
    r = cl.post("/api/v1/subsurface/economics/well", json={"pid": pid, "api": _eapi, "interest": "royalty"})
    check(r.status_code == 422 and "never assumed" in r.json()["detail"],
          "the route refuses a royalty without a decimal")
    r = cl.post("/api/v1/subsurface/economics/typecurve",
                json={"pid": pid, "lateral_ft": 10000, "inputs": {"capex_usd": 7.5e6}})
    j = r.json()
    check(r.status_code == 200 and j["scenarios"]["base"]["irr"] is not None and j["volumes"]["bores"] >= 5,
          "a new well on the area's type curve, with a stated development cost")
    r = cl.post("/api/v1/subsurface/economics/water",
                json={"pid": pid, "demand": {"from": "permits"}, "inputs": {"supply_bpd": 5000}})
    j = r.json()
    check(r.status_code == 200 and set(j["cases"]) == {"low", "base", "high"}
          and j["cases"]["low"]["demand_bbl"] <= j["cases"]["high"]["demand_bbl"],
          "a water scenario on the permits' demand: three cases")
    r = cl.post("/api/v1/subsurface/economics/water", json={"pid": pid, "demand": {"from": "wishes"}})
    check(r.status_code == 422, "an unknown demand source is refused")


# ------------------------------------------------------------------------------------------------------- API --
print("the API")
from subsurface import flags as FL  # noqa: E402

check(
    not FL.enabled({}) and FL.enabled({"ACRE_SUBSURFACE": "on"}) and FL.brand({})["name"] == "Renovo Subsurface",
    "the module is off unless switched on; the brand is configurable",
)
check(
    FL.plan_allowed("pro", {}) and not FL.plan_allowed("basic", {"SUBSURFACE_PLANS": "pro,enterprise"}),
    "plans can limit the module",
)
try:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from subsurface import api as API

    app = FastAPI()
    API.bind(current=lambda req: {"workspace": {"plan": "pro"}, "id": 1})
    app.include_router(API.router)
    cl = TestClient(app)
    r = cl.get("/api/v1/subsurface/health")
    check(r.status_code == 200 and r.json()["flags"]["brand"]["name"], "health answers")
    r = cl.get("/api/v1/subsurface/scene", params={"pid": "tx:48317:a999:bZ:s1"})
    check(r.status_code == 404, "an unknown property is a 404, with its reason")
    r = cl.get("/api/v1/subsurface/scene", params={"pid": "not-a-pid"})
    check(r.status_code == 422, "a malformed property id is refused")
    r = cl.get("/api/v1/subsurface/scene/point", params={"lat": 40.0, "lon": -100.0})
    check(r.status_code == 422, "a point outside Texas is refused")
    r = cl.get("/api/v1/subsurface/water/demand", params={"pid": "tx:48317:a346:bB:s70", "lateral_ft": 10000})
    check(r.status_code == 200 and r.json()["intensity"]["n"] > 5, "water demand from the area's disclosures")
    pid = "tx:48317:a346:bB:s70"
    hz = next(w for w in sc["wells"] if ((w.get("production") or {}).get("monthly") or {}).get("decline")
              and w["horizontal"])
    r = cl.get("/api/v1/subsurface/production", params={"pid": pid, "api": hz["api"]})
    j = r.json()
    check(r.status_code == 200 and j["state"] == "reported" and j["fit"]["state"] == "fitted"
          and len(j["curves"]["modified_hyperbolic"]) > 12, "a well's months, figures and fitted curves")
    r = cl.get("/api/v1/subsurface/production/compare", params={"pid": pid, "by": "nonsense"})
    check(r.status_code == 422, "an unknown grouping is refused")
    r = cl.get("/api/v1/subsurface/production/typecurve", params={"pid": pid, "months": 500})
    check(r.status_code == 422, "a type curve past ten years is refused")
    r = cl.get("/api/v1/subsurface/report", params={"pid": pid, "fmt": "pdf"})
    check(r.status_code == 501, "a PDF without a headless browser on the host is refused, with the way round it")
    r = cl.get("/api/v1/subsurface/export", params={"pid": pid, "fmt": "xlsx"})
    check(r.status_code == 200 and r.content[:2] == b"PK", "the workbook export")
    _api_extra(cl, pid, sc)
    r = cl.get("/api/v1/subsurface/operators", params={"pid": pid})
    check(r.status_code == 200 and r.json()["operators"], "the operators by number")
    r = cl.get("/api/v1/subsurface/production/area", params={"pid": pid})
    check(r.status_code == 200 and r.json()["wells"], "every well's months, compactly")
    r = cl.post("/api/v1/subsurface/screen/parse", json={"q": "plugged vertical wells"})
    check(r.json()["filters"] == {"horizontal": False, "status": "plugged"}, "the parse route returns filters only")
    API.bind(current=lambda req: {"workspace": {"plan": "basic"}, "id": 1})
    os.environ["SUBSURFACE_PLANS"] = "pro"
    check(cl.get("/api/v1/subsurface/health").status_code == 403, "a plan without the module is refused")
    del os.environ["SUBSURFACE_PLANS"]
except Exception as exc:  # noqa: BLE001
    check(False, f"the API answers ({type(exc).__name__}: {exc})")

print(f"\n{_n - len(_fails)} of {_n} checks passed")
if _fails:
    print(f"{len(_fails)} FAILED")
    sys.exit(1)
