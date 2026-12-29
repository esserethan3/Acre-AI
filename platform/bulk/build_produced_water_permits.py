#!/usr/bin/env python3
"""Pending applications to discharge treated produced water, from TCEQ's pending TPDES applications page
→ data/water/produced_water_permits.json.

    python3 platform/bulk/build_produced_water_permits.py [--pause 0.5]

WHY. Texas allows produced water from oil and gas wells to be discharged to surface water only under the federal
agricultural and wildlife water use subcategory (40 CFR Part 435, Subpart E), which applies west of the 98th meridian,
and TCEQ requires an individual TPDES permit for each. Several produced-water treatment plants on the Pecos have
applied. A watch list keyed by authorization number says where an application is and how far it has come — never a
volume of water anyone may have.

WHAT THIS DOES. TCEQ's page lists every pending TPDES application (applicant, facility, authorization number, county,
and the dates of its first and second notices and any public meeting, each linking the notice package). An
INDUSTRIAL application (WQ000…) is a candidate when its county's centre lies west of 98°W, where Subpart E applies, or
when its applicant or facility name carries an oilfield word. Each candidate's packages are downloaded into
data/water/raw/tceq_pending/packages/ (gitignored), read to text, and the PDF dropped once its hash is kept. A candidate
is CONFIRMED only where its own package describes oil and gas produced water: "produced water" (or "produced
wastewater") within 300 characters of an oil and gas word, a disposal word or 40 CFR Part 435 — a desalination plant's
"produced water (desalinated seawater)" is not. The words that confirmed it are kept with the row.

WHAT IS KEPT, per confirmed application: the authorization number, the county, the status dates as TCEQ prints them
(some with a one-digit month or day), the discharge route in the package's own words and which document says it, the
site coordinate and outfall coordinates where the package states them, the date TCEQ received the application, each
package's URL and sha256, and the confirming passage. The applicant, the facility name and every address are not kept:
no operator is carried.

WHEN AN APPLICATION MOVES ON. Once TCEQ posts the second notice it takes the first notice's package down and lists the
technical one in its place, which words the same facts in other ways: the route in the technical summary's sentence
("The effluent is discharged … Basin"), the day of receipt as "Application received on". Both are read, and the route
is the technical summary's where there is one, since a draft permit can send the water elsewhere than the first notice
said (WQ0005445000: Red Bluff Reservoir in the first notice, Salt Creek and the Upper Pecos River in the draft permit).
The refresh of 2026-12-29 read only the first notice's wording and lost the route and the day of receipt of two
applications, and the first-notice date TCEQ prints as 4/22/2024 of a third.

WHAT IT IS NOT. An application is not a permit, a pending permit is not a discharge, and neither is a volume of water
available to anyone. An issued oil and gas discharge permit reaches the oilfield water quality line through the
O&G-coded outfalls (build_npdes_sics.py), not here.

THE NETWORK RULE. The page and every package are fetched under netrule.retry: a refused or reset connection, a
timeout, a rate limit or a server error is tried again, three more times at most; a 403 or 407 is a refusal, raised at
once and never retried; a body short of the length the server states is a cut download and is tried again too. The
scheduled refresh of 2026-11-10 stopped on one refused connection to the page, which was then fetched only once.

Source: TCEQ, Pending TPDES Applications, https://www.tceq.texas.gov/permitting/wastewater/pending-permits/tpdes-applications
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "produced_water_permits.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "tceq_pending")
PKG = os.path.join(RAW, "packages")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
PAGE = "https://www.tceq.texas.gov/permitting/wastewater/pending-permits/tpdes-applications"
HOST = "https://www.tceq.texas.gov"
UA = "ACRE AI (reading TCEQ's pending TPDES applications)"
MERIDIAN = -98.0
NAME_WORDS = re.compile(r"(?i)produced|\bswd\b|disposal|water midstream|water solutions|water resources|oilfield|\boil\b|"
                        r"petroleum|energy|frac|brine|desal")
PW = re.compile(r"(?i)produced\s+(?:waste)?water")
CONTEXT = re.compile(r"(?i)\boil\b|\bgas\b|\b435\b|\bswd\b|saltwater|salt water|disposal|produced\s+water\s+treatment")
NOT_OILFIELD = re.compile(r"(?i)seawater|sea water")
WINDOW = 300


RETRY_PAUSE = 2.0                               # seconds before the first retry, doubled each time (netrule.retry)


def _what(url: str) -> str:
    """What a fetch is called in an error: never the URL of a package, whose file name carries the applicant's and
    facility's names."""
    return "TCEQ's pending TPDES applications page" if url == PAGE else f"a TCEQ application package ({package_kind(url)})"


