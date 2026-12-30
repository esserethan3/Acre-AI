#!/usr/bin/env python3
"""check_county_sources: is the document that a county's rules were read from still the one the county publishes?

    python3 platform/bulk/check_county_sources.py --due 60           # ask for the documents of every blocking rule that
                                                                     # lapses within 60 days, and keep the answers
    python3 platform/bulk/check_county_sources.py --only "Bell County"         # ... or one publisher's
    python3 platform/bulk/check_county_sources.py --list             # what a person has to open (asks nothing)
    python3 platform/bulk/check_county_sources.py --page "Bell County" URL     # a page on which it lists its rules
    python3 platform/bulk/check_county_sources.py --settle "Bell County" URL "read: it sets no lot size"  # looked at

WHY. Every cited fact in county_rules.yaml lapses, 180 days after it was read unless it says otherwise, and a county
with a lapsed blocking fact has no lot count (docs/spec-freshness.md). That is meant: a rule nobody has looked at for
half a year may have been amended. But most have not, and nobody reads 180 documents again every half year. This asks
for each of them and says whether what comes back is what was read.

WHAT CONFIRMS A READING. Two things, found on the same day:

  the document   comes back with the very bytes that were read: its sha256 is one that the facts' notes name, or that of
                 the copy in sources/, or that of the file which the passages in sources/ are cut from. A page may offer
                 it at a new address by now. A web page is put together anew at every request, so there every passage
                 on file has to stand in its text, word for word;
  the pages      on which its publisher lists the rules answer too, list it, and list no other document of rules that
                 nobody has looked at. That an old address still serves its file says nothing by itself: an amended
                 edition is mostly put beside the old one, under an address of its own.

A document is looked at once it was read into the record, or once a person settled it (--settle) with the reason why it
does not touch what is on file: it sets no lot size, it is a draft, it is older than the edition on file. The reason is
kept with the sum of the file, so that a changed file asks for a new look. A document of rules that this program may
not open is never settled: it could change and nobody would hear of it.

The State's codes are on no such page: what the legislature prints is the code in force, and its words are enough. Its
site shows them by a program, so they are asked for where that program gets them (words_at).
Whatever else comes back confirms nothing, is told in words, and is for a person. This never touches a figure.

WHERE IT GOES. data/crawl/county_rule_checks.json, by publisher (a county, or the host of a groundwater district, a
river authority): its pages; its documents, each with what it last answered, the hash of that, and `confirmed`, the last
day on which both things held; and what stood in the way at the last look. A later look that fails leaves that day as
it is. landspec.load hands the day to the facts that rest on the document, and landspec.age_days counts from it where
it is later than the fact's own `as_of`, which stays the day on which somebody read the words.

HOW IT ASKS. One request for a page or a document, three seconds apart on one host. Each site's robots.txt is asked
first and kept, and a host or an address that refused a reader of this repository is not asked again (refusalrecord.py).
A site that tries out the reader's browser before it shows a page has refused too (is_check).
"""
from __future__ import annotations

import argparse
import concurrent.futures as _cf
import datetime as _dt
import glob
import hashlib
import html as _html
import json
import os
import re
import sys
import time
import urllib.parse as _urlp
from typing import Any, Callable

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _p in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import landspec  # noqa: E402
import refusalrecord  # noqa: E402
import robotsrule  # noqa: E402
import storeio  # noqa: E402

UA = "Mozilla/5.0 (compatible; records-reader)"
ROBOT_NAMES = ("records-reader", "python-requests")
STORE = landspec.CHECKS
STATE = "The State's codes"
MAX_MB = 150
PAUSE_S = 3.0
NO_FILE = "a web page came in the document's place"      # a viewer, or a page that says what went wrong
META = {
    "what": ("the last answer of every document that a county's blocking rules were read from, and what stood on the "
             "pages that list them (platform/bulk/check_county_sources.py)"),
    "confirmed": ("the last day on which the document was the one that was read and its publisher's pages listed it "
                  "and no document of rules that nobody has looked at; landspec counts a fact's age from it"),
    "settled": ("a listed document that somebody looked at: the day, what it answered then, and why it does not stand "
                "in the way"),
}

