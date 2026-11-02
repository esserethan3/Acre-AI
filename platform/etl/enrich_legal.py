#!/usr/bin/env python3
"""
enrich_legal — parse LEGAL_DESC and ambiguous owner names at county scale,
regex first, Claude Batch API for the residue.

    python3 platform/etl/enrich_legal.py --county Burnet --dry-run
    python3 platform/etl/enrich_legal.py --county Burnet --submit
    python3 platform/etl/enrich_legal.py --county Burnet --collect msgbatch_...

WHY. The legal description is the only CAD column that names the PLAT a lot
came from — "KINGSLAND ESTATES UNIT 2, LOT 14, BLK 3" — and plat identity is
what the pre-1988 legacy-lot carveats in Llano and Burnet turn on: a lot in a
subdivision platted before Jan 1 1988 can take an OSSF at sizes the modern
floors forbid. 86.8% of StratMap parcels carry a LEGAL_DESC nobody parses.
Owner names get one pass too, but only the ambiguous residue: entity markers
(LLC, LTD, TRUST...) are regex work and stay regex work.

DISCIPLINE. Everything the model produces is recorded with source
"claude-batch-extraction" and its own confidence, never above 0.75 — model
output is a reading of a string, not a record check. Estate/heirs signals are
extracted honestly and feed the engine's existing SENSITIVE quarantine; they
never raise a score. Refused or unparseable items stay None — unknown widens
bands, exactly like every other connector.

COST. Descriptions are deduplicated (subdivision phrasing repeats thousands
of times) and packed ~40 per request. Batch API halves token rates; effort
"low" keeps thinking spend proportionate to an extraction task. --dry-run
prints the exact request count and a cost estimate before anything is sent.

DO NOT USE stated_acres TO VALIDATE CAD ACREAGE. Measured 2026-08-26 across
7,863 leads whose legal states an acreage: 32.7% disagree with the CAD acreage
by 25% or more, and 1,610 by 3x or more. Three causes were found and fixed —
mobile-home label digits read as acreage ("LABEL NTA1864810 ... ACRES 3.96"),
figures the deed SUBTRACTS ("LOT 1 * LESS N .005AC"), and multi-component
descriptions where no single figure is the total. What remains is composite
descriptions without an ampersand ("LOT 19 GLENLAKE PHS 1 ABS 165 SUR 542
COLE J P ACR .005" — a platted lot plus a sliver out of a survey), which
cannot be told from a genuine total like "LOT PT OUTLOT 26 (AB 495 SUR 14),
3.0 ACRES" without reading the plat. stated_acres is DESCRIPTIVE METADATA —
useful for identifying a tract, worthless as a measurement. parcel.gross_acres
from the geometry remains the only acreage the pipeline computes with.

Input : cad_local/<County>.json produced by txgio_pull.py (carries _legal/_owner)
Output: cad_local/<County>.enrichment.json — keyed by APN, join-ready
"""

from __future__ import annotations
import argparse, json, os, re, sys


def _cad_load(path):
    """County files may be gzipped at rest (platform/bulk/cadio); sniff, never assume."""
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "cadio", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "bulk", "cadio.py"))
    _m = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_m)
    return _m.load(path)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

MODEL = "claude-fable-5"
BATCH_IN_PER_M, BATCH_OUT_PER_M = 5.00, 25.00     # USD, Batch API (50% of list)
CHUNK = 40                                        # legal descriptions per request

# ---------------------------------------------------------------- regex pass --

# How Texas CADs actually write it, measured on Llano's 33k strings: "LT" and
# "LTS" outnumber "LOT", lot ids are alphanumeric with dash suffixes (2040-A,
# W6006, plain H), ranges use "&" and "-", partial interests say "PT OF", and
# the subdivision name is whatever precedes the lot/block token. Still strict
# where it matters: no lot/block/abstract anchor at all -> the model, never a
# guess. On real Llano data this clears ~90% where the LOT-only draft cleared 22%.
_LOT = re.compile(                                    # \s* : Guadalupe glues "LOT17"
    r"\b(PT\s+OF\s+|PART\s+OF\s+)?L(?:O?TS?|OTS?)\.?\s*(?:(PT|PART)(?:\s+OF)?\s+)?"
    r"([A-Z]?\d+(?:-?[A-Z0-9]{1,4})?\b|[A-Z]{1,2}(?:-[A-Z0-9]{1,3})?\b)"  # 14, 21-B, W6006, H, ZZ-R
    # range items must not be the integer half of an acreage ("LOT 12, 1.5 ACRES")
    r"((?:\s*[-&,]\s*(?:[A-Z]?\d+(?:-?[A-Z0-9]{1,4})?\b(?!\.\d)|[A-Z]\b))*)", re.I)
