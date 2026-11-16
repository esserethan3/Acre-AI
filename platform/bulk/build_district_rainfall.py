"""Rainfall tables the groundwater districts publish themselves.

Five county tables from four districts, each read from the document the
District's own website links:

* Cow Creek GCD (Kendall): 'Rainfall Data' CSV, 1893 on — the District's own
  notes name a National Weather Service station at Boerne to May 2011 and the
  average of the county's CoCoRaHS gauges from June 2011.
* Hickory UWCD No. 1 (McCulloch, 1888 on; San Saba, 1917 on): two PDF tables
  on its Rainfall page; the documents name no station.
* South Plains UWCD (Terry): 'Historic Rainfall Data' PDF, 'Rainfall
  Record--Brownfield, TX', 'Source: National Weather Service', 1916 on, with
  'T' for a trace and one year printed 'NO RECORD AVAILABLE'.
* Glasscock GCD (Glasscock): 'Historical rainfall Data 1912-2018' PDF, the
  columns split across page pairs; rows the document stars are '* AVERAGE
  RAINFALL FROM DISTRICT RAIN GAUGE NETWORK' (1996 on), the rest a single
  record the document does not name; 'NO RAIN DATA FOR BLANK AREAS'.

    python3 platform/bulk/build_district_rainfall.py [--no-download] [--again]

→ data/water/district_rainfall.json: per table the year rows with their
twelve months as printed (a blank month is null, never zero; a trace 'T'
is 0.0 and listed under trace_months), the annual figure AS PRINTED beside
the sum of the printed months (flagged where they differ), the source each
month falls in (by period, or by the row's marker), each year marked
complete only with twelve months and usable only when no printed value is
implausible, statistics over usable years overall and per source, and the
District's own summary rows as printed. Raw files under
data/water/raw/district_rainfall/ (git-ignored); PDFs are read through
pdftotext (text rows) or pdftotext -tsv (word boxes, for the split table).

A district's rainfall table is contextual evidence for a county — a
station's record, a network average, a county average of volunteer gauges.
It is never rain at a parcel, never a recharge estimate and never a
statement about water under any tract; the rainfall line says so.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import html
import io
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
import robotsrule  # noqa: E402
import refusalrecord  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "district_rainfall.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "district_rainfall")
VERSION = "district-rainfall-2"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
IMPLAUSIBLE_MONTH_IN = 40.0      # no Texas month has recorded this much; a printed value above it is kept as printed and flagged

TABLES = [
    {
        "key": "ccgcd_kendall", "kind": "csv",
        "district": "Cow Creek Groundwater Conservation District", "county": "Kendall",
        "page": "https://ccgcd.org/education/resources/", "page_link_text": "Rainfall Data",
        "csv": "https://ccgcd.org/wp-content/uploads/2026/09/Rainfall-Data.csv",
        "pdf": "https://ccgcd.org/wp-content/uploads/2026/09/Rainfall.pdf",
        "title_as_printed": None,
        # The District's own two notes under the table, and the month the second takes over — the table itself says 'June 2011'.
        "sources": [
            {"key": "nws_boerne", "through": "2011-05", "as_printed": "Data from National Weather Service Station Index No. 41-0902-06 in Boerne, TX.",
             "what": "one National Weather Service cooperative station at Boerne (station index 41-0902-06), monthly totals"},
            {"key": "cocorahs_kendall_mean", "from": "2011-06", "as_printed": "Data from June 2011 to present are the average of all CoCoRahs rain stations in Kendall County.",
             "what": "the average of the CoCoRaHS volunteer rain stations in Kendall County, month by month — a county average of a changing set of gauges, not a station"},
        ],
    },
    {
        "key": "hickory_mcculloch", "kind": "pdf_rows",
        "district": "Hickory Underground Water Conservation District No. 1", "county": "McCulloch",
        "page": "https://www.hickoryuwcd.org/rainfall", "page_link_text": "Rainfall",
        "pdf": "https://www.hickoryuwcd.org/files/c1d9ad893/mccullochhistoricalrainfall.pdf",
        "title_as_printed": "Rainfall Records for McCulloch County from 1888 to 2020",
        "sources": [{"key": "district_table", "as_printed": None,
                     "what": "the District's own county table (the document names no station or observer; titled 'from 1888 to 2020', it runs to 2025; 'Trace' marks a trace)"}],
    },
    {
        "key": "hickory_san_saba", "kind": "pdf_rows",
        "district": "Hickory Underground Water Conservation District No. 1", "county": "San Saba",
        "page": "https://www.hickoryuwcd.org/rainfall", "page_link_text": "Rainfall",
        "pdf": "https://www.hickoryuwcd.org/files/7f78a93e4/SANSABA100YEARS.pdf",
        "title_as_printed": None,
        "sources": [{"key": "district_table", "as_printed": None,
                     "what": "the District's own county table (the file is named 'SANSABA100YEARS'; the document names no station or observer; 'Trace' marks a trace)"}],
    },
    {
        "key": "spuwcd_terry", "kind": "pdf_rows",
        "district": "South Plains Underground Water Conservation District", "county": "Terry",
        "page": "https://spuwcd.org/rainfall-monitoring/", "page_link_text": "Historic Rainfall Data",
        "pdf": "https://spuwcd.org/wp-content/uploads/2026/03/Historic-Rainfall-Data.pdf",
        "title_as_printed": "Rainfall Record--Brownfield, TX",
        "sources": [{"key": "nws_brownfield", "as_printed": "Source: National Weather Service",
                     "what": "the National Weather Service's record at Brownfield, as the District's own header says; 'T' marks a trace"}],
    },
    {
        "key": "glasscock", "kind": "pdf_split_columns",
        "district": "Glasscock Groundwater Conservation District", "county": "Glasscock",
        "page": "https://www.glasscock-groundwater.org/fileDownloads/index/rainfall-data/sort:1/direction:0", "page_link_text": "Historical rainfall Data 1912-2018",
        "pdf": "https://www.glasscock-groundwater.org/storage/FileDownload/Historical_Rainfall_1912_to_2018.pdf",
        "title_as_printed": None,
        # Rows the document stars are its own rain-gauge network's average; the rest a single record it does not name.
        "sources": [{"key": "single_record", "marker": None, "as_printed": "NO RAIN DATA FOR BLANK AREAS",
                     "what": "the District's table to 1998 — a single record the document does not name; blank cells are months with no data"},
                    {"key": "district_gauge_network_mean", "marker": "*", "as_printed": "*AVERAGE RAINFALL FROM DISTRICT RAIN GAUGE NETWORK",
                     "what": "the average of the District's own rain-gauge network (the rows the document stars, 1996 on)"}],
    },
]


UA = "acre-ai water/1.0"
# BOTH RULES, FROM 2026-11-12. The host's robots.txt is asked first (robotsrule.py) and a document it does not allow is
# not requested; the fetch itself is the network rule's (netrule.py), a 403 or 407 never tried again. Until that day this
# builder asked no robots.txt and tried every failure, a refusal among them, again. A redirect is followed as urllib
# follows it, the rule asked of the address this builder names.
ROBOT_NAMES = (UA, "Python-urllib")
_RULE: "refusalrecord.Held | None" = None

# A REFUSAL IS NOT ASKED AGAIN, FROM 2026-11-16. A host that refused its robots.txt (401, 403 or 407), or a document
# that answered one of them, is the site's word. The store keeps each under meta.refused, by origin or by address, with
# the day and the answer, and a later run asks nothing of it until a person says to (--again), as the feed poller keeps
# its refusals (landfeeds.py). A table whose document is not asked for is read from the copy held under data/water/raw/
# where one is held, and is otherwise carried as the last run read it, under its own retrieved date. South Plains
# UWCD's site refused its robots.txt to the trial of 2026-11-12, before the store kept refusals, and that day's record
# is entered here (REFUSED_BEFORE, read only where the held store keeps no record of its own). Until 2026-11-16 each run
# asked every host again, and the next would have asked that one. From later that day the district crawlers' record of
# refusals (refusalrecord.py) stands in front of the rule as well: a host or a document any of them was refused is not
# asked here either, and what this builder is refused goes on that record. --again lifts only this store's refusals: a
# host or a document that record holds as well stays unasked until it comes off it (refusalrecord.py --forget).
REFUSALS = (401, 403, 407)
REFUSED_BEFORE = {"https://spuwcd.org": {"on": "2026-11-12", "answer": "robots.txt HTTP 403"}}
_REFUSED: dict[str, dict] = {}          # by origin (its robots.txt) or by address (the document): the refusal on record


class Declined(RuntimeError):
    """A document this run does not read from its site: its host or its address refused, at this run or before."""


def _refusal(url: str) -> dict | None:
    """The refusal on record that bars an address: its own, or its host's robots.txt."""
    return _REFUSED.get(url) or _REFUSED.get(robotsrule.origin(url))


