"""Index records read from document images, for counties whose clerk sent images but no index (Loving).

Input: the JSONL written by clerk.tools.ocr_pages (one line per image: path, frame count, OCR text of the first
pages). Output: the same instrument records the CSV adapters emit, so everything downstream (merge, tract links,
run sheets, leads) treats the county like any other. What comes from where:

    recording date, instrument number   the delivery's own file layout: <YYYY-MM-DD>/<YYYY>-<number>[~n].tif
                                         (exact, not OCR). "MISSINGINSNUM" files have a date but no number.
    volume / page                        "VOLUME 56, PAGE 780" stamped on page 1, when present
    document type                        the title on page 1 ("OIL, GAS AND MINERAL LEASE", "ASSIGNMENT"), else
                                         the operative words ("hereby grants, leases and lets" -> lease)
    grantor / grantee                    the book header of typed transcripts ("JOHN R DOE ET UX TO THE
                                         PURE OIL CO."), "Grantor:"/"Grantee:" blocks, or "between X ... Lessor
                                         ... and Y ... Lessee"
    legal description                    every "Section .. Block .. Survey .. Abstract" passage, through the shared
                                         legal parser; tracts are linked by the normal merge

Every record carries confidence < 1 and the flag "ocr_index", plus "ocr_no_type" / "ocr_no_parties" /
"ocr_no_legal" when a field could not be read, so the app can say which entries came from OCR and the gaps can be
sent for a second read. County options:
    ocr_dir: folder of the OCR JSONL;  files: ['*.jsonl'] with base: ocr (relative to ocr_dir)
"""
import glob, json, os, re

from ..normalize import parse_legal
from .doc_csv_index import _packed, _SECBLKL, _SURVEY_CODES

NAME = "ocr_index"

# Titles, longest first so "MEMORANDUM OF OIL AND GAS LEASE" wins over "OIL AND GAS LEASE".
_TITLES = sorted({
    "OIL, GAS AND MINERAL LEASE", "OIL AND GAS LEASE", "OIL & GAS LEASE", "PAID UP OIL AND GAS LEASE",
    "MEMORANDUM OF OIL AND GAS LEASE", "MEMORANDUM OF LEASE", "LEASE EXTENSION", "EXTENSION OF OIL AND GAS LEASE",
    "AMENDMENT OF OIL AND GAS LEASE", "AMENDMENT TO OIL AND GAS LEASE", "RATIFICATION OF OIL AND GAS LEASE",
    "RATIFICATION", "RELEASE OF OIL AND GAS LEASE", "PARTIAL RELEASE OF OIL AND GAS LEASE", "RELEASE OF LEASE",
    "PARTIAL RELEASE", "RELEASE", "ASSIGNMENT OF OIL AND GAS LEASE", "ASSIGNMENT OF OVERRIDING ROYALTY INTEREST",
    "ASSIGNMENT, CONVEYANCE AND BILL OF SALE", "ASSIGNMENT AND BILL OF SALE", "ASSIGNMENT AND CONVEYANCE",
    "PARTIAL ASSIGNMENT", "ASSIGNMENT", "CONVEYANCE", "MINERAL DEED", "MINERAL AND ROYALTY DEED", "ROYALTY DEED",
    "ROYALTY CONVEYANCE", "TERM ROYALTY DEED", "STIPULATION OF INTEREST", "WARRANTY DEED", "SPECIAL WARRANTY DEED",
    "GENERAL WARRANTY DEED", "QUITCLAIM DEED", "QUIT CLAIM DEED", "DEED WITHOUT WARRANTY", "EXECUTOR'S DEED",
    "EXECUTRIX DEED", "TRUSTEE'S DEED", "SUBSTITUTE TRUSTEE'S DEED", "GIFT DEED", "CORRECTION DEED",
    "CORRECTION MINERAL DEED", "DEED", "PATENT", "DEED OF TRUST", "RELEASE OF LIEN", "LIEN", "ABSTRACT OF JUDGMENT",
    "JUDGMENT", "AFFIDAVIT OF HEIRSHIP", "AFFIDAVIT OF FACTS", "AFFIDAVIT OF NON-PRODUCTION", "AFFIDAVIT OF PRODUCTION",
    "AFFIDAVIT OF USE AND POSSESSION", "AFFIDAVIT", "DESIGNATION OF POOLED UNIT", "DESIGNATION OF UNIT",
    "UNIT DESIGNATION", "POOLING AGREEMENT", "DECLARATION OF POOLED UNIT", "COMMUNITIZATION AGREEMENT",
    "RIGHT OF WAY", "RIGHT-OF-WAY", "PIPELINE RIGHT-OF-WAY", "EASEMENT", "SURFACE USE AGREEMENT",
    "SURFACE DAMAGE RELEASE", "SURFACE LEASE", "DIVISION ORDER", "POWER OF ATTORNEY", "LAST WILL AND TESTAMENT",
    "PROBATE", "LETTERS TESTAMENTARY", "ORDER ADMITTING WILL TO PROBATE", "BILL OF SALE", "AGREEMENT",
    "MEMORANDUM OF AGREEMENT", "OPERATING AGREEMENT", "FARMOUT AGREEMENT", "MEMORANDUM", "OPTION",
    "TOP LEASE", "SALT WATER DISPOSAL", "WATER WELL", "PLAT", "FIELD NOTES", "NOTICE", "LIS PENDENS",
    "UCC FINANCING STATEMENT", "AFFIDAVIT OF POSSESSION", "AFFIDAVIT OF POSSESSION OF LAND", "AFFIDAVIT FOR LIEN",
    "AFFIDAVIT FOR LIEN AGAINST MINERAL PROPERTY", "COMMERCIAL LEASE", "INHERITANCE TAX RECEIPT", "NOTICE OF LIS PENDENS",
    "RELEASE OF ROYALTY", "ROYALTY ASSIGNMENT", "WAIVER", "CERTIFICATE", "FINANCING STATEMENT", "MORTGAGE", "ASSUMED NAME", "MARRIAGE", "BIRTH", "DEATH",
}, key=len, reverse=True)
_TITLE_RX = re.compile(r"\b(" + "|".join(re.escape(t).replace(r"\ ", r"[\s,]+").replace(r"\,", ",?")
                                         for t in _TITLES) + r")\b")
