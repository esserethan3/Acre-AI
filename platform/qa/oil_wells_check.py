"""A reader for the oil and gas wells row's counts, apart from build_oil_wells.py, oil_sources.py and oilwells.py: RRC's
Full Wellbore file and its horizontal drilling permits as held, and the bottom spots RRC publishes, read live.

    python3 platform/qa/oil_wells_check.py platform/etl/golden/oilfield_parcels.json OUT.json
    python3 platform/qa/oil_wells_check.py --self-test

WHAT IT READS.
    dbf900  data/water/raw/rrc_wellbore/dbf900.txt.gz, held to the size its download note gives and to the wells
            store's record of that download (its size and listing date): each record's segment code (columns 1-2) and,
            at the positions RRC's guide to the file (wba091) gives, only these fields: the root's API number, total
            depth and plug flag (01, columns 3-10, 29-33 and 91); each filing's file date, W-2/G-1 date and completion
            date (03, columns 11-18, 32-39 and 40-47); each perforation's bottom (07, columns 11-15); each formation's
            name and depth (09, columns 6-37 and 38-42); the new location's WGS84 latitude and longitude (13, columns
            133-142 and 143-152, the sign over-punched); and each H-15 report's status and the date it was assigned
            (23, column 11 and columns 108-115). Of a completion segment (02) only its code, where one completion's
            filings end; never its lease or gas well number, the location's survey or any other field of an H-15.
    daf318  data/water/raw/rrc_horizontal/daf318, held to the size and sha256 its download note and the store's record
            give: each permit record's API number (columns 25-32), and nothing else; a record is a line, the layout's
            360 bytes less the six of filler at its end.
    spots   RRC's bottom locations on the Texas Open Data Portal (uumf-5r4y), read live: the API numbers spotted in a
            box around each parcel, then every spot of each API number the reader places, statewide, in API order and
            then the portal's row order, the first kept; a spot with no coordinates, or outside the box that holds
            Texas, is passed over.

THE RULES IT READS BY. A well bore sits at its new location, else at its first bottom spot; a bore with neither is not
placed and not counted. One lies within 2 mi where it is less than 3,218.688 m from the parcel's point on the GRS80
ellipsoid. It is plugged where its root's plug flag is Y. It is horizontal where a DAF318 permit names its API number,
else where its first bottom spot lies 1,500 ft or more from its new location, else where its current completion's
deepest perforation lies 1,000 ft or more below its total depth; its current completion is its latest filing with a
perforation record, filings dated by their W-2/G-1 date, else their completion date, else their file date (a date read
from 1900 to the file's download; a filing with none the oldest; of two dated alike, the first in the file). A bore not
plugged carries H-15 reports where it has any, and its most current is the first the file gives it (the guide: "most
current segment in the first position encountered"); its status is that report's flag in the guide's words, a flag
the guide does not list being no status. The statuses are said most often first, ties in the guide's order, then those
with no status, and the nearest bore whose most current report is delinquent (D) is named with the date that status was
assigned. A formation counts once for a bore, at the depth the newest of its filings that gives the formation a depth
gives (of two dated alike, the later in the file); the three most bores carry are said, ties by name, each at the median
of its bores' depths to the foot (Python's formatting, half to even). The bores the row describes, the nearest with a
completion on file (else the nearest) and the nearest horizontal, are found by their API numbers among the bores read,
and inside the Permian box (west of 100.4 W and north of 30.6 N) the play the row gives each is held to the place the
reader puts it, by USGS's assessment units as qa_common.permian_play reads them: none of the named plays outside them
all, and so no play said. Outside the box a field's name may give the play, which no reader reads: there the play is
not re-read.

The row's phrases are written as the row gives them and held to the row text the golden file keeps (qa_common); a
clause the reader finds nothing for must be absent from the row. No operator, lease, well or field name is read or
printed; formation names are printed as RRC's filings give them.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import os
import re
import statistics
import sys
import tempfile
import time
from collections import Counter
from typing import Any, Callable, Iterable

import qa_common as qa

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
WELLBORE = os.path.join(ROOT, "data", "water", "raw", "rrc_wellbore", "dbf900.txt.gz")
DAF318 = os.path.join(ROOT, "data", "water", "raw", "rrc_horizontal", "daf318")
STORE_META = os.path.join(ROOT, "data", "oil", "wells.meta.json")
ROW = "oil_wells"
RADIUS_M = 2 * qa.MILE
FT = 0.3048
DISPLACED_FT = 1500                      # a bottom spot this far or more from the new location: horizontal
PAST_TD_FT = 1000                        # a perforation this far or more below total depth: horizontal
TOP = 3
TEXAS = (25.5, 36.8, -106.9, -93.3)      # south, north, west, east: a spot outside is a mapping error, passed over
# WB-H15-STATUS in RRC's guide to the Full Wellbore file (wba091): "This is a flag used to indicate the status of
# the 25+ year old inactive wellbore relative to H-15 test requirements", its valid conditions in the guide's order
# and words.
H15_OF = "the 25+ year old inactive wellbore relative to H-15 test requirements"
H15 = (("A", "H15 filed was APPROVED"), ("C", "Wellbore status has changed and bore is now COMPLIANT"),
       ("D", "H15 is DELINQUENT"), ("N", "H15 was filed but not APPROVED"), ("P", "H15 APPROVAL is PENDING"),
       ("W", "A W3A plugging extension was filed for the wellbore"), ("U", "UIC H5 Violation"),
       ("E", "H15 no test proj ext"), ("X", "Denied W1X application due to invalid H5 Test."))
H15_WORDS = dict(H15)
H15_ORDER = [k for k, _ in H15]
DELINQUENT = "D"
_POS, _NEG = "{ABCDEFGHI", "}JKLMNOPQR"  # a sign over-punched on the last digit: plus 0-9, minus 0-9
KEPT = (b"02", b"03", b"07", b"09", b"23")
# the bores the row describes, each by its API number up to the first clause after its head (oilwells.describe_well)
DESCRIBED = re.compile(r"(?:nearest with a completion on file|nearest horizontal|nearest): API 42-(\d{3})-(\d{5}) at "
                       r"\d+\.\d mi, ([^;—]*)")


# ---------------------------------------------------------------- the files as held

def held(path: str, source: str, meta_path: str = STORE_META) -> dict[str, Any]:
    """The download's size (and sha256, where its note or the store's record gives one) against its note beside it and
    the wells store's record of it; a mismatch stops the reader."""
    with open(path + ".json", encoding="utf-8") as fh:
        note = json.load(fh)
    with open(meta_path, encoding="utf-8") as fh:
        rec = (json.load(fh).get("sources") or {}).get(source) or {}
    size = os.path.getsize(path)
    if not (size == note.get("bytes") == rec.get("bytes")):
        raise SystemExit(f"{path}: {size:,} bytes, its note {note.get('bytes')}, the store's record {rec.get('bytes')}")
    if note.get("listed_modified") != rec.get("listed_modified"):
        raise SystemExit(f"{path}: listed {note.get('listed_modified')}, the store built from the one listed "
                         f"{rec.get('listed_modified')}")
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            h.update(chunk)
    sha = h.hexdigest()
    for who, want in (("its note", note.get("sha256")), ("the store's record", rec.get("sha256"))):
        if want and want != sha:
            raise SystemExit(f"{path}: sha256 {sha} where {who} gives {want}")
    return {"bytes": size, "listed": note.get("listed_modified"), "downloaded": note.get("downloaded"), "sha256": sha}