def _held(path: str = OUT) -> dict:
    """The store as the last run wrote it, or {} where none is held."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh) or {}
    except (OSError, ValueError):
        return {}


class Gone(RuntimeError):
    """A document's address answered 404 or 410: the District moved or removed it."""


# A DOCUMENT THAT MOVED, FROM 2026-11-16. A district re-uploads its table when it adds a month, and the address can
# change with it: Cow Creek GCD's CSV and PDF went from uploads/2026/09/ to uploads/2026/10/, and the September
# addresses answer 404. Where an address answers 404 or 410 the District's own page (the table's page) is read under
# both rules, and the one link on the document's host whose file name is the gone address's, in any letter case, is
# taken, and nothing is guessed: with none, or more than one address, or where that address is gone too, the table
# is carried as the last run read it, as a declined one is. On 2026-11-16 Cow Creek's page linked October's two files
# and both answered 404 as well. The store keeps a new address with the gone one (moved_from) and the page (found_on),
# and a later run asks first the address the last run read.
_PAGES: dict[str, str] = {}             # a page read this run, by address, so two documents on it read it once


def _address(t: dict, kind: str, was: dict | None) -> str:
    """Where a table's document is asked for: the address the last run read it at, else the one written here."""
    return str((((was or {}).get("files") or {}).get(kind) or {}).get("url") or t[kind])