# Llano files subdivision TRACTS the way others file lots: "HI LINE POINT TR 4
# 7.800 AC", "ROCKY MOUNTAIN RANCH PT OF TR 3  0.511 AC". Head-first ONLY — a
# string that OPENS with "PT OF TR ..." has no subdivision and stays with the
# model (there is a test holding that door shut).
_TRACT = re.compile(
    r"\b(PT\s+OF\s+|PART\s+OF\s+)?TR(?:ACTS?)?\.?\s+"
    r"([A-Z]?\d+(?:-?[A-Z0-9]{1,4})?\b|[A-Z]{1,2}(?:-[A-Z0-9]{1,3})?\b)", re.I)
_BLK = re.compile(r"\b(?:BLK|BLOCK)\.?\s+([A-Z]?\d{0,4}[A-Z]?)\b", re.I)
_ABS = re.compile(r"\b(?:ABS(?:T|TRACT)?)\.?\s*#?\s*(\d+)", re.I)
# both orders occur: "10.006 ACRES" (Kendall) and "ACRES 1.94" (Medina/Blanco);
# Gillespie writes bare-point integers ("5. ACRES") and Travis bare-point
# fractions (".1040 AC" — the lookbehind keeps that from reading as 1,040 ac)
# The number must not be glued to letters: Medina writes mobile-home labels as
# "LABEL NTA1864810 ... ACRES 3.96", and reading the label as "1864810 ACRES"
# claimed a 1.8-million-acre lot. Hence the letter in the lookbehind.
_ACRES = re.compile(r"(?<![A-Za-z0-9.])(\d*\.?\d+)\.?\s*AC(?:RE)?S?\b"
                    r"|\bACR(?:ES)?\s+(\d*\.?\d+)", re.I)
# An acreage the deed SUBTRACTS is not the parcel's acreage: "LOT 1 * LESS N
# .005AC" is a lot minus a strip, not a 0.005-acre lot.
_SUBTRACTED = re.compile(r"\b(?:LESS|SAVE|EXCEPT|EXC)\b[^,;]{0,20}$", re.I)

def _acres_of(text: str):
    # A COMPOSITE description enumerates components, not a total: "LOT 15
    # GLENLAKE PHS 1 & ABS 165 SUR 542 COLE J P ACR .004" is a platted lot PLUS
    # a 0.004-acre sliver out of a survey, and "LOT 204A & .009 AC OF LOT 202 &
    # 1.504 ACR OF LOT 203" is three pieces. Reading the first figure as the
    # parcel's acreage produced 6,000x errors against the CAD acreage. Where the
    # description does not state ONE total, the honest answer is None.
    hits = [m for m in _ACRES.finditer(text)
            if not _SUBTRACTED.search(text[:m.start()])]
    if len(hits) > 1:
        return None                       # several components, no stated total
    for m in hits:
        # a figure joined by "&" is being ADDED to something else, so it is a
        # component too, however lonely it looks
        if re.search(r"&\s*$|\bAND\s+$", text[:m.start()]) or re.search(
                r"&[^&]{0,40}$", text[:m.start()]):
            return None
        return float(m.group(1) or m.group(2))
    # Atascosa ends many strings with bare acreage and no keyword at all:
    # "NATASCOSA COLONY FARMS LOT PT OF 14 & 15 86.07". Only a trailing,
    # end-anchored decimal qualifies — lot ids are never decimals.
    t = re.search(r"\s(\d{1,4}\.\d+)\s*$", text)
    return float(t.group(1)) if t else None