# A county's document of rules on lots, told by its title and file name (is_rules): SURELY one by a word for rules
# beside a word for subdivisions, lots or septic systems, be it in the title of a hearing on them; MAYBE one by weaker
# words, where nothing says that it is ANOTHER kind of paper; and never where it is a FORM. Tried on 24,000 links of the
# pages of 97 counties on 2026-12-29. Rules for rental communities and vehicle parks set no lot and are left out.
_SAYS = (r"(?:regulat\w*|regs?|rules?|by.?laws?|orders?|ordinances?|standards?|manual|guidelines?|criteria|"
         r"requirements?|resolution)")
_LOTS = r"(?:sub.?div\w*|plats?|platting|lot sizes?|minimum lot|on.?site|ossfs?|oss|septic|sewage)"
SURELY = re.compile(
    rf"\b{_LOTS}\b.{{0,60}}\b{_SAYS}\b|\b{_SAYS}\b.{{0,60}}\b{_LOTS}\b|"
    r"sub.?div.{0,60}(?:amendment|addend)|(?:amendment|addend).{0,60}sub.?div", re.I)
MAYBE = re.compile(
    rf"sub.?div|land development|\b(?:development|zoning|engineering|design|infrastructure)\b.{{0,40}}\b{_SAYS}\b|"
    r"\b(?:regulations?|rules|guidelines?)\b.{0,40}\b(?:development|zoning|design)\b|requirements and regulations|"
    r"\b(?:new|revised|updated|current|adopted|approved|county) regulations\b", re.I)
FORM = re.compile(
    r"applicat|check.?list|\bfees?\b|agenda|minutes|affidavit|variance|exception|\bbids?\b|\brf[pq]\b|installer|"
    r"provider|list of|request|complaint|brochure|\bfaqs?\b|\bq a\b|foreclosure|discharge|hunting|traffic|sample|"
    r"lien ?holder|calendar|technical info|report form|inspection|maintenance|contract|flow ?chart|how to|cattle guard|"
    r"\bnof\b|trustee", re.I)
ANOTHER = re.compile(
    r"public (?:hearing|notice)|notice of|budget|\bmap\b|audit|workshop|phase|\bhoa\b|\bbond\b|report|\blots?[- ]?\d|"
    r"block[- ]?\d|\btracts? \d|award|revis\w* sub\w* plat|cancel|estates|\bccp\b|grant\b|flood|solid waste|drainage|"
    r"economic|community development|abatement|buyout|reinvestment|road (?:use|sign)|court (?:rules|order)|"
    r"rules of procedure|procedure[- ,]+(?:and )?(?:conduct|decorum)|\bmhrc\b|"
    r"personnel|section \d+ ?final|\brv\b|recreational|manufactured|mobile home|rental|sign (?:standard|ordin)|storm|"
    r"\bswq\b|fair housing|preliminary plat|final plat|replat|cdbg|tceq|development permit|industrial", re.I)
RULEBOOK = re.compile(r"\brules?\b|regulations?|\border\b", re.I)      # a groundwater district, a river authority
FILE = re.compile(
    r"/upload/|\.(?:pdf|docx?|rtf)(?:$|\?)|documentcenter/(?:home/)?view/|showdocument|/media/\d+|page/open/|"
    r"showpublisheddocument|egov/documents|[?&]upf=dl|/docview\.aspx", re.I)
CODES = re.compile(r"//(?:statutes\.capitol\.texas\.gov|texreg\.sos\.state\.tx\.us|www\.law\.cornell\.edu)/")
_STATUTE = re.compile(r"https://statutes\.capitol\.texas\.gov/Docs/(\w+/htm/[\w.]+\.htm)$")
_CHECK = re.compile(r"checking your browser|request is being verified|verif\w+ (?:that )?you are (?:a )?human", re.I)
_LINK = re.compile(r'(?is)<a\b[^>]*?href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>')
_BASE = re.compile(r'(?is)<base\b[^>]*?href\s*=\s*["\']([^"\']+)["\']')
_WEB = re.compile(rb"(?is)<!doctype html|<html\b|<head\b|<body\b")
_EVEN = str.maketrans({"\u201c": '"', "\u201d": '"', "\u2019": "'", "\u2018": "'", "\u2013": "-", "\u2014": "-",
                       "\u2010": "-", "\u2011": "-", "\u00ad": ""})

