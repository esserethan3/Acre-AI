#!/usr/bin/env python3
"""The quotes in the districts' rules store, held to the rules' own text.

    python3 platform/qa/rule_quotes_check.py [--district NAME] [OUT.json]     every entry whose document is held here
    python3 platform/qa/rule_quotes_check.py --self-test

WHY. data/water/district_rules.yaml quotes each district's rules. An oilfield block's answers each carry a `quote`,
and an entry's base fields put the rules' words between straight single quotes. A quote that is not the rules' own
characters is a claim about a district's rules that its text does not bear. On 2026-12-15 two of three blocks held
to their documents had one quote each with straight marks where the text curls them, and eighteen passages in nine
older entries stood between quote marks without being the text's words. Once a quote was written nothing held it to
its document again. This does, wherever the document is on the machine.

WHAT IT READS. The store, and the authority directory's crosswalk from an entry's key to the name the rules reader
files a district under. A block names its document by `source_url` and `source_sha256`. The reader keeps its copy,
and that copy's text, in data/water/raw/district_rules/, which is not in git, under a name made from the district
and the address (fetch_district_rules.raw_path, whose naming is repeated here so that nothing of the reader is
loaded). A copy is read only where its bytes are the block's document, by sha256. Nothing is fetched.

WHAT IS HELD. Every `quote` of the block. And, where the entry names the block's document as its own source, every
passage of 25 characters or more between straight single quotes in a base field. A run of whitespace counts as one
space, so a line break in the text is nothing. A quote is the text's when it is there as written, or when it is
there once a word the text breaks at a line end is joined again ("acre- feet" for "acre-feet"): a text layer breaks
a hyphenated word so, and the rule did not. Or, since 2026-12-15, when it is there once the numbers are taken off a
page that numbers its lines down the margin, as a rulebook set for amendment does: the numbers are the page's, not
the rule's. A ligature a text layer keeps as one glyph is read as its letters. Anything else is a miss: a straight
apostrophe where the text curls one, a capital changed, words left out, a stray number or a page footer the text
layer prints inside a sentence, another document's words.

WHICH MARKS ARE QUOTE MARKS (2026-12-15). An apostrophe inside a word is an apostrophe: "the District's rules", "the
Board's order". Until that day any two straight marks 25 characters apart read as a quote, so two possessives in an
entry's own prose made a passage that was nobody's words, and, worse, took the marks of a true quote beside them,
which then went unheld. Read that way, the store as corrected that day would give 1,191 passages, 177 of them
nobody's words, and would not read 84 of its 1,098 quotes whole. A mark at the end of a word still reads as a quote
mark, since a closing mark stands there too.

The marks of a field pair in the order they come: the first opens, the second closes. Until the same day a pair
had to stand 25 characters apart to be read at all, so the closing mark of a short quote opened a passage of the
entry's own prose that ran to the next quote's opening mark. A passage under 25 characters is still not held, and
is no longer mistaken for anything. A field with a mark left over is reported, since nothing after that mark can
be told a quote from prose.

WHAT THAT ASKS OF AN ENTRY. Its own prose keeps clear of a straight apostrophe at the end of a word ("the wells'
spacing"), which reads as a mark and leaves one over. It puts only the document's words between such marks: not
its own earlier wording, not a label read from a page image, not a resolution's words. Where it leaves words out
it closes the quote and opens another.

WHICH COPIES ARE TEXTS. A copy the reader holds with its text is read. A scan is not a text, though a text layer
may lie over its page images with its words in no order: put a scan's PDF here without its .txt, and it is counted
as held without its text.

WHAT IT DOES NOT CHECK, and counts for each: an entry whose document is not on the machine; a block that names no
sha256; a held copy whose bytes are another document's; a copy held without its text; base fields read from a
document other than the block's; and a quoted passage under 25 characters. None is reported as agreeing. Nothing of
a document is printed, and no quote: a miss is named by its entry and its field.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
STORE = os.path.join("data", "water", "district_rules.yaml")
DIRECTORY = os.path.join("data", "water", "gcd_directory.json")
RAW = os.path.join("data", "water", "raw", "district_rules")
MIN_QUOTE = 25
QUOTED = re.compile(r"'([^']{%d,})'" % MIN_QUOTE)
# an apostrophe inside a word, or of a possessive after a bracket ("Rule 9.2(f)'s"): not a quote mark
INSIDE = re.compile(r"(?<=[A-Za-z0-9])'(?=[A-Za-z])|(?<=[)\]])'(?=s\b)")
_KEPT = "\x00"
BROKEN = re.compile(r"(?<=\w)- (?=\w)")            # a word a line end broke at its hyphen, once whitespace is one space
MARGIN = re.compile(r"^\s*(\d{1,3})(?=\s|$)")     # a number a line opens with
MARGIN_LINES, MARGIN_SHARE = 8, 0.8                # a page is numbered down its margin: this many, this much in step
AS_WRITTEN = "as written"
ACROSS = "across a line-break hyphen"
NUMBERED = "past the line numbers of a page numbered down its margin"
LIGATURES = {0xFB00: "ff", 0xFB01: "fi", 0xFB02: "fl", 0xFB03: "ffi", 0xFB04: "ffl"}      # one glyph, several letters
NOT_HELD = "its document is not on this machine"
NO_TEXT = "the copy is held without its text"
NO_SHA = "its block names no sha256"
OTHER = "the copy held here is another document, by sha256"


def flat(text) -> str:
    """Runs of whitespace as one space, and a ligature as its letters: a line break in a text is not a difference,
    and nor is the single glyph a text layer may keep for "fi" or "ffl"."""
    return " ".join(str(text).translate(LIGATURES).split())


def joined(text: str) -> str:
    """`text`, already flat, with each word a line end broke at its hyphen joined again."""
    return BROKEN.sub("-", text)


def _between(value: str) -> list:
    """`value` cut at its quote marks, an apostrophe inside a word not being one: the odd pieces stand between a
    mark that opens and the next, which closes."""
    return [p.replace(_KEPT, "'") for p in INSIDE.sub(_KEPT, value).split("'")]


def quoted(value: str) -> list:
    """The passages of 25 characters or more between straight single quotes in `value`, the marks paired in the order
    they come and an apostrophe inside a word not being one."""
    return [p for p in _between(value)[1::2] if len(p) >= MIN_QUOTE]


def unpaired(value: str) -> bool:
    """Whether a quote mark of `value` is left over once they are paired in order."""
    return len(_between(value)) % 2 == 0


def unnumbered(text: str) -> str:
    """`text`, with its pages apart, without the numbers of each page that numbers its lines down the margin: at
    least MARGIN_LINES of its lines open with a number, and MARGIN_SHARE of those follow the one before by one."""
    out = []
    for page in str(text).split("\f"):
        lines = page.split("\n")
        nums = [(i, int(m.group(1))) for i, ln in enumerate(lines) for m in [MARGIN.match(ln)] if m]
        steps = sum(1 for (_, a), (_, b) in zip(nums, nums[1:]) if b == a + 1)
        if len(nums) >= MARGIN_LINES and steps >= MARGIN_SHARE * (len(nums) - 1):
            at = {i for i, _ in nums}
            lines = [MARGIN.sub("", ln, count=1) if i in at else ln for i, ln in enumerate(lines)]
        out.append("\n".join(lines))
    return "\f".join(out)


def where(quote, text: str, text_joined: str | None = None, text_unnumbered: str | None = None) -> str | None:
    """How `quote` is in `text` (flat): as written, across a line-break hyphen, past margin line numbers where the
    text without them is given (flat), or None where it is not there."""
    q = flat(quote)
    if q and q in text:
        return AS_WRITTEN
    if q and joined(q) in (joined(text) if text_joined is None else text_joined):
        return ACROSS
    if q and text_unnumbered and (q in text_unnumbered or joined(q) in joined(text_unnumbered)):
        return NUMBERED
    return None


def raw_name(name: str, url: str) -> str:
    """The reader's file name for a district's document, without its extension (fetch_district_rules.raw_path)."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:70]
    return f"{slug}--{hashlib.sha1(url.encode()).hexdigest()[:8]}"