def _moved(t: dict, gone: str) -> str:
    """The address the District's own page now links for a document whose address answered 404 or 410: the one link
    on the gone address's host whose file name is the gone address's, in any letter case."""
    page = t["page"]
    if page not in _PAGES:
        _PAGES[page] = _get(page).decode("utf-8", "replace")
    g = urllib.parse.urlparse(gone)
    name, host = g.path.rsplit("/", 1)[-1].lower(), g.netloc.lower()
    found = set()
    for m in re.finditer(r"<a\b[^>]*?\bhref\s*=\s*[\"']([^\"']+)[\"']", _PAGES[page], re.I):
        u = urllib.parse.urljoin(page, html.unescape(m.group(1)))
        p = urllib.parse.urlparse(u)
        if p.netloc.lower() == host and p.path.rsplit("/", 1)[-1].lower() == name and u != gone:
            found.add(u)
    if len(found) != 1:
        raise Gone(f"{gone}: gone, and {page} links {len(found)} other address(es) of that file name, so nothing is "
                   "guessed")
    return found.pop()


def _fetch_or_follow(t: dict, kind: str, path: str, download: bool, was: dict | None) -> tuple[bytes, bool, dict]:
    """(body, fetched now, where): the document at the address the last run read, or, where that answers 404 or 410,
    at the one the District's page now links; where names the address read, and a move with it."""
    url = _address(t, kind, was)
    try:
        body, got = _cached(path, url, download)
        return body, got, {"url": url}
    except Gone:
        new = _moved(t, url)
    try:
        body, got = _cached(path, new, download)
    except Gone as e:
        raise Gone(f"{url}: gone, and the address {t['page']} links for it now, {new}, is gone too") from e
    return body, got, {"url": new, "moved_from": url, "found_on": t["page"]}


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run under the network rule; status 0 where none came."""
    try:
        return 200, netrule.get(origin + "/robots.txt", "a robots.txt", headers={"User-Agent": UA}, timeout=60).decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        return (c.code if isinstance(c, urllib.error.HTTPError) else 0), ""


def _rule() -> "refusalrecord.Held":
    global _RULE
    if _RULE is None:
        _RULE = refusalrecord.Held(_robots_txt, ROBOT_NAMES, "build_district_rainfall")
    return _RULE


def _get(url: str) -> bytes:
    """One document under both rules; any failure, the rule's no among them, a RuntimeError naming the address. A host
    or an address on record as refused is not asked (Declined), and a refusal this run meets is put on record."""
    was = _refusal(url)
    if was:
        raise Declined(f"{url}: not asked: {was['answer']} on {was['on']}, not asked again until a person says to")
    rb = _rule()
    if not rb.allows(url):
        if rb.on_record(url) is not None:                  # the crawlers' record holds the refusal, in its own words,
            raise Declined(f"{url}: not fetched: {rb.why_not(url)}")   # and the host's rule is not asked for it
        r = rb.rule(url)
        if r["says"] == "refused":
            _REFUSED[robotsrule.origin(url)] = {"on": dt.date.today().isoformat(),
                                                "answer": f"robots.txt HTTP {r['status']}"}
            raise Declined(f"{url}: not fetched: {rb.why_not(url)}")
        raise RuntimeError(f"{url}: not fetched: {rb.why_not(url)}")
    time.sleep(rb.wait(url, 0.0))
    try:
        return netrule.get(url, url, headers={"User-Agent": UA}, timeout=90)
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        code = c.code if isinstance(c, urllib.error.HTTPError) else None
        rb.answered(url, code)                              # a refusal, by the record's reckoning, goes on it
        if isinstance(e, netrule.Refused) or code in REFUSALS:
            _REFUSED[url] = {"on": dt.date.today().isoformat(), "answer": f"HTTP {code}" if code else "refused"}
            raise Declined(f"{url}: {e}") from e
        if code in (404, 410):
            raise Gone(f"{url}: {e}") from e
        raise RuntimeError(f"{url}: {e}") from e


def _cached(path: str, url: str, download: bool) -> tuple[bytes, bool]:
    """(body, fetched now). With download the document is fetched again and the copy under data/water/raw/ replaced,
    the text read from the old copy with it; a document declined is read from that copy where one is held. Without
    download the copy is read, and a document with no copy is not read (FileNotFoundError). Until 2026-11-16 a held
    copy was read whatever the run, so a run with copies held fetched nothing and stamped them with the day."""
    held = os.path.exists(path) and os.path.getsize(path) > 0
    if download:
        try:
            body = _get(url)
        except Declined:
            if not held:
                raise
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".part", "wb") as fh:
                fh.write(body)
            os.replace(path + ".part", path)
            for ext in (".txt", ".tsv"):
                if os.path.exists(path + ext):
                    os.remove(path + ext)
            return body, True
    if not held:
        raise FileNotFoundError(path)
    with open(path, "rb") as fh:
        return fh.read(), False


def _file(url: str, body: bytes, fetched: bool) -> dict:
    rec = {"url": url, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
    if not fetched:
        rec["read_from"] = "the copy held under data/water/raw/district_rainfall/"
    return rec


def _read_on(path: str, body: bytes, fetched: bool, today: str, was: dict | None, kind: str) -> str:
    """The day a document was read: today where fetched now. For a held copy, the held store's day where the store
    recorded this very copy (its sha256), else the copy's own file date."""
    if fetched:
        return today
    rec = ((was or {}).get("files") or {}).get(kind) or {}
    if was and was.get("retrieved") and rec.get("sha256") == hashlib.sha256(body).hexdigest():
        return str(was["retrieved"])
    return dt.date.fromtimestamp(os.path.getmtime(path)).isoformat()


