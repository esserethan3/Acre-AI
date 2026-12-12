"""Normalizers shared by every county: instrument types, names, dates, legal
descriptions and book/page references.

These are written once. A county config can add instrument-type overrides, but
the parsing rules themselves should not fork per county; when a new county
writes something differently, extend the rule here and the old counties keep
passing (tests/test_normalize.py holds the examples).
"""
import re
from datetime import date, datetime

# --------------------------------------------------------------------------- names
_DROP = re.compile(r"[^A-Z0-9& ]+")
_WS = re.compile(r"\s+")
ENTITY = re.compile(
    r"\b(LLC|L L C|LP|L P|LLP|INC|CORP|CORPORATION|COMPANY|CO|TRUST|TRST|TR|LTD|"
    r"PARTNERSHIP|PRTS|PARTNERS|ROYALT\w*|MINERALS?|OIL|GAS|ENERGY|RESOURCES|"
    r"OPERATING|PETROLEUM|PETRO|E&P|BANK|ESTATE|EST|FOUNDATION|CHURCH|UNIVERSITY|"
    r"ASSN|ASSOCIATION|PROPERTIES|INVESTMENTS?|HOLDINGS|FUND|GP|COUNTY|STATE|CITY|"
    r"PUBLIC|DISTRICT|ISD|AUTHORITY|RAILWAY|RAILROAD|RY|SYSTEMS?|SERVICES)\b")


# Capacity words the index appends to a name. They say how the party signed,
# not who it is, so they come off the grouping key (the raw name keeps them).
_ROLE = re.compile(r"(?:\s+(?:IN RE|AKA|FKA|NKA|DECD EST|DECD|TTEE|TRUSTEE|INDIV|IND EXEC|"
                   r"IND EXE|IND EX|INDEP EXEC|EXEC|EXECUTRIX|ADMR|AIF|AG|MP|GP|SUCC|SUCC TTEE|"
                   r"ET UX|ETUX|ET AL|ETAL|ET VIR|AS|AND|&|I|IN|INDIV & IND EXEC|INDIV & IND EXE))+$")


def norm_name(s):
    """Grouping key: uppercase, punctuation out (& kept), spaces folded, and
    trailing capacity words dropped. 'Doe, J.D.' -> 'DOE J D';
    'DOE, JOHN INDIV & IND EXEC' -> 'DOE JOHN'."""
    s = _DROP.sub(" ", (s or "").upper().replace(",", " "))
    s = _WS.sub(" ", s).strip()
    return _ROLE.sub("", s).strip() or s


def is_entity(s):
    return bool(ENTITY.search(norm_name(s)))


# --------------------------------------------------------------------------- dates
_MDY = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\s*$")