_BODY = [(re.compile(r"GRANTS?,?\s+(?:DEMISES?,?\s+)?LEASES?,?\s+AND\s+LETS?", re.I), "OIL AND GAS LEASE"),
         (re.compile(r"\bDOES\s+HEREBY\s+(?:\w+,?\s+){0,4}ASSIGN", re.I), "ASSIGNMENT"),
         (re.compile(r"\bRELEASE[SD]?,?\s+(?:AND\s+)?(?:RELINQUISH|SURRENDER)", re.I), "RELEASE"),
         (re.compile(r"\bGRANTE?D?,?\s+SOLD\s+AND\s+CONVEYED|\bGRANT,?\s+SELL\s+AND\s+CONVEY|\bGRANT,?\s+BARGAIN,?\s+SELL", re.I), "DEED"),
         (re.compile(r"\bDEED\s+OF\s+TRUST\b", re.I), "DEED OF TRUST")]

_VOLPG = re.compile(r"\bVOL(?:UME)?\.?\s*(\d{1,4})\s*[,.]?\s*(?:PAGES?|PG)\.?\s*(\d{1,4})", re.I)
_HEADER_TO = re.compile(r"^(?:F[I1L]LE\s*[NW][O0]\.?\s*[\dA-Z-]+\.?[\s.,A-Z]{0,6}?\s)?(.{3,120}?)\s+(?:TO|T0|FO)\s+(.{3,120}?)\.?\s*(?:\(.*\))?$")
# "B&G ROYALTIES, ... hereinafter collectively referred to as “Grantor,” ... convey to TRES PRIMO PARTNERS, LLC, ..."
_UNUSED_AS_ROLE = re.compile(r"(?:^|\n\s*\n|\.\s)\s*([A-Z][^\n]{2,300}?(?:\n[^\n]{0,200}?){0,3}?)[,\s(]*(?:HEREINAFTER\s+(?:COLLECTIVELY\s+)?(?:CALLED|REFERRED\s+TO\s+(?:HEREIN\s+)?AS)\s*|COLLECTIVELY\s+)?"
                      r"[\"“”'‘’]+(GRANTORS?|ASSIGNORS?)[\"“”'‘’,]", re.I)