def _documents(t: dict, download: bool, today: str, was: dict | None) -> tuple[dict, dict, str]:
    """(files, parsed, the day read) of one table: the CSV where the table is one, and the PDF. The table's own document
    declined is raised (Declined) for build() to carry the table; a CSV table's PDF beside it is left out."""
    files: dict[str, dict] = {}
    days: list[str] = []
    parsed = None
    if t["kind"] == "csv":
        csv_path = os.path.join(RAW, f"{t['key']}.csv")
        body, got, where = _fetch_or_follow(t, "csv", csv_path, download, was)
        files["csv"] = {**_file(where["url"], body, got), **{k: v for k, v in where.items() if k != "url"}}
        days.append(_read_on(csv_path, body, got, today, was, "csv"))
        parsed = parse_table(body.decode("utf-8-sig"), t["sources"])
    pdf_path = os.path.join(RAW, f"{t['key']}.pdf")
    try:
        pb, got, where = _fetch_or_follow(t, "pdf", pdf_path, download, was)
        files["pdf"] = {**_file(where["url"], pb, got), **{k: v for k, v in where.items() if k != "url"}}
        days.append(_read_on(pdf_path, pb, got, today, was, "pdf"))
    except (RuntimeError, FileNotFoundError):
        if t["kind"] != "csv":
            raise                         # the table's own document: carried by build() where declined, else the end
    if t["kind"] == "pdf_rows":
        parsed = parse_rows(_pdf_text(pdf_path), t["sources"])
    elif t["kind"] == "pdf_split_columns":
        parsed = parse_split_columns(_pdf_tsv(pdf_path), t["sources"])
    assert parsed is not None
    return files, parsed, min(days)