def parse_date(v, century_hint=None):
    """MM/DD/YYYY strings, Excel datetimes, or None. Two-digit years take the
    century from century_hint (e.g. 1900 for a 1921-1935 index book)."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    m = _MDY.match(str(v))
    if not m:
        return None
    mo, d, y = (int(x) for x in m.groups())
    if y < 100:
        if century_hint is None:
            return None
        y += century_hint
    try:
        return date(y, mo, d)
    except ValueError:
        return None


# --------------------------------------------------------------- instrument types
# Ordered rules: first match wins. Raw types arrive truncated to ten characters
# by most clerk systems ("DESIGN_POO", "MIN & ROYA"), so patterns match prefixes.
# (pattern, canonical, category)
TYPE_RULES = [
    # --- seen in Martin's 1993-2026 index; common clerk abbreviations
    (r"^(C/?C|E/C) ?AFFT ?H|^AFFT ?H", "AFFIDAVIT_OF_HEIRSHIP", "PROBATE"),
    (r"^(C/?C|E/C) ?(PROB|WILL|LET)|^CCPROB|^E/C PROB", "PROBATE_RECORD", "PROBATE"),
    (r"^(C/?C ?POA|STAT ?DUR|DUR ?POA)", "POWER_OF_ATTORNEY", "OTHER"),
    (r"^(C/?C ?AFF)", "AFFIDAVIT", "AFFIDAVIT"),
    (r"^(AMND ?& ?RAT|RAT)", "RATIFICATION", "LEASE"),
    (r"^(AMND ?(EXT ?)?O|AEOGML|AMND ?OGL|AMND ?OGML|EXT ?OG|MOD ?& ?EXT|AGR ?EXT ?PR|AMND ?EXT)", "LEASE_AMENDMENT", "LEASE"),
    (r"^(MOGML|MEM ?PLE|MTPLE|MEM ?O ?G)", "MEMO_OIL_GAS_LEASE", "LEASE"),
    (r"^(OGML|PD ?UP ?OG)", "OIL_GAS_LEASE", "LEASE"),
    (r"^(PRL|PART ?REL ?[LO]|PARTIAL ?REL.*(L|O)$)", "LEASE_RELEASE", "LEASE"),
    (r"^(DECL ?POOL|PAA$|POOL)", "POOLING_DESIGNATION", "POOLING"),
    (r"^(MRC|MROR|M ?& ?R|CORR ?MIN|CORR ?MD|MSWD|STIP ?INT)", "MINERAL_ROYALTY_DEED", "CONVEYANCE"),
    (r"^(CORR ?ASG|TERM ?ASG|PARTIAL ?AS)", "ASSIGNMENT", "ASSIGNMENT"),
    (r"^(GD$)", "GIFT_DEED", "CONVEYANCE"),
    (r"^(DIST ?DEED|SPEC ?WARR|SPECIAL ?W|GEN ?WARR|DEED ?W/?O ?W)", "WARRANTY_DEED", "CONVEYANCE"),
    (r"^(PL ?EASE|PL ?ROW|PEROW|PEA$|SURF ?EASE|ELECT ?ROW)", "EASEMENT_SURFACE", "SURFACE"),
    (r"^(UCC|ABSTRACT ?J|STATE ?TAX|FEDERAL ?TA|TX ?HOME ?EQ|TRANSF ?LIE|NOT ?(CS ?)?LIE|ACL$)", "LIEN_OR_JUDGMENT", "LIEN"),
    (r"^(APPT ?SUB)", "FORECLOSURE", "LIEN"),
    (r"^(FULL ?REL|PARTIAL ?RE|PART ?REL)", "RELEASE", "RELEASE"),
    (r"^(1ST|2ND|3RD) ?(AMND ?D|SUPP)", "DEED_OF_TRUST", "LIEN"),
    (r"^(AMN?D ?DESIG)", "POOLING_DESIGNATION", "POOLING"),
    (r"^(DEED ?REL)", "LIEN_RELEASE", "RELEASE"),
    (r"^(AMN?D_?DESIG|AMEND.*DESIG|DESIG|DESIGN|UNIT ?DES|POOL|UNITIZ|PSA|PROD.*SHAR)", "POOLING_DESIGNATION", "POOLING"),
    (r"^(RATIF|RAT )", "RATIFICATION", "LEASE"),
    (r"^(MEMO.?(OF)?.?OGL|MEMO.?(OF)?.?(O&G|OIL)|MEMO.?LEASE|MEMO_OGL)", "MEMO_OIL_GAS_LEASE", "LEASE"),
    (r"^(OGL|O&G|O & G|OIL ?& ?GAS|OIL GAS|OIL AND GAS|LEASE O|PAID UP|MEMO PD UP)", "OIL_GAS_LEASE", "LEASE"),
    (r"^(EXT.*LEASE|LEASE EXT|EXTENSION|AMEND.*LEASE|AMD.*OGL|AMEND OGL|LEASE AM)", "LEASE_AMENDMENT", "LEASE"),
    (r"^(REL.*(OGL|O&G|OIL|LEASE)|SURR|PART.*REL.*LEASE)", "LEASE_RELEASE", "LEASE"),
    (r"^(ASG.*ORR|ASSIGN.*ORR|ORRI|OVERRID|ASG ORR)", "ORRI_ASSIGNMENT", "ASSIGNMENT"),
    (r"^(ASG|ASSIGN|ASGN|PART.*ASG|ABOSCON|ASG_&_BOS)", "ASSIGNMENT", "ASSIGNMENT"),
    (r"^(MIN.*ROY|MINERAL|MIN DEED|MIN &|ROY.*DEED|ROYALTY|ROY O/R|NPRI|TERM ROY)", "MINERAL_ROYALTY_DEED", "CONVEYANCE"),
    (r"^(GEN.?WD|WARRANTY|WD|W/D|WARR|SPEC.*WD|SP.*WD|SWD|DEED W|GEN_WD)", "WARRANTY_DEED", "CONVEYANCE"),
    (r"^(QC|QUIT|Q/C)", "QUITCLAIM", "CONVEYANCE"),
    (r"^(DEED.?(&|AND).?CON|CONVEY|DEED_&_CON|CONV)", "CONVEYANCE", "CONVEYANCE"),
    (r"^(GIFT|DEED OF GIFT)", "GIFT_DEED", "CONVEYANCE"),
    (r"^(EXEC.*DEED|EXECUTOR|ADMIN.*DEED|TRUSTEE.*DEED|TRUST.*DEED|SHERIFF|TAX DEED|TAX SALE|CORR.*DEED|CORRECT)", "FIDUCIARY_OR_CORRECTION_DEED", "CONVEYANCE"),
    (r"^(PARTIT)", "PARTITION", "CONVEYANCE"),
    (r"^(DEED|DD)$|^DEED ", "DEED", "CONVEYANCE"),
    (r"^(AFF.*HEIR|HEIRSHIP|AOH|AFFID.*HEIR)", "AFFIDAVIT_OF_HEIRSHIP", "PROBATE"),
    (r"^(PROBATE|PRB|WILL|LETTERS|LET TEST|MUNIMENT|CERT.*PROB|DET.*HEIR|JUDG.*HEIR)", "PROBATE_RECORD", "PROBATE"),
    (r"^(DT|DOT|DEED OF TR|DEED_OF_TR|MTG|MORTGAGE|AMEND DT|1ST_SUPP|2ND_SUPP|SUPP.*M)", "DEED_OF_TRUST", "LIEN"),
    (r"^(REL.*DT|REL DT|REL_LIEN|REL.*LIEN|RELEASE.*LIEN|DEED_REL|REL.*V.?L|REL OF V|PARTIAL REL)", "LIEN_RELEASE", "RELEASE"),
    (r"^(ABS.*JUD|AJ|JUDG|FED.*LIEN|FTL|STATE.*LIEN|STL|TAX LIEN|MECH|ML|LIEN|NOT_CS_LIE|CHILD)", "LIEN_OR_JUDGMENT", "LIEN"),
    (r"^(REL|RELEASE)", "RELEASE", "RELEASE"),
    (r"^(ROW|R/W|EASE|PIPELINE|PIPE|RIGHT.*WAY|SURFACE|SUA|AMD SURFAC|DAMAGE)", "EASEMENT_SURFACE", "SURFACE"),
    (r"^(AFF|AFFID)", "AFFIDAVIT", "AFFIDAVIT"),
    (r"^(PLAT|REPLAT|AMEND.*PLAT)", "PLAT", "OTHER"),
    (r"^(POA|POWER)", "POWER_OF_ATTORNEY", "OTHER"),
    (r"^(MD|MOA|MEMO)", "MEMORANDUM", "OTHER"),
    (r"^(FORECL|SUB.*TR|SUBST)", "FORECLOSURE", "LIEN"),
    (r"^(PATENT|PAT$)", "PATENT", "CONVEYANCE"),
    (r"^(CONTRACT|AGREE|AGMT|JOA|OPERAT)", "AGREEMENT", "OTHER"),
]
_TYPE_RX = [(re.compile(p), c, g) for p, c, g in TYPE_RULES]


def classify_type(raw, overrides=None):
    """(canonical, category) for a raw instrument type, or ('UNKNOWN', 'OTHER')."""
    # underscores and spaces are interchangeable in clerk abbreviations
    key = _WS.sub(" ", (raw or "").upper().replace("_", " ").strip())
    if not key:
        return "UNKNOWN", "OTHER"
    if overrides and key in overrides:
        return tuple(overrides[key])
    for rx, canon, cat in _TYPE_RX:
        if rx.search(key):
            return canon, cat
    return "UNKNOWN", "OTHER"


# ---------------------------------------------------------------- legal descriptions
_ALIQ = r"(?:(?:[NSEW]{1,2}|NE|NW|SE|SW)/[24](?:\s+(?:OF\s+)?(?:[NSEW]{1,2})/[24])*)"
_ALIQS = _ALIQ + r"(?:\s*(?:,|&|AND)\s*" + _ALIQ + r")*"
_SEC = re.compile(
    r"(?P<aliq>" + _ALIQS + r"\s+(?:OF\s+)?)?\bSECS?\.?\s*(?P<secs>\d{1,3}[A-Z]?(?:\s*(?:,|&|AND|-)\s*\d{1,3}(?![\d.]|\s*A(?:C|CS|CRES)?\b)[A-Z]?)*)")
_BLK = re.compile(r"\bBL(?:K|OCK)S?\b\.?\s*(?P<blk>[A-Z]?\d{0,3}[A-Z]?\d{0,2})\b"
                  r"(?:\s*,?\s*(?P<twp>T\s*-?\s*[0-9IL]{1,2}\s*-?\s*[NS]))?")
_TWP = re.compile(r"\bT\s*-?\s*([0-9IL]{1,2})\s*-?\s*([NS])\b")
_ABST = re.compile(r"\bA(?:BSTRACT|BST|BS)?\.?\s*-?\s*(?:NO\.?\s*)?(?P<nums>\d{1,5}(?:\s*(?:,|&|AND)\s*\d{1,5})*)")
_ACRES = re.compile(r"(?P<ac>\d{1,5}(?:\.\d+)?)\s*(?:AC|ACS|ACRES|A)\b")
_LOT = re.compile(r"\bLOTS?\b")
_SURVEYS = [("T&P", re.compile(r"\bT\s*&\s*P\b|\bT&P\b|\bRR\b")),
            ("B&C", re.compile(r"\bB\s*&\s*C\b")),
            ("ULS", re.compile(r"\bULS\b|UNIVERSITY")),
            ("CSL", re.compile(r"\bCSL\b|SCHOOL LAND")),
            ("G&MMB&A", re.compile(r"G\s*&\s*MMB"))]


def _twp(raw):
    if not raw:
        return None
    m = _TWP.search(raw.upper())
    if not m:
        return None
    n = m.group(1).replace("I", "1").replace("L", "1")
    return "T%s%s" % (int(n), m.group(2))


def parse_legal(desc):
    """Every Sec/Blk(/Twp) tract a description names.

    Returns a list of dicts: aliquot, section, block, township, survey, abstract,
    acres. Lot-and-block town descriptions are skipped (no survey tract).
    'W/2 SEC 10 & W/2 SEC 3 BLK 34 T-2-N' -> two rows, block 34, township T2N.
    """
    d = _WS.sub(" ", (desc or "").upper())
    if not d or d.startswith("SEE "):
        return []
    out = []
    survey = next((name for name, rx in _SURVEYS if rx.search(d)), None)
    abst_hits = []                                   # (position, [numbers])
    for m in _ABST.finditer(d):
        # 'BLK A 12' is a block letter followed by a number, not abstract 12
        if re.search(r"BL(?:K|OCK)\s*$", d[:m.start()]):
            continue
        abst_hits.append((m.start(), re.split(r"\s*(?:,|&|AND)\s*", m.group("nums"))))
    acres = None
    am = _ACRES.search(d)
    if am:
        try:
            acres = float(am.group("ac"))
        except ValueError:
            pass
    groups = []                                      # (end position, [row indexes])
    pos = 0
    for bm in _BLK.finditer(d):
        before = d[pos:bm.start()]
        pos = bm.end()
        if _LOT.search(before[-40:]):            # LOT 5 BLK 3 SKY ESTS ADDN
            continue
        block = bm.group("blk")
        if not block:
            continue
        twp = _twp(bm.group("twp") or d[bm.end():bm.end() + 10])
        rows = []
        for sm in _SEC.finditer(before):
            aliq = (sm.group("aliq") or "").replace(" OF ", " ").strip() or None
            if aliq:
                aliq = re.sub(r"\s*(?:,|&|AND)\s*", " & ", aliq)
            for sec in re.split(r"\s*(?:,|&|AND)\s*", sm.group("secs")):
                nums = [sec]
                if "-" in sec:                   # SECS 3-5 means 3,4,5
                    a_, _, b_ = sec.partition("-")
                    nums = ([str(n) for n in range(int(a_), int(b_) + 1)]
                            if a_.isdigit() and b_.isdigit() and 0 < int(b_) - int(a_) < 20 else [a_])
                for n in nums:
                    rows.append(len(out))
                    out.append(dict(aliquot=aliq, section=n.lstrip("0") or n, block=block,
                                    township=twp, survey=survey, abstract=None))
        if rows:
            groups.append((bm.end(), rows))
    # Abstracts attach to the tract group printed just before them: "SEC 4 BLK 35
    # T-1-N ABST 776". A list pairs in order when the counts match; a single
    # abstract after a single-section group takes it. Anything else is left
    # unattached rather than guessed.
    loose = []
    for p_, nums in abst_hits:
        prior = [g for g in groups if g[0] <= p_]
        if prior:
            rows = [i for i in prior[-1][1] if out[i]["abstract"] is None]
            secs = {out[i]["section"] for i in rows}
            if rows and len(nums) == len(rows):
                for i, n in zip(rows, nums):
                    out[i]["abstract"] = n
                continue
            if rows and len(nums) == 1 and len(secs) == 1:
                for i in rows:
                    out[i]["abstract"] = nums[0]
                continue
        loose += nums
    if loose and out:
        free = [r for r in out if r["abstract"] is None]
        if len(free) == len(loose):
            for r, n in zip(free, loose):
                r["abstract"] = n
    elif loose:
        out = [dict(aliquot=None, section=None, block=None, township=None,
                    survey=survey, abstract=n) for n in loose]
    for r in out:
        r["acres"] = acres if len(out) == 1 else None
    return out


# --------------------------------------------------------------------- references
_REF = re.compile(r"\b(OPR|OP|DR|OGL|DT|PM|DCM|VOL)\b\s*(\d{1,4}\s*[-/]\s*\d{1,4}(?:\s*,\s*\d{1,4}\s*[-/]\s*\d{1,4})*)")
_VP = re.compile(r"(\d{1,4})\s*[-/]\s*(\d{1,4})")
REF_SERIES = {"OP": "OGL", "VOL": "DR"}   # Martin writes 'OP 29-444' for oil & gas


def parse_refs(desc, series_alias=None):
    """('OPR','855','652') for each 'REF OPR 855-652' style citation."""
    alias = dict(REF_SERIES, **(series_alias or {}))
    out = []
    for m in _REF.finditer((desc or "").upper()):
        ser = alias.get(m.group(1), m.group(1))
        for v, p in _VP.findall(m.group(2)):
            out.append((ser, v.lstrip("0") or v, p.lstrip("0") or p))
    return out


# ------------------------------------------------------- town lots and blocks
# Town and subdivision lots: "LOTS 1-2 BLK 7 OT", "LOT 6 BLK 1 BUFFALO ADDN",
# "N/33' LOT 11 & LOT 12 BLK 7 OT STANTON". These never reach a survey tract,
# so they get their own key: subdivision + block + lot.
_LOTS = re.compile(r"\bLOTS?\s+((?:\d{1,4}[A-Z]?(?:\s*(?:-|,|&|AND|THRU|THROUGH)\s*(?:LOTS?\s+)?)?)+)")
_SUBBLK = re.compile(r"\bBL(?:K|OCK)S?\b\.?\s*(?P<blk>[A-Z]?\d{1,4}[A-Z]?|[A-Z])\b")
_PART = re.compile(r"(?:\b[NSEW]{1,2}\s*/?\s*\d+(?:\.\d+)?\s*'|\b[NSEW]{1,2}/[2-9]|\bPT\b|\bPART\b|\bOUT OF\b)\s*(?:OF\s+)?$")
_SUB_END = re.compile(r"\s*(?:,|;|\(|\bREF\b|\bSEC\b(?=\s*\d+(?:\s*(?:&|,|AND)\s*\d+)*\s+BL(?:K|OCK))|\bT-\d|\bABST\b|\bA-\d|\bLOTS?\b|\bBLK\b|\bAC\b|\bVOL\b|\bOPR\b|\bDR\b|$)")
TOWNS = ("STANTON", "ACKERLY", "TARZAN", "LENORAH", "BREEDLOVE", "MARTIN COUNTY")
_SUB_WORDS = [(r"\bO ?T\b", "ORIGINAL TOWN"), (r"\bORIG(?:INAL)? TOWN\b", "ORIGINAL TOWN"),
              (r"\bESTS?\b", "ESTATES"), (r"\bPL\b", "PLACE"), (r"\bHGTS?\b|\bHIGHTS\b", "HEIGHTS"),
              (r"\bN\b", "NORTH"), (r"\bS\b", "SOUTH"), (r"\bE\b", "EAST"), (r"\bW\b", "WEST"),
              (r"\b1ST\b", "FIRST"), (r"\b2ND\b", "SECOND"), (r"\b3RD\b", "THIRD")]
_SUB_DROP = re.compile(r"\b(?:ADDN|ADDITION|ADD|SUBDIVISION|SUBD|SUB|S/D|THE|OF|TO|CITY|TOWN OF|REPLAT|"
                       r"CORRECTION PLAT|CORR PLAT|PLAT|UNIT)\b")


def _expand_lots(txt):
    out = []
    txt = re.sub(r"\bLOTS?\b", " ", txt)
    for a, sep, b in re.findall(r"(\d{1,4})([A-Z]?)(?:\s*(?:-|THRU|THROUGH)\s*(\d{1,4}))?", txt):
        if b and 0 < int(b) - int(a) < 60:
            out += [str(n) for n in range(int(a), int(b) + 1)]
        else:
            out.append(str(int(a)) + sep)
    return out


def sub_key(name):
    """Subdivision name -> (key, town). 'OT STANTON' and 'ORIGINAL TOWN' both
    give key 'ORIGINAL TOWN'; the town is returned separately so Stanton's and
    Ackerly's original towns are not confused when both sides name one."""
    s = _WS.sub(" ", re.sub(r"[^A-Z0-9 ]", " ", (name or "").upper())).strip()
    town = next((t for t in TOWNS if re.search(r"\b%s\b" % t, s)), None)
    for t in TOWNS:
        s = re.sub(r"\b%s\b" % t, " ", s)
    for rx, rep in _SUB_WORDS:
        s = re.sub(rx, rep, s)
    s = _SUB_DROP.sub(" ", s)
    s = re.sub(r"\bSEC(?:TION)? (\d+)\b", r"SEC \1", s)
    return _WS.sub(" ", s).strip(), town