# Abstract-prefixed survey tracts — the dominant residue in Kendall, Medina,
# Atascosa and Blanco, four spellings of the same thing:
#   Kendall : "A10985 - SURVEY 214 H J GRAHAM 10.006 ACRES"
#   Medina  : "A0775 L. A. PATILLO SURVEY 91; 9.99 ACRES"
#   Atascosa: "ABS A00839 T THOMAS SV 513 1/2,5.0 ACRES"
#   Blanco  : "ABS A0930 SURVEY 126 H. BECKMAN,ACRES 5.14"
# Blanco also files under two-letter abstract volumes ("ABS AK0572 SURVEY 45")
# and Comal writes the dash INSIDE the id with elastic spacing ("A-577
# SUR-594", "A- 5 SUR- 3").
# The separator is a dash or nothing — never a bare space, or "A 100 OAKS
# SUBDIVISION LOT 4" would be read as abstract 100.
_ABS_HEAD = re.compile(r"^\s*(?:ABS\.?\s+)?A(?:SF|F|[A-Z])?(?:\s*-\s*)?0*(\d+)\b\s*-?\s*", re.I)
_SURVEY_NO = re.compile(r"\b(?:SURVEY|SUR|SV)[\s\-]*\(?\s*([A-Z0-9][\d/ ]{0,8})\)?", re.I)
_UNIT = re.compile(r"\b(?:UNIT|SEC(?:TION)?|PHASE|PH)\.?\s+([A-Z0-9]{1,6})\b", re.I)

# Guadalupe's CAD keys its fields with colons: "LOT: 149 BLK: ADDN: OAK
# VILLAGE NORTH 0.5000 AC" / "ABS: 467 SUR: ARCHIE R EGGLESTON 25.0000AC".
_KLOT  = re.compile(r"\bLOT:\s*([A-Z0-9/-]+)", re.I)
_KBLK  = re.compile(r"\bBLK:\s*(?!ADDN\b)([A-Z0-9-]{1,5})\b", re.I)
_KADDN = re.compile(r"\bADDN:\s*([^=]+?)(?:\s{3,}|\s+\d+\.\d+\s*ACS?\.?|\s+MH=|\s+LN\d|$)", re.I)
_KSUR  = re.compile(r"\bSUR:?\s+(.+?)(?:\s+(\d+\.\d+)\s*ACS?\.?|\s{3,}|$)", re.I)


