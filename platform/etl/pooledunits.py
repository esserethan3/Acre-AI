"""The pooled oil and gas units at a parcel and near it — the `pooled_units` site line, at render time.

    data/oil/glo_units.json.gz (build_glo_units.py): the units the State has a part in, as the General Land Office (GLO)
    draws them, those that stand now and the former ones, with the day each took effect, its acres, minerals and depths

A well anywhere in a unit counts as one on each tract committed to it. So a tract with no well of its own may still be
held under lease, for the land and the depths inside the unit, and what the unit makes is shared, by the tracts' acres
in it, among those who own the minerals; the wells' own lines cannot say so. The words for what a unit does follow the
State's sample agreement, which the builder's header quotes: a unit's own recorded designation gives its terms.

The line tells the unit that the parcel's center lies in: its acres, the day it took effect, whether it is filed as
producing, its minerals and depths, and in how many of its acres the State has a part; of several, as units of other
depths lie one over the other, how many there are, how many of them are filed as producing, and the newest. Where none
stands there now it tells how the last one ended, or that it stands and was redrawn without that land, or as what it is
filed though it is mapped with the former ones. And it counts the units within three miles, and those of the last five
years among them: a tract reaches past its center, and where units are being formed wells are being drilled. Of the
92,183 rows of October's list of large tracts 1,666 have their center in a unit that stands, 422 in a former one
alone, and 5,833 more have one within a mile or a new one within three. At 7,031 with only an older one, one to three
miles off, it is silent, as at the rest.

WHAT IT IS NOT. The GLO's own drawing, not a title opinion: which tracts are committed to a unit its recorded
designation says. A unit with no State land, river or road in it is not on the map, so the count is the least there
are, and silence is no sign that a tract is in none. No name is in the store.
"""
from __future__ import annotations

import functools
import os

import packedrows
import stateleases as sl

ROOT = sl.ROOT
PATH = os.path.join(ROOT, "data", "oil", "glo_units.json.gz")
MILES, YEARS = 3, 5
MAP_NOT = ("the General Land Office's drawing, not a title opinion; a unit with no State land, river or road in it is "
           "not on the map")
MEANS = ("by that office's sample agreement a well anywhere in a unit counts as one on each tract committed to it, so "
         "it can hold the tract's lease on the land and at the depths inside the unit, outside of them as the lease "
         "says, and what it makes is shared, by the tracts' acres in the unit, among those who own the minerals; the "
         "unit's recorded designation gives its own terms")
HOLDS = ("Producing", "Held by Production")             # so filed, a unit holds the leases in it, by that office's word
_HOW = {"Producing": "producing", "Held by Production": "held by production",
        "Active": "filed as active, not as producing", "Pending": "pending", "Termination Pending": "its end pending",
        "Litigation Hold": "on litigation hold", "Suspended": "suspended"}


@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    """(the store, its drawings packed, or {} without it; the drawings of the units that stand, without their outlines;
    the sides of those outlines)."""
    stands: list[bool] = []
    d = {} if not os.path.exists(PATH) else packedrows.load(
        PATH, "units", fields="meta/fields", corners=packedrows.ringed, each=lambda rs: stands.extend(map(_now, rs)))
    now = [dict(d["units"][i]) for i, x in enumerate(stands) if x]
    return d, now, sl._sides([r.pop("rings") for r in now])


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def _now(r: dict) -> bool:
    """Whether the unit stands: drawn so, and not filed as ended."""
    return bool(r["active"]) and r["status"] not in sl._ENDED


def _new(r: dict) -> tuple:
    return r["dated"] or "", int(r["number"])


def at(lat, lon) -> list[dict]:
    """The units drawn over the point, each number once: those that stand first, the newest first within each."""
    p, rows = sl._point(lat, lon), _load()[0].get("units")
    if p is None or not rows:
        return []
    la, lo = p
    got = [r for r in (rows[i] for i in packedrows.touching(rows, lo, la, lo, la)) if sl._in(lo, la, r["rings"])]
    out: dict = {}
    for r in sorted(got, key=lambda r: (_now(r), *_new(r)), reverse=True):
        out.setdefault(r["number"], r)
    return list(out.values())


def near(lat, lon) -> list[tuple[dict, float]]:
    """[(unit, metres)] of the units that stand with land within MILES, nearest first: 0 where one holds the point."""
    p = sl._point(lat, lon)
    _d, now, sides = _load()
    return [] if p is None or not now else sl.nearest(*p, now, sides, MILES * sl.pointgrid.MILE_M)


def over(lat, lon) -> list[str]:
    """The numbers of the units that stand over the point, the newest first."""
    return [r["number"] for r in at(lat, lon) if _now(r)]


def produces(lat, lon) -> bool:
    """Whether a unit stands over the point that is filed as producing, or as held by production."""
    return any(_now(r) and r["status"] in HOLDS for r in at(lat, lon))


def named(numbers: list[str]) -> str:
    """How a letter names units: (its unit 1856), (its units 8, 7 and 9)."""
    return f"its unit {numbers[0]}" if len(numbers) == 1 else f"its units {', '.join(numbers[:-1])} and {numbers[-1]}"


