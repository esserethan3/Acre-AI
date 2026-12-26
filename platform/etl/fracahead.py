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
import os
import statistics
import sys
from array import array
from bisect import bisect_right

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drillingpermits                                                     # noqa: E402
import fracfocus                                                           # noqa: E402
import oilwells                                                            # noqa: E402
import packedrows                                                          # noqa: E402
from oildesign import play_of                                              # noqa: E402

MILE_M = drillingpermits.MILE_M
RADII_MI = (5.0, 10.0)
TEXAS = 42_00_000000                # the state's code before a county's three digits and a well's five
MONTHS = 24                        # the permits issued, and the play's jobs ended, in the 24 months to each file's date
MIN_PLAY_JOBS = 50                 # a play's median job is said from this many disclosed horizontal jobs
GAL_PER_ACRE_FOOT = fracfocus.GAL_PER_ACRE_FOOT
NAMED_PLAYS = ("Permian (Midland)", "Permian (Delaware)", "Permian (shelf and platform)", "Eagle Ford", "Haynesville",
               "Barnett")


def _iso(v: int) -> str:
    s = f"{int(v):08d}"
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


@functools.lru_cache(maxsize=1)
def _jobs_by_api() -> tuple:
    """(API numbers in order, the latest day a job ended that is disclosed for each: yyyymmdd), every job of the store,
    placed or not."""
    import numpy as np
    c = fracfocus.columns()
    if not c:
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int32)
    order = np.lexsort((c["end"], c["api"]))
    a, e = c["api"][order], c["end"][order]
    last = (a > 0) & (e > 0) & np.append(a[1:] != a[:-1], True)
    return a[last], e[last]


def _last_job(api: int) -> int:
    """The latest day a job ended that is disclosed for an API number (ten digits), 0 where none is."""
    apis, ends = _jobs_by_api()
    i = int(apis.searchsorted(api))
    return int(ends[i]) if i < len(apis) and apis[i] == api else 0


@functools.lru_cache(maxsize=1)
def _horizontal_apis():
    """The API numbers (ten digits, an array in order) a horizontal new-hole permit of the permit file's ten years was
    issued for, placed or not: the store keeps the permits it found no position for in its meta (`unplaced`,
    drilling-permits-2), so a well the GIS viewer does not map still has its jobs counted in its play."""
    import numpy as np
    m, c = drillingpermits._load()
    if not m:
        return np.zeros(0, dtype=np.int64)
    keep = np.isin(c["type"], drillingpermits.NEW_HOLE) & ((c["hd"] & drillingpermits.HORIZONTAL) > 0)
    u = m.get("unplaced") or {}
    rest = {int(a) for a, t, h in zip(u.get("api") or [], u.get("type") or [], u.get("hd") or [])
            if str(t).isdigit() and int(t) in drillingpermits.NEW_HOLE and int(h) & drillingpermits.HORIZONTAL}
    return np.array(sorted({TEXAS + int(a) for a in set(np.unique(c["api"][keep]).tolist()) | rest}), dtype=np.int64)


@functools.lru_cache(maxsize=1)
def _by_play() -> tuple:
    """({play: the base water (gallons) of each of its horizontal jobs disclosed with a volume that ended in the MONTHS
    to FracFocus's file, each job in the play where it lies}, the first day (yyyymmdd) of those months, the file's own
    date); ({}, 0, "") without the stores."""
    asof = str(fracfocus.meta().get("as_of") or "")
    c = fracfocus.columns()
    if len(asof) < 10 or not c:
        return {}, 0, ""
    import numpy as np
    t0, end = drillingpermits.months_before(asof, MONTHS), int(asof[:10].replace("-", ""))
    water = c["water_gal"]
    of = np.nonzero(c["measured"] & c["clear"] & (np.nan_to_num(water) != 0) & (c["end"] > t0) & (c["end"] <= end)
                    & np.isin(c["api"], _horizontal_apis()) & ~np.isnan(c["lat"]) & ~np.isnan(c["lon"]))[0]
    out: dict = {}
    for g, la, lo in zip(water[of].tolist(), c["lat"][of].tolist(), c["lon"][of].tolist()):
        out.setdefault(play_of(None, la, lo), []).append(g)
    return out, t0, asof


def play_jobs(play: str) -> dict | None:
    """{n, p25, median, p75, from, to} of the base water (gallons) of the play's jobs (_by_play); None under
    MIN_PLAY_JOBS jobs, for a place outside the named plays, or without the stores."""
    if play not in NAMED_PLAYS:
        return None
    by, t0, asof = _by_play()
    gal = by.get(play) or []
    if len(gal) < MIN_PLAY_JOBS:
        return None
    q = statistics.quantiles(gal, n=4)
    return {"n": len(gal), "p25": q[0], "median": statistics.median(gal), "p75": q[2], "from": _iso(t0), "to": asof}


def _day(filed: str | None) -> int:
    """A filed date as a number that sorts as its text does: 2025-11-15 as 20251115, a month alone as 20251100."""
    return int((filed or "0").replace("-", "").ljust(8, "0"))


@functools.lru_cache(maxsize=32)
def _compl(cc: str) -> tuple:
    """(the API numbers of a county code's well bores in order, the completion date the Full Wellbore file gives each,
    _day), read from its file in the oil wells store and only that kept."""
    got: list = []
    p = os.path.join(oilwells.DIR, f"{cc}.json.gz")
    if os.path.exists(p):
        packedrows.load(p, "wells", kept=False, each=lambda ws: got.extend(
            (int(w["api"]), _day(w.get("compl"))) for w in ws if w.get("api")))
    got.sort()
    return array("I", (a for a, _d in got)), array("I", (d for _a, d in got))


def _completed(api8: str, since: str) -> bool:
    """The Full Wellbore file shows the well bore completed on or after `since` (YYYY-MM-DD)."""
    apis, days = _compl(api8[:3])
    i = bisect_right(apis, int(api8)) - 1                      # a number filed twice: the later of its dates
    return i >= 0 and apis[i] == int(api8) and days[i] >= _day(since)


def reload() -> None:
    for f in (_jobs_by_api, _horizontal_apis, _by_play, _compl):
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
    rings = {r: {"permitted": 0, "fracked": 0, "completed": 0, "ahead": 0, "spudded": 0} for r in RADII_MI}
    for a, (iss, spud, d) in latest.items():
        since, a8 = _iso(iss), f"{a:08d}"
        fr = _last_job(TEXAS + a) >= iss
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