_CONVEY_TO = re.compile(r"\b(?:CONVEY|ASSIGN|TRANSFER|SET\s+OVER)\S*\s+(?:AND\s+\w+\s+)?(?:UNTO|TO)\s*:?\s+(.{3,200}?)"
                        r"(?:,\s*(?:A|AN|WHOSE)\b|\s+WHOSE\b|\s*\(|\s*HEREINAFTER|\n\s*\d)", re.I | re.S)
_ROLE = re.compile(r"\b(GRANTORS?|GRANTEES?|ASSIGNORS?|ASSIGNEES?|LESSORS?|LESSEES?)\s*(?:\([^)]*\))?\s*:\s*(.*)$", re.I)
_BETWEEN = re.compile(r"\bBETWEEN\s+(.{3,400}?)[,\s(]*(?:HEREINAFTER\s+(?:CALLED|REFERRED\s+TO\s+AS)\s*)?[\"“”'‘’]*LESSOR"
                      r".{0,300}?\bAND\s+(.{3,300}?)[,\s(]*(?:HEREINAFTER\s+(?:CALLED|REFERRED\s+TO\s+AS)\s*)?[\"“”'‘’]*LESSEE",
                      re.I | re.S)
_CUT = re.compile(r"\s*(?:,\s*)?(?:\bWHOSE\b|\bOF\s+\w+\s+COUNTY\b|\bA\s+(?:TEXAS|DELAWARE|NEW MEXICO|OKLAHOMA|\w+)\s+"
                  r"(?:CORPORATION|LIMITED|GENERAL|LLC|COMPANY)\b|\bP\.?\s*O\.?\s*BOX\b|\bPOST OFFICE\b|\bADDRESS\b|"
                  r"\d{3,}|\bHEREINAFTER\b|\bACTING\b|\(\s*[\"“]).*$", re.I | re.S)


_NOT_NAME = re.compile(r"\b(CONSIDERATION|HEREBY|HEREIN|HEROBY|WITNESSETH|RECEIPT|DOLLARS|SUM OF|DATED|KNOW ALL|PRESENTS|"
                       r"HEREINAFTER|SAID|WHEREAS|FILE NO|THIS|THAT|UNTO|CONVEY|SUBJECT|TERMS|SUCCESSORS|HEIRS|THROUGH|"
                       r"LANDS?|FACILITIES|COUNTY OF|NOTICE|SUITE|BOX|FLOOR|BUILDING|TO HAVE|MADE|EXECUTED|GRANTORS?|"
                       r"GRANTEES?|ASSIGNORS?|ASSIGNEES?|LESSORS?|LESSEES?|AGREES?|AGREEMENT|SHALL|WHICH|WHEREOF|PROVIDED|"
                       r"SECTION|BLOCK|SURVEY|ACRES|RECORDED|VOLUME|PAGE|INSTRUMENT|PURSUANT|DESCRIBED|FOLLOWING|"
                       r"PROPERTY|PREMISES|RIGHTS?|INTERESTS?|TITLE|ROYALT(?:Y|IES)|PIPE ?LINES?|EASEMENT|LEASE|DEED|"
                       r"ASSIGNMENT|RELEASE|AFFIDAVIT|MEMORANDUM|OF RECORD|STATE OF TEXAS|PERSONALLY|APPEARED)\b")
_NOT_NAME2 = re.compile(r"\b(HALF|THEREON|LIMITATIONS?|FOOT|FEET|WIDTH|DEPTH|CABLE|ACCEPTS?|EXISTING|REVERTING|PERMANENT|"
                        r"JANUARY|FEBRUARY|MARCH|APRIL|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER|APPURTENANCES|"
                        r"OPERATIONS?)\b")
_ENTITY = re.compile(r"\b(INC|LLC|L\.L\.C|LP|L\.P|LTD|CO|CORP|CORPORATION|COMPANY|TRUST|BANK|PARTNERS(?:HIP)?|ESTATE|"
                     r"STATE|UNIVERSITY|COUNTY|CITY|PUBLIC|ENERGY|RESOURCES|OIL|PETROLEUM|PIPELINE)\b")
_PLACE = re.compile(r"^[A-Z .]+,? (?:TEXAS|TX|NEW MEXICO|NM|OKLAHOMA|OK|COLORADO|LOUISIANA)\.?$")