def parse_lots(desc, lot_after_block=False):
    """Lot/block/subdivision references. Returns dicts with lot, part (a piece
    of the lot), block, subdivision (as written), sub_key, town. Clerk index
    lines put LOT before BLK; CAD legals sometimes put it after the subdivision
    ('BLK 1 LINK ADDN LOT 1'), which lot_after_block=True also accepts."""
    d = _WS.sub(" ", (desc or "").upper().replace("/ ", " "))
    out = []
    prev = 0
    for bm in _SUBBLK.finditer(d):
        before = d[prev:bm.start()]
        rest = d[bm.end():]
        endm = _SUB_END.search(rest)
        subname = rest[:endm.start()].strip(" ,") if endm else rest.strip()
        # every LOT clause since the previous block: "LOT 9 & 10 S/10' LOT 11 BLK 7"
        seg = before
        found = [(m.group(0), seg[:m.start()]) for m in _LOTS.finditer(seg)]
        if found and len(seg) - seg.rfind(found[-1][0]) - len(found[-1][0]) >= 12:
            found = []                    # the last LOT clause is too far from this BLK
        if not found and lot_after_block:
            after = rest[endm.start():] if endm else ""
            am = _LOTS.match(after.strip())
            if am:
                found = [(am.group(0), "")]
        prev = bm.end()
        if not found or not subname or re.match(r"^T\s*-?\s*\d", subname):
            continue                      # "BLK 36 T-1-S" is a survey block, not a subdivision
        key, town = sub_key(subname)
        if not key:
            continue
        for lots_txt, part_ctx in found:
            part = bool(_PART.search(part_ctx[-20:]))
            for n in _expand_lots(lots_txt):
                out.append(dict(lot=n, part=part, block=bm.group("blk"), subdivision=subname,
                                sub_key=key, town=town))
    seen, uniq = set(), []
    for r in out:
        k = (r["lot"], r["block"], r["sub_key"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq
