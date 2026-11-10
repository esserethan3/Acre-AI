#!/usr/bin/env python3
"""The General Land Office's fee schedule for a pipeline or power line right-of-way across state land, by region →
data/market/glo_easement_rates.json.

    python3 platform/bulk/build_glo_easement_rates.py [--no-download]

WHAT. The General Land Office grants easements across land the state owns — the Permanent School Fund's land, the bays,
the Gulf out to the Three Marine League Line and the riverbeds — under Natural Resources Code §51.291. Its Easements and
Permits page says "The current fee schedule for oil / gas pipelines and electric power lines are at the bottom of the
applications". The renewal, amendment and assignment application's second page prints, for a state fiscal year
(September 1 to August 31), what an oil or gas pipeline pays a rod by size, term and region, what a power line pays a
rod by capacity and region, the damages a rod on a new easement, the minimum considerations and the fees, with the notes
under each table and a Miscellaneous Easement Regions Map.

WHICH APPLICATION. Two GLO pages link that form, and on 2026-11-10 they linked different years: the Surface Leasing and
Easements page links it as "2027 Rates", headed FY 2027 (its server dated 2026-09-30), beside the new-right-of-way form
with the same schedule on its fourth page; the Easements and Permits page still links the FY 2026 form (2026-08-12),
which this store held until that day. So both pages are read, every renewal form either links is fetched, and the one
whose schedule is headed with the latest fiscal year is kept; the others are recorded in the store's meta with their
years. Two different forms headed with the same latest year stop the build.

THE REGIONS. The map draws three: Region 1, the Gulf of Mexico (the state's gulf tracts, out to the Three Marine League
Line); Region 2, the bays and nineteen coastal counties; Region 3, the rest of the state. The boundary between Regions 1
and 2 is, in the map's words, "the line separating state bay tracts from state gulf tracts as shown in the GLO Submerged
Land Inventory"; the boundary between Regions 2 and 3 is drawn along county lines. Region 2's counties were read off the
map on 2026-11-10 by fitting the state's county outlines to it (platform/qa/glo_regions_check.py, which reads them again)
and are named below. The map is an image, so it is held to its sha256: a new map stops the build until its regions are
read again.

HOW IT IS READ. Each page is fetched twice and must link the same renewal form both times. pdftotext -bbox gives every word
on the application's second page with its position; the page is cut into the pipeline table (left) and the power line
table (right) between the two tables' titles. A figure belongs to the row whose label shares its line and to the column
whose heading spans it, and every row must have exactly one figure in each column. The fiscal year printed over the
tables must be one year; the minimums, fees and notes are read from each table's own text by its own words, each once;
and both tables must say a rod is 16.5 feet. Anything else stops the build with nothing written. The PDF is kept as
served under data/water/raw/glo_easements/ (git-ignored) beside a note of its URL, sha256 and dates.

KEPT. The fiscal year; for pipelines, by term (10 and 20 years) and size (up to 13 inches, over 13 inches), the rate a rod
in each region, the damages a rod, and the column the table heads "Non-State Oil & Gas" (the form does not say what it
covers, so the line does not use it); for power lines, by capacity (under 69 kV, 69-137 kV, 138 kV, over 138 kV), the
10-year rate a rod in each region and the damages a rod; each table's minimum consideration, minimum damages, fees and
notes as printed; the regions, and each of the 254 counties' region.

WHAT IT IS NOT. What the state charges to cross its own land: not what a private easement fetches, not an appraisal, and
not the charge on land the Permanent School Fund acquired or inside a city or its extraterritorial jurisdiction, where
the form says the rates are negotiated.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import email.utils
import hashlib
import html
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402
from counties import ROSTER                                        # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "glo_easements")
OUT = os.path.join(ROOT, "data", "market", "glo_easement_rates.json")
VERSION = "glo-easement-rates-1"
PAGE = "https://www.glo.texas.gov/energy/easements-and-permits"
# the pages that link the renewal, amendment and assignment form, in the order a tie is read; the first linked FY 2027's
# form on 2026-11-10 while PAGE still linked FY 2026's
SURFACE_PAGE = "https://www.glo.texas.gov/land/surface-leasing-and-easements"
PAGES = (SURFACE_PAGE, PAGE)
UA = "Mozilla/5.0 (ACRE AI; easement rates)"
_CA = "/root/.ccr/ca-bundle.crt"
# The regions map on the application's second page, read on 2026-11-10 (the FY 2026 schedule): the sha256 of its image as
# the PDF embeds it (pdfimages -j), and Region 2's counties as read off it by platform/qa/glo_regions_check.py — every
# county lies wholly in one region, and Region 2 is these nineteen.
MAP_SHA256 = "9bd64d049bc84dc3429d6a9683d8bcf121959fc704871a28b31af22952d4fd24"
MAP_READ_ON = "2026-11-10"
REGION_2 = ("Aransas", "Brazoria", "Calhoun", "Cameron", "Chambers", "Galveston", "Harris", "Jackson", "Jefferson",
            "Kenedy", "Kleberg", "Liberty", "Matagorda", "Nueces", "Orange", "Refugio", "San Patricio", "Victoria",
            "Willacy")
REGIONS = {
    "1": "the Gulf of Mexico: the state's gulf tracts, out to the Three Marine League Line",
    "2": "the bays and nineteen coastal counties",
    "3": "the rest of the state",
}
SIZES = (("up_to_13", 'Up to 13"'), ("over_13", '>13"'))
CAPACITIES = (("under_69kv", "<69 KV"), ("69_137kv", "69-137 KV"), ("138kv", "138 KV"), ("over_138kv", ">138 KV"))
PIPE_COLS = ("1", "2", "3", "damages", "non_state_oil_gas")
POWER_COLS = ("1", "2", "3", "damages")
FIG = re.compile(r"^\$(\d{1,3}(?:,\d{3})*|\d+)$")
LINK = re.compile(r'<a [^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', re.I | re.S)


class Word(NamedTuple):
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def xc(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2


def _ctx() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str) -> tuple[bytes, str | None]:
    """(body, the server's Last-Modified as an ISO date) under the network rule: a 403 or 407 is refused at once."""
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120, context=_ctx()) as r:
                body = r.read()
                n = r.headers.get("Content-Length")
                lm = r.headers.get("Last-Modified")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise netrule.Refused(f"{url}: refused ({e.code}), not retried") from e
            raise
        if n is not None and len(body) != int(n):
            raise ValueError(f"{len(body):,} bytes of the {int(n):,} stated")
        day = email.utils.parsedate_to_datetime(lm).date().isoformat() if lm else None
        return body, day
    return netrule.retry(once, url)


def applications(page_html: str, base: str = PAGE) -> list[str]:
    """The right-of-way renewal forms a page links (a link whose words say Application, Right-of-Way and Renewal: the
    form whose second page prints the schedule), absolute, each once. The new-right-of-way form and the surface lease
    application are other forms."""
    out = []
    for href, words in LINK.findall(page_html):
        text = re.sub(r"<[^>]+>|\s+", " ", html.unescape(words)).strip()
        if (re.search(r"\bapplication\b", text, re.I) and re.search(r"right-of-way", text, re.I)
                and re.search(r"\brenew", text, re.I)):
            u = urllib.parse.urljoin(base, html.unescape(href))
            if u not in out:
                out.append(u)
    return out


def fiscal_year_of(pdf: str) -> int:
    """The fiscal year printed once over the tables on a form's second page."""
    ws = words(pdf)
    fy = [b.text for a, b in zip(ws, ws[1:]) if a.text == "FY" and re.fullmatch(r"20\d\d", b.text) and abs(a.yc - b.yc) < 3]
    if len(fy) != 1:
        raise ValueError(f"the fiscal year is printed {len(fy)} times over the tables, not once")
    return int(fy[0])


def latest(forms: list[dict]) -> tuple[dict, list[dict]]:
    """(the form headed with the latest fiscal year, the other forms). Two different forms with that year stop the build;
    the same form linked from both pages is one."""
    top = max(f["fiscal_year"] for f in forms)
    best = [f for f in forms if f["fiscal_year"] == top]
    if len({f["sha256"] for f in best}) > 1:
        raise SystemExit(f"two different renewal forms are headed FY {top}: {[f['url'] for f in best]}; nothing is written")
    keep = best[0]
    return keep, [f for f in forms if f["sha256"] != keep["sha256"]]


