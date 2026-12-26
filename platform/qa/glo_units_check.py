#!/usr/bin/env python3
"""Re-read the pooled_units golden rows from the General Land Office's layers of pooling agreements as held, apart from
build_glo_units.py and pooledunits.py.

    python3 platform/qa/glo_units_check.py GOLDEN.json OUT.json [RAW_DIR]    # RAW_DIR: data/water/raw/glo_units
    python3 platform/qa/glo_units_check.py --self-test

WHAT IT READS. The pages of both layers the builder kept, held to the counts of their note. Each outline is read as
served, by the arithmetic of the leases' separate reader (glo_leases_check.py): a point lies in a drawing whose edges
turn about it once, and how far off one lies is measured to its nearest side in a projection laid about the parcel's own
center.

ITS RULES are written again here, and share no function with the builder or the reader:
  * a pooled unit is a drawing typed Standard, Temporary or Unknown. One typed "iNut" is a strip along one well, but for
    a few whose sort is not known, and one typed "NUML" a whole tract that is pooled with no other: no units. Nor is a
    drawing without a number, one whose State land is all under a bay, a lake or the Gulf unless others have over a
    tenth of its acres, one of under an acre, or one far outside of its counties;
  * a unit stands that is drawn on the layer of those now and is not filed as ended. Of several over a tract the newest
    is told, the last by number where two took effect on one day; of those that no longer stand the last to end, by the
    first of the days filed as its end and as its status that is after the day it took effect and not after the reading,
    and by the day it took effect where neither is. One whose number stands elsewhere was redrawn without the tract;
  * the depths of a unit are one pair, the upper one first, or one end alone; an end of nought is none, and a unit of
    all depths that gives one all the same is told without any;
  * the State has a part in as many acres as are filed as its own, in all at 99.5 parts in 100 of the unit's; more than
    the unit's is told as none. The acres drawn are those of the land under all of its drawings on the layer, once.

WHAT IT TAKES OVER, so that its agreement says nothing about it: a drawing is wrong 5 kilometres outside of every county
filed for it, and shows no unit under an acre; the acres drawn are told where they are half as many again as the unit's
or two thirds of them; the tenth of a unit that is others'; a depth is from 500 to 30,000 ft; no unit is older than
1917; the row's 3 miles and 5 years, and that it is silent where none lies at the center, none within a mile and none of
the five years within the three. On the very side of a drawing the row puts a parcel in the unit to its east or north
alone; this reader may put it in either.

WRITES the row whole, as the line phrases it. No name is in the pages and none is printed. No request is made.

THE STORE'S PAGES. Before any row it says whether the pages held are the ones the store was built from, by the sha256
the store's meta records of them all: where they are not, a row that differs may differ by the pages.
"""
from __future__ import annotations

import datetime as _dt
import itertools
import math
import os
import sys
from typing import Callable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glo_leases_check as leases                                          # noqa: E402
import qa_common as qa                                                     # noqa: E402

RAW = os.path.join(leases.ROOT, "data", "water", "raw", "glo_units")
STORE = os.path.join(leases.ROOT, "data", "oil", "glo_units.json.gz")
MILES = 3
UNITS = {"Standard", "Temporary", "Unknown"}
HOW = {"Producing": "producing", "Held by Production": "held by production",
       "Active": "filed as active, not as producing", "Pending": "pending", "Termination Pending": "its end pending",
       "Litigation Hold": "on litigation hold", "Suspended": "suspended"}
RULE = ("by that office's sample agreement a well anywhere in a unit counts as one on each tract committed to it, so "
        "it can hold the tract's lease on the land and at the depths inside the unit, outside of them as the lease "
        "says, and what it makes is shared, by the tracts' acres in the unit, among those who own the minerals; the "
        "unit's recorded designation gives its own terms")
NOT_TITLE = ("the General Land Office's drawing, not a title opinion; a unit with no State land, river or road in "
             "it is not on the map")


def unit(a: dict, rings: list) -> bool:
    """Whether the drawing is of a pooled unit the row tells of."""
    if not a.get("LEASE_NUMBER") or not any(len(r) > 3 for r in rings):
        return False
    sort, land, drawn = str(a.get("UNIT_TYPE") or "").strip(), set(leases.lands(a)), leases.acres(rings)
    filed, states = leases.num(a.get("UNIT_TOTAL_ACRES")), leases.num(a.get("UNIT_STATE_ACRES"))
    sea = land and land <= {"02", "03", "05"} and not 0 < states < .9 * filed
    return sort in UNITS and not sea and drawn >= 1 and not leases.astray(a, rings)


