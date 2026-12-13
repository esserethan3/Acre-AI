#!/usr/bin/env python3
"""Re-read the ul_surface and ul_water golden rows from University Lands' Rate and Damage Schedule as held and its
sections as the overlay holds them, apart from build_university_lands.py, ulsurface.py and ulwater.py.

    python3 platform/qa/ul_check.py GOLDEN.json OUT.json [RAW_DIR]     # RAW_DIR: data/water/raw/university_lands
    python3 platform/qa/ul_check.py --self-test

THE SCHEDULE. The PDF as the builder downloaded it, held to the sha256 and size its download note records. The builder
reads it whole in reading order (pdftotext -raw) and cuts each section from its heading. This reader reads it as
laid-out text (pdftotext -layout), and only the schedule's pages 1 to 13 (the file's pages 2 to 14), sections I to XIII:
the pages after them, on payment and the University's representatives, are not read. Each page's head and foot are taken
off, and the effective date the first page's head prints must be the one every page's foot prints. Each figure is read
from its own section and item by the item's own words, each once: a new well location's four depths and the wellbore
added on a pad (I.A), the frac pits and their contract (I.B), caliche on and off University Lands (II), a road easement
and its width (V.A), a new pipeline easement by pipe size for University Lands' own mineral lessees (VI.A) and for
others (VII.A) and its term, water piped onto or off its land (IX), water produced from its land for oil and gas
development (XII.B) and a disposal well (XIII.A). Anything not found as printed fails the reader: nothing is guessed.

THE SECTIONS. University Lands' own layer of its sections is on ArcGIS Online, which this program does not ask, so its
sections are read from the overlay the builder wrote (data/overlays/university_lands.geojson), each with its block,
section and county. The reader finds the section holding the centroid, or the nearest point of each section's outline,
its own way: shapely's nearest points in Texas Centric Albers (EPSG:3083), measured on the GRS80 ellipsoid, where the
line finds the nearest point on a plane about the centroid. A section drawn in parts is counted once, and the reach is
25 mi, as the line says.

WRITES each row's phrases as the line phrases them: where the parcel lies against the sections (the one holding it, or
the nearest and how far, with how many lie within 25 mi on the water row), the effective date, and every figure of each
row's charges. Since 2026-12-13 it writes each row's statement whole as well, from its first word to the last figure
of its charges, and for the water row's words on what the water is for it reads that XII.B names road maintenance
beside drilling, completions and construction. No request is made.

THE STORES' DOCUMENT. The download note is the fetch's own record, so a file fetched again agrees with its note
whatever it holds. The reader therefore says, before any row, whether the schedule held is the one the two stores
read, by the sha256 and size each store's meta records (it reads nothing else of a store): where it is not, a row
that differs may differ by the document.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
import sys
from typing import Callable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "university_lands")
OVERLAY = os.path.join(ROOT, "data", "overlays", "university_lands.geojson")
STORES = (os.path.join(ROOT, "data", "water", "university_lands_water.json"),
          os.path.join(ROOT, "data", "oil", "university_lands_surface.json"))
HEAD = "University Lands' Rate and Damage Schedule, "
USES = " — drilling and completions, construction and road maintenance — "
FILE = "Rate_Damage_Schedule.pdf"
FIRST, LAST = 2, 14                                    # the file's pages holding the schedule's pages 1 to 13
SECTIONS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII")
REACH_MI = 25.0
GAL_PER_ACRE_FOOT = 325_851.4
GAL_PER_BBL = 42
_HEAD = re.compile(r"^\s*(UNIVERSITY LANDS|RATE AND DAMAGE SCHEDULE|"
                   r"This schedule supersedes all previous Rate and Damage Schedules)\s*$")
_FOOT = re.compile(r"^\s*Rate & Damage Schedule\s+(\d+)\s+Effective:\s+(\w+ \d{1,2}, \d{4})\s*$")
_EFFECTIVE = re.compile(r"^\s*EFFECTIVE\s+(\w+ \d{1,2}, \d{4})\s*$")
_ITEM = re.compile(r"^\s*(\d+)\.\s+\S")
_SUB = re.compile(r"^\s*([A-H])\.\s+\S")


def _n(s: str) -> float:
    return float(s.replace(",", "").rstrip("."))


def _date(s: str) -> str:
    return _dt.datetime.strptime(s, "%B %d, %Y").date().isoformat()


# ---------------------------------------------------------------- the schedule's text

def pages(text_by_page: list[tuple[int, str]]) -> tuple[str, str]:
    """(the effective date, the schedule's text with every page's head and foot taken off); each page's foot must give
    its own page number and the date the first page's head gives."""
    effective, body = None, []
    for k, (pdf_page, text) in enumerate(text_by_page):
        lines = text.split("\n")
        feet = [m for m in (_FOOT.match(ln) for ln in lines) if m]
        if len(feet) != 1 or int(feet[0][1]) != pdf_page - 1:
            raise ValueError(f"page {pdf_page}: {len(feet)} feet, or not its own page number")
        if k == 0:
            heads = [m for m in (_EFFECTIVE.match(ln) for ln in lines) if m]
            if len(heads) != 1:
                raise ValueError("the first page's head does not print one effective date")
            effective = heads[0][1]
        if feet[0][2] != effective:
            raise ValueError(f"page {pdf_page}'s foot is effective {feet[0][2]}, not {effective}")
        body += [ln for ln in lines if not (_FOOT.match(ln) or _HEAD.match(ln) or _EFFECTIVE.match(ln))]
    assert effective is not None
    return _date(effective), "\n".join(body)


