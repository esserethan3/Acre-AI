"""Hydraulic fracturing jobs disclosed to FracFocus near a tract — the `frac_activity` site line, read at render time.

    jobs      data/water/fracfocus_tx.json.gz (build_fracfocus.py): Texas jobs from FracFocus's CSV download, one row a
              job, de-duplicated on the well and the job dates — how many ended within 5 and 10 mi of the centroid, by
              year, the base water they disclosed in acre-feet and the median a job, and the latest job
    county    the county's jobs whose point lies more than a mile outside the county they name, counted and never
              measured from

WHERE A JOB IS. Only a job whose point lies inside, or within a mile of, the county its disclosure names is measured from;
one further out disagrees with its own record in a way that cannot be settled from it (the store's meta.placement counts
them).

WHAT A DISCLOSURE IS NOT. What an operator reported pumping into one well on the job's dates: not water available to
anyone, not where that water came from (FracFocus 4.0's optional water-source fields are not read yet), and not water this
parcel holds. The rows are built from FracFocus's download, which is kept unaltered as the source of record, and are
credited to FracFocus; nothing is stamped and nothing feeds a score.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pointgrid import MILE_M, grid, within                                 # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "fracfocus_tx.json.gz")
NEAR_M, RADIUS_M = 5 * MILE_M, 10 * MILE_M
CONFLICT_MI = 1.0
YEARS_SHOWN = 5
GAL_PER_ACRE_FOOT = 325_851.43
CREDIT = "FracFocus Chemical Disclosure Registry, run by GWPC and IOGCC"


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, every job as a dict, the measurable jobs, their grid); ({}, [], [], {}) without the store."""
    if not os.path.exists(PATH):
        return {}, [], [], {}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh) or {}
    m = d.get("meta") or {}
    fields = m.get("fields") or []
    rows = [dict(zip(fields, j)) for j in d.get("jobs") or []]
    placed = [j for j in rows if j.get("lat") is not None and j.get("lon") is not None
              and j.get("off_county_mi") is not None and j["off_county_mi"] <= CONFLICT_MI]
    return m, rows, placed, grid(placed)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _ckey(c) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"(?i)\s+county$", "", str(c or "")).lower())


def nearby(lat, lon) -> dict | None:
    """The measurable jobs within 10 mi: counts within 5 and 10 mi, by year of the job's end, the disclosed base water
    and the latest job; None without the store."""
    m, _rows, placed, g = _load()
    if not m:
        return None
    hits = within(placed, g, lat, lon, RADIUS_M)
    out = {"n_5": sum(1 for _i, d in hits if d < NEAR_M), "n_10": len(hits), "by_year": {}, "first_year": None,
           "last_year": None, "with_water": 0, "water_gal": 0.0, "median_gal": None, "latest": None}
    if not hits:
        return out
    jobs = [(placed[i], d) for i, d in hits]
    for j, _d in jobs:
        y = int(j["job_end"][:4])
        out["by_year"][y] = out["by_year"].get(y, 0) + 1
    out["first_year"], out["last_year"] = min(out["by_year"]), max(out["by_year"])
    gal = [j["water_gal"] for j, _d in jobs if j.get("water_gal")]
    out["with_water"], out["water_gal"] = len(gal), float(sum(gal))
    out["median_gal"] = statistics.median(gal) if gal else None
    j, d = max(jobs, key=lambda t: (t[0]["job_end"], -t[1]))
    out["latest"] = {**j, "m": d}
    return out


def county_unplaced(county) -> int:
    """How many of the county's jobs lie more than a mile outside it, or could not be placed, and are not measured from."""
    k = _ckey(county)
    if not k:
        return 0
    return sum(1 for j in _load()[1] if _ckey(j.get("county")) == k
               and (j.get("off_county_mi") is None or j["off_county_mi"] > CONFLICT_MI))


def _af(gal: float) -> str:
    af = gal / GAL_PER_ACRE_FOOT
    return f"{af:,.0f}" if af >= 10 else f"{af:,.1f}"


def _gal(gal: float) -> str:
    return f"{gal / 1e6:,.1f} million gallons" if gal >= 1e6 else f"{gal:,.0f} gallons"


def _dist(m) -> str:
    mi = m / MILE_M
    return f"{mi:.1f} mi away" if mi >= 0.1 else "under 0.1 mi away"


def clause(lat, lon, county=None) -> str | None:
    m = meta()
    if not m:
        return None
    s = nearby(lat, lon) if lat is not None and lon is not None else None
    cty = re.sub(r"(?i)\s+county$", "", str(county or "").strip())
    u = county_unplaced(cty) if cty and cty.upper() != "NONE" else 0
    if not (s and s["n_10"]):
        return None
    years = sorted(s["by_year"])[-YEARS_SHOWN:]
    span = (str(s["first_year"]) if s["first_year"] == s["last_year"] else f"{s['first_year']}–{s['last_year']}")
    b = (f"{s['n_5']:,} hydraulic fracturing job{'s' if s['n_5'] != 1 else ''} disclosed to FracFocus within 5 mi of the "
         f"centroid and {s['n_10']:,} within 10 mi, ending {span}")
    if len(s["by_year"]) > 1:
        b += (f" (within 10 mi, {'by year' if len(s['by_year']) <= YEARS_SHOWN else 'the last ' + str(YEARS_SHOWN) + ' years held'}: "
              + ", ".join(f"{y} {s['by_year'][y]:,}" for y in years) + ")")
    bits = [b]
    if s["with_water"]:
        bits.append(f"{_af(s['water_gal'])} acre-feet of base water disclosed within 10 mi by the {s['with_water']:,} that "
                    f"state a volume (a median {_gal(s['median_gal'])} a job)")
    else:
        bits.append("none of them states a base-water volume")
    w = s["latest"]
    bits.append(f"the latest ended {w['job_end']}, {_dist(w['m'])}")
    if u:
        bits.append(f"{u:,} more in {cty} County {'is' if u == 1 else 'are'} placed more than {CONFLICT_MI:g} mi outside "
                    "the county named, or not at all, and not measured from")
    got = m.get("retrieved")
    return ("frac jobs: " + "; ".join(bits)
            + f" (credit: {CREDIT}; Texas jobs" + (f" as downloaded {got}" if got else "")
            + ", a job disclosed more than once counted once) — what operators disclosed pumping into each well on those "
            "dates: not water available, not where it came from, and not water this parcel holds")
