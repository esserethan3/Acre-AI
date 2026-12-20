"""Completion water: what the area's wells were reported to use, and what planned wells might, as ranges.

REPORTED. A FracFocus disclosure gives a job's base water in US gallons; the wells store divides it by the gross
perforated interval (fluid_bbl_per_ft) for a horizontal. Those are reported figures and are shown as reported.

ESTIMATED. A planned well's demand is the comparable wells' water intensity (gallons per perforated foot, low = the
10th percentile, median, high = the 90th) times a lateral length: a permit's planned lateral where the scene can
state one (the straight run from the permit's constructed heel to its bottom-hole spot), else a length the user
gives. Comparable wells are the area's completed horizontals with a disclosure, optionally only those completed since a
year. An estimate is never a forecast of when, or whether, a well will be completed: a permit is an activity
indicator. Nor is it freshwater demand: an operator may supply a job with produced or recycled water. FracFocus 4.0
lets a disclosure file its water's sources, and sources.py reads what those tables say; most older jobs file none, so
the share that would be bought as fresh water is unknown for them and said so.
"""

from __future__ import annotations

import math
import statistics

from . import units

GAL_PER_BBL = units.GAL_PER_BBL


def _pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(len(xs) - 1, int(k) + 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def intensity(wells: list[dict], since_year: int | None = None) -> dict:
    """Gallons of base water per perforated foot across the comparable horizontals, as reported."""
    rows = []
    for w in wells:
        c = w.get("completion") or {}
        f = c.get("frac") or {}
        lat = (w.get("depths") or {}).get("lateral_ft")
        gal = f.get("base_water_gal")
        if not w.get("horizontal") or not lat or lat < 1000 or not gal:
            continue
        year = int(str(f.get("start") or "0")[:4] or 0)
        if since_year and year < since_year:
            continue
        rows.append(
            {"api": w["api"], "gal_per_ft": gal / lat, "base_water_gal": gal, "lateral_ft": lat, "year": year,
             "unit": (w.get("landing") or {}).get("unit"), "operator_no": _operator_at(w)}
        )
    if not rows:
        return {"n": 0, "why": "no completed horizontal with a disclosure and a perforated length in the area"}
    g = [r["gal_per_ft"] for r in rows]
    by_year: dict[int, list[float]] = {}
    for r in rows:
        by_year.setdefault(r["year"], []).append(r["gal_per_ft"])
    return {
        "n": len(rows),
        "low_gal_per_ft": _pct(g, 0.10),
        "median_gal_per_ft": statistics.median(g),
        "high_gal_per_ft": _pct(g, 0.90),
        "bbl_per_ft_median": statistics.median(g) / GAL_PER_BBL,
        "by_year": {y: {"n": len(v), "median_gal_per_ft": statistics.median(v)} for y, v in sorted(by_year.items())},
        "by_unit": breakdown(rows, "unit"),
        "by_operator": breakdown(rows, "operator_no"),
        "unit_basis": "each well's landing unit, read against the interpolated tops: an inference",
        "operator_basis": OPERATOR_BASIS,
        "wells": rows,
        "basis": "reported: each FracFocus disclosure's base water over its well's gross perforated interval",
        "low_high": "the 10th and 90th percentiles of the comparable wells",
    }


NOT_ON_FILE = "not on file"
OPERATOR_BASIS = ("the operator number of record on the well's lease in the month of its job, else the first after "
                  "it; numbers only")


def _operator_at(w: dict) -> str | None:
    """The operator number of record on a well's lease in its completion job's month, else the first after it, else
    the lease's number now; None where no months are held."""
    mon = (w.get("production") or {}).get("monthly") or {}
    ym = str(((w.get("completion") or {}).get("frac") or {}).get("start") or "")[:7]
    runs = sorted((r for L in mon.get("leases") or [] for r in L.get("operator_history") or []
                   if isinstance(r, (list, tuple)) and len(r) == 3), key=lambda r: r[0])
    if runs and ym:
        hit = next((r for r in runs if r[0] <= ym <= r[1]), None) or next((r for r in runs if r[0] >= ym), None)
        if hit:
            return str(hit[2])
    no = mon.get("operator_no")
    return str(no) if no else None


def breakdown(rows: list[dict], key: str) -> dict:
    """The reported intensity of the comparable wells by one of their keys (landing unit, operator number): count,
    median, 10th and 90th percentiles and the base water reported in all; a well without the key kept apart."""
    groups: dict = {}
    for r in rows:
        k = r.get(key)
        groups.setdefault(NOT_ON_FILE if k in (None, "") else str(k), []).append(r)
    out = {}
    for k, rs in groups.items():
        g = [r["gal_per_ft"] for r in rs]
        out[k] = {"n": len(rs), "median_gal_per_ft": statistics.median(g), "low_gal_per_ft": _pct(g, 0.10),
                  "high_gal_per_ft": _pct(g, 0.90), "base_water_gal": sum(r["base_water_gal"] for r in rs)}
    return dict(sorted(out.items(), key=lambda kv: (kv[0] == NOT_ON_FILE, -kv[1]["n"], kv[0])))


PAD_FT = 300.0
PAD_BASIS = ("horizontals whose surface locations lie within 300 ft of another's are read as sharing a pad: an "
             "inference from the locations on file, not a pad record; a pad's reported water is its drilled wells' "
             "disclosures, and its permits' demand is estimated at the comparables' intensity, never a forecast")


def pads(wells: list[dict], ints: dict, within_ft: float = PAD_FT) -> dict:
    """Horizontals sharing a surface site (single linkage within within_ft), each pad with its drilled wells' reported
    base water and its permits' estimated demand; pads of two or more wells, largest first."""
    hz = [w for w in wells if w.get("horizontal") and (w.get("surface") or {}).get("x") is not None]
    parent = list(range(len(hz)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(hz)):
        for j in range(i + 1, len(hz)):
            a, b = hz[i]["surface"], hz[j]["surface"]
            if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= within_ft:
                parent[find(i)] = find(j)
    groups: dict = {}
    for i, w in enumerate(hz):
        groups.setdefault(find(i), []).append(w)
    out = []
    for ms in groups.values():
        if len(ms) < 2:
            continue
        drilled = [w for w in ms if w.get("class") in ("A", "B")]
        permits = [w for w in ms if w.get("class") == "D"]
        rep = [((w.get("completion") or {}).get("frac") or {}).get("base_water_gal") for w in drilled]
        rep = [g for g in rep if g]
        est = None
        lats = [(w.get("derived") or {}).get("lateral_horizontal_model_ft") for w in permits]
        lats = [L for L in lats if L]
        if lats and ints.get("n"):
            est = {f"{k}_bbl": round(sum(ints[f"{k}_gal_per_ft"] * L for L in lats) / GAL_PER_BBL)
                   for k in ("low", "median", "high")}
            est["permits"] = len(lats)
        cx = sum(w["surface"]["x"] for w in ms) / len(ms)
        cy = sum(w["surface"]["y"] for w in ms) / len(ms)
        spread = max(math.hypot(a["surface"]["x"] - b["surface"]["x"], a["surface"]["y"] - b["surface"]["y"])
                     for a in ms for b in ms)
        out.append({"wells": sorted(w["api"] for w in ms), "drilled": len(drilled), "permitted": len(permits),
                    "locations_only": sum(1 for w in ms if w.get("class") == "C"),
                    "reported_wells": len(rep), "reported_base_water_bbl": round(sum(rep) / GAL_PER_BBL) if rep
                    else None, "estimated": est, "spread_ft": round(spread), "distance_ft": round(math.hypot(cx, cy))})
    out.sort(key=lambda p: (-len(p["wells"]), p["distance_ft"]))
    return {"within_ft": within_ft, "pads": out, "wells_on_pads": sum(len(p["wells"]) for p in out),
            "horizontals": len(hz), "basis": PAD_BASIS}


def estimate(lateral_ft: float, ints: dict, wells: int = 1) -> dict:
    """A planned completion's water at the comparables' intensity: low, median and high, in every unit."""
    if not ints.get("n"):
        return {"available": False, "why": ints.get("why")}
    out = {"available": True, "lateral_ft": lateral_ft, "wells": wells, "comparables": ints["n"]}
    for k in ("low", "median", "high"):
        gal = ints[f"{k}_gal_per_ft"] * lateral_ft * wells
        out[k] = {u: round(v, 3) for u, v in units.volumes_all(gal).items()}
    out["basis"] = (
        "estimated: the comparable wells' reported intensity times the stated lateral length; not a "
        "forecast of timing, and not freshwater demand (supply may be produced or recycled water)"
    )
    return out


def planned(wells: list[dict], ints: dict) -> dict:
    """The demand the scene's permitted (class D) horizontals would carry if completed, each at its constructed
    lateral length, summed; with how many permits it rests on."""
    rows, total = [], {"low": 0.0, "median": 0.0, "high": 0.0}
    if not ints.get("n"):
        return {"available": False, "why": ints.get("why")}
    for w in wells:
        if w.get("class") != "D" or not w.get("horizontal"):
            continue
        L = (w.get("derived") or {}).get("lateral_horizontal_model_ft")
        if not L:
            continue
        e = estimate(L, ints)
        rows.append(
            {
                "api": w["api"],
                "lateral_ft_estimated": round(L),
                "permit_issued": (w.get("dates") or {}).get("permit_issued"),
                "median_bbl": e["median"]["bbl"],
            }
        )
        for k in total:
            total[k] += e[k]["gal"]
    return {
        "available": True,
        "permits": rows,
        "count": len(rows),
        "total": {k: {u: round(v, 1) for u, v in units.volumes_all(g).items()} for k, g in total.items()},
        "basis": "permits with no completion on file, each at the lateral its constructed path implies, at the "
        "comparables' intensity; a permit may never be drilled, and one long expired is likely not to be",
    }
