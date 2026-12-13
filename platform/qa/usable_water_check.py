"""A reader for the usable-water row's protection letters, H-15 reports and plugging records, apart from
build_protection_depths.py and protectiondepths.py: RRC's Full Wellbore file as held, and the positions RRC publishes,
read live (2026-12-13).

    python3 platform/qa/usable_water_check.py platform/etl/golden/oilfield_parcels.json \\
        data/water/raw/rrc_wellbore/dbf900.txt.gz OUT.json
    python3 platform/qa/usable_water_check.py --self-test

WHAT IT READS.
    dbf900     the Full Wellbore file `build_protection_depths.py --fetch` keeps, held to the size its download note
               gives. Of each record the two-byte segment code, and then only these columns, where the Well Bore tape
               manual (wba091) lays them out:
                 01  the root: the API number (3-10) and the plug flag (91)
                 03  a completion filing: its three dates (32-39, 40-47, 48-55)
                 11  WBFRESH: the letter's date (6-13), the field-rule code (14), the interval's top (15-18) and its
                     bottom (19-22)
                 13  WBNEWLOC: the WGS84 latitude (133-142) and longitude (143-152)
                 14  WBPLUG, a W-3: the date it reached RRC (3-10), the date plugged (11-18), the bore's total depth
                     (19-23), the depth of usable water (132-136), the four usable-water zones' tops (137-156) and
                     bottoms (157-176), the non-drillable material flag (177), and the state-funded plugging number
                     (220-226) only for whether one is given
                 16  WBPLREC, a plug: its measured top (11-15), its bottom (16-20) and its calculated top (21-25)
                 23  WBH15: the test date (62-69), the base of usable water (70-75), the test type (76), the top of
                     fluid (77-82) and the fluid test's kind (83)
               and nothing else: no operator, lease, well or field, no cementing company, no remarks.
    positions  RRC's GIS viewer and its bottom locations on the Texas Open Data Portal, live, as well_tests_check.py
               reads them: the API numbers each maps in the box around a parcel, then each bore's own point by its
               API number.

THE RULES IT READS BY.
    A bore    is a root's API number, eight digits; a root repeating one adds to that bore's records. It sits at its
              surface hole on layer 9, else at the file's own position for it (segment 13, the sign over-punched in
              each number's last character, the longitude taken west, inside Texas's box) where no bottom location
              lies more than 5 mi from that, else at its bottom location. It is near a parcel where it lies less than
              2 mi from the centroid on the GRS80 ellipsoid, and the nearest of two as near is the lower API number.
    A letter  is a WBFRESH record whose top and bottom are digits and whose bottom is not 0, one repeating another of
              its bore read once. Its date is a calendar date from 1919-01-01 to the day the file was downloaded, else
              none. A bore's depth is the deepest bottom of its latest dated letter, else its deepest bottom.
    An H-15   gives a base where columns 70-75 are digits and not 0. A bore's report is the first in the file's order
              whose base is no deeper than the deepest bottom any letter in the file gives. Its test date is a calendar
              date no later than the download, else none.
    A W-3     is dated by its date plugged, else the date it reached RRC, each a calendar date no later than the
              download. A bore's W-3 is its latest by that date, of two alike the later in the file, and it is read
              where it reports a plug and the bore is gone by its own records: a root marked plugged ('Y'), a month
              plugged on file, and no completion filing dated in a later month (a month is read from a date field whose
              eight digits give a year from 1900 to 2035 and a month from 1 to 12). A plug's top is the measured one,
              else the calculated one, and a depth of 0 is none. A zone is a slot whose top or bottom is not 0, a
              slot that is not digits passed over, and it is read at its bottom where that is given at or below its
              top.
    A plug    lies across a depth where its top is at or above it and its bottom at or below it, in that order. One
              with a depth missing, or its top below its bottom, that could lie across the depth makes the bore one
              that could. Else the plugs lie around the depth, above it or below it. A depth below the bore's own
              total depth on the same W-3 is not read against the plugs.

The three clauses are written whole, as the row gives them, beside their figures one by one, and held to the row text
the golden file keeps (qa_common). A clause the reader finds nothing for must be absent from the row. A file later than
the one the store was built on can carry records the store lacks: a difference with that cause is for a person to read.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import os
import re
import statistics
import sys
from collections import Counter
from typing import Any, Callable, Iterable, Sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qc                                                    # noqa: E402
import well_tests_check as wtc                                            # noqa: E402

ROW = "usable_water_bound"
STORE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water",
                     "protection_depths.json.gz")
REC = 247
RADIUS_MI, OWN_REACH_MI = 2.0, 5.0
EARLIEST_LETTER, EARLIEST = "1919-01-01", "0001-01-01"
TEXAS = (25.5, 36.8, -106.9, -93.3)                 # south, north, west, east
PLUS, MINUS = "{ABCDEFGHI", "}JKLMNOPQR"            # a zoned number's last digit with its sign over-punched
KEPT_SEGMENTS = frozenset((b"03", b"14", b"16", b"23"))
ACROSS, MAYBE, AROUND, ABOVE, BELOW, DEEPER, NONE = "across", "maybe", "around", "above", "below", "deeper", "none"
MISSED = (AROUND, ABOVE, BELOW)
KIND = {"F": "a fluid level test", "M": "a mechanical integrity test"}
HOW = {"W": "wire line test", "S": "sonic survey", "V": "visual test", "O": "another kind of test"}
MARKS = {"letters": "usable-water protection on file:", "h15": "H-15 reports on file:", "plugs": "plugs on file:"}


# ---------------------------------------------------------------- the file's fields
def day(s: str, first: str, last: str) -> str | None:
    """CCYYMMDD as YYYY-MM-DD where it is a calendar date from `first` to `last`."""
    if len(s) != 8 or not s.isdigit():
        return None
    try:
        d = dt.date(int(s[:4]), int(s[4:6]), int(s[6:8])).isoformat()
    except ValueError:
        return None
    return d if first <= d <= last else None


def month(s: str) -> str | None:
    """A date field's month, YYYY-MM, where its eight digits give a year from 1900 to 2035 and a month from 1 to 12."""
    s = s.strip()
    if len(s) != 8 or not s.isdigit() or not (1900 <= int(s[:4]) <= 2035 and 1 <= int(s[4:6]) <= 12):
        return None
    return f"{s[:4]}-{s[4:6]}"


def ft(s: str) -> int | None:
    """A depth field: None for 0 or a field that is not digits."""
    s = s.strip()
    return (int(s) or None) if s.isdigit() else None