Answer = dict[str, Any]                     # said: "read", or why not; where read: data, and at (the last address)
Rows = list[tuple[str, str, dict]]          # (county, path, provenance) of the facts that rest on one address


def _today() -> str:
    return _dt.date.today().isoformat()


def file_name(address: str) -> str:
    """The file name of an address in plain words."""
    last = _urlp.unquote(_urlp.unquote(_urlp.urlsplit(address).path.rsplit("/", 1)[-1]))
    return re.sub(r"[^a-z0-9]+", " ", last.lower()).strip()


def place(address: str) -> tuple[str, str, str]:
    """An address without what two spellings of it differ in: the scheme, www., and %20 for a blank."""
    p = _urlp.urlsplit(_html.unescape(address))
    return p.netloc.lower().removeprefix("www."), _urlp.unquote(_urlp.unquote(p.path)).rstrip("/"), p.query


def words_at(address: str) -> str:
    """Where the words of a State code lie: the file that the legislature's own page of it loads."""
    return _STATUTE.sub(r"https://tcss.legis.texas.gov/resources/\1", address)


def is_rules(title: str, address: str, county: bool = True) -> bool:
    """Is what a page lists under this title and address a document of rules? `county`: of a county's on lots; else of
    a groundwater district or a river authority, whose rulebook is called no more than its rules."""
    named = f"{title} {file_name(address)}".replace("olitical subdivision", "olitical body")
    if not FILE.search(address) or FORM.search(named):
        return False
    if not county:
        return bool(RULEBOOK.search(named))
    return bool(SURELY.search(named) or MAYBE.search(named) and not ANOTHER.search(named))


def links(data: bytes, at: str) -> dict[tuple, tuple[str, str]]:
    """{place: (address, title)} of everything a page links to."""
    text = data.decode("utf-8", "replace")
    m = _BASE.search(text)
    base = _urlp.urljoin(at, _html.unescape(m[1])) if m else at
    out: dict[tuple, tuple[str, str]] = {}
    for link in _LINK.finditer(text):
        title = " ".join(_html.unescape(re.sub(r"<[^>]+>", " ", link[2])).split())
        try:
            address = _urlp.urljoin(base, _html.unescape(link[1]).strip()).split("#")[0]
            out.setdefault(place(address), (address, title))
        except ValueError:
            continue
    return out


def is_page(data: bytes) -> bool:
    """Is this a web page, and no file: a page that says what went wrong, or one that shows a document in a window?"""
    return bool(_WEB.search(data[:2048]))


def is_check(data: bytes) -> bool:
    """Is this a page that tries out the reader's browser before it shows what was asked for?"""
    return is_page(data) and len(data) < 60_000 and bool(_CHECK.search(page_words(data)))


def bare(text: str) -> str:
    """A text's letters without its blanks, its quotation marks and dashes made even."""
    return re.sub(r"\s+", "", text.translate(_EVEN)).lower()


def page_words(data: bytes) -> str:
    """The words of a web page."""
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", data.decode("utf-8", "replace"))
    return _html.unescape(re.sub(r"<[^>]+>", " ", t))


