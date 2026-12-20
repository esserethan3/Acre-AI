"""Completion water: what the area's wells were reported to use, and what planned wells might, as ranges.

REPORTED. A FracFocus disclosure gives a job's base water in US gallons; the wells store divides it by the gross
perforated interval (fluid_bbl_per_ft) for a horizontal. Those are reported figures and are shown as reported.

ESTIMATED. A planned well's demand is the comparable wells' water intensity (gallons per perforated foot, low = the
10th percentile, median, high = the 90th) times a lateral length: a permit's planned lateral where the scene can
state one (the straight run from the permit's constructed heel to its bottom-hole spot), else a length the user
gives. Comparable wells are the area's completed horizontals with a disclosure, optionally only those completed since a
year. An estimate is never a forecast of when, or whether, a well will be completed: a permit is an activity
indicator. Nor is it freshwater demand: an operator may supply a job with produced or recycled water, which the
disclosures do not separate reliably, so the share that would be bought as fresh water is unknown and said so.
"""

from __future__ import annotations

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
            {"api": w["api"], "gal_per_ft": gal / lat, "base_water_gal": gal, "lateral_ft": lat, "year": year}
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
        "wells": rows,
        "basis": "reported: each FracFocus disclosure's base water over its well's gross perforated interval",
        "low_high": "the 10th and 90th percentiles of the comparable wells",
    }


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
