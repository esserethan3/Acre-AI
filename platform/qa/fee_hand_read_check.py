#!/usr/bin/env python3
"""The fee readings a person made of text documents, held to the documents' own text.

    python3 platform/qa/fee_hand_read_check.py [--word] [OUT.json]     every reading whose file is held here
    python3 platform/qa/fee_hand_read_check.py --self-test

WHY. data/water/district_fee_hand_read.yaml holds what a person read from a district's fee document: each figure
with its page and the words it was read from. A figure mistyped there is a wrong price for water under a district's
name, and once a reading was made nothing held it to its document again. For a document with a text layer this does:
every figure, and every word of the words a rate, a charge that is no rate or a printed day was read from, is looked
for on the page the reading names.

WHAT IT READS. The store's record of each document (data/water/district_fee_schedules.json: its sha256 and its file
under data/water/raw/district_fee_docs/, which is not in git) and the reading. A file is read only where its bytes
are the bytes the reading was made from, by sha256, and its text is taken by `pdftotext -layout`, as the fee reader
takes it. Nothing is fetched: `read_district_fee_docs.py --build --only NAME --refetch` brings a district's files
back where they are not held. Nothing of a document is printed: only a reading's own words that a page does not
hold.

HOW A PAGE IS HELD. Word by word and not in order: a table's cells come out of a text layer in the layer's order,
not a reader's, and a figure a table breaks from its unit is two lines there. Leader dots are dropped, a word a line
break hyphenates is taken both ways (with its hyphen and without), and the punctuation around a word is not held. A
word is needed on the page as many times as the quote has it. The mark `[...]`, where a reading leaves words out,
needs nothing. So a figure that is on the page under another label passes: this holds a reading to its page, and
which figure is charged on what stays the reader's account.

A MARKED-UP PAGE. A text layer gives what a markup strikes and what it writes in as one run of characters, so a
figure a draft changes is not in it as a reader sees it. A reading of such a line gives the words twice: as the
page reads after the markup (as_printed), and as the text layer has them (text_layer_gives). The second is what is
held to the file, and the figure as marked up rests on the reader's eye.

A WORD FILE has no pages and was read from LibreOffice Writer's text of it. With `--word` that text is made again
from the bytes held, as the fee reader makes it, and the reading is held to the whole of it. It needs LibreOffice
with its Writer component and takes some seconds a file, so the suite does not ask for it.

WHAT IT DOES NOT CHECK, and says so for each: a scan, which a person read by eye and whose text layer is empty; a
Word file on a run without `--word`; a document whose bytes are not held here. None is reported as agreeing. A day
read from something other than the page (a reading's `read_from`) is the reader's account of where it comes from,
and is not held to the page.

A SCAN'S SECOND WITNESS. Where an OCR pass was made of a scan the store keeps the figures its text gave
(rates_seen_in_the_ocr_text), and the run sets the person's figures beside them by amount: how many are among them,
and which are not. That is no hold. OCR passes over figures and misreads digits, which is why a person read the
page; a figure both give is one two readers agree on, and a figure OCR did not give is one to look at again.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
READINGS = os.path.join("data", "water", "district_fee_hand_read.yaml")
STORE = os.path.join("data", "water", "district_fee_schedules.json")
MIN_CHARS_PER_PAGE = 100.0          # the fee reader's own line between a text document and a scan
_EDGE = ".,;:()\"'*"                 # punctuation around a word, which a layout moves about
NO_TEXT = "pdftotext gave no text of it here"
NO_WORD_TEXT = "LibreOffice gave no text of it here"
SCAN = "a scan, read by eye: it has no text layer to hold the reading to"
WORD = "a Word file, read from LibreOffice Writer's text of it: a run with --word holds it"
_AMOUNT = re.compile(r"\$\s?([\d,]*\.?\d+)")


def norm(text: str, page: bool = False) -> str:
    """A page's or a quote's text as it is compared: one form of each character, leader dots dropped, white space
    single. A word a line break hyphenates is joined, and on a page it is given without its hyphen as well."""
    s = unicodedata.normalize("NFKC", text or "")
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    s = re.sub(r"(\S+)-\n\s*(\S+)", r"\1-\2 \1\2" if page else r"\1-\2", s)
    s = re.sub(r"[.…]{2,}", " ", s)
    return " ".join(s.split())


def words(text: str, page: bool = False) -> list:
    """The words of a text, the punctuation around each left off."""
    return [w for w in (t.strip(_EDGE) for t in norm(str(text).replace("[...]", " "), page).split()) if w]


def missing(quote: str, page: str) -> list:
    """The words of `quote` the page does not hold, each needed as many times as the quote has it."""
    left: dict = {}
    for w in words(page, page=True):
        left[w] = left.get(w, 0) + 1
    out = []
    for w in words(quote):
        if left.get(w, 0) > 0:
            left[w] -= 1
        else:
            out.append(w)
    return out


def items_of(reading: dict) -> list:
    """What a reading quotes from its document: (kind, page, figure or None, words). Of a marked-up line the words
    are the text layer's (text_layer_gives), and no figure is looked for apart from them."""
    out = [("rate", r.get("page"), None if r.get("text_layer_gives") else r.get("figure"),
            r.get("text_layer_gives") or r.get("as_printed")) for r in reading.get("rates") or []]
    out += [("not a rate", r.get("page"), None, r.get("text_layer_gives") or r.get("as_printed"))
            for r in reading.get("not_a_rate") or []]
    out += [("stated day", d.get("page"), None, d.get("text_layer_gives") or d.get("as_printed"))
            for d in reading.get("stated_dates") or [] if d.get("as_printed")]
    return out


