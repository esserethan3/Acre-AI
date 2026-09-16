#!/usr/bin/env python3
"""Read the rules documents build_district_rule_docs.py located, and pull out
the passages that would answer each production-rule question →
data/water/district_rule_passages.json.

What. build_district_rule_docs.py finds, for each groundwater authority, the
document its own site calls its rules. This reads them: one download at a
time with a pause, into data/water/raw/district_rules/ (gitignored, never in
git), converted with pdftotext -layout, then scanned for the passages a
production rule lives in — a per-acre production cap, well spacing and tract
size, the exempt-well threshold, export or transport, and any moratorium.

What this is NOT. It does not decide a district's rule. Every passage it
returns is a candidate for a person to read: the same page can carry a
definition, a historical limit, an exception and the operative cap, and a
regex cannot tell them apart. Nothing reaches data/water/district_rules.yaml
from this file automatically — that store takes a quoted rule number, and the
quote has to be chosen by someone who read around it. The rule number beside
each passage is the nearest numbered heading ABOVE it in the text, which is a
good lead and not a citation: a passage inside a table or a two-column page
can sit under the wrong one.

Source: each district's own website, at the URL its own page links.

Usage:
  python3 platform/bulk/fetch_district_rules.py --build [--limit N] [--pause 1.0]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

import storeio

VERSION = "district-rule-passages-1"
UA = "Mozilla/5.0 (ACRE AI; reading the district's published rules)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS = os.path.join(ROOT, "data", "water", "district_rule_docs.json")
OUT = os.path.join(ROOT, "data", "water", "district_rule_passages.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "district_rules")
PAUSE_S = 1.0
MAX_MB = 60.0

# What each question looks like in rules prose. These find candidates; they
# never decide one.
# A per-acre quantity is the single most consequential thing in these
# documents, and districts write it four different ways: "0.7
# acre-feet/acre/year", "1 acre-foot per Contiguous Controlled Acre", "1/2
# acre-foot per surface acre", "80,000 gallons per acre per year". A pattern
# that wants the number touching the word "acre" finds a third of them: the
# first scan here reported 6 documents with a per-acre figure where 20 have
# one, because a fraction, a spelled-out number, or an adjective between
# "per" and "acre" all defeated it.
_NUM = r"(?:\d[\d,]*(?:\.\d+)?(?:\s*/\s*\d+)?|one|two|three|half|one-half|one-quarter|quarter)"
_UNIT = r"(?:acre[-\s]?(?:feet|foot)|gallons?|af)\b"
PER_ACRE = re.compile(_NUM + r"\s*" + _UNIT + r"(?:[^.\n]{0,25}?(?:per|/|each)\s+(?:\w+[-\s]+){0,3}acre"
                      r"|\s*/\s*acre)", re.I)

TOPICS: dict[str, re.Pattern] = {
    "per_acre_quantity": PER_ACRE,
    "production_limit": re.compile(
        r"(acre[- ]?feet?\s+per\s+(contiguous\s+)?acre|acre[- ]?foot\s*/\s*acre|gallons\s+per\s+"
        r"(surface\s+|contiguous\s+)?acre|allowable\s+production|maximum\s+(annual\s+)?production|"
        r"production\s+limit|annual\s+allowable)", re.I),
    "spacing_and_tract": re.compile(
        r"(spacing|minimum\s+(lot|tract)|contiguous\s+acre(s|age)?\s+required|feet\s+from\s+(the\s+)?"
        r"(property|tract)\s+line|distance\s+between\s+wells)", re.I),
    "exempt_well": re.compile(
        r"(25,?000\s+gallons|17\.5\s+gallons\s+per\s+minute|17\.5\s*gpm|exempt\s+well|"
        r"domestic\s+and\s+livestock)", re.I),
    "export": re.compile(
        r"(export|transport\w*\s+(of\s+)?groundwater|outside\s+the\s+(boundaries\s+of\s+the\s+)?district)", re.I),
    "moratorium": re.compile(r"(moratorium|temporar\w+\s+suspend|cease\s+accepting\s+applications)", re.I),
    "adopted": re.compile(r"(adopted|amended|effective)\s+(on\s+)?\w+\s+\d{1,2},?\s+\d{4}", re.I),
}
RULE_NO = re.compile(r"^\s*(?:RULE|SECTION|Rule|Section)?\s*(\d{1,2}[.\-]\d{1,2}(?:[.\-]\d{1,2})?|\d{1,2})\s*[.:\-\u2014)]?\s+\S",
                     re.M)
WS = re.compile(r"\s+")
# A run of dots is a table-of-contents leader. Those pages match every topic
# and answer none of them.
TOC = re.compile(r"\.{5,}")
# A rules document defines its terms before it uses them, so the first match
# for any topic is usually a definition. A definition can still carry the
# operative cap — Panhandle GCD's per-acre limit lives in one — so these are
# flagged and ranked down, never dropped.
DEFN = re.compile("[\u201c\"][^\u201d\"]{2,60}[\u201d\"]\\s*[-\u2013\u2014]\\s")
NUMBER = re.compile(r"\d")
# A document can call itself rules and still not be the district's rules.
# Calhoun County GCD's site posts "2026 Proposed Rules of the District —
# Suggested Revisions", whose first page is one commenter's redlines on a
# draft. Its per-acre figures are a proposal, not a rule, and encoding one
# would record an outside suggestion as the district's law. Nothing flagged
# here may be encoded.
DRAFT = re.compile(r"\b(proposed\s+rules?|draft\s+rules?|redline|suggested\s+revisions?|"
                   r"for\s+discussion|not\s+yet\s+adopted|comments?\s+and\s+recommendations?)\b", re.I)


def draft_marks(text: str, link_text: str, url: str, limit: int = 6) -> list[str]:
    """Distinct phrases saying this document is a draft.

    Only the link that named it, its URL and its first page are searched. An
    adopted set of rules routinely describes the PROCEDURE for proposing rules
    — notice of proposed rules, hearings on them — so scanning the body flags
    almost everything and says nothing: the first version of this check
    flagged 42 of 50 documents. What marked Calhoun County's was its own
    title and the link to it, and that is where the claim lives.

    An empty list is not proof of adoption. It means nothing in the title or
    the link says otherwise.
    """
    first_page = text.split("\f")[0] if text else ""
    seen: list[str] = []
    for hay in (link_text or "", url or "", first_page):
        for m in DRAFT.finditer(hay):
            v = WS.sub(" ", m.group(0)).strip().lower()
            if v not in seen:
                seen.append(v)
            if len(seen) >= limit:
                return seen
    return seen


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:70]


def fetch(url: str, path: str, pause: float) -> tuple[bool, str]:
    """Download once. Returns (have_it, note). A refusal is recorded, not retried past."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True, "already on disk"
    import requests
    try:
        time.sleep(pause)
        r = requests.get(url, headers={"User-Agent": UA}, timeout=180, stream=True)
    except Exception as exc:                                       # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"[:160]
    if r.status_code != 200:
        return False, f"the site answered HTTP {r.status_code}"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = 0
    with open(path + ".part", "wb") as out:
        for chunk in r.iter_content(1 << 18):
            n += len(chunk)
            if n > MAX_MB * 1e6:
                out.close()
                os.remove(path + ".part")
                return False, f"larger than the {MAX_MB:.0f} MB this pass will take"
            out.write(chunk)
    os.replace(path + ".part", path)
    return True, f"{n:,} bytes"