def horizontal_permits(path: str) -> set[str]:
    """The API numbers DAF318's permits name (columns 25-32), a unique number of zeros naming none."""
    out: set[str] = set()
    with open(path, "rb") as fh:
        for raw in fh:
            a = raw[24:32]
            if len(a) == 8 and a.isdigit() and a[3:] != b"00000":
                out.add(a.decode("ascii"))
    return out


# ---------------------------------------------------------------- the Full Wellbore file

def signed(b: bytes) -> float | None:
    """A PIC S9(3)V9(7) field, its sign over-punched on the last digit; None for zeros or anything else."""
    t = b.decode("ascii", "replace")
    if len(t) != 10 or not t[:9].isdigit():
        return None
    c = t[9]
    if c.isdigit():
        d, sign = int(c), 1
    elif c in _POS:
        d, sign = _POS.index(c), 1
    elif c in _NEG:
        d, sign = _NEG.index(c), -1
    else:
        return None
    v = (int(t[:9]) * 10 + d) / 1e7
    return sign * v if v else None


def day(b: bytes, latest: dt.date) -> tuple[int, int, int] | None:
    """CCYYMMDD as (year, month, day), from 1900 to `latest`; a day out of range read as the month alone (day 0)."""
    t = b.decode("ascii", "replace")
    if len(t) != 8 or not t.isdigit():
        return None
    y, m, d = int(t[:4]), int(t[4:6]), int(t[6:])
    if not (1900 <= y and 1 <= m <= 12) or (y, m) > (latest.year, latest.month):
        return None
    try:
        whole = dt.date(y, m, d)
    except ValueError:
        return (y, m, 0)
    return (y, m, d) if whole <= latest else None


def _int(b: bytes) -> int:
    t = b.strip()
    return int(t) if t.isdigit() else 0


