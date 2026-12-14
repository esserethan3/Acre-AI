"""Print text an office, a district or an agency wrote with every word that may be part of a person's name shown as
its shape (Xxxx), so a page, a link's text or a file's name can be read without a name being printed.

    python3 platform/qa/masked.py FILE [PAGE[-PAGE] ...] [--grep REGEX] [--show WORD ...] [--width N]
    some-command | python3 platform/qa/masked.py [--show WORD ...]

FILE is a text; pages are counted by its form feeds, as pdftotext writes them. With --grep and no page, every line
that matches is printed with its page. Standard input is passed through line by line.

IT FAILS CLOSED. A word is shown only where this repository's own writing vouches for it:

- a word in small letters in running prose is shown where the repository uses the word at all;
- a word that could be a name by its form, which is one with a capital, one in capitals, or one in a file's name or
  an address, is shown where the docs use it as an ordinary word, in small letters in their running prose;
- any other such word is shown only beside the neighbour the docs write it beside ("Reeves County", "Edwards
  Aquifer", "Rio Grande"), or where the docs write it only in capitals and so does the text ("TCEQ").

And a word the docs do vouch for is still shown as its shape where the words around it are how a name is written:

- a common given name (platform/bulk/given_names.txt), always, and the word after it;
- the word before a comma and a given name ("Example, Jane");
- the word after a title ("Director Example"), after an initial in a line ("by J. Example") or after two initials;
- the words before "Jr.", "P.E." and the like, or before a comma and a title ("Example, President");
- a word that is also a given name ("Will", "Grant", "Page") before a capitalised word that is no word for a
  document;
- a capitalised word beside one already shown as its shape, unless it is a word for a document, a body or a place.

The local part of an email address and the digits of a telephone number are shown as shapes too.

`--show WORD` shows a word whatever the rules say: for an aquifer or a place a table names without its noun. Give it
only words known to be no person's name.

WHAT IT CANNOT SEE. A surname that is also an ordinary word, standing alone before a word for a document ("Wells
Comments"). A given name that is neither on the list nor outside the docs' ordinary words. A name the docs
themselves hold beside its neighbour, which is why no person's name goes in them. So a closing, a signature block
and a letterhead are still not printed at all.
"""
from __future__ import annotations

import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))

WORD = re.compile(r"[A-Za-z][A-Za-z'’]*")
# the repository's own prose: its docs, and the rules store, whose notes and quotes are prose
PROSE = ("platform/docs/*.md", "platform/*.md", "platform/qa/*.md", "data/water/district_rules.yaml")
# its code adds words it knows, and vouches for none as an ordinary word
CODE = ("platform/bulk/*.py", "platform/etl/*.py", "platform/qa/*.py")
_SLUG_BEFORE = "-_/+=%@."
_SLUG_AFTER = "-_/+=%@"
STOP = frozenset("a an and or of the in to for on at by with from is are was were be as its it that this which has "
                 "have had not no but if when where who whose their his her than then so such each any all "
                 "per".split())
ALWAYS = frozenset("texas tx".split())
MONTHS = frozenset("january february march april may june july august september october november december jan feb "
                   "mar apr jun jul aug sep sept oct nov dec monday tuesday wednesday thursday friday saturday "
                   "sunday".split())
TITLES = frozenset("mr mrs ms miss dr hon judge commissioner director president chairman chairwoman chair chairperson "
                   "secretary treasurer member manager senator representative rep sen mayor sheriff clerk attorney "
                   "engineer geologist geoscientist hydrologist hydrogeologist superintendent".split())
SUFFIXES = frozenset("jr sr ii iii iv esq pe pg phd cpa".split())
# given names left out of the list beside the crawler because they are also ordinary words, months or counties
ALSO_GIVEN = frozenset(
    "may june april august will grant rose dawn hope grace faith joy art pat sue guy lane dale glen cliff rock forest "
    "brook heath wade reed dean earl duke chase hunter page summer autumn ray don jack max austin houston dallas "
    "tyler victoria jackson madison lincoln kent travis taylor mitchell howard martin lee marion cameron floyd terry "
    "lynn dawson jasper nelson".split())