def _clean(name):
    n = re.sub(r"[“”\"‘’'`]", "", name or "")
    n = re.sub(r"^\s*(?:AND|&)\s+", "", n, flags=re.I)
    n = _CUT.sub("", n)
    n = re.sub(r"[^A-Za-z0-9&.,\- ]+", " ", n)
    n = re.sub(r"\s+", " ", n).strip(" ,.-").upper()
    letters = sum(c.isalpha() for c in n)
    words = [w for w in re.split(r"[\s,]+", n) if w]
    if len(words) < 2 and not _ENTITY.search(n):
        return None                     # "LOVING", "TEXAS", "AND": one bare word is never a party
    if _NOT_NAME.search(n) or _NOT_NAME2.search(n) or _PLACE.match(n) or len(n.split()) > 10 or letters < 0.6 * len(n.replace(" ", "")):
        return None
    return n if 3 <= len(n) <= 120 and re.search(r"[A-Z]{2}", n) else None


def _split_names(s):
    """'X AND WIFE Y; Z, A WIDOW' -> separate parties (spouses stay with 'ET UX' style joins)."""
    parts = re.split(r"\s*;\s*|\s+AND\s+(?=(?:[A-Z][A-Z.]+\s){1,4}[A-Z]{2,})(?!WIFE\b|HUSBAND\b)", s or "")
    out = []
    for p in parts:
        p = re.sub(r",?\s*(?:A\s+)?(?:WIDOW(?:ER)?|FEME SOLE|SINGLE (?:WO)?MAN|HUSBAND AND WIFE|A MARRIED (?:WO)?MAN)\b.*$",
                   "", p, flags=re.I)
        c = _clean(p)
        if c:
            out.append(c)
    return out[:12]


_GENERIC = {"AGREEMENT", "NOTICE", "MEMORANDUM", "DEED", "RELEASE", "ASSIGNMENT", "CONVEYANCE", "OPTION", "AFFIDAVIT",
            "LIEN", "JUDGMENT", "PLAT", "PROBATE", "MARRIAGE", "BIRTH", "DEATH", "PATENT", "RATIFICATION"}


def doc_type(text):
    head = re.sub(r"\s+", " ", (text or "")[:2500].upper())
    head = re.sub(r"NOTICE OF CONFIDENTIALITY RIGHTS.{0,400}?(?:LICENSE NUMBER|NUMBER)\.?", " ", head)
    hits = [(m.start(), re.sub(r"[\s,]+", " ", m.group(1)).replace("OIL GAS AND MINERAL", "OIL, GAS AND MINERAL"))
            for m in _TITLE_RX.finditer(head[:1500])]
    specific = [h for h in hits if h[1] not in _GENERIC]
    body = next((t for rx, t in _BODY if rx.search(text or "")), None)
    if hits and hits[0][1] not in _GENERIC:
        return hits[0][1], 0.85
    if specific and hits and specific[0][0] - hits[0][0] < 200:
        return specific[0][1], 0.8
    if body and (not hits or hits[0][1] in ("AGREEMENT", "NOTICE", "MEMORANDUM")):
        return body, 0.65          # "THIS AGREEMENT made ... grants, leases and lets" is a lease
    if hits:
        return hits[0][1], 0.75
    if specific:
        return specific[0][1], 0.7
    return (body, 0.6) if body else (None, 0.0)