def regex_parse(legal: str) -> dict | None:
    """Structured read of an unambiguous legal description, or None."""
    if not legal or len(legal) > 300:
        return None
    if "LOT:" in legal.upper() or "ABS:" in legal.upper():
        klot, kaddn = _KLOT.search(legal), _KADDN.search(legal)
        if klot and kaddn and len(kaddn.group(1).strip()) >= 3:
            kblk = _KBLK.search(legal)
            kac = _ACRES.search(legal)
            return {"kind": "platted_lot", "subdivision": kaddn.group(1).strip().title(),
                    "lot": klot.group(1), "block": kblk.group(1) if kblk else None,
                    "abstract": None,
                    "stated_acres": _acres_of(legal),
                    "partial_interest": bool(re.search(r"PT OF|1/2 OF|OF;", legal, re.I)) or None,
                    "_how": "regex"}
        # Guadalupe also writes lots with NO ADDN: field — the name just
        # follows the lot (and optional BLK:) values: "LOT:  9  GREENS @
        # RIVER OAK SUB", "LOT: 213 BLK:  LAKE RIDGE VILLAGE 1  0.5580 AC."
        if klot:
            body = re.split(r"\s+\d+\.\d+\s*ACS?\.?|\s+MH=|\s+LN\d", legal)[0]
            blk2 = None
            mb = re.search(r"\bBLK:\s*(\d{1,4}|[A-Z]{1,2}\d{0,3})?\s+(?=[A-Z@])",
                           body, re.I)
            if mb:
                name, blk2 = body[mb.end():], mb.group(1)
            else:
                ml = re.match(r"^\s*LOT:\s*((?:PT\s+OF\s+)?[0-9A-Z/\-]+"
                              r"(?:\s*[,&]\s*(?:PT\s+OF\s+)?[0-9A-Z/\-]+)*)\s+",
                              body, re.I)
                name = body[ml.end():] if ml else None
            name = (name or "").strip(" .,-")
            # "LOT: PT OF 113, ..." — the lot is 113, not the word PT
            lot_field = legal.split(":", 1)[1]
            mlot = (re.search(r"\d+[A-Z]?(?:-[A-Z0-9]{1,4})?", lot_field)
                    or re.search(r"\b(?!PT\b|OF\b)[A-Z]\b", lot_field))
            if len(name) >= 3 and not name.replace(" ", "").isdigit() and mlot:
                return {"kind": "platted_lot", "subdivision": name.title(),
                        "lot": mlot.group(0), "block": blk2, "abstract": None,
                        "stated_acres": _acres_of(legal),
                        "partial_interest": bool(re.search(r"PT OF", legal, re.I)) or None,
                        "_how": "regex"}
        kab = re.search(r"\bABS:\s*(\d+)", legal, re.I)
        ksur = _KSUR.search(legal)
        if kab:
            kac = _ACRES.search(legal)
            out = {"kind": "survey_tract",
                   "subdivision": None, "lot": None, "block": None,
                   "abstract": kab.group(1),
                   "stated_acres": _acres_of(legal), "_how": "regex"}
            if ksur and len(ksur.group(1).strip()) >= 3:
                out["survey"] = ksur.group(1).strip().title()
            return out
        return None
    # Williamson keys every legal to a filing id and stops there:
    #   "S6072 - Forest Creek Ph 3 Revised"     (plat: subdivision identity ONLY
    #                                            — no lot, block, or acres)
    #   "AW0556 - Stubblefield, W. Sur."        (survey, same scheme)
    # The plat id is not a lot number and nothing here claims one: the kind
    # says plat_reference, and lot stays None on purpose.
    mw = re.match(r"^\s*[SC]\d{1,6}\s*-\s*(\S.{2,}?)\s*$", legal)
    if mw:
        return {"kind": "plat_reference", "subdivision": mw.group(1).title(),
                "lot": None, "block": None, "abstract": None,
                "stated_acres": None, "_how": "regex"}
    mws = re.match(r"^\s*A[A-Z]?0*(\d+)\s*-\s*(\S.{2,}?)[\s,]*SUR(?:VEY)?\.?\s*$",
                   legal, re.I)
    if mws:
        return {"kind": "survey_tract", "subdivision": None, "lot": None,
                "block": None, "abstract": mws.group(1),
                "survey": mws.group(2).strip().title(),
                "stated_acres": None, "_how": "regex"}
    # Real County positional style: "<SUBDIVISION ... UNIT TWO>  64 5.3800 [ACRES]"
    # — name ending in a UNIT word, then a bare lot number, then acreage.
    # The county's OTHER positional style ("138 6 M.H. COWAN 50.61" — bare
    # survey/abstract numbers with no labels) is genuinely ambiguous and is
    # deliberately LEFT for the model: guessing which number is which is how
    # bad joins are born.
    mu = re.match(r"^\s*(.+?\bUNIT\s+\w+)\s+(\d+[A-Z]?)\s+(\d*\.\d+)", legal, re.I)
    if mu:
        return {"kind": "platted_lot", "subdivision": mu.group(1).strip().title(),
                "lot": mu.group(2), "block": None, "abstract": None,
                "stated_acres": float(mu.group(3)), "_how": "regex"}
    # abstract-prefixed survey tract (see _ABS_HEAD above) — checked before the
    # generic patterns because "SURVEY 214 H J GRAHAM 10.006 ACRES" contains
    # nothing the lot/block matchers can anchor on, and the generic _ABS wants
    # a bare "ABS 214" spelling these counties never use.
    # Gillespie's founding grants: "G E CO 380 2.525[, -HOMESITE-]" — German
    # Emigration Company survey number, then acreage, then an optional note.
    mg = re.match(r"^\s*G\s*E\s*CO\s+(\d+)\s+(\d*\.?\d+)\b", legal, re.I)
    if mg:
        return {"kind": "survey_tract", "subdivision": None, "lot": None,
                "block": None, "abstract": None, "survey": mg.group(1),
                "stated_acres": float(mg.group(2)), "_how": "regex"}
    mh = _ABS_HEAD.match(legal)
    if mh:
        rest = legal[mh.end():]
        # Gillespie tail form: grantee name then a bare survey number —
        # "ABS A0694 S B TURNER 19, -M/H ONLY HOMESITE-..."
        mn = re.match(r"^[A-Z .&']{3,}?\s+(\d+)\b", rest)
        if _SURVEY_NO.search(legal) or _ACRES.search(legal) or mn:
            sv = _SURVEY_NO.search(legal)
            out = {"kind": "survey_tract", "subdivision": None, "lot": None,
                   "block": None, "abstract": mh.group(1),
                   "stated_acres": _acres_of(legal), "_how": "regex"}
            if sv:
                out["survey"] = sv.group(1).strip()
            elif mn:
                out["survey"] = mn.group(1)
            return out
    lot, blk, ab = _LOT.search(legal), _BLK.search(legal), _ABS.search(legal)
    ac = _ACRES.search(legal)
    # Travis (and other urban CADs) write it BACKWARDS: "LOT 19 BLK 42 MUELLER
    # SEC V" — the subdivision comes after the tokens, not before. Strip any
    # leading zip code, and when the string OPENS with the lot token, read the
    # name from the tail instead of the head.
    body = re.sub(r"^\s*\d{5}\s+", "", legal)
    lot2 = _LOT.search(body)
    if lot2 and lot2.start() == 0:
        blk2 = _BLK.search(body)
        tail_from = max(lot2.end(), blk2.end() if blk2 else 0)
        tail = body[tail_from:].strip(" ,.-")
        if len(tail) >= 3 and not tail.isdigit():
            out = {"kind": "platted_lot", "subdivision": tail.title(),
                   "lot": lot2.group(3), "block": (blk2.group(1) or None) if blk2 else None,
                   "abstract": ab.group(1) if ab else None,
                   "stated_acres": _acres_of(legal),
                   "_how": "regex"}
            if lot2.group(1) or lot2.group(2):
                out["partial_interest"] = True
            if lot2.group(4) and lot2.group(4).strip():
                out["lot_range"] = (lot2.group(3) + lot2.group(4)).replace(" ", "")
            return out
    if lot or blk:
        anchor = min(x.start() for x in (lot, blk) if x)
        head = legal[:anchor].strip(" ,.-")
        # the unit/section token belongs to the subdivision name, keep it there
        if len(head) >= 3 and not head.isdigit():
            out = {"kind": "platted_lot", "subdivision": head.title(),
                   "lot": lot.group(3) if lot else None,
                   "block": (blk.group(1) or None) if blk else None,
                   "abstract": ab.group(1) if ab else None,
                   "stated_acres": _acres_of(legal),
                   "_how": "regex"}
            if lot and (lot.group(1) or lot.group(2)):
                out["partial_interest"] = True
            if lot and lot.group(4) and lot.group(4).strip():
                out["lot_range"] = (lot.group(3) + lot.group(4)).replace(" ", "")
            return out
    # Austin original-city outlots: "[portion] OLT 61 DIVISION B [ADDN name]" —
    # ".1040 AC OF OLT 61 DIVISION B", "K C OLT 55&56 DIV A SPILLAR & GREENWOOD
    # ADDN", "50 X 150 FT OLT 50 DIVISION A". The division letter IS the plat
    # identity when no addition name follows; a dimensioned or "OF" prefix
    # means a carved portion, which is flagged like a partial interest.
    mo = re.search(r"\bOLTS?\s+(\d+[A-Z]?)((?:\s*[-&]\s*\d+[A-Z]?)*)"
                   r"\s+DIV(?:ISION)?\.?\s+([A-Z]\b|\d+)\s*(.*)$", legal, re.I)
    if mo:
        tail = mo.group(4).strip(" ,.-")
        sub = (tail.title() if len(tail) >= 3 and not tail.isdigit()
               else f"Division {mo.group(3).upper()}")
        out = {"kind": "platted_lot", "subdivision": sub,
               "lot": "OLT " + mo.group(1).upper(), "block": None,
               "abstract": None, "stated_acres": _acres_of(legal),
               "_how": "regex"}
        if mo.group(2).strip():
            out["lot_range"] = ("OLT " + mo.group(1) + mo.group(2)).replace(" ", "")
        if re.search(r"\bOF\s+OLT|\bFT\s+OLT|'", legal[:mo.start() + 4], re.I):
            out["partial_interest"] = True
        return out
    # subdivision tracts (see _TRACT above): only when a real subdivision name
    # precedes the token — an opening "PT OF TR ..." stays with the model
    tr = _TRACT.search(legal)
    if tr and not lot and not blk:
        head = legal[:tr.start()].strip(" ,.-")
        if len(head) >= 3 and not head.isdigit() and not ab:
            out = {"kind": "platted_lot", "subdivision": head.title(),
                   "lot": tr.group(2), "block": None, "abstract": None,
                   "stated_acres": _acres_of(legal), "_how": "regex"}
            if tr.group(1):
                out["partial_interest"] = True
            return out
    if ab and not lot:
        return {"kind": "survey_tract", "subdivision": None, "lot": None,
                "block": None, "abstract": ab.group(1),
                "stated_acres": _acres_of(legal), "_how": "regex"}
    # Condo / townhome units, last because a lot-anchored parse always wins:
    #   Hays : "WHITE ROCK CONDOMINIUMS, UNIT 904, 20% COMMON AREA INTEREST"
    #   Llano: "THE OAKS CONDO HORSESHOE BAY BLDG B UNIT 208",
    #          "BAYSIDE TH HORSESHOE BAY 15060-1"  (TH = townhome, id trails)
    #   Travis reversed: "UNT 14 OWNERS CLUB AT BARTON CREEK CONDOMINIUM ..."
    # The complex name is the identity; the unit id rides separately. A common-
    # area interest percentage is normal condo ownership, not a partial flag.
    if re.search(r"\b(?:CONDO(?:MINIUMS?|S)?|TOWNHOMES?|TH)\b", legal, re.I):
        mu2 = re.match(r"^\s*UNT\s+([A-Z0-9-]+)\s+(.{6,}?)\s*$", legal, re.I)
        if mu2:
            return {"kind": "condo_unit", "subdivision": mu2.group(2).title(),
                    "lot": None, "block": None, "abstract": None,
                    "unit": mu2.group(1), "stated_acres": _acres_of(legal),
                    "_how": "regex"}
        cut = re.search(r"[,\s]+(?:UNIT|UNT|BLDG|BUILDING|NO)\b"
                        r"|\s+\d{1,6}(?:-[A-Z0-9]{1,4})?\s*$", legal, re.I)
        name = (legal[:cut.start()] if cut else legal).strip(" ,.-")
        mtok = re.search(r"\b(?:UNIT|UNT|NO)\.?\s+([A-Z0-9][A-Z0-9-]{0,7})\b",
                         legal, re.I)
        mtail = re.search(r"(\d{1,6}(?:-[A-Z0-9]{1,4})?)\s*$", legal)
        unit = mtok.group(1) if mtok else (mtail.group(1) if mtail else None)
        if len(name) >= 8 and not name.isdigit():
            return {"kind": "condo_unit", "subdivision": name.title(),
                    "lot": None, "block": None, "abstract": None, "unit": unit,
                    "stated_acres": _acres_of(legal), "_how": "regex"}
    return None

