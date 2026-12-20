"""Formations as operators filed them: the names, the crosswalk to one framework, the picks and the surfaces.

WHERE THE PICKS COME FROM. Each completion filing (W-2, G-1) carries a formation record: the formations the hole
passed and the depth of each top, as the operator wrote them, which the Full Wellbore file keeps and the wells store
holds as "forms" (data/oil/wells.meta.json, rules.forms). They are the operator's tops, not a geologist's log picks:
names vary ("SPRABERRY", "SPRAYBERRY", "LOWER SPRABERRY"), some are a field's name rather than a formation's, and a
depth is as filed. On the current W-2 the depth column is a true vertical depth; an older filing's is a depth that, in a
vertical hole, is the same thing. A pick is placed against sea level from the filing's elevation point; where the
depths were measured from the kelly bushing and the elevation is the ground's, a top sits 15 to 30 ft too deep.

THE CROSSWALK. A filed name is read into one canonical unit by the patterns below, Midland Basin first, with the
Delaware Basin's own names kept as theirs: a Delaware "Wolfcamp A" is not assumed to be the Midland one, and the
two basins' units are never merged. A name no pattern reads stays unread and is counted, never guessed.

SURFACES. A unit's top is interpolated only from its own picks, only where there are enough of them, only inside the
picks' convex hull (no extrapolation), and each surface carries its leave-one-out cross-validation error: the error
of predicting every pick from the others. Inverse distance weighting is the default because it never overshoots its
data; a linear TIN is offered beside it. Kriging is not offered: a variogram fitted to a few dozen operator tops would
claim a precision they do not have. Faults are not modelled; none is mapped in the held data, and a surface that
crosses one is wrong there, which its cross-validation error will show only where picks straddle it.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

# (canonical unit, basin, pattern on the upper-cased filed name). Order matters: the first match wins, so the more
# specific names come first. Basins: "midland" (Midland Basin and Central Basin Platform names), "delaware", "both".
CROSSWALK: list[tuple[str, str, str]] = [
    ("Ogallala", "both", r"\bOGALLALA\b"),
    ("Dockum (Santa Rosa)", "both", r"\b(DOCKUM|SANTA ROSA)\b"),
    ("Rustler", "both", r"\bRUSTLER\b"),
    ("Salado", "both", r"\b(SALADO|SALT)\b"),
    ("Tansill", "both", r"\bTANSIL+\b"),
    ("Yates", "both", r"\bYATES\b"),
    ("Seven Rivers", "both", r"\bSEVEN RIVERS?\b|\b7 RIVERS\b"),
    ("Queen", "both", r"\bQUEEN\b"),
    ("Grayburg", "both", r"\bGRAYBURG\b"),
    ("San Andres", "both", r"\bSAN ANDRES\b"),
    ("Glorieta", "both", r"\bGLORIETA\b"),
    ("Upper Clear Fork", "midland", r"\b(UPPER|UP|U)\.? ?CLEAR ?FORK\b"),
    ("Lower Clear Fork", "midland", r"\b(LOWER|LWR|LOW|L)\.? ?CLEAR ?FORK\b"),
    ("Tubb", "midland", r"\bTUBB\b"),
    ("Clear Fork", "midland", r"\bCLEAR ?FORK\b|\bCLEARFORK\b"),
    ("Jo Mill", "midland", r"\bJO ?MILL\b"),
    ("Upper Spraberry", "midland", r"\b(UPPER|UP|U)\.? ?SPRA[Y]?BERRY\b"),
    ("Middle Spraberry", "midland", r"\b(MIDDLE|MID|M)\.? ?SPRA[Y]?BERRY\b"),
    ("Lower Spraberry", "midland", r"\b(LOWER|LWR|LOW|L)\.? ?SPRA[Y]?BERRY\b"),
    ("Spraberry", "midland", r"\bSPRA[Y]?BERRY\b|\bSPRABERRY TREND\b"),
    ("Dean", "midland", r"\bDEAN\b"),
    ("Avalon", "delaware", r"\bAVALON\b"),
    ("First Bone Spring", "delaware", r"\b(1ST|FIRST)\b.*\bBONE SPRINGS?\b"),
    ("Second Bone Spring", "delaware", r"\b(2ND|SECOND)\b.*\bBONE SPRINGS?\b"),
    ("Third Bone Spring", "delaware", r"\b(3RD|THIRD)\b.*\bBONE SPRINGS?\b"),
    ("Bone Spring", "delaware", r"\bBONE SPRINGS?\b"),
    ("Bell Canyon", "delaware", r"\bBELL CANYON\b"),
    ("Cherry Canyon", "delaware", r"\bCHERRY CANYON\b"),
    ("Brushy Canyon", "delaware", r"\bBRUSHY CANYON\b"),
    ("Delaware Mountain Group", "delaware", r"\bDELAWARE\b"),
    ("Wolfcamp A", "both", r"\bWOLFCAMP\b[ -]*\(?A\)?\b|\bWOLFCAMP\b.*\bA\b"),
    ("Wolfcamp B", "both", r"\bWOLFCAMP\b[ -]*\(?B\)?\b|\bWOLFCAMP\b.*\bB\b"),
    ("Wolfcamp C", "both", r"\bWOLFCAMP\b[ -]*\(?C\)?\b|\bWOLFCAMP\b.*\bC\b"),
    ("Wolfcamp D (Cline)", "midland", r"\bCLINE\b|\bWOLFCAMP\b[ -]*\(?D\)?\b"),
    ("Wolfcamp", "both", r"\bWOLFCAMP\b|\bWOLF ?CAMP\b"),
    ("Cisco", "both", r"\bCISCO\b"),
    ("Canyon", "both", r"\bCANYON\b"),
    ("Strawn", "both", r"\bSTRAWN\b"),
    ("Atoka", "both", r"\bATOKA\b"),
    ("Morrow", "both", r"\bMORROW\b"),
    ("Pennsylvanian", "both", r"\bPENN(SYLVANIAN)?\b"),
    ("Barnett", "both", r"\bBARNETT\b"),
    ("Mississippian", "both", r"\bMISS(ISSIPPIAN)?\b"),
    ("Woodford", "both", r"\bWOODFORD\b"),
    ("Devonian", "both", r"\bDEVONIAN\b|\bTHIRTYONE\b"),
    ("Fusselman", "both", r"\bFUSSELMAN\b"),
    ("Silurian", "both", r"\bSILURIAN\b|\bWRISTEN\b"),
    ("Montoya", "both", r"\bMONTOYA\b"),
    ("Simpson", "both", r"\bSIMPSON\b"),
    ("Ellenburger", "both", r"\bELLENBURGER\b"),
]
_COMPILED = [(u, b, re.compile(p)) for u, b, p in CROSSWALK]

# Top to bottom in the Midland Basin; a unit's place decides the bench a landing depth falls in. A Delaware unit has
# its own column and is never placed in this one.
MIDLAND_ORDER = [
    "Ogallala",
    "Dockum (Santa Rosa)",
    "Rustler",
    "Salado",
    "Tansill",
    "Yates",
    "Seven Rivers",
    "Queen",
    "Grayburg",
    "San Andres",
    "Glorieta",
    "Upper Clear Fork",
    "Clear Fork",
    "Tubb",
    "Lower Clear Fork",
    "Spraberry",
    "Upper Spraberry",
    "Middle Spraberry",
    "Jo Mill",
    "Lower Spraberry",
    "Dean",
    "Wolfcamp",
    "Wolfcamp A",
    "Wolfcamp B",
    "Wolfcamp C",
    "Wolfcamp D (Cline)",
    "Cisco",
    "Canyon",
    "Strawn",
    "Atoka",
    "Morrow",
    "Pennsylvanian",
    "Barnett",
    "Mississippian",
    "Woodford",
    "Devonian",
    "Silurian",
    "Fusselman",
    "Montoya",
    "Simpson",
    "Ellenburger",
]
PARENT = {
    "Upper Clear Fork": "Clear Fork",
    "Lower Clear Fork": "Clear Fork",
    "Tubb": "Clear Fork",
    "Upper Spraberry": "Spraberry",
    "Middle Spraberry": "Spraberry",
    "Jo Mill": "Spraberry",
    "Lower Spraberry": "Spraberry",
    "Wolfcamp A": "Wolfcamp",
    "Wolfcamp B": "Wolfcamp",
    "Wolfcamp C": "Wolfcamp",
    "Wolfcamp D (Cline)": "Wolfcamp",
    "First Bone Spring": "Bone Spring",
    "Second Bone Spring": "Bone Spring",
    "Third Bone Spring": "Bone Spring",
    "Avalon": "Bone Spring",
    "Bell Canyon": "Delaware Mountain Group",
    "Cherry Canyon": "Delaware Mountain Group",
    "Brushy Canyon": "Delaware Mountain Group",
}
SYSTEM = {
    **{
        u: "Permian"
        for u in [
            "Rustler",
            "Salado",
            "Tansill",
            "Yates",
            "Seven Rivers",
            "Queen",
            "Grayburg",
            "San Andres",
            "Glorieta",
            "Upper Clear Fork",
            "Clear Fork",
            "Tubb",
            "Lower Clear Fork",
            "Spraberry",
            "Upper Spraberry",
            "Middle Spraberry",
            "Jo Mill",
            "Lower Spraberry",
            "Dean",
            "Wolfcamp",
            "Wolfcamp A",
            "Wolfcamp B",
            "Wolfcamp C",
            "Delaware Mountain Group",
            "Bell Canyon",
            "Cherry Canyon",
            "Brushy Canyon",
            "Bone Spring",
            "Avalon",
            "First Bone Spring",
            "Second Bone Spring",
            "Third Bone Spring",
        ]
    },
    "Wolfcamp D (Cline)": "Pennsylvanian (upper) or Permian (lower), as the operator's usage has it",
    **{u: "Pennsylvanian" for u in ["Cisco", "Canyon", "Strawn", "Atoka", "Morrow", "Pennsylvanian"]},
    **{u: "Mississippian" for u in ["Barnett", "Mississippian"]},
    "Woodford": "Devonian-Mississippian",
    "Devonian": "Devonian",
    "Silurian": "Silurian",
    "Fusselman": "Silurian",
    "Montoya": "Ordovician",
    "Simpson": "Ordovician",
    "Ellenburger": "Ordovician",
    "Ogallala": "Neogene",
    "Dockum (Santa Rosa)": "Triassic",
}
# Colours chosen for legibility on a dark scene, in stratigraphic sequence (warm above, cool below); not a standard.
COLOR = {
    "San Andres": "#c9b458",
    "Glorieta": "#d8c27a",
    "Clear Fork": "#b8925a",
    "Upper Clear Fork": "#c29d63",
    "Lower Clear Fork": "#a8844f",
    "Tubb": "#b08a52",
    "Spraberry": "#d98b4a",
    "Upper Spraberry": "#e09a55",
    "Middle Spraberry": "#c97b3f",
    "Jo Mill": "#e3a868",
    "Lower Spraberry": "#d2753a",
    "Dean": "#b9553f",
    "Wolfcamp": "#7a5fb0",
    "Wolfcamp A": "#8b72c4",
    "Wolfcamp B": "#6c57a8",
    "Wolfcamp C": "#5a4a95",
    "Wolfcamp D (Cline)": "#4b3f80",
    "Strawn": "#3f7fa8",
    "Atoka": "#3a6f96",
    "Pennsylvanian": "#44849e",
    "Mississippian": "#3e8f7d",
    "Woodford": "#2f6f5c",
    "Devonian": "#5d8f4a",
    "Fusselman": "#7a9a48",
    "Ellenburger": "#8fa05a",
    "Yates": "#cfc08a",
    "Seven Rivers": "#c8b884",
    "Queen": "#bfae78",
    "Grayburg": "#c4ab68",
    "Rustler": "#d6c9a0",
    "Salado": "#e6e0cc",
    "Canyon": "#4a90b0",
    "Cisco": "#5598b6",
}


def read_name(name: str | None, basin: str = "midland") -> str | None:
    """The canonical unit a filed formation name reads as in a basin's framework, or None."""
    if not name:
        return None
    n = re.sub(r"\s+", " ", str(name).upper().replace(".", ". ")).strip()
    for unit, b, rx in _COMPILED:
        if b not in (basin, "both"):
            continue
        if rx.search(n):
            return unit
    return None