def degrees(s: str) -> float | None:
    """S9(3)V9(7), ten characters with the sign over-punched in the last; None for 0 or what is not such a number."""
    s = s.strip()
    if len(s) != 10 or not s[:9].isdigit():
        return None
    last = s[9]
    if last.isdigit():
        digit, sign = last, 1
    elif last in PLUS:
        digit, sign = str(PLUS.index(last)), 1
    elif last in MINUS:
        digit, sign = str(MINUS.index(last)), -1
    else:
        return None
    v = int(s[:9] + digit) / 1e7
    return sign * v if v else None


def position(raw: bytes) -> tuple[float, float] | None:
    """A segment 13's WGS84 point, the longitude taken west; None where either number is missing or it lies outside
    Texas's box."""
    r = raw.decode("latin-1")
    lat, lon = degrees(r[132:142]), degrees(r[142:152])
    if not (lat and lon):
        return None
    lon = -abs(lon)
    return (lat, lon) if TEXAS[0] <= lat <= TEXAS[1] and TEXAS[2] <= lon <= TEXAS[3] else None


def scan(lines: Iterable[bytes], wanted: set[str], boxes: list[tuple[float, float, float, float]],
         counts: Counter) -> tuple[dict[str, list[list[bytes]]], dict[str, tuple[float, float]], int]:
    """({API: its roots' records, a list a root}, {API: its own position}, the deepest bottom any letter in the file
    gives) over one pass: a bore is kept where its API number is wanted or its own position lies in a box (south,
    west, north, east)."""
    kept: dict[str, list[list[bytes]]] = {}
    own: dict[str, tuple[float, float]] = {}
    cap = 0
    api: str | None = None
    buf: list[bytes] = []
    pos: tuple[float, float] | None = None
    first = True

    def flush() -> None:
        if api is None:
            return
        if api in wanted or (pos is not None and any(s <= pos[0] <= n and w <= pos[1] <= e for s, w, n, e in boxes)):
            kept.setdefault(api, []).append(buf)
            if pos is not None:
                own[api] = pos                                  # the last a bore gives stands

    for raw in lines:
        seg = raw[:2]
        if first:
            if seg != b"01":
                raise SystemExit("the Full Wellbore file does not open with a root segment (01), as wba091 lays it out")
            first = False
        if seg == b"01":
            flush()
            a = raw[2:10]
            api = a.decode("ascii") if a.isdigit() else None
            buf, pos = [raw], None
            counts["roots" if api else "roots_without_an_api_number"] += 1
        elif api is None:
            continue
        elif seg == b"11":
            buf.append(raw)
            counts["wbfresh_records"] += 1
            t, b = raw[14:18].strip(), raw[18:22].strip()
            if t.isdigit() and b.isdigit() and int(b) > cap:
                cap = int(b)
        elif seg == b"13":
            pos = position(raw) or pos
        elif seg in KEPT_SEGMENTS:
            buf.append(raw)
    flush()
    return kept, own, cap


def plug_class(depth: int | None, td: int | None, plugs: Sequence[tuple[int | None, int | None]]) -> str:
    """Where a bore's plugs lie against a depth (the module's rule for a plug)."""
    if not depth:
        return NONE
    if td and depth > td:
        return DEEPER
    across = maybe = above = below = False
    for top, bottom in plugs:
        if top is not None and bottom is not None:
            if min(top, bottom) <= depth <= max(top, bottom):
                if top <= bottom:
                    across = True
                else:
                    maybe = True
            elif max(top, bottom) < depth:
                above = True
            else:
                below = True
        elif bottom is not None:
            if bottom < depth:
                above = True
            else:
                maybe = True
        elif top is not None:
            if top > depth:
                below = True
            else:
                maybe = True
        else:
            maybe = True
    return ACROSS if across else MAYBE if maybe else AROUND if above and below else ABOVE if above else BELOW


def bore_of(blocks: list[list[bytes]], got: str, cap: int) -> dict[str, Any]:
    """One bore as read from its roots' records: {letters: [(top, bottom, date or None, rule 1/0)], depth (0 with no
    letter), years of its dated letters, rules (whether any letter says field rules apply), w3 (its latest W-3 where
    it reports a plug and the bore is gone by its own records, else None), h15 (its report, else None)}."""
    marked = False
    letters: set[tuple[int, int, str | None, int]] = set()
    w3s: list[dict[str, Any]] = []
    filed: str | None = None
    h15: list[dict[str, Any]] = []
    for buf in blocks:
        last: dict[str, Any] | None = None                     # a plug belongs to the W-3 before it under one root
        for raw in buf:
            r = raw.rstrip(b"\r\n").decode("latin-1").ljust(REC)
            seg = r[:2]
            if seg == "01":
                marked = marked or r[90:91] == "Y"
            elif seg == "11":
                t, b = r[14:18].strip(), r[18:22].strip()
                if t.isdigit() and b.isdigit() and int(b):
                    letters.add((int(t), int(b), day(r[5:13], EARLIEST_LETTER, got), 1 if r[13:14] == "Y" else 0))
            elif seg == "03":
                for s in (r[31:39], r[39:47], r[47:55]):
                    m = month(s)
                    if m and (filed is None or m > filed):
                        filed = m
            elif seg == "14":
                zones: list[tuple[int, int | None]] = []
                for i in range(4):
                    a, z = r[136 + 5 * i:141 + 5 * i].strip(), r[156 + 5 * i:161 + 5 * i].strip()
                    if (a and not a.isdigit()) or (z and not z.isdigit()):
                        continue
                    if int(a or 0) or int(z or 0):
                        zones.append((int(a or 0), int(z or 0) or None))
                funded = r[219:226].strip()
                last = {"date": day(r[10:18], EARLIEST, got) or day(r[2:10], EARLIEST, got),
                        "month": month(r[10:18]) or month(r[2:10]), "uw": ft(r[131:136]), "td": ft(r[18:23]),
                        "zones": zones, "left": r[176:177] == "Y", "funded": funded.isdigit() and int(funded) > 0,
                        "plugs": [], "order": len(w3s)}
                w3s.append(last)
            elif seg == "16" and last is not None:
                last["plugs"].append((ft(r[10:15]) or ft(r[20:25]), ft(r[15:20])))
            elif seg == "23":
                base = r[69:75].strip()
                if base.isdigit() and int(base):
                    fluid, kind, how = r[76:82].strip(), r[75:76], r[82:83]
                    h15.append({"date": day(r[61:69], EARLIEST, got), "base": int(base),
                                "kind": kind if kind in KIND else None,
                                "fluid": (int(fluid) or None) if fluid.isdigit() else None,
                                "how": how if how in HOW else None})
    dated = [iv for iv in letters if iv[2]]
    if dated:
        newest = max(iv[2] or "" for iv in dated)
        depth = max(iv[1] for iv in dated if iv[2] == newest)
    else:
        depth = max((iv[1] for iv in letters), default=0)
    w3 = None
    plugged = max((w["month"] for w in w3s if w["month"]), default=None)
    if w3s and marked and plugged and not (filed and filed > plugged):
        newest_w3 = max(w3s, key=lambda w: (w["date"] or "", w["order"]))
        w3 = newest_w3 if newest_w3["plugs"] else None
    return {"letters": sorted(letters, key=lambda iv: (iv[0], iv[1], iv[2] or "", iv[3])), "depth": depth,
            "years": sorted(int((iv[2] or "")[:4]) for iv in dated), "rules": any(iv[3] for iv in letters),
            "w3": w3, "h15": next((h for h in h15 if h["base"] <= cap), None)}