# Owner-name ambiguity worth a model call. Entity markers are already regex
# (landingest._looks_entity), and "SMITH JOHN & JANE" is just a couple —
# multiple_parties by regex, no tokens spent. The model only sees the shapes
# regex genuinely calls wrong: succession and fiduciary language.
_OWNER_MULTI = re.compile(r"&|\bAND\b|\bET\s?UX\b|\bET\s?VIR\b", re.I)
_OWNER_AMBIG = re.compile(
    r"\bET\s?AL\b|\bESTATE\b|\bHEIRS?\b|\bTRUSTEE?S?\b|\bC/?O\b|\bLIFE\s+EST"
    r"|\bDECEASED\b|\bSURVIVOR", re.I)


# ------------------------------------------------------------- batch build ----

SYSTEM = """You extract structured facts from Texas county appraisal records.
Answer ONLY from the text given; never guess a value the text does not state.
For each numbered LEGAL description return: kind (platted_lot | survey_tract |
condo | other), subdivision (name as written, title case, or null), lot, block,
abstract (number or null), stated_acres (number or null).
For each numbered OWNER name return: is_entity (company/org, not a person),
is_trust, multiple_parties (two or more distinct persons/parties),
estate_or_heirs_signal (estate, heirs, deceased, life-estate language).
Return JSON: {"legals": [{"i": n, ...}...], "owners": [{"i": n, ...}...]}."""


