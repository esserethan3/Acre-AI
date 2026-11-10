#!/usr/bin/env python3
"""The groundwater districts' enabling laws, as the Special District Local Laws Code states them now →
data/water/district_enabling_laws.json.

    python3 platform/bulk/build_district_enabling_laws.py [--no-download] [--raw DIR] [--out PATH]

WHAT. Most of Texas's groundwater conservation districts were created by a special act of the Legislature, and the
Texas Legislative Council has codified those acts in the Special District Local Laws Code: Title 6, Subtitle H,
"Districts Governing Groundwater", one chapter a district (88 chapters, 8801 to 8894, on 2026-11-10), with a few in other
subtitles (Starr County's district, which drains land as well, is chapter 11022 in Subtitle X). A chapter says what the
general law, Water Code chapter 36, does not: the district's territory, its board, and the limits the Legislature set
on it — the most it may tax, the most a production or export fee may be, whether it may take land by eminent domain,
whether it may sell or supply water, and in some chapters that it may appear before the Railroad Commission on an
injection well application, or that wells the Commission permits are outside its rules. This store keeps each chapter's
sections and those provisions, line for line as the code prints them, and which of TWDB's authorities each chapter is.

WHERE FROM. The Texas Constitution and Statutes site (statutes.capitol.texas.gov) serves the code's table of contents
from tcss.legis.texas.gov/api and each chapter as HTML from tcss.legis.texas.gov/resources. The table of contents comes
chunked, with no length, so it is fetched twice and must name the same chapters both times (netrule.agree); each chapter
is fetched once, its body held to its Content-Length, under the network rule (a 403 or 407 stops the build, never
retried), 1.5 seconds apart. Every chapter is kept as served under data/water/raw/enabling_laws/ (git-ignored) beside a
note of its URL, sha256, length and Last-Modified, and --no-download rebuilds from those files after checking each
sha256.

WHICH CHAPTERS. Every chapter the table of contents lists under Title 6, Subtitle H, and any chapter elsewhere in the
code whose title is the name of one of gcd_directory.json's authorities. A chapter belongs to an authority when its
title, letters and digits only, equals the authority's name or legal name; each chapter belongs to one authority at most
and each authority to one chapter at most, or the build stops. A chapter that is no authority's is kept with none (a
district that was never confirmed, was dissolved, or is a water authority TWDB does not list); an authority with no
chapter is listed — it was created under general law, or by an act the code has not taken in, such as the Edwards
Aquifer Authority Act.

HOW IT IS READ. The HTML is cut into lines at its paragraph and line breaks, and a section starts at a line "Sec.
<number>. <HEADING>." — the heading being the upper-case words before the first lower-case letter, and every section
number carrying the chapter's own; the history lines under a section ("Added by Acts ...", "Amended by:", "Acts ...")
are kept apart from its text, and every act they cite is listed once. The title in the page's <title> must be the table
of contents' title, and no section may appear twice. A list item is read with the lines that introduce it (each ending
with a colon), so "(2) exercise the power of eminent domain;" under "The district may not:" reads as the bar it is.
Each provision is kept as the exact lines it stands on, in the code's words, with what is parsed from them beside:

  territory                 the DISTRICT TERRITORY section (or INITIAL DISTRICT TERRITORY, or one that expands the
                            district), and the counties its first sentence names before any "unless", "except",
                            "excluding" or "other than"; none where the territory is described by an earlier act's
                            field notes or an order instead of by county.
  tax_limit                 a rate in cents (or dollars) on each $100 of valuation, parsed, with what the tax pays for
                            where the lines say (maintenance and operations, or bonds and notes).
  no_tax                    a bar on any ad valorem tax, or on the chapter 36 taxing power.
  fee_limit                 a production or export fee figure per acre-foot or per thousand gallons, parsed, with the
                            use the lines name for it (agricultural, other than agricultural, any purpose — or the words
                            themselves where they name something else); a cap set as a percentage of another body's rate
                            (150 percent of the City of Houston's maximum wholesale water rate); a yearly escalator.
  export                    other provisions on water leaving the district: a bar on the district's own export, water a
                            Railroad Commission permit lets out without a district permit, a fee the district may or
                            may not charge.
  no_water_trade            a bar on the district selling, supplying, distributing, buying or producing water, or
                            granting rights in it.
  eminent_domain            the section that grants, limits or bars it: power "none", "granted" or "limited".
  rrc_injection_standing    the district may appear before the Railroad Commission on an injection well application.
  rrc_permitted_wells       a well the Railroad Commission permits is outside the district's regulation (and its fees,
                            mostly), with what the chapter says about water produced under that permit.
  oil_gas_mining            any other line on oil, gas, mines, mining, injection wells or salt domes.

A figure is parsed only where its whole phrase is the code's ("17 cents per thousand gallons", "five cents on each $100");
anything else is kept as words. Nothing is inferred from a chapter's silence: where it names no limit, chapter 36's
general rule applies, which this store does not read.

THE TERRITORY CHECK. A chapter names the counties a district was created in; gcd_counties.json says which counties its
mapped boundary covers today. Where they differ, the chapter's own words may explain it ("unless the district's territory
has been modified under Subchapter J or K, Chapter 36"); the ETL suite compares the two live and the doc records the
differences. The store copies no county list from the directory.

WHAT IT IS NOT. The chapter as codified when it was read, not the session law it came from, not the district's rules,
and not a fee or tax the district charges: a limit is the most the Legislature lets it charge; what it charges is in its
rules (district_fees.json) or its budget. Chapter 36 applies beside every chapter, and a chapter's "notwithstanding" can
displace it; nothing here reads chapter 36.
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
import sys
import time
import urllib.error
import urllib.request
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402
from counties import ROSTER                                        # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "enabling_laws")
OUT = os.path.join(ROOT, "data", "water", "district_enabling_laws.json")
DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")
VERSION = "district-enabling-laws-1"
SITE = "https://statutes.capitol.texas.gov"
TOC_URL = "https://tcss.legis.texas.gov/api/StatuteCode/GetTopLevelHeadings/S%2F33/SD/1/false/false"
RESOURCES = "https://tcss.legis.texas.gov/resources"
CODE = "Special District Local Laws Code"
TITLE_6 = "TITLE 6. WATER AND WASTEWATER"
SUBTITLE_H = "SUBTITLE H. DISTRICTS GOVERNING GROUNDWATER"
UA = "Mozilla/5.0 (ACRE AI; district enabling laws)"
_CA = "/root/.ccr/ca-bundle.crt"
PAUSE = 1.5
NOTE = "note.json"

KINDS = ("tax_limit", "no_tax", "fee_limit", "export", "no_water_trade", "eminent_domain", "rrc_injection_standing",
         "rrc_permitted_wells", "oil_gas_mining")


def key(s: str) -> str:
    """A name's letters and digits, lower case: the match between a chapter's title and an authority's name."""
    return re.sub(r"[^a-z0-9]", "", (s or "").lower().replace("&", "and"))


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def chapter_order(num: str) -> tuple[int, str]:
    """8801 before 8802 before 11022; 7879A after 7879."""
    m = re.match(r"\d+", num)
    return (int(m.group()) if m else 0), num


