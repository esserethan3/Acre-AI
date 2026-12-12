"""Town-lot keys shared by the appraisal roll (CAD) and the clerk index, so a house lot finds its recorded documents.

    sub_key("KERMIT O/T") == sub_key("KERMIT TOWN OF") == sub_key("Kermit Original") -> ("ORIGINAL", "KERMIT")
    sub_key("FIRST ADDITION TO THE CITY OF KERMIT") == sub_key("KERMIT 1 ADDN") -> ("FIRST", "KERMIT")
    sub_key("VEST PLACE 2") -> ("VEST 2", None)
"""
import re

TOWNS = ("KERMIT", "WINK", "STANTON", "ACKERLY", "TARZAN", "LENORAH", "BREEDLOVE")
ORD = {"1": "FIRST", "1ST": "FIRST", "2": "SECOND", "2ND": "SECOND", "3": "THIRD", "3RD": "THIRD", "4": "FOURTH", "4TH": "FOURTH"}
DROP = {"ADDN", "ADDITION", "ADD", "ADDT", "SUBD", "SUBDIVISION", "SUB", "SD", "REPLAT", "REVISED", "CITY", "TOWN", "OF", "TO",
        "THE", "PLACE", "PL", "TX", "TEXAS", "AMENDED", "AMD", "UNIT", "SEC", "SECTION", "TRACT", "TR", "ESTATES", "EST", "ESTS",
        "ALL", "EXC", "EXCEPT", "LOT", "LOTS", "LT", "LTS", "BLK", "BLOCK", "PT", "PART"}


def sub_key(name):
    s = (name or "").upper().replace("O/T", " ORIGTOWN ").replace("&", " ")
    s = re.sub(r"^\s*K\s*-\s*", "KERMIT ", s)          # CAD shorthand: "K- Plaza", "W- ORIGINAL"
    s = re.sub(r"^\s*W\s*-\s*", "WINK ", s)
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    toks = s.split()
    town = next((t for t in toks if t in TOWNS), None)
    had_add = any(t.startswith("ADD") for t in toks)
    orig = any(t in ("ORIGTOWN", "ORIGINAL", "ORIG", "OT") for t in toks)
    rest = [t for t in toks if t not in TOWNS and t not in DROP and t not in ("ORIGTOWN", "ORIGINAL", "ORIG", "OT")]
    # a lot range spilling into the name ("LOTS 1 -16 EAST ADDN" -> "16 EAST"): drop leading numbers before a word
    while len(rest) > 1 and rest[0].isdigit() and any(re.search(r"[A-Z]{2}", t) and t not in ORD for t in rest[1:]):
        rest = rest[1:]
    if not rest or (len(rest) == 1 and rest[0] in ORD and not had_add):
        key = "ORIGINAL" + (" " + rest[0].rstrip("NDSTRH") if rest else "")
    elif len(rest) == 1 and rest[0] in ORD:
        key = ORD[rest[0]]
    else:
        key = " ".join(ORD.get(t, t) if i == 0 else t for i, t in enumerate(rest))
        if orig:
            key = "ORIGINAL " + key
    if not toks:
        return None, None
    return key.strip(), town


def expand_lots(txt):
    """'13-14' -> 13,14; '1,2 & 4' -> 1,2,4; '7, 8' -> 7,8. Partial-lot dimensions (E50'X75') are skipped."""
    out = []
    t = re.sub(r"\b[NSEW]{1,2}\s*\d+(?:\.\d+)?'?(?:\s*X\s*\d+(?:\.\d+)?')?", " ", (txt or "").upper())
    t = re.sub(r"\d+(?:\.\d+)?'", " ", t)
    for a, b in re.findall(r"\b(\d{1,4})(?:\s*-\s*(\d{1,4}))?\b", t):
        if b and 0 < int(b) - int(a) < 80:
            out += [str(n) for n in range(int(a), int(b) + 1)]
        else:
            out.append(str(int(a)))
    return list(dict.fromkeys(out))


