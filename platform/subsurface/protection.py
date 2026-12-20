"""Groundwater protection at each well of a scene, from the Commission's own records, read side by side.

    letters  data/water/protection_depths.json.gz, read by platform/etl/protectiondepths.py: the depth to which
             usable-quality water must be protected at the well (the Groundwater Advisory Unit's letters, the WBFRESH
             rows of the Full Wellbore file: the latest dated letter's, else the deepest), the letters' years and
             whether field rules apply; the latest H-15 test's base of usable water; a plugged bore's latest W-3
    shoes    data/water/surface_casing.json.gz, read by platform/etl/surfacecasing.py: the surface-casing shoe of a
             well completed since 2014, picked by that store's own selection rule
    strings  the wells store's casing rows as filed: size, weight, depth set, stage tool, sacks, hole size and top of
             cement; no string is named surface here where the shoe store holds none

With a shoe and a protection depth both on file, where the depth lies against the shoe under Statewide Rule 13's 200 ft
(16 TAC §3.13(b)(1)(B)(i)): within the 200 ft above the shoe, more than 200 ft above it, or below it, the three classes
of protectiondepths.against_casing. The rule applies to wells spudded on or after January 1, 2014, and the shoe store
holds only wells completed since then, so no older well is read against it. And the vertical distance from the
protection depth down to the top of the completed interval (the shallowest perforation, placed on the well's path by
measured depth) or, for a horizontal well with none on file, its landing as drawn, with the scene's interpolated tops
that lie between: arithmetic on filed and inferred depths.

WHAT IT IS NOT. Filed figures side by side, never a finding about a well (IS_NOT, said with every answer). No operator,
lease or field name is read.
"""

from __future__ import annotations

import functools
import math
import os
import statistics
import sys

from . import formations as F, groundwater as GW, store

HERE = os.path.dirname(os.path.abspath(__file__))
ETL = os.path.join(os.path.dirname(HERE), "etl")
RULE_FT = 200
CLASSES = ("within", "above", "below")
IS_NOT = ("filed figures side by side, never a finding about a well. A protection depth is what the letter of its date "
          "found for that well: not today's determination, which can deepen, not the base of fresh water, not a "
          "measurement of the aquifer. A shoe is the depth its operator reported. Rule 13's 200 ft is read across "
          "figures that can come from different dates, and the district director can approve a deeper shoe: a depth "
          "below the shoe is not a finding that water is unprotected (a deeper string can cover it), nor is a depth "
          "within the 200 ft a finding that it is protected. A W-3 is the operator's report of the plugs set, not a "
          "test of them. The distance from the protection depth to the completed interval is arithmetic on filed and "
          "inferred depths, not a measure of isolation, connection, contamination or well integrity")
CLASS_SAID = {
    "within": "within the 200 ft above the shoe",
    "above": "more than 200 ft above the shoe; the district director can approve a deeper shoe",
    "below": "below the shoe; a deeper string, a later letter or an approval can each bear on it, and only the "
             "well's own records settle which",
}
PLUG_SAID = {0: "the W-3 gives no depth to read its plugs against", 1: "a plug is reported across it",
             2: "plugs are reported above and below it, none across it", 3: "every plug reported lies above it",
             4: "every plug reported lies below it",
             5: "a plug whose depth is not given, or is given out of order, could lie across it",
             6: "it lies below the bore's own total depth on the same W-3"}

NEAR_FT = 5280.0   # the water wells within a mile of a well's surface location
BESIDE_IS_NOT = ("reported depths side by side: a water well's depth is what its driller or TWDB's database reports, a "
                 "shoe what its operator reported; neither is a finding about a well's casing, cement or integrity, "
                 "and a water well nearby is not proof of water there to protect")


def water_wells_from(sc: dict, gw: dict | None) -> list[dict]:
    """The water wells with a reported depth: the drillers' reports in the scene and TWDB's database wells round it."""
    out = []
    for w in (sc.get("water") or {}).get("wells") or []:
        d = w.get("depth_ft")
        if isinstance(d, (int, float)) and d > 0:
            out.append({"source": "drillers' report", "id": w.get("id"), "x": w["x"], "y": w["y"],
                        "depth_ft": float(d)})
    for r in (gw or {}).get("wells") or []:
        d = r.get("depth_ft")
        if isinstance(d, (int, float)) and d > 0:
            out.append({"source": "TWDB GWDB", "id": f"TWDB {r['well']}", "x": r["x"], "y": r["y"],
                        "depth_ft": float(d)})
    return out