# ---------------------------------------------------------------------------------------------------- the network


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


# ----------------------------------------------------------------------------------------- the table of contents


def chapters_of(toc: list) -> tuple[tuple[str, str, str, str], ...]:
    """(number, title, the headings above it joined by " / ", its HTML path) for every chapter the table lists."""
    out: list[tuple[str, str, str, str]] = []

    def walk(nodes, path):
        for n in nodes or []:
            name = squash(n.get("name") or "")
            if n.get("htmLink"):
                m = re.match(r"CHAPTER (\d+[A-Z]?)\. (.+)$", name)
                if not m:
                    raise ValueError(f"a table of contents entry with a document is not a chapter: {name!r}")
                out.append((m.group(1), m.group(2), " / ".join(path), n["htmLink"]))
            walk(n.get("children"), path + [name])
    walk(toc, [])
    links = [c[3] for c in out]
    if len(set(links)) != len(links):                  # two chapters may share a number (8026A, 8026A.v2), not a page
        raise ValueError("the table of contents lists a chapter's page twice")
    if not out:
        raise ValueError("the table of contents lists no chapter")
    return tuple(out)


def directory_names(path: str = DIRECTORY) -> tuple[dict[str, str], list[str]]:
    """({key of a name or legal name: the authority's name}, the authorities in the directory's order)."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    names: dict[str, str] = {}
    order: list[str] = []
    for d in doc["districts"]:
        order.append(d["name"])
        for s in (d["name"], (d.get("overlay") or {}).get("legal_name") or ""):
            k = key(s)
            if k and names.setdefault(k, d["name"]) != d["name"]:
                raise ValueError(f"two authorities share the name {s!r}")
    return names, order


def select(chapters, names: dict[str, str]) -> list[tuple[str, str, str, str]]:
    """Subtitle H's chapters, and any other chapter whose title is an authority's name; no two may share a number."""
    pick = [c for c in chapters if c[2] == f"{TITLE_6} / {SUBTITLE_H}" or key(c[1]) in names]
    nums = [c[0] for c in pick]
    if len(set(nums)) != len(nums):
        raise ValueError("two of the chapters read share a number")
    return pick


# ---------------------------------------------------------------------------------------------- fetch and hold


def fetch(raw: str = RAW) -> dict:
    names, _ = directory_names()
    toc = netrule.agree(lambda: chapters_of(json.loads(_get(TOC_URL)[0].decode("utf-8"))), lambda x: x,
                        "the code's table of contents")
    pick = select(toc, names)
    os.makedirs(raw, exist_ok=True)
    note: dict[str, Any] = {"toc_url": TOC_URL, "read_at": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "code_chapters": len(toc),
                            "subtitle_h_chapters": sum(1 for c in toc if c[2] == f"{TITLE_6} / {SUBTITLE_H}"),
                            "chapters": {}}
    for i, (num, title, path, link) in enumerate(pick):
        if i:
            time.sleep(PAUSE)
        url = RESOURCES + link
        body, lm = _get(url)
        fn = os.path.basename(link)
        if not re.fullmatch(r"SD\.[0-9A-Z.v]+\.htm", fn):
            raise ValueError(f"chapter {num}'s page is not named as the code's pages are: {link!r}")
        with open(os.path.join(raw, fn + ".part"), "wb") as fh:
            fh.write(body)
        os.replace(os.path.join(raw, fn + ".part"), os.path.join(raw, fn))
        note["chapters"][num] = {"title": title, "headings": path, "url": url, "file": fn, "bytes": len(body),
                                 "sha256": hashlib.sha256(body).hexdigest(), "last_modified": lm}
    with open(os.path.join(raw, NOTE + ".part"), "w", encoding="utf-8") as fh:
        json.dump(note, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(os.path.join(raw, NOTE + ".part"), os.path.join(raw, NOTE))
    return note


def held(raw: str = RAW) -> dict:
    with open(os.path.join(raw, NOTE), encoding="utf-8") as fh:
        note = json.load(fh)
    for num, c in note["chapters"].items():
        with open(os.path.join(raw, c["file"]), "rb") as fh:
            body = fh.read()
        if hashlib.sha256(body).hexdigest() != c["sha256"] or len(body) != c["bytes"]:
            raise ValueError(f"chapter {num}'s held file is not the one its note records")
    return note


# --------------------------------------------------------------------------------------------- reading a chapter

SEC = re.compile(r"^Sec\. (\d+[A-Z]?\.\d+[A-Z]?)\.\s*(.*)$")
HISTORY = re.compile(r"^(?:Added|Amended|Redesignated|Renumbered|Reenacted|Transferred|Repealed|Expired)\b.*?\bby\b"
                     r"|^Acts \d{4}, \d+(?:st|nd|rd|th) Leg\.")
ACT = re.compile(r"Acts (\d{4}), (\d+(?:st|nd|rd|th)) Leg\., ([^,]+?), Ch\. (\d+)(?: \(([HS]\.[BJR]\. \d+)\))?")
LABEL = re.compile(r"^\(([a-z]{1,4}|\d+[a-z]?|[A-Z]{1,3})\)")


def text_lines(page: str) -> list[str]:
    t = re.sub(r"<head>.*?</head>", "", page, flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"</p>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).replace("\xa0", " ")
    return [squash(ln) for ln in t.splitlines() if ln.strip()]


def split_heading(rest: str, where: str) -> tuple[str, str]:
    """A section's heading (its upper-case words up to the last period before the first lower-case letter) and its text."""
    i = next((k for k, ch in enumerate(rest) if ch.islower()), len(rest))
    j = rest[:i].rfind(".")
    if j <= 0:
        raise ValueError(f"{where}: no heading in {rest[:80]!r}")
    return rest[:j].strip(), rest[j + 1:].strip()