@dataclass
class Pick:
    api: str
    unit: str
    filed_name_key: str  # a hash of the filed name, never the name: the crosswalk's evidence without its text
    depth_ft: float  # as filed, from the elevation point
    subsea_ft: float | None  # elevation of the top, feet above sea level (negative below)
    x: float
    y: float
    elevation_point: str


def picks(wells: list[dict], frame, basin: str = "midland") -> tuple[list[Pick], dict]:
    """Every formation top the wells' filings give that the crosswalk reads, placed in the frame; and the counts of
    what was read and what was not (names unread are counted, never returned)."""
    import hashlib

    out, read, unread, nodepth = [], 0, 0, 0
    for r in wells:
        forms = r.get("forms") or []
        e = r.get("elev")
        elev = float(e[0]) if isinstance(e, list) and e and isinstance(e[0], (int, float)) else None
        point = (str(e[1]).upper() if isinstance(e, list) and len(e) > 1 and e[1] else "") if elev is not None else ""
        if r.get("lat") is None or r.get("lon") is None:
            continue
        x, y = frame.to_local(r["lon"], r["lat"])
        seen = set()
        for f in forms:
            if not isinstance(f, list) or len(f) < 2:
                continue
            unit = read_name(f[0], basin)
            if unit is None:
                unread += 1
                continue
            if not isinstance(f[1], (int, float)) or f[1] <= 0:
                nodepth += 1
                continue
            read += 1
            if unit in seen:  # one top per unit per hole: the first (shallowest) as filed
                continue
            seen.add(unit)
            key = hashlib.sha256(str(f[0]).encode()).hexdigest()[:12]
            out.append(
                Pick(
                    r["api"],
                    unit,
                    key,
                    float(f[1]),
                    elev - float(f[1]) if elev is not None else None,
                    x,
                    y,
                    point or "unstated",
                )
            )
    return out, {"read": read, "unread_names": unread, "read_without_depth": nodepth}