def beside(shoe_ft: float, sx: float, sy: float, ww: list[dict], near_ft: float = NEAR_FT) -> dict:
    """The deepest water well within near_ft of a surface location, and how far the shoe lies below its reported depth
    (negative where the water well's depth reaches below the shoe)."""
    near = [(math.hypot(w["x"] - sx, w["y"] - sy), w) for w in ww]
    near = [(d, w) for d, w in near if d <= near_ft]
    if not near:
        return {"within_ft": near_ft, "count": 0}
    d, w = max(near, key=lambda t: (t[1]["depth_ft"], -t[0]))
    return {"within_ft": near_ft, "count": len(near),
            "deepest": {"source": w["source"], "id": w["id"], "depth_ft": round(w["depth_ft"]),
                        "distance_ft": round(d)},
            "shoe_below_it_ft": round(shoe_ft - w["depth_ft"])}


def _etl():
    if ETL not in sys.path:
        sys.path.append(ETL)
    import protectiondepths as PD
    import surfacecasing as CS

    return PD, CS


@functools.lru_cache(maxsize=1)
def _shoe_index() -> dict:
    """{api as an integer: (shoe ft, completion year)} from the shoe store; {} without it."""
    _PD, CS = _etl()
    _m, c = CS._load()
    if not c or not len(c.get("api", [])):
        return {}
    return {int(a): (int(s), int(y)) for a, s, y in zip(c["api"].tolist(), c["shoe"].tolist(), c["year"].tolist())}


def _letters(api_ints: list[int]) -> dict:
    """{api: (depth ft, [first year, last year] or None, field rules)} for those the letters store holds."""
    PD, _CS = _etl()
    _m, c = PD._load()
    if not c or not len(c.get("api", [])):
        return {}
    import numpy as np

    a = np.asarray(api_ints, dtype=np.int64)
    at = np.clip(np.searchsorted(c["api"], a), 0, len(c["api"]) - 1)
    out = {}
    for x, i in zip(a.tolist(), at.tolist()):
        if int(c["api"][i]) == x and int(c["depth"][i]) > 0:
            y0, y1 = int(c["y0"][i]), int(c["y1"][i])
            out[x] = (int(c["depth"][i]), [y0, y1] if y0 > 0 else None, bool(c["rules"][i]))
    return out


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip().replace(",", "")
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f == int(f) else f


def strings(rec: dict | None) -> list[dict]:
    """The wells store's casing rows for one well, as filed, shallowest first; [] where it holds none."""
    out = []
    for r in (rec or {}).get("casing") or []:
        size, wt, dep, tool, sacks, hole, toc = (list(r) + [None] * 7)[:7]
        out.append({"size_in": _num(size), "weight_lb_ft": _num(wt), "depth_ft": _num(dep),
                    "stage_tool_ft": _num(tool), "sacks": _num(sacks), "hole_in": _num(hole),
                    "cement_top_ft": _num(toc)})
    out.sort(key=lambda s: (s["depth_ft"] is None, s["depth_ft"] or 0))
    return out


def against(depth_ft: int, shoe_ft: int) -> dict:
    """Where a protection depth lies against a shoe, in protectiondepths.against_casing's three classes."""
    diff = shoe_ft - depth_ft
    cls = "below" if depth_ft > shoe_ft else "within" if depth_ft >= shoe_ft - RULE_FT else "above"
    if diff == 0:
        said = "the protection depth on file lies at the shoe on file"
    elif diff > 0:
        said = f"the protection depth on file lies {diff:,} ft above the shoe on file, {CLASS_SAID[cls]}"
    else:
        said = f"the protection depth on file lies {-diff:,} ft below the shoe on file, {CLASS_SAID[cls]}"
    return {"class": cls, "shoe_below_depth_ft": diff, "said": said}


def _dates_note(years: list | None, completed: int | None) -> str | None:
    if not completed:
        return None
    if not years:
        return "the letters on file carry no date, so which was in force at drilling is not read"
    if years[0] > completed:
        return (f"every letter on file is dated after the well's completion year ({completed}): the depth in force at "
                "drilling is not on file here")
    if years[1] > completed:
        return (f"the latest letter on file ({years[1]}) is dated after the well's completion year ({completed}): "
                "the depth read here is that letter's, not necessarily the one in force at drilling")
    return None