# ---------------------------------------------------------------- what the row says of them
def _ft(v: float) -> str:
    return f"{int(round(v)):,} ft"


def _api(a: str) -> str:
    return f"42-{a[:3]}-{a[3:]}"


def _and(xs: list[str]) -> str:
    return ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else xs[0] if xs else ""


def _whole(v: float) -> float | int:
    return int(v) if v == int(v) else v


def plug_text(plugs: Sequence[tuple[int | None, int | None]]) -> str:
    """The plugs as the row lists them: those with both depths in order first, then each of the others, said so."""
    ok = [f"{t:,}" if t == b else f"{t:,}–{b:,}" for t, b in plugs if t is not None and b is not None and t <= b]
    other = []
    for t, b in plugs:
        if t is not None and b is not None and t > b:
            other.append(f"one with its top ({t:,} ft) reported below its bottom ({b:,} ft)")
        elif t is None and b is not None:
            other.append(f"one with only its bottom given ({b:,} ft)")
        elif b is None and t is not None:
            other.append(f"one with only its top given ({t:,} ft)")
        elif t is None and b is None:
            other.append("one with neither depth given")
    text = f"{_and(ok)} ft" if ok else ""
    if other:
        text = f"{text}, and {_and(other)}" if text else _and(other)
    return text or "none with a depth"


def zone_text(zones: Sequence[tuple[int, int | None]]) -> str:
    """A W-3's zones as the row lists them."""
    ok = [f"{t:,}–{b:,}" for t, b in zones if b and t <= b]
    other = [f"one from {t:,} ft with no bottom given" if not b else
             f"one with its bottom ({b:,} ft) above its top ({t:,} ft)" for t, b in zones if not (b and t <= b)]
    text = f"{_and(ok)} ft" if ok else ""
    if other:
        text = f"{text}, and {_and(other)}" if text else _and(other)
    return text


def letters_clause(near: list[tuple[float, str, dict]], got: str) -> tuple[list[str], dict[str, Any]]:
    """(the clause's figures one by one and then the clause whole, what was read) for the bores near a parcel that
    carry a letter, nearest first; ([], {n: 0}) with none."""
    rows = [(m, a, b) for m, a, b in near if b["depth"]]
    if not rows:
        return [], {"n": 0}
    n = len(rows)
    deps = [b["depth"] for _m, _a, b in rows]
    years = [y for _m, _a, b in rows for y in b["years"]]
    rules = sum(1 for _m, _a, b in rows if b["rules"])
    m0, a0, b0 = rows[0]
    med = _whole(statistics.median(deps))
    read = {"n": n, "median": med, "shallowest": min(deps), "deepest": max(deps),
            "letters": [min(years), max(years)] if years else None, "field_rules": rules,
            "nearest": {"api": a0, "mi": round(m0 / qc.MILE, 4), "depth": b0["depth"]}}
    dated = ""
    if years:
        dated = f"; letters dated {min(years)}" + ("" if min(years) == max(years) else f"–{max(years)}")
    if n == 1:
        count = "1 well within 2 mi of the centroid carries the Railroad Commission's protection depths"
        depth = f"to {_ft(deps[0])} there"
        bits = [count, f"usable-quality water to be protected {depth}", f"(its latest letter{dated})"]
        whose, said = "its latest letter", "; field rules apply there" if rules else ""
    else:
        count = f"{n:,} wells within 2 mi of the centroid carry the Railroad Commission's protection depths"
        spread = f"to a median {_ft(med)} ({_ft(min(deps))[:-3]}–{_ft(max(deps))} across the wells)"
        nearest = f"the nearest, API {_api(a0)} at {m0 / qc.MILE:.1f} mi, to {_ft(b0['depth'])}"
        depth = f"{spread}, {nearest}"
        bits = [count, spread, nearest, f"(each well's latest letter{dated})"]
        whose, said = "each well's latest letter", f"; field rules apply at {rules:,} of them" if rules else ""
    if said:
        bits.append(said[2:])
    whole = (f"{MARKS['letters']} {count} (the Full Wellbore file's WBFRESH segment, read {got}): usable-quality "
             f"water to be protected {depth} ({whose}{dated}){said} — what each letter found for its well: not "
             "today's determination, which a later letter can change, and not the base of fresh water")
    return bits + [whole], read


def h15_test(h: dict[str, Any]) -> str:
    """An H-15's test as the row says it."""
    bits = [f"tested {h['date']}" if h["date"] else "its test undated"]
    if h["kind"]:
        bits.append(KIND[h["kind"]])
    if h["fluid"]:
        bits.append(f"the top of fluid at {h['fluid']:,} ft" + (f" by {HOW[h['how']]}" if h["how"] else ""))
    return ", ".join(bits)