# ---------------------------------------------------------------- what was read
class Read:
    """What the repository holds of the documents that were read: every sum it names, and the passages cut from them."""

    def __init__(self, root: str = ROOT):
        self.cut: list[dict] = []
        with open(os.path.join(root, "county_rules.yaml"), encoding="utf-8") as fh:
            text = fh.read()
        # What a county's list of open questions names, and nothing else does, is a document that waits for a person: a
        # scan, a newer book. The record knows of it, and nobody has read it.
        said, asks = [], []
        for part in re.split(r"(?m)^(?=  completeness:|  [a-z_\d]+:|- fips: )", text):
            (asks if part.startswith("  completeness:") else said).append(part)
        self.sums = set(re.findall(r"\b[0-9a-f]{64}\b", "".join(said)))
        self.unread = set(re.findall(r"\b[0-9a-f]{64}\b", "".join(asks)))
        # {county: the sums that its record names}
        self.named = {m[1]: set(re.findall(r"\b[0-9a-f]{64}\b", m[0]))
                      for m in re.finditer(r"(?ms)^- fips: .*?^  name: ([^\n]+?) *$.*?(?=^- fips: |\Z)", text)}
        self.copies: dict[str, str] = {}
        for folder, _in, names in os.walk(os.path.join(root, "sources")):
            for path in (os.path.join(folder, n) for n in names if not n.endswith(".txt")):
                with open(path, "rb") as fh:
                    self.copies[os.path.relpath(path, root)] = hashlib.sha256(fh.read()).hexdigest()
        for path in sorted(glob.glob(os.path.join(root, "sources", "*", "*.excerpt.txt"))):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            start = re.search(r"(?m)^(?:---- page |Sec\. \d|\([a-z\d][-\d]*\) )", text)
            head, body = (text[:start.start()], text[start.start():]) if start else (text, "")
            parts = re.split(r"(?m)^---- page .*$|^\s*\[(?:…|\.\.\.)\]\s*$|^\s*$", body)
            self.cut.append({"file": os.path.relpath(path, root),
                             "served": {place(u.rstrip(").,;")) for u in re.findall(r"https?://[^\s)]+", head)},
                             "sums": set(re.findall(r"(?m)^sha256:\s+([0-9a-f]{64})", head)),
                             "passages": [bare(p) for p in parts if len(bare(p)) > 20]})
        self.sums |= set(self.copies.values()) | {s for e in self.cut for s in e["sums"]}
        self.unread -= self.sums

    def of(self, address: str, rows: Rows) -> tuple[set[str], bool]:
        """Every sum under which the document at an address was read, and whether they are its own: those that the notes
        of its facts name, of the copies that they name, and of the file that the passages on file are cut from. Where
        they name none, those of all copies in the folder of the county (or of the districts) and all that its record
        names elsewhere: enough to know the file again at its own address, or under its own name, and no further."""
        out: set[str] = {s for e in self.cut if place(address) in e["served"] for s in e["sums"]}
        for _county, _path, prov in rows:
            note = str(prov.get("note") or "")
            out |= set(re.findall(r"\b[0-9a-f]{64}\b", note)) | {s for f, s in self.copies.items() if f in note}
        if out:
            return out, True
        counties = {c for c, _p, _v in rows}
        folders = {re.sub(r"[^a-z]", "", c.lower()) for c in counties} | {"districts"}
        return ({s for f, s in self.copies.items() if re.sub(r"[^a-z]", "", f.split(os.sep)[1]) in folders}
                | {s for c in counties for s in self.named.get(c, ())}), False

    def passages(self, address: str) -> list[str]:
        return [p for e in self.cut if place(address) in e["served"] for p in e["passages"]]


def blocking(spec: dict) -> dict[str, Rows]:
    """{address: rows} of every verified blocking rule. A live condition (today's drought stage) is a reading and no
    rule, and a fact without an address has no document to ask for."""
    out: dict[str, Rows] = {}
    for county in spec.get("counties") or []:
        for path, prov in landspec.walk_provenance(county):
            if (prov.get("severity") == "BLOCKING" and prov.get("status") == "VERIFIED" and prov.get("source_url")
                    and not landspec.is_live_condition(prov, path)):
                out.setdefault(prov["source_url"], []).append((county["name"], path, prov))
    return out


