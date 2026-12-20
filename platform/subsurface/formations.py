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