def _depths(r: dict) -> str:
    a, b = r["depth_from"], r["depth_to"]
    if r["depths"] != "some":
        return " at all depths" if r["depths"] == "all" else ""
    if not (a or b):
        return " at some depths only"
    return (f" from {a:,.0f} to {b:,.0f} ft only" if a and b else f" down to {b:,.0f} ft only" if b else
            f" below {a:,.0f} ft only")


def _states(r: dict) -> str | None:
    """In how much of the unit the State has a part: it may be the surface, the minerals or a royalty alone."""
    n, of = r["state_acres"], r["acres"]
    if not n or not of or n > 1.005 * of:                                    # more than the unit has is no part of it
        return None
    return f"the State has a part in {'all' if n >= 0.995 * of else _some(n)} of it"


def _some(acres: float) -> str:
    n = sl._acres(acres)
    return f"{n} acre{'s' * (n != '1')}"


def _size(r: dict) -> str:
    """How large the unit is: by the acres filed, and those drawn where they are far more or far fewer."""
    drawn = r["drawn_acres"]
    if not r["acres"]:
        return f"of {_some(drawn)} as drawn"
    return f"of {_some(r['acres'])}" + (f", drawn over {sl._acres(drawn)}" if _wide(r) else
                                        f", {sl._acres(drawn)} of them drawn" if r["acres"] > sl.WIDE * drawn else "")


def _one(r: dict) -> str:
    """A unit told among others: its size, and whether it is a temporary one."""
    return "a temporary one " * (r["kind"] == "temporary") + _size(r)


def _wide(r: dict) -> bool:
    """Whether far more is drawn for the unit than its acres, so that it may not hold all of it."""
    return bool(r["acres"]) and r["drawn_acres"] > sl.WIDE * r["acres"]


def _told(r: dict, how: bool = True) -> str:
    """A unit's terms: (GLO unit 7927, effective May 9, 2016, producing; its gas from 8,000 to 9,000 ft only; ...)."""
    first = [f"GLO unit {r['number']}", r["dated"] and f"effective {sl._day(r['dated'])}",
             how and _HOW.get(r["status"] or "")]
    what = f"its {r['minerals']}{_depths(r)}" if r["minerals"] else _depths(r).strip()
    return "(" + "; ".join(x for x in (", ".join(x for x in first if x), what, _states(r)) if x) + ")"


def _ended(r: dict) -> str:
    """What became of a unit drawn over the parcel before: that it stands, redrawn without it; or how it ended, as
    filed; or that it is mapped with the former ones, and as what it is filed all the same."""
    if any(x["number"] == r["number"] for x in _load()[1]):
        return "still stands, but is no longer drawn there"
    how = sl._ENDED.get(r["status"] or "")
    if how:
        return f"is filed as {how}" + (f" on {sl._day(r['ended'])}" if r["ended"] else "")
    return "is on that office's map of former units" + (
        f", though still filed as {r['status'].lower()}" if r["status"] else "")


def line(lat, lon) -> str | None:
    """The pooled_units line."""
    got, by, read = at(lat, lon), near(lat, lon), meta().get("retrieved")
    new = {r["number"] for r, _d in by if read and sl._began(read, YEARS) <= (r["dated"] or "") <= read}
    if not got and not new and not any(d <= sl.pointgrid.MILE_M for _r, d in by):
        return None
    now, past = [r for r in got if _now(r)], [r for r in got if not _now(r)]
    text = "By the General Land Office's map of the pooled oil and gas units the State has a part in"
    text += (f", read {sl._day(read)}" if read else "") + ", the parcel's center "
    if now:
        r = now[0]
        lies = "may lie" if all(map(_wide, now)) else "lies"
        if len(now) == 1:
            text += f"{lies} in a {'temporary ' * (r['kind'] == 'temporary')}unit {_size(r)} {_told(r)}"
        else:
            wells = sl._of(sum(x["status"] == "Producing" for x in now), len(now))
            text += f"{lies} in {len(now)} units, {wells} filed as producing; the newest, {_one(r)} {_told(r)}"
    else:
        text += "lies in none that stands now" if past else "lies in none of them"
        if past:
            r = max(past, key=lambda r: (r["ended"] or r["dated"] or "", *_new(r)))
            text += (f"; the {'last of the ' + str(len(past)) if len(past) > 1 else 'one'} drawn there before, "
                     f"{_one(r)} {_told(r, how=False)}, {_ended(r)}")
    others = [(r, d) for r, d in by if r["number"] not in {x["number"] for x in now}]
    if others:
        # none of them holds the parcel: one with a side on it lies beside it
        n, off, late = len(others), sl._off(others[0][1] or 1.0), sum(r["number"] in new for r, _d in others)
        if n == 1:
            text += f"; {'another' if now else 'one'} lies {off}"
            text += f", effective {sl._day(others[0][0]['dated'])}" if others[0][0]["dated"] else ""
        else:
            text += f"; {n} {'others ' * bool(now)}lie within {MILES} mi, the nearest {off}"
            text += f", {sl._of(late, n)} effective in the {YEARS} years to {sl._day(read)}" if read and late else ""
    if now:
        text += f"; {MEANS}"
    return f"{text} — {MAP_NOT}"