def block_of(entry) -> dict:
    """An entry's oilfield block, or {} where it has none."""
    block = entry.get("oilfield") if isinstance(entry, dict) else None
    return block if isinstance(block, dict) else {}


def quotes_of(entry: dict) -> list:
    """(field, quote) for everything an entry puts as its document's words: the block's quotes as `block.<question>`,
    and, where the entry names the block's document as its own source, each passage of 25 characters or more between
    straight single quotes in a base field, as `base.<field>`."""
    block = block_of(entry)
    out = [("block." + q, a["quote"]) for q, a in block.items() if isinstance(a, dict) and a.get("quote")]
    if block.get("source_url") and entry.get("source_url") == block.get("source_url"):
        out += [("base." + f, q) for f, v in entry.items() if isinstance(v, str) for q in quoted(v)]
    return out


def hold(entry: dict, text: str) -> dict:
    """An entry's quotes against its document's text: how many are there each way, and the fields of those that are
    not, a field once for each quote of it that misses."""
    tn = flat(unnumbered(text))
    text = flat(text)
    tj = joined(text)
    got = {AS_WRITTEN: 0, ACROSS: 0, NUMBERED: 0}
    misses = []
    for field, quote in quotes_of(entry):
        how = where(quote, text, tj, tn if tn != text else None)
        if how:
            got[how] += 1
        else:
            misses.append(field)
    block = block_of(entry)
    base = bool(block.get("source_url")) and entry.get("source_url") == block.get("source_url")
    return {"quotes": sum(got.values()) + len(misses), "as_written": got[AS_WRITTEN],
            "across_a_line_break_hyphen": got[ACROSS], "past_margin_line_numbers": got[NUMBERED], "misses": misses,
            "a_mark_left_over": [f for f, v in entry.items() if base and isinstance(v, str) and unpaired(v)],
            "base_fields_held": base}


