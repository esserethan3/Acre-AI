"""A well's path under ground, built from what its records state, with the estimated parts named.

No directional survey is held for any well on this machine (quality.py), so a path is one of these constructions:

HORIZONTAL (class B). The records give the surface location, the bottom-hole spot, a true vertical depth (the
FracFocus disclosure's TVD, else the Full Wellbore file's total depth, which for a horizontal is a vertical depth) and
the measured depth of the first perforation. The hole is drawn straight down from the surface location to a kickoff,
round one circular build curve to horizontal at that vertical depth, and along a straight lateral at that depth to the
bottom-hole spot. The curve's radius is solved from the records where they fit one curve:

    first perforation MD = kickoff depth + (pi / 2) R   and   TVD = kickoff depth + R
    so  R = (MD - TVD) / (pi / 2 - 1)

and is otherwise a nominal 10 degrees per 100 ft (R = 573 ft), said so. Estimated: the kickoff, the curve, the
lateral's straightness and its constant depth. Recorded: the two locations, the depths, the perforated interval.
The construction is checked against the records it did not use: the measured depth it reaches at the bottom-hole
spot against the deepest casing shoe, and its lateral against the perforated length.

VERTICAL (class B). A hole whose bottom-hole spot lies within 200 ft of its surface location, or that has none: drawn
straight down to its total depth. A vertical hole drifts a little; its inclination report (W-12) is not held.

DEVIATED (class B). A hole that is neither: drawn straight from its surface location to its bottom-hole spot at its
total depth, the real shape between not being held.

PLANNED (class D). A permit with no completion on file: its surface and bottom-hole locations at its permitted depth,
drawn apart from drilled holes.

LIMITED (class C). A hole without the depth to draw it: its locations only.

Depths are measured from the filing's elevation point (ground, kelly bushing, derrick floor or rotary table, as the
filing says); an elevation is feet above mean sea level. Where a well's filing gives no elevation, the scene's
ground level is used and that is said.
"""

from __future__ import annotations

import math

from . import geodesy, mincurve as mc, units

NOMINAL_DLS = 10.0  # degrees per 100 ft, the build drawn when the records do not fix the curve
R_NOMINAL = 18000.0 / (math.pi * NOMINAL_DLS)
R_MIN, R_MAX = 200.0, 2000.0  # a solved radius outside these (28.6 and 2.9 degrees per 100 ft) is not used
VERTICAL_FT = 200.0  # a bottom-hole spot this close to the surface location: a vertical hole
CURVE_STEP_DEG = 5.0


ELEV_TOLERANCE_FT = 300.0  # a filed elevation this far from the area's filed ground level is not used


def _elev(r: dict, default_ground: float | None) -> tuple[float | None, str, list[str]]:
    notes = []
    e = r.get("elev")
    if isinstance(e, list) and e and isinstance(e[0], (int, float)):
        code = str(e[1] or "").upper() if len(e) > 1 else ""
        point = {
            "GR": "ground",
            "GL": "ground",
            "KB": "kelly bushing",
            "DF": "derrick floor",
            "RT": "rotary table",
        }.get(code, code or "unstated point")
        if default_ground is not None and abs(float(e[0]) - default_ground) > ELEV_TOLERANCE_FT:
            notes.append(
                f"the filed elevation, {e[0]:,.0f} ft at the {point}, lies {abs(e[0] - default_ground):,.0f} ft "
                f"from the area's filed ground level ({default_ground:,.0f} ft), more than a drilling floor "
                f"stands: taken as a filing error, and the area's ground level is used"
            )
            return default_ground, "area ground level (the filed elevation set aside)", notes
        if point != "ground":
            notes.append(f"depths are taken from the filing's elevation point, the {point}, at {e[0]:,.0f} ft")
        else:
            notes.append(
                f"depths are taken from ground level, {e[0]:,.0f} ft, the filing's elevation point; a log's "
                f"depths are often from the kelly bushing, 15 to 30 ft higher"
            )
        return float(e[0]), point, notes
    if default_ground is not None:
        notes.append(
            f"no elevation is filed for this hole: the scene's ground level, {default_ground:,.0f} ft, is used"
        )
        return default_ground, "scene ground level (assumed)", notes
    return None, "none", ["no elevation is filed and none is assumed: depths cannot be placed against sea level"]


def _deepest_casing(r: dict) -> float | None:
    ds = [
        c[2] for c in (r.get("casing") or []) if isinstance(c, list) and len(c) > 2 and isinstance(c[2], (int, float))
    ]
    return float(max(ds)) if ds else None


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v)) else None