def parties(text):
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    gr, ge = [], []
    # 1. book header of typed transcripts: "FILE NO. 7624 OIL, GAS ... / MADERA ET UX TO THE PURE OIL CO."
    for l in lines[:6]:
        u = re.sub(r"\(.*?\)", "", l.upper())
        u = re.sub(r"^\W*F[I1L]LE\s*[NW][O0]\.?\s*[\dA-Z-]*\.?\s*", "", u)
        u = _TITLE_RX.sub("", u)
        m = _HEADER_TO.match(u.strip(" .,-"))
        if m and not re.search(r"\b(KNOW ALL|STATE OF|COUNTY OF|THIS|DATED|RETURN|AGREEMENT MADE)\b", u):
            g, e = _split_names(m.group(1)), _split_names(m.group(2))
            if g and e:
                return g, e, 0.75
    # 2. labelled blocks: "Grantor: ...", "Grantee: STATELINE CRUDE, LLC"
    for i, l in enumerate(lines[:80]):
        m = _ROLE.search(l)
        if not m:
            continue
        val = m.group(2).strip() or (lines[i + 1] if i + 1 < len(lines) else "")
        names = _split_names(val)
        role = m.group(1).upper()
        (gr if role.startswith(("GRANTOR", "ASSIGNOR", "LESSOR")) else ge).extend(names)
    if gr and ge:
        return gr, ge, 0.65
    # 3. deeds and assignments: "X, ... hereinafter referred to as “Grantor” ... convey to Y, a ... company"
    t = text or ""
    q = re.search(r"[\"“”'‘’]+(?:GRANTORS?|ASSIGNORS?)[\"“”'‘’,)]", t, re.I)
    m2 = _CONVEY_TO.search(t)
    g = []
    if q:
        seg = t[max(0, q.start() - 600):q.start()]
        seg = re.split(r"\n\s*\n|PRESENTS\s*:?|COUNTY OF [A-Z]+\s*§?|\bTHAT\b", seg, flags=re.I)[-1]
        g = _split_names(re.split(r",\s*(?:A|AN)\s|\bWHOSE\b|\(|\bHEREINAFTER\b", seg, flags=re.I)[0])
    e = _split_names(m2.group(1)) if m2 else []
    if g and e:
        return g, e, 0.55
    # 4. "X, hereinafter called “Lessor”" / "X, as Lessor" / "(“Owner”)" with the partner role nearby
    flat = re.sub(r"\s+", " ", t)
    def _role(words):
        out = []
        rx = re.compile(r"(?:\bTHAT\b|\bBETWEEN\b|\bAND\b|[.;:]|PRESENTS)\s*([A-Z0-9][^;:]{2,200}?)[,\s]*(?:\(\s*)?(?:HEREINAFTER\s+"
                        r"(?:COLLECTIVELY\s+)?(?:CALLED|REFERRED\s+TO\s+(?:HEREIN\s+)?AS)\s*|AS\s+)?[\"“”'‘’]*(?:%s)\b" % words, re.I)
        for m in rx.finditer(flat[:6000]):
            nm = re.split(r",\s*(?:A|AN)\s+\w|\bWHOSE\b|\bTHE UNDER|\bHEREINAFTER\b|\bDEALING\b|\bACTING\b|\(", m.group(1),
                          flags=re.I)[0]
            out += _split_names(nm)
            if out:
                break
        return out
    g4, e4 = _role("LESSORS?|GRANTORS?|ASSIGNORS?|OWNER"), _role("LESSEES?|GRANTEES?|ASSIGNEES?")
    if not e4:
        m = re.search(r"\bIN FAVOR OF\s+([A-Z][^,;]{2,100})", flat, re.I)
        e4 = _split_names(m.group(1)) if m else []
    # 5. "THAT X, the undersigned ... hereby sell, assign ... unto Y"
    if not g4:
        m = re.search(r"\bTHAT\s+([A-Z][^;:]{2,200}?)(?:,\s*(?:A|AN)\s+\w|,?\s*THE UNDER|\bWHOSE\b|\bOF THE COUNTY\b|"
                      r",?\s*HEREINAFTER|\s+(?:DOES|DO|HAS|HAVE)?\s*HEREBY\b|\(|,?\s*ACTING\b|,?\s*INDIVIDUALLY\b)"
                      r"(?=.{0,400}?\b(?:GRANT|SELL|CONVEY|ASSIGN|RELEASE|TRANSFER|QUITCLAIM)\w*\b)", flat[:4000], re.I)
        g4 = _split_names(m.group(1)) if m else []
    if not e4:
        m = re.search(r"\b(?:OVER|CONVEY|ASSIGN|TRANSFER|RELEASE|QUITCLAIM)\w*\s+(?:AND\s+\w+\s+)?UNTO\s+(?:THE\s+SAID\s+)?"
                      r"([A-Z][^;:]{2,200}?)(?:,\s*(?:A|AN)\s+\w|\bWHOSE\b|,?\s*HEREINAFTER|\(|,?\s*ALL\s+OF\b|,?\s*ITS\b|,?\s*HIS\b)",
                      flat[:5000], re.I)
        e4 = _split_names(m.group(1)) if m else []
    m = re.search(r"\bDECEASED\s*:\s*([A-Z][A-Za-z .,'-]{3,80})", flat)
    if m and not g4:
        g4 = _split_names(m.group(1))
    if g4 or e4:
        return g4, e4, 0.5 if (g4 and e4) else 0.35
    # 6. leases: "between X ... Lessor ... and Y ... Lessee"
    m = _BETWEEN.search(" ".join(lines[:60]))
    if m:
        g, e = _split_names(m.group(1)), _split_names(m.group(2))
        if g or e:
            return g, e, 0.6
    return gr, ge, 0.4 if (gr or ge) else 0.0