def subdivision_of(legal) -> str | None:
    """The plat name inside a legal description, and NOTHING else — for the
    lead exports, whose popup names a parcel by its subdivision and falls back
    to its APN.

    Three exporters were writing `rec["_legal"]` into that field: the appraisal
    district's whole description, byte for byte, on 142,647 features across 471
    built map products. The popup then rendered forty characters of it as the
    lead's title. Owner names, mailing addresses, situs and legal descriptions
    do not leave the county file; a plat name is a public filing and is what
    the popup was designed to receive.

    Returns None for anything the parser cannot read as a plat name, which is
    the safe direction: an unnamed lead falls back to its APN.

    IT IS NOT IDEMPOTENT, and that matters for any repair run over an artifact
    rather than over the roll. "Oak Hills Estates" is a plat name, not a legal
    description, so a second pass returns None and the name is gone. Repairing
    the 471 built exports in place did exactly that to the one county already
    re-exported through the fixed code — 74 plat names wiped, restored by a
    clean re-export. A repair pass must decide from the ROLL ("is this value
    the raw _legal for this account?"), which is decidable and idempotent, not
    from the value in front of it."""
    try:
        parsed = regex_parse(str(legal or "")) or {}
    except Exception:                       # a parser fault must not leak the input
        return None
    name = parsed.get("subdivision")
    return name.strip() or None if isinstance(name, str) else None