def _hull(points):
    from scipy.spatial import ConvexHull

    if len(points) < 3:
        return None
    try:
        return ConvexHull(points)
    except Exception:  # noqa: BLE001 — collinear picks have no hull
        return None


def _inside(hull, x, y, tol=1e-9) -> bool:
    return all(eq[0] * x + eq[1] * y + eq[2] <= tol for eq in hull.equations) if hull is not None else False


def idw(xs, ys, zs, x, y, power: float = 2.0) -> float:
    num = den = 0.0
    for xi, yi, zi in zip(xs, ys, zs):
        d2 = (xi - x) ** 2 + (yi - y) ** 2
        if d2 < 1e-6:
            return zi
        w = 1.0 / d2 ** (power / 2.0)
        num += w * zi
        den += w
    return num / den


def cross_validate(xs, ys, zs, method: str = "idw") -> dict:
    """Leave-one-out: predict each pick from the others, inside the others' hull only. Mean absolute error, root mean
    square error, the worst, and how many picks could be tested."""
    errs = []
    for k in range(len(xs)):
        ox = [v for i, v in enumerate(xs) if i != k]
        oy = [v for i, v in enumerate(ys) if i != k]
        oz = [v for i, v in enumerate(zs) if i != k]
        h = _hull(list(zip(ox, oy)))
        if h is None or not _inside(h, xs[k], ys[k]):
            continue
        if method == "tin":
            p = tin_at(ox, oy, oz, xs[k], ys[k])
            if p is None:
                continue
        else:
            p = idw(ox, oy, oz, xs[k], ys[k])
        errs.append(p - zs[k])
    if not errs:
        return {"tested": 0}
    return {
        "tested": len(errs),
        "mae_ft": sum(abs(e) for e in errs) / len(errs),
        "rmse_ft": math.sqrt(sum(e * e for e in errs) / len(errs)),
        "max_ft": max(abs(e) for e in errs),
    }