def sections(text: str) -> dict[str, list[str]]:
    """Each section's lines, from its heading (its numeral and a capital) to the next heading, I to XIII in order; a
    later section's lines are not kept, and a heading twice fails."""
    out: dict[str, list[str]] = {}
    cur = None
    pat = re.compile(r"^\s*([IVXL]+)\.\s+[A-Z]")
    for ln in text.split("\n"):
        m = pat.match(ln)
        if m:
            if m[1] in out:
                raise ValueError(f"section {m[1]}'s heading twice")
            if m[1] not in SECTIONS:
                cur = None
                continue
            if list(out) + [m[1]] != list(SECTIONS[:len(out) + 1]):
                raise ValueError(f"section {m[1]} out of order after {list(out)}")
            cur = m[1]
            out[cur] = []
        if cur:
            out[cur].append(ln)
    if list(out) != list(SECTIONS):
        raise ValueError(f"the sections read are {list(out)}")
    return out


def sub(lines: list[str], letter: str) -> list[str]:
    """A section's lines from its subsection's letter to the next letter."""
    out, on = [], False
    for ln in lines:
        m = _SUB.match(ln)
        if m:
            on = m[1] == letter
        if on:
            out.append(ln)
    if not out:
        raise ValueError(f"no subsection {letter}")
    return out


def items(lines: list[str]) -> dict[int, list[str]]:
    """Each numbered item's lines, to the next item."""
    out: dict[int, list[str]] = {}
    cur = None
    for ln in lines:
        m = _ITEM.match(ln)
        if m:
            cur = int(m[1])
            if cur in out:
                raise ValueError(f"item {cur} twice")
            out[cur] = []
        if cur is not None:
            out[cur].append(ln)
    return out


