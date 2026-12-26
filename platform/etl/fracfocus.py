"""Hydraulic fracturing jobs disclosed to FracFocus near a tract — the `frac_activity` site line, read at render time.

    jobs      data/water/fracfocus_tx.json.gz (build_fracfocus.py): Texas jobs from FracFocus's CSV download, one row a
              job, de-duplicated on the well and the job dates — how many ended within 5 and 10 mi of the centroid, by
              year, the base water they disclosed in acre-feet and the median a job, and the latest job
    sources   where the water came from, as the jobs filed on FracFocus's 4.0 form (from December 2023) state it: each
              category's share of their base water, by volume, in FracFocus's own categories
    county    the county's jobs whose point lies more than a mile outside both counties they name, counted and never
              measured from

WHERE A JOB IS. A job names its county twice: the county filed with the disclosure and the county its API number codes.
A job whose point lies inside, or within a mile of, either of them, and whose copies agree on its place within a mile, is
measured from its own point. Any other is measured from the Railroad Commission's location for its API number where that
lies inside, or within a mile of, either county (placed_by "rrc_api", FracFocus's own point kept beside it), and the row
says how many of its jobs are; the rest disagree with their own records in a way the records cannot settle, and are
counted, never measured from (the store's meta.placement, meta.placed_by_api and meta.counts.place_conflicts).

THE ACRE-FEET ARE A FLOOR. A job that states no base-water volume adds nothing to the total, and the row says how many
there are: 14,520 of the 122,084 Texas jobs in the download of 2026-10-29, 13,890 of them on FracFocus's first form
(2011-2012), which most often left the volume blank.

WHAT A DISCLOSURE IS NOT. What an operator reported pumping into one well on the job's dates, and the category it chose
for where the water came from: not water available to anyone, not a measured quality, and not water this parcel holds. A
job whose disclosures disagree on its volume states none here (the store's meta.counts.volume_conflicts). The rows are built from FracFocus's download, which is kept unaltered as the source of record, and are
credited to FracFocus; nothing is stamped and nothing feeds a score.
"""
from __future__ import annotations

import functools
import os
import re
import statistics
import sys
from array import array
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
from pointgrid import MILE_M, Points, grid, rows_within                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "fracfocus_tx.json.gz")
NEAR_M, RADIUS_M = 5 * MILE_M, 10 * MILE_M
CONFLICT_MI = 1.0
YEARS_SHOWN = 5
GAL_PER_ACRE_FOOT = 325_851.43
CREDIT = "FracFocus Chemical Disclosure Registry, run by GWPC and IOGCC"


@functools.lru_cache(maxsize=1)
def _read():
    """(meta, every job as a dict, the measurable jobs, their grid, columns(), how many jobs of each county are not
    measured from)."""
    if not os.path.exists(PATH):
        return {}, [], [], {}, {}, Counter()
    import numpy as np
    apis, ends = array("q"), array("i")
    measured: list[bool] = []
    clear: list[bool] = []
    unplaced: Counter = Counter()

    def each(block: list) -> None:
        for j in block:
            a, e = str(j.get("api10") or ""), str(j.get("job_end") or "")
            apis.append(int(a) if len(a) == 10 and a.isdigit() else 0)
            ends.append(int(e[:10].replace("-", "")) if e else 0)
            clear.append(not j.get("volume_conflict"))
            measured.append(_measured(j))
            if not measured[-1]:
                unplaced[_ckey(j.get("county"))] += 1

    d = packedrows.load(PATH, "jobs", at=("lat", "lon", "water_gal"), each=each, plain=True, fields="meta/fields")
    rows = d.get("jobs") or packedrows.Rows()
    placed = Points.of(rows, keep=measured)
    cols = {"api": np.array(apis, dtype=np.int64), "end": np.array(ends, dtype=np.int32),
            "clear": np.array(clear, dtype=bool), "measured": np.array(measured, dtype=bool),
            **{f: rows.at.get(f, np.zeros(0)) for f in ("lat", "lon", "water_gal")}}
    return d.get("meta") or {}, rows, placed, grid(placed), cols, unplaced


def _load():
    """(meta, every job as a dict, the measurable jobs, their grid); ({}, [], [], {}) without the store."""
    return _read()[:4]


def columns() -> dict:
    """Every job's API number (ten digits, 0 where it gives none), the day it ended (yyyymmdd, 0 without one), whether
    its disclosures agree on its volume (clear), whether it is measured from, its place and its base water, as arrays;
    {} without the store."""
    return _read()[4]


def _measured(j: dict) -> bool:
    """Placed by RRC's location for its API number, or by its own point inside or within a mile of a county it names."""
    return j.get("placed_by") == "rrc_api" or (not j.get("place_conflict") and j.get("off_county_mi") is not None
                                               and j["off_county_mi"] <= CONFLICT_MI)


def reload() -> None:
    _read.cache_clear()


def meta() -> dict:
    return _load()[0]


def _label(s) -> str:
    """FracFocus's category as a sentence says it: 'Groundwater, < 1000TDS' → 'groundwater under 1,000 TDS'."""
    m = re.fullmatch(r"\s*(.+?),\s*([<>])\s*1,?000\s*TDS\s*", str(s or ""), re.I)
    if m:
        return f"{m.group(1).strip().lower()} {'under' if m.group(2) == '<' else 'over'} 1,000 TDS"
    return str(s or "").strip().lower()


def _share(x: float) -> str:
    """A share as a whole percent; 'under 1%' where it rounds to nothing without being nothing."""
    return "under 1%" if 0 < x < 0.005 else f"{x:.0%}"