def tin_at(xs, ys, zs, x, y) -> float | None:
    from scipy.interpolate import LinearNDInterpolator

    f = LinearNDInterpolator(list(zip(xs, ys)), zs)
    v = f(x, y)
    v = float(v) if v is not None else float("nan")
    return None if math.isnan(v) else v


MIN_PICKS = 6


def surface(
    unit: str,
    ps: list[Pick],
    grid_ft: float,
    bounds: tuple[float, float, float, float],
    method: str = "idw",
    outlier_ft: float = 400.0,
) -> dict | None:
    """A unit's top as a grid inside its picks' hull, with its cross-validation, coverage and the picks set aside.
    A pick more than outlier_ft from what its neighbours say (by leave-one-out) is set aside and listed, not used:
    a mistyped depth or a top filed under another unit's name would otherwise bend the whole surface."""
    pp = [p for p in ps if p.unit == unit and p.subsea_ft is not None]
    if len(pp) < MIN_PICKS:
        return None
    xs, ys = [p.x for p in pp], [p.y for p in pp]
    zs: list[float] = [float(p.subsea_ft or 0.0) for p in pp]
    aside = []
    for k in range(len(pp)):
        ox = [v for i, v in enumerate(xs) if i != k]
        oy = [v for i, v in enumerate(ys) if i != k]
        oz = [v for i, v in enumerate(zs) if i != k]
        pred = idw(ox, oy, oz, xs[k], ys[k])
        if abs(pred - zs[k]) > outlier_ft:
            aside.append({"api": pp[k].api, "subsea_ft": zs[k], "neighbours_say_ft": round(pred, 1)})
    keep = [p for p in pp if p.api not in {a["api"] for a in aside}]
    if len(keep) < MIN_PICKS:
        return None
    xs, ys = [p.x for p in keep], [p.y for p in keep]
    zs = [float(p.subsea_ft or 0.0) for p in keep]
    hull = _hull(list(zip(xs, ys)))
    if hull is None:
        return None
    x0, y0, x1, y1 = bounds
    nx, ny = max(2, int((x1 - x0) / grid_ft) + 1), max(2, int((y1 - y0) / grid_ft) + 1)
    tin = None
    if method == "tin":
        from scipy.interpolate import LinearNDInterpolator

        tin = LinearNDInterpolator(list(zip(xs, ys)), zs)
    import numpy as np

    gx, gy = np.meshgrid(x0 + np.arange(nx) * grid_ft, y0 + np.arange(ny) * grid_ft)
    flat = np.column_stack([gx.ravel(), gy.ravel()])
    inside = np.all(flat @ hull.equations[:, :2].T + hull.equations[:, 2] <= 1e-9, axis=1)
    if tin is not None:
        vals = np.asarray(tin(flat[:, 0], flat[:, 1]), dtype=float)
    else:
        px, py, pz = np.asarray(xs), np.asarray(ys), np.asarray(zs)
        d2 = (flat[:, 0:1] - px[None, :]) ** 2 + (flat[:, 1:2] - py[None, :]) ** 2
        exact = d2 < 1e-6
        w = 1.0 / np.maximum(d2, 1e-6)  # power 2: 1 / d^2
        vals = (w @ pz) / w.sum(axis=1)
        hit = exact.any(axis=1)
        vals[hit] = pz[exact[hit].argmax(axis=1)]
    vals[~inside] = np.nan
    grid = [[None if math.isnan(v) else round(float(v), 1) for v in vals[j * nx : (j + 1) * nx]] for j in range(ny)]
    cv = cross_validate(xs, ys, zs, method)
    return {
        "unit": unit,
        "method": method,
        "picks": len(keep),
        "set_aside": aside,
        "grid": {"x0": x0, "y0": y0, "dx": grid_ft, "dy": grid_ft, "nx": nx, "ny": ny, "z": grid},
        "cross_validation": cv,
        "color": COLOR.get(unit, "#8899aa"),
        "system": SYSTEM.get(unit),
        "parent": PARENT.get(unit),
        "subsea_range_ft": [min(zs), max(zs)],
        "hull": [[float(xs[i]), float(ys[i])] for i in hull.vertices],
    }