def _get(url: str) -> bytes:
    """The body, under the network rule (netrule.get): a refused or reset connection, a timeout, a rate limit or a server
    error is tried again, three more times at most; a 403 or 407 is raised at once; a body short of its stated length is
    tried again."""
    return netrule.get(url, _what(url), headers={"User-Agent": UA}, timeout=300, pause=RETRY_PAUSE)


def _cells(row: str) -> list[str]:
    return [html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip()
            for c in re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", row)]


def rows(page: str) -> tuple[list[str], list[dict]]:
    """(the table's header, every row as {cells, links})."""
    page = re.sub(r"(?is)<svg.*?</svg>", "", page)
    trs = re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", page)
    head = _cells(trs[0]) if trs else []
    out = []
    for tr in trs[1:]:
        c = _cells(tr)
        if len(c) < 4:
            continue
        links = [HOST + u if u.startswith("/") else u for u in re.findall(r'(?i)href="([^"]+\.pdf)"', tr)]
        out.append({"cells": c, "links": links})
    return head, out


def west_counties() -> set:
    from shapely.geometry import shape
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    return {(f.get("properties") or {}).get("name") for f in feats if shape(f["geometry"]).centroid.x < MERIDIAN}


def _date(cell: str) -> str | None:
    """The cell's date. TCEQ prints most as 04/22/2024 and some as 4/22/2024 or 12/4/2026; a day that is on no calendar
    is no date."""
    m = re.search(r"(?<!\d)(\d{1,2})/(\d{1,2})/(\d{4})(?!\d)", cell or "")
    if not m:
        return None
    try:
        return _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
    except ValueError:
        return None


def package_kind(url: str) -> str:
    """'adminpackage', 'techpackage' or the like: the last word of TCEQ's file name, which leads with the applicant's and
    facility's names and so is not kept."""
    m = re.search(r"-([a-z]+)\.pdf$", os.path.basename(url.split("?")[0]).lower())
    return m.group(1) if m else "package"


def document(info: dict) -> dict:
    """A package as the store keeps it: its kind, bytes and sha256 — found again beside its authorization number on the
    pending-applications page; the URL is dropped because TCEQ's file name carries the applicant's and facility's names."""
    return {"package": package_kind(info["url"]), "bytes": info["bytes"], "sha256": info["sha256"]}


def package_text(url: str, pause: float) -> tuple[str, dict]:
    """(the package's text, {url, bytes, sha256}); the PDF is dropped once read, its text kept beside its name."""
    os.makedirs(PKG, exist_ok=True)
    base = os.path.basename(url.split("?")[0])
    pdf, txt, man = (os.path.join(PKG, base), os.path.join(PKG, base[:-4] + ".txt"), os.path.join(PKG, base[:-4] + ".json"))
    if os.path.exists(txt) and os.path.exists(man):
        with open(txt, encoding="utf-8", errors="replace") as fh, open(man, encoding="utf-8") as fm:
            return fh.read(), json.load(fm)
    if not os.path.exists(pdf):
        body = _get(url)
        with open(pdf + ".tmp", "wb") as fh:
            fh.write(body)
        os.replace(pdf + ".tmp", pdf)
        time.sleep(pause)
    with open(pdf, "rb") as fh:
        b = fh.read()
    info = {"url": url, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    if not os.path.exists(txt):
        subprocess.run(["pdftotext", "-layout", pdf, txt], check=False, timeout=600)
    if not os.path.exists(txt):                                  # a package pdftotext could not read is said, not an empty text
        raise RuntimeError("pdftotext wrote no text")
    text = open(txt, encoding="utf-8", errors="replace").read()
    with open(man, "w", encoding="utf-8") as fm:
        json.dump(info, fm)
    os.remove(pdf)
    return text, info


# Where a confirming passage ends: with its sentence, or before it goes on to say where the plant stands or who writes.
PASSAGE_END = re.compile(r"(?<=[a-z)])\.(?= |$)|,? (?:is |are |will be )?located |,? near the |"
                         r":? To Whom |:? On behalf of ")
# The capitalised words a passage may keep: TCEQ's, the permit's and the trade's. Any other is taken for a name, since a
# package names its plant and its consultant in forms the page's table does not.
PLAIN = set("""produced water waters wastewater treatment treated facility facilities application applications new
industrial permit permits texas state commission on environmental quality tceq pollutant discharge discharges
elimination system tpdes npdes epa sic outfall outfalls phase subpart part cfr mgd the this a an it its applicant for
of from to and or in by at oil gas swd disposal saltwater salt extraction operations exploration production recycling
reuse""".split())


def _nameless(passage: str) -> str:
    """The passage with every capitalised word that is not plain taken out, a run of them as one "[named]"."""
    out = re.sub(r"\b[A-Z][\w'’&-]*", lambda m: m.group(0) if m.group(0).lower() in PLAIN else "[named]", passage)
    return re.sub(r"\[named\](?:[ ,&]+\[named\])+", "[named]", out)


def confirming(text: str, names=()) -> str | None:
    """The first passage where the package describes oil and gas produced water, or None. It starts at the words
    themselves and ends with their sentence, or before it says where the plant stands or who writes. The row's own
    applicant and facility names, TCEQ's customer and entity numbers and every other name are taken out, so no operator
    travels with the evidence."""
    flat = re.sub(r"\s+", " ", text)
    for m in PW.finditer(flat):
        w = flat[max(0, m.start() - WINDOW): m.end() + WINDOW]
        if CONTEXT.search(w) and not NOT_OILFIELD.search(w):
            end = PASSAGE_END.search(flat, m.end(), m.end() + 200)
            ev = flat[m.start(): end.start() if end else m.end() + 200].strip()
            for n in sorted((x for x in names if x and len(x) > 3), key=len, reverse=True):
                ev = re.sub(re.escape(n), "[named]", ev, flags=re.I)
            return _nameless(re.sub(r"\b(?:CN|RN)\s?\d{9}\b", "[number]", ev))
    return None


def facts(text: str) -> dict:
    flat = re.sub(r"\s+", " ", text)
    out = {}
    # the forms print "Latitude" with a ligature the text layer sometimes loses ("La tude", "LaƟtude")
    m = re.search(r"La\S{0,2}\s?tude \(N\) In Decimal: *(-?\d{2}\.\d+) *°? *28\. *"
                  r"Longitude \(W\) In Decimal: *(-?\d{2,3}\.\d+)", flat)
    if m:
        out["site"] = [float(m.group(1)), -abs(float(m.group(2)))]
    outs = []
    i = flat.find("OUTFALL LOCATIONS")
    if i >= 0:
        for o in re.finditer(r"(\d{3})(-?)\s+(\d{2}\.\d{4,})\s*N\s+(\d{2,3}\.\d{4,})\s*W(\s+Alternate)?", flat[i: i + 1500]):
            oid = o.group(1) + ("-Alternate" if o.group(2) and o.group(5) else "")
            outs.append([oid, float(o.group(3)), -float(o.group(4))])
    if outs:
        out["outfalls"] = outs
    m = re.search(r"The effluent (?:is|will be) discharged (.{20,700}? Basin)\b", flat)
    if m:
        out["route"], out["route_from"] = m.group(1).strip(), "technical summary"
    else:
        m = (re.search(r"The discharge route (?:will be|is) (.{20,700}?)\. "
                       r"(?=TCEQ received|The |This |Discharges |Legal |ALTERNATIVE|INFORMATION|PUBLIC)", flat)
             or re.search(r"(?i)discharge route is (via .{20,900}?)\. ", flat))
        if m:
            out["route"], out["route_from"] = m.group(1).strip(), "notice"
    m = re.search(r"(?:TCEQ received this application|Application received) on ([A-Z][a-z]+ \d{1,2}, \d{4})", flat)
    if m:
        out["received"] = _dt.datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
    return out


def build(pause: float = 0.5, out_path: str = OUT) -> dict:
    # The first scheduled run (2026-11-01) had no pdftotext on GitHub's runner: every one of the 91 candidates' packages
    # went into `unreadable`, none was confirmed, and the store was written with no applications at all, over a page
    # unchanged since 2026-10-21. The reader is checked before anything is fetched, and a package not read now stops the
    # build with the store on disk kept, as round 5, step 42 has the other builders do.
    if shutil.which("pdftotext") is None:
        raise SystemExit("pdftotext (poppler-utils) is not installed, so no application package can be read. Nothing is "
                         "written; the store on disk is kept")
    os.makedirs(RAW, exist_ok=True)
    body = _get(PAGE)
    with open(os.path.join(RAW, "tpdes_applications.html"), "wb") as fh:
        fh.write(body)
    head, table = rows(body.decode("utf-8", errors="replace"))
    if head[:4] != ["Applicant Name", "Facility Name", "Authorization Number", "County"]:
        raise SystemExit(f"the page's table header is {head}; its layout changed. Nothing is written")
    west = west_counties()
    industrial = [r for r in table if re.match(r"WQ000\d+", r["cells"][2])]
    cands = [r for r in industrial if r["cells"][3] in west or NAME_WORDS.search(r["cells"][0] + " " + r["cells"][1])]
    permits, read_docs, unreadable = {}, 0, []
    for r in cands:
        c = r["cells"]
        texts, docs = [], []
        for u in r["links"]:
            try:
                t, info = package_text(u, pause)
            except Exception as e:                               # a package that will not download is said, not skipped
                unreadable.append({"authorization": c[2], "package": package_kind(u), "why": f"{type(e).__name__}: {e}"[:200]})
                continue
            read_docs += 1
            texts.append(t)
            docs.append(document(info))
        text = "\n".join(texts)
        ev = confirming(text, (c[0], c[1]))
        if not ev:
            continue
        rec = {"county": c[3], "first_notice": _date(c[4]) if len(c) > 4 else None,
               "second_notice": _date(c[5]) if len(c) > 5 else None, "public_meeting": _date(c[6]) if len(c) > 6 else None,
               "documents": docs, "confirmed_by": ev, **facts(text)}
        permits.setdefault(c[2], rec)
    if unreadable:
        # Never a store that leaves out what failed and says it was read whole (round 5, step 42).
        raise SystemExit(f"{len(unreadable)} package(s) not read: "
                         + "; ".join(f"{u['authorization']} {u['package']}: {u['why']}" for u in unreadable[:5])
                         + ". The store on disk is kept; the packages read are cached as text, so a re-run fetches only the rest.")
    mod = re.search(rb'ModifiedDate">(\d{4}-\d{2}-\d{2})', body)
    meta = {
        "version": "produced-water-permits-1",
        "source": "TCEQ, Pending TPDES Applications (the page's one table), and each confirmed application's notice packages",
        "source_url": PAGE,
        "retrieved": _dt.date.today().isoformat(),
        "page_sha256": hashlib.sha256(body).hexdigest(),
        "page_modified": mod.group(1).decode() if mod else None,
        "applications_listed": len(table),
        "industrial": len(industrial),
        "candidates": len(cands),
        "candidate_rule": (f"an industrial (WQ000…) application whose county's centre lies west of {abs(MERIDIAN):g}°W, where 40 CFR "
                           "Part 435 Subpart E allows produced-water discharge, or whose applicant or facility name carries an "
                           "oilfield word"),
        "packages_read": read_docs,
        "unreadable": unreadable,
        "confirmed": len(permits),
        "confirm_rule": (f"the application's own package says 'produced water' or 'produced wastewater' within {WINDOW} characters "
                         "of an oil and gas word, a disposal word or 40 CFR Part 435, and not of 'seawater'"),
        "status_dates": "first_notice is TCEQ's administrative completeness, second_notice its technical completeness, as the page prints them",
        "route_rule": ("the discharge route as TCEQ's technical summary words it, where the packages hold one, else as "
                       "the notice does; route_from says which"),
        "not_kept": "the applicant, the facility name and every address: no operator is carried",
        # Written by hand into the store in step 8 and dropped by the first refresh (2026-11-01), which the checks caught:
        # the builder writes it now, so every rebuild keeps it.
        "documents_kept_as": ("each package by its kind, bytes and sha256; it is found again beside its authorization number "
                              "on the pending-applications page, and its URL is not kept because TCEQ's file name carries the "
                              "applicant's and facility's names"),
        "is_not": ("an application is not a permit, a pending permit is not a discharge, and neither is a volume of water available "
                   "to anyone; issued oil and gas discharge permits reach the oilfield water quality line through the O&G-coded outfalls"),
    }
    store = {"meta": meta, "permits": dict(sorted(permits.items()))}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    found = ", ".join(k + " " + v["county"] for k, v in sorted(permits.items()))
    print(f"{len(table):,} pending applications, {len(industrial)} industrial, {len(cands)} candidates; {read_docs} packages read; "
          f"{len(permits)} confirmed as produced water ({found})"
          + (f"; {len(unreadable)} packages unreadable" if unreadable else "") + f" → {os.path.relpath(out_path, ROOT)}")
    return store


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--pause", type=float, default=0.5)
    a = ap.parse_args()
    build(a.pause)