# ---------------------------------------------------------------- one look at one publisher
def look(who: str, entry: dict, facts: dict[str, Rows], read: Read, get: Callable[[str], Answer], day: str) -> dict:
    """The publisher's entry after a look: every page, every document of rules listed there and every document that the
    facts rest on asked for once, through `get`."""
    codes, county = who == STATE, who.endswith(" County")
    asked: dict[tuple, Answer] = {}

    def ask(address: str) -> Answer:
        if place(address) not in asked:
            a = dict(get(address))
            if a["said"] == "read":
                a["sha256"] = hashlib.sha256(a["data"]).hexdigest()
            asked[place(address)] = a
        return asked[place(address)]

    way: list[str] = [] if entry.get("pages") or codes else ["no page is on file on which it lists its rules"]
    here: set[tuple] = set()
    listed: dict[tuple, tuple[str, str]] = {}
    for page in entry.get("pages") or []:
        a = ask(page)
        if a["said"] != "read":
            way.append(f"a page that lists its rules did not answer: {page} ({a['said']})")
            continue
        for at, (address, title) in links(a["data"], a.get("at") or page).items():
            here.add(at)
            if is_rules(title, address, county):
                listed.setdefault(at, (address, title))

    # one line a document, under the spelling of its address that the facts cite: landspec looks for that one
    names = {place(a): a for a in (*(entry.get("documents") or {}), *facts)}
    old: dict[str, dict] = {}
    for address, d in (entry.get("documents") or {}).items():
        old[names[place(address)]] = {**old.get(names[place(address)], {}), **d}
    docs: dict[str, dict] = {}

    def file(address: str, a: Answer, title: str = "") -> dict:
        """The document's line in the store: what is kept of the last look, and today's answer."""
        name = names.setdefault(place(address), address)
        was = old.get(name, {})
        d = docs.setdefault(name, {k: was[k] for k in ("title", "confirmed", "settled") if k in was})
        if title:
            d["title"] = title
        d.update(asked=day, said=a["said"])
        if a["said"] == "read":
            d.update(sha256=a["sha256"], bytes=len(a["data"]))
        return d

    for at, (address, title) in listed.items():
        a = ask(address)
        if a["said"] == "read" and is_page(a["data"]):
            a = {"said": NO_FILE}
        d = file(address, a, title)
        answer = a.get("sha256") or a["said"]
        if answer in read.sums or answer == (d.get("settled") or {}).get("answer"):
            continue
        name = f"\"{title or file_name(address)}\""
        way.append(f"{name} is listed and " + (f"did not answer ({a['said']})" if a["said"] != "read" else
                                               "has changed since somebody looked at it" if d.get("settled") else
                                               "the record says that nobody has read it" if answer in read.unread else
                                               "nobody has looked at it") + f": {address}")

    held: list[dict] = []
    for address, rows in facts.items():
        a, (sums, own) = ask(words_at(address)), read.of(address, rows)
        words = read.passages(address)
        web = a["said"] == "read" and is_page(a["data"])
        page = web and not FILE.search(address)
        none = web and not page and a["sha256"] not in sums
        d = file(address, {"said": NO_FILE} if none else a)
        d["facts"] = len(rows)
        # listed under this address, or under one that hands out the very same file: a longer one with the title in
        # it, a copy on another host
        there = (codes or page or place(address) in here or place(a.get("at") or address) in here
                 or bool(a.get("sha256")) and any(ask(x).get("sha256") == a["sha256"] for x, _t in listed.values()))
        lost = [w for w in words if w not in bare(page_words(a["data"]))] if page and words else []
        if a["said"] == "read" and a["sha256"] in sums:
            d["same"] = "bytes"
        elif page and words and not lost:
            d["same"] = "words"
        else:
            now = next((x for x, _t in listed.values()
                        if ask(x).get("sha256") in sums and (own or file_name(x) == file_name(address))), None)
            if now:
                d.update(same="bytes", now_at=now)
                there = True
        if "same" not in d:
            d["why_not"] = (d["said"] if d["said"] != "read" else
                            f"{len(lost)} of its {len(words)} passages on file no longer stand there" if lost else
                            f"it is not the file that was read (now {len(a['data']):,} bytes, "
                            f"sha256 {a['sha256'][:12]})")
        elif not there:
            d["why_not"] = "no page on file lists it"
        else:
            held.append(d)
    if not way:
        for d in held:
            d["confirmed"] = day
    out = {k: v for k, v in entry.items() if k not in ("in_the_way", "documents")}
    kept = {a: d for a, d in old.items() if d.get("settled") and a not in docs}
    out.update(asked=day, in_the_way=way, documents=dict(sorted({**kept, **docs}.items())))
    return out