def to_text(pdf: str) -> tuple[str | None, str]:
    with open(pdf, "rb") as fh:
        magic = fh.read(5)
    if magic != b"%PDF-":
        return None, "the file downloaded is not a PDF"
    if not shutil.which("pdftotext"):
        return None, "pdftotext is not installed"
    txt = pdf.rsplit(".", 1)[0] + ".txt"
    if not os.path.exists(txt):
        r = subprocess.run(["pdftotext", "-layout", pdf, txt], capture_output=True, timeout=600)
        if r.returncode != 0:
            return None, f"pdftotext exited {r.returncode}"
    with open(txt, encoding="utf-8", errors="replace") as fh:
        return fh.read(), "read"


def rule_above(text: str, at: int) -> str | None:
    """The nearest numbered heading above this offset — a lead, not a citation."""
    last = None
    for m in RULE_NO.finditer(text, 0, at):
        last = m.group(1)
    return last


def _rank(topic: str, quote: str, around: str) -> tuple[int, bool, bool]:
    """Lower sorts first. Front matter last, and for a cap a figure beats prose.

    `around` spans both sides of the match, not just the text before it: a
    topic word often falls inside the defined term itself — "Maximum
    Production Capacity" - the maximum production capacity of a well — where
    nothing has closed yet at the point the word matched.
    """
    toc = bool(TOC.search(quote))
    defn = bool(DEFN.search(around))
    score = 0
    if toc:
        score += 100                    # a contents line answers nothing
    if defn:
        score += 10                     # a definition might still hold the cap
    if topic == "production_limit" and not NUMBER.search(quote):
        score += 5                      # a cap with no figure in sight
    return score, toc, defn