_LEGAL_HINT = re.compile(r"\b(SECTION|SEC\.?|BLOCK|BLK\.?|SURVEY|ABSTRACT|ABST\.?|A-\d)", re.I)


def legals(text):
    t = re.sub(r"[ \t]+", " ", text or "")
    rows, seen = [], set()
    for para in re.split(r"\n\s*\n|;\s*(?=TRACT|\n)", t):
        if not _LEGAL_HINT.search(para):
            continue
        u = re.sub(r"\s+", " ", para.upper())
        u = re.sub(r"\bSECTIONS?\b", "SEC", u)
        u = re.sub(r"\bBLOCK\b", "BLK", u)
        u = re.sub(r"\b(BLK)\s+([A-Z])\s*[-~]\s*(\d{1,3})\b", r"\1 \2\3", u)       # "Block C~25" -> C25
        u = re.sub(r"\bABSTRACT\s*(?:NO\.?|#)?\s*,?\s*(\d)", r"ABST \1", u)
        u = re.sub(r"\bA-(\d{1,5})\b", r"ABST \1", u)
        found = parse_legal(u) or _packed(u)
        found += [dict(aliquot=None, section=m.group(1), block=m.group(2), township=None, survey=None,
                       abstract=None, acres=None) for m in _SECBLKL.finditer(u)]
        # "SEC 28 ... SEC 33, BLK 76": sections before the block share it
        for m in re.finditer(r"\bSEC\s+(\d{1,3})\b(?=(?:(?!\bBLK\b).){0,120}\bBLK\s+([A-Z]?\d{1,3}[A-Z]?)\b)", u):
            found.append(dict(aliquot=None, section=m.group(1), block=m.group(2), township=None, survey=None,
                              abstract=None, acres=None))
        sv = re.search(r"\b(PUBLIC SCHOOL LAND|PSL|T\s*&\s*P\s*R\w*|H\s*&\s*G\s*N|W\s*&\s*NW|G\s*&\s*MMB\s*&\s*A|"
                       r"UNIVERSITY LANDS?|WACO AND NORTHWESTERN\w*)", u)
        survey = None
        if sv:
            code = re.sub(r"\s+", "", sv.group(1))
            if code.startswith("PUBLICSCHOOL") or code == "PSL":
                survey = "PSL"
            elif code.startswith("WACO"):
                survey = "W&NW RR CO"
            elif code.startswith("UNIVERSITY"):
                survey = "UNIVERSITY LANDS"
            else:
                survey = _SURVEY_CODES.get(re.sub(r"(?:ROAD|WAY|COMPANY)$", "", code), code)
        for r in found:
            if not (r.get("section") or r.get("abstract")):
                continue
            if survey:
                r["survey"] = survey
            k = (r.get("section"), r.get("block"))
            if k in seen:
                prev = next(x for x in rows if (x.get("section"), x.get("block")) == k)
                for f in ("abstract", "aliquot", "acres", "township"):
                    prev[f] = prev.get(f) or r.get(f)
                continue
            seen.add(k)
            rows.append(r)
    return rows[:40]


_NAME = re.compile(r"(?:^|/)(\d{4}-\d{2}-\d{2}|--)/(\d{4})-([0-9A-Z]+?)(?:~(\d+))?\.[a-z]+$", re.I)


# Which party reads are trusted (by the method that found them, see parties()). Checked on 2015 and 1975 samples:
# the labelled "Grantor: / Grantee:" blocks (0.65) and the lease opening "between X ... Lessor and Y ... Lessee"
# (0.6) are right most of the time; the other methods mostly return OCR noise or boilerplate. Untrusted reads are
# not loaded: the record says "parties_pending" until a second read (ai_dir) supplies them.
TRUSTED_PARTY_METHODS = (0.65, 0.6)
_NAME_OK = re.compile(r"^[A-Z0-9&.,'\- /]+$")