def h15_clause(near: list[tuple[float, str, dict]], got: str) -> tuple[list[str], dict[str, Any]]:
    """The same for the bores near a parcel that carry an H-15 report with a base."""
    rows = [(m, a, b) for m, a, b in near if b["h15"]]
    if not rows:
        return [], {"n": 0}
    n, many = len(rows), len(rows) != 1
    bases = [b["h15"]["base"] for _m, _a, b in rows]
    without = sum(1 for _m, _a, b in rows if not b["depth"])
    fluid = [b["h15"] for _m, _a, b in rows if b["h15"]["fluid"]]
    above = sum(1 for h in fluid if h["fluid"] < h["base"])
    m0, a0, b0 = rows[0]
    h0 = b0["h15"]
    med = _whole(statistics.median(bases))
    read = {"n": n, "median": med, "low": min(bases), "high": max(bases), "without_a_letter": without,
            "with_fluid": len(fluid), "fluid_above": above,
            "nearest": {"api": a0, "mi": round(m0 / qc.MILE, 4), **h0}}
    count = (f"{n:,} well bore{'s' if many else ''} within 2 mi of the centroid carr{'y' if many else 'ies'} an H-15 "
             "in the Full Wellbore file")
    spread = f"a median {med:,} ft ({min(bases):,}–{max(bases):,} ft across them)" if many else f"{med:,} ft"
    parts = []
    if without:
        parts.append(f"{without:,} of them carry no protection letter in the file" if many else
                     "it carries no protection letter in the file")
    parts.append(f"the nearest is API {_api(a0)} at {m0 / qc.MILE:.1f} mi, {h0['base']:,} ft, {h15_test(h0)}" if many
                 else f"it is API {_api(a0)} at {m0 / qc.MILE:.1f} mi, {h15_test(h0)}")
    where = "above the base" if above else "at or below the base"
    if fluid and not many:
        parts.append(f"its report found the top of fluid {where}")
    elif len(fluid) == 1:
        parts.append(f"the one whose report gives the top of fluid found it {where}")
    elif fluid:
        parts.append(f"of the {len(fluid):,} whose report gives the top of fluid, {f'{above:,}' if above else 'none'} "
                     "found it above the base")
    whole = (f"{MARKS['h15']} {count} (segment 23, read {got}) giving the base of usable water, \"The bottom of the "
             "deepest usable water in the bore area. This is determined by the Texas Water Commission.\" in RRC's "
             f"guide: {spread}; " + "; ".join(parts) + " — each its most current H-15 that gives a base")
    return [count, f"in RRC's guide: {spread}"] + parts + [whole], read


def _classes(rows: list[tuple[float, str, dict]], depth_of: Callable[[dict], int | None]) -> dict[str, Any]:
    """The bores' plugs against a depth each: how many by class, n those read against the plugs, and the nearest
    with none across it."""
    got: dict[str, Any] = {k: 0 for k in (ACROSS, AROUND, ABOVE, BELOW, MAYBE, DEEPER)}
    got["nearest"] = None
    for m, a, b in rows:
        k = plug_class(depth_of(b), b["w3"]["td"], b["w3"]["plugs"])
        if k == NONE:
            continue
        got[k] += 1
        if k in MISSED and got["nearest"] is None:
            got["nearest"] = {"api": a, "mi": m / qc.MILE, "date": b["w3"]["date"], "depth": depth_of(b),
                              "plugs": b["w3"]["plugs"]}
    got["n"] = sum(got[k] for k in (ACROSS, AROUND, ABOVE, BELOW, MAYBE))
    return got


def _one(c: dict[str, Any], also_deeper: bool = False) -> str:
    """What the row says of one bore's plugs against its depth."""
    says = [(ACROSS, "it reports a plug across that depth"),
            (MAYBE, "a plug it reports with a depth not given, or given out of order, could lie across that depth"),
            (AROUND, "its plugs lie above and below that depth and none across it"),
            (ABOVE, "every plug it reports lies above that depth"),
            (BELOW, "every plug it reports lies below that depth")]
    if also_deeper:
        says.append((DEEPER, "that depth lies below the bore's own total depth on its W-3"))
    return next(say for k, say in says if c[k])


def _many(c: dict[str, Any]) -> list[str]:
    """What the row says of several bores' plugs against their depths, after the count of those across."""
    return [f"at {c[k]:,} {say}" for k, say in (
        (AROUND, "the plugs lie above and below it and none across it"), (ABOVE, "every plug lies above it"),
        (BELOW, "every plug lies below it"),
        (MAYBE, "a plug with a depth not given, or given out of order, could lie across it")) if c[k]]


def _zones_part(rows: list[tuple[float, str, dict]]) -> tuple[str, list[str], dict[str, Any] | None]:
    """(the clause's part on the W-3s' usable-water zones, its figures one by one, what was read)."""
    listing = [(m, a, b) for m, a, b in rows if b["w3"]["zones"]]
    if not listing:
        return "", [], None
    z: dict[str, Any] = {"bores": len(listing), "zones": 0, ACROSS: 0, MAYBE: 0, DEEPER: 0, "missed": 0, "not_read": 0,
                         "without_a_depth": sum(1 for _m, _a, b in listing if not b["w3"]["uw"]), "nearest": None}
    for m, a, b in listing:
        w = b["w3"]
        missed = False
        for top, bottom in w["zones"]:
            if not (bottom and top <= bottom):
                z["not_read"] += 1
                continue
            z["zones"] += 1
            k = plug_class(bottom, w["td"], w["plugs"])
            if k in MISSED:
                z["missed"] += 1
                missed = True
            else:
                z[k] += 1
        if missed and z["nearest"] is None:
            z["nearest"] = {"api": a, "mi": m / qc.MILE, "date": w["date"], "zones": w["zones"], "plugs": w["plugs"]}
    nb, nz = z["bores"], z["zones"]
    head = (f"the latest W-3{'' if nb == 1 else 's'} of {nb:,} plugged well bore{'' if nb == 1 else 's'} within 2 mi "
            f"list{'s' if nb == 1 else ''} {nz:,} usable-water zone{'' if nz == 1 else 's'} "
            + ("(the depth of its top and its bottom)" if nz == 1 else "(the depth of the top and the bottom of each)"))
    parts = []
    if z[ACROSS]:
        parts.append(f"a plug lies across the base of {z[ACROSS]:,}")
    if z["missed"]:
        parts.append(f"none across the base of {z['missed']:,}")
    if z[MAYBE]:
        parts.append(f"at {z[MAYBE]:,} a plug with a depth not given, or given out of order, could lie across it")
    if z[DEEPER]:
        parts.append(f"{z[DEEPER]:,} lie{'s' if z[DEEPER] == 1 else ''} below the bore's own total depth")
    if z["not_read"]:
        parts.append(f"{z['not_read']:,} more {'is' if z['not_read'] == 1 else 'are'} not read, a bottom not given or "
                     "given above its top")
    if z["nearest"]:
        q = z["nearest"]
        when = f", plugged {q['date']}," if q["date"] else ""
        parts.append(f"the nearest bore with a zone whose base no plug lies across is API {_api(q['api'])} at "
                     f"{q['mi']:.1f} mi{when} listing usable water at {zone_text(q['zones'])} and plugs at "
                     f"{plug_text(q['plugs'])}")
    w0 = z["without_a_depth"]
    if w0:
        parts.append(f"its W-3 gives no usable-water depth beside {'it' if nz + z['not_read'] == 1 else 'them'}"
                     if nb == 1 else
                     f"{w0:,} of these W-3{'' if w0 == 1 else 's'} give{'s' if w0 == 1 else ''} no usable-water depth "
                     "beside the zones")
    return "; " + head + (": " + "; ".join(parts) if parts else ""), [head] + parts, z