def passages(text: str, per_topic: int = 4, width: int = 320) -> dict:
    """The best candidate passages per topic, each with its page and the rule
    number above it.

    Best, not first: a rules document opens with a table of contents and a
    definitions section, both of which match every topic and settle none. Those
    rank last rather than being dropped, because a definition is sometimes
    where the district states its cap. Two matches closer together than one
    passage width are the same passage seen twice, and only the first is kept.
    """
    pages = text.split("\f")
    starts, off = [], 0
    for pg in pages:
        starts.append(off)
        off += len(pg) + 1
    out: dict[str, list] = {}
    for topic, pat in TOPICS.items():
        hits, last_at = [], -10 ** 9
        for m in pat.finditer(text):
            if m.start() - last_at < width:
                continue                # the same passage, matched again
            last_at = m.start()
            a = max(0, m.start() - width // 2)
            quote = WS.sub(" ", text[a:m.start() + width // 2]).strip()
            score, toc, defn = _rank(topic, quote, text[max(0, m.start() - 100):m.start() + 100])
            hits.append({"page": sum(1 for st in starts if st <= m.start()),
                         "rule_number_above": rule_above(text, m.start()),
                         "matched": WS.sub(" ", m.group(0)).strip(),
                         "in_contents": toc, "in_definitions": defn,
                         "passage": quote, "_score": score})
        if hits:
            hits.sort(key=lambda h: (h["_score"], h["page"]))
            out[topic] = [{k: v for k, v in h.items() if k != "_score"} for h in hits[:per_topic]]
    return out


def build(limit: int | None = None, pause: float = PAUSE_S, out_path: str = OUT,
          rescan: bool = False) -> dict:
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["districts"]
    held = {}
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            held = (json.load(fh).get("districts") or {})

    todo = []
    for name, rec in sorted(docs.items()):
        best = next((d for d in (rec.get("documents") or []) if d["names_itself_rules"]), None)
        if best and (rescan or name not in held):
            todo.append((name, rec, best))
    print(f"{len(todo)} districts with a rules-named document to "
          f"{'re-scan' if rescan else 'read'} ({len(held)} already read)", flush=True)

    n = 0
    for name, rec, doc in todo:
        if limit is not None and n >= limit:
            break
        n += 1
        path = os.path.join(RAW_DIR, f"{slug(name)}.pdf")
        got, note = fetch(doc["url"], path, pause)
        entry = {"document_url": doc["url"], "link_text": doc.get("link_text"),
                 "found_on": doc.get("found_on"), "counties": rec.get("counties") or [],
                 "read_on": _dt.date.today().isoformat(), "download": note}
        if not got:
            entry.update({"readable": False, "passages": {}})
        else:
            text, why = to_text(path)
            if text is None:
                entry.update({"readable": False, "reason": why, "passages": {}})
            else:
                marks = draft_marks(text, doc.get("link_text") or "", doc["url"])
                entry.update({"readable": True, "characters": len(text),
                              "pages": text.count("\f") + 1, "passages": passages(text),
                              "looks_like_a_draft": bool(marks), "draft_marks": marks})
        held[name] = entry
        p = entry.get("passages") or {}
        print(f"  {name[:50]:52} {'ok ' if entry.get('readable') else 'no '}"
              f"{entry.get('pages', 0):4} pages, topics: {','.join(sorted(p)) or '-'}"
              + ("" if entry.get("readable") else f" — {entry.get('reason') or note}"[:70]), flush=True)
        _write(held, out_path)
    return _write(held, out_path)


def _write(held: dict, out_path: str) -> dict:
    read = [k for k, v in held.items() if v.get("readable")]
    withcap = [k for k in read if "production_limit" in (held[k].get("passages") or {})]
    meta = {
        "version": VERSION, "built": _dt.date.today().isoformat(),
        "source": "each district's own rules document, at the URL its own site links",
        "index": "data/water/district_rule_docs.json",
        "documents_read": len(read), "districts": len(held),
        "with_a_production_passage": len(withcap),
        "with_a_per_acre_quantity": len([k for k in read
                                         if "per_acre_quantity" in (held[k].get("passages") or {})]),
        "looks_like_a_draft": sorted(k for k in read if held[k].get("looks_like_a_draft")),
        "a_draft_is_not_a_rule": (
            "a document can call itself rules and still be a proposal. One district's site posts a set of "
            "proposed rules carrying an outside commenter's redlines; its per-acre figures are a suggestion, "
            "not law. Any district flagged here is excluded from encoding until an adopted version is read. "
            "An empty flag is not proof of adoption — it means nothing in what was read says otherwise."),
        "a_per_acre_quantity_is_not_a_cap": (
            "the count above is of documents that state some quantity per acre anywhere in the text. Several of "
            "those are not production caps: an application threshold, a historic-use allocation, an irrigation "
            "entitlement attached to existing rights. Which one a district's figure is has to be read."),
        "unreadable": {k: (v.get("reason") or v.get("download")) for k, v in held.items()
                       if not v.get("readable")},
        "method": ("one download at a time with a pause, into data/water/raw/district_rules/ which is not in "
                   "git; pdftotext -layout; then a regex per question collects up to four candidate passages "
                   "with the page and the nearest numbered heading above them."),
        "what_a_passage_is_not": (
            "a candidate for a person to read, not a district's rule. One page can carry a definition, a "
            "superseded limit, an exception and the operative cap, and a regex cannot tell them apart. The "
            "rule number beside a passage is the nearest numbered heading above it in the extracted text — a "
            "lead, not a citation, and wrong wherever a table or a two-column page breaks the order."),
        "nothing_is_encoded_here": (
            "data/water/district_rules.yaml takes a value only with its quoted rule number, chosen by someone "
            "who read around it. No value moves from this file to that one automatically."),
    }
    storeio.write_json(out_path, {"meta": meta, "districts": held}, indent=1, sort_keys=True)
    print(f"→ {out_path}: {len(held)} districts, {len(read)} documents read, "
          f"{len(withcap)} with a production passage")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--rescan", action="store_true",
                    help="re-read the documents already on disk and redo their passages; downloads nothing new")
    a = ap.parse_args(argv)
    if not a.build:
        ap.print_help()
        return 0
    build(a.limit, a.pause, rescan=a.rescan)
    return 0


if __name__ == "__main__":
    sys.exit(main())