def hold(reading: dict, pages: list) -> list:
    """Each quoted item of a reading that its document's pages do not bear out: {kind, page, figure, missing}. A
    quote with no page is looked for across the whole document, and a page the document does not have holds
    nothing."""
    out = []
    for kind, page, figure, quote in items_of(reading):
        if page is None:
            text = "\n".join(pages)
        elif isinstance(page, int) and 1 <= page <= len(pages):
            text = pages[page - 1]
        else:
            text = ""
        gone = missing(quote or "", text) + (missing(figure, text) if figure else [])
        if gone:
            out.append({"kind": kind, "page": page, "figure": figure, "missing": list(dict.fromkeys(gone))})
    return out


def amount(figure: str) -> str:
    """A figure's amount as two readings of it are compared: its digits, a thousands comma and a leading zero left
    off; "" where it prints no amount in dollars."""
    m = _AMOUNT.search(figure or "")
    return m.group(1).replace(",", "").lstrip("0") if m else ""


def ocr_witness(reading: dict, doc: dict) -> dict:
    """A person's figures from a scan beside the figures an OCR pass of it gave, by amount: {amounts_the_ocr_text_gave,
    figures, among_them, not_among_them}. A second witness, and no hold on the reading."""
    gave = {amount(r.get("figure") or "") for r in doc.get("rates_seen_in_the_ocr_text") or [] if isinstance(r, dict)}
    gave.discard("")
    figures = [str(r.get("figure") or "") for r in reading.get("rates") or []]
    return {"amounts_the_ocr_text_gave": len(gave), "figures": len(figures),
            "among_them": sum(1 for f in figures if amount(f) in gave),
            "not_among_them": [f for f in figures if amount(f) not in gave]}


def pages_of(path: str) -> list:
    """A PDF's text, page by page, as the fee reader takes it; [] where pdftotext gives none."""
    try:
        r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return []
    pages = r.stdout.split("\f")
    return pages[:-1] if pages and not pages[-1].strip() else pages