def plugs_clause(near: list[tuple[float, str, dict]], got: str) -> tuple[list[str], dict[str, Any]]:
    """The same for the plugged bores near a parcel whose W-3 gives a usable-water depth or lists a zone, or that
    carry a letter."""
    rows = [(m, a, b) for m, a, b in near if b["w3"] and (b["w3"]["uw"] or b["depth"] or b["w3"]["zones"])]
    if not rows:
        return [], {"bores": 0}
    c = _classes(rows, lambda b: b["w3"]["uw"])
    n, d, nb = c["n"], c[DEEPER], c["nearest"]
    tot = n + d
    with_uw = [b["w3"] for _m, _a, b in rows if b["w3"]["uw"]]
    funded, left = sum(1 for w in with_uw if w["funded"]), sum(1 for w in with_uw if w["left"])
    bits = []
    if not n:
        count, said = "no plugged well bore within 2 mi of the centroid carries", ""
    elif n == 1:
        count, said = "1 plugged well bore within 2 mi of the centroid carries", "; " + _one(c)
        bits.append(_one(c))
    else:
        count = f"{n:,} plugged well bores within 2 mi of the centroid carry"
        parts = [f"{c[ACROSS]:,} report{'s' if c[ACROSS] == 1 else ''} a plug across that depth"] + _many(c)
        said = "; of them " + "; ".join(parts)
        bits += ["of them " + parts[0]] + parts[1:]
    count += " a W-3 plugging record in the Full Wellbore file"
    near_text = ""
    if nb:
        when = f", plugged {nb['date']}," if nb["date"] else ""
        near_text = (f"{'it is' if n == 1 else 'the nearest with none across it is'} API {_api(nb['api'])} at "
                     f"{nb['mi']:.1f} mi{when} giving usable water to {_ft(nb['depth'])} and plugs at "
                     f"{plug_text(nb['plugs'])}")
        bits.append(near_text)
        near_text = "; " + near_text
    deeper = ""
    if d:
        deeper = (f"{d:,}{' more' if n else ''} give{'s' if d == 1 else ''} a usable-water depth below the bore's own "
                  "total depth on the same W-3, not read against the plugs")
        bits.append(deeper)
        deeper = "; " + deeper
    flags = []
    if funded:
        flags.append(f"{'it' if tot == 1 else f'{funded:,} of these {tot:,}'} {'was' if funded == 1 else 'were'} "
                     "plugged with state funds (a state-funded plugging number on "
                     f"{'its' if funded == 1 else 'each'} W-3)")
    if left:
        flags.append(f"{'it' if tot == 1 else f'{left:,} of these {tot:,}'} report{'s' if left == 1 else ''} "
                     "non-drillable material left in the hole")
    bits += flags
    zones, zone_bits, zread = _zones_part(rows)
    bits += zone_bits
    lettered = [(m, a, b) for m, a, b in rows if b["depth"]]
    lt, lread = "", None
    if lettered:
        L = lread = _classes(lettered, lambda b: b["depth"])
        k, lb = L["n"] + L[DEEPER], L["nearest"]
        at = (f"API {_api(lb['api'])} at {lb['mi']:.1f} mi, its letters' depth {_ft(lb['depth'])} and its plugs at "
              f"{plug_text(lb['plugs'])}") if lb else ""
        head = (f"RRC's protection letters give {k:,} of the plugged well bores within 2 mi a depth to which "
                "usable-quality water must be protected, ")
        if k == 1:
            parts = [_one(L, also_deeper=True)] + ([f"it is {at}"] if lb else [])
            lt = head + "from its latest dated letter: " + "; ".join(parts)
        else:
            parts = ([f"{L[ACROSS]:,} report{'s' if L[ACROSS] == 1 else ''} a plug across it"] if L[ACROSS] else []) \
                + _many(L)
            if L[DEEPER]:
                parts.append(f"{L[DEEPER]:,} {'has' if L[DEEPER] == 1 else 'have'} it below the bore's own total depth")
            if lb:
                parts.append(f"the nearest with none across it is {at}")
            lt = head + "each bore's from its latest dated letter: against that depth, " + "; ".join(parts)
            parts = ["against that depth, " + parts[0]] + parts[1:]
        bits += [head.rstrip(", ")] + parts
        lt = "; " + lt
    flagged = "".join("; " + f for f in flags)
    whole = (f"{MARKS['plugs']} {count} (segments 14 and 16, read {got}) giving the depth of usable water within the "
             f"bore and the plugs set{said}{near_text}{deeper}{flagged}{zones}{lt} — each its latest W-3, the "
             "operator's report of the plugs set and not a test of them, its usable-water depth its own, which can "
             "differ from a letter's")
    read = {"bores": len(rows), "n": n, **{k: c[k] for k in (ACROSS, AROUND, ABOVE, BELOW, MAYBE, DEEPER)},
            "nearest": nb, "state_funded": funded, "material_left": left, "zones": zread, "letters": lread}
    return [count] + bits + [whole], read


# ---------------------------------------------------------------- the whole read
def place(api: str, own: dict, l9: dict, spots: dict) -> tuple[tuple[float, float], str] | None:
    """(a bore's point, what it is) by the module's rule for a bore; None where it has none."""
    if api in l9:
        return l9[api], "surface_hole"
    p, b = own.get(api), spots.get(api)
    if p is not None and (b is None or qc.hav(p[0], p[1], b[0], b[1]) <= OWN_REACH_MI * qc.MILE):
        return p, "own_position"
    return (b, "bottom_location") if b is not None else None


def near(lat: float, lon: float, bores: dict[str, dict], own: dict, l9: dict, spots: dict,
         counts: Counter) -> list[tuple[float, str, dict]]:
    """[(metres, API number, bore)] of the bores less than 2 mi from a point, nearest first."""
    out = []
    for a, b in bores.items():
        at = place(a, own, l9, spots)
        if at is None:
            counts["not_placed"] += 1
            continue
        m = qc.hav(lat, lon, at[0][0], at[0][1])
        if m < RADIUS_MI * qc.MILE:
            counts[at[1]] += 1
            out.append((m, a, b))
            if abs(m / qc.MILE - RADIUS_MI) < 0.03:
                counts["within_0.03_mi_of_the_ring"] += 1
    return sorted(out, key=lambda x: (x[0], x[1]))