def why_not(name: str, block: dict, root: str) -> tuple:
    """(None, text) where the block's document is held here with its text, else (the reason it is not checked, None)."""
    base = os.path.join(root, RAW, raw_name(name, block["source_url"]))
    if not os.path.exists(base + ".pdf"):
        return NOT_HELD, None
    if not block.get("source_sha256"):
        return NO_SHA, None
    with open(base + ".pdf", "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != block["source_sha256"]:
            return OTHER, None
    if not os.path.exists(base + ".txt"):
        return NO_TEXT, None
    with open(base + ".txt", encoding="utf-8", errors="replace") as fh:
        return None, fh.read()


def check_all(root: str | None = None, district: str | None = None) -> dict:
    """Every entry with an oilfield block that names a document: held to the text where the document is here."""
    import yaml
    root = root or ROOT
    with open(os.path.join(root, STORE), encoding="utf-8") as fh:
        rules = (yaml.safe_load(fh) or {}).get("districts") or {}
    names = {}
    try:
        with open(os.path.join(root, DIRECTORY), encoding="utf-8") as fh:
            rows = (json.load(fh) or {}).get("districts") or []
        rows = rows if isinstance(rows, list) else list(rows.values())
        names = {r.get("rules_key"): r.get("name") for r in rows if isinstance(r, dict) and r.get("rules_key")}
    except (OSError, ValueError):
        pass
    out = {"entries": 0, "held": 0, "quotes": 0, "as_written": 0, "across_a_line_break_hyphen": 0,
           "past_margin_line_numbers": 0, "misses": 0, "a_mark_left_over": 0, "base_fields_held": 0,
           "not_checked": {}, "districts": {}}
    for key, entry in rules.items():
        block = block_of(entry)
        if not block.get("source_url"):
            continue
        if district and district.lower() not in str(key).lower():
            continue
        out["entries"] += 1
        why, text = why_not(names.get(key) or str(key), block, root)
        if why:
            out["not_checked"].setdefault(why, []).append(key)
            continue
        got = hold(entry, text or "")
        out["held"] += 1
        out["base_fields_held"] += got["base_fields_held"]
        for k in ("quotes", "as_written", "across_a_line_break_hyphen", "past_margin_line_numbers"):
            out[k] += got[k]
        out["misses"] += len(got["misses"])
        out["a_mark_left_over"] += len(got["a_mark_left_over"])
        out["districts"][key] = got
    return out


def run(out_path: str | None = None, district: str | None = None) -> int:
    got = check_all(district=district)
    for key, r in got["districts"].items():
        if r["misses"]:
            print(f"MISS  {key}: {len(r['misses'])} of {r['quotes']} quotes are not its text's: "
                  + ", ".join(sorted(set(r["misses"]))))
        if r["a_mark_left_over"]:
            print(f"MARK  {key}: a quote mark is left over in " + ", ".join(sorted(r["a_mark_left_over"])))
    for why, keys in sorted(got["not_checked"].items()):
        print(f"not checked, {len(keys)}: {why}" + (" — " + ", ".join(keys) if why == OTHER else ""))
    print(f"{got['entries']} entries name a document; {got['held']} are held here and checked, "
          f"{got['base_fields_held']} of them in their base fields too: {got['quotes']} quotes, "
          f"{got['as_written']} as written, {got['across_a_line_break_hyphen']} across a line-break hyphen, "
          f"{got['past_margin_line_numbers']} past margin line numbers, {got['misses']} not the text's; "
          f"{got['a_mark_left_over']} fields with a quote mark left over")
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1, sort_keys=True)
    return 1 if got["misses"] or got["a_mark_left_over"] or got["not_checked"].get(OTHER) else 0