# a county's name is also an ordinary word ("wells", "real", "river") where the docs write it in small letters this
# often
OFTEN = 5
# words for a document, beyond the crawler's own: beside a name or after one they are no part of it
DOCUMENT = frozenset(
    "comment comments letter letters proposal proposals response responses request requests memo memorandum "
    "presentation testimony petition protest objection objections submission submissions remarks review notes "
    "comparison changes edits markup exhibit attachment appendix table figure page pages part section chapter article "
    "bylaws study model file copy effective rulemaking provisions other with without".split())
_ADJ = r"(?:[ \t]|[-_+]|%20)+"
# the noun a list of names ends in, and the word the docs write after each name of such a list
LIST_HEADS = {"county": "county", "counties": "county", "aquifer": "aquifer", "aquifers": "aquifer",
              "formation": "formation", "formations": "formation"}

_vocab: dict | None = None


def _stem(word: str) -> str:
    """A word as written, without its possessive."""
    w = word.replace("’", "'")
    w = w[:-2] if w.lower().endswith("'s") else w
    return w.strip("'")


def _base(word: str) -> str:
    """A word in small letters without its possessive."""
    return _stem(word).lower()


def _in_capitals(word: str) -> bool:
    """Written in capitals, as an acronym is: "GCD", "GCD's", and "GCDs" too."""
    s = _stem(word)
    return len(s) > 1 and (s.isupper() or (len(s) > 2 and s[:-1].isupper() and s[-1] == "s"))


def _acronym(word: str) -> str:
    """The acronym a word in capitals is: itself, or itself less the plural's small s."""
    s = _stem(word)
    return (s[:-1] if s[-1:] == "s" and s[:-1].isupper() else s).lower()