def build_requests(legals: list[str], owners: list[str]) -> list[dict]:
    reqs = []
    for start in range(0, len(legals), CHUNK):
        chunk = legals[start:start + CHUNK]
        lines = "\n".join(f"L{i}: {t}" for i, t in enumerate(chunk))
        reqs.append({
            "custom_id": f"legal-{start}",
            "params": {
                "model": MODEL, "max_tokens": 4000,
                "system": SYSTEM,
                # Fable: thinking is always on; effort scales it to the task.
                # NOTE: server-side `fallbacks` is rejected on the Batches API —
                # refusals are handled per-item at collect time instead.
                "output_config": {"effort": "low"},
                "messages": [{"role": "user",
                              "content": f"LEGAL descriptions:\n{lines}"}]}})
    for start in range(0, len(owners), CHUNK):
        chunk = owners[start:start + CHUNK]
        lines = "\n".join(f"O{i}: {t}" for i, t in enumerate(chunk))
        reqs.append({
            "custom_id": f"owner-{start}",
            "params": {
                "model": MODEL, "max_tokens": 3000,
                "system": SYSTEM,
                "output_config": {"effort": "low"},
                "messages": [{"role": "user",
                              "content": f"OWNER names:\n{lines}"}]}})
    return reqs


def _est_tokens(reqs: list[dict]) -> tuple[int, int]:
    tin = sum(len(SYSTEM) // 4 + len(r["params"]["messages"][0]["content"]) // 4
              for r in reqs)
    tout = sum(min(r["params"]["max_tokens"], 60 * CHUNK) for r in reqs) // 2
    return tin, tout


# ------------------------------------------------------------------- main ----

