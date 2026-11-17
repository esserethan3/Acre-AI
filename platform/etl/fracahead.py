"""The frac water the horizontal wells permitted near a tract would take — read at render time and said on the
`frac_water_ahead` site line, the oilfield lens's demand part looking forward.

    permits  data/water/drilling_permits.json.gz (drillingpermits.py): the Railroad Commission's permits to drill or
             re-enter a horizontal well, issued in the 24 months to the permit file's own date and not expired by it
    jobs     data/water/fracfocus_tx.json.gz (fracfocus.py): a permit whose well has a job disclosed to FracFocus that
             ended on or after the permit's issue date is reached; so is
    wells    data/oil/wells/ (oilwells.py): one whose well bore the Full Wellbore file shows completed on or after it

The line counts, within 5 and 10 mi of the centroid, the horizontal wells so permitted that neither file shows reached
(each API number once, at its latest permit), how many of them spudded, and what they would take at the play's median
job: the base water of the horizontal jobs disclosed to FracFocus with a volume that ended in the 24 months to its
file's own date, in the play the design read names for where each job lies (oildesign.play_of), the middle half beside
it, from MIN_PLAY_JOBS jobs or more; a job is horizontal where a horizontal new-hole permit of the permit file's ten
years names its well, placed on the map or not. Every month is counted back from each file's own date, never from the
day the line is read. Silent where no horizontal well permitted in those 24 months lies within 10 mi, or before
the stores are built.

WHAT IT IS NOT. An estimate from a median job, as if each permitted well were drilled and fracked like the play's
middle job: not an operator's plan, not a forecast of drilling or of water bought, and not water this parcel holds or
could sell. A permit may expire undrilled; a well fracked after FracFocus's file and not yet filed as completed is
counted as not reached. No operator, lease or well name is read.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drillingpermits                                                     # noqa: E402
import fracfocus                                                           # noqa: E402
import oilwells                                                            # noqa: E402
from oildesign import play_of                                              # noqa: E402

MILE_M = drillingpermits.MILE_M
RADII_MI = (5.0, 10.0)
MONTHS = 24                        # the permits issued, and the play's jobs ended, in the 24 months to each file's date
MIN_PLAY_JOBS = 50                 # a play's median job is said from this many disclosed horizontal jobs
GAL_PER_ACRE_FOOT = fracfocus.GAL_PER_ACRE_FOOT
NAMED_PLAYS = ("Permian (Midland)", "Permian (Delaware)", "Permian (shelf and platform)", "Eagle Ford", "Haynesville",
               "Barnett")


def _iso(v: int) -> str:
    s = f"{int(v):08d}"
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


@functools.lru_cache(maxsize=1)
def _jobs_by_api() -> dict:
    """{api10: the latest job end disclosed for it}, every job of the store, placed or not."""
    _m, rows, _placed, _g = fracfocus._load()
    out: dict = {}
    for j in rows:
        a, e = j.get("api10"), j.get("job_end")
        if a and e and e > out.get(a, ""):
            out[a] = e
    return out


@functools.lru_cache(maxsize=1)
def _horizontal_apis() -> frozenset:
    """The API numbers (api10) a horizontal new-hole permit of the permit file's ten years was issued for, placed or
    not: the store keeps the permits it found no position for in its meta (`unplaced`, drilling-permits-2), so a
    well the GIS viewer does not map still has its jobs counted in its play."""
    m, c = drillingpermits._load()
    if not m:
        return frozenset()
    import numpy as np
    keep = np.isin(c["type"], drillingpermits.NEW_HOLE) & ((c["hd"] & drillingpermits.HORIZONTAL) > 0)
    u = m.get("unplaced") or {}
    rest = {int(a) for a, t, h in zip(u.get("api") or [], u.get("type") or [], u.get("hd") or [])
            if str(t).isdigit() and int(t) in drillingpermits.NEW_HOLE and int(h) & drillingpermits.HORIZONTAL}
    return frozenset(f"42{int(a):08d}" for a in set(np.unique(c["api"][keep]).tolist()) | rest)


@functools.lru_cache(maxsize=8)
def play_jobs(play: str) -> dict | None:
    """{n, p25, median, p75, from, to} of the base water (gallons) of the play's horizontal jobs disclosed with a volume
    that ended in the MONTHS to FracFocus's file, each job in the play where it lies; None under MIN_PLAY_JOBS jobs, for a
    place outside the named plays, or without the stores."""
    if play not in NAMED_PLAYS:
        return None
    m, _rows, placed, _g = fracfocus._load()
    asof = str(m.get("as_of") or "")
    if len(asof) < 10:
        return None
    t0 = _iso(drillingpermits.months_before(asof, MONTHS))
    hz = _horizontal_apis()
    gal = [float(j["water_gal"]) for j in placed
           if j.get("water_gal") and not j.get("volume_conflict") and t0 < (j.get("job_end") or "") <= asof
           and j.get("api10") in hz and play_of(None, j["lat"], j["lon"]) == play]
    if len(gal) < MIN_PLAY_JOBS:
        return None
    q = statistics.quantiles(gal, n=4)
    return {"n": len(gal), "p25": q[0], "median": statistics.median(gal), "p75": q[2], "from": t0, "to": asof}


@functools.lru_cache(maxsize=32)
def _compl(cc: str) -> dict:
    """{api: the latest completion date the Full Wellbore file gives} for a county code's well bores, read from its
    file in the oil wells store and only that kept: a big county's records hold about 100 MB once read, its dates a few."""
    p = os.path.join(oilwells.DIR, f"{cc}.json.gz")
    if not os.path.exists(p):
        return {}
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        wells = (json.load(fh) or {}).get("wells") or []
    out: dict = {}
    for w in wells:
        a, c = w.get("api"), w.get("compl") or ""
        if a and c > out.get(a, ""):
            out[a] = c
    return out