def page_title(page: str) -> tuple[str, str]:
    m = re.search(r"<title>\s*SPECIAL DISTRICT LOCAL LAWS CODE\s+CHAPTER (\d+[A-Z]?)\.\s+(.*?)</title>", page, re.S | re.I)
    if not m:
        raise ValueError("the page's <title> is not a chapter of the Special District Local Laws Code")
    return m.group(1), squash(html.unescape(m.group(2)))


def sections(page: str, num: str) -> list[dict]:
    """[{section, heading, lines, history}] in the chapter's order."""
    out: list[dict] = []
    cur: dict | None = None
    for ln in text_lines(page):
        m = SEC.match(ln)
        if m:
            if not m.group(1).startswith(num + "."):
                raise ValueError(f"chapter {num} holds section {m.group(1)}")
            heading, body = split_heading(m.group(2), f"section {m.group(1)}")
            cur = {"section": m.group(1), "heading": heading, "lines": [body] if body else [], "history": []}
            out.append(cur)
            continue
        if cur is None:
            continue                                   # the code's, title's, subtitle's and chapter's own headings
        if re.match(r"^SUBCHAPTER [A-Z0-9-]+\. ", ln):
            continue
        if HISTORY.match(ln) or (cur["history"] and ln.startswith("Acts ")):
            cur["history"].append(ln)
            continue
        if cur["history"]:
            raise ValueError(f"section {cur['section']}: text after its history: {ln[:80]!r}")
        cur["lines"].append(ln)
    seen = [s["section"] for s in out]
    if len(set(seen)) != len(seen):
        raise ValueError(f"chapter {num} prints a section twice")
    if not out:
        raise ValueError(f"chapter {num} has no section")
    return out