def fetch(raw: str = RAW) -> tuple[str, dict]:
    """The renewal form with the latest fiscal year either page links, written as served beside a note of its URL, the
    page that links it, sha256, server date and read date, and the other forms linked with their years."""
    os.makedirs(raw, exist_ok=True)
    linked: dict[str, str] = {}
    for page in PAGES:
        urls = netrule.agree(lambda p=page: applications(_get(p)[0].decode("utf-8", "replace"), p), lambda x: x, page)
        if len(urls) > 1:
            raise SystemExit(f"{page} links {len(urls)} renewal forms, not one; nothing is written")
        for u in urls:
            linked.setdefault(u, page)
    if not linked:
        raise SystemExit("neither GLO page links the right-of-way renewal form; nothing is written")
    forms = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, (u, page) in enumerate(linked.items()):
            body, day = _get(u)
            if not body.startswith(b"%PDF"):
                raise SystemExit(f"{u} did not answer a PDF; nothing is written")
            part = os.path.join(tmp, f"{i}.pdf")
            with open(part, "wb") as fh:
                fh.write(body)
            forms.append({"url": u, "page": page, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                          "last_modified": day, "fiscal_year": fiscal_year_of(part), "body": body})
        keep, others = latest(forms)
    path = os.path.join(raw, "application.pdf")
    with open(path + ".part", "wb") as fh:
        fh.write(keep["body"])
    os.replace(path + ".part", path)
    note = {"url": keep["url"], "page": keep["page"], "sha256": keep["sha256"], "bytes": keep["bytes"],
            "last_modified": keep["last_modified"], "retrieved": _dt.date.today().isoformat(),
            "also_linked": [{k: f[k] for k in ("page", "url", "fiscal_year", "last_modified")} for f in others]}
    with open(os.path.join(raw, "application.json"), "w", encoding="utf-8") as fh:
        json.dump(note, fh, indent=1)
    return path, note