_LT = re.compile(r"\b(?:ALL\s+)?LO?TS?\s+((?:[NSEWX/0-9.' ]*?(?:OF\s+)?)?\d{1,4}[A-Z]?(?:\s*(?:-|,|&|AND|THRU)\s*\d{1,4}[A-Z]?)*)", re.I)


def cad_lots_inline(legal):
    """Martin-style CAD legal: 'LT 5 BLK 2 CLARDY ADDN', 'W/2 LT 14-16 BLK 35 OT', 'LTS 3-6 OT BLK 12 ACKERLY',
    'LT 3 & E/40 LT 4 BLK 2 GRAVES ADDN', 'ALL BLK 21 OT' (every lot in the block -> lots ['*'])."""
    u = re.sub(r"\s+", " ", (legal or "").upper().replace("\r", " ").replace("\n", " ")).strip()
    if not u or u.startswith("SEC ") or not re.search(r"\bBLK\b|\bBLOCK\b", u):
        return None
    m = re.search(r"\bBL(?:OC)?K\s+([A-Z]?\d{0,4}[A-Z]?)\b", u)
    if not m or not m.group(1):
        return None
    before, block, after = u[:m.start()], m.group(1), u[m.end():].strip()
    lots = []
    for lm in _LT.finditer(before):
        lots += [x for x in expand_lots(lm.group(1)) if x not in lots]
    if not lots and re.match(r"^\s*ALL\b", before):
        lots = ["*"]
    if not lots:
        return None
    # subdivision: what follows the block; else what sits between the lots and BLK ("LTS 3-6 OT BLK 12 ACKERLY")
    lead = re.sub(r".*\bLO?TS?\s+\d[\d,&-]*(?:\s*(?:&|AND|,|-)\s*\d[\d-]*)*\b", "", before).strip()
    lead = re.sub(r"^(?:ALL|EXC\S*)\b\s*", "", lead)
    sub = (lead + " " + after).strip() if lead and not re.search(r"\d(?!ST|ND|RD|TH)", lead) else after
    sub = re.sub(r"^\d+\s+", "", sub)          # 'BLK A 23 EAST ADDN' keeps 'EAST ADDN'
    if not re.search(r"[A-Z]{2}", sub):
        return None
    return lots, block, sub


def cad_lots(legal):
    """Winkler CAD legal: '<lots>    <block>    <SUBDIVISION>' on the first line, sometimes 'OF 7-9' carrying the
    lots on the second. Returns (lots, block, subdivision) or None for rural/acreage parcels."""
    lines = [l.strip() for l in (legal or "").replace("\r", "").split("\n")]
    if not lines or not lines[0]:
        return None
    first = lines[0]
    if re.search(r"\bPSL\b|\bSEC\b|G&MMB|T&P|\bSUR\b|\bABST?\b", first.upper()):
        return None
    if len(lines) > 1 and re.match(r"^SEC\b", lines[1].upper()):
        return None                                   # "162  B-11  P H HILL / SEC 12": abstract, block, survey
    parts = re.split(r"\s{2,}", first)
    if re.search(r"\b(?:LO?TS?|ALL)\b.*\bBL(?:OC)?K\b|\bBL(?:OC)?K\b", first.upper()) and re.search(r"\bLO?TS?\b|^ALL\b", first.upper()):
        return cad_lots_inline(legal)
    if len(parts) >= 3:
        lots_txt, block, sub = parts[0], parts[1], " ".join(parts[2:])
    else:
        m = re.search(r"\bLOTS?\s+(.*?)\s+BL(?:OC)?K\s+(\S+)\s+(.*)$", first, re.I)
        if not m:
            return None
        lots_txt, block, sub = m.group(1), m.group(2), m.group(3)
    lots = expand_lots(lots_txt)
    if len(lines) > 1:
        m = re.match(r"^(?:OF|&|AND)\s+([\d ,&-]+?)(?:\s{2,}|$)", lines[1].upper())
        if m:
            lots += [x for x in expand_lots(m.group(1)) if x not in lots]
    block = re.sub(r"[^A-Z0-9]", "", block.upper()).lstrip("0") or block.upper()
    if not lots or not block or not re.search(r"[A-Z]", sub.upper()):
        return None
    return lots, block, sub.strip()