def acts(secs: list[dict]) -> list[str]:
    """Every act the sections' history lines cite, once each, in the order first cited."""
    seen: list[str] = []
    for s in secs:
        for h in s["history"]:
            for m in ACT.finditer(h):
                a = f"Acts {m.group(1)}, {m.group(2)} Leg., {m.group(3)}, Ch. {m.group(4)}" + (f" ({m.group(5)})" if m.group(5) else "")
                if a not in seen:
                    seen.append(a)
    return seen


def _level(line: str, stack: list[tuple[int, str]]) -> int:
    m = LABEL.match(line)
    if not m:
        return 0
    lab = m.group(1)
    if lab[0].isdigit():
        return 2
    if lab.isupper():
        return 3
    if re.fullmatch(r"[ivx]+", lab) and stack and stack[-1][0] >= 3:
        return 4                                       # (i), (ii) under an (A): a subparagraph's items
    return 1


def clauses(lines: list[str]) -> list[tuple[list[str], str]]:
    """(the lines that introduce it, the line) for every line: a list item is read under each colon-ended lead above it."""
    out: list[tuple[list[str], str]] = []
    stack: list[tuple[int, str]] = []
    for ln in lines:
        lv = _level(ln, stack)
        while stack and stack[-1][0] >= lv:
            stack.pop()
        out.append(([s[1] for s in stack], ln))
        if ln.rstrip().endswith(":"):
            stack.append((lv, ln))
    return out