def held(raw: str = RAW) -> tuple[str, dict]:
    """The application on disk and its note, after checking the file is the one the note describes."""
    path = os.path.join(raw, "application.pdf")
    with open(os.path.join(raw, "application.json"), encoding="utf-8") as fh:
        note = json.load(fh)
    with open(path, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != note["sha256"]:
            raise SystemExit("the application on disk is not the one its note describes; nothing is written")
    return path, note


def words(pdf: str, page: int = 2) -> list[Word]:
    """Every word on the page with its box, from pdftotext -bbox."""
    out = subprocess.run(["pdftotext", "-f", str(page), "-l", str(page), "-bbox", pdf, "-"], capture_output=True,
                         text=True, check=True).stdout
    return [Word(float(a), float(b), float(c), float(d), html.unescape(t)) for a, b, c, d, t in
            re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', out)]


def map_sha256(pdf: str, page: int = 2) -> str:
    """The sha256 of the page's largest image (by its pixels, as pdfimages -list gives them) as the PDF embeds it: the
    regions map."""
    listing = subprocess.run(["pdfimages", "-f", str(page), "-l", str(page), "-list", pdf], capture_output=True, text=True,
                             check=True).stdout
    images = []
    for line in listing.splitlines()[2:]:
        f = line.split()
        if len(f) > 4 and f[2] == "image" and f[1].isdigit():
            images.append((int(f[3]) * int(f[4]), int(f[1])))
    if not images:
        raise SystemExit("the application's second page holds no image, so no regions map; nothing is written")
    num = max(images)[1]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdfimages", "-f", str(page), "-l", str(page), "-j", pdf, os.path.join(tmp, "i")], check=True,
                       capture_output=True)
        hit = [f for f in os.listdir(tmp) if f.startswith(f"i-{num:03d}.")]
        if len(hit) != 1:
            raise SystemExit(f"image {num} of the second page was not written once; nothing is written")
        with open(os.path.join(tmp, hit[0]), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()


def _phrase(ws: list[Word], phrase: str) -> list[list[Word]]:
    """Every run of words on one line that spells the phrase, in order."""
    want = phrase.split()
    hits = []
    for i in range(len(ws) - len(want) + 1):
        run = ws[i:i + len(want)]
        if [w.text for w in run] == want and max(w.yc for w in run) - min(w.yc for w in run) < 3:
            hits.append(run)
    return hits


def _one(ws: list[Word], phrase: str) -> list[Word]:
    hits = _phrase(ws, phrase)
    if len(hits) != 1:
        raise ValueError(f"{phrase!r} is printed {len(hits)} times on the page, not once")
    return hits[0]


def _lines(ws: list[Word]) -> str:
    """The words in reading order, a line at a time, as one string."""
    rows: list[list[Word]] = []
    for w in sorted(ws, key=lambda w: (w.y0, w.x0)):
        if rows and abs(rows[-1][0].y0 - w.y0) < 3:
            rows[-1].append(w)
        else:
            rows.append([w])
    return " ".join(" ".join(x.text for x in sorted(r, key=lambda x: x.x0)) for r in rows)


def _columns(ws: list[Word], headings: dict[str, list[Word]]) -> dict[str, tuple[float, float]]:
    return {k: (min(w.x0 for w in run), max(w.x1 for w in run)) for k, run in headings.items()}


def _table(ws: list[Word], rows: dict[str, list[Word]], cols: dict[str, tuple[float, float]], top: float,
           bottom: float) -> dict[str, dict[str, int]]:
    """{row: {column: dollars}}: each figure between top and bottom to the row whose label shares its line and the column
    whose heading spans its centre; every row must have exactly one figure in each column."""
    figs = [(w, m) for w in ws if (m := FIG.match(w.text)) and top < w.yc < bottom]
    out: dict[str, dict[str, int]] = {r: {} for r in rows}
    for f, m in figs:
        row = [r for r, lab in rows.items() if abs(lab[0].yc - f.yc) < 5]
        col = [c for c, (a, b) in cols.items() if a - 1 <= f.xc <= b + 1]
        if len(row) != 1 or len(col) != 1:
            raise ValueError(f"{f.text} at ({f.x0:.0f}, {f.y0:.0f}) falls in {len(row)} rows and {len(col)} columns")
        if col[0] in out[row[0]]:
            raise ValueError(f"two figures in row {row[0]!r}, column {col[0]!r}")
        out[row[0]][col[0]] = int(m.group(1).replace(",", ""))
    for r, got in out.items():
        if set(got) != set(cols):
            raise ValueError(f"row {r!r} has figures in {sorted(got)}, not in every column {sorted(cols)}")
    return out


def _money(text: str, pattern: str, what: str) -> list[int]:
    hits = re.findall(pattern, text)
    if len(hits) != 1:
        raise ValueError(f"{what}: {len(hits)} matches, not one")
    got = hits[0] if isinstance(hits[0], tuple) else (hits[0],)
    return [int(g.replace(",", "")) for g in got]


def _notes(text: str) -> list[str]:
    tail = text.split("PLEASE NOTE:", 1)
    if len(tail) != 2:
        raise ValueError("a table's notes are missing")
    items = [re.sub(r"/ (?=\w)", "/", re.sub(r"^\d\.\s*", "", s).strip())          # "drilled/ bored": a slash at a line end
             for s in re.split(r"\s(?=\d\.\s)", " " + tail[1].strip()) if s.strip()]
    if not items or any(not i for i in items):
        raise ValueError("a table's notes did not read as numbered items")
    return items


def parse_words(ws: list[Word]) -> dict:
    """The schedule, from the second page's words. Raises ValueError on anything not where the schedule puts it."""
    fy = [(a, b) for a, b in zip(ws, ws[1:]) if a.text == "FY" and re.fullmatch(r"20\d\d", b.text) and abs(a.yc - b.yc) < 3]
    if len(fy) != 1:
        raise ValueError(f"the fiscal year is printed {len(fy)} times over the tables, not once")
    year = int(fy[0][1].text)
    _one(ws, "Miscellaneous Easement Regions Map")
    left_title = _one(ws, "General Land Office Rates for Oil & Gas Related Pipelines")
    right_title = _one(ws, "General Land Office Rates for Electric Power Lines")
    mid = (max(w.x1 for w in left_title) + min(w.x0 for w in right_title)) / 2
    title_y = left_title[0].y1
    left = [w for w in ws if w.xc < mid and w.y0 >= title_y - 20]
    right = [w for w in ws if w.xc >= mid and w.y0 >= title_y - 20]

    # the pipeline table: a 10-year and a 20-year block, two sizes each, five columns headed between the 10-year title
    # and the first row
    t10, t20 = _one(left, "10-Year Term"), _one(left, "20-Year Term")
    end = _one(left, "Minimum consideration for a 10-year pipeline contract")[0].y0
    sizes = {}
    for key, label in SIZES:
        runs = sorted(_phrase(left, label), key=lambda r: r[0].y0)
        if len(runs) != 2 or not (t10[0].y1 < runs[0][0].yc < t20[0].y0 < runs[1][0].yc < end):
            raise ValueError(f"{label!r} is not one row under each term")
        sizes[key] = runs
    first = min(r[0][0].y0 for r in sizes.values())
    band = [w for w in left if t10[0].yc <= w.y0 < first]
    heads = {"1": _one(band, "Region 1"), "2": _one(band, "Region 2"), "3": _one(band, "Region 3"),
             "damages": _one(band, "Damages"), "non_state_oil_gas": _one(band, "Non-State")}
    if not _phrase(band, "Oil & Gas"):
        raise ValueError("the pipeline table's last column is not headed Non-State Oil & Gas")
    cols = _columns(left, heads)
    pipes = {}
    for i, (term, top, bottom) in enumerate((("10", t10[0].y1, t20[0].y0), ("20", t20[0].y1, end))):
        rows = {k: v[i] for k, v in sizes.items()}
        got = _table(left, rows, cols, top, bottom)
        pipes[term] = {k: {"region": {r: got[k][r] for r in ("1", "2", "3")}, "damages": got[k]["damages"],
                           "non_state_oil_gas": got[k]["non_state_oil_gas"]} for k in rows}

    # the power line table: one 10-year block, four capacities, four columns
    p10 = _one(right, "10-Year Term")
    pend = _one(right, "Minimum consideration for a 10-year electric easement")[0].y0
    prows = {k: _one(right, label) for k, label in CAPACITIES}
    pband = [w for w in right if p10[0].yc <= w.y0 < min(r[0].y0 for r in prows.values())]
    pheads = {"1": _one(pband, "Region 1"), "2": _one(pband, "Region 2"), "3": _one(pband, "Region 3"),
              "damages": _one(pband, "Damages")}
    pgot = _table(right, prows, _columns(right, pheads), p10[0].y1, pend)
    power = {k: {"region": {r: pgot[k][r] for r in ("1", "2", "3")}, "damages": pgot[k]["damages"]} for k in prows}

    lt, rt = _lines(left), _lines(right)
    for t, side in ((lt, "pipeline"), (rt, "power line")):
        if "All rates based on price per rod (1 rod = 16.5 feet)" not in t:
            raise ValueError(f"the {side} table does not say a rod is 16.5 feet")
    m10, m20 = _money(lt, r"Minimum consideration for a 10-year pipeline contract is \$([\d,]+) and \$([\d,]+) for a "
                          r"20-year pipeline contract\.", "the pipeline minimums")
    pipe_terms = {
        "minimum_consideration": {"10": m10, "20": m20},
        "minimum_damages": _money(lt, r"Minimum fee for damages on new easements is \$([\d,]+)\.", "pipeline damages")[0],
        "fee_per_event": _money(lt, r"Fees are \$([\d,]+) per event of application, renewal, or amendment\.",
                                "pipeline fees")[0],
        "assignment_fee": _money(lt, r"Assignment fees are \$([\d,]+) per assignment\.", "pipeline assignment")[0],
        "notes": _notes(lt),
    }
    power_terms = {
        "minimum_consideration": {"10": _money(rt, r"Minimum consideration for a 10-year electric easement is "
                                                   r"\$([\d,]+)\.", "the power line minimum")[0]},
        "minimum_damages": _money(rt, r"Minimum fee for damages on new easements is \$([\d,]+)\.", "power damages")[0],
        "fee_per_event": _money(rt, r"Fees are \$([\d,]+) per event of application, renewal, or amendment\.",
                                "power line fees")[0],
        "assignment_fee": _money(rt, r"Assignment fees are \$([\d,]+) per easement\.", "power line assignment")[0],
        "notes": _notes(rt),
    }
    if not any("increase annually" in n for n in pipe_terms["notes"]):
        raise ValueError("the pipeline notes no longer say how the base rates change")
    return {"fiscal_year": year, "pipelines": {"terms": pipes, **pipe_terms},
            "power_lines": {"term_years": 10, "capacities": power, **power_terms}}


def fiscal_year_span(year: int) -> list[str]:
    """The state fiscal year runs September 1 to August 31: FY 2026 is 2025-09-01 to 2026-08-31."""
    return [f"{year - 1}-09-01", f"{year}-08-31"]


def build(pdf: str, note: dict) -> dict:
    if map_sha256(pdf) != MAP_SHA256:
        raise SystemExit("the application's regions map is not the one read on " + MAP_READ_ON + ": read its regions "
                         "again (python3 platform/qa/glo_regions_check.py) and update REGION_2 and MAP_SHA256; nothing "
                         "is written")
    bad = [c for c in REGION_2 if c not in ROSTER]
    if bad:
        raise SystemExit(f"Region 2 names counties the roster does not know: {bad}; nothing is written")
    sched = parse_words(words(pdf))
    meta = {
        "version": VERSION,
        "source": ("Texas General Land Office, Application for State Land Use Lease, Miscellaneous Easement/Right-of-Way: "
                   "the fee schedule and the Miscellaneous Easement Regions Map on its second page"),
        "page": note.get("page", PAGE), "url": note["url"], "sha256": note["sha256"], "bytes": note["bytes"],
        "last_modified": note["last_modified"], "retrieved": note["retrieved"],
        "fiscal_year": sched["fiscal_year"], "fiscal_year_runs": fiscal_year_span(sched["fiscal_year"]),
        "rod_ft": 16.5,
        "regions_map": {"sha256": MAP_SHA256, "read_on": MAP_READ_ON,
                        "how": ("the state's county outlines fitted to the map (Texas Centric Albers, the outline on the "
                                "map's drawn line) and Region 2 taken as the area the region line and the bay-gulf line "
                                "enclose: every county lies wholly in one region (platform/qa/glo_regions_check.py)")},
        "non_state_oil_gas": ("the pipeline table's last column, so headed; the form does not say what it covers, so it is "
                              "kept and not said"),
        "also_linked": note.get("also_linked", []),
        "is_not": ("what the state charges to cross its own land: not what a private easement fetches, not an appraisal, "
                   "and not the charge on land the Permanent School Fund acquired or inside a city or its "
                   "extraterritorial jurisdiction, where the rates are negotiated"),
    }
    return {"meta": meta, "regions": REGIONS,
            "county_region": {c: ("2" if c in REGION_2 else "3") for c in sorted(ROSTER)},
            "pipelines": sched["pipelines"], "power_lines": sched["power_lines"]}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the application already under data/water/raw")
    a = ap.parse_args()
    try:
        pdf, note = held() if a.no_download else fetch()
        store = build(pdf, note)
    except (ValueError, netrule.Refused) as e:
        raise SystemExit(f"FAILED: {e}; nothing is written")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + ".part", "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(OUT + ".part", OUT)
    m, p, w = store["meta"], store["pipelines"]["terms"], store["power_lines"]["capacities"]
    print(f"{os.path.relpath(OUT, ROOT)}: FY {m['fiscal_year']} ({m['fiscal_year_runs'][0]} to {m['fiscal_year_runs'][1]}); "
          f"a pipeline up to 13 in, 10 years: ${p['10']['up_to_13']['region']['1']}/${p['10']['up_to_13']['region']['2']}"
          f"/${p['10']['up_to_13']['region']['3']} a rod in Regions 1/2/3; a power line under 69 kV: "
          f"${w['under_69kv']['region']['1']}/${w['under_69kv']['region']['2']}/${w['under_69kv']['region']['3']}; "
          f"Region 2: {sum(1 for r in store['county_region'].values() if r == '2')} counties, Region 3: "
          f"{sum(1 for r in store['county_region'].values() if r == '3')}")


if __name__ == "__main__":
    main()