def surface_at(s: dict, x: float, y: float) -> float | None:
    """A surface's top at a place: bilinear between its four grid nodes; None outside its grid or its picks' hull."""
    g = s["grid"]
    i, j = (x - g["x0"]) / g["dx"], (y - g["y0"]) / g["dy"]
    if i < 0 or j < 0 or i > g["nx"] - 1 or j > g["ny"] - 1:
        return None
    i0, j0 = int(min(g["nx"] - 2, max(0, math.floor(i)))), int(min(g["ny"] - 2, max(0, math.floor(j))))
    fx, fy = i - i0, j - j0
    cs = [g["z"][j0][i0], g["z"][j0][i0 + 1], g["z"][j0 + 1][i0], g["z"][j0 + 1][i0 + 1]]
    if any(c is None for c in cs):
        return None
    return cs[0] * (1 - fx) * (1 - fy) + cs[1] * fx * (1 - fy) + cs[2] * (1 - fx) * fy + cs[3] * fx * fy


def bench_at(
    subsea_ft: float, x: float, y: float, surfaces: dict[str, dict], order: list[str] = MIDLAND_ORDER
) -> dict:
    """The unit a depth falls in at a place, read against the interpolated tops there: the deepest top above the
    depth whose next deeper top lies below it. An inference from the filed tops nearby, never a log pick."""
    tops = []
    for unit, s in surfaces.items():
        z = surface_at(s, x, y)
        if z is not None:
            tops.append((unit, z))
    above = [(u, z) for u, z in tops if z >= subsea_ft]
    below = [(u, z) for u, z in tops if z < subsea_ft]
    if not above:
        return {"unit": None, "why": "no interpolated top lies above this depth here"}
    rank = {u: k for k, u in enumerate(order)}
    above.sort(key=lambda t: (t[1], -rank.get(t[0], 0)))  # the deepest top above
    unit, ztop = above[0]
    nxt = max(below, key=lambda t: t[1]) if below else None
    if nxt is None and ztop - subsea_ft > 500.0:
        return {
            "unit": None,
            "deepest_mapped": unit,
            "below_it_ft": round(ztop - subsea_ft, 1),
            "why": f"{ztop - subsea_ft:,.0f} ft below the deepest top mapped here ({unit}): the unit below it is not "
            f"mapped, so the bench is not read",
        }
    out = {
        "unit": unit,
        "top_subsea_ft": round(ztop, 1),
        "next_unit": nxt[0] if nxt else None,
        "next_top_subsea_ft": round(nxt[1], 1) if nxt else None,
        "below_top_ft": round(ztop - subsea_ft, 1),
        "basis": "the depth against the formation tops filed by nearby wells, interpolated here: an inference, "
        "not a log pick of this well",
    }
    # within a surface's own error of a top, the depth could lie on either side of it: said so, not decided
    err_top = (surfaces[unit].get("cross_validation") or {}).get("mae_ft")
    if err_top is not None and ztop - subsea_ft <= err_top:
        shallower = [(u, z) for u, z in tops if z > ztop]
        alt = min(shallower, key=lambda t: t[1])[0] if shallower else None
        out["near_boundary"] = {
            "with": alt,
            "within_ft": round(err_top, 1),
            "why": f"{ztop - subsea_ft:.0f} ft below the interpolated {unit} top, which predicts "
            f"its own picks to {err_top:.0f} ft on average: the landing may lie at the "
            f"base of the {alt or 'unit above'} instead",
        }
    return out