def _good_name(n):
    n = re.sub(r",?\s+AS\s*$", "", n).strip(" ,.")
    letters = sum(c.isalpha() for c in n)
    words = [w for w in re.findall(r"[A-Z]{2,}", n) if re.search(r"[AEIOUY]", w)]
    if len(n) < 4 or len(n) > 90 or letters < 0.7 * len(n.replace(" ", "")) or not words or not _NAME_OK.match(n.upper()):
        return None
    if _NOT_NAME.search(n.upper()) and not _ENTITY.search(n.upper()):
        return None
    return n


_AI = {}

_ADDRESS = re.compile(r"^\s*(?:P\.?\s*O\.?\s*BOX|\d+\s+\w+.*\b(?:ROAD|RD|STREET|ST|AVENUE|AVE|DRIVE|DR|LANE|LN|BLVD|SUITE|STE|"
                      r"HIGHWAY|HWY|PARKWAY|PKWY|WAY|PLACE|PL|COURT|CT)\b)|,\s*(?:TEXAS|TX|NEW MEXICO|NM|OKLAHOMA|OK|COLORADO|CO)\s+\d{5}"
                      r"|\b\d{5}(?:-\d{4})\b", re.I)


def ai_name(n):
    n = re.sub(r"\s+", " ", n or "").strip(" ,.;:")
    if len(n) < 2 or _ADDRESS.search(n) or re.fullmatch(r"[\d\W]+", n):
        return None
    return n


def _ai_survey(sv):
    u = re.sub(r"\bAND\b", "&", (sv or "").upper())
    u = re.sub(r"[^A-Z&]", "", u)
    if not u:
        return None
    if u.startswith(("PUBLICSCHOOL", "PSL")) or u in ("PS", "PSLS", "PSLSURVEY"):
        return "PSL"
    if u.startswith(("WNW", "W&NW", "WACO", "&NW", "WANN", "WARE", "WARD", "W&N")):
        return "W&NW RR CO"
    if u.startswith(("T&P", "TP", "TEXAS&PACIFIC", "TEXASANDPACIFIC")):
        return "T&P RR CO"
    if u.startswith(("H&GN", "HGN")):
        return "H&GN RR CO"
    if u.startswith(("H&TC", "HTC")):
        return "H&TC RR CO"
    if u.startswith(("G&MMB", "GMMB")):
        return "G&MMB&A"
    if u.startswith("UNIVERSITY") or u in ("UL", "ULS"):
        return "UNIVERSITY LANDS"
    if u.startswith(("CCSD", "CCSDRGNG")):
        return "CCSD&RGNG RR CO"
    return re.sub(r"\s+", " ", sv.upper()).strip(" .,") or None


def _ai_secs(txt):
    """'7, 8, 11 and 12' -> ['7','8','11','12'];  '10-12' -> 10..12;  '15' -> ['15']"""
    out = []
    for part in re.split(r"\s*(?:,|&|\bAND\b|;)\s*", str(txt or "").upper()):
        part = re.sub(r"^(?:SECTIONS?|SEC\.?)\s*", "", part.strip())
        m = re.fullmatch(r"(\d{1,3})\s*-\s*(\d{1,3})", part)
        if m and 0 <= int(m.group(2)) - int(m.group(1)) <= 40:
            out += [str(i) for i in range(int(m.group(1)), int(m.group(2)) + 1)]
        elif re.fullmatch(r"\d{1,3}[A-Z]?", part):
            out.append(part.lstrip("0") or "0")
    return out


def ai_legals(items):
    rows, seen = [], set()
    for l in items or []:
        if not isinstance(l, dict):
            continue
        blk = re.sub(r"[^A-Z0-9]", "", str(l.get("block") or "").upper()) or None
        ab = re.sub(r"\D", "", str(l.get("abstract") or "")) or None
        sv = _ai_survey(l.get("survey"))
        al = re.sub(r"\s+", "", str(l.get("aliquot") or "").upper()) or None
        raw_ac = str(l.get("acres") or "").strip()
        m_ac = re.fullmatch(r"(\d{1,6}(?:\.\d+)?)\s*(?:ACRES?|AC\.?|ACS)?", raw_ac.upper())
        ac = float(m_ac.group(1)) if m_ac else None   # anything else ("3.8e+21", "640 more or less") is dropped
        if ac is not None and not (0 < ac < 100000):     # misread acreage (one read gave 3.8e21): drop it
            ac = None
        secs = _ai_secs(l.get("section")) or ([None] if ab else [])
        for sec in secs:
            k = (sec, blk, ab, sv)
            if k in seen:
                continue
            seen.add(k)
            rows.append(dict(aliquot=al, section=sec, block=blk, township=None, survey=sv, abstract=ab,
                             acres=ac if len(secs) == 1 else None))
    return rows[:40]