def drilled(r: dict) -> bool:
    """Whether the records say the hole was drilled: a completion, a drilling completion, a total depth, production,
    or a plugging record."""
    return bool(
        r.get("compl")
        or r.get("drl_compl")
        or r.get("orig_compl")
        or _num(r.get("td"))
        or r.get("production")
        or r.get("plugs")
    )


def build(r: dict, frame: geodesy.Frame, default_ground: float | None = None) -> dict:
    """The well's geometry in the scene's frame: class, path, perforations, checks, assumptions and limitations."""
    lat, lon = _num(r.get("lat")), _num(r.get("lon"))
    blat, blon = _num(r.get("blat")), _num(r.get("blon"))
    out: dict = {
        "class": "C",
        "construction": "locations",
        "path": [],
        "md": [],
        "tvd": [],
        "segments": [],
        "perforations": [],
        "checks": [],
        "assumptions": [],
        "limitations": [],
        "derived": {},
    }
    if lat is None or lon is None:
        if blat is None or blon is None:
            out["limitations"].append("no location is held for this hole")
            return out
        lat, lon = blat, blon
        out["assumptions"].append("only a bottom-hole spot is held; the hole is placed there")
    ref, point, notes = _elev(r, default_ground)
    out["assumptions"] += notes
    out["depth_reference"] = {"elevation_ft": ref, "point": point}
    sx, sy = frame.to_local(lon, lat)
    out["surface"] = {"lon": lon, "lat": lat, "x": sx, "y": sy, "z": ref}
    bxy = frame.to_local(blon, blat) if blat is not None and blon is not None else None
    if bxy:
        out["bottom"] = {"lon": blon, "lat": blat, "x": bxy[0], "y": bxy[1]}
    disp = math.hypot(bxy[0] - sx, bxy[1] - sy) if bxy else 0.0
    out["derived"]["displacement_model_ft"] = round(disp, 1) if bxy else None
    out["derived"]["displacement_recorded_ft"] = _num(r.get("displacement_ft"))
    td = _num(r.get("td"))
    is_drilled = drilled(r)
    permit = r.get("hz_permit") if isinstance(r.get("hz_permit"), dict) else None
    if ref is None:
        out["limitations"].append("without an elevation the path cannot be placed in depth; locations only")
        return out

    if not is_drilled:
        ptd = _num((permit or {}).get("permitted_td"))
        out["class"] = "D"
        out["construction"] = "permit"
        out["limitations"].append(
            "no completion, total depth or production is on file: drawn as permitted, not as drilled"
        )
        if ptd and bxy and r.get("horizontal"):
            _horizontal(out, frame, (sx, sy), bxy, ref, ptd, None, None, None, planned=True)
        elif ptd:
            _straight(out, (sx, sy), bxy or (sx, sy), ref, ptd, "permitted depth, drawn straight")
        return out

    if r.get("horizontal") and bxy and disp >= VERTICAL_FT:
        frac: dict = r.get("frac") if isinstance(r.get("frac"), dict) else {}  # type: ignore[assignment]
        ftvd = _num(frac.get("tvd"))
        heel = _num(r.get("perf_top"))
        cands = []
        for v, src in (
            (ftvd, "the FracFocus disclosure's true vertical depth"),
            (td, "the Full Wellbore file's total depth, a vertical depth for a horizontal hole"),
        ):
            if v is None or v <= 0:
                continue
            if heel and v > heel:
                # a vertical depth deeper than the measured depth of the first perforation, which lies below it on the
                # hole, cannot be: the record is set aside and said so
                out["checks"].append(
                    {
                        "what": "a vertical depth that cannot be: deeper than the first perforation's measured depth",
                        "reported_tvd_ft": v,
                        "first_perforation_md_ft": heel,
                        "record": src,
                    }
                )
                continue
            cands.append((v, src))
        if not cands:
            out["limitations"].append(
                "no usable true vertical depth is held for this horizontal hole: locations only"
            )
            return out
        tvd_land, tvd_src = cands[0]
        if ftvd and td and abs(ftvd - td) > 0:
            out["checks"].append(
                {
                    "what": "true vertical depth, two records",
                    "fracfocus_tvd_ft": ftvd,
                    "full_wellbore_td_ft": td,
                    "difference_ft": round(ftvd - td, 1),
                }
            )
        if len(cands) == 2 and abs(cands[0][0] - cands[1][0]) > 300:
            out["derived"]["tvd_conflict_ft"] = round(abs(cands[0][0] - cands[1][0]), 1)
            out["limitations"].append(
                f"the well's two vertical-depth records disagree by {abs(cands[0][0] - cands[1][0]):,.0f}"
                f" ft: its depth, and the bench it lands in, are uncertain by as much"
            )
        out["class"] = "B"
        out["construction"] = "horizontal: vertical, one build curve, straight lateral at constant depth"
        out["assumptions"].append(f"the lateral is drawn at {tvd_land:,.0f} ft true vertical depth, {tvd_src}")
        _horizontal(
            out,
            frame,
            (sx, sy),
            bxy,
            ref,
            tvd_land,
            _num(r.get("perf_top")),
            _num(r.get("perf_bottom")),
            _deepest_casing(r),
            planned=False,
            lateral_ft=_num(r.get("lateral_ft")),
        )
        return out

    if td:
        out["class"] = "B"
        if bxy and disp >= VERTICAL_FT:
            out["construction"] = "deviated: straight from the surface location to the bottom-hole spot"
            out["limitations"].append(
                "the hole's real shape between its surface location and its bottom-hole spot is not held"
            )
            _straight(out, (sx, sy), bxy, ref, td, "straight line to the bottom-hole spot at total depth")
        else:
            out["construction"] = "vertical: straight down to total depth"
            out["assumptions"].append(
                "drawn straight down: a vertical hole drifts, and its inclination report is not held"
            )
            _straight(out, (sx, sy), (sx, sy), ref, td, "vertical to total depth")
        _perfs_straight(out, _num(r.get("perf_top")), _num(r.get("perf_bottom")))
        return out
    out["limitations"].append("no total depth is held: locations only")
    return out