def read_parcel(name: str, line: str | None, found: list[tuple[float, str, dict]], got: str) -> dict[str, Any]:
    """One parcel's result: each clause's phrases held to the row, and a clause the reader has nothing for held absent
    from it."""
    phrases: list[str] = []
    read: dict[str, Any] = {}
    stray = []
    for key, clause in (("letters", letters_clause), ("h15", h15_clause), ("plugs", plugs_clause)):
        ph, read[key] = clause(found, got)
        phrases += ph
        if not ph and MARKS[key] in (line or ""):
            stray.append(MARKS[key])
    if phrases:
        r = qc.compare(name, ROW, line, phrases)
    else:
        r = {"parcel": name, "row": ROW, "silent_as_read": True, "row_silent": not any(m in (line or "") for m in
                                                                                       MARKS.values()), "agrees": True}
    if stray:
        r = {**r, "agrees": False, "not_found": (r.get("not_found") or []) + [f"nothing read for: {s}" for s in stray]}
    return {**r, "read": read}


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The Full Wellbore file the store says it read, by its sha256 and size, and the day: of the store, its meta
    alone."""
    f = (qc.store_meta(path) or {}).get("file") or {}
    if not f.get("sha256"):
        return [], None
    return ([{"name": f.get("name") or "the file", "sha256": f["sha256"], "bytes": f.get("bytes")}],
            str(f.get("downloaded") or "")[:10] or None)


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[1] == "--self-test":
        return self_test()
    if len(argv) != 4:
        raise SystemExit((__doc__ or "").split("\n\n")[1])
    golden, path, out_path = qc.parcels(argv[1]), argv[2], argv[3]
    asof, got = wtc.file_dates(path)
    print("the file held is " + qc.same_documents([qc.held_file(path)], *store_read())[1])
    points = {name: (float(g["record"]["location.lat"]), float(g["record"]["location.lon"]))
              for name, g in golden.items()}
    wanted: set[str] = set()
    for la, lo in points.values():
        wanted |= wtc.viewer_box(la, lo, RADIUS_MI) | wtc.spot_box(la, lo, RADIUS_MI)
    counts: Counter = Counter()
    with gzip.open(path, "rb") as fh:
        kept, own, cap = scan(fh, wanted, [qc.box(la, lo, RADIUS_MI) for la, lo in points.values()], counts)
    bores = {a: bore_of(blocks, got, cap) for a, blocks in kept.items()}
    bores = {a: b for a, b in bores.items() if b["depth"] or b["w3"] or b["h15"]}
    l9 = wtc.viewer_points(sorted(bores))
    spots = wtc.spot_points(sorted(a for a in bores if a not in l9))
    print(f"the Full Wellbore file of {asof} (downloaded {got}, sha256 {wtc._sha(path)[:16]}...): {counts['roots']:,} "
          f"well bores and {counts['wbfresh_records']:,} WBFRESH records, the deepest bottom any gives {cap:,} ft; "
          f"{len(bores):,} bores near the parcels carry a letter, an H-15 with a base or a W-3 read, {len(l9):,} of "
          f"them at a surface hole on layer 9")
    results = []
    said = set()
    for name, g in golden.items():
        pc: Counter = Counter()
        found = near(points[name][0], points[name][1], bores, own, l9, spots, pc)
        line = (g.get("lines") or {}).get(ROW)
        said |= set(re.findall(r"(?:WBFRESH segment|segment 23|segments 14 and 16), read (\d{4}-\d{2}-\d{2})\)",
                               line or ""))
        r = read_parcel(name, line, found, got)
        results.append({**r, "placed": dict(pc)})
        rd = r["read"]
        print(f"  {name}: {rd['letters']['n']:,} with a letter, {rd['h15']['n']:,} with an H-15, "
              f"{rd['plugs']['bores']:,} plugged ({pc['surface_hole']:,} at a surface hole, {pc['own_position']:,} at "
              f"the file's own position, {pc['bottom_location']:,} at a bottom location; "
              f"{pc['within_0.03_mi_of_the_ring']:,} within 0.03 mi of the ring)")
    if said - {got}:
        print(f"the rows say their store read the file on {', '.join(sorted(said - {got}))}; this file was downloaded "
              f"{got}. No clause whole can agree across two files: the figures one by one show what moved.")
    return qc.report(results, out_path)


# ---------------------------------------------------------------- the self-test: no request made
def _rec(seg: str, fields: dict[int, str]) -> bytes:
    """A 247-byte record: the segment code, then each field written from its first column (counted from 1)."""
    cells = [" "] * REC
    cells[0:2] = seg
    for col, text in fields.items():
        cells[col - 1:col - 1 + len(text)] = text
    return "".join(cells).encode("ascii") + b"\n"


def _root(api: str, plugged: bool = False) -> bytes:
    return _rec("01", {3: api, 91: "Y" if plugged else "N"})


def _fresh(date: str, bottom: int, rule: str = "N", top: int = 0) -> bytes:
    return _rec("11", {3: "001", 6: date, 14: rule, 15: f"{top:04d}", 19: f"{bottom:04d}"})


def _at(lat: str, lon: str) -> bytes:
    return _rec("13", {133: lat, 143: lon})


def _w3(plugged: str, uw: int = 0, td: int = 0, tops: tuple[int, ...] = (), bottoms: tuple[int, ...] = (),
        left: str = "N", funded: str = "0000000", filed: str = "00000000") -> bytes:
    zones = {137 + 5 * i: f"{t:05d}" for i, t in enumerate(tops)} | {157 + 5 * i: f"{b:05d}" for i, b in
                                                                    enumerate(bottoms)}
    return _rec("14", {3: filed, 11: plugged, 19: f"{td:05d}", 132: f"{uw:05d}", 177: left, 220: funded, **zones})


def _plug(top: int, bottom: int, calc: int = 0) -> bytes:
    return _rec("16", {11: f"{top:05d}", 16: f"{bottom:05d}", 21: f"{calc:05d}"})


def _h15(date: str, base: int, kind: str = " ", fluid: int = 0, how: str = " ") -> bytes:
    return _rec("23", {62: date, 70: f"{base:06d}", 76: kind, 77: f"{fluid:06d}", 83: how})


def _filing(date: str) -> bytes:
    return _rec("03", {32: date, 40: "00000000", 48: "00000000"})


def self_test(quiet: bool = False) -> int:
    """The fields by column, the rules for a letter, an H-15, a W-3 and a plug, where a bore sits and the row's three
    clauses, on records written here; 0 where all hold, a check that raises counting as one that fails."""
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


SELF_POINT, SELF_POINT_2 = (31.80, -103.90), (30.0, -95.0)
SELF_GOT = "2026-12-12"
SELF_HOLES = {"38900007": (31.80, -103.86)}         # layer 9's surface holes for the file below


def self_file() -> bytes:
    """A small Full Wellbore file: seven bores round SELF_POINT and two round SELF_POINT_2, each a rule's case."""
    return b"".join([
        # 1: two letters, the later shallower; an H-15 with a fluid level above its base; 0.1 mi north
        _root("38900001"), _fresh("19800102", 900), _fresh("20140606", 750, "Y"), _fresh("20140606", 750, "Y"),
        _fresh("20991231", 3000), _at("0318014500", "103900000{"),
        _h15("20260723", 750, "F", 500, "S"),
        # 2: an undated letter and one with a bottom of 0; its first H-15 deeper than any letter, its second read
        _root("38900002"), _fresh("00000000", 1200), _fresh("19990101", 0), _at("031810000{", "103900000{"),
        _h15("20250101", 9000, "M"), _h15("20240101", 800, "M"),
        # 3: plugged and gone; its W-3's depth with plugs round it; a zone missed and one not read; a letter
        _root("38900003", True), _fresh("19900101", 650), _at("0318150000", "1039000000"),
        _w3("20220120", uw=2936, td=5000, tops=(900, 300), bottoms=(4500, 200), left="Y", funded="0012345"),
        _plug(2503, 2800), _plug(0, 1200, 1100), _plug(1, 424), _plug(3000, 3100),
        # 4: plugged and gone; an earlier W-3 with no plug across, its latest with one across; no letter
        _root("38900004", True), _at("0318200000", "1039000000"),
        _w3("19850905", uw=400), _plug(1, 50),
        _w3("19900101", uw=400, td=3000), _plug(350, 450),
        # 5: marked plugged, but a filing in a later month: not gone, so its W-3 is not read
        _root("38900005", True), _at("0318050000", "1039000000"), _filing("20230301"),
        _w3("20220120", uw=500), _plug(1, 50),
        # 6: plugged and gone; a usable-water depth below its own total depth; a plug with only its bottom
        _root("38900006", True), _at("0318100000", "1038900000"),
        _w3("20000101", uw=4000, td=3000), _plug(0, 100),
        # 7: its own position 1 mi out, its surface hole on layer 9 beyond the ring
        _root("38900007"), _fresh("20200101", 500), _at("0318144000", "1039000000"),
        # 8: at the second point, and its letter the file's deepest
        _root("00100008"), _fresh("19500101", 8000), _at("0300000000", "0950000000"),
        # 9: 0.3 mi from it: plugged and gone, its W-3 dated by the day it reached RRC, a plug with only its top;
        # an undated H-15 and no letter
        _root("00100009", True), _at("0300050000", "0950000000"),
        _w3("00000000", uw=300, filed="19700315"), _plug(250, 0), _h15("00000000", 300, "M"),
    ])