def _ai_reads(cfg):
    """Second reads by a language model, keyed by image path: {rel: {doc_type, grantors, grantees, legals, volume, page}}."""
    d = (cfg or {}).get("ai_dir")
    if not d or d in _AI:
        return _AI.get(d, {})
    out = {}
    for f in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
        for line in open(f, encoding="utf8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("rel") and not r.get("error"):
                out[r["rel"]] = r
    _AI[d] = out
    return out


def extract(path, ctx, emit):
    stats = dict(rows=0, unparsed=0, skipped=0, examples=[], ai=0, parties_kept=0)
    ai = _ai_reads((ctx or {}).get("cfg"))
    for n, line in enumerate(open(path, encoding="utf8"), 1):
        stats["rows"] += 1
        r = json.loads(line)
        rel = r["rel"]
        m = _NAME.search(rel)
        if not m:
            stats["unparsed"] += 1
            if len(stats["examples"]) < 3:
                stats["examples"].append(rel)
            continue
        day, year, num, dup = m.groups()
        missing = num.upper().startswith("MISSING")
        key = "%s-%s%s" % (year, "X" + day.replace("-", "") if missing else num.lstrip("0") or num,
                           "~" + dup if dup else "")
        pages = r.get("text") or []
        t1 = pages[0] if pages else ""
        both = "\n".join(pages)
        typ, tc = doc_type(t1)
        # the clerk's own label: "2012-0642 LM" beside the number, or the e-recording stamp
        # "FILED AND RECORDED ELECTRONIC RECORD / 2024-1023 / ASSIGNMENT"
        if not missing:
            lab = re.search(r"\b%s\s*-\s*0*%s\s*\n?\s*([A-Z][A-Z ,&'/-]{1,60}?)\s*(?:\n|$)" % (year, re.escape(num.lstrip("0") or num)),
                            t1[:1500])
            if lab and lab.group(1).strip() not in ("PAGE", "PAGES", "FILED", "RECORDED"):
                typ, tc = lab.group(1).strip(), 0.95
        g, e, pc = parties(t1)
        if pc in TRUSTED_PARTY_METHODS:
            g = [x for x in (_good_name(n) for n in g) if x]
            e = [x for x in (_good_name(n) for n in e) if x]
        else:
            g, e = [], []
        legs = legals(both)
        vp = _VOLPG.search(t1[:1500])
        flags = ["ocr_index"]
        a = ai.get(rel)
        if a:
            stats["ai"] += 1
            flags.append("ai_read")
            g = [x for x in (ai_name(n) for n in (a.get("grantors") or [])) if x] or g
            e = [x for x in (ai_name(n) for n in (a.get("grantees") or [])) if x] or e
            if a.get("doc_type") and not typ:
                typ, tc = a["doc_type"].upper(), 0.8
            # the second read's tracts are cleaner than the regex read of noisy OCR: use them when it found any
            legs = ai_legals(a.get("legals")) or legs
            pc = max(pc, 0.7)
        stats["parties_kept"] += bool(g or e)
        if missing: flags.append("no_inst_number")
        if r.get("error"): flags.append("unreadable")
        if not typ: flags.append("ocr_no_type")
        if not (g or e): flags.append("parties_pending")
        if not legs: flags.append("ocr_no_legal")
        conf = round(0.3 + 0.25 * tc + 0.25 * pc + (0.2 if legs else 0), 2)
        emit(dict(kind="instrument", series="OPR", inst_key=key,
                  inst_number=None if missing else "%s-%s" % (year, num.lstrip("0") or num),
                  volume=vp.group(1) if vp else None, page=vp.group(2) if vp else None,
                  inst_type_raw=typ or "UNKNOWN", recorded_date=None if day == "--" else day, instrument_date=None,
                  description=re.sub(r"\s+", " ", t1)[:2000], source_page=n, confidence=conf,
                  flags=";".join(flags),
                  parties=[["grantor", x] for x in g] + [["grantee", x] for x in e],
                  legals=legs, refs=[], lots=[], image_rel=rel, pages=r.get("frames"), related_doc=None))
    return stats