def _straight(out: dict, a: tuple[float, float], b: tuple[float, float], ref: float, tvd: float, basis: str) -> None:
    md = math.sqrt(tvd * tvd + (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2)
    out["path"] = [[a[0], a[1], ref], [b[0], b[1], ref - tvd]]
    out["md"] = [0.0, md]
    out["tvd"] = [0.0, tvd]
    out["segments"] = [{"from_md": 0.0, "to_md": md, "basis": basis, "estimated": basis != "vertical to total depth"}]
    out["derived"].update({"total_md_model_ft": round(md, 1), "tvd_ft": tvd})


def _perfs_straight(out: dict, top: float | None, bottom: float | None) -> None:
    if top is None or bottom is None or not out["path"] or bottom <= top:
        return
    (x0, y0, z0), (x1, y1, z1) = out["path"][0], out["path"][-1]
    L = out["md"][-1]
    if L <= 0:
        return

    def at(md):
        f = max(0.0, min(1.0, md / L))
        return [x0 + f * (x1 - x0), y0 + f * (y1 - y0), z0 + f * (z1 - z0)]

    if bottom > L * 1.02:
        out["checks"].append(
            {"what": "perforations past the drawn hole", "perf_bottom_md_ft": bottom, "drawn_md_ft": round(L, 1)}
        )
    out["perforations"].append(
        {
            "md_top": top,
            "md_bottom": bottom,
            "path": [at(top), at(bottom)],
            "basis": "the completion's gross perforated interval, placed by measured depth",
        }
    )


def _horizontal(
    out: dict,
    frame,
    s: tuple[float, float],
    b: tuple[float, float],
    ref: float,
    tvd: float,
    md_heel: float | None,
    md_perf_bottom: float | None,
    md_casing: float | None,
    planned: bool,
    lateral_ft: float | None = None,
) -> None:
    azi_grid = units.wrap360(math.degrees(math.atan2(b[0] - s[0], b[1] - s[1])))
    R, how = R_NOMINAL, f"a nominal {NOMINAL_DLS:g} degrees per 100 ft build"
    if md_heel and md_heel > tvd:
        solved = (md_heel - tvd) / (math.pi / 2.0 - 1.0)
        if R_MIN <= solved <= R_MAX:
            R, how = (
                solved,
                (
                    f"solved from the first perforation's measured depth ({md_heel:,.0f} ft) and the true "
                    f"vertical depth: radius {solved:,.0f} ft, {18000.0 / (math.pi * solved):.1f} degrees "
                    f"per 100 ft"
                ),
            )
        else:
            how += (
                f" (the records' first perforation at {md_heel:,.0f} ft MD and {tvd:,.0f} ft TVD would need a "
                f"{solved:,.0f} ft radius, outside {R_MIN:,.0f}-{R_MAX:,.0f} ft)"
            )
    kop = tvd - R
    if kop <= 0:
        R, kop = tvd * 0.5, tvd * 0.5
        how += "; shortened to half the depth, the depth being too shallow for the curve"
    # the curve by minimum curvature through three model control points (not survey stations), sampled along its arc
    ctrl = [
        mc.Station(0.0, 0.0, azi_grid),
        mc.Station(kop, 0.0, azi_grid),
        mc.Station(kop + math.pi / 2.0 * R, 90.0, azi_grid),
    ]
    traj = mc.compute(ctrl)
    heel_md = kop + math.pi / 2.0 * R
    pts = []
    mds = [0.0, kop] + [kop + R * math.radians(a) for a in _frange(CURVE_STEP_DEG, 90.0, CURVE_STEP_DEG)]
    for md in mds:
        p = mc.at_md(traj, md)
        if p:
            pts.append((md, p))
    hx, hy = s[0] + pts[-1][1].east, s[1] + pts[-1][1].north
    lat_len = math.hypot(b[0] - hx, b[1] - hy)
    toe_md = heel_md + lat_len
    path = [[s[0] + p.east, s[1] + p.north, ref - p.tvd] for _, p in pts] + [[b[0], b[1], ref - tvd]]
    out["path"], out["md"], out["tvd"] = path, [m for m, _ in pts] + [toe_md], [p.tvd for _, p in pts] + [tvd]
    est = "estimated" if not planned else "planned"
    out["segments"] = [
        {
            "from_md": 0.0,
            "to_md": kop,
            "basis": "straight down from the surface location to the kickoff",
            "estimated": True,
        },
        {"from_md": kop, "to_md": heel_md, "basis": f"build curve, {how}", "estimated": True},
        {
            "from_md": heel_md,
            "to_md": toe_md,
            "basis": "straight lateral at constant depth to the bottom-hole spot "
            "(the spot is recorded; the line to it is " + est + ")",
            "estimated": True,
        },
    ]
    out["derived"].update(
        {
            "azimuth_true_deg": round(units.wrap360(azi_grid + frame.convergence(*frame.to_geo(*s))), 2),
            "kickoff_tvd_ft": round(kop, 1),
            "build_radius_ft": round(R, 1),
            "build_dls_deg_per_100ft": round(18000.0 / (math.pi * R), 2),
            "landing_tvd_ft": tvd,
            "heel_md_model_ft": round(heel_md, 1),
            "toe_md_model_ft": round(toe_md, 1),
            "lateral_horizontal_model_ft": round(lat_len, 1),
            "build": how,
        }
    )
    out["heel"] = {"x": hx, "y": hy, "z": ref - tvd, "md": round(heel_md, 1)}
    out["toe"] = {"x": b[0], "y": b[1], "z": ref - tvd, "md": round(toe_md, 1)}
    if planned:
        return
    if md_casing:
        out["checks"].append(
            {
                "what": "measured depth at the bottom-hole spot: construction against the deepest casing shoe",
                "model_ft": round(toe_md, 1),
                "casing_shoe_ft": md_casing,
                "difference_ft": round(toe_md - md_casing, 1),
            }
        )
    if lateral_ft:
        out["checks"].append(
            {
                "what": "lateral: constructed length against the perforated length on file",
                "model_ft": round(lat_len, 1),
                "perforated_ft": lateral_ft,
                "difference_ft": round(lat_len - lateral_ft, 1),
            }
        )
    if md_heel and md_perf_bottom and md_perf_bottom > md_heel:

        def at(md):
            if md <= heel_md:
                p = mc.at_md(traj, max(0.0, md))
                return [s[0] + p.east, s[1] + p.north, ref - p.tvd] if p else path[-2]
            f = 0.0 if lat_len <= 0 else min(1.0, (md - heel_md) / lat_len)
            return [hx + f * (b[0] - hx), hy + f * (b[1] - hy), ref - tvd]

        top_pt, bot_pt = at(md_heel), at(md_perf_bottom)
        out["perforations"].append(
            {
                "md_top": md_heel,
                "md_bottom": md_perf_bottom,
                "path": [top_pt, bot_pt],
                "basis": "the completion's gross perforated interval, placed on the constructed "
                "path by measured depth",
            }
        )
        if md_perf_bottom > toe_md * 1.02:
            out["checks"].append(
                {
                    "what": "perforations reach past the constructed hole",
                    "perf_bottom_md_ft": md_perf_bottom,
                    "model_toe_md_ft": round(toe_md, 1),
                }
            )


def _frange(a: float, b: float, step: float) -> list[float]:
    out, v = [], a
    while v < b - 1e-9:
        out.append(v)
        v += step
    out.append(b)
    return out