def _words(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


def _one(pattern: str, text: str, what: str) -> tuple[float, ...]:
    found = re.findall(pattern, text)
    if len(found) != 1:
        raise ValueError(f"{what}: found {len(found)} times, not once")
    got = found[0] if isinstance(found[0], tuple) else (found[0],)
    return tuple(_n(x) for x in got)


def _right(lines: list[str], start: str) -> str:
    """The item's right-hand column: from the column where `start` begins on its line, on that line and every later
    line of the item."""
    for i, ln in enumerate(lines):
        c = ln.find(start)
        if c > 0:
            return _words([x[c:] for x in lines[i:]])
    raise ValueError(f"no {start!r} in the item")


def schedule(text_by_page: list[tuple[int, str]]) -> dict:
    effective, body = pages(text_by_page)
    s = sections(body)
    a = items(sub(s["I"], "A"))
    if sorted(a) != [1, 2, 3, 4, 5]:
        raise ValueError(f"I.A's items are {sorted(a)}")
    tiers = [_one(r"Less than ([\d,]+) feet measured depth.*?\$([\d,]+\.\d\d)", _words(a[1]), "I.A.1"),
             _one(r"([\d,]+) feet to ([\d,]+) feet measured depth.*?\$([\d,]+\.\d\d)", _words(a[2]), "I.A.2"),
             _one(r"([\d,]+) feet to ([\d,]+) feet measured depth.*?\$([\d,]+\.\d\d)", _words(a[3]), "I.A.3"),
             _one(r"Greater than ([\d,]+) feet measured depth.*?\$([\d,]+\.\d\d)", _words(a[4]), "I.A.4")]
    added = _one(r"Each additional wellbore located on the same well pad \$([\d,]+\.\d\d)", _words(a[5]), "I.A.5")[0]
    if not ("INCLUDING HORIZONTAL SECTION OF THE WELLBORE" in _words(s["I"])):
        raise ValueError("section I does not say the horizontal section is counted in the depth")
    b = sub(s["I"], "B")
    years = {"five (5)": 5}
    ct = re.findall(r"Requires a (\w+ \(\d+\)) year contract prior to construction", _words(b))
    if len(ct) != 1 or ct[0] not in years:
        raise ValueError("I.B does not say its contract's years once")
    bi = items(b)
    fw = _one(r"Fresh water frac pit NEGOTIABLE \$([\d.]+)/sq\. ft\. Min\. \$([\d,]+\.\d\d)", _words(bi[1]), "I.B.1")
    pw = _one(r"Produced water frac pit NEGOTIABLE \$([\d.]+)/sq\. ft\. Min\. \$([\d,]+\.\d\d)", _words(bi[2]), "I.B.2")
    ci = items(s["II"])
    on = _one(r"Caliche or Limestone NEGOTIABLE \(for use on University Lands\) Min\. \$([\d.]+)/yd3", _words(ci[1]),
              "II.1")
    off = _one(r"Caliche or Limestone NEGOTIABLE \(for use off University Lands\) Min\. \$([\d.]+)/yd3", _words(ci[2]),
               "II.2")
    va = sub(s["V"], "A")
    road = _one(r"Road requiring an easement \(Not to exceed (\d+) ft\. width\) NEGOTIABLE Min\. \$([\d.,]+)/rod",
                _words(items(va)[1]), "V.A.1")
    pipes = {}
    for sec in ("VI", "VII"):
        pa = sub(s[sec], "A")
        term = _one(r"New Pipeline Easement \(Maximum (\d+)-year term\)", _words(pa[:1]), f"{sec}.A's term")[0]
        pi = items(pa)
        sizes = [_one(r"Less than (\d+) inches NEGOTIABLE Min\. \$([\d.,]+)/rod", _words(pi[1]), f"{sec}.A.1"),
                 _one(r"(\d+) inches to Less than (\d+) inches NEGOTIABLE Min\. \$([\d.,]+)/rod", _words(pi[2]),
                      f"{sec}.A.2"),
                 _one(r"(\d+) inches to Less than (\d+) inches NEGOTIABLE Min\. \$([\d.,]+)/rod", _words(pi[3]),
                      f"{sec}.A.3"),
                 _one(r"(\d+) inches or Greater NEGOTIABLE Min\. \$([\d.,]+)/rod", _words(pi[4]), f"{sec}.A.4")]
        pipes[sec] = {"term": term, "sizes": sizes}
    ix = _words(items(s["IX"])[1])
    fresh = _one(r"FW\s*[–-]\s*Min\.\s*\$([\d.]+)(?!/)", ix, "IX's fresh water")[0]
    produced = _one(r"PW\s*[–-]\s*Min\.\s*\$([\d.]+)/bbl", ix, "IX's produced water")[0]
    ix_term = _one(r"limited to a maximum of (\d+)-\s*years", ix, "IX's term")[0]
    xb = items(sub(s["XII"], "B"))
    sale = _one(r"Water produced from University Lands for oil or gas well development including drilling & "
                r"completions, construction, \$([\d.]+)/bbl\.", _words(xb[1]), "XII.B.1")[0]
    if len(re.findall(r"\broad maintenance, etc\.", _words(xb[1]))) != 1:
        raise ValueError("XII.B.1 does not name road maintenance among the water's uses once")
    xa = items(sub(s["XIII"], "A"))
    swd = _one(r"Min\. Prepaid \$([\d,]+) for (\d+)-year term plus \$([\d.]+)/bbl\. for UL water and \$([\d.]+)/bbl\. "
               r"for non UL water injected into the disposal well, or \$([\d,]+) a month \(the greater of the two\)",
               _right(xa[1], "Min. Prepaid"), "XIII.A.1")
    return {"effective": effective, "tiers": tiers, "added": added, "pit_years": years[ct[0]], "fresh_pit": fw,
            "produced_pit": pw, "caliche": (on[0], off[0]), "road": road, "pipes": pipes,
            "pipeline": {"fresh": fresh, "produced": produced, "term": ix_term}, "sale": sale, "swd": swd}


def read_pdf(pdf: str) -> list[tuple[int, str]]:
    return [(p, subprocess.run(["pdftotext", "-layout", "-f", str(p), "-l", str(p), pdf, "-"], capture_output=True,
                               text=True, check=True).stdout) for p in range(FIRST, LAST + 1)]


# ---------------------------------------------------------------- the sections

class Sections:
    """The overlay's sections in EPSG:3083, with the outlines' nearest points measured on GRS80."""

    def __init__(self, features: list[dict]):
        from pyproj import Geod, Transformer
        from shapely.geometry import shape
        from shapely.ops import transform
        from shapely.strtree import STRtree
        self.fwd = Transformer.from_crs("EPSG:4326", "EPSG:3083", always_xy=True)
        self.inv = Transformer.from_crs("EPSG:3083", "EPSG:4326", always_xy=True)
        self.geod = Geod(ellps="GRS80")
        self.props = [dict(f.get("properties") or {}) for f in features]
        self.geoms = [transform(self.fwd.transform, shape(f["geometry"])) for f in features]
        self.tree = STRtree(self.geoms)

    def near(self, lat: float, lon: float) -> dict | None:
        from shapely.geometry import Point
        from shapely.ops import nearest_points
        x, y = self.fwd.transform(lon, lat)
        pt = Point(x, y)
        reach = REACH_MI * qa.MILE
        hits: dict[tuple, dict] = {}
        inside = None
        for i in self.tree.query(pt.buffer(reach * 1.05)):
            g, p = self.geoms[int(i)], self.props[int(i)]
            key = (p.get("BLOCK"), p.get("SECTION"), p.get("COUNTY"))
            if g.covers(pt):
                d = 0.0
                inside = inside or p
            else:
                q = nearest_points(g.boundary, pt)[0]
                qlon, qlat = self.inv.transform(q.x, q.y)
                d = self.geod.inv(lon, lat, qlon, qlat)[2]
            if d <= reach and (key not in hits or d < hits[key]["d"]):
                hits[key] = dict(p, d=d)
        if not hits:
            return None
        nearest = min(hits.values(), key=lambda h: (h["d"], str(h.get("BLOCK")), str(h.get("SECTION"))))
        return {"inside": inside, "nearest": nearest, "within": len(hits)}


# ---------------------------------------------------------------- the rows' phrases

def _usd_s(x: float) -> str:
    """Dollars as the surface row writes them: whole dollars bare, else to the cent."""
    return f"${x:,.0f}" if x == int(x) else f"${x:,.2f}"


def _usd_w(x: float) -> str:
    """Dollars as the water row writes them: to the cent under $100, else whole."""
    return f"${x:,.2f}" if x < 100 else f"${x:,.0f}"


def _name(p: dict) -> str:
    parts = [f"Block {p['BLOCK']}" if p.get("BLOCK") else None, f"Section {p['SECTION']}" if p.get("SECTION") else None]
    s = ", ".join(x for x in parts if x) or "a section"
    return s + (f", in {p['COUNTY']} County" if p.get("COUNTY") else "")


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / qa.MILE:,.1f} mi"