# ------------------------------------------------------------------------------------------- maps from the surfaces --
# Structure contours, the interval between two tops (isopach), and how far each node is from a pick: drawn from the
# surfaces above, so they carry the surfaces' limits: inside the picks' hull only, no faults, each with its error.
CONTOUR_STEPS = (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000)
_GRID_KEYS = ("x0", "y0", "dx", "dy", "nx", "ny")

# marching squares: corners a (i, j), b (i + 1, j), c (i + 1, j + 1), d (i, j + 1), a bit each when at or above the
# level (a 1, b 2, c 4, d 8); edges 0 a-b, 1 b-c, 2 d-c, 3 a-d. The two saddles (5 and 10) are read by the centre.
_CASES = {1: ((3, 0),), 2: ((0, 1),), 3: ((3, 1),), 4: ((1, 2),), 6: ((0, 2),), 7: ((3, 2),), 8: ((2, 3),),
          9: ((0, 2),), 11: ((1, 2),), 12: ((1, 3),), 13: ((0, 1),), 14: ((3, 0),)}


def contour_interval(lo: float, hi: float, lines: int = 10) -> float:
    """A round interval that draws about `lines` contours over a range."""
    span = max(hi - lo, 1e-9)
    for st in CONTOUR_STEPS:
        if span / st <= lines:
            return float(st)
    return float(CONTOUR_STEPS[-1])