def word_text(path: str) -> str:
    """A Word file's text through LibreOffice Writer, as the fee reader takes it; "" where it gives none."""
    if not shutil.which("soffice"):
        return ""
    with tempfile.TemporaryDirectory() as work:
        try:
            subprocess.run(["soffice", "--headless", "--norestore", "--convert-to", "txt:Text", "--outdir", work, path],
                           capture_output=True, timeout=240, env=dict(os.environ, HOME=work))
        except (OSError, subprocess.SubprocessError):
            return ""
        made = os.path.join(work, os.path.splitext(os.path.basename(path))[0] + ".txt")
        if not os.path.exists(made):
            return ""
        with open(made, encoding="utf-8", errors="replace") as fh:
            return fh.read()


def is_word(doc: dict) -> bool:
    return not str(doc.get("converted_by") or "").startswith("pdftotext")


def why_not(doc: dict | None, root: str | None = None, word: bool = False) -> str:
    """Why a reading cannot be held to its document here, or "" where it can."""
    if not doc:
        return "the store holds no document of these bytes"
    if is_word(doc) and not word:
        return WORD
    if not is_word(doc) and (doc.get("ocr") or (doc.get("text_chars_per_page") or 0.0) < MIN_CHARS_PER_PAGE):
        return SCAN
    path = os.path.join(root or ROOT, doc.get("file") or "-")
    if not os.path.exists(path):
        return "its file is not held here"
    with open(path, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != doc.get("sha256"):
            return "the file held here is not the bytes the reading was made from"
    return ""


def check_all(root: str | None = None, word: bool = False) -> dict:
    """Every reading: held to its document's text where that can be done here, and said to be not checked, with
    why, where it cannot. {readings, held, quoted, not_borne_out, not_checked: {why: count}, scans}; `scans` counts
    the figures read from the scans an OCR pass was made of, and how many the OCR text gave too."""
    import yaml

    root = root or ROOT
    with open(os.path.join(root, READINGS), encoding="utf-8") as fh:
        readings = (yaml.safe_load(fh) or {}).get("documents") or {}
    with open(os.path.join(root, STORE), encoding="utf-8") as fh:
        store = json.load(fh)["districts"]
    by_sha = {d["sha256"]: d for r in store.values() for d in r.get("documents") or [] if d.get("sha256")}
    results, bad, held, quoted = [], 0, 0, 0
    not_checked: dict = {}
    for sha, reading in readings.items():
        doc = by_sha.get(sha)
        rec: dict = {"district": reading.get("district"), "sha256": sha, "url": reading.get("url")}
        why = why_not(doc, root, word)
        path = os.path.join(root, (doc or {}).get("file") or "-")
        pages = [] if why else [word_text(path)] if is_word(doc or {}) else pages_of(path)
        if not why and not any(p.strip() for p in pages):
            why = NO_WORD_TEXT if is_word(doc or {}) else NO_TEXT
        if why:
            not_checked[why] = not_checked.get(why, 0) + 1
            rec = dict(rec, checked=False, why_not=why)
            if why == SCAN and (doc or {}).get("ocr"):
                rec["ocr_witness"] = ocr_witness(reading, doc or {})
            results.append(rec)
            continue
        wrong = hold(reading, pages)
        n = len(items_of(reading))
        held, quoted, bad = held + 1, quoted + n, bad + len(wrong)
        results.append(dict(rec, checked=True, quoted=n, not_borne_out=wrong))
    seen = [r["ocr_witness"] for r in results if r.get("ocr_witness")]
    scans = {"with_an_ocr_pass": len(seen), "figures": sum(w["figures"] for w in seen),
             "among_the_amounts_the_ocr_text_gave": sum(w["among_them"] for w in seen)}
    return {"readings": results, "held": held, "quoted": quoted, "not_borne_out": bad, "not_checked": not_checked,
            "scans": scans}


def run(out_path: str | None = None, word: bool = False) -> int:
    got = check_all(word=word)
    for r in got["readings"]:
        if not r["checked"]:
            continue
        wrong = r["not_borne_out"]
        print(f"{'??  ' if wrong else 'ok  '}{str(r['district'])[:52]:54s} {r['sha256'][:12]}  {r['quoted']} quoted, "
              f"{len(wrong)} not on the page")
        for w in wrong:
            print(f"      page {w['page']}, {w['kind']}" + (f" {w['figure']}" if w["figure"] else "")
                  + f": not on the page: {' '.join(w['missing'][:8])}")
    for why, n in sorted(got["not_checked"].items()):
        print(f"not checked, {n}: {why}")
    sc = got["scans"]
    print(f"of the {sc['figures']} figures read from the {sc['with_an_ocr_pass']} scans an OCR pass was made of, "
          f"{sc['among_the_amounts_the_ocr_text_gave']} are amounts the OCR text gave too; not among them:")
    for r in got["readings"]:
        for f in (r.get("ocr_witness") or {}).get("not_among_them") or []:
            print(f"      {str(r['district'])[:60]}  {r['sha256'][:12]}  {f}")
    print(f"{got['held']} readings held to their documents' text: {got['quoted']} quoted figures, phrases and days, "
          f"{got['not_borne_out']} not borne out; {sum(got['not_checked'].values())} readings not checked")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1)
    return 1 if got["not_borne_out"] else 0


