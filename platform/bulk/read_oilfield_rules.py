#!/usr/bin/env python3
"""The oilfield provisions in each groundwater district's own rules → data/water/district_oilfield_passages.json.

    python3 platform/bulk/read_oilfield_rules.py [--only "<district>"] [--pause 1.0]
    python3 platform/bulk/read_oilfield_rules.py --repage   # the page counts made before 2026-12-14, restated once

WHY. Water Code §36.117(b)(2) makes a district exempt from permitting a well that supplies water for a rig actively
drilling or exploring for an oil or gas well the Railroad Commission permits. Whether a well supplying water for
FRACTURING fits that exemption has been treated as unsettled, and districts answer it in their own rules, differently:
Starr County GCD's Rule 3.2(E)(4) exempts the rig and puts fracturing and production water back under permitting. So
the district's own rule is the answer, and it has to be read district by district.

WHAT THIS DOES. It reads the same document fetch_district_rules.py chose as each district's rules (the document_url in
district_rule_passages.json, from the same cached download under data/water/raw/district_rules/, fetched again with
that script's own fetch() where the cache is empty) and pulls the passages that would answer seven questions:

    rig_supply       is a rig-supply well exempt, and on what terms
    frac_water       is water for hydraulic fracturing permitted, exempt, or not mentioned
    oil_gas_water    other oil and gas uses — production, waterflood, the Railroad Commission's wells
    registration     must an exempt or oilfield well be registered
    meter_report     must it be metered, or its production reported
    export           does moving water out of the district need a permit
    term_permit      a temporary, term or short-term permit class

Each passage carries its page and the numbered heading above it, ranked the way the production pass ranks them (a
contents line last, a definition below a rule). How many times each question's words occur is kept too.

WHAT IT IS NOT. A passage is a candidate for a person to read, never a decision: nothing reaches district_rules.yaml
from this file. The `oilfield:` blocks there are encoded by hand with the rule number, and a question the rules do not
address is SILENT, which is not NO — the same rule as "a blank topic is unread, not absent".
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_district_rules as fdr                                         # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PASSAGES = os.path.join(ROOT, "data", "water", "district_rule_passages.json")
OUT = os.path.join(ROOT, "data", "water", "district_oilfield_passages.json")
VERSION = "district-oilfield-passages-1"
TOPICS: dict[str, re.Pattern] = {
    "rig_supply": re.compile(r"\brig\s+supply|\bdrilling\s+rigs?\b|\brigs?\b[^.]{0,60}\b(drilling|exploration)\b|"
                             r"actively\s+(engaged\s+in\s+)?drilling|36\.117\s*\(\s*b\s*\)\s*\(\s*2\s*\)", re.I),
    "frac_water": re.compile(r"hydraulic(ally)?\s+fractur\w*|\bfrac(k|king|ing)?\b|\bfracturing\b", re.I),
    "oil_gas_water": re.compile(r"\boil\s+(and|or)\s+gas\s+(production|operations?|activit\w+|exploration|wells?|purposes)|"
                                r"production\s+of\s+(an\s+)?oil|Railroad\s+Commission|\bwater\s*flood\w*|secondary\s+recovery|"
                                r"\bmining\s+(use|purposes?|activit\w+)", re.I),
    "registration": re.compile(r"\bregist(er|ers|ered|ering|ration)\b[^.]{0,80}\bwells?\b|\bwells?\b[^.]{0,50}\bregist(er|ered|ration)\b", re.I),
    "meter_report": re.compile(r"\b(flow\s+)?meter(s|ed|ing)?\b|\breport(s|ed|ing)?\b[^.]{0,50}\b(production|pumpage|volumes?|gallons)\b", re.I),
    "export": re.compile(r"\bexport\w*|transport\w*\s+(of\s+)?(ground)?water|outside\s+(of\s+)?the\s+(boundaries\s+of\s+the\s+)?district|"
                         r"transfer\s+permit", re.I),
    "term_permit": re.compile(r"temporary\s+(production\s+|operating\s+|use\s+)?permit|\bterm\s+permit|short[-\s]term\s+permit|"
                              r"limited[-\s]term\s+permit|temporary\s+use", re.I),
}
PER_TOPIC = 5
WIDTH = 420


def passages(text: str) -> tuple[dict, dict]:
    """({topic: [best passages]}, {topic: matches}) — the production pass's ranking over these topics."""
    pages = text.split("\f")
    starts, off = [], 0
    for pg in pages:
        starts.append(off)
        off += len(pg) + 1
    out, counts = {}, {}
    for topic, pat in TOPICS.items():
        hits, last_at, n = [], -10 ** 9, 0
        for m in pat.finditer(text):
            n += 1
            if m.start() - last_at < WIDTH:
                continue
            last_at = m.start()
            a = max(0, m.start() - WIDTH // 2)
            quote = fdr.WS.sub(" ", text[a:m.start() + WIDTH // 2]).strip()
            toc = bool(fdr.TOC.search(quote))
            defn = bool(fdr.DEFN.search(text[max(0, m.start() - 100):m.start() + 100]))
            hits.append({"page": sum(1 for st in starts if st <= m.start()), "rule_number_above": fdr.rule_above(text, m.start()),
                         "matched": fdr.WS.sub(" ", m.group(0)).strip(), "in_contents": toc, "in_definitions": defn,
                         "passage": quote, "_score": (100 if toc else 0) + (10 if defn else 0)})
        counts[topic] = n
        if hits:
            hits.sort(key=lambda h: (h["_score"], h["page"]))
            out[topic] = [{k: v for k, v in h.items() if k != "_score"} for h in hits[:PER_TOPIC]]
    return out, counts


def build(only: str | None = None, pause: float = 1.0, out_path: str = OUT) -> dict:
    with open(PASSAGES, encoding="utf-8") as fh:
        held = (json.load(fh) or {}).get("districts") or {}
    prior, built = {}, None
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            was = json.load(fh) or {}
        prior = was.get("districts") or {}
        # one district read again does not make the other rows today's: the store keeps the day it was built, and
        # the district's own row says when its rules were read (rules_read_on)
        built = (was.get("meta") or {}).get("built") if only else None
    rows = dict(prior) if only else {}
    for name, rec in sorted(held.items()):
        if only and name != only:
            continue
        url = rec.get("document_url")
        if not url:
            continue
        path = fdr.raw_path(name, url)
        have, note = fdr.fetch(url, path, pause)
        row = {"document_url": url, "download": note, "rules_read_on": rec.get("read_on"),
               "looks_like_a_draft": rec.get("looks_like_a_draft")}
        if have:
            text, how = fdr.to_text(path)
            if text:
                ps, counts = passages(text)
                row.update({"readable": True, "pages": fdr.pages_of(text), "characters": len(text), "text_from": how,
                            "matches": counts, "silent_topics": sorted(t for t, n in counts.items() if not n), "passages": ps})
            else:
                row.update({"readable": False, "why": how})
        rows[name] = row
    readable = {k: v for k, v in rows.items() if v.get("readable")}
    meta = {
        "version": VERSION,
        "built": built or _dt.date.today().isoformat(),
        "source": "each district's own rules document, as chosen by fetch_district_rules.py (district_rule_passages.json)",
        "topics": {t: p.pattern for t, p in TOPICS.items()},
        "districts": len(rows),
        "readable": len(readable),
        "with_a_rig_supply_passage": sum(1 for v in readable.values() if v["matches"].get("rig_supply")),
        "with_a_frac_passage": sum(1 for v in readable.values() if v["matches"].get("frac_water")),
        "statute": ("Water Code §36.117(b)(2): a well used solely to supply water for a rig actively engaged in drilling or "
                    "exploration operations for an oil or gas well permitted by the Railroad Commission is exempt from a "
                    "district's permit requirement; whether a frac-supply well fits it is the district's own rule to read"),
        "nothing_is_encoded_here": ("a passage is a candidate for a person to read. No value moves from this file to "
                                    "district_rules.yaml automatically; the oilfield: blocks there are hand-encoded with the "
                                    "rule number"),
        "silent_is_not_no": ("a topic whose words never occur in the document is listed under silent_topics: the rules do not "
                             "address it in those words, which is SILENT, not NO, and a document that is only part of a "
                             "district's rule set cannot be silent on anything"),
        "a_draft_is_not_a_rule": "a document the production pass flagged as a draft keeps that flag here",
        "how_pages_are_counted": fdr.HOW_PAGES_ARE_COUNTED,
    }
    store = {"meta": meta, "districts": dict(sorted(rows.items()))}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    print(f"{len(rows)} districts, {len(readable)} readable; rig supply named in {meta['with_a_rig_supply_passage']}, "
          f"fracturing in {meta['with_a_frac_passage']} → {os.path.relpath(out_path, ROOT)}")
    return store


def repage(out_path: str = OUT) -> dict | None:
    """Restate the page counts made before 2026-12-14, asking no site: {what was done: how many}, or None where the
    store's meta already says how pages are counted. Each row's count is recounted from its document's text where
    that is on this machine, else one is taken off (fetch_district_rules.restated_pages). It is to run once."""
    with open(out_path, encoding="utf-8") as fh:
        store = json.load(fh)
    meta = store.setdefault("meta", {})
    if "how_pages_are_counted" in meta:
        return None
    did = {"recounted_from_the_text_on_this_machine": 0, "one_taken_off": 0, "no_pages_a_docx": 0}
    for name, row in (store.get("districts") or {}).items():
        if isinstance(row.get("pages"), int):
            text = fdr.held_text(name, row.get("document_url"))
            row["pages"] = fdr.restated_pages(row["pages"], text)
            did["no_pages_a_docx" if row["pages"] is None else
                "recounted_from_the_text_on_this_machine" if text is not None else "one_taken_off"] += 1
    meta["how_pages_are_counted"] = fdr.HOW_PAGES_ARE_COUNTED
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return did


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--only", help="one district, by the name district_rule_passages.json uses")
    ap.add_argument("--pause", type=float, default=1.0)
    ap.add_argument("--repage", action="store_true",
                    help="restate the page counts made before 2026-12-14, which were one more than a PDF holds; "
                         "asks no site, keeps the store's date, and runs once")
    a = ap.parse_args(argv)
    if a.repage:
        did = repage()
        print("the store's page counts are restated already: nothing done" if did is None
              else "restated: " + ", ".join(f"{n} {k}" for k, n in did.items()))
        return 0
    build(only=a.only, pause=a.pause)
    return 0


if __name__ == "__main__":
    sys.exit(main())