def stands(layer: int, a: dict) -> bool:
    return layer == 3 and a.get("LEASE_STATUS") not in leases.OVER


def ended(a: dict, read: str) -> _dt.date | None:
    """The day a unit ended: that of its own end, or else of its status, the first of the two that is after the day the
    unit began and no later than the reading."""
    if a.get("LEASE_STATUS") not in leases.OVER:
        return None
    began, last = leases.date(a.get("EFFECTIVE_DATE")) or _dt.date.min, _dt.date.fromisoformat(read)
    for field in ("UNIT_EXPIRATION_DATE", "LEASE_STATUS_DATE"):
        day = leases.date(a.get(field))
        if day and began < day <= last:
            return day
    return None


def deep(a: dict) -> str:
    said = " ".join(str(a.get("ALL_DEPTHS") or "").split())
    if said == "Allow All Depths":                                      # told, if no depth is given all the same
        given = [x for k in ("DEPTH_FROM", "DEPTH_TO") for x in str(a.get(k) or "").split(";")]
        return "" if any(map(leases.num, given)) else " at all depths"
    if said != "Specified Depths":
        return " at some depths only" if said and "Allow All Depths" not in said else ""
    pair = [str(a.get(k) or "").strip() for k in ("DEPTH_FROM", "DEPTH_TO")]
    if any(";" in x for x in pair):
        return " at some depths only"
    top, bottom = map(leases.num, pair)
    if top and bottom:
        return (f" from {top:,.0f} to {bottom:,.0f} ft only" if top < bottom and 500 <= bottom <= 30_000 else
                " at some depths only")
    if not 500 <= (top or bottom) <= 30_000:
        return " at some depths only"
    return f" below {top:,.0f} ft only" if top else f" down to {bottom:,.0f} ft only"


def count(acres: float) -> str:
    told = leases._size(acres)
    return "1 acre" if told == "1" else f"{told} acres"


def over_all(layer: int, a: dict, drawn: list[tuple[int, dict]]) -> float:
    """The acres of the land drawn for a unit, by all of its drawings on the layer."""
    return once([f["geometry"]["rings"] for n, f in drawn if n == layer
                 and f["attributes"].get("LEASE_NUMBER") == a["LEASE_NUMBER"]
                 and unit(f["attributes"], (f.get("geometry") or {}).get("rings") or [])])


def once(drawings: list[list]) -> float:
    """The acres of the land under several drawings, which may lie over each other: the acres of them all, by the part
    that is left when land drawn twice is counted once. That part is measured in bands from west to east: between two
    heights at which no side ends or meets another, each stretch of land widens or narrows evenly."""
    if len(drawings) == 1:
        return leases.acres(drawings[0])
    sides = [(i, *sorted((p[:2], q[:2]), key=lambda c: c[1])) for i, rings in enumerate(drawings) for r in rings
             for p, q in zip(r, r[1:]) if p[1] != q[1]]
    heights = {c[1] for _i, *ends in sides for c in ends}
    for (_i, a, b), (_j, c, d) in itertools.combinations(sides, 2):
        turn = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
        if turn:
            t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / turn
            if 0 < t < 1:
                heights.add(a[1] + t * (b[1] - a[1]))
    levels, each, land = sorted(heights), 0.0, 0.0
    for low, high in zip(levels, levels[1:]):
        y, stretches = (low + high) / 2, []
        for i in range(len(drawings)):
            xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for j, a, b in sides
                        if j == i and a[1] < y < b[1])
            stretches += zip(xs[::2], xs[1::2])
        reached = -math.inf
        for west, east in sorted(stretches):
            each += (east - west) * (high - low)
            land += max(east - max(west, reached), 0.0) * (high - low)
            reached = max(reached, east)
    return sum(map(leases.acres, drawings)) * land / each


def size(a: dict, over: float) -> tuple[str, bool]:
    """(how large a unit drawn over so many acres is told as; whether that is far more than its own)."""
    filed = leases.num(a.get("UNIT_TOTAL_ACRES"))
    if not filed:
        return f"of {count(over)} as drawn", False
    less = f", {leases._size(over)} of them drawn" if filed / over > 1.5 else ""
    wide = over / filed > 1.5
    return f"of {count(filed)}" + (f", drawn over {leases._size(over)}" if wide else less), wide