def _tvd_at_md(w: dict, md: float) -> float | None:
    """True vertical depth below the well's own ground at a measured depth, on the scene's path; None off it."""
    mds, path, surf = w.get("md") or [], w.get("path") or [], w.get("surface") or {}
    if not mds or len(mds) != len(path) or surf.get("z") is None or md < mds[0] or md > mds[-1]:
        return None
    for k in range(1, len(mds)):
        if md <= mds[k]:
            span = mds[k] - mds[k - 1]
            f = 0.0 if span <= 0 else (md - mds[k - 1]) / span
            z = path[k - 1][2] + f * (path[k][2] - path[k - 1][2])
            return float(surf["z"]) - z
    return None


def _interval_top(w: dict) -> tuple[float, str, str] | None:
    """(TVD ft, what it is, how it is placed) of the top of the completed interval, else a horizontal's landing."""
    perfs = [p.get("md_top") for p in w.get("perforations") or [] if p.get("md_top") is not None]
    if perfs:
        tvd = _tvd_at_md(w, min(perfs))
        if tvd is not None:
            return tvd, "the shallowest perforation", "placed on the path by its measured depth"
    heel, surf = w.get("heel") or {}, w.get("surface") or {}
    if w.get("horizontal") and heel.get("z") is not None and surf.get("z") is not None:
        how = "estimated: no completion is on file" if w.get("class") == "D" else "as the scene draws it"
        return float(surf["z"]) - float(heel["z"]), "the landing", how
    return None


def _between(w: dict, surfaces: dict | None, z_hi: float, z_lo: float) -> list[dict]:
    """The scene's interpolated tops at the well's surface location lying between two elevations, shallowest first."""
    surf = w.get("surface") or {}
    if not surfaces or surf.get("x") is None or surf.get("z") is None:
        return []
    got = []
    for unit, s in surfaces.items():
        z = F.surface_at(s, surf["x"], surf["y"])
        if z is not None and z_lo < z < z_hi:
            got.append({"unit": unit, "depth_ft": round(float(surf["z"]) - z)})
    return sorted(got, key=lambda t: t["depth_ft"])


def separation(w: dict, depth_ft: int, surfaces: dict | None) -> dict | None:
    top = _interval_top(w)
    surf = w.get("surface") or {}
    if top is None or surf.get("z") is None:
        return None
    tvd, what, how = top
    gz = float(surf["z"])
    return {"to": what, "how": how, "interval_top_tvd_ft": round(tvd), "distance_ft": round(tvd - depth_ft),
            "tops_between": _between(w, surfaces, gz - depth_ft, gz - tvd),
            "basis": "the interval's top less the protection depth, both below the well's own ground; the tops are "
                     "the scene's interpolation of nearby wells' filed tops at the surface location, an inference"}


def _h15(rec) -> dict:
    PD, _CS = _etl()
    return {"date": rec[0], "base_ft": rec[1], "said": PD.h15_test_text(rec)}


def _w3(cls_rec, letter=None) -> dict:
    cls, rec = cls_rec
    plugs = [[t, b] for t, b in (rec[3] if len(rec) > 3 else [])]
    flags = rec[4] if len(rec) > 4 else 0
    out = {"date": rec[0], "usable_water_ft": rec[1] or None, "total_depth_ft": rec[2] or None, "plugs": plugs,
           "against_its_depth": PLUG_SAID.get(cls, "not read"), "state_funded": bool(flags & 1),
           "material_left": bool(flags & 2), "zones": [list(z) for z in (rec[5] if len(rec) > 5 else [])]}
    if letter:
        out["letter_depth_ft"], out["against_the_letter"] = letter[1], PLUG_SAID.get(letter[0], "not read")
    return out