def _completed(api8: str, since: str) -> bool:
    """The Full Wellbore file shows the well bore completed on or after `since` (YYYY-MM-DD)."""
    return _compl(api8[:3]).get(api8, "") >= since


def reload() -> None:
    for f in (_jobs_by_api, _horizontal_apis, play_jobs, _compl):
        f.cache_clear()


def ahead(lat, lon) -> dict | None:
    """{as_of, ff_as_of, play, jobs, rings: {5.0: {...}, 10.0: {...}}} for the horizontal wells permitted within 10 mi in
    the MONTHS to the permit file's date; None without the stores or a point, or with no such permit within 10 mi."""
    m, c = drillingpermits._load()
    fm = fracfocus.meta()
    hit = drillingpermits.within(lat, lon, max(RADII_MI) * MILE_M)
    if hit is None or not fm:
        return None
    idx, dist = hit
    asof = str(m.get("as_of") or m.get("retrieved") or "")
    if len(asof) < 10:
        return None
    end, t0 = int(asof.replace("-", "")), drillingpermits.months_before(asof, MONTHS)
    latest: dict = {}                                         # one row an API number, its latest permit, nearest first
    for j, d in zip(idx.tolist(), dist.tolist()):
        typ, hd, iss, exp = int(c["type"][j]), int(c["hd"][j]), int(c["issued"][j]), int(c["expired"][j])
        if typ not in drillingpermits.NEW_HOLE or not hd & drillingpermits.HORIZONTAL or not (t0 < iss <= end) or exp <= end:
            continue
        a = int(c["api"][j])
        if a not in latest or iss > latest[a][0]:
            latest[a] = (iss, int(c["spud"][j]), d)
    if not latest:
        return None
    jobs = _jobs_by_api()
    rings = {r: {"permitted": 0, "fracked": 0, "completed": 0, "ahead": 0, "spudded": 0} for r in RADII_MI}
    for a, (iss, spud, d) in latest.items():
        since, a8 = _iso(iss), f"{a:08d}"
        fr = jobs.get(f"42{a8}", "") >= since
        co = not fr and _completed(a8, since)
        for r in RADII_MI:
            if d < r * MILE_M:
                g = rings[r]
                g["permitted"] += 1
                g["fracked"] += fr
                g["completed"] += co
                if not (fr or co):
                    g["ahead"] += 1
                    g["spudded"] += spud > 0
    play = play_of(None, lat, lon)
    return {"as_of": asof, "ff_as_of": str(fm.get("as_of") or ""), "play": play, "jobs": play_jobs(play), "rings": rings}


def _af(gal: float) -> str:
    """Acre-feet, rounded as an estimate from a median should be: to the hundred from 1,000, the ten from 100."""
    af = gal / GAL_PER_ACRE_FOOT
    if af >= 1000:
        return f"{round(af, -2):,.0f}"
    if af >= 100:
        return f"{round(af, -1):,.0f}"
    return f"{af:,.0f}" if af >= 10 else f"{af:,.1f}"


def _mgal(gal: float) -> str:
    return f"{gal / 1e6:,.1f}"


def _ring(r: float, g: dict) -> str:
    if not g["permitted"]:
        return f"within {r:g} mi, none permitted"
    if g["permitted"] == 1:          # a lone permit is the one permitted, never "1 of the 1" or "every one of the 1"
        return (f"within {r:g} mi, the one permitted"
                + (" reached" if not g["ahead"] else ", spudded" if g["spudded"] else ", not spudded"))
    if not g["ahead"]:
        return f"within {r:g} mi, every one of the {g['permitted']:,} permitted reached"
    sp = f", {g['spudded']:,} of them spudded" if g["spudded"] else ", none of them spudded"
    return f"within {r:g} mi, {g['ahead']:,} of the {g['permitted']:,} permitted{sp}"


def clause(lat, lon) -> str | None:
    s = ahead(lat, lon)
    if not s:
        return None
    rings = "; ".join(_ring(r, s["rings"][r]) for r in RADII_MI)
    j, left = s["jobs"], [(r, s["rings"][r]["ahead"]) for r in RADII_MI if s["rings"][r]["ahead"]]
    if left and j:
        est = " and ".join(f"{_af(n * j['median'])}{' acre-feet' if k == 0 else ''} within {r:g} mi"
                           for k, (r, n) in enumerate(left))
        water = (f"; at the {s['play']} play's median job of {_mgal(j['median'])} million gallons of base water (the "
                 f"{j['n']:,} horizontal jobs disclosed with a volume that ended in the {MONTHS} months to FracFocus's file; "
                 f"the middle half {_mgal(j['p25'])} to {_mgal(j['p75'])} million), roughly {est} if each is drilled and "
                 "fracked")
    elif left and s["play"] in NAMED_PLAYS:
        water = (f"; the {s['play']} play holds fewer than {MIN_PLAY_JOBS} disclosed horizontal jobs of the {MONTHS} "
                 "months, so no median job is said and no water estimated")
    elif left:
        water = "; the parcel lies outside the plays the design read names, so no median job is said and no water estimated"
    else:
        water = ""
    return (f"frac water ahead: the horizontal wells the Railroad Commission permitted in the {MONTHS} months to its "
            f"Drilling Permit Master of {s['as_of']}, not expired, that no frac job has reached — none disclosed to "
            f"FracFocus (its file of {s['ff_as_of']}) and no completion in the Full Wellbore file since the permit — "
            f"{rings}{water} — an estimate from a median job, not a plan, a forecast of drilling or water bought; a "
            "permit may expire undrilled")