def _self_checks(ok: Callable[..., None]) -> None:
    ok(degrees("031629901B") == 31.6299012 and degrees("000000000{") is None and degrees("010390000J") == -10.3900001
       and degrees("0318014500") == 31.80145 and degrees("03180145") is None and degrees("031801450X") is None,
       "a zoned number: the sign over-punched, or none; zero and a short field are none")
    ok(day("20140606", EARLIEST_LETTER, SELF_GOT) == "2014-06-06" and day("19180101", EARLIEST_LETTER, SELF_GOT) is None
       and day("20261213", EARLIEST, SELF_GOT) is None and day("19940300", EARLIEST, SELF_GOT) is None,
       "a date is a calendar date inside its range")
    ok(month("19940300") == "1994-03" and month("20360101") is None and month("00000000") is None,
       "a month is read from a year and a month alone")
    counts: Counter = Counter()
    la, lo = SELF_POINT
    kept, own, cap = scan(io.BytesIO(self_file()), {"38900007"}, [qc.box(la, lo, RADIUS_MI)], counts)
    ok(sorted(kept) == [f"3890000{i}" for i in range(1, 8)] and cap == 8000 and counts["roots"] == 9,
       "a bore is kept by its own position in the box or a wanted API number; the cap is the whole file's",
       (sorted(kept), cap))
    bores = {a: bore_of(blocks, SELF_GOT, cap) for a, blocks in kept.items()}
    b1, b2, b3, b4, b5, b6 = (bores[f"3890000{i}"] for i in range(1, 7))
    ok(b1["depth"] == 750 and b1["years"] == [1980, 2014] and b1["rules"] and len(b1["letters"]) == 3
       and b1["letters"][-1][2] is None,
       "a bore's depth is its latest dated letter's; a letter repeated is read once; one dated after the download is "
       "undated", b1["letters"])
    ok(b2["depth"] == 1200 and b2["years"] == [] and b2["h15"]["base"] == 800,
       "undated letters give the deepest bottom; a bottom of 0 is no letter; an H-15 deeper than any letter is passed "
       "over")
    ok(b3["w3"] is not None and b3["w3"]["plugs"] == [(2503, 2800), (1100, 1200), (1, 424), (3000, 3100)]
       and b3["w3"]["funded"] and b3["w3"]["left"] and b3["w3"]["zones"] == [(900, 4500), (300, 200)],
       "a W-3's plugs, the calculated top where none is measured; its flags; its zones", b3["w3"])
    ok(b4["w3"]["date"] == "1990-01-01" and b5["w3"] is None and b6["w3"]["plugs"] == [(None, 100)],
       "a bore's W-3 is its latest; a filing in a later month leaves the bore not gone; a depth of 0 is none")
    ok([plug_class(d, td, p) for d, td, p in (
        (400, None, [(350, 450)]), (400, None, [(450, 350)]), (400, None, [(None, 500)]), (400, None, [(None, 300)]),
        (400, None, [(1, 50), (500, 600)]), (400, None, [(1, 50)]), (400, None, [(500, 600)]), (400, 300, [(1, 50)]),
        (None, None, [(1, 50)]), (400, None, [(500, None)]), (400, None, [(300, None)]), (400, None, [(None, None)]))]
       == [ACROSS, MAYBE, MAYBE, ABOVE, AROUND, ABOVE, BELOW, DEEPER, NONE, BELOW, MAYBE, MAYBE],
       "a plug across a depth, one that could be, plugs round it, above it and below it; a depth below the bore")
    l9 = SELF_HOLES
    ok(place("38900007", own, l9, {}) == ((31.80, -103.86), "surface_hole")
       and place("38900001", own, {}, {"38900001": (31.9, -103.9)})[1] == "bottom_location"  # type: ignore[index]
       and place("38900001", own, {}, {"38900001": (31.81, -103.9)})[1] == "own_position"  # type: ignore[index]
       and place("38900009", own, {}, {}) is None,
       "a bore sits at its surface hole, else its own position unless a bottom location lies over 5 mi off")
    pc: Counter = Counter()
    found = near(la, lo, bores, own, l9, {}, pc)
    ok([a[-1] for _m, a, _b in found] == ["1", "5", "2", "6", "3", "4"] and pc["own_position"] == 6,
       "the bores inside the ring, nearest first; the one whose surface hole lies beyond it left out",
       [a for _m, a, _b in found])
    ph, read = letters_clause(found, SELF_GOT)
    ok(ph[-1] == "usable-water protection on file: 3 wells within 2 mi of the centroid carry the Railroad Commission's "
       "protection depths (the Full Wellbore file's WBFRESH segment, read 2026-12-12): usable-quality water to be "
       "protected to a median 750 ft (650–1,200 ft across the wells), the nearest, API 42-389-00001 at 0.1 mi, to "
       "750 ft (each well's latest letter; letters dated 1980–2014); field rules apply at 1 of them — what each "
       "letter found for its well: not today's determination, which a later letter can change, and not the base of "
       "fresh water", "the letters' clause", ph[-1])
    ph, read = h15_clause(found, SELF_GOT)
    ok(ph[-1] == "H-15 reports on file: 2 well bores within 2 mi of the centroid carry an H-15 in the Full Wellbore "
       "file (segment 23, read 2026-12-12) giving the base of usable water, \"The bottom of the deepest usable water "
       "in the bore area. This is determined by the Texas Water Commission.\" in RRC's guide: a median 775 ft "
       "(750–800 ft across them); the nearest is API 42-389-00001 at 0.1 mi, 750 ft, tested 2026-07-23, a fluid "
       "level test, the top of fluid at 500 ft by sonic survey; the one whose report gives the top of fluid found it "
       "above the base — each its most current H-15 that gives a base", "the H-15s' clause", ph[-1])
    ph, read = plugs_clause(found, SELF_GOT)
    ok(ph[-1] == "plugs on file: 2 plugged well bores within 2 mi of the centroid carry a W-3 plugging record in the "
       "Full Wellbore file (segments 14 and 16, read 2026-12-12) giving the depth of usable water within the "
       "bore and the plugs set; of them 1 reports a plug across that depth; at 1 the plugs lie above and "
       "below it and none across it; the nearest with none across it is API 42-389-00003 at 1.0 mi, plugged "
       "2022-01-20, giving usable water to 2,936 ft and plugs at 2,503–2,800, 1,100–1,200, 1–424 and "
       "3,000–3,100 ft; 1 more gives a usable-water depth below the bore's own total depth on the same "
       "W-3, not read against the plugs; 1 of these 3 was plugged with state funds (a state-funded plugging "
       "number on its W-3); 1 of these 3 reports non-drillable material left in the hole; the latest W-3 of "
       "1 plugged well bore within 2 mi lists 1 usable-water zone (the depth of its top and its bottom): "
       "none across the base of 1; 1 more is not read, a bottom not given or given above its top; the "
       "nearest bore with a zone whose base no plug lies across is API 42-389-00003 at 1.0 mi, plugged "
       "2022-01-20, listing usable water at 900–4,500 ft, and one with its bottom (200 ft) above its top "
       "(300 ft) and plugs at 2,503–2,800, 1,100–1,200, 1–424 and 3,000–3,100 ft; RRC's protection "
       "letters give 1 of the plugged well bores within 2 mi a depth to which usable-quality water must be "
       "protected, from its latest dated letter: its plugs lie above and below that depth and none across "
       "it; it is API 42-389-00003 at 1.0 mi, its letters' depth 650 ft and its plugs at 2,503–2,800, "
       "1,100–1,200, 1–424 and 3,000–3,100 ft — each its latest W-3, the operator's report of the "
       "plugs set and not a test of them, its usable-water depth its own, which can differ from a letter's",
       "the plugs' clause", ph[-1])
    line = "; ".join(c(found, SELF_GOT)[0][-1] for c in (letters_clause, h15_clause, plugs_clause))
    r = read_parcel("a parcel", line, found, SELF_GOT)
    ok(r["agrees"] and not r["not_found"] and len(r["found"]) > 20, "every phrase is in a row that says the same")
    r = read_parcel("a parcel", line.replace("3 wells within", "4 wells within"), found, SELF_GOT)
    ok(not r["agrees"] and len(r["not_found"]) == 2, "a row with another count differs, by that figure and the clause")
    r = read_parcel("a parcel", line, [], SELF_GOT)
    ok(not r["agrees"] and len(r["not_found"]) == 3, "a row that gives a clause the reader has nothing for differs")
    r = read_parcel("a parcel", None, [], SELF_GOT)
    ok(r["agrees"] and r["row_silent"], "a silent row agrees where nothing is read")
    la, lo = SELF_POINT_2
    kept, own, cap = scan(io.BytesIO(self_file()), set(), [qc.box(la, lo, RADIUS_MI)], Counter())
    found = near(la, lo, {a: bore_of(blocks, SELF_GOT, cap) for a, blocks in kept.items()}, own, {}, {}, Counter())
    one = [c(found, SELF_GOT)[0][-1] for c in (letters_clause, h15_clause, plugs_clause)]
    ok("1 well within 2 mi of the centroid carries the Railroad Commission's protection depths (the Full Wellbore "
       "file's WBFRESH segment, read 2026-12-12): usable-quality water to be protected to 8,000 ft there (its latest "
       "letter; letters dated 1950) — what" in one[0]
       and "1 well bore within 2 mi of the centroid carries an H-15 in the Full Wellbore file (segment 23, read "
       "2026-12-12)" in one[1]
       and one[1].endswith("in RRC's guide: 300 ft; it carries no protection letter in the file; it is API "
                           "42-001-00009 at 0.3 mi, its test undated, a mechanical integrity test — each its most "
                           "current H-15 that gives a base")
       and "plugs on file: 1 plugged well bore within 2 mi of the centroid carries a W-3 plugging record in the Full "
       "Wellbore file (segments 14 and 16, read 2026-12-12) giving the depth of usable water within the bore and the "
       "plugs set; a plug it reports with a depth not given, or given out of order, could lie across that depth — "
       "each its latest W-3" in one[2], "one well, one H-15 and one plugged bore, each said as one", one)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