def _pdf_text(path: str) -> str:
    out = path + ".txt"
    if not os.path.exists(out):
        subprocess.run(["pdftotext", "-layout", path, out], check=True)
    with open(out, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _pdf_tsv(path: str) -> str:
    out = path + ".tsv"
    if not os.path.exists(out):
        subprocess.run(["pdftotext", "-tsv", path, out], check=True)
    with open(out, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _num(s: str | None) -> float | None:
    s = (s or "").strip()
    if not s:
        return None
    return float(s.replace(",", ""))


def _year_row(y: int, months: list, printed: float | None, sources: list[dict], *, trace: list[int] | None = None,
              marker: str | None = None, note: str | None = None, source_key: str | None = None) -> dict:
    """One year's row. Months are floats or None; a trace is 0.0 with its index in trace_months."""
    present = [m for m in months if m is not None]
    if source_key is None:
        src = []
        for i in range(12):
            ym = f"{y:04d}-{i + 1:02d}"
            src.append(next((s["key"] for s in sources if ("from" in s and ym >= s["from"]) or ("through" in s and ym <= s["through"])), None))
    else:
        src = [source_key] * 12
    implausible = [i for i, m in enumerate(months) if m is not None and m > IMPLAUSIBLE_MONTH_IN]
    row = {"year": y, "months_in": months, "annual_as_printed": printed,
           "annual_from_months": round(sum(present), 2) if present else None,
           "months_present": len(present), "complete": len(present) == 12,
           "annual_differs_from_months": (printed is not None and len(present) == 12 and abs(sum(present) - printed) > 0.051),
           "source_by_month": src, "trace_months": trace or [], "implausible_months": implausible,
           "usable": len(present) == 12 and not implausible}
    if marker:
        row["marker_as_printed"] = marker
    if note:
        row["note_as_printed"] = note
    return row


def parse_table(text: str, sources: list[dict]) -> dict:
    """The CSV layout (Cow Creek): year rows, the District's summary rows and its notes."""
    rows = list(csv.reader(io.StringIO(text)))
    header = next((r for r in rows if len(r) >= 13 and [c.strip() for c in r[1:13]] == MONTHS), None)
    if header is None:
        raise ValueError("no Jan..Dec header row")
    years: list[dict] = []
    summary: dict[str, dict] = {}
    notes: list[str] = []
    for r in rows:
        if not r or not any(c.strip() for c in r):
            continue
        head = r[0].strip()
        if head.isdigit() and len(head) == 4:
            months = [_num(c) for c in (r[1:13] + [""] * 12)[:12]]
            years.append(_year_row(int(head), months, _num(r[13]) if len(r) > 13 else None, sources))
        elif head and len(r) > 13 and any(c.strip() for c in r[1:14]) and r[1].strip() != "Jan":
            summary[head] = {"months_in": [_num(c) for c in r[1:13]], "annual": _num(r[13])}
        elif head and not any(c.strip() for c in r[1:]):
            notes.append(head)
    return {"years": years, "summary_rows_as_printed": summary, "notes_as_printed": notes}


_ROW = re.compile(r"^\s*((?:18|19|20)\d\d)\b(.*)$")


def _is_trace(tok: str) -> bool:
    """'T' (South Plains) or 'Trace' (Hickory): rain fell, too little to measure — kept as 0.0 and listed, never as a blank."""
    return tok.strip().lower() in ("t", "trace")

_NUMTOK = re.compile(r"^-?\d+(?:\.\d+)?$")


def parse_rows(text: str, sources: list[dict]) -> dict:
    """The text-row layout (Hickory, South Plains): 'YEAR m1 … m12 total' per line, 'T' a trace, a year printed
    with a note instead of figures kept as a note row; lines headed by a word with twelve or more numbers after it are
    the District's own summary rows (Average, Minimum, …)."""
    years: list[dict] = []
    summary: dict[str, dict] = {}
    notes: list[str] = []
    key = sources[0]["key"]
    for line in text.splitlines():
        m = _ROW.match(line)
        if m:
            toks = m.group(2).split()
            if len(toks) in (12, 13) and all(_NUMTOK.match(t) or _is_trace(t) for t in toks):
                months = [0.0 if _is_trace(t) else float(t) for t in toks[:12]]
                trace = [i for i, t in enumerate(toks[:12]) if _is_trace(t)]
                printed = float(toks[12]) if len(toks) == 13 else None
                years.append(_year_row(int(m.group(1)), months, printed, sources, trace=trace, source_key=key))
            elif toks and any(t.isalpha() for t in toks) and sum(1 for t in toks if _NUMTOK.match(t)) < 12:
                # 'NO RECORD AVAILABLE FOR 1922': a year the District prints with a note instead of figures
                years.append(_year_row(int(m.group(1)), [None] * 12, None, sources, note=" ".join(toks), source_key=key))
            continue
        toks = line.split()
        if len(toks) >= 13 and not _NUMTOK.match(toks[0]) and sum(1 for t in toks[1:] if _NUMTOK.match(t)) >= 12:
            head = " ".join(t for t in toks if not _NUMTOK.match(t))
            nums = [float(t) for t in toks if _NUMTOK.match(t)]
            summary[head] = {"months_in": nums[:12], "annual": nums[12] if len(nums) > 12 else None}
        elif line.strip() and not toks[0][0].isdigit() and len(toks) <= 8 and any(w.isalpha() for w in toks):
            notes.append(line.strip())
    return {"years": years, "summary_rows_as_printed": summary, "notes_as_printed": notes}


def _clusters(edges: list[float], gap: float = 12.0) -> list[list[float]]:
    out: list[list[float]] = []
    for e in sorted(edges):
        if out and e - out[-1][-1] <= gap:
            out[-1].append(e)
        else:
            out.append([e])
    return out


def parse_split_columns(tsv: str, sources: list[dict]) -> dict:
    """The split layout (Glasscock): pdftotext -tsv word boxes; the left pages carry YEAR and January–August, the right
    pages September–December and the total, the same rows at the same heights. Columns are the right-edge clusters of the
    page's numbers (the sheet right-aligns them); a row's marker ('*') names its source."""
    words = [r for r in csv.DictReader(io.StringIO(tsv), delimiter="\t") if r["level"] == "5" and r["text"].strip()]
    by_page: dict[int, list[dict]] = collections.defaultdict(list)
    for w in words:
        by_page[int(w["page_num"])].append(w)
    pages = sorted(by_page)
    half = len(pages) // 2
    by_marker = {s.get("marker"): s["key"] for s in sources}
    years: list[dict] = []
    notes: list[str] = []
    checks = {"page_pairs": [], "rows_without_a_right_half": 0}
    for li in range(half):
        lp, rp = pages[li], pages[li + half]

        def rows_of(p):
            d: dict[int, list[dict]] = collections.defaultdict(list)
            for w in by_page[p]:
                d[round(float(w["top"]))].append(w)
            return d

        L, R = rows_of(lp), rows_of(rp)

        def columns(p, n):
            edges = [float(w["left"]) + float(w["width"]) for w in by_page[p] if any(ch.isdigit() for ch in w["text"])]
            cl = _clusters(edges)
            if len(cl) != n:
                raise ValueError(f"page {p}: {len(cl)} number columns, expected {n}")
            return [statistics.median(c) for c in cl]

        lcols, rcols = columns(lp, 9), columns(rp, 5)
        checks["page_pairs"].append({"left": lp, "right": rp, "left_rows": len(L), "right_rows": len(R)})

        def cell_map(ws, cols):
            out: dict[int, str] = {}
            for w in ws:
                e = float(w["left"]) + float(w["width"])
                j = min(range(len(cols)), key=lambda k: abs(cols[k] - e))
                if abs(cols[j] - e) <= 6:
                    out[j] = w["text"]
            return out

        for top in sorted(L):
            ws = sorted(L[top], key=lambda w: float(w["left"]))
            head = ws[0]["text"]
            ym = re.match(r"^(\*?)((?:18|19|20)\d\d)$", head)
            if not ym:
                line = " ".join(w["text"] for w in ws)
                if not re.match(r"^YEAR\b", line):
                    notes.append(line)
                continue
            marker, y = ym.group(1) or None, int(ym.group(2))
            left = cell_map(ws[1:], lcols[1:])           # eight month columns after YEAR
            rmatch = next((t for t in R if abs(t - top) <= 2), None)
            right = cell_map(sorted(R[rmatch], key=lambda w: float(w["left"])), rcols) if rmatch is not None else {}
            if rmatch is None:
                checks["rows_without_a_right_half"] += 1
            months = [_num(left.get(i)) for i in range(8)] + [_num(right.get(i)) for i in range(4)]
            years.append(_year_row(y, months, _num(right.get(4)), sources, marker=marker, source_key=by_marker.get(marker)))
    return {"years": years, "summary_rows_as_printed": {}, "notes_as_printed": notes, "checks": checks}


def _stats(rows: list[dict]) -> dict:
    """Over usable rows (twelve months, nothing implausible), a year printed twice counted once (its first row)."""
    seen: set[int] = set()
    usable: list[dict] = []
    for y in rows:
        if y["usable"] and y["year"] not in seen:
            usable.append(y)
            seen.add(y["year"])
    ann = {y["year"]: (y["annual_as_printed"] if y["annual_as_printed"] is not None else y["annual_from_months"]) for y in usable}
    if not ann:
        return {"usable_years": 0}
    return {"usable_years": len(usable), "usable_span": [usable[0]["year"], usable[-1]["year"]],
            "median_annual_in": round(statistics.median(ann.values()), 2), "mean_annual_in": round(statistics.fmean(ann.values()), 2),
            "driest_year": list(min(ann.items(), key=lambda kv: kv[1])), "wettest_year": list(max(ann.items(), key=lambda kv: kv[1])),
            "month_means_in": [round(statistics.fmean(y["months_in"][i] for y in usable), 2) for i in range(12)]}


def build(download: bool = True, again: bool = False, held: dict | None = None) -> dict:
    """The store. held is the store as the last run wrote it (read from OUT where not given): a table whose document
    is declined is carried from it, and its refusals are kept, unless again, a person's word to ask them again."""
    today = dt.date.today().isoformat()
    held = _held() if held is None else held
    was_meta = held.get("meta") or {}
    _REFUSED.clear()
    _PAGES.clear()
    if not again:
        _REFUSED.update(was_meta["refused"] if "refused" in was_meta else REFUSED_BEFORE)
    held_tables = {t["key"]: t for t in held.get("tables") or []}
    tables = []
    for t in TABLES:
        was = held_tables.get(t["key"])
        try:
            files, parsed, read_on = _documents(t, download, today, was)
        except (Declined, Gone) as e:
            if was is None:
                raise SystemExit(f"{t['key']}: {e}, and no table is held to carry") from e
            tables.append({**was, "carried": {"as_read": was["retrieved"], "why": str(e)}})
            continue
        years = parsed["years"]
        by_src: dict[str, dict] = {}
        for y in years:
            for i, k in enumerate(y["source_by_month"]):
                if y["months_in"][i] is None or k is None:
                    continue
                b = by_src.setdefault(k, {"months": 0, "from": None, "to": None})
                ym = f"{y['year']:04d}-{i + 1:02d}"
                b["months"] += 1
                b["from"] = ym if b["from"] is None or ym < b["from"] else b["from"]
                b["to"] = ym if b["to"] is None or ym > b["to"] else b["to"]
        complete = [y for y in years if y["complete"]]
        cnt = collections.Counter(y["year"] for y in years)
        stats = _stats(years)
        stats.update({
            "years_printed": len(years), "complete_years": len(complete),
            "complete_span": [complete[0]["year"], complete[-1]["year"]] if complete else None,
            "latest_year": years[-1]["year"] if years else None, "latest_year_months_present": years[-1]["months_present"] if years else None,
            "latest_complete_year": complete[-1]["year"] if complete else None,
            "latest_complete_year_annual_in": (complete[-1]["annual_as_printed"] if complete[-1]["annual_as_printed"] is not None else complete[-1]["annual_from_months"]) if complete else None,
            "years_whose_printed_annual_differs_from_their_months": [y["year"] for y in years if y["annual_differs_from_months"]],
            "incomplete_years": [[y["year"], y["months_present"]] for y in years if not y["complete"]],
            "years_with_a_note_instead_of_figures": [[y["year"], y["note_as_printed"]] for y in years if y.get("note_as_printed")],
            "trace_months": sum(len(y["trace_months"]) for y in years),
            "implausible_values": [[y["year"], MONTHS[i], y["months_in"][i]] for y in years for i in y["implausible_months"]],
            "years_printed_twice": sorted(k for k, v in cnt.items() if v > 1),
            "by_source": {k: _stats([y for y in years if set(y["source_by_month"]) == {k}]) for k in by_src},
        })
        avg = (parsed["summary_rows_as_printed"].get("Average") or {})
        printed_avg = avg.get("annual")
        tables.append({
            **{k: t.get(k) for k in ("key", "kind", "district", "county", "page", "page_link_text", "title_as_printed")},
            "retrieved": read_on, "files": files,
            "unit": "inches, monthly totals as the District prints them",
            "sources": t["sources"], "months_by_source": by_src,
            "years": years, "summary_rows_as_printed": parsed["summary_rows_as_printed"], "notes_as_printed": parsed["notes_as_printed"],
            "parse_checks": parsed.get("checks"),
            "stats": stats,
            "average_row_check": {"printed_annual": printed_avg,
                                  "mean_of_all_printed_annuals_including_incomplete_years": round(statistics.fmean(y["annual_as_printed"] for y in years if y["annual_as_printed"] is not None), 2) if any(y["annual_as_printed"] is not None for y in years) else None,
                                  "mean_over_usable_years": stats.get("mean_annual_in"),
                                  "note": "the District's printed 'Average' row is kept as printed and compared with the mean of every printed annual figure (the current partial year included) and with the mean over usable years, which is the figure rendered"} if printed_avg is not None else None,
        })
    meta = {
        "version": VERSION, "built": today, "retrieved": max(t["retrieved"] for t in tables),
        "publisher": "the groundwater districts themselves, from the rainfall tables their own websites publish",
        "public_evidence": "a CSV or PDF linked from the District's own website (a Rainfall or Resources page), read without login",
        "tables": len(tables), "counties": sorted({t["county"] for t in tables}), "districts": sorted({t["district"] for t in tables}),
        "what_a_value_is": "a monthly rainfall total in inches as the District prints it, from the source the District's own document names for that period or row; a blank month is a month not printed (null), never zero; a 'T' or 'Trace' is a trace (rain too little to measure), kept as 0.0 and listed under trace_months",
        "what_is_derived": {"annual_from_months": "the sum of the printed months, kept beside the annual AS PRINTED; where they differ by more than 0.05 in the year is flagged and both are kept",
                            "complete": "a year with twelve printed months; usable adds that no printed value is implausible (a month above 40 in is kept as printed and flagged)",
                            "stats": "medians, means, driest and wettest over usable years — overall (a year printed twice counted once) and per source; an overall statistic spans every source the table carries and says so where rendered",
                            "source_by_month": "which of the District's named sources a month falls in — by the month the District's note gives, or by the row's marker"},
        "is_not": "not rain at any parcel, not a recharge estimate, not a water-availability figure and not a district rule: a county's rainfall context from a station's record, a network average or a volunteer-gauge county average, each named as the District names it",
        "retention": "none needed — no personal data in these tables (Glasscock's per-year calendars, which list observers by name, are not read)",
        "not_read": {"glasscock_rainfall_calendars": "the District's per-year 'Rainfall Calendar' files (2016–2021) list its gauges by the observers' names; not read",
                     "spuwcd_2026_totals": "the District's '2026 Totals' PDF is a scanned image with no text layer; not read",
                     "hickory_current_year": "the District's Rainfall page carries the two historical tables and no current-year file"},
        "refused": dict(sorted(_REFUSED.items())),
        "tables_carried": [{"key": t["key"], **t["carried"]} for t in tables if t.get("carried")],
    }
    return {"meta": meta, "tables": tables}


def write(store: dict, out: str = OUT) -> None:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(store, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out + ".tmp", out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--again", action="store_true",
                    help="ask again the hosts and documents the store records as refused (a person's word)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    refusalrecord.keep()                  # what this run is refused goes on the crawlers' record as it ends
    store = build(download=not a.no_download, again=a.again)
    write(store, a.out)
    for t in store["tables"]:
        s = t["stats"]
        if t.get("carried"):
            c = t["carried"]
            print(f"{t['district']} ({t['county']}): carried as read on {c['as_read']}: {c['why']}")
        print(f"{t['district']} ({t['county']}): {s['years_printed']} year rows, {s['usable_years']} usable {s.get('usable_span')}, median {s.get('median_annual_in')} in, "
              f"driest {s.get('driest_year')}, wettest {s.get('wettest_year')}, latest complete {s['latest_complete_year']} {s['latest_complete_year_annual_in']} in; "
              f"flagged {s['years_whose_printed_annual_differs_from_their_months']}, incomplete {s['incomplete_years']}, notes {s['years_with_a_note_instead_of_figures']}, "
              f"trace {s['trace_months']}, implausible {s['implausible_values']}, twice {s['years_printed_twice']}")
    for k, r in store["meta"]["refused"].items():
        print(f"refused, not asked again: {k} ({r['answer']} on {r['on']})")
    print(f"→ {a.out} ({os.path.getsize(a.out):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