def bore(api: str, td: int, plugged: bool, loc: tuple[float, float] | None, recs: list[bytes],
         latest: dt.date) -> dict[str, Any]:
    """One well bore from its kept records: its filings in file order, each with its date, its perforations' bottoms
    and its formations' depths; its H-15 reports' statuses and dates, the most current first."""
    filings: list[dict[str, Any]] = []
    f: dict[str, Any] | None = None
    h15: list[tuple[str, str | None]] = []
    for r in recs:
        t = r[:2]
        if t == b"02":                       # a completion's filings end: a perforation or formation needs its filing
            f = None
        elif t == b"03":
            f = {"date": day(r[31:39], latest) or day(r[39:47], latest) or day(r[10:18], latest),
                 "perfs": [], "forms": []}
            filings.append(f)
        elif t == b"07" and f is not None:
            f["perfs"].append(_int(r[10:15]))
        elif t == b"09" and f is not None:
            f["forms"].append((" ".join(r[5:37].decode("latin-1").split()), _int(r[37:42])))
        elif t == b"23":
            s = r[10:11].decode("latin-1")
            when = day(r[107:115], latest)
            h15.append((s if s in H15_WORDS else "", f"{when[0]:04d}-{when[1]:02d}-{when[2]:02d}"
                        if when and when[2] else None))
    return {"api": api, "td": td, "plugged": plugged, "loc": loc, "filings": filings, "h15": h15}


def scan(path: str, boxes: list[tuple[float, float, float, float]], wanted: set[str],
         latest: dt.date) -> dict[str, dict[str, Any]]:
    """The well bores whose new location lies in one of `boxes` (south, west, north, east), and those with no new
    location whose API number is `wanted`. The file as held is ASCII, a record a line; any other framing stops it."""
    with gzip.open(path, "rb") as fh:
        head = fh.read(300)
    if head[:2] != b"01" or b"\n" not in head:
        raise SystemExit(f"{path}: not ASCII records a line, a well bore root (01) first, as the file was held")
    out: dict[str, dict[str, Any]] = {}
    cur: list[Any] | None = None

    def done(c: list[Any] | None) -> None:
        if c is None:
            return
        api, td, plug, loc, recs = c
        if loc is not None:
            if not any(s <= loc[0] <= n and w <= loc[1] <= e for s, w, n, e in boxes):
                return
        elif api not in wanted:
            return
        out[api] = bore(api, _int(td), plug == b"Y", loc, recs, latest)

    with gzip.open(path, "rb") as fh:
        for raw in fh:
            t = raw[:2]
            if t == b"01":
                done(cur)
                cur = [raw[2:10].decode("ascii", "replace"), raw[28:33], raw[90:91], None, []]
            elif cur is None:
                continue
            elif t == b"13":
                la, lo = signed(raw[132:142]), signed(raw[142:152])
                if la and lo:
                    cur[3] = (la, -abs(lo))
            elif t in KEPT:
                cur[4].append(t if t == b"02" else raw)
    done(cur)
    return out


def _key(f: dict[str, Any]) -> tuple[int, int, int]:
    return f["date"] or (0, 0, 0)


def current(b: dict[str, Any]) -> dict[str, Any] | None:
    """The latest filing with a perforation record; of two dated alike, the first in the file."""
    with_perfs = [f for f in b["filings"] if f["perfs"]]
    return max(with_perfs, key=_key) if with_perfs else None


def tops(b: dict[str, Any]) -> dict[str, int]:
    """{formation: depth} at the depth the newest filing that gives the formation one gives."""
    out: dict[str, int] = {}
    for f in sorted(b["filings"], key=_key):
        for nm, dp in f["forms"]:
            if nm and dp:
                out[nm] = dp
    return out


# ---------------------------------------------------------------- the bottom spots, read live

def _api8(v: Any) -> str | None:
    s = "".join(ch for ch in str(v or "") if ch.isdigit())
    return s[-8:] if len(s) >= 8 else None