def for_scene(sc: dict) -> dict:
    """Each scene well's protection figures by API (eight digits), with a summary, the sources and IS_NOT."""
    PD, CS = _etl()
    wells = sc.get("wells") or []
    surfaces = (sc.get("formations") or {}).get("surfaces")
    a8 = [str(w.get("api8") or "") for w in wells]
    ints = [int(a) for a in a8 if a.isdigit()]
    letters, shoes = _letters(ints), _shoe_index()
    h15, w3, lw3 = PD.h15_records(a8), PD.plug_records(a8), PD.letter_records(a8)
    try:
        gw = GW.for_scene(sc, 5.0)
    except (OSError, ValueError, KeyError):
        gw = None
    ww = water_wells_from(sc, gw)
    out: dict[str, dict] = {}
    for w, a in zip(wells, a8):
        if not a.isdigit():
            continue
        x = int(a)
        let, sh = letters.get(x), shoes.get(x)
        rec = {"api": w.get("api"), "letter": None, "shoe": None, "against": None, "dates_note": None,
               "strings": strings(store.well(a)), "h15": _h15(h15[a]) if a in h15 else None,
               "w3": _w3(w3[a], lw3.get(a)) if a in w3 else None, "separation": None}
        if let:
            rec["letter"] = {"depth_ft": let[0], "years": let[1], "field_rules": let[2]}
            rec["separation"] = separation(w, let[0], surfaces)
        if sh:
            rec["shoe"] = {"depth_ft": sh[0], "completion_year": sh[1]}
            sf = w.get("surface") or {}
            if sf.get("x") is not None and sf.get("y") is not None:
                rec["water_wells"] = beside(sh[0], float(sf["x"]), float(sf["y"]), ww)
        if let and sh:
            rec["against"] = against(let[0], sh[0])
            rec["dates_note"] = _dates_note(let[1], sh[1])
        out[a] = rec
    return {"wells": out, "summary": summary(out), "beside_water_wells": beside_summary(out),
            "rule": (CS.meta() or {}).get("rule"),
            "sources": {"letters": {k: (PD.meta() or {}).get(k) for k in ("source", "retrieved", "version")},
                        "shoes": {k: (CS.meta() or {}).get(k) for k in ("source", "retrieved", "version",
                                                                        "selection", "completed_since")},
                        "strings": "the wells store's casing rows (data/oil/wells.meta.json rules.casing)"},
            "is_not": IS_NOT}


def beside_summary(rows: dict) -> dict:
    """The shoes beside the deepest water well within a mile: how many have one, the shoe's distance below it."""
    vals = [r["water_wells"] for r in rows.values() if (r.get("water_wells") or {}).get("deepest")]
    gaps = [v["shoe_below_it_ft"] for v in vals]
    return {"within_ft": NEAR_FT, "with_a_shoe": sum(1 for r in rows.values() if r["shoe"]),
            "with_a_water_well": len(vals),
            "shoe_below_it_ft": {"median": statistics.median(gaps), "least": min(gaps), "most": max(gaps)}
            if gaps else None,
            "water_well_reaches_below_the_shoe": sum(1 for g in gaps if g < 0), "is_not": BESIDE_IS_NOT}


def summary(rows: dict) -> dict:
    vals = list(rows.values())
    deps = [r["letter"]["depth_ft"] for r in vals if r["letter"]]
    yrs = [y for r in vals if r["letter"] and r["letter"]["years"] for y in r["letter"]["years"]]
    seps = [r["separation"]["distance_ft"] for r in vals if r["separation"]]
    cls = {c: sum(1 for r in vals if r["against"] and r["against"]["class"] == c) for c in CLASSES}
    return {"wells": len(vals), "with_letter": len(deps), "with_shoe": sum(1 for r in vals if r["shoe"]),
            "with_both": sum(cls.values()), "against": cls,
            "with_strings": sum(1 for r in vals if r["strings"]), "letters": [min(yrs), max(yrs)] if yrs else None,
            "depth_ft": {"median": statistics.median(deps), "shallowest": min(deps), "deepest": max(deps)}
            if deps else None,
            "h15": sum(1 for r in vals if r["h15"]), "w3": sum(1 for r in vals if r["w3"]),
            "separation_ft": {"wells": len(seps), "least": min(seps), "median": statistics.median(seps)}
            if seps else None}


def for_uic(wells: list[dict]) -> list[dict]:
    """Each injection or disposal well's own letter, where the letters store holds its API, and the distance from
    that depth down to the permitted interval's top: [{uic, api, depth_ft, years, interval_top_ft, distance_ft}]."""
    ints = []
    for q in wells:
        d = "".join(ch for ch in str(q.get("api") or "") if ch.isdigit())[-8:]
        ints.append(int(d) if len(d) == 8 else None)
    letters = _letters([x for x in ints if x is not None])
    out = []
    for q, x in zip(wells, ints):
        let = letters.get(x) if x is not None else None
        if not let:
            continue
        top = (q.get("interval") or {}).get("top_ft")
        out.append({"uic": q.get("uic"), "api": q.get("api"), "depth_ft": let[0], "years": let[1],
                    "interval_top_ft": top, "distance_ft": None if top is None else round(top - let[0])})
    return out