def grid_values(g: dict) -> list[float]:
    return [v for row in g["z"] for v in row if v is not None]


def _edge(g: dict, i: int, j: int, e: int, za, zb, zc, zd, lev: float):
    x0, y0, dx, dy = g["x0"], g["y0"], g["dx"], g["dy"]
    if e == 0:
        t = (lev - za) / (zb - za)
        return ("h", i, j), (x0 + (i + t) * dx, y0 + j * dy)
    if e == 1:
        t = (lev - zb) / (zc - zb)
        return ("v", i + 1, j), (x0 + (i + 1) * dx, y0 + (j + t) * dy)
    if e == 2:
        t = (lev - zd) / (zc - zd)
        return ("h", i, j + 1), (x0 + (i + t) * dx, y0 + (j + 1) * dy)
    t = (lev - za) / (zd - za)
    return ("v", i, j), (x0 + i * dx, y0 + (j + t) * dy)


def _join(segs: list) -> list[list]:
    """Segments sharing a cell edge joined into polylines: open ones from their ends first, then the closed."""
    pts: dict = {}
    adj: dict = {}
    for k1, p1, k2, p2 in segs:
        pts[k1], pts[k2] = p1, p2
        adj.setdefault(k1, []).append(k2)
        adj.setdefault(k2, []).append(k1)
    used: set = set()

    def walk(start):
        path, cur = [start], start
        while True:
            nxt = [n for n in adj[cur] if frozenset((cur, n)) not in used]
            if not nxt:
                return path
            n = nxt[0]
            used.add(frozenset((cur, n)))
            path.append(n)
            cur = n
            if n == start:
                return path

    out = []
    for k in [k for k in adj if len(adj[k]) == 1] + list(adj):
        if any(frozenset((k, n)) not in used for n in adj[k]):
            out.append([[round(pts[p][0], 1), round(pts[p][1], 1)] for p in walk(k)])
    return out