def terms(a: dict, live: bool) -> str:
    began = leases.date(a.get("EFFECTIVE_DATE"))
    head = [f"GLO unit {a['LEASE_NUMBER']}"] + ([f"effective {leases._day(began)}"] if began else [])
    if live and a.get("LEASE_STATUS") in HOW:
        head.append(HOW[a["LEASE_STATUS"]])
    what = str(a.get("UNIT_MINERAL_POOLED") or "").strip().lower()
    what = f"its {what}{deep(a)}" if what in ("oil and gas", "oil", "gas") else deep(a).strip()
    of, whole = leases.num(a.get("UNIT_STATE_ACRES")), leases.num(a.get("UNIT_TOTAL_ACRES"))
    part = "" if not of or not whole or of / whole > 1.005 else (
        f"the State has a part in {count(of) if of / whole < .995 else 'all'} of it")
    return "(" + "; ".join(x for x in (", ".join(head), what, part) if x) + ")"


def rank(a: dict) -> tuple[str, int]:
    return str(leases.date(a.get("EFFECTIVE_DATE")) or ""), int(a["LEASE_NUMBER"])


def miles_off(far: float) -> str:
    miles = far / qa.MILE
    return "under 0.1 mi off" if miles < .05 else f"{miles:.1f} mi off"


def units(lat: float, lon: float, drawn: list[tuple[int, dict]], read: str) -> list[str]:
    """The pooled_units row."""
    end = _dt.date.fromisoformat(read)
    first = leases.first_day(end)
    south, west, north, east = qa.box(lat, lon, MILES)
    over: dict[str, tuple] = {}
    near: dict[str, tuple[float, dict]] = {}
    for layer, f in drawn:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings") or []
        xs, ys = [p[0] for r in rings for p in r], [p[1] for r in rings for p in r]
        if not xs or max(xs) < west or min(xs) > east or max(ys) < south or min(ys) > north or not unit(a, rings):
            continue
        n, live, far = a["LEASE_NUMBER"], stands(layer, a), leases.away(lat, lon, rings)
        if leases.turns(lon, lat, rings) and (n not in over or (live, rank(a)) > over[n][0]):
            over[n] = ((live, rank(a)), a, over_all(layer, a, drawn))
        if live and far <= MILES * qa.MILE and far < near.get(n, (math.inf,))[0]:
            near[n] = (far, a)
    new = {n for n, (_far, a) in near.items() if (d := leases.date(a.get("EFFECTIVE_DATE"))) and first <= d <= end}
    if not over and not new and all(far > qa.MILE for far, _a in near.values()):
        return []
    now = sorted((t for t in over.values() if t[0][0]), key=lambda t: t[0], reverse=True)
    past = [t for t in over.values() if not t[0][0]]
    text = [f"By the General Land Office's map of the pooled oil and gas units the State has a part in, read "
            f"{leases._day(end)}, the parcel's center "]
    if now:
        _rank, a, acres = now[0]
        said = "may lie" if all(size(x, n)[1] for _k, x, n in now) else "lies"
        brief = "temporary " if a.get("UNIT_TYPE") == "Temporary" else ""
        if len(now) == 1:
            text[0] += f"{said} in a {brief}unit {size(a, acres)[0]} {terms(a, True)}"
        else:
            wells = sum(x.get("LEASE_STATUS") == "Producing" for _k, x, _r in now)
            text[0] += f"{said} in {len(now)} units, {leases._counted(wells, len(now))} filed as producing"
            text.append(f"the newest, {f'a {brief}one ' if brief else ''}{size(a, acres)[0]} {terms(a, True)}")
    elif past:
        text[0] += "lies in none that stands now"
        _rank, a, acres = max(past, key=lambda t: (str(ended(t[1], read) or t[0][1][0]), t[0][1]))
        brief, day = "a temporary one " if a.get("UNIT_TYPE") == "Temporary" else "", ended(a, read)
        last = f"the last of the {len(past)}" if len(past) > 1 else "the one"
        filed = str(a.get("LEASE_STATUS") or "")
        if any(stands(n, f["attributes"]) and f["attributes"].get("LEASE_NUMBER") == a["LEASE_NUMBER"]
               and unit(f["attributes"], (f.get("geometry") or {}).get("rings") or []) for n, f in drawn):
            how = "still stands, but is no longer drawn there"
        elif filed in leases.OVER:
            how = f"is filed as {filed.lower()}" + (f" on {leases._day(day)}" if day else "")
        else:
            how = "is on that office's map of former units" + (
                f", though still filed as {filed.lower()}" if filed in HOW else "")
        text.append(f"{last} drawn there before, {brief}{size(a, acres)[0]} {terms(a, False)}, {how}")
    else:
        text[0] += "lies in none of them"
    rest = sorted(((far, a) for n, (far, a) in near.items() if not (n in over and over[n][0][0])), key=lambda t: t[0])
    if len(rest) == 1:
        far, a = rest[0]
        began = leases.date(a.get("EFFECTIVE_DATE"))
        text.append(f"{'another' if now else 'one'} lies {miles_off(far)}" + (
            f", effective {leases._day(began)}" if began else ""))
    elif rest:
        late = sum(a["LEASE_NUMBER"] in new for _far, a in rest)
        text.append(f"{len(rest)} {'others lie' if now else 'lie'} within {MILES} mi, the nearest "
                    f"{miles_off(rest[0][0])}" + (f", {leases._counted(late, len(rest))} effective in the "
                                                  f"{leases.YEARS} years to {leases._day(end)}" if late else ""))
    if now:
        text.append(RULE)
    return ["; ".join(text) + f" — {NOT_TITLE}"]


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    drawn, read, sha = leases.held(argv[3] if len(argv) > 3 else RAW, (3, 13))
    print(f"{len(drawn):,} drawings held, read {read}, "
          f"{sum(a['attributes'].get('UNIT_TYPE') in UNITS for _l, a in drawn):,}"
          " of them typed as units")
    meta = qa.store_meta(STORE) or {}
    recorded = [{"sha256": meta["sha256"]}] if meta.get("sha256") else []
    print("they are " + qa.same_documents([{"sha256": sha}], recorded, meta.get("retrieved"))[1])
    results = []
    for name, p in qa.parcels(golden).items():
        got = units(p["record"].get("location.lat"), p["record"].get("location.lon"), drawn, read)
        results.append(qa.compare(name, "pooled_units", p["lines"].get("pooled_units"), got, silent=not got))
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on drawings written here