# ------------------------------------------------------------------------------------------------ figures

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "fifteen": 15, "twenty": 20, "twenty-five": 25, "fifty": 50}
NUM = r"\d+(?:\.\d+)?|" + "|".join(sorted(WORDS, key=len, reverse=True))
AMOUNT = rf"(?:\$\s?(?P<dollars>\d[\d,]*(?:\.\d+)?)|(?P<cents>{NUM})(?P<half> and one-half)? cents?)"
FEE_FIG = re.compile(rf"{AMOUNT} (?:per|for each|for every|an?|each) (?P<unit>acre-foot|acre foot|thousand gallons|1,000 gallons)", re.I)
TAX_FIG = re.compile(rf"{AMOUNT} (?:on|for|per) (?:each |the )?\$100\b", re.I)
RELATIVE = re.compile(r"(?P<pct>\d+) percent of the (?P<what>[a-z][a-z ]*?(?:rate|fee)) (?:charged|imposed|set) by "
                      r"(?P<by>(?:the )?[A-Z][A-Za-z]*(?: (?:[A-Z][A-Za-z]*|of))*)")
ESCALATOR = re.compile(r"increased at a cumulative rate not to exceed (?P<p>\d+|" + "|".join(WORDS) + r") percent (?:per|for each|a|each) year", re.I)


def _amount(m: re.Match) -> float:
    if m.group("dollars"):
        return float(m.group("dollars").replace(",", ""))
    c = m.group("cents").lower()
    v = float(WORDS[c]) if c in WORDS else float(c)
    if m.group("half"):
        v += 0.5
    return round(v / 100, 6)


def _use(span: str) -> str | None:
    """The use a fee figure is for, from the words that follow it (or the lines above it)."""
    if re.search(r"other than (?:an? )?agricultur|nonagricultur|non-agricultur|any other purpose|other purposes|another purpose", span, re.I):
        return "other than agricultural"
    if re.search(r"agricultur|irrigat", span, re.I):
        return "agricultural"
    if re.search(r"\bany purpose\b|\ball purposes\b", span, re.I):
        return "any purpose"
    return None


def fee_figures(line: str, context: str) -> list[dict]:
    ms = list(FEE_FIG.finditer(line))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(line)
        after = line[m.end():end]
        use = _use(after) or _use(line[:m.start()]) or _use(context)
        unit = "acre-foot" if m.group("unit").lower().startswith("acre") else "1,000 gallons"
        out.append({"phrase": m.group(0), "dollars": _amount(m), "per": unit, "use": use,
                    "for": squash(re.split(r";|, or\b|\bor$", after.strip())[0]).rstrip(".,; ") or None})
    return out


def tax_figures(line: str) -> list[dict]:
    """Each rate on $100 of valuation; "additional" where the line adds it to another rate ("an additional five cents")."""
    return [{"phrase": m.group(0), "dollars_per_100": _amount(m),
             "additional": bool(re.search(r"\badditional\s*$", line[max(0, m.start() - 16):m.start()]))}
            for m in TAX_FIG.finditer(line)]


# ---------------------------------------------------------------------------------------------- the provisions

TERRITORY_HEAD = re.compile(r"^(?:INITIAL )?DISTRICT TERRITORY$|^(?:DISTRICT )?BOUNDARIES$|^TERRITORY$"
                            r"|^EXPANSION OF DISTRICT (?:BOUNDARIES|TERRITORY)$")