def settle(entry: dict, address: str, why: str, day: str) -> bool:
    """Somebody looked at a listed document, as it answered at the last look, and it does not touch what is on file. It
    no longer stands in the way of that look, and where nothing else does, what was held then is confirmed for the day
    of that look; nothing is asked again. False where there is nothing to settle: no page listed such a document, or it
    is one that this program may not open."""
    docs = entry.get("documents") or {}
    name = next((x for x in docs if place(x) == place(address)), None)
    if name is None or not (docs[name].get("sha256") or docs[name].get("said") == "HTTP 404"):
        return False
    docs[name]["settled"] = {"on": day, "answer": docs[name].get("sha256") or docs[name]["said"], "why": why}
    was = entry.get("in_the_way") or []
    way = [w for w in was if not (" is listed and " in w and place(w.rsplit(": ", 1)[-1]) == place(name))]
    entry["in_the_way"] = way
    if was and not way:
        for d in docs.values():
            if d.get("facts") and d.get("same") and not d.get("why_not"):
                d["confirmed"] = entry["asked"]
    return True


# ---------------------------------------------------------------- the asking
def reader() -> Callable[[str], Answer]:
    """A function that asks for one address politely: robots.txt first, no refused host, one request, no second try."""
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = UA
    rb = refusalrecord.for_session(s, ROBOT_NAMES, "check_county_sources", sleep=time.sleep)

    def get(address: str) -> Answer:
        if not rb.allows(address):
            return {"said": rb.why_not(address)}
        time.sleep(rb.wait(address, PAUSE_S))
        try:
            with s.get(address, timeout=180, stream=True) as r:
                to = robotsrule.barred_redirect(r)
                if to:
                    return {"said": f"it leads to {to}, and {rb.why_not(to)}"}
                if r.status_code != 200:
                    return {"said": f"HTTP {r.status_code}"}
                data = bytearray()
                for chunk in r.iter_content(1 << 18):
                    data += chunk
                    if len(data) > MAX_MB * 1e6:
                        return {"said": f"larger than {MAX_MB} MB"}
                if is_check(bytes(data)):
                    rb.checked(r.url)
                    return {"said": "a browser check came in its place, and the site is not asked again"}
                return {"said": "read", "data": bytes(data), "at": r.url}
        except Exception as exc:                  # noqa: BLE001
            return {"said": f"no answer ({type(exc).__name__})"}
    return get


def load_store(path: str = STORE) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except FileNotFoundError:
        doc = {}
    return {"meta": dict(META, **(doc.get("meta") or {})), "publishers": dict(doc.get("publishers") or {})}


def save_store(doc: dict, path: str = STORE) -> None:
    doc = {"meta": dict(doc["meta"], updated=_today()), "publishers": dict(sorted(doc["publishers"].items()))}
    storeio.write_text(path, json.dumps(doc, indent=1, ensure_ascii=False) + "\n")


def publisher(address: str, rows: Rows) -> str:
    """Whose document it is: the State's code, a county's own, or the host's where a rule of a groundwater district or
    of a river authority rests on it, or facts of more than one county do."""
    if CODES.search(address):
        return STATE
    districts = ("gcd_lot_rules", "groundwater_districts")
    if len({c for c, _p, _v in rows}) > 1 or any(p.startswith(districts) for _c, p, _v in rows):
        return place(address)[0]
    return f"{rows[0][0]} County"