def self_test(quiet: bool = False) -> int:
    fails = []

    def ok(cond: bool, what: str) -> None:
        if not quiet:
            print(("ok    " if cond else "FAIL  ") + what)
        if not cond:
            fails.append(what)

    page = ("Water Use and Transport Fees\nWater Use Fee Rate        $0.16 per 1,000     Reported semi-annually\n"
            "Non-exempt wells only         gallons         are due July 31\n"
            "Agricultural Use.........................$0.0000030689/gallon produced\n"
            "This fee applies only to non-\nexempt production. The rate will remain $0.16 per thousand gallons.\n"
            "A fee on ground-\n   water taken out of the District.\n")
    ok(missing("Water Use Fee Rate Non-exempt wells only $0.16 per 1,000 gallons Reported semi-annually", page) == [],
       "a table's cells are found whatever order the text layer gives them in, a figure broken from its unit too")
    ok(missing("Agricultural Use $0.0000030689/gallon produced", page) == [],
       "leader dots between a label and its figure are not part of either")
    ok(missing("This fee applies only to non-exempt production.", page) == []
       and missing("A fee on groundwater taken out of the District", page) == []
       and missing("A fee on ground-water taken", page) == [] and missing("nonexempt groundwater", "non-exempt") != [],
       "a word a line break hyphenates is found with its hyphen or without, where a hyphen printed within a line is "
       "held, and the full stop after a word is not")
    ok(missing("Water Use Fee Rate $0.61 per 1,000 gallons", page) == ["$0.61"],
       "a figure mistyped is not on the page")
    ok(missing("$0.16 per 1,000 gallons, $0.16 per thousand gallons, $0.16 more", page) == ["$0.16", "more"],
       "a word is needed as many times as the quote has it: the page prints $0.16 twice and no more")
    ok(missing("A motion was made [...] for approval", "A motion was made by someone for approval") == [],
       "the mark where a reading leaves words out needs nothing")
    reading = {"rates": [{"figure": "$0.16 per 1,000 gallons", "page": 1,
                          "as_printed": "Water Use Fee Rate $0.16 per 1,000"},
                         {"figure": "$0.20 per 1,000 gallons", "page": 1, "as_printed": "Water Use Fee Rate"},
                         {"figure": "$0.16 per 1,000 gallons", "page": 2, "as_printed": "Water Use Fee Rate"}],
               "not_a_rate": [{"page": 1, "as_printed": "Non-exempt wells only"},
                              {"as_printed": "Reported semi-annually"}],
               "stated_dates": [{"word": "effective", "date": "January 1, 2026", "read_from": "the file's name"},
                                {"word": "effective", "date": "July 31", "page": 1, "as_printed": "are due July 31"}]}
    got = hold(reading, [page])
    ok(len(items_of(reading)) == 6 and [(w["kind"], w["page"], w["missing"]) for w in got]
       == [("rate", 1, ["$0.20"]), ("rate", 2, ["Water", "Use", "Fee", "Rate", "$0.16", "per", "1,000", "gallons"])],
       "a reading is held item by item: a figure that is not on its page, and a page the document does not have; a "
       "quote with no page is looked for across the document, and a day read from elsewhere is not held to the page")
    after = {"figure": "$0.21 per 1,000 gallons", "page": 1, "as_printed": "Transport $0.21 per 1,000 gallons"}
    marked = {"rates": [dict(after, text_layer_gives="Transport $0.20 21 per 1,000 gallons"),
                        dict(after, text_layer_gives="Transport $0.20 22 per 1,000 gallons")]}
    got = hold(marked, ["Transport          $0.20 21 per 1,000 gallons\n"])
    ok(hold({"rates": marked["rates"][:1]}, ["Transport $0.21 per 1,000 gallons"]) != []
       and [(w["page"], w["missing"]) for w in got] == [(1, ["22"])],
       "a marked-up line is held by the words the text layer has, struck figure and written-in figure together, and "
       "not by the figure a reader sees")
    text = {"converted_by": "pdftotext -layout", "text_chars_per_page": 900.0}
    ok(why_not(None) != "" and why_not({"converted_by": "LibreOffice headless"}) == WORD
       and "not held" in why_not({"converted_by": "LibreOffice headless", "file": "no/such.doc"}, word=True)
       and "scan" in why_not({"converted_by": "pdftotext -layout", "text_chars_per_page": 0.0})
       and "scan" in why_not(dict(text, ocr={"pages": 1})) and "not held" in why_not(dict(text, file="no/such.pdf")),
       "a reading of a scan, of a Word file on a run that does not convert it, or of bytes not held here is said to "
       "be not checked, with why")
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "a.pdf"), "wb") as fh:
            fh.write(b"made-up bytes")
        sha = hashlib.sha256(b"made-up bytes").hexdigest()
        ok(why_not(dict(text, file="a.pdf", sha256=sha), td) == ""
           and "not the bytes" in why_not(dict(text, file="a.pdf", sha256="0" * 64), td),
           "a file is read only where its bytes are the bytes the reading was made from")
    scan = {"ocr": {"pages": 1}, "rates_seen_in_the_ocr_text": [{"figure": "$0.025/1,000 gallons"},
                                                                {"figure": "$ .05 per acre-foot"}]}
    by_eye = {"rates": [{"figure": "$.025 per 1,000 gallons"}, {"figure": "$0.05 per acre-foot"},
                        {"figure": "$1,250.00 per well"}, {"figure": "$0.52 per 1,000 gallons"}]}
    ok(amount("$1,250.00 per well") == "1250.00" and amount("no charge") == ""
       and ocr_witness(by_eye, scan) == {"amounts_the_ocr_text_gave": 2, "figures": 4, "among_them": 2,
                                         "not_among_them": ["$1,250.00 per well", "$0.52 per 1,000 gallons"]}
       and ocr_witness(by_eye, {"ocr": {"pages": 1}})["among_them"] == 0,
       "a scan's second witness: the person's figures beside the amounts an OCR pass gave, a leading zero and a "
       "thousands comma apart, with each figure the OCR text did not give listed")
    if not quiet:
        print("fee_hand_read_check self-test " + ("passed" if not fails else f"FAILED ({len(fails)})"))
    return 1 if fails else 0


def main(argv: list | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--self-test":
        return self_test()
    word = "--word" in args
    args = [a for a in args if a != "--word"]
    return run(args[0] if args else None, word)


if __name__ == "__main__":
    sys.exit(main())