CUT = re.compile(r"\bunless\b|\bexcept\b|\bexcluding\b|\bother than\b|, as that territory\b|\bas that territory\b")
COUNTIES_LIST = re.compile(r"((?:[A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)?)(?:(?:,| and|, and) (?:[A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)?))+),? Counties\b")
COUNTY_ONE = re.compile(r"\b((?:Mc|De)?[A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)?) County(?! [A-Z])")


def counties_named(sentence: str) -> list[str]:
    """The roster counties a territory sentence names, in its order; a county named only as part of another body's name
    ("Glasscock County Underground Water Conservation District") is not one."""
    found: list[str] = []
    roster = {c.lower(): c for c in ROSTER}

    def add(name: str):
        n = name.strip()
        for cand in (n, n.split(" ", 1)[-1]):           # "the Liberty" → "Liberty"; "of Kerr" never reaches here
            c = roster.get(cand.lower())
            if c:
                if c not in found:
                    found.append(c)
                return
    for m in COUNTIES_LIST.finditer(sentence):
        for part in re.split(r",\s*(?:and\s+)?|\s+and\s+", m.group(1)):
            add(part)
    for m in COUNTY_ONE.finditer(sentence):
        add(m.group(1))
    return found


def territory(secs: list[dict]) -> list[dict]:
    out = []
    for s in secs:
        if not TERRITORY_HEAD.match(s["heading"]):
            continue
        first = s["lines"][0] if s["lines"] else ""
        lead = CUT.split(first, maxsplit=1)[0]
        named = counties_named(lead)
        by_ref = bool(re.search(r"described by (?:Section|the Texas Water Commission|the order|an order)|metes and bounds|field notes", lead))
        out.append({"section": s["section"], "heading": s["heading"], "lines": s["lines"],
                    "expands": s["heading"].startswith("EXPANSION"),
                    "counties": named or None, "described_by_reference": by_ref and not named})
    return out


def _prov(kind: str, s: dict, lines: list[str], **kw) -> dict:
    return {"kind": kind, "section": s["section"], "heading": s["heading"], "lines": lines, **kw}


TRADE = re.compile(r"\bmay not:?\s*(?:\([0-9A-Za-z]+\)\s*)?(?:contract to or take an action to supply"
                   r"|enter into (?:a|any) contract or engage in (?:an|any) action to (?:supply|purchase|sell)"
                   r"|purchase, sell|sell|distribute|supply|purchase|produce groundwater for the purpose of sale)\b", re.I)
EXPORT = re.compile(r"\bexport|\btransport\w*\b[^.;]{0,80}\b(?:outside|out of)\b|for use outside (?:of )?the (?:district|boundaries)"
                    r"|transferred out of|\btransfer\w*\b[^.;]{0,60}\boutside", re.I)
NO_TAX = re.compile(r"\bmay not (?:impose|levy|assess) (?:an |any )?(?:ad valorem )?tax(?:es)?(?: in the district)?\s*\.?\s*$"
                    r"|may not:?\s*(?:\(\d+\)\s*)?impose a tax of any type|(?:does not have|may not)\b(?:[^.]|\.(?=\d))*\brelating to taxes", re.I)
OIL = re.compile(r"\boil\b|\bgas wells?\b|hydrocarbon|drilling rig|\bmines?\b|\bmining\b|lignite|injection wells?\b|salt dome", re.I)


def _eminent(s: dict) -> dict | None:
    """The section's eminent domain lines, and whether they grant the power, limit it or bar it outright."""
    rel = [(lead, ln) for lead, ln in clauses(s["lines"]) if re.search(r"eminent domain|condemnation|36\.105", ln, re.I)]
    if not rel:
        return None
    bar = limit = grant = False
    for lead, ln in rel:
        e = " ".join(lead + [ln])
        neg = re.search(r"\bmay not\b|\bdoes not have\b", e, re.I)
        qualified = re.search(r"eminent domain (?:for|under|to acquire|outside)\b|for the condemnation of", e, re.I)
        if neg and not qualified:
            bar = True
        elif neg:
            limit = True
        elif re.search(r"\b(?:may|shall|must)\b|\bincluding\b|\bby:", e, re.I):
            grant = True
    power = ("none" if bar and not grant else "limited" if limit or (bar and grant) else "granted" if grant else None)
    lines: list[str] = []
    for lead, ln in rel:
        for x in lead + [ln]:
            if x not in lines:
                lines.append(x)
    return _prov("eminent_domain", s, lines, power=power)