def self_test(quiet: bool = False) -> int:
    """The rules above on a made-up text, and the reasons for not checking on made-up files."""
    fails = []

    def ok(cond, what):
        if not cond:
            fails.append(what)
        if not quiet:
            print(("  ok    " if cond else "  FAIL  ") + what)

    text = flat("Rule 1. A well may not be drilled within 100 feet\nof a property line. The District’s Board may\n"
                "reduce a permit to one-half acre-\nfoot per acre. 12 A permit is not a vested right of the holder.")
    ok(where("A well may not be drilled within 100 feet of a property line.", text) == AS_WRITTEN,
       "a quote the text breaks across a line is there as written")
    ok(where("reduce a permit to one-half acre-foot per acre", text) == ACROSS,
       "a quote whose hyphenated word the text breaks at a line end is there across a line-break hyphen")
    ok(where("The District's Board may reduce a permit", text) is None
       and where("The District’s Board may reduce a permit", text) == AS_WRITTEN,
       "a straight apostrophe where the text curls one is a miss, and the curled one is the text's")
    ok(where("a well may not be drilled within 100 feet", text) is None, "a capital changed is a miss")
    ok(where("A well may not be drilled ... of a property line.", text) is None, "words left out are a miss")
    ok(where("one-half acre-foot per acre. A permit is not a vested right", text) is None,
       "a line number the text layer prints inside a passage is a miss")
    ok(where("", text) is None, "an empty quote is not there")
    ok(where("the first official filing", flat("the \ufb01rst o\ufb03cial \ufb01ling")) == AS_WRITTEN,
       "a ligature the text layer keeps as one glyph is read as its letters")
    block = {"source_url": "https://example.org/rules.pdf", "source_sha256": "0" * 64,
             "a": {"value": "YES", "quote": "A permit is not a vested right of the holder."},
             "b": {"value": "SILENT"}, "c": {"value": "NO", "quote": "The District's Board may reduce a permit"}}
    entry = {"source_url": "https://example.org/rules.pdf", "oilfield": block,
             "basis": "Rule 1: 'A well may not be drilled within 100 feet of a property line.' and no more",
             "note": "the well's depth is its own matter and the tract's acreage is another",
             "short": "the rule says 'vested right' once", "limit": 2.0}
    got = hold(entry, text)
    ok(got["quotes"] == 3 and got["as_written"] == 2 and got["misses"] == ["block.c"] and got["base_fields_held"],
       "an entry's block quotes and its base fields' passages are held: two possessives of its own prose are not a "
       "quote, and a quoted passage under 25 characters is not held")
    ok(quoted("the District's rule says 'A permit is not a vested right of the holder.' and the Board's order follows")
       == ["A permit is not a vested right of the holder."]
       and quoted("Rule 9.2(f)'s words are 'A well may not be drilled within 100 feet' and no more")
       == ["A well may not be drilled within 100 feet"]
       and quoted("'The District's Board may reduce a permit'") == ["The District's Board may reduce a permit"],
       "a true quote beside possessives is read as the quote it is, and an apostrophe inside a quote stays in it")
    ok(quoted("the wells' spacing is one matter and the tracts' acreage is another")
       == [" spacing is one matter and the tracts"]
       and unpaired("the wells' spacing is its own matter") and not unpaired("the well's depth is its own matter")
       and hold(dict(entry, note="the wells' spacing is its own matter"), text)["a_mark_left_over"] == ["note"],
       "an apostrophe at the end of a word still reads as a quote mark, which is what an entry's prose keeps clear "
       "of: one alone leaves a mark over, and the field is named")
    ok(quoted("Rule 6.3 says 'may' only. It reserves the power rather than using it: 'A permit is not a vested right "
              "of the holder.'") == ["A permit is not a vested right of the holder."],
       "the marks pair in the order they come: the closing mark of a short quote opens nothing")
    page = "\n".join(f"{n:>3} {words}" for n, words in enumerate(
        ("RULE 2. PRODUCTION", "(a) The total annual permitted", "production of the District shall",
         "be limited to 2,194 acre feet in", "the first aquifer and to 743", "acre-feet in the second.",
         "(b) A permit not used", "for four consecutive years", "is forfeited in part."), 1))
    numbered = text + "\f" + page
    limit = "shall be limited to 2,194 acre feet in the first aquifer and to 743 acre-feet in the second."
    ok(where(limit, flat(numbered)) is None and unnumbered(text) == text
       and where(limit, flat(numbered), None, flat(unnumbered(numbered))) == NUMBERED
       and hold(dict(entry, basis="Rule 2(a): '" + limit + "'"), numbered)["past_margin_line_numbers"] == 1
       and not hold(dict(entry, basis="Rule 2(a): '" + limit + "'"), numbered)["misses"][1:],
       "a passage is read past the numbers of a page numbered down its margin, and is counted so: a page with a "
       "stray number or two is left as it is")
    other = dict(entry, source_url="https://example.org/summary.pdf")
    got = hold(other, text)
    ok(got["quotes"] == 2 and not got["base_fields_held"] and got["misses"] == ["block.c"],
       "base fields read from a document other than the block's are not held to the block's text")
    ok(raw_name("Lost Pines Groundwater Conservation District", "https://lostpineswater.org/DocumentCenter/View/818")
       == "lost-pines-groundwater-conservation-district--2f30d986",
       "a district's document is looked for under the rules reader's own name for it")
    with tempfile.TemporaryDirectory() as tmp:
        folder = os.path.join(tmp, RAW)
        os.makedirs(folder)
        base = os.path.join(folder, raw_name("Example District", block["source_url"]))
        ok(why_not("Example District", block, tmp) == (NOT_HELD, None), "a document that is not here is not checked")
        with open(base + ".pdf", "wb") as fh:
            fh.write(b"%PDF made up")
        ok(why_not("Example District", block, tmp) == (OTHER, None),
           "a copy whose bytes are not the block's document is not checked, and is said to be another document")
        ok(why_not("Example District", dict(block, source_sha256=None), tmp) == (NO_SHA, None),
           "a block that names no sha256 is not checked")
        mine = dict(block, source_sha256=hashlib.sha256(b"%PDF made up").hexdigest())
        ok(why_not("Example District", mine, tmp) == (NO_TEXT, None), "a copy held without its text is not checked")
        with open(base + ".txt", "w", encoding="utf-8") as fh:
            fh.write(text)
        ok(why_not("Example District", mine, tmp) == (None, text), "a copy that is the block's document is read")
    if not quiet:
        print("self-test:", "passed" if not fails else f"{len(fails)} FAILED")
    return 1 if fails else 0


def main(argv: list | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--self-test" in args:
        return self_test()
    district = None
    if "--district" in args:
        i = args.index("--district")
        district = args[i + 1]
        del args[i:i + 2]
    return run(args[0] if args else None, district)


if __name__ == "__main__":
    sys.exit(main())