def contour_lines(g: dict, interval: float | None = None, levels: list[float] | None = None) -> dict:
    """Marching squares on a grid ({x0, y0, dx, dy, nx, ny, z[j][i]}, None where there is no surface): for each
    level, the polylines where the grid crosses it. A cell with a missing corner is skipped, so no line is drawn
    where the surface is not; a saddle cell is read by its centre's average."""
    vals = grid_values(g)
    if not vals:
        return {"interval_ft": interval, "lines": []}
    lo, hi = min(vals), max(vals)
    if levels is None:
        interval = interval or contour_interval(lo, hi)
        levels = [k * interval for k in range(math.ceil(lo / interval), math.floor(hi / interval) + 1)]
    z, nx, ny = g["z"], g["nx"], g["ny"]
    lines = []
    for lev in levels:
        segs = []
        for j in range(ny - 1):
            for i in range(nx - 1):
                za, zb, zc, zd = z[j][i], z[j][i + 1], z[j + 1][i + 1], z[j + 1][i]
                if za is None or zb is None or zc is None or zd is None:
                    continue
                case = (za >= lev) | (zb >= lev) << 1 | (zc >= lev) << 2 | (zd >= lev) << 3
                if case in (0, 15):
                    continue
                if case in (5, 10):
                    centre_up = (za + zb + zc + zd) / 4.0 >= lev
                    if case == 5:
                        pairs = ((0, 1), (2, 3)) if centre_up else ((3, 0), (1, 2))
                    else:
                        pairs = ((3, 0), (1, 2)) if centre_up else ((0, 1), (2, 3))
                else:
                    pairs = _CASES[case]
                for e1, e2 in pairs:
                    k1, p1 = _edge(g, i, j, e1, za, zb, zc, zd, lev)
                    k2, p2 = _edge(g, i, j, e2, za, zb, zc, zd, lev)
                    segs.append((k1, p1, k2, p2))
        paths = _join(segs)
        if paths:
            lines.append({"z": lev, "paths": paths})
    return {"interval_ft": interval, "levels": levels, "lines": lines}


def _same_grid(a: dict, b: dict) -> bool:
    return all(a[k] == b[k] for k in _GRID_KEYS)


def isopach(upper: dict, lower: dict) -> dict:
    """The interval from one unit's top down to a deeper unit's top (subsea feet, upper minus lower), where both are
    mapped. Where the two surfaces cross, the thickness would be below nought: that node is left empty and counted,
    since one surface or both is wrong there. Its error is said only as an indication, from the two surfaces'
    cross-validation errors taken as independent."""
    gu, gl = upper["grid"], lower["grid"]
    if not _same_grid(gu, gl):
        raise ValueError("the two surfaces are not on one grid")
    z, vals, crossed = [], [], 0
    for j in range(gu["ny"]):
        row = []
        for i in range(gu["nx"]):
            a, b = gu["z"][j][i], gl["z"][j][i]
            if a is None or b is None:
                row.append(None)
                continue
            t = a - b
            if t < 0:
                crossed += 1
                row.append(None)
                continue
            row.append(round(t, 1))
            vals.append(t)
        z.append(row)
    eu = (upper.get("cross_validation") or {}).get("rmse_ft")
    el = (lower.get("cross_validation") or {}).get("rmse_ft")
    vals.sort()
    return {
        "upper": upper["unit"],
        "lower": lower["unit"],
        "grid": {**{k: gu[k] for k in _GRID_KEYS}, "z": z},
        "nodes": len(vals),
        "crossed_nodes": crossed,
        "thickness_ft": None if not vals else {"min": round(vals[0], 1), "median": round(vals[len(vals) // 2], 1),
                                                "max": round(vals[-1], 1)},
        "error_ft_indication": None if eu is None or el is None else round(math.hypot(eu, el), 1),
        "said_as": f"the interval from the {upper['unit']} top to the {lower['unit']} top, as two surfaces of "
        "operators' filed tops place them: a gross interval, not a net pay or a log-picked thickness",
    }


def coverage(s: dict, used: list[tuple[float, float]]) -> dict:
    """How far each node of a surface is from the nearest pick it rests on, in feet: where the surface is a guess
    between distant wells and where it sits on them."""
    g = s["grid"]
    z = []
    vals = []
    for j in range(g["ny"]):
        row = []
        for i in range(g["nx"]):
            if g["z"][j][i] is None or not used:
                row.append(None)
                continue
            x, y = g["x0"] + i * g["dx"], g["y0"] + j * g["dy"]
            d = min(math.hypot(x - px, y - py) for px, py in used)
            row.append(round(d))
            vals.append(d)
        z.append(row)
    vals.sort()
    return {
        "unit": s["unit"],
        "grid": {**{k: g[k] for k in _GRID_KEYS}, "z": z},
        "distance_ft": None if not vals else {"median": round(vals[len(vals) // 2]), "max": round(vals[-1])},
        "picks": len(used),
        "said_as": "each node's distance to the nearest pick the surface rests on; the farther, the more the surface "
        "there is the interpolation's and the less the wells'",
    }
