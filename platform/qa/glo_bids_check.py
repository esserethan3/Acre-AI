#!/usr/bin/env python3
"""Re-read the state_lease_bids golden rows from the General Land Office's Tabulations of Bids as held, apart from
build_glo_lease_bids.py and glolease.py.

    python3 platform/qa/glo_bids_check.py GOLDEN.json OUT.json [RAW_DIR]     # RAW_DIR: data/water/raw/glo_lease_bids
    python3 platform/qa/glo_bids_check.py --self-test

WHAT IT READS. Every tabulation the builder downloaded, each held to the sha256 and size of its download note. The
builder reads each as laid-out text (pdftotext -layout) and finds a tract's county and acres at the end of its line.
This reader reads each page's words with their boxes (pdftotext -bbox) instead and places them by the tabulation's own
column headings. A tract is a line opening "MGL # n". Its acres are the figure on that line under the ACRES heading (or,
where the tabulation wraps them, on one of the two lines after it, never past the next tract's), a run of # standing for
no figure, and a word that glues a name to the figure ("Throckmorto168.35") is split in two. Its counties are the names
the roster spells at the end of the words between the description's column and the acres: a name glued to the word
before it ("DEPTHReeves") counts, names joined by "and" (or "an", the word cut short), "&" or a comma all count, and a
last word of six letters or more that begins one county alone is that county. Its bids are the dollar figures in the
lines from its own to the next tract's, a dollar sign printed as a word of its own counting, and the high bid is the
largest. It is a water tract where the words after its number and left of the description's column (and the next line's
there, unless that line holds a bid) name a bay, the Gulf, a lake, a bayou, a river, a creek, an island or a laguna, and
not where they open SURVEYED or PUBLIC SCHOOL LAND; it is limited in depth where its words before its first bid say
DEPTH. The sale's date is the one "TABULATION OF BIDS weekday MONTH d, yyyy" the words give. The bidders, the lease
numbers and the legal descriptions are never printed or kept: the words are read only for what is named above.

WRITES each row's phrases as the line phrases them: the sales and their span, the tracts in the parcel's county and
their high bids an acre (the median and the range, over the tracts whose acres the tabulation prints), the water and
depth-limited tracts, and the latest sale with a tract there. No request is made.

THE STORE'S DOCUMENTS. A download note is the fetch's own record, so a file fetched again agrees with its note
whatever it holds. The reader therefore says, before any row, whether the tabulations held are the ones the store
read, by the sha256 and size the store's meta records for each (it reads nothing else of the store): where one is
not, or one is missing or new, a row that differs may differ by the documents.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import html
import json
import os
import re
import statistics
import subprocess
import sys
from typing import Callable, NamedTuple, Sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "glo_lease_bids")
STORE = os.path.join(ROOT, "data", "oil", "glo_lease_bids.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
_WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
_MONEY = re.compile(r"\$\s*([\d,]+\.\d\d)")
_NUM = re.compile(r"^\d+(?:\.\d+)?$")
_WATER = re.compile(r"\b(?:BAYS?|GULF|LAKES?|BAYOUS?|RIVERS?|CREEKS?|ISLANDS?|LAGUNA)\b", re.I)
_UPLAND = re.compile(r"^(?:SURVEYED|PUBLIC SCHOOL LAND)\b", re.I)
_DATE = re.compile(r"TABULATION OF BIDS (?:MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY) ([A-Z]+ \d{1,2}, \d{4})")


class Word(NamedTuple):
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


def words(bbox_html: str) -> list[Word]:
    """Every word of every page, with its box, as pdftotext -bbox gives them."""
    out = []
    for p, page in enumerate(bbox_html.split("<page ")[1:]):
        for m in _WORD.finditer(page):
            out.append(Word(p, float(m[1]), float(m[2]), float(m[3]), float(m[4]), html.unescape(m[5])))
    return out


def lines(ws: list[Word], tol: float = 2.5) -> list[list[Word]]:
    """The words in lines, page by page and top to bottom, each line left to right."""
    out: list[list[Word]] = []
    for w in sorted(ws, key=lambda w: (w.page, w.y0, w.x0)):
        if out and out[-1][0].page == w.page and abs(out[-1][0].y0 - w.y0) <= tol:
            out[-1].append(w)
        else:
            out.append([w])
    return [sorted(ln, key=lambda w: w.x0) for ln in out]


def _text(ln: list[Word]) -> str:
    return " ".join(w.text for w in ln)


def columns(ls: list[list[Word]]) -> dict[str, float]:
    """The headings' left edges: AREA, COUNTY and ACRES, from the first line holding all three; the description starts
    at the first heading right of AREA."""
    for ln in ls:
        t = [w.text for w in ln]
        if "AREA" in t and "COUNTY" in t and "ACRES" in t:
            area = next(w for w in ln if w.text == "AREA")
            right = [w for w in ln if w.x0 > area.x1 + 5]
            return {"area": area.x0, "desc": min(w.x0 for w in right), "county": next(w.x0 for w in ln
                                                                                     if w.text == "COUNTY"),
                    "acres": next(w.x0 for w in ln if w.text == "ACRES")}
    raise ValueError("no heading line with AREA, COUNTY and ACRES")


def _tract_no(ln: list[Word]) -> int | None:
    t = [w.text for w in ln[:3]]
    if len(t) >= 3 and t[0] == "MGL" and t[1] == "#" and t[2].isdigit():
        return int(t[2])
    if len(t) >= 2 and t[0] == "MGL" and re.fullmatch(r"#\d+", t[1]):
        return int(t[1][1:])
    return None


def counties_at_end(s: str, names: list[str]) -> list[str]:
    """The run of county names at the end of the text: names as the roster spells them (in capitals and small letters,
    so the descriptions' capitals do not count), one glued to the word before it counting, joined by "and", "&" or
    commas; else a last word of six letters or more that begins one county alone."""
    s2 = re.sub(r",?\s*TX\s*$", "", s.rstrip())
    found: list[tuple[int, int, str]] = []
    for c in sorted(names, key=len, reverse=True):
        for m in re.finditer(r"(?<![a-z])" + re.escape(c) + r"(?![a-z])", s2):
            if not any(m.start() < e and st < m.end() for st, e, _c in found):
                found.append((m.start(), m.end(), c))
    found.sort()
    run: list[tuple[int, int, str]] = []
    for st, en, c in reversed(found):
        gap = s2[en:(run[0][0] if run else len(s2))]
        if re.fullmatch(r"\s*(?:,|and|an|&)?\s*", gap):
            run.insert(0, (st, en, c))
        else:
            break
    out = list(dict.fromkeys(c for _s, _e, c in run))
    if out:
        return out
    m = re.search(r"([A-Z][a-z]{5,})$", s2)
    if m:
        cut = [c for c in names if c.startswith(m[1]) and c != m[1]]
        if len(cut) == 1:
            return cut
    return []


def _unglue(ln: list[Word], col: dict[str, float]) -> list[Word]:
    """A word reaching into the ACRES column that glues a name to the acres ("Throckmorto168.35") split in two, the name
    left of the figure."""
    out = []
    for w in ln:
        m = re.fullmatch(r"(.*[A-Za-z])(\d+(?:\.\d+)?|#{3,})", w.text)
        if m and w.x1 >= col["acres"] - 2:
            cut = w.x0 + (w.x1 - w.x0) * len(m[1]) / len(w.text)
            out += [Word(w.page, w.x0, w.y0, cut, w.y1, m[1]), Word(w.page, cut, w.y0, w.x1, w.y1, m[2])]
        else:
            out.append(w)
    return out


def _place(ln: list[Word], col: dict[str, float], names: list[str]) -> tuple[list[str], float | None] | None:
    """(counties, acres) from one line: the acres the number under ACRES (or a run of #, printed for no figure), the
    counties at the end of the words right of the description's start and left of the acres."""
    ln = _unglue(ln, col)
    acres_w = [w for w in ln if w.x1 >= col["acres"] - 2 and (_NUM.match(w.text) or re.fullmatch(r"#{3,}", w.text))]
    if not acres_w:
        return None
    a = acres_w[-1]
    acres = None if a.text.startswith("#") else float(a.text)
    left = " ".join(w.text for w in ln if w.x1 <= a.x0 + 0.1 and w.x0 >= col["desc"] - 1)
    cs = counties_at_end(left, names)
    return (cs, acres) if cs else None


def tabulation(bbox_html: str, names: list[str]) -> dict:
    ws = words(bbox_html)
    ls = lines(ws)
    days = set(_DATE.findall(" ".join(_text(ln) for ln in ls)))
    if len(days) != 1:
        raise ValueError(f"the tabulation's sale date is {sorted(days)}, not one date")
    day = _dt.datetime.strptime(days.pop().title(), "%B %d, %Y").date().isoformat()
    col = columns(ls)
    tracts: list[dict] = []
    cur: dict | None = None
    for i, ln in enumerate(ls):
        n = _tract_no(ln)
        if n is not None:
            p = _place(ln, col, names)
            if p is None:
                for nxt in ls[i + 1:i + 3]:
                    if _tract_no(nxt) is not None:
                        break
                    if not _MONEY.search(_text(nxt)):
                        p = _place(nxt, col, names)
                        if p:
                            break
            if p is None:
                raise ValueError(f"tract {n} is placed in no county")
            k = next(j for j, w in enumerate(ln) if w.text in (str(n), f"#{n}"))
            area = " ".join(w.text for w in ln[k + 1:] if w.x0 < col["desc"] - 1)
            nl = ls[i + 1] if i + 1 < len(ls) else []
            nxt_area = (" ".join(w.text for w in nl if w.x0 < col["desc"] - 1)
                        if nl and _tract_no(nl) is None and not _MONEY.search(_text(nl)) else "")
            kind = (area + " " + nxt_area).strip()
            cur = {"sale": day, "area": n, "counties": p[0], "acres": p[1], "bids": [], "text": _text(ln),
                   "water": bool(_WATER.search(kind)) and not _UPLAND.match(area)}
            tracts.append(cur)
            continue
        if cur is not None:
            money = [float(x.replace(",", "")) for x in _MONEY.findall(_text(ln))]
            if money:
                cur["bids"] += money
            elif not cur["bids"]:
                cur["text"] += " " + _text(ln)
    out = []
    for t in tracts:
        if not t["bids"]:
            raise ValueError(f"tract {t['area']} shows no bid")
        hi = max(t["bids"])
        out.append({"sale": t["sale"], "area": t["area"], "counties": t["counties"], "acres": t["acres"],
                    "bids": len(t["bids"]), "high_usd": hi,
                    "usd_per_acre": round(hi / t["acres"], 2) if t["acres"] else None,
                    "depth_limited": "DEPTH" in t["text"].upper(), "water": t["water"]})
    return {"sale": day, "tracts": out}


# ---------------------------------------------------------------- the row

def _usd(x: float) -> str:
    return f"${x:,.0f}"


def _day(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def phrases(county: str | None, sales: list[dict]) -> list[str]:
    if not county:
        return []
    name = county.strip()
    if name.lower().endswith(" county"):
        name = name[:-len(" county")].strip()
    days = sorted(s["sale"] for s in sales)
    ts = [t for s in sales for t in s["tracts"] if name in t["counties"]]
    if not ts:
        return []
    # from the row's first words, the office whose tabulations these are (2026-12-13)
    head = (f"The General Land Office's sealed-bid lease sales of state minerals, {len(days)} from "
            f"{_dt.date.fromisoformat(days[0]):%B %Y} to {_day(days[-1])} (its Tabulations of Bids): in {name} County ")
    per = sorted(t["usd_per_acre"] for t in ts if t["usd_per_acre"] is not None)
    if len(ts) == 1:
        t = ts[0]
        body = (f"one tract drew a bid, on {_day(t['sale'])}: {t['acres']:,g} acres, the high bid "
                f"{_usd(t['usd_per_acre'])} an acre" if t["usd_per_acre"] is not None
                else f"one tract drew a bid, on {_day(t['sale'])}, its acres not printed")
        notes = [x for x in ("under a river, a bay or a lake" if t["water"] else None,
                             "limited to depths below a well already drilled" if t["depth_limited"] else None) if x]
        return [head + body + ((", " + " and ".join(notes)) if notes else "") + " — "]
    body = f"{len(ts)} tracts drew bids"
    if per:
        over = f" (over the {len(per)} whose acres the tabulation prints)" if len(per) < len(ts) else ""
        rng = f", from {_usd(per[0])} to {_usd(per[-1])}" if len(per) > 1 else ""
        body += f", the high bid a median {_usd(statistics.median(per))} an acre{over}{rng}"
    else:
        body += ", their acres not printed"
    water = sum(1 for t in ts if t["water"])
    depth = sum(1 for t in ts if t["depth_limited"])
    tail = []
    if water:
        tail.append(f"; {water} of them under a river, a bay or a lake")
    if depth:
        tail.append(f"; {depth} limited to depths below a well already drilled")
    latest = max(t["sale"] for t in ts)
    lt = [t for t in ts if t["sale"] == latest]
    lp = sorted(t["usd_per_acre"] for t in lt if t["usd_per_acre"] is not None)
    if len(lt) == 1:
        last = f"one tract, the high bid {_usd(lp[0])} an acre" if lp else "one tract, its acres not printed"
    else:
        last = (f"{len(lt)} tracts, the high bid a median {_usd(statistics.median(lp))} an acre" if lp
                else f"{len(lt)} tracts, their acres not printed")
    return [head + body + "".join(tail) + f"; the latest here, on {_day(latest)}: {last} — "]


def held(raw: str) -> list[tuple[str, dict]]:
    with open(os.path.join(raw, "index.json"), encoding="utf-8") as fh:
        index = json.load(fh)
    out = []
    for f in index["files"]:
        name = f["name"] if isinstance(f, dict) else str(f)
        with open(os.path.join(raw, name + ".json"), encoding="utf-8") as fh:
            note = json.load(fh)
        path = os.path.join(raw, name)
        with open(path, "rb") as fh:
            body = fh.read()
        if hashlib.sha256(body).hexdigest() != note["sha256"] or len(body) != int(note["bytes"]):
            raise SystemExit(f"{name} is not the file its download note records")
        out.append((path, note))
    return out


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The tabulations the store says it read, each by its sha256 and size, and the day: of the store, its meta
    alone."""
    meta = qa.store_meta(path)
    if not meta:
        return [], None
    files = [{"name": f["name"], "sha256": f["sha256"], "bytes": f["bytes"]} for f in meta["files"]]
    return files, meta.get("retrieved")


def county_names() -> list[str]:
    with open(COUNTIES, encoding="utf-8") as fh:
        return sorted({f["properties"]["name"] for f in json.load(fh)["features"]})


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    raw = argv[3] if len(argv) > 3 else RAW
    names = county_names()
    sales = []
    notes = []
    for path, note in held(raw):
        bb = subprocess.run(["pdftotext", "-bbox", path, "-"], capture_output=True, text=True, check=True).stdout
        sales.append(tabulation(bb, names))
        notes.append(dict(note, name=os.path.basename(path)))
    n = sum(len(s["tracts"]) for s in sales)
    by: dict[str, int] = {}
    for s in sales:
        for t in s["tracts"]:
            for c in t["counties"]:
                by[c] = by.get(c, 0) + 1
    print(f"{len(sales)} tabulations as held, {sales and min(s['sale'] for s in sales)} to "
          f"{sales and max(s['sale'] for s in sales)}: {n} tracts, in {len(by)} counties")
    print("they are " + qa.same_documents(notes, *store_read())[1])
    results = []
    for name, p in qa.parcels(golden).items():
        got = phrases(p["record"].get("parcel.county"), sales)
        results.append(qa.compare(name, "state_lease_bids", p["lines"].get("state_lease_bids"), got, silent=not got))
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on word boxes written here

def _page(rows: Sequence[Sequence[tuple[float, str]]]) -> str:
    """A page of words: each row a list of (x, text), rows 12 points apart."""
    out = ['<page width="612.000000" height="792.000000">']
    for r, row in enumerate(rows):
        y = 100.0 + 12 * r
        for x, t in row:
            out.append(f'<word xMin="{x:.6f}" yMin="{y:.6f}" xMax="{x + 6 * len(t):.6f}" yMax="{y + 9:.6f}">'
                       f'{html.escape(t)}</word>')
    return "\n".join(out + ["</page>"])


def _fixture() -> str:
    head = [[(200, "TABULATION"), (266, "OF"), (284, "BIDS"), (314, "TUESDAY"), (362, "OCTOBER"), (410, "20,"),
             (434, "2026")],
            [(60, "AREA"), (180, "LEGAL"), (220, "DESCRIPTION"), (470, "COUNTY"), (530, "ACRES")]]
    t1 = [[(20, "MGL"), (40, "#"), (48, "22"), (60, "SURVEYED"), (180, "280"), (210, "ACRES,"), (250, "LIMITED"),
           (300, "TO"), (320, "THE"), (346, "DEPTHS"), (470, "Reeves"), (530, "280.00000")],
          [(60, "SCHOOL"), (100, "LAND"), (180, "THE"), (204, "FOO")],
          [(120, "BIDDER"), (300, "$728,000.00"), (380, "MF122683")],
          [(120, "BIDDER"), (300, "$500,000.00")]]
    t2 = [[(20, "MGL"), (40, "#"), (48, "25"), (60, "GALVESTON"), (120, "BAY"), (180, "40"), (210, "ACRES"),
           (440, "DEPTHGalveston"), (530, "40.00000")],
          [(120, "BIDDER"), (300, "$12,000.00")]]
    t3 = [[(20, "MGL"), (40, "#"), (48, "30"), (60, "PECOS"), (100, "RIVER"), (180, "TRACT"), (470, "Loving"),
           (510, "and"), (530, "#######")],
          [(120, "BIDDER"), (300, "$3,000.00")]]
    t4 = [[(20, "MGL"), (40, "#"), (48, "40"), (60, "SURVEYED"), (180, "TRACT"), (470, "Throckmorto168.35")],
          [(120, "BIDDER"), (300, "$"), (306, "126,430.85")]]
    t5 = [[(20, "MGL"), (40, "#"), (48, "41"), (60, "GALVESTON"), (120, "BAY"), (180, "TRACT"), (470, "Chambers"),
           (525, "an320")],
          [(60, "BLUE"), (90, "RIVER"), (120, "OIL"), (300, "$85,632.00")]]
    t6 = [[(20, "MGL"), (40, "#"), (48, "42"), (60, "STATE"), (100, "TRACT"), (180, "TRACT"), (470, "Ward"),
           (530, "10.00000")],
          [(60, "BLUE"), (90, "RIVER"), (120, "OIL"), (300, "$5,000.00")]]
    return _page(head + t1 + t2 + t3 + t4 + t5 + t6)


def _raises(f: Callable[[], object]) -> bool:
    try:
        f()
    except (ValueError, KeyError, StopIteration):
        return True
    return False


def self_test(quiet: bool = False) -> int:
    """The word boxes, the columns, the tracts' counties, acres, bids and flags, and the row's phrases on a page written
    here; 0 where all hold, a check that raises counting as one that fails."""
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
    names = ["Chambers", "Galveston", "Live Oak", "Loving", "Reeves", "Throckmorton", "Ward"]
    tab = tabulation(_fixture(), names)
    ts = {t["area"]: t for t in tab["tracts"]}
    ok(tab["sale"] == "2026-10-20" and sorted(ts) == [22, 25, 30, 40, 41, 42], "the sale's date and the six tracts",
       tab["sale"])
    ok(ts[40]["counties"] == ["Throckmorton"] and ts[40]["acres"] == 168.35 and ts[40]["high_usd"] == 126430.85,
       "a county cut short glued to the acres (Throckmorto168.35), a dollar sign as a word of its own", ts[40])
    ok(ts[41]["counties"] == ["Chambers"] and ts[41]["acres"] == 320 and ts[41]["water"],
       "a second county cut to 'an' glued to the acres (an320)", ts[41])
    ok(not ts[42]["water"], "a bid line under the tract naming a river is no area of the tract's", ts[42])
    ok(ts[22]["counties"] == ["Reeves"] and ts[22]["acres"] == 280 and ts[22]["bids"] == 2
       and ts[22]["high_usd"] == 728000 and ts[22]["usd_per_acre"] == 2600 and ts[22]["depth_limited"]
       and not ts[22]["water"], "an upland tract: its county, acres, bids, the high bid an acre, its depth limit",
       ts[22])
    ok(ts[25]["counties"] == ["Galveston"] and ts[25]["water"] and ts[25]["depth_limited"],
       "a bay tract, its county glued to the word before it (DEPTHGalveston)", ts[25])
    ok(ts[30]["acres"] is None and ts[30]["usd_per_acre"] is None and ts[30]["water"],
       "a tract whose acres the tabulation prints as #######, under a river", ts[30])
    ok(counties_at_end("FOO BAR Loving and Ward", names) == ["Loving", "Ward"]
       and counties_at_end("FOO LOVING", names) == [] and counties_at_end("FOO Galves", names) == ["Galveston"]
       and counties_at_end("FOO Live Oak", names) == ["Live Oak"],
       "the counties at a line's end: two joined, capitals not a county, a name cut short, a name of two words")
    ok(_raises(lambda: tabulation(_fixture().replace(">Reeves<", ">REEVES<"), names)),
       "a tract placed in no county fails")
    ok(_raises(lambda: tabulation(_fixture().replace(">$12,000.00<", ">none<"), names)), "a tract with no bid fails")
    ok(_raises(lambda: tabulation(_fixture().replace(">TUESDAY<", ">TODAY<"), names)), "no sale date fails")
    sales = [tab, {"sale": "2019-10-08", "tracts": [dict(ts[22], sale="2019-10-08", usd_per_acre=1000.0,
                                                         depth_limited=False)]}]
    got = phrases("Reeves County", sales)
    ok(got == ["The General Land Office's sealed-bid lease sales of state minerals, 2 from October 2019 to October "
               "20, 2026 (its Tabulations of Bids): in Reeves County 2 tracts drew bids, the high bid a median "
               "$1,800 an acre, from $1,000 to $2,600; 1 limited to depths below a well already drilled; the latest "
               "here, on October 20, 2026: one tract, the high bid $2,600 an acre — "],
       "the row's phrase for a county of two tracts, from the row's first words", got)
    one = phrases("Galveston", sales)
    ok(one == ["The General Land Office's sealed-bid lease sales of state minerals, 2 from October 2019 to October "
               "20, 2026 (its Tabulations of Bids): in Galveston County one tract drew a bid, on October 20, 2026: 40 "
               "acres, the high bid $300 an acre, under a river, a bay or a lake and limited to depths below a well "
               "already drilled — "],
       "a county of one tract, its notes", one)
    ok(phrases("Ector", sales) == [] and phrases(None, sales) == [], "a county with no tract, and none, are silent")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