def provisions(secs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for s in secs:
        head = s["heading"]
        body = " ".join(s["lines"])
        rrc = bool(re.search(r"railroad commission", head + " " + body, re.I))
        # kinds read over the whole section
        if rrc and re.search(r"appear before the Railroad Commission", body, re.I):
            out.append(_prov("rrc_injection_standing", s, [ln for ln in s["lines"] if re.search(r"Railroad Commission", ln, re.I)]))
        if rrc and re.search(r"permit issued by the railroad commission|jurisdiction of the railroad commission|railroad commission permit", body, re.I):
            out.append(_prov("rrc_permitted_wells", s, list(s["lines"])))
        if re.search(r"eminent domain", head + " " + body, re.I):
            p = _eminent(s)
            if p:
                out.append(p)
        # kinds read line by line, each list item with the lines that introduce it
        for lead, ln in clauses(s["lines"]):
            e = " ".join(lead + [ln])
            lines = lead + [ln]
            tf = tax_figures(ln)
            if tf and re.search(r"\btax", e, re.I) and not re.search(r"\bballot\b|\bproposition\b", e, re.I):
                pays = [x for x, rx in (("maintenance and operations", r"maint|operat|administrative"),
                                        ("bonds and notes", r"\bbonds?\b|\bnotes\b")) if re.search(rx, e, re.I)]
                out.append(_prov("tax_limit", s, lines, figures=tf, pays_for=pays,
                                 voter_approval=bool(re.search(r"\bvoters?\b|\belection\b", e, re.I))))
            elif not tf and NO_TAX.search(e):
                out.append(_prov("no_tax", s, lines))
            ff = fee_figures(ln, " ".join(lead))
            rel = RELATIVE.search(ln)
            esc = ESCALATOR.search(ln)
            if re.search(r"\bfees?\b|surcharge", e, re.I) and (ff or rel or esc):
                p = _prov("fee_limit", s, lines, export=bool(re.search(r"export|transport|transfer", e, re.I)))
                if ff:
                    p["figures"] = ff
                if rel:
                    p["relative"] = {"percent": int(rel.group("pct")), "of": rel.group("what"), "by": rel.group("by")}
                if esc:
                    w = esc.group("p").lower()
                    p["escalator_percent_a_year"] = WORDS[w] if w in WORDS else int(w)
                out.append(p)
            elif EXPORT.search(ln) and not rrc and not TRADE.search(e):
                out.append(_prov("export", s, lines))
            if TRADE.search(e) and re.search(r"water", ln, re.I):
                out.append(_prov("no_water_trade", s, lines))
            if OIL.search(ln) and not rrc:
                out.append(_prov("oil_gas_mining", s, lines))
    return out


# ---------------------------------------------------------------------------------------------- the store


def build(note: dict, raw: str = RAW, directory: str = DIRECTORY) -> dict:
    names, order = directory_names(directory)
    chapters: dict[str, dict] = {}
    owner: dict[str, str] = {}
    for num, c in sorted(note["chapters"].items(), key=lambda kv: chapter_order(kv[0])):
        with open(os.path.join(raw, c["file"]), encoding="utf-8-sig", errors="strict") as fh:
            page = fh.read()
        n2, page_t = page_title(page)
        # the page's <title> can lose the space where the chapter's heading wraps (8802's "AQUIFERCONSERVATION"), so the
        # two are compared by their letters and digits and the table of contents' spelling is kept
        if n2 != num or key(page_t) != key(c["title"]):
            raise ValueError(f"chapter {num}: the page is titled {n2} {page_t!r}, the table of contents {c['title']!r}")
        title = squash(c["title"])
        secs = sections(page, num)
        who = names.get(key(title))
        if who:
            if who in owner:
                raise ValueError(f"{who}: two chapters ({owner[who]}, {num}) bear its name")
            owner[who] = num
        chapters[num] = {
            "title": title, "headings": c["headings"], "url": c["url"], "sha256": c["sha256"], "bytes": c["bytes"],
            "last_modified": c["last_modified"], "authority": who,
            "acts": acts(secs),
            "sections": [[s["section"], s["heading"]] for s in secs],
            "territory": territory(secs),
            "provisions": provisions(secs),
        }
    districts = {name: {"chapter": owner.get(name)} for name in order}
    kinds = {k: sum(1 for ch in chapters.values() if any(p["kind"] == k for p in ch["provisions"])) for k in KINDS}
    lms = sorted(c["last_modified"] for c in note["chapters"].values() if c.get("last_modified"))
    meta = {
        "version": VERSION, "built": _dt.date.today().isoformat(), "retrieved": note["read_at"][:10], "read_at": note["read_at"],
        "published": lms[-1] if lms else None,
        "source": f"Texas Legislative Council, Texas Constitution and Statutes: the {CODE}, {TITLE_6.title()}, "
                  f"{SUBTITLE_H.title()}, and any other chapter named for a groundwater authority",
        "site": SITE, "toc_url": note["toc_url"], "chapter_url": RESOURCES + "/SD/htm/SD.{chapter}.htm",
        "code_chapters": note["code_chapters"], "subtitle_h_chapters": note["subtitle_h_chapters"],
        "chapters": len(chapters),
        "chapters_outside_subtitle_h": sorted((n for n, c in chapters.items() if not c["headings"].endswith(SUBTITLE_H)), key=chapter_order),
        "last_modified_range": [lms[0], lms[-1]] if lms else None,
        "directory_authorities": len(order),
        "authorities_with_chapter": sum(1 for v in districts.values() if v["chapter"]),
        "authorities_without_chapter": [n for n, v in districts.items() if not v["chapter"]],
        "chapters_without_authority": {n: c["title"] for n, c in chapters.items() if not c["authority"]},
        "chapters_with_kind": kinds,
        "kinds": list(KINDS),
        "method": "each chapter's sections as the code prints them; a provision is the exact lines it stands on, a list "
                  "item read with the colon-ended lines that introduce it; a figure is parsed only where its whole phrase "
                  "is the code's. See build_district_enabling_laws.py.",
        "not": "the codified chapter when read: not the session law, not the district's rules, and not a fee or tax the "
               "district charges (a limit is the most the Legislature allows). Chapter 36 of the Water Code applies beside "
               "every chapter; a chapter's silence is not read as anything.",
    }
    return {"meta": meta, "districts": districts, "chapters": chapters}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the chapters already held under the raw folder")
    ap.add_argument("--raw", default=RAW, help="the folder the chapters are kept in (default data/water/raw/enabling_laws)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    try:
        note = held(a.raw) if a.no_download else fetch(a.raw)
        store = build(note, a.raw)
    except (ValueError, netrule.Refused, RuntimeError) as e:
        raise SystemExit(f"FAILED: {e}; nothing is written")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out + ".part", "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(a.out + ".part", a.out)
    m = store["meta"]
    print(f"{os.path.relpath(a.out, ROOT)}: {m['chapters']} chapters ({m['subtitle_h_chapters']} in Subtitle H, "
          f"{len(m['chapters_outside_subtitle_h'])} elsewhere); {m['authorities_with_chapter']} of {m['directory_authorities']} "
          f"authorities have one; chapters last modified {m['last_modified_range'][0]} to {m['last_modified_range'][1]}; "
          + ", ".join(f"{k} {v}" for k, v in m["chapters_with_kind"].items()))


if __name__ == "__main__":
    main()