def work(spec: dict, due: int | None, only: set[str]) -> dict[str, dict[str, Rows]]:
    """{publisher: {address: rows}} to look at: those named, or those with a rule that lapses within `due` days; each
    with all the rules that rest on its documents."""
    by: dict[str, dict[str, Rows]] = {}
    want = set(only)
    for address, rows in blocking(spec).items():
        who = publisher(address, rows)
        by.setdefault(who, {})[address] = rows
        left = [n for _c, _p, prov in rows if (n := landspec.days_left(prov)) is not None]
        if due is not None and left and min(left) < due:
            want.add(who)
    return {who: by[who] for who in sorted(want) if who in by}


def lanes(todo: dict[str, dict[str, Rows]], publishers: dict[str, dict]) -> list[list[str]]:
    """The publishers in groups that share no host, so that no host is asked by two readers at once."""
    out: list[tuple[set[str], list[str]]] = []
    for who, facts in todo.items():
        e = publishers.get(who) or {}
        hosts = {place(a)[0] for a in (*facts, *(e.get("pages") or []), *(e.get("documents") or {}))}
        mine, names = hosts, [who]
        rest = []
        for h, n in out:
            if h & mine:
                mine, names = mine | h, n + names
            else:
                rest.append((h, n))
        out = [*rest, (mine, names)]
    return [n for _h, n in out]


def told(who: str, e: dict) -> list[str]:
    """What a look found, in lines a person can work from."""
    docs = [(a, d) for a, d in (e.get("documents") or {}).items() if "facts" in d]
    ok = [d for _a, d in docs if d.get("confirmed") == e.get("asked")]
    on = e.get("asked") or "no day yet"
    return [f"{who}: {len(ok)} of {len(docs)} documents that its rules rest on confirmed on {on}",
            *(f"    {w}" for w in e.get("in_the_way") or []),
            *(f"    {a}: {d['why_not']}" for a, d in docs if d.get("why_not"))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--due", type=int, metavar="DAYS",
                    help="the publishers of blocking rules that lapse within DAYS days")
    ap.add_argument("--only", nargs="+", default=[], metavar="PUBLISHER", help='these alone, as "Bell County"')
    ap.add_argument("--list", action="store_true", help="what stood in the way at the last look (asks nothing)")
    ap.add_argument("--page", nargs=2, metavar=("PUBLISHER", "URL"), help="put on file a page that lists its rules")
    ap.add_argument("--settle", nargs=3, metavar=("PUBLISHER", "URL", "WHY"),
                    help="somebody looked at a listed document: why it does not touch what is on file")
    ap.add_argument("--jobs", type=int, default=4, help="hosts asked side by side (default 4)")
    a = ap.parse_args(argv)
    store = load_store()
    pubs = store["publishers"]
    if a.page:
        e = pubs.setdefault(a.page[0], {})
        e["pages"] = sorted({*(e.get("pages") or []), a.page[1]})
        save_store(store)
        return 0
    if a.settle:
        who, address, reason = a.settle
        if not settle(pubs.get(who) or {}, address, reason, _today()):
            print(f"nothing to settle: {address} is no document that a page of {who} listed at the last look, or it is "
                  f"one that this program may not open", file=sys.stderr)
            return 1
        save_store(store)
        return 0
    if a.list:
        for who, e in pubs.items():
            if e.get("in_the_way") or any(d.get("why_not") for d in (e.get("documents") or {}).values()):
                print("\n".join(told(who, e)))
        return 0
    if a.due is None and not a.only:
        ap.error("say which: --due DAYS, --only PUBLISHER, or --list")
    refusalrecord.keep()
    todo, read, day = work(landspec.load(os.path.join(ROOT, "county_rules.yaml")), a.due, set(a.only)), Read(), _today()

    def lane(names: list[str]) -> dict[str, dict]:
        get = reader()
        return {who: look(who, pubs.get(who) or {}, todo[who], read, get, day) for who in names}
    with _cf.ThreadPoolExecutor(max(1, a.jobs)) as ex:
        for done in _cf.as_completed([ex.submit(lane, names) for names in lanes(todo, pubs)]):
            pubs.update(done.result())
            save_store(store)
            print("\n".join(line for who in done.result() for line in told(who, pubs[who])), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