def _unit(number: str, x: float, half: float = .01, /, **more) -> dict:
    """A square unit about the point (31.4, x), of so many degrees to each side: 1,042 acres at a hundredth."""
    a = {"LEASE_NUMBER": number, "LEASE_STATUS": "Producing", "EFFECTIVE_DATE": "6/3/2010", "UNIT_TYPE": "Standard",
         "UNIT_TOTAL_ACRES": "1040", "UNIT_STATE_ACRES": "26", "UNIT_MINERAL_POOLED": "Oil And Gas",
         "ALL_DEPTHS": "Allow All Depths", "LAND_TYPE": "07", "COUNTY": "Reeves"}
    return {"attributes": {**a, **more}, "geometry": {"rings": [leases._square(x, 31.4, half)]}}


def self_test(quiet: bool = False) -> int:
    """What a unit is, whether it stands, its depths and the row's phrases on drawings written here; 0 where all hold,
    a check that raises counting as one that fails."""
    fails: list[str] = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    try:
        _self_checks(ok)
    except Exception as e:                                                 # noqa: BLE001
        fails.append(f"a check raised {type(e).__name__}: {e}")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


def _self_checks(ok: Callable[..., None]) -> None:
    here, day = -103.5, "2026-12-26"

    def row(*drawn: tuple[int, dict]) -> str:
        """The row at the point, without its opening words and its caveat, which are held first."""
        got = units(31.4, here, list(drawn), day)
        return got[0].split("the parcel's center ", 1)[1].rsplit(" — ", 1)[0] if got else "silent"

    got = [unit(f["attributes"], f["geometry"]["rings"]) for f in (
        _unit("1", here), _unit("1", here, UNIT_TYPE="Temporary"), _unit("1", here, UNIT_TYPE="Unknown"),
        _unit("1", here, UNIT_TYPE="iNut"), _unit("1", here, UNIT_TYPE="NUML"),
        _unit("1", here, UNIT_TYPE=None), _unit("", here),
        _unit("1", here, LAND_TYPE="03 ; 05", UNIT_STATE_ACRES="1040"), _unit("1", here, LAND_TYPE="03 ; 07"),
        _unit("1", here, COUNTY="Webb"), _unit("1", here, COUNTY="Webb ; Reeves"), _unit("1", here, .0003),
        _unit("1", here, .00032))]
    ok(got == [True] * 3 + [False] * 5 + [True, False, True, False, True], "a strip along a well, a whole tract, a "
       "drawing without a type or a number, one under the sea, one far outside of its counties and one of under an "
       "acre are no units", got)
    got = [unit(f["attributes"], f["geometry"]["rings"]) for f in (
        *(_unit("1", here, LAND_TYPE="02", UNIT_STATE_ACRES=x) for x in ("26", "935", "936", "")),
        *(_unit("1", here, LAND_TYPE=x, UNIT_STATE_ACRES="1040") for x in ("03 ; 07", "", None)))]
    ok(got == [True, True, False, False] + [True] * 3, "one whose State land is all under the sea is a unit where "
       "others have over a tenth of it", got)
    a, b = leases._square(here, 31.4, .01), leases._square(here + .01, 31.4, .01)
    c, d = ([[x, 31.41], [x + .01, 31.4], [x, 31.39], [x - .01, 31.4], [x, 31.41]] for x in (here, here + .01))
    got = [round(once(x), 1) for x in ([[a]], [[a], [a]], [[a], [b]], [[c], [d]], [[a, c[::-1]], [c]])]
    ok(got[0] == got[1] == got[4] and abs(got[2] / got[0] - 1.5) < 1e-3 and abs(got[3] / got[0] - .875) < 1e-3,
       "land under two drawings of a unit is counted once", got)
    got = [stands(n, {"LEASE_STATUS": s}) for n, s in ((3, "Producing"), (3, None), (3, "Pending"), (3, "Expired"),
                                                       (13, "Producing"))]
    ok(got == [True, True, True, False, False], "a unit stands on the layer of those now, if not filed as ended", got)
    q = {"EFFECTIVE_DATE": "6/3/2010", "LEASE_STATUS": "Terminated"}
    got = [ended({**q, **x}, day) for x in (
        {"LEASE_STATUS_DATE": "7/4/2016"}, {"LEASE_STATUS_DATE": "7/4/2016", "UNIT_EXPIRATION_DATE": "7/1/2016"},
        {"LEASE_STATUS_DATE": "6/3/2010"}, {"LEASE_STATUS_DATE": "7/4/2016", "LEASE_STATUS": "Producing"},
        {"LEASE_STATUS_DATE": "7/4/2016", "EFFECTIVE_DATE": None}, {},
        *({"LEASE_STATUS_DATE": "7/4/2016", "UNIT_EXPIRATION_DATE": x} for x in ("6/3/2010", "12/27/2026")),
        {"LEASE_STATUS_DATE": "12/27/2026"})]
    late = _dt.date(2016, 7, 4)
    ok(got == [late, _dt.date(2016, 7, 1), None, None, late, None, late, late, None], "the day a unit ended is its own "
       "end's, else its status's, and never the day it began nor one to come", got)
    got = [deep({"ALL_DEPTHS": t, "DEPTH_FROM": x, "DEPTH_TO": y}) for t, x, y in (
        ("Allow All Depths", "0", "0"), ("Specified Depths", "8000", "9000.4"), ("Specified Depths", "0", "9000"),
        ("Specified Depths", "8000", "0"), ("Specified Depths", None, None), ("Specified Depths", "9000", "8000"),
        ("Specified Depths", "0", "100"), ("Specified Depths", "0 ; 6932", "6768"), ("Specified Depths", "0", "40000"),
        ("All Depths Save and Except", "0", "9000"), ("Allow All Depths ; Specified Depths", "0", "9000"),
        (None, "", ""), ("Allow All Depths", "0", "9000"), ("Allow All Depths", "8000 ; 9000", ""))]
    some = " at some depths only"
    ok(got == [" at all depths", " from 8,000 to 9,000 ft only", " down to 9,000 ft only", " below 8,000 ft only"]
       + [some] * 6 + [""] * 4, "one pair of depths or one end is told, several and those left out are not, nor all of "
       "them where one is given", got)

    one = "in a unit of 1,040 acres (GLO unit 7, effective June 3, 2010, producing; its oil and gas at all depths; "
    part = "the State has a part in 26 acres of it"
    got = units(31.4, here, [(3, _unit("7", here))], day)
    ok(got == [f"By the General Land Office's map of the pooled oil and gas units the State has a part in, read "
               f"December 26, 2026, the parcel's center lies {one}{part}); {RULE} — {NOT_TITLE}"],
       "a unit over the point", got)
    got = [row((3, _unit("7", here, **x))).split(f"; {RULE}")[0] for x in (
        {"UNIT_STATE_ACRES": "1036"}, {"UNIT_STATE_ACRES": "1030"}, {"UNIT_STATE_ACRES": "0"},
        {"UNIT_STATE_ACRES": "0.54"}, {"UNIT_STATE_ACRES": "1"}, {"UNIT_STATE_ACRES": "1050"},
        {"UNIT_TOTAL_ACRES": "1600"},
        {"UNIT_TOTAL_ACRES": "600", "UNIT_TYPE": "Temporary", "LEASE_STATUS": "Active"},
        {"UNIT_TOTAL_ACRES": "", "EFFECTIVE_DATE": "", "LEASE_STATUS": "", "UNIT_MINERAL_POOLED": "Unknown"},
        {"UNIT_MINERAL_POOLED": "Gas", "ALL_DEPTHS": "", "LEASE_STATUS": "Held by Production"},
        {"LEASE_STATUS": "Litigation Hold"})]
    ok(got == [f"lies {one}{part.replace('26 acres', 'all')})", f"lies {one}{part.replace('26', '1,030')})",
               f"lies {one[:-2]})", f"lies {one}{part.replace('26', '0.54')})",
               f"lies {one}{part.replace('26 acres', '1 acre')})", f"lies {one[:-2]})",
               f"lies {one.replace('1,040 acres', '1,600 acres, 1,042 of them drawn')}{part})",
               "may lie in a temporary unit of 600 acres, drawn over 1,042 (GLO unit 7, effective June 3, 2010, filed "
               f"as active, not as producing; its oil and gas at all depths; {part})",
               "lies in a unit of 1,042 acres as drawn (GLO unit 7; at all depths)",
               f"lies in a unit of 1,040 acres (GLO unit 7, effective June 3, 2010, held by production; its gas; "
               f"{part})", f"lies {one.replace('producing', 'on litigation hold')}{part})"],
       "the State's part, a unit drawn far too large or for a part of it, and one that files little", got)
    got = [row(*x).split("; its oil")[0] for x in (
        [(3, _unit("7", here, UNIT_TOTAL_ACRES="2080")), (3, _unit("7", here + .03, UNIT_TOTAL_ACRES="2080"))],
        [(3, _unit("7", here, UNIT_TOTAL_ACRES="2080")), (13, _unit("7", here + .03, UNIT_TOTAL_ACRES="2080"))])]
    ok(got == ["lies in a unit of 2,080 acres (GLO unit 7, effective June 3, 2010, producing",
               "lies in a unit of 2,080 acres, 1,042 of them drawn (GLO unit 7, effective June 3, 2010, producing"],
       "the acres drawn are those of all of a unit's drawings on its layer", got)

    two = [(3, _unit("8", here, EFFECTIVE_DATE="6/3/2020", LEASE_STATUS="Active", UNIT_TYPE="Temporary",
                     UNIT_TOTAL_ACRES="500")), (3, _unit("7", here)), (13, _unit("9", here, EFFECTIVE_DATE="6/3/2022"))]
    got = [row(*two), row(two[1], (3, _unit("10", here))), row(two[0], (3, _unit("6", here, UNIT_TOTAL_ACRES="500")))]
    ok([x.split("; its oil")[0] for x in got] == [
        "lies in 2 units, 1 of them filed as producing; the newest, a temporary one of 500 acres, drawn over 1,042 "
        "(GLO unit 8, effective June 3, 2020, filed as active, not as producing",
        "lies in 2 units, both filed as producing; the newest, of 1,040 acres (GLO unit 10, effective June 3, 2010, "
        "producing",
        "may lie in 2 units, 1 of them filed as producing; the newest, a temporary one of 500 acres, drawn over 1,042 "
        "(GLO unit 8, effective June 3, 2020, filed as active, not as producing"],
       "of several units the newest is told, the last by number of one day, and how many produce", got)

    old = [(13, _unit(n, here, EFFECTIVE_DATE=x, LEASE_STATUS=s, LEASE_STATUS_DATE=y)) for n, x, s, y in (
        ("1", "6/3/2001", "Terminated", "7/4/2016"), ("2", "6/3/2005", "Expired", "6/3/2005"),
        ("3", "6/3/2002", "Producing", "7/4/2020"))]
    got = [row(*old), row(*old[1:]), row(old[2]), row((3, _unit("4", here, LEASE_STATUS="Cancelled",
                                                                LEASE_STATUS_DATE="7/4/2018"))),
           row(old[2], (3, _unit("3", here + .08)))]
    what = f"its oil and gas at all depths; {part})"
    ok(got == ["lies in none that stands now; the last of the 3 drawn there before, of 1,040 acres (GLO unit 1, "
               f"effective June 3, 2001; {what}, is filed as terminated on July 4, 2016",
               "lies in none that stands now; the last of the 2 drawn there before, of 1,040 acres (GLO unit 2, "
               f"effective June 3, 2005; {what}, is filed as expired",
               f"lies in none that stands now; the one drawn there before, of 1,040 acres (GLO unit 3, effective June "
               f"3, 2002; {what}, is on that office's map of former units, though still filed as producing",
               "lies in none that stands now; the one drawn there before, of 1,040 acres (GLO unit 4, effective "
               f"June 3, 2010; {what}, is filed as cancelled on July 4, 2018",
               "lies in none that stands now; the one drawn there before, of 1,040 acres (GLO unit 3, effective June "
               f"3, 2002; {what}, still stands, but is no longer drawn there"],
       "of former units the last to end is told, and one filed as producing on the map of the former ones; and one "
       "that stands elsewhere now", got)

    def by(off: float, n: str = "11", **more) -> tuple[int, dict]:         # so many degrees from the point to its side
        return 3, _unit(n, here + off + .01, **more)

    got = [row(x) for x in (by(.016), by(.018), by(.018, EFFECTIVE_DATE="12/26/2021"),
                            by(.018, EFFECTIVE_DATE="12/25/2021"), by(.018, EFFECTIVE_DATE="12/27/2026"),
                            by(.05, EFFECTIVE_DATE="6/3/2024"), by(.052, EFFECTIVE_DATE="6/3/2024"), by(.0004),
                            by(.016, LEASE_STATUS="Expired"), by(.016, UNIT_TYPE="NUML"),
                            by(.016, EFFECTIVE_DATE=""))]
    ok(got == ["lies in none of them; one lies 0.9 mi off, effective June 3, 2010", "silent",
               "lies in none of them; one lies 1.1 mi off, effective December 26, 2021", "silent", "silent",
               "lies in none of them; one lies 3.0 mi off, effective June 3, 2024", "silent",
               "lies in none of them; one lies under 0.1 mi off, effective June 3, 2010", "silent", "silent",
               "lies in none of them; one lies 0.9 mi off"],
               "one within a mile is told, one farther off only if new, and "
       "none beyond three", got)
    got = [row(by(.04), by(.03, "12", EFFECTIVE_DATE="6/3/2024"), by(.05, "13"),
         by(.02, "12", EFFECTIVE_DATE="6/3/2024")),
           row(by(.016), by(.018, "12")), row((3, _unit("7", here)), by(.016), by(.03, "12")),
           row((3, _unit("7", here)), by(.04)), row(*old[:1], by(.04, EFFECTIVE_DATE="6/3/2025"))]
    got = [x.split(f"{part}); ")[-1].split(f"; {RULE}")[0] for x in got]
    ok(got == ["lies in none of them; 3 lie within 3 mi, the nearest 1.2 mi off, 1 of them effective in the 5 years "
               "to December 26, 2026", "lies in none of them; 2 lie within 3 mi, the nearest 0.9 mi off",
               "2 others lie within 3 mi, the nearest 0.9 mi off", "another lies 2.4 mi off, effective June 3, 2010",
               got[4]] and got[4].endswith("July 4, 2016; one lies 2.4 mi off, effective June 3, 2025"),
       "the units about the point are counted by number, by the nearest of their land", got)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