def load_county(county: str) -> dict:
    path = os.path.join(ROOT, "cad_local", f"{county}.json")
    return {k: v for k, v in _cad_load(path).items() if not k.startswith("_")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--collect", metavar="BATCH_ID")
    args = ap.parse_args()

    data = load_county(args.county)
    legal_by_apn = {a: (r.get("_legal") or "").strip()
                    for a, r in data.items() if isinstance(r, dict)}
    owner_by_apn = {a: (r.get("_owner") or "").strip()
                    for a, r in data.items() if isinstance(r, dict)}

    # dedupe + regex-first
    uniq_legals = sorted({t for t in legal_by_apn.values() if t})
    regexed = {t: regex_parse(t) for t in uniq_legals}
    residue_legals = [t for t, r in regexed.items() if r is None]
    uniq_owners = sorted({t for t in owner_by_apn.values()
                          if t and _OWNER_AMBIG.search(t)})

    print(f"{args.county}: {len(data):,} parcels")
    print(f"  legal strings   {len(uniq_legals):,} unique "
          f"({len(legal_by_apn) - len([v for v in legal_by_apn.values() if v]):,} parcels have none)")
    print(f"  regex resolved  {len(uniq_legals) - len(residue_legals):,} "
          f"-> model residue {len(residue_legals):,}")
    print(f"  ambiguous owners {len(uniq_owners):,}")

    reqs = build_requests(residue_legals, uniq_owners)
    tin, tout = _est_tokens(reqs)
    cost = tin / 1e6 * BATCH_IN_PER_M + tout / 1e6 * BATCH_OUT_PER_M
    print(f"  batch requests  {len(reqs):,}  (~{tin:,} in / ~{tout:,} out tokens)")
    print(f"  est. batch cost ${cost:,.2f}  ({MODEL}, 50% batch rates, effort low)")

    if args.dry_run or not (args.submit or args.collect):
        out = _write_output(args.county, legal_by_apn, owner_by_apn, regexed, {}, {})
        print(f"  dry run: wrote regex-only enrichment -> {out}")
        return

    import anthropic
    client = anthropic.Anthropic()

    if args.submit:
        batch = client.messages.batches.create(requests=reqs)
        print(f"submitted {batch.id} ({len(reqs)} requests). Collect with:\n"
              f"  python3 platform/etl/enrich_legal.py --county {args.county} --collect {batch.id}")
        # the residue lists must be identical at collect time — persist them
        side = os.path.join(ROOT, "cad_local", f"{args.county}.batchmeta.json")
        with open(side, "w", encoding="utf-8") as fh:
            json.dump({"batch_id": batch.id, "residue_legals": residue_legals,
                       "owners": uniq_owners}, fh)
        return

    side = os.path.join(ROOT, "cad_local", f"{args.county}.batchmeta.json")
    with open(side, encoding="utf-8") as fh:
        meta = json.load(fh)
    residue_legals, uniq_owners = meta["residue_legals"], meta["owners"]

    b = client.messages.batches.retrieve(args.collect)
    if b.processing_status != "ended":
        print(f"batch {args.collect} still {b.processing_status}; try again later")
        return
    model_legals, model_owners = {}, {}
    refused = 0
    for res in client.messages.batches.results(args.collect):
        if res.result.type != "succeeded":
            refused += 1
            continue
        msg = res.result.message
        if msg.stop_reason == "refusal":       # no fallbacks on Batch API
            refused += 1
            continue
        text = next((blk.text for blk in msg.content if blk.type == "text"), "")
        try:
            payload = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        except Exception:
            refused += 1
            continue
        kind, start = res.custom_id.split("-")
        start = int(start)
        src = residue_legals if kind == "legal" else uniq_owners
        for row in payload.get("legals" if kind == "legal" else "owners", []):
            i = row.pop("i", None)
            if i is None or start + i >= len(src):
                continue
            row["_how"] = "model"
            (model_legals if kind == "legal" else model_owners)[src[start + i]] = row
    if refused:
        print(f"  {refused} request(s) errored/refused/unparseable — their items stay unknown")
    out = _write_output(args.county, legal_by_apn, owner_by_apn,
                        {t: regex_parse(t) for t in sorted({v for v in legal_by_apn.values() if v})},
                        model_legals, model_owners)
    print(f"wrote {out}")


def _write_output(county, legal_by_apn, owner_by_apn, regexed, model_legals, model_owners) -> str:
    from datetime import date
    recs = {}
    for apn, t in legal_by_apn.items():
        parsed = (regexed.get(t) or model_legals.get(t)) if t else None
        oname = owner_by_apn.get(apn, "")
        oclass = model_owners.get(oname)
        if not parsed and not oclass:
            continue
        rec = {}
        if parsed:
            parsed = {k: v for k, v in parsed.items() if v is not None or k in ("subdivision","lot","block","abstract","stated_acres")}
            how = parsed.get("_how", "regex")
            rec["legal"] = {k: v for k, v in parsed.items() if not k.startswith("_")}
            rec["legal"]["source"] = ("regex" if how == "regex" else "claude-batch-extraction")
            rec["legal"]["confidence"] = 0.9 if how == "regex" else 0.75
        if oclass:
            rec["owner_class"] = {k: v for k, v in oclass.items() if not k.startswith("_")}
            rec["owner_class"]["source"] = "claude-batch-extraction"
            rec["owner_class"]["confidence"] = 0.7
        elif oname and _OWNER_MULTI.search(oname) and not _OWNER_AMBIG.search(oname):
            rec["owner_class"] = {"multiple_parties": True,
                                  "source": "regex", "confidence": 0.85}
        recs[apn] = rec
    out = os.path.join(ROOT, "cad_local", f"{county}.enrichment.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"_generated": date.today().isoformat(),
                   "_note": ("Derived from LEGAL_DESC/OWNER_NAME strings. Model output is a "
                             "reading of a string, capped at 0.75 confidence. "
                             "estate_or_heirs_signal feeds the SENSITIVE conduct quarantine "
                             "and never raises a score."),
                   "parcels": recs}, fh, indent=1)
    return out


if __name__ == "__main__":
    main()