def _ckey(c) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"(?i)\s+county$", "", str(c or "")).lower())


def nearby(lat, lon) -> dict | None:
    """The measurable jobs within 10 mi: counts within 5 and 10 mi, by year of the job's end, the disclosed base water
    and the latest job; None without the store."""
    m, _rows, placed, g = _load()
    if not m:
        return None
    jobs = rows_within(placed, g, lat, lon, RADIUS_M)
    out = {"n_5": sum(1 for _j, d in jobs if d < NEAR_M), "n_10": len(jobs), "by_year": {}, "first_year": None,
           "last_year": None, "with_water": 0, "water_gal": 0.0, "median_gal": None, "latest": None, "conflicts": 0,
           "form4": 0, "sourced": 0, "sources": {}, "by_rrc": 0}
    if not jobs:
        return out
    for j, _d in jobs:
        y = int(j["job_end"][:4])
        out["by_year"][y] = out["by_year"].get(y, 0) + 1
    out["first_year"], out["last_year"] = min(out["by_year"]), max(out["by_year"])
    gal = [j["water_gal"] for j, _d in jobs if j.get("water_gal")]
    out["with_water"], out["water_gal"] = len(gal), float(sum(gal))
    out["median_gal"] = statistics.median(gal) if gal else None
    out["conflicts"] = sum(1 for j, _d in jobs if j.get("volume_conflict"))
    out["by_rrc"] = sum(1 for j, _d in jobs if j.get("placed_by") == "rrc_api")
    # where the water came from, weighted by each job's volume: a job states its categories' percents, not their gallons
    out["form4"] = sum(1 for j, _d in jobs if str(j.get("ff_version") or "") == "4")
    sourced = [j for j, _d in jobs if j.get("sources") and j.get("water_gal")]
    tot = sum(j["water_gal"] for j in sourced)
    for j in sourced:
        for label, pct in j["sources"]:
            out["sources"][label] = out["sources"].get(label, 0.0) + j["water_gal"] * pct / 100 / tot
    out["sourced"] = len(sourced)
    j, d = max(jobs, key=lambda t: (t[0]["job_end"], -t[1]))
    out["latest"] = {**j, "m": d}
    return out


def county_unplaced(county) -> int:
    """How many of the jobs filed under the county are not measured from: their point more than a mile outside both it
    and the county their API number codes, placed more than a mile apart by their own copies, or not at all, with no
    location of the Railroad Commission's for their API number inside or within a mile of either county."""
    k = _ckey(county)
    if not k:
        return 0
    return _read()[5][k]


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
        rest = s["n_10"] - s["with_water"]
        bits.append(f"{_af(s['water_gal'])} acre-feet of base water disclosed within 10 mi by the {s['with_water']:,} that "
                    f"state a volume (a median {_gal(s['median_gal'])} a job)"
                    + (f"; the other {rest:,} state{'s' if rest == 1 else ''} none, so the total leaves "
                       f"{'it' if rest == 1 else 'them'} out" if rest else ""))
    else:
        bits.append("none of them states a base-water volume")
    if s["by_rrc"]:
        one = s["by_rrc"] == 1
        bits.append(f"{s['by_rrc']:,} of the jobs within 10 mi {'is' if one else 'are'} placed by the Railroad Commission's "
                    f"location for {'its' if one else 'their'} API number, FracFocus's own point lying more than "
                    f"{CONFLICT_MI:g} mi outside both counties named or {'its' if one else 'their'} copies more than "
                    f"{CONFLICT_MI:g} mi apart")
    if s["conflicts"]:
        one = s["conflicts"] == 1
        bits.append(f"{s['conflicts']:,} {'was' if one else 'were'} disclosed more than once with volumes that disagree, "
                    f"and {'states' if one else 'state'} none here")
    if s["sourced"]:
        parts = sorted(s["sources"].items(), key=lambda kv: (-kv[1], kv[0]))
        rest = 1 - sum(s["sources"].values())
        which = ("the one job" if s["sourced"] == s["form4"] == 1
                 else f"{s['sourced']:,} of the {s['form4']:,} jobs")
        bits.append(f"where the water came from, as {which} within 10 mi filed on "
                    f"FracFocus's 4.0 form {'states' if s['sourced'] == 1 else 'state'} it, by volume: "
                    + ", ".join(f"{_label(k)} {_share(v)}" for k, v in parts)
                    + (f", not stated {_share(rest)}" if rest >= 0.005 else ""))
    w = s["latest"]
    bits.append(f"the latest ended {w['job_end']}, {_dist(w['m'])}")
    if u:
        bits.append(f"{u:,} more in {cty} County {'is' if u == 1 else 'are'} placed more than {CONFLICT_MI:g} mi outside "
                    f"both the county named and the county {'its' if u == 1 else 'their'} API number{'' if u == 1 else 's'} "
                    f"code{'s' if u == 1 else ''}, more than {CONFLICT_MI:g} mi apart by {'its' if u == 1 else 'their'} own "
                    "copies, or not at all, and not measured from")
    got = m.get("retrieved")
    return ("frac jobs: " + "; ".join(bits)
            + f" (credit: {CREDIT}; Texas jobs" + (f" as downloaded {got}" if got else "")
            + ", a job disclosed more than once counted once) — what operators disclosed pumping into each well on those "
            "dates, and the category each chose for where its water came from: not water available, not a measured "
            "quality, and not water this parcel holds")