def _when(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def where_phrase(w: dict, row: str) -> str:
    n = w["within"]
    if w["inside"]:
        s = f"The centroid lies in University Lands' {_name(w['inside'])}"
        if row == "ul_water":
            s += ", land of the Permanent University Fund" + (f", with {n - 1} more of its sections within 25 mi"
                                                             if n > 1 else "")
        return s + ";"
    p = w["nearest"]
    s = f"University Lands' nearest section, {_name(p)}, lies {_dist(p['d'])} from the centroid"
    if row == "ul_water":
        s += f", one of {n} within 25 mi" if n > 1 else ", the only one within 25 mi"
    return s + ";"


def surface_phrases(sch: dict) -> list[str]:
    u = _usd_s
    t1, t2, t3, t4 = sch["tiers"]
    ul, other = sch["pipes"]["VI"], sch["pipes"]["VII"]
    a, b, c, d = ul["sizes"]
    oth = [s[-1] for s in other["sizes"]]
    term = (f"on a term of {ul['term']:.0f} years at most" if ul["term"] == other["term"]
            else f"on terms of {ul['term']:.0f} and {other['term']:.0f} years at most")
    on, off = sch["caliche"]
    width, rod = sch["road"]
    head = f"effective {_when(sch['effective'])}, charges"
    part = [f"{u(t1[1])} for a new well location below {t1[0]:,.0f} ft of measured depth, "
            f"{u(t2[2])} to {t2[1]:,.0f} ft, "
            f"{u(t3[2])} to {t3[1]:,.0f} ft and {u(t4[1])} deeper, the horizontal section counted in the depth, and "
            f"{u(sch['added'])} for each more wellbore on the pad",
            f"for a new pipeline easement, at least {u(a[1])} a rod (16.5 ft) below {a[0]:.0f} inches, {u(b[2])} below "
            f"{b[1]:.0f}, {u(c[2])} below {c[1]:.0f} and {u(d[1])} at {d[0]:.0f} or more for its own oil and gas "
            f"lessees, and {', '.join(u(x) for x in oth[:-1])} and {u(oth[-1])} for others, {term}",
            f"at least {u(rod)} a rod for a road easement {width:.0f} ft wide at most",
            f"at least {u(on)} a cubic yard for caliche used on its land and {u(off)} off it",
            f"on a {sch['pit_years']}-year contract, a negotiated {u(sch['fresh_pit'][0])} a square foot for a "
            f"fresh-water frac pit, at least {u(sch['fresh_pit'][1])}, and {u(sch['produced_pit'][0])} for a "
            f"produced-water one, at least {u(sch['produced_pit'][1])}"]
    # The charges whole, as the row joins them (2026-12-13): the last phrase, which `phrases` joins to the place.
    return [head] + part + [f"{HEAD}{head} " + "; ".join(part[:-1]) + f"; and, {part[-1]}"]


def water_phrases(sch: dict) -> list[str]:
    u = _usd_w
    s = sch["sale"]
    pi = sch["pipeline"]
    prepaid, years, ulw, other, month = sch["swd"]
    injected = (f"{u(ulw)} a barrel injected" if ulw == other
                else f"{u(ulw)} a barrel of water from University leases and {u(other)} of other water injected")
    head = f"effective {_when(sch['effective'])}, charges"
    part = [f"{u(s)} a barrel for water produced from its land for oil or gas well development",
            f"about {u(round(s * GAL_PER_ACRE_FOOT / GAL_PER_BBL))} an acre-foot, or {u(s * 1000 / GAL_PER_BBL)} per "
            "1,000 gallons",
            "for water from an aquifer piped onto or off its land, a negotiated fee of at least "
            f"{u(pi['fresh'])}, and for produced, blended or recycled water piped off it, at least "
            f"{u(pi['produced'])} a barrel, on a pipeline term of {pi['term']:.0f} years at most",
            "and for a disposal well on a University lease, a negotiated charge of at least "
            f"{u(prepaid)} prepaid for a {years:.0f}-year term plus {injected}, or {u(month)} a month if that is more"]
    # The charges whole, as the row joins them (2026-12-13): the uses are XII.B's own, which `schedule` read.
    return [head] + part + [f"{HEAD}{head} {part[0]}{USES}{part[1]}; {part[2]}; {part[3]}"]


def phrases(row: str, w: dict | None, sch: dict) -> list[str]:
    """The row's phrases, the last of them its statement whole: the place, then the charges, as the row joins them."""
    if w is None:
        return []
    where = where_phrase(w, row)
    said = surface_phrases(sch) if row == "ul_surface" else water_phrases(sch)
    return [where] + said[:-1] + [f"{where} {said[-1]}"]


def stores_read(paths: tuple = STORES) -> tuple[list[dict], str | None]:
    """The schedule each store says it read, by its sha256 and size, and the day: of a store, its meta alone."""
    docs, days = [], set()
    for path in paths:
        meta = qa.store_meta(path)
        if meta and meta.get("sha256"):
            docs.append({"name": FILE, "sha256": meta["sha256"], "bytes": meta["bytes"]})
            days.add(str(meta.get("retrieved")))
    return docs, (" and ".join(sorted(days)) if days else None)


def held(raw: str) -> tuple[str, dict]:
    with open(os.path.join(raw, FILE + ".json"), encoding="utf-8") as fh:
        note = json.load(fh)
    path = os.path.join(raw, FILE)
    with open(path, "rb") as fh:
        body = fh.read()
    if hashlib.sha256(body).hexdigest() != note["sha256"] or len(body) != int(note["bytes"]):
        raise SystemExit("the schedule is not the one its download note records")
    return path, note


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    raw = argv[3] if len(argv) > 3 else RAW
    pdf, note = held(raw)
    sch = schedule(read_pdf(pdf))
    with open(OVERLAY, encoding="utf-8") as fh:
        secs = Sections(json.load(fh)["features"])
    print(f"the schedule of {note['last_modified']} as held ({note['bytes']} bytes, sha256 {note['sha256'][:16]}…), "
          f"read {note['retrieved']}: effective {sch['effective']}, its pages 1 to 13 read; {len(secs.props):,} "
          "sections in the overlay")
    print("it is " + qa.same_documents([dict(note, name=FILE)], *stores_read())[1])
    results = []
    for name, p in qa.parcels(golden).items():
        r = p["record"]
        w = secs.near(float(r["location.lat"]), float(r["location.lon"]))
        for row in ("ul_surface", "ul_water"):
            got = phrases(row, w, sch)
            results.append(qa.compare(name, row, p["lines"].get(row), got, silent=not got))
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on pages written here

def _page(n: int, body: str, first: bool = False) -> tuple[int, str]:
    head = ("                    UNIVERSITY LANDS\n               RATE AND DAMAGE SCHEDULE\n"
            + ("              EFFECTIVE January 1, 2026\n" if first else ""))
    return n + 1, head + body + f"\nRate & Damage Schedule              {n}              Effective: January 1, 2026\n"


_P1 = '''I.      WELL LOCATIONS AND OIL & GAS LEASE APPURTENANCES
        •   LOCATION FEES ARE BASED ON TOTAL MEASURED DEPTH INCLUDING
            HORIZONTAL SECTION OF THE WELLBORE.
        A. New Location - Including Multiple Wellbores on Same Pad
     1. Less than 4,000 feet measured depth (up to 90,000 sq. ft.
                                                                                   $16,000.00
        damaged area)
     2. 4,000 feet to 7,999 feet measured depth (up to 140,000 sq. ft.
                                                                                   $24,000.00
     3. 8,000 feet to 13,000 feet measured depth (up to 200,000 sq. ft.
                                                                                   $32,000.00
     4. Greater than 13,000 feet measured depth (up to 250,000 sq. ft.
                                                                                   $40,000.00
     5. Each additional wellbore located on the same well pad                      $10,000.00
       B. Frac Pit Sites
           •    Requires a five (5) year contract prior to construction.
   1. Fresh water frac pit                                                            NEGOTIABLE
                                                                                        $0.50/sq. ft.
                                                                                      Min. $25,000.00
   2. Produced water frac pit                                                         NEGOTIABLE
                                                                                        $0.60/sq. ft.
                                                                                      Min. $50,000.00
       C. Renewal of Frac Pit Site
   1. Fresh water frac pit site                                                       NEGOTIABLE
   II.      MATERIAL SALES
   1. Caliche or Limestone                                                             NEGOTIABLE
      (for use on University Lands)                                                    Min. $6.00/yd3
   2. Caliche or Limestone                                                             NEGOTIABLE
      (for use off University Lands)                                                   Min. $8.00/yd3
   III.     GEOPHYSICAL PERMITS
   IV.     COMMERCIAL SURFACE CONTRACTS (NON-GRAZING)
   V.     ROADS
    A. Roads (Maximum 10-year term for roads requiring easements)
   1. Road requiring an easement (Not to exceed 40 ft. width)   NEGOTIABLE
                                                                Min. $80.00/rod
   2. Renewal of a road easement (Not to exceed 40 ft. width)   NEGOTIABLE
                                                                Min. $52.00/rod'''
_PIPE = '''         A. New Pipeline Easement (Maximum 10-year term)
   1. Less than 6 inches                                                   NEGOTIABLE
                                                                          Min. ${0}/rod
   2. 6 inches to Less than 12 inches                                      NEGOTIABLE
                                                                          Min. ${1}/rod
   3. 12 inches to Less than 24 inches                                     NEGOTIABLE
                                                                          Min. ${2}/rod
   4. 24 inches or Greater                                                          NEGOTIABLE
                                                                                   Min. ${3}/rod
         B. Renewal of Pipeline Easement (Maximum 10-year term)
   1. Less than 6 inches                                                             NEGOTIABLE
                                                                                    Min. $40.00/rod'''
_P2 = ('   VI.     PIPELINE EASEMENT – UNIVERSITY LANDS MINERAL LESSEE\n'
       + _PIPE.format("68.00", "100.00", "160.00", "275.00")
       + '\n   VII.    PIPELINE EASEMENTS - NON-UNIVERSITY LANDS MINERAL LESSEE\n'
       + _PIPE.format("90.00", "140.00", "235.00", "415.00")
       + '''
   VIII. MAINTENANCE OF ALL PIPELINE EASEMENTS
   IX.    Water Pipeline Import / Export Fee
   1. Water sourced from an aquifer which is Imported onto
                                                                  NEGOTIABLE
   permanent pipeline or produced/blended/recycled water
                                                                 FW – Min. $0.10
   Exported from University Lands by temporary or term
                                                                PW - Min. $0.15/bbl
   Easement pipeline (term will be limited to a maximum of 5-
   years).
   X.       UTILITY LINE EASEMENTS
   XI.     MAINTENANCE OF ALL UTILITY EASEMENTS
   XII.    FRESH WATER AND SALES
       A. Water Sales Contracts (Maximum 5-year term)
   1. Water for municipal use                                                      NEGOTIABLE
       B. Water Sales for Oil & Gas Development on University Leases
  1. Water produced from University Lands for oil or gas well
     development including drilling & completions, construction,                     $0.55/bbl.
     road maintenance, etc.
   XIII. SALT WATER DISPOSAL CONTRACTS (SWD)
        A. Operator of University Oil and Gas Lease - Operates Water Disposal Well
   1. University leases and non-University leases    NEGOTIABLE
   (disposal of produced water from both             Min. Prepaid $10,000 for 5-year term plus $0.10/bbl. for
   University leases and non-University leases by    UL water and $0.10/bbl. for non UL water injected into the
       single or multiple operators)                 disposal well, or $1,000 a month (the greater of the two)''')


def _raises(f: Callable[[], object]) -> bool:
    try:
        f()
    except (ValueError, KeyError):
        return True
    return False


def self_test(quiet: bool = False) -> int:
    """The pages, the sections, every figure's item and words, the rows' money and the phrases on pages written here;
    0 where all hold, a check that raises counting as one that fails."""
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
    pg = [_page(1, _P1, first=True), _page(2, _P2)]
    sch = schedule(pg)
    ok(sch["effective"] == "2026-01-01" and sch["added"] == 10000 and [t[-1] for t in sch["tiers"]]
       == [16000, 24000, 32000, 40000], "the effective date, the four depths' fees and the wellbore added",
       sch["tiers"])
    ok(sch["pit_years"] == 5 and sch["fresh_pit"] == (0.5, 25000) and sch["produced_pit"] == (0.6, 50000)
       and sch["caliche"] == (6, 8) and sch["road"] == (40, 80), "the frac pits, caliche and the road easement")
    ok([s[-1] for s in sch["pipes"]["VI"]["sizes"]] == [68, 100, 160, 275] and [s[-1] for s in
       sch["pipes"]["VII"]["sizes"]] == [90, 140, 235, 415] and sch["pipes"]["VI"]["term"] == 10,
       "the new pipeline easements, each section's own (VI.A and VII.A, not their renewals)")
    ok(sch["pipeline"] == {"fresh": 0.1, "produced": 0.15, "term": 5} and sch["sale"] == 0.55
       and sch["swd"] == (10000, 5, 0.1, 0.1, 1000), "the water piped, the water sold and the disposal well",
       sch["swd"])
    ok(_raises(lambda: schedule([pg[0], (pg[1][0], pg[1][1].replace("Effective: January 1, 2026",
                                                                    "Effective: January 1, 2025"))])),
       "a page whose foot gives another effective date fails")
    ok(_raises(lambda: schedule([pg[0], (pg[1][0] + 1, pg[1][1])])), "a page whose foot is not its own number fails")
    ok(_raises(lambda: schedule([(pg[0][0], pg[0][1].replace("$16,000.00", "")), pg[1]])),
       "a depth with no fee fails")
    ok(_raises(lambda: schedule([pg[0], (pg[1][0], pg[1][1].replace("   X.       UTILITY", "   Y.       UTILITY"))])),
       "a section missing fails")
    ok(_raises(lambda: schedule([pg[0], (pg[1][0], pg[1][1].replace("PW - Min. $0.15/bbl", "PW - Min. $0.15"))])),
       "the produced water's figure not a barrel's fails")
    surf = surface_phrases(sch)
    ok(surf[1].startswith("$16,000 for a new well location below 4,000 ft of measured depth, $24,000 to 7,999 ft, "
                          "$32,000 to 13,000 ft and $40,000 deeper")
       and "at least $6 a cubic yard for caliche used on its land and $8 off it" in surf
       and surf[-2] == ("on a 5-year contract, a negotiated $0.50 a square foot for a fresh-water frac pit, at least "
                        "$25,000, and $0.60 for a produced-water one, at least $50,000")
       and "and $90, $140, $235 and $415 for others, on a term of 10 years at most" in surf[2],
       "the surface row's phrases, its dollars bare where whole", surf)
    wat = water_phrases(sch)
    ok(wat[2] == "about $4,267 an acre-foot, or $13.10 per 1,000 gallons"
       and wat[4].endswith("at least $10,000 prepaid for a 5-year term plus $0.10 a barrel injected, or $1,000 a month "
                           "if that is more"), "the water row's phrases, its dollars to the cent under $100", wat)
    ok(len(surf) == 7 and surf[-1].startswith("University Lands' Rate and Damage Schedule, effective January 1, 2026, "
                                              "charges $16,000 for a new well location below 4,000 ft of measured ")
       and "on the pad; for a new pipeline easement, at least $68 a rod (16.5 ft) below 6 inches" in surf[-1]
       and "at most; at least $80 a rod for a road easement 40 ft wide at most; at least $6 a cubic yard" in surf[-1]
       and surf[-1].endswith("$8 off it; and, on a 5-year contract, a negotiated $0.50 a square foot for a "
                             "fresh-water frac pit, at least $25,000, and $0.60 for a produced-water one, at least "
                             "$50,000")
       and all(x in surf[-1] for x in surf[:-1]),
       "the surface row's charges whole, each clause joined as the row joins them", surf[-1])
    ok(len(wat) == 6 and wat[-1].startswith("University Lands' Rate and Damage Schedule, effective January 1, 2026, "
                                            "charges $0.55 a barrel for water produced from its land for oil or gas "
                                            "well development — drilling and completions, construction and road "
                                            "maintenance — about $4,267 an acre-foot, or $13.10 per 1,000 gallons; "
                                            "for water from an aquifer piped onto or off its land, ")
       and wat[-1].endswith("on a pipeline term of 5 years at most; and for a disposal well on a University lease, a "
                            "negotiated charge of at least $10,000 prepaid for a 5-year term plus $0.10 a barrel "
                            "injected, or $1,000 a month if that is more")
       and all(x in wat[-1] for x in wat[:-1]),
       "the water row's charges whole, the water's uses as XII.B names them", wat[-1])
    ok(_raises(lambda: schedule([pg[0], (pg[1][0], pg[1][1].replace("road maintenance, etc.", "and the like."))])),
       "a schedule whose XII.B does not name road maintenance fails: the row's words on the uses are held to it")
    near = {"inside": None, "nearest": {"BLOCK": "1", "SECTION": "38", "COUNTY": "Andrews", "d": 15288.0},
            "within": 188}
    ok(where_phrase(near, "ul_water") == ("University Lands' nearest section, Block 1, Section 38, in Andrews County, "
                                          "lies 9.5 mi from the centroid, one of 188 within 25 mi;")
       and where_phrase(near, "ul_surface") == ("University Lands' nearest section, Block 1, Section 38, in Andrews "
                                                "County, lies 9.5 mi from the centroid;"),
       "the nearest section on each row")
    ins = {"inside": {"BLOCK": "10", "SECTION": "2", "COUNTY": "Reagan"}, "nearest": {}, "within": 606}
    ok(where_phrase(ins, "ul_water") == ("The centroid lies in University Lands' Block 10, Section 2, in Reagan "
                                         "County, land of the Permanent University Fund, with 605 more of its "
                                         "sections within 25 mi;")
       and where_phrase(ins, "ul_surface") == "The centroid lies in University Lands' Block 10, Section 2, in Reagan "
                                              "County;", "the section holding the centroid on each row")
    ok(phrases("ul_water", None, sch) == [], "beyond 25 mi of every section, no phrase")
    for row, said in (("ul_water", wat), ("ul_surface", surf)):
        got = phrases(row, ins, sch)
        ok(len(got) == len(said) + 1 and got[0] == where_phrase(ins, row) and got[1:-1] == said[:-1]
           and got[-1] == f"{where_phrase(ins, row)} {said[-1]}" and "; University Lands' Rate and Damage" in got[-1],
           f"the {row} row's statement whole: the place, a semicolon, then the charges", got[-1])
    feats = [{"type": "Feature", "properties": {"BLOCK": "1", "SECTION": "1", "COUNTY": "Andrews"},
              "geometry": {"type": "Polygon", "coordinates": [[[-102.60, 32.30], [-102.59, 32.30], [-102.59, 32.31],
                                                               [-102.60, 32.31], [-102.60, 32.30]]]}},
             {"type": "Feature", "properties": {"BLOCK": "1", "SECTION": "1", "COUNTY": "Andrews"},
              "geometry": {"type": "Polygon", "coordinates": [[[-102.58, 32.30], [-102.57, 32.30], [-102.57, 32.31],
                                                               [-102.58, 32.31], [-102.58, 32.30]]]}},
             {"type": "Feature", "properties": {"BLOCK": "2", "SECTION": "5", "COUNTY": "Andrews"},
              "geometry": {"type": "Polygon", "coordinates": [[[-102.10, 32.30], [-102.09, 32.30], [-102.09, 32.31],
                                                               [-102.10, 32.31], [-102.10, 32.30]]]}}]
    secs = Sections(feats)
    w = secs.near(32.305, -102.595)
    ok(w is not None and w["inside"] and w["inside"]["SECTION"] == "1" and w["within"] == 1,
       "a centroid inside a section drawn in two parts: that section, counted once, the far one beyond 25 mi", w)
    w2 = secs.near(32.305, -102.50)
    d_exp = qa.hav(32.305, -102.50, 32.305, -102.57)
    ok(w2 is not None and w2["inside"] is None and abs(w2["nearest"]["d"] - d_exp) < 30 and w2["within"] == 2,
       "a centroid between two sections: the nearer one's outline, measured on the ellipsoid", w2)
    ok(secs.near(31.0, -100.0) is None, "a centroid far from every section: none")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
