"""Pull survey legal descriptions (section, block, township; abstract) out of free text, OCR-tolerant.

Handles the forms the Martin deed records use: "Section 12, Block 39, T-1-S", "Sec. 7, Blk. 36, Twp. 2 N",
"all of Section Number Forty seven (47) in Block number Thirty six (36) Tsp 4 North", "Survey No. 20,
Township 2 North, Block 36". Number words are turned into digits first. Town lots ("Lot 4 in Block 30")
are not matched because a section or survey number must come first.
"""
import re

UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
         "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
NW = r"(?:%s)" % "|".join(sorted(list(UNITS) + list(TENS), key=len, reverse=True))


def _words_to_num(m):
    w = re.split(r"[\s\-]+", m.group(0).lower())
    n = 0
    for x in w:
        n += TENS.get(x, 0) + UNITS.get(x, 0)
    return str(n) if n else m.group(0)


def normalize(t):
    t = re.sub(r"\b(%s)(?:[\s\-]+(%s))?\s*\(\s*(\d{1,3})\s*\)" % (NW, NW), r"\3", t, flags=re.I)   # "Thirty six (36)" -> 36
    t = re.sub(r"\b%s(?:[\s\-]+%s)?\b" % (NW, NW), _words_to_num, t, flags=re.I)                      # "Forty seven" -> 47
    t = re.sub(r"\(\s*(\d{1,3})\s*\)", r"\1", t)                                                      # "(36)" -> 36
    return t


NO = r"(?:\s*(?:no\.?|number|#)\s*)?"
SEC = r"\b(?:sec(?:tion|tlon|ticn)?s?|survey|sur)\.?" + NO + r"\s*(\d{1,3})\b"
BLK = r"\b(?:block|blk|bk|biock|blook)\.?" + NO + r"\s*([A-Z]?\d{1,3}[A-Z]?)\b"
TWP = r"(?:[\s,.;]{0,4}(?:in\s+)?(?:t(?:wp|sp|ownship|owaship|ownshlp)?\.?\s*-?\s*(\d)\s*-?\s*(n|s)(?:orth|outh)?\b))?"
PAT = re.compile(SEC + r"[\s,.;]{0,6}(?:in\s+|of\s+)?(?:the\s+)?" + BLK + TWP, re.I)
PAT2 = re.compile(BLK + TWP + r"[\s,.;]{0,6}(?:in\s+|of\s+)?" + SEC, re.I)
PAT3 = re.compile(r"t(?:wp|sp|ownship)\.?\s*-?\s*(\d)\s*-?\s*(n|s)(?:orth|outh)?\b[\s,.;]{0,6}" + BLK + r"[\s\S]{0,80}?" + SEC, re.I)
ABS = re.compile(r"\b(?:abstract|abst|abs)\.?\s*(?:no\.?\s*)?-?\s*(\d{1,4})\b", re.I)


KEY = re.compile(r"bl[o0c]{1,2}k|\bblk\b|\babst|abstract", re.I)


def refs(text):
    """-> (set of (block_key, section), set of abstract numbers). block_key = block + 'T<n><N|S>' when given."""
    if not text or not KEY.search(text):
        return set(), set()
    t = normalize(text)
    out, abst = set(), set()
    for m in PAT.finditer(t):
        out.add((m.group(2).upper() + ("T%s%s" % (m.group(3), m.group(4)[0].upper()) if m.group(3) else ""), m.group(1)))
    for m in PAT2.finditer(t):
        out.add((m.group(1).upper() + ("T%s%s" % (m.group(2), m.group(3)[0].upper()) if m.group(2) else ""), m.group(4)))
    for m in PAT3.finditer(t):
        out.add((m.group(3).upper() + "T%s%s" % (m.group(1), m.group(2)[0].upper()), m.group(4)))
    for m in ABS.finditer(t):
        abst.add(m.group(1))
    return out, abst