def _prose_of(text: str) -> str:
    """A doc's running prose: its code fences, code spans and addresses are no prose."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", " ", text)
    return re.sub(r"https?://\S+", " ", text)


def _is_slug(text: str, start: int, end: int) -> bool:
    """True where the word at text[start:end] is part of a file's name or an address: joined to its neighbours by a
    hyphen, an underscore, a slash or the like, or by a dot with a letter after it."""
    before = text[start - 1] if start else ""
    after = text[end] if end < len(text) else ""
    after2 = text[end + 1] if end + 1 < len(text) else ""
    return (before in _SLUG_BEFORE and before != "") or (after in _SLUG_AFTER and after != "") or (
        after == "." and after2.isalnum())


def vocabulary() -> dict:
    """What the repository's own writing vouches for, read once: `known` (every word it uses), `small` (the words its
    prose writes in small letters), `plain` (those less the given names and the counties' names), `acronyms` (the
    words its prose writes only in capitals) and `pairs` (two words its prose writes side by side, one of them with a
    capital and neither a given name)."""
    global _vocab
    if _vocab is not None:
        return _vocab
    known, plain, upper, not_upper, pairs = set(), set(), set(), set(), set()
    small: dict[str, int] = {}
    for pat in PROSE:
        for path in sorted(glob.glob(os.path.join(ROOT, pat))):
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = _prose_of(fh.read())
            prev = None
            for m in WORD.finditer(text):
                w, low = m.group(0), _base(m.group(0))
                known.add(low)
                slug = _is_slug(text, m.start(), m.end())
                if not slug:
                    if w.islower():
                        plain.add(low)
                        small[low] = small.get(low, 0) + 1
                    if _in_capitals(w):
                        upper.add(_acronym(w))
                    else:
                        not_upper.add(low)
                if prev is not None and re.fullmatch(r"[ \t]*\n?[ \t]*|-", text[prev.end():m.start()]):
                    pw = prev.group(0)
                    if pw[:1].isupper() or w[:1].isupper():
                        pairs.add((_base(pw), low))
                prev = m
    for pat in CODE:
        for path in sorted(glob.glob(os.path.join(ROOT, pat))):
            with open(path, encoding="utf-8", errors="replace") as fh:
                known.update(_base(w) for w in WORD.findall(fh.read()))
    with open(os.path.join(ROOT, "platform", "bulk", "given_names.txt"), encoding="utf-8") as fh:
        given = frozenset(ln.strip() for ln in fh if ln.strip() and not ln.startswith("#"))
    with open(os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson"), encoding="utf-8") as fh:
        counties = re.findall(r'"name"\s*:\s*"([^"]+)"', fh.read())
    county_words = {_base(w) for c in counties for w in WORD.findall(c)}
    every_small = frozenset(plain)
    plain -= given
    plain -= {w for w in county_words if small.get(w, 0) < OFTEN}
    pairs = {p for p in pairs if p[0] not in given and p[1] not in given}
    _vocab = {"known": known, "small": every_small, "plain": plain, "acronyms": (upper - not_upper) - plain,
              "pairs": pairs, "given": given, "county_words": county_words}
    return _vocab


def _document_word(word: str) -> bool:
    """A word for a document, a body or a place, by the crawler's own lists: after a given name or a title it is no
    surname, and beside a name it is no part of it."""
    import build_district_rule_docs as rd
    low = _base(word)
    return rd._no_surname(low) or low in rd._A_VERSION or low in DOCUMENT


def shape(word: str) -> str:
    return re.sub(r"[a-z]", "x", re.sub(r"[A-Z]", "X", word))


_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+(?=@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
_PHONE = re.compile(r"\(?\b\d{3}\)?[-. ]\d{3}[-.]\d{4}\b")
_CREDENTIAL = re.compile(r",[ \t]*(?:P\.[ \t]?[EG]\.|Ph\.[ \t]?D\.)")


def mask(text: str, show: frozenset = frozenset()) -> str:
    """`text` with every word that may be part of a person's name shown as its shape. `show` is words in small
    letters to show whatever the rules say."""
    import build_district_rule_docs as rd
    v = vocabulary()
    known, small, plain, acronyms, pairs, given, county_words = (
        v[k] for k in ("known", "small", "plain", "acronyms", "pairs", "given", "county_words"))
    text = _EMAIL.sub(lambda m: re.sub(r"[A-Za-z]", "x", re.sub(r"\d", "9", m.group(0))), text)
    text = _PHONE.sub(lambda m: re.sub(r"\d", "9", m.group(0)), text)
    toks = list(WORD.finditer(text))
    n = len(toks)
    if not n:
        return text
    word = [m.group(0) for m in toks]
    low = [_base(w) for w in word]
    gap = [text[toks[i - 1].end():toks[i].start()] if i else "" for i in range(n)]       # what stands before word i
    slug = [word[i].islower() and _is_slug(text, toks[i].start(), toks[i].end()) for i in range(n)]
    caps = [_in_capitals(w) for w in word]
    letter = [len(_stem(w)) <= 1 for w in word]
    cand = [not letter[i] and (word[i][:1].isupper() or slug[i]) for i in range(n)]      # a name by its form
    beside = [i > 0 and re.fullmatch(_ADJ, gap[i]) is not None for i in range(n)]        # beside the word before
    acro = [(caps[i] and _acronym(word[i]) in acronyms) or (slug[i] and low[i] in acronyms) for i in range(n)]
    role = [bool(rd._ROLE_WORDS.fullmatch(low[i])) for i in range(n)]

    def paired(i: int) -> bool:
        """The docs write this word beside the one that stands beside it here."""
        if i + 1 < n and beside[i + 1] and low[i + 1] not in STOP and (low[i], low[i + 1]) in pairs:
            return True
        return beside[i] and low[i - 1] not in STOP and (low[i - 1], low[i]) in pairs

    def listed(i: int) -> bool:
        """A county's name in a list that ends in "counties" ("Reeves, Ward and Loving counties"), or a name the docs
        write before "Aquifer" or "Formation" in a list that ends in that word ("the Chicot and Evangeline
        aquifers")."""
        for j in range(i + 1, min(n, i + 13)):
            if not re.fullmatch(r",?[ \t]*\n?[ \t]*", gap[j]):
                return False
            head = LIST_HEADS.get(low[j])
            if head:
                return low[i] in county_words if head == "county" else (low[i], head) in pairs
            if not word[j][:1].isupper() and low[j] not in ("and", "or"):
                return False
        return False

    def dated(i: int) -> bool:
        after = text[toks[i].end():toks[i].end() + 6]
        before = text[max(0, toks[i].start() - 6):toks[i].start()]
        return re.match(r"\.?,?\s*\d", after) is not None or re.search(r"\d(?:st|nd|rd|th)?\s*$", before) is not None

    FIXED, SHOWN, SHAPED = 2, 1, 0
    state = []
    for i in range(n):
        lw = low[i]
        if lw in show or letter[i]:
            state.append(FIXED)
        elif not cand[i]:                       # small letters in running prose: a word the repository uses, and
            ordinary = lw in small or (lw in known and lw not in given and lw not in county_words)
            state.append(FIXED if ordinary else SHAPED)                      # no name unless its prose writes it so
        elif lw in given:
            state.append(SHAPED)
        elif lw in ALWAYS or acro[i] or (lw in MONTHS and dated(i)):
            state.append(FIXED)
        elif lw in plain:
            state.append(SHOWN)
        else:
            state.append(FIXED if paired(i) or listed(i) else SHAPED)

    def name_at(i: int, strict: bool = False) -> None:
        """Word i stands where a name's word is written, so it becomes a shape: unless it is an acronym, a word the
        caller asked to see or a word such as "the", or, where `strict` is not set, a word for a document."""
        if not (0 <= i < n) or not cand[i] or low[i] in show or low[i] in ALWAYS or low[i] in STOP or acro[i]:
            return
        if strict or not (_document_word(word[i]) or role[i]):
            state[i] = SHAPED

    def names_before(i: int) -> None:
        """The capitalised words that end at word i are a name: before "Jr.", "P.E.", or a comma and a title."""
        for _ in range(3):
            if i < 0 or not cand[i] or role[i]:
                return
            name_at(i, strict=True)
            if not (i > 0 and re.fullmatch(r"[ \t.]+", gap[i])):
                return
            i -= 1
            while i > 0 and letter[i] and re.fullmatch(r"[ \t.]+", gap[i]):       # a middle initial
                i -= 1

    for i in range(n):
        lw = low[i]
        if cand[i] and lw in given:
            j = i + 1
            while j < n and letter[j] and word[j].isupper():                          # a middle initial
                j += 1
            if j < n and re.fullmatch(r"(?:[ \t.]|[-_+]|%20)+\n?[ \t]*|\n[ \t]*", text[toks[i].end():toks[j].start()]):
                name_at(j)
            if i > 0 and re.fullmatch(r",[ \t]+", gap[i]):                            # "Example, Jane"
                name_at(i - 1)
        if not cand[i] and lw in given and state[i] == SHAPED and i + 1 < n and beside[i + 1] \
                and not letter[i + 1] and low[i + 1] not in STOP and low[i + 1] not in show \
                and not (_document_word(word[i + 1]) or role[i + 1]):
            state[i + 1] = SHAPED                                # "jane example" in a text all in small letters
        if cand[i] and lw in TITLES and i + 1 < n and re.fullmatch(r"\.?[ \t]+|[ \t]*\([ \t]*|[-_+]", gap[i + 1]):
            if cand[i + 1] and not role[i + 1] and low[i + 1] not in rd._A_VERSION:
                name_at(i + 1, strict=True)
        if letter[i] and i + 1 < n:
            if word[i].isupper() and re.fullmatch(r"\.[ \t]*|[ \t]+", gap[i + 1]):
                line_start = re.search(r"(?:^|\n)[ \t]*(?:[\d.()]+[ \t]*)?$", text[:toks[i].start()]) is not None
                two = i > 0 and letter[i - 1] and word[i - 1].isupper() and re.fullmatch(r"\.?[ \t]*", gap[i])
                us = i > 0 and (word[i - 1], word[i]) == ("U", "S")              # "U.S." is no person's initials
                if not us and (two or (gap[i + 1].startswith(".") and not line_start)):
                    name_at(i + 1)
            elif slug[i] and beside[i + 1]:                                           # "j-example-comments.pdf"
                name_at(i + 1)
        if (lw in SUFFIXES or (lw in TITLES and cand[i])) and i > 0 and re.fullmatch(r",[ \t]*", gap[i]):
            names_before(i - 1)
        if cand[i] and lw in ALSO_GIVEN and i + 1 < n and beside[i + 1] and cand[i + 1] and low[i + 1] not in STOP \
                and not (_document_word(word[i + 1]) or role[i + 1] or acro[i + 1]):
            name_at(i, strict=True)
            name_at(i + 1)
    for m in _CREDENTIAL.finditer(text):                                              # "Example, P.E."
        ends = [i for i in range(n) if toks[i].end() <= m.start()]
        if ends and not text[toks[ends[-1]].end():m.start()].strip():
            names_before(ends[-1])

    moved = True
    while moved:                      # a capitalised word beside a shape is part of the name, unless a document's word
        moved = False
        for i in range(n):
            if state[i] != SHOWN or not word[i][:1].isupper() or low[i] in STOP or low[i] in TITLES or role[i] or \
                    _document_word(word[i]):
                continue
            left = beside[i] and state[i - 1] == SHAPED and cand[i - 1]
            right = i + 1 < n and beside[i + 1] and state[i + 1] == SHAPED and cand[i + 1]
            if left or right:
                state[i] = SHAPED
                moved = True

    out, last = [], 0
    for i, m in enumerate(toks):
        out.append(text[last:m.start()])
        out.append(shape(word[i]) if state[i] == SHAPED else word[i])
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def main(argv: list[str]) -> int:
    args = list(argv)
    show: set = set()
    grep = None
    width = 240
    if "--show" in args:
        i = args.index("--show")
        j = i + 1
        while j < len(args) and not args[j].startswith("--"):
            show.add(args[j].lower())
            j += 1
        del args[i:j]
    if "--grep" in args:
        i = args.index("--grep")
        grep = re.compile(args[i + 1], re.I)
        del args[i:i + 2]
    if "--width" in args:
        i = args.index("--width")
        width = int(args[i + 1])
        del args[i:i + 2]
    shown = frozenset(show)
    if not args:
        for line in sys.stdin:
            sys.stdout.write(mask(line, shown))
        return 0
    with open(args[0], encoding="utf-8", errors="replace") as fh:
        pages = fh.read().split("\f")
    if len(pages) > 1 and not pages[-1].strip():
        pages.pop()                              # pdftotext ends the last page with a form feed too
    want: list[int] = []
    for a in args[1:]:
        lo, _, hi = a.partition("-")
        want += list(range(int(lo), int(hi or lo) + 1))
    if grep and not want:
        for i, p in enumerate(pages, 1):
            for ln in p.split("\n"):
                if grep.search(ln):
                    print(f"p.{i}: {mask(ln.strip(), shown)[:width]}")
        return 0
    for k in want or range(1, len(pages) + 1):
        print(f"===== page {k} of {len(pages)}")
        for ln in mask(pages[k - 1], shown).split("\n"):
            if ln.strip():
                print(ln.rstrip()[:width])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