def _coord(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None


def first_spots(rows: Iterable[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """{API: (lat, lon)}, each API number's first spot in the order given, a spot with no coordinates or outside
    Texas's box passed over."""
    out: dict[str, tuple[float, float]] = {}
    for r in rows:
        k, la, lo = _api8(r.get("api")), _coord(r.get("gis_lat83")), _coord(r.get("gis_long83"))
        if k is None or k in out or la is None or lo is None:
            continue
        if TEXAS[0] <= la <= TEXAS[1] and TEXAS[2] <= lo <= TEXAS[3]:
            out[k] = (la, lo)
    return out


def spotted_in(b: tuple[float, float, float, float]) -> set[str]:
    s, w, n, e = b
    rows = qa.soda("uumf-5r4y", {"$select": "api", "$where": f"gis_lat83 between {s:.6f} and {n:.6f} and gis_long83 "
                                 f"between {w:.6f} and {e:.6f}"})
    return {a for a in (_api8(r.get("api")) for r in rows) if a}


def spots_of(apis: list[str]) -> dict[str, tuple[float, float]]:
    rows: list[dict[str, Any]] = []
    for i in range(0, len(apis), 100):
        inlist = ",".join(f"'{k}'" for k in apis[i:i + 100])
        rows += qa.soda("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83", "$where": f"api in ({inlist})",
                                      "$order": "api,:id"})
    return first_spots(rows)


# ---------------------------------------------------------------- the counts and the row's phrases

def ft_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    return qa.hav(a[0], a[1], b[0], b[1]) / FT


def placed(lat: float, lon: float, bores: dict[str, dict[str, Any]],
           spots: dict[str, tuple[float, float]]) -> list[tuple[float, dict[str, Any]]]:
    """[(metres, bore)] within 2 mi, nearest first."""
    out = []
    for b in bores.values():
        at = b["loc"] or spots.get(b["api"])
        if at is None:
            continue
        d = qa.hav(lat, lon, at[0], at[1])
        if d < RADIUS_M:
            out.append((d, b))
    out.sort(key=lambda t: (t[0], t[1]["api"]))
    return out


def horizontal_by(b: dict[str, Any], permits: set[str], spots: dict[str, tuple[float, float]]) -> str | None:
    if b["api"] in permits:
        return "permit"
    s = spots.get(b["api"])
    if b["loc"] and s and ft_between(b["loc"], s) >= DISPLACED_FT:
        return "bottom spot"
    c = current(b)
    deepest = max(c["perfs"]) if c else 0
    if deepest and b["td"] and deepest - b["td"] >= PAST_TD_FT:
        return "perforations"
    return None


def tally(near: list[tuple[float, dict[str, Any]]], permits: set[str],
          spots: dict[str, tuple[float, float]]) -> dict[str, Any]:
    by = Counter(x for x in (horizontal_by(b, permits, spots) for _d, b in near) if x)
    edge = sum(1 for _d, b in near if b["loc"] and spots.get(b["api"])
               and abs(ft_between(b["loc"], spots[b["api"]]) - DISPLACED_FT) < 15)
    held_ = [(d, b) for d, b in near if not b["plugged"] and b["h15"]]
    st = Counter(b["h15"][0][0] for _d, b in held_ if b["h15"][0][0])
    dl = next(((d, b) for d, b in held_ if b["h15"][0][0] == DELINQUENT), None)
    depth: dict[str, list[int]] = {}
    for _d, b in near:
        for nm, dp in tops(b).items():
            depth.setdefault(nm, []).append(dp)
    common = sorted(depth.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:TOP]
    return {"bores": len(near), "horizontal": sum(by.values()), "horizontal_by": dict(sorted(by.items())),
            "within_15_ft_of_the_displacement_bound": edge, "plugged": sum(1 for _d, b in near if b["plugged"]),
            "placed_by_bottom_spot": sum(1 for _d, b in near if not b["loc"]),
            "h15": {"held": len(held_), "statuses": dict(sorted(st.items())),
                    "blank": len(held_) - sum(st.values()),
                    "nearest_delinquent": None if dl is None else {"api": dl[1]["api"], "m": round(dl[0]),
                                                                   "assigned": dl[1]["h15"][0][1]}},
            "formations": [[nm, statistics.median(v), len(v)] for nm, v in common]}


def phrases(t: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The row's phrases as the row gives them, and the clauses that must be absent from it."""
    if not t["bores"]:
        return [], []
    out = [f"): {t['bores']:,} well bores, {t['horizontal']:,} horizontal, ",
           f" in the last 12 months, {t['plugged']:,} plugged — "]
    absent = []
    h = t["h15"]
    if h["held"]:
        n = h["held"]
        out.append(f" — {n:,} of the well bores not plugged carr{'ies' if n == 1 else 'y'} H-15 reports, "
                   f"whose status RRC's guide gives as that of \"{H15_OF}\"; by each one's most current report: ")
        said = [f"{h['statuses'][k]:,} \"{H15_WORDS[k]}\"" for k in
                sorted(h["statuses"], key=lambda k: (-h["statuses"][k], H15_ORDER.index(k)))]
        if h["blank"]:
            said.append(f"{h['blank']:,} with no status on it")
        dl = h["nearest_delinquent"]
        end = " — " if dl is None else (
            f"; the nearest delinquent is API 42-{dl['api'][:3]}-{dl['api'][3:]} at {dl['m'] / qa.MILE:.1f} mi"
            + (f", the status assigned {dl['assigned']}" if dl["assigned"] else "") + " — ")
        out.append("by each one's most current report: " + ", ".join(said) + end)
        if dl is None:
            absent.append("the nearest delinquent")
    else:
        absent.append("H-15 reports")
    if t["formations"]:
        said = [f"{nm} (median {med:,.0f} ft, {k} well{'' if k == 1 else 's'})" for nm, med, k in t["formations"]]
        out.append(" — formations their filings top most often: " + ", ".join(said) + " — ")
    else:
        absent.append("formations their filings top most often")
    return out, absent


def in_box(lat: float, lon: float) -> bool:
    """The Permian box, where the store's rule gives a bore its play by place alone."""
    return lon < -100.4 and lat > 30.6


def plays_said(line: str | None, bores: dict[str, dict[str, Any]],
               spots: dict[str, tuple[float, float]]) -> tuple[list[dict[str, Any]], list[str]]:
    """([{api, play, said}], [what differs]) for each bore the row describes: found by its API number among the bores
    read and placed as they are; in the Permian box the play the row says (`said`) is held to the place's (`play`,
    "other" saying none), and outside it the play is not re-read (`play` None)."""
    read: list[dict[str, Any]] = []
    wrong: list[str] = []
    for m in DESCRIBED.finditer(line or ""):
        api, shown = m.group(1) + m.group(2), f"API 42-{m.group(1)}-{m.group(2)}"
        b = bores.get(api)
        at = (b["loc"] or spots.get(api)) if b else None
        if at is None:
            wrong.append(f"{shown}: a bore the row describes that the reader did not place")
            continue
        said = next((x[7:-5] for x in m.group(3).split(", ") if x.startswith("in the ") and x.endswith(" play")), None)
        play = qa.permian_play(at[0], at[1]) if in_box(at[0], at[1]) else None
        read.append({"api": api, "play": play, "said": said})
        if play is not None and said != (None if play == "other" else play):
            wrong.append(f"{shown}: the row says " + (f"the {said} play" if said else "no play") + ", its place "
                         + ("none of the named plays" if play == "other" else f"the {play} play"))
    return read, wrong


def held_to(name: str, line: str | None, got: list[str], absent: list[str]) -> dict[str, Any]:
    r = qa.compare(name, ROW, line, got, silent=not got)
    there = [a for a in absent if line and a in line]
    if got and there:
        r["agrees"] = False
        r["not_found"] = r.get("not_found", []) + [f"(the row says it, the source does not) {a}" for a in there]
    return r


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    t0 = time.time()
    wb, hz = held(WELLBORE, "wellbore"), held(DAF318, "daf318")
    latest = dt.date.fromisoformat(str(wb["downloaded"])[:10])
    print(f"dbf900.txt.gz as held: {wb['bytes']:,} bytes, listed {wb['listed']}, sha256 {wb['sha256'][:16]}; daf318 as "
          f"held: {hz['bytes']:,} bytes, listed {hz['listed']}, its sha256 the store's")
    ps = qa.parcels(golden)
    boxes = {name: qa.box(p["record"]["location.lat"], p["record"]["location.lon"], 2.0) for name, p in ps.items()}
    wanted = set().union(*(spotted_in(b) for b in boxes.values()))
    permits = horizontal_permits(DAF318)
    bores = scan(WELLBORE, list(boxes.values()), wanted, latest)
    spots = spots_of(sorted(bores))
    print(f"{len(wanted):,} API numbers spotted in the parcels' boxes; {len(bores):,} well bores read from the file "
          f"for them; {len(permits):,} API numbers on DAF318's permits; {len(spots):,} first bottom spots read; "
          f"{time.time() - t0:.0f} s")
    results = []
    for name, p in ps.items():
        near = placed(p["record"]["location.lat"], p["record"]["location.lon"], bores, spots)
        t = tally(near, permits, spots)
        got, absent = phrases(t)
        plays, wrong = plays_said(p["lines"].get(ROW), bores, spots)
        print(f"{name}: {json.dumps(t, ensure_ascii=False)}; plays {json.dumps(plays, ensure_ascii=False)}")
        r = held_to(name, p["lines"].get(ROW), got, absent)
        if wrong:
            r = {**r, "agrees": False, "not_found": r.get("not_found", []) + wrong}
        results.append({**r, "read": {**t, "plays": plays}})
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on files written here

def _rec(code: str, at: dict[int, str]) -> bytes:
    """A 247-character record of the file's layout: `at` maps a column (from 1) to the text that starts there."""
    b = bytearray(b" " * 247)
    b[0:2] = code.encode("ascii")
    for col, text in at.items():
        b[col - 1:col - 1 + len(text)] = text.encode("latin-1")
    return bytes(b)


def _deg(v: float) -> str:
    """A degree value as the file writes it: nine digits and the last over-punched with its sign."""
    n = round(abs(v) * 1e7)
    s = f"{n:010d}"
    return s[:9] + (_POS if v >= 0 else _NEG)[int(s[9])]


_P = (31.8, -103.9)


def _file(dirpath: str) -> str:
    """Eight bores around _P: what each one tests is said beside it."""
    def root(api: str, td: int = 0, plug: str = "N") -> bytes:
        return _rec("01", {3: api, 29: f"{td:05d}", 91: plug})

    def new_at(la: float, lo: float) -> bytes:
        return _rec("13", {12: "SURVEY WORDS NOT READ", 133: _deg(la), 143: _deg(lo)})

    def filing(w2: str = "", compl: str = "", filed: str = "") -> bytes:
        return _rec("03", {11: filed or "00000000", 32: w2 or "00000000", 40: compl or "00000000"})

    def perf(top: int, bottom: int) -> bytes:
        return _rec("07", {3: "001", 6: f"{top:05d}", 11: f"{bottom:05d}"})

    def form(nm: str, dp: int) -> bytes:
        return _rec("09", {6: nm.ljust(32), 38: f"{dp:05d}"})

    def h15(status: str, assigned: str = "00000000") -> bytes:
        return _rec("23", {11: status, 12: "999999", 108: assigned})

    comp = _rec("02", {3: "O0812345", 17: "08"})          # a lease key the reader never reads
    recs = [
        # 1: within, not plugged; three filings, the newest giving WOLFCAMP 7,000 again after 7,050; H-15 C over A
        root("38900001", 8000), comp, filing(w2="20100105"), form("WOLFCAMP", 7000), form("BONE  SPRING", 6000),
        filing(w2="20200105"), perf(7000, 7100), form("WOLFCAMP", 7050), filing(w2="20220105"),
        form("WOLFCAMP", 7000), new_at(31.812, -103.9), h15("C", "20240101"), h15("A"),
        # 2: within, plugged: its H-15 not counted
        root("38900002", 7500, "Y"), comp, filing(compl="20050301"), form("WOLFCAMP", 7100), new_at(31.795, -103.906),
        h15("A"),
        # 3: no new location: placed by its first bottom spot; on a DAF318 permit
        root("38900003", 9000), comp, filing(filed="20190101"), form("BONE SPRING", 6100),
        # 4: its bottom spot 2,000 ft and more from its new location; its most current H-15 with no status
        root("38900004", 8000), comp, filing(w2="20180101"), form("WOLFCAMP", 7300), new_at(31.79, -103.9),
        h15(" "), h15("A"),
        # 5: in the box, 2.07 mi off: not within
        root("38900005", 5000), comp, filing(w2="20000101"), form("DELAWARE", 4000), new_at(31.822, -103.876),
        # 6: perforated 1,500 ft below its total depth in its current completion; delinquent
        root("38900006", 9000), comp, filing(w2="20190101"), perf(9200, 10500), form("WOLFCAMP", 7500),
        comp, filing(w2="20180101"), perf(8000, 8900), form("WOLFCAMP", 7400), new_at(31.8, -103.91),
        h15("D", "20250301"),
        # 7: neither a new location nor a spot: not placed
        root("38900007", 4000), comp, filing(w2="20100101"), form("WOLFCAMP", 4000),
        # 8: a perforation under a completion with no filing yet is no one's; a filing with no date is the oldest
        root("38900008", 3000), comp, perf(3000, 9000), filing(), form("AUSTIN CHALK", 5000), new_at(31.802, -103.899),
    ]
    p = os.path.join(dirpath, "dbf900.txt.gz")
    with gzip.open(p, "wb") as fh:
        fh.write(b"\n".join(recs) + b"\n")
    return p


def _row(t: dict[str, Any]) -> str:
    """A row text as the line would give it for the fixtures' tally."""
    return ("oil and gas wells within 2 mi (RRC's Full Wellbore file of 2026-11-07, production through 2026-08, "
            f"FracFocus): {t['bores']} well bores, {t['horizontal']} horizontal, 2 on a lease or gas well reporting "
            f"production in the last 12 months, {t['plugged']} plugged — 3 of the well bores not plugged carry H-15 "
            f"reports, whose status RRC's guide gives as that of \"{H15_OF}\"; by each one's most current report: 1 "
            "\"Wellbore status has changed and bore is now COMPLIANT\", 1 \"H15 is DELINQUENT\", 1 with no status on "
            "it; the nearest delinquent is API 42-389-00006 at 0.6 mi, the status assigned 2025-03-01 — formations "
            "their filings top most often: WOLFCAMP (median 7,200 ft, 4 wells), BONE SPRING (median 6,050 ft, "
            "2 wells), AUSTIN CHALK (median 5,000 ft, 1 well) — nearest with a completion on file: API "
            "42-389-00008 at 0.2 mi")


def _self_checks(ok: Callable[..., None]) -> None:
    ok(signed(b"031629901B") == 31.6299012, "a latitude's sign over-punched plus", signed(b"031629901B"))
    ok(signed(b"103654321}") == -103.654321, "a longitude's sign over-punched minus", signed(b"103654321}"))
    ok(signed(b"000000000{") is None and signed(b"          ") is None, "zeros or blanks: no position")
    ok(_deg(-103.654321) == "103654321}" and signed(_deg(31.81).encode()) == 31.81, "the fixtures' degrees read back")
    late = dt.date(2026, 11, 8)
    ok(day(b"20240229", late) == (2024, 2, 29) and day(b"20240200", late) == (2024, 2, 0)
       and day(b"20261201", late) is None and day(b"18991231", late) is None and day(b"00000000", late) is None,
       "a date from 1900 to the download, a day out of range read as the month alone")
    with tempfile.TemporaryDirectory() as d:
        f = _file(d)
        boxes = [qa.box(_P[0], _P[1], 2.0)]
        bores = scan(f, boxes, {"38900003", "38900007"}, late)
        ok(sorted(bores) == ["38900001", "38900002", "38900003", "38900004", "38900005", "38900006", "38900007",
                         "38900008"],
           "the bores in the box, and those with no new location whose API number is wanted", sorted(bores))
        b1, b6, b8 = bores["38900001"], bores["38900006"], bores["38900008"]
        ok(tops(b1) == {"WOLFCAMP": 7000, "BONE SPRING": 6000}, "a formation's depth is the newest filing's, a name's "
           "spaces closed", tops(b1))
        ok(b1["h15"][0] == ("C", "2024-01-01") and bores["38900004"]["h15"][0] == ("", None),
           "the first H-15 report is the most current; a blank flag is no status")
        ok((current(b6) or {}).get("perfs") == [10500], "the current completion is the latest filing with perforations")
        ok(b8["filings"][0]["perfs"] == [] and b8["filings"][0]["date"] is None,
           "a perforation before any filing of its completion is no one's; a filing with no date is undated")
        spots = first_spots([{"api": "38900003", "gis_lat83": "31.805", "gis_long83": "-103.895"},
                             {"api": "38900003", "gis_lat83": "31.9", "gis_long83": "-103.8"},
                             {"api": "38900004", "gis_lat83": "40.0", "gis_long83": "-103.8"},
                             {"api": "38900004", "gis_lat83": "31.79", "gis_long83": "-103.893"},
                             {"api": "389", "gis_lat83": "31.8", "gis_long83": "-103.9"}])
        ok(spots == {"38900003": (31.805, -103.895), "38900004": (31.79, -103.893)},
           "an API number's first spot is kept, one outside Texas passed over, a county code alone joining none", spots)
        near = placed(_P[0], _P[1], bores, spots)
        ok([b["api"] for _d, b in near] == ["38900008", "38900003", "38900002", "38900006", "38900004", "38900001"],
           "within 2 mi on the ellipsoid, nearest first: not the bore 2.07 mi off nor the one placed nowhere",
           [b["api"] for _d, b in near])
        t = tally(near, {"38900003", "12300000"}, spots)
        ok(t["horizontal_by"] == {"bottom spot": 1, "perforations": 1, "permit": 1} and t["plugged"] == 1
           and t["placed_by_bottom_spot"] == 1, "horizontal by permit, by bottom spot and by perforations; plugged", t)
        ok(t["h15"] == {"held": 3, "statuses": {"C": 1, "D": 1}, "blank": 1,
                        "nearest_delinquent": {"api": "38900006", "m": t["h15"]["nearest_delinquent"]["m"],
                                               "assigned": "2025-03-01"}},
           "the H-15 reports of the bores not plugged, by each one's most current", t["h15"])
        ok(t["formations"] == [["WOLFCAMP", 7200, 4], ["BONE SPRING", 6050.0, 2], ["AUSTIN CHALK", 5000, 1]],
           "the three formations most bores carry, ties by name, at their medians", t["formations"])
        got, absent = phrases(t)
        row = _row(t)
        r = held_to("fixture", row, got, absent)
        ok(r["agrees"] and not absent, "the phrases are found in a row the line would write", r.get("not_found"))
        bad = row.replace(f"{t['bores']} well bores", f"{t['bores'] + 1} well bores")
        ok(not held_to("fixture", bad, got, absent)["agrees"], "a bore more in the row is found")
        bad = row.replace("WOLFCAMP (median 7,200 ft", "WOLFCAMP (median 7,250 ft")
        ok(not held_to("fixture", bad, got, absent)["agrees"], "a median moved is found")
        t2 = dict(t, h15={"held": 0, "statuses": {}, "blank": 0, "nearest_delinquent": None})
        got2, absent2 = phrases(t2)
        ok(not held_to("fixture", row, got2, absent2)["agrees"] and "H-15 reports" in absent2,
           "an H-15 clause the source gives no ground for is found")
        ok(held_to("silent", None, *phrases(tally([], set(), {})))["agrees"]
           and not held_to("silent", row, *phrases(tally([], set(), {})))["agrees"],
           "no bore within 2 mi: a silent row agrees, a speaking one does not")
        meta = os.path.join(d, "meta.json")
        with open(meta, "w", encoding="utf-8") as fh:
            json.dump({"sources": {"wellbore": {"bytes": os.path.getsize(f), "listed_modified": "2026-11-07"}}}, fh)
        with open(f + ".json", "w", encoding="utf-8") as fh:
            json.dump({"bytes": os.path.getsize(f), "listed_modified": "2026-11-07"}, fh)
        ok(held(f, "wellbore", meta)["bytes"] == os.path.getsize(f),
           "a download held to its note and the store's record")
        with open(f + ".json", "w", encoding="utf-8") as fh:
            json.dump({"bytes": os.path.getsize(f), "listed_modified": "2026-11-14"}, fh)
        try:
            held(f, "wellbore", meta)
            ok(False, "a download listed on another day than the store's stops the reader")
        except SystemExit:
            ok(True, "a download listed on another day than the store's stops the reader")
        dp = os.path.join(d, "daf318")
        with open(dp, "wb") as fh:
            for a in ("38900003", "38912300", "38900000"):
                r = bytearray(b"0" * 24 + b" " * 336)
                r[24:32] = a.encode("ascii")
                fh.write(bytes(r) + b"\r\n")
        ok(horizontal_permits(dp) == {"38900003", "38912300"}, "DAF318's API numbers, a zero unique number naming none",
           horizontal_permits(dp))
    pb = {"50100001": {"api": "50100001", "loc": (33.05, -102.75)}, "32900002": {"api": "32900002", "loc": None},
          "39300003": {"api": "39300003", "loc": (36.0, -101.5)}, "28300004": {"api": "28300004", "loc": (28.8, -98.0)}}
    ps = {"32900002": (31.9, -102.3)}
    row = ("— nearest with a completion on file: API 42-501-00001 at 0.1 mi, vertical or directional, total "
           "depth 5,300 ft, in the Permian (shelf and platform) play, completed 2018-08; 100 bbl of oil — nearest "
           "horizontal: API 42-329-00002 at 0.3 mi, horizontal, total depth 9,000 ft (true vertical), lateral "
           "10,000 ft, landed in the Wolfcamp by the formation tops filed for it and around it, in the Permian "
           "(Midland) play, completed 2020-01 — what each well's RRC filings say")
    read, wrong = plays_said(row, pb, ps)
    ok(not wrong and [(x["api"], x["play"], x["said"]) for x in read]
       == [("50100001", "Permian (shelf and platform)", "Permian (shelf and platform)"),
           ("32900002", "Permian (Midland)", "Permian (Midland)")],
       "each bore the row describes, found by its API number and placed at its new location or first bottom spot, "
       "the play said (its own clause, not the landing's) held to its place in the Permian box", (read, wrong))
    said = ("API 42-501-00001: the row says the Permian (Delaware) play, its place the Permian (shelf and "
            "platform) play")
    ok(plays_said(row.replace("(shelf and platform)", "(Delaware)"), pb, ps)[1] == [said],
       "a basin's play said of a bore on the shelf is found")
    pan = ("— nearest: API 42-393-00003 at 0.4 mi, vertical or directional, total depth 8,000 ft, completed "
           "1990-01 —")
    ok(not plays_said(pan, pb, ps)[1]
       and plays_said(pan.replace("ft, completed", "ft, in the Permian (Midland) play, completed"), pb, ps)[1]
       == ["API 42-393-00003: the row says the Permian (Midland) play, its place none of the named plays"],
       "in the Panhandle, which no Permian unit holds, no play is said, and one said is found")
    ef = "— nearest: API 42-283-00004 at 0.2 mi, horizontal, in the Barnett play, completed 2015-03 —"
    ok(plays_said(ef, pb, ps) == ([{"api": "28300004", "play": None, "said": "Barnett"}], []),
       "outside the box the play a field's name may give is not re-read")
    ok(plays_said("— nearest: API 42-501-09999 at 0.1 mi, horizontal, completed 2015-03 —", pb, ps)[1]
       == ["API 42-501-09999: a bore the row describes that the reader did not place"]
       and plays_said("the nearest delinquent is API 42-501-00001 at 0.6 mi, the status assigned 2025-03-01", pb,
                      ps) == ([], []),
       "a bore the row describes that the reader has not placed is found; the H-15 clause's nearest delinquent is not "
       "a described bore")


def self_test(quiet: bool = False) -> int:
    """The file's fields, the rules and the row's phrases on records written here; 0 where all hold, a check that
    raises counting as one that fails."""
    fails: list[str] = []
    n = [0]

    def ok(cond: bool, what: str, got: object = None) -> None:
        n[0] += 1
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    try:
        _self_checks(ok)
    except Exception as e:                                                 # noqa: BLE001
        fails.append(f"a check raised {type(e).__name__}: {e}")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's {n[0]} checks "
              + ("passed" if not fails else "failed: " + "; ".join(fails)))
    return len(fails)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
