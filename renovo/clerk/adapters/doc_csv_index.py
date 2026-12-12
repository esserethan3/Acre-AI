"""Document-level clerk index exports (one CSV row per recorded document, one image file per document).

Winkler's delivery (and other counties on the same clerk system) comes as period folders, each with an index CSV:

    "Document Number","Book/Vol/Page","Recording Date","Document Type","Pages","Related Document Number",
    "Related Book Vol Page","Grantor","Grantee","Legal","Image Path"
    "A28502","B: DR V: 101 P: 435","01/02/1951 09:00:00 AM","WD","2",,,"SMITH J,SMITH M","JONES R","...","EXTRACT473S9/1951/Jan/02/A28502-0.tif"

Book codes become the series (DR, DT, OR, RE ...); documents with no book (most from 2021 on) go to series OPR
and are keyed by document number. The image path's first folder is the export name; the files sit under the
CSV's own folder, so the record carries image_rel = <csv folder>/<YYYY>/<Mon>/<DD>/<file>.tif.

Legal descriptions come in three styles, all handled here:
    structured  "Abst #: 6 Survey Name: T&PRY Survey Block: 45 Township: 1N Section: SW/4 6 Acres: 163.825"
    free text   "SW/4 SEC-9 BLK-74 PSL SUR", "BLK-27 PSL SUR SEC-28 & 39", "SEC  3B10 PSL", "SEC  34 74PSL"
    town lots   "Subdivision CROSS PLACE Lot 21 Block 4", "WALTON PLACE  00011 0001" (lot, block)
    packed      "SEC  26  33 T3N T&P RR" (section, block, township; Howard), "SEC 23 BK 42 T1N" (Andrews remarks)
    positional  Andrews: 13 colon-separated fields per tract, in practice
                survey-or-subdivision : lot-or-league : block : .. : township(8) : section(9) : .. : remarks(12)
                "PSL::A53:::::::19:::", "T&PRR::40::::::T1N:2:::OTH", "WHITE:7-12:33::::::::::", "PCSL:315-317:::...",
                "::::::::::::SEC 23 BK 42 T1N"

Other exports of the same clerk system differ only in column names ("Book Volume Page - B: V: P:", "Book and
Page", "Legal - Subdivision:Lot:..."), so columns are found by alias. County options (clerk/counties/<slug>.yaml):
    image_layout: csv_stem    images sit under a folder named after the CSV (<csv stem>/<date>/<file>.tif),
                              not under the CSV's own folder (Andrews, Howard)
    skip_types: [BIRTH, ...]  document types that are not land records (vital records in Howard's export)
    skip_doc_prefix: ["V-"]   document numbers of the same
    image_layout: find        images are found on disk by file name (Ector, Crane, Pecos): the export folder in the
                              CSV's image path ("EXTRACT1399S3~4", "EXTRACT251S19") rarely matches the delivered
                              folder ("2026-4", "<period>/EXTRACT251S19", "DOCUMENT EXTRACTS/<period>"), so the
                              county root is indexed once and each file is matched by name, preferring the copy
                              whose folders agree with the CSV's own

    image_by_doc: true        the Image Path column is empty (Scurry); look for <document number>-0.tif, -1.tif ..., preferring
                              the copy in the folder named for the recording date (<period>/<YYYY-MM-DD>/)

Scurry before 2006 splits a tract over two remark-only parts: "H&TC RY CO SUR" then "255 97 120" (section, block,
acres) or "26 69.9" (section, acres); the pair is read as one tract.

Ector and Crane fill the rural half of the 13-field legal (survey 5, abstract 6, block 7, township 8, section 9,
acres 11; ":::::T&PRR:36:44:2S:S/2 NE/4 12::4.07:"); Andrews leaves those fields empty, so its reading is unchanged.
Pecos writes labelled legals ("Blck: 49 T&PRR Twp: 9 Sec: 46 Acrs: 150 S/2", "OLD FORT Lot: 21 Blck: 14") and,
before 1990, "SEC 17 2 H&TC RY CO" / "SUR 11 12 H&GN RR" (section, block, survey).
"""
import csv, os, re

from ..normalize import parse_legal, parse_refs, parse_lots, sub_key

NAME = "doc_csv_index"
_BVP = re.compile(r"B:\s*([A-Z]+)\s*(?:V:\s*([A-Z]?\d+[A-Z]?))?\s*(?:P:\s*(\d+))?", re.I)
_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
_ABS = re.compile(r"Abst\s*#:\s*(\d+)", re.I)
_FIELD = re.compile(r"(Abst #|Survey Name|Survey Block|Block|Township|Section|Acres|Subdivision|Lot)\s*:", re.I)
# "SEC  3B10 PSL", "SEC  34 74PSL", "SEC7   009PUBL SCHOOL", "SEC  13A57 PSL", "SEC  21C23 PUBLIC CSL"
_PACKED = re.compile(r"\bSEC\s*(\d{1,3})\s*([A-Z]?)\s*0*(\d{1,3})\s*(?=PSL|PUB|CSL|UNIV|UL\b|T&P|G&M|$|\s)", re.I)
_LOTROW = re.compile(r"^\s*([A-Z][A-Z0-9 &'./-]*?)\s{2,}([0-9]{1,5}(?:-[0-9]{1,5})?)\s+0*([0-9A-Z]{1,5})\b")


_MON = {m: i for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1)}
# Ector's older exports: "Tue Jan 02 00:00:00 CST 1951"
_JDATE = re.compile(r"\b([A-Z][a-z]{2})\s+(\d{1,2})\s+\d{1,2}:\d{2}:\d{2}(?:\s+[A-Z]{2,5})?\s+(\d{4})\b")


def _iso(s):
    m = _DATE.search(s or "")
    if m:
        return "%s-%02d-%02d" % (m.group(3), int(m.group(1)), int(m.group(2)))
    m = _JDATE.search(s or "")
    if m and m.group(1).upper() in _MON:
        return "%s-%02d-%02d" % (m.group(3), _MON[m.group(1).upper()], int(m.group(2)))
    return None


def _secnum(s):
    m = re.search(r"(\d{1,3}[A-Z]?)\s*$", (s or "").strip())
    return m.group(1).lstrip("0") if m else None


def _structured(part):
    """One 'Abst #: .. Survey Name: .. Survey Block: .. Township: .. Section: .. Acres: ..' clause."""
    f = {}
    marks = list(_FIELD.finditer(part))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(part)
        f[m.group(1).lower()] = part[m.end():end].strip(" ,")
    if "subdivision" in f or "lot" in f:
        return [], f
    blk = (f.get("survey block") or f.get("block") or "").upper().replace("-", "").strip() or None
    twp = f.get("township")
    twp = ("T" + re.sub(r"[^0-9NS]", "", twp.upper())) if twp and re.search(r"\d", twp) else None
    sec_txt = f.get("section") or ""
    aliq = re.findall(r"\b(?:[NSEW]{1,2}/[248])\b", sec_txt.upper())
    secs = re.findall(r"(?<![/\d])(\d{1,3}[A-Z]?)\b(?!\s*/)", re.sub(r"[NSEW]{1,2}/[248]", " ", sec_txt.upper()))
    ab = (f.get("abst #") or "").strip()
    ab = None if not ab or re.search(r"[A-Z]", ab.upper()) else (re.sub(r"\D", "", ab) or None)
    am = re.search(r"\d{1,6}(?:\.\d+)?", f.get("acres", "") or "")
    ac = float(am.group(0)) if am else None
    if ac is not None and ac > 100000:
        ac = None
    survey = (f.get("survey name") or "").upper() or None
    if not secs and not ab:
        return [], f
    rows = [dict(aliquot=" ".join(aliq) or None, section=(s.lstrip("0") or s) if s else None, block=blk, township=twp,
                 survey=survey, abstract=ab if len(secs) <= 1 else None, acres=ac if len(secs) <= 1 else None)
            for s in (secs or [None])]
    return rows, f


_SURVEY_CODES = {"PSL": "PSL", "UL": "UL", "T&PRY": "T&P RR CO", "T&PRR": "T&P RR CO", "T&P": "T&P RR CO",
                 "G&MMB&A": "G&MMB&A", "G&MMBA": "G&MMB&A", "GCSL": "GAINES CSL", "PCSL": "PARMER CSL",
                 "MCSL": "MARTIN CSL", "H&TCRR": "H&TC RR CO", "H&TC": "H&TC RR CO", "W&NW": "W&NW RR CO",
                 "B&C": "BAUER & COCKRELL"}
# "SEC 23 BK 42 T1N", "SEC  26  33 T3N T&P RR", "SEC  60 26     H&TC RY", "SEC 22 BK 40 T2NT&PRR"
_SECBLK = re.compile(r"\bSEC\.?\s*(\d{1,3}[A-Z]?(?:\s*[&-]\s*\d{1,3}[A-Z]?)*)\s+(?:BK|BLK|BLOCK)?\s*([A-Z]?\d{1,3})\s*(T\s*-?\s*\d\s*-?\s*[NS])?", re.I)
# Andrews remarks: "LT 8 BK 2 BLAIR", "LT 7&8 BK 46 WHITE SW", "LT 6 HUCKABEE", "LT 4 MEADOWLARK 160/270 $1,500.00"
_LTREM = re.compile(r"\bLTS?\s+([\dA-Z]{1,5}(?:\s*[&-]\s*[\dA-Z]{1,5})*)\s+(?:BK\s+([\dA-Z]{1,5})\s+)?([A-Z][A-Z0-9 &'.]*?)(?=\s+\d+/\d+|\s+\$|\s+OTH\b|$)", re.I)


def _split_parties(raw):
    """Names are comma-separated; Yoakum's export writes a comma inside a name as "\\," ("ELAM\\, LOLA")."""
    out = []
    for x in re.split(r"(?<!\\),", raw or ""):
        x = x.replace("\\,", ",").strip(" ,")
        if x:
            out.append(x)
    return out


def _expand(txt, cap=40):
    """'10-23' -> 10..23, '23&26' -> 23, 26, '1' -> 1; anything odd is kept as is."""
    out = []
    for part in re.split(r"\s*[&;/]\s*|\s+", (txt or "").strip()):
        m = re.fullmatch(r"(\d{1,3})-(\d{1,3})", part)
        if m and 0 <= int(m.group(2)) - int(m.group(1)) <= cap:
            out += [str(n) for n in range(int(m.group(1)), int(m.group(2)) + 1)]
        elif re.fullmatch(r"[A-Z]?\d{1,3}[A-Z]?", part, re.I):
            out.append(part.upper().lstrip("0") or "0")
    return out


def _twp(t):
    m = re.search(r"(\d)\s*-?\s*([NS])", t or "", re.I)
    return ("T%s%s" % (m.group(1), m.group(2).upper())) if m else None


# letter blocks need the word: "SEC 23 BLK Y T&P", "SEC 39 BLK Y" (Scurry)
_SECBLKL = re.compile(r"\bSEC\.?\s*(\d{1,3}[A-Z]?)\s+(?:BK|BLK|BLOCK)\s+([A-Z]{1,2})\b(?!\s*\d)", re.I)


def _packed(text):
    rows = [dict(aliquot=None, section=x, block=m.group(2).upper(), township=_twp(m.group(3)),
                 survey=None, abstract=None, acres=None)
            for m in _SECBLK.finditer(text or "") for x in _expand(m.group(1).replace(" ", ""))]
    have = {r["section"] for r in rows}
    rows += [dict(aliquot=None, section=m.group(1).lstrip("0") or m.group(1), block=m.group(2).upper(), township=None,
                  survey=None, abstract=None, acres=None)
             for m in _SECBLKL.finditer(text or "") if (m.group(1).lstrip("0") or m.group(1)) not in have]
    return rows


def _lots(lot, block, name):
    """Lot and/or block in a named subdivision; parse_lots needs both, so lot-only and block-only rows are built here."""
    name = re.sub(r"\s{2,}", " ", (name or "").strip(" ,")).upper()
    if not name or not lot:             # instrument_lot needs a lot; block-only rows ("Subdivision X Block 27") are left out
        return []
    if lot and block:
        r = parse_lots("LOTS %s BLK %s %s" % (lot, block, name))
        if r:
            return r
    k, town = sub_key(name)
    return [dict(lot=x, part=None, block=(block or "").upper() or None, subdivision=name, sub_key=k, town=town)
            for x in (_expand(lot) if lot else [None])]


def _remark_lots(text):
    out = []
    for m in _LTREM.finditer(text or ""):
        out += _lots(m.group(1).replace(" ", ""), m.group(2), m.group(3))
    if not out and re.search(r"\bLOTS?\b", text or "", re.I) and re.search(r"\bBL(?:K|OCK)\b", text or "", re.I):
        out = parse_lots(re.sub(r"\b(?:CITY|TOWN) OF\b.*$", "", text.upper()).strip())   # "LOT 4 BLK 17 LUNDY PARK ADDITION CITY OF SNYDER"
    return out


_ALIQ_RX = re.compile(r"\b(?:[NSEW]{1,2}|NE|NW|SE|SW)\s*/\s*[248]\b")


def _rural(f):
    """Ector/Crane: survey(5) abstract(6) block(7) township(8) section(9) tract(10) acres(11)."""
    survey_raw = f[5].upper()
    survey = _SURVEY_CODES.get(re.sub(r"\s+", "", survey_raw)) or (survey_raw or None)
    blk = re.sub(r"[^A-Z0-9]", "", f[7].upper()) or None
    sec_txt = f[9].upper()
    aliq = [re.sub(r"\s", "", a) for a in _ALIQ_RX.findall(sec_txt)]
    secs = _expand(_ALIQ_RX.sub(" ", sec_txt))
    ab = re.sub(r"\D", "", f[6]) if re.fullmatch(r"A?-?\s*\d{1,5}", f[6].upper()) else ""
    # clerks often repeat the section in the abstract field; only a different number is an abstract
    if ab and (ab.lstrip("0") in [x.lstrip("0") for x in secs]):
        ab = ""
    am = re.fullmatch(r"\d{1,6}(?:\.\d+)?", f[11])
    ac = float(am.group(0)) if am and float(am.group(0)) < 100000 else None
    if not secs and ab:
        secs = [None]
    one = len(secs) <= 1
    return [dict(aliquot=" ".join(aliq) or None, section=x, block=blk, township=_twp(f[8]), survey=survey,
                 abstract=(ab.lstrip("0") or None) if one else None, acres=ac if one else None) for x in secs]


def _positional(fs):
    """One 13-field legal (Andrews; Ector and Crane add the rural fields 5-11). Returns (survey legals, lots)."""
    f = [x.strip() for x in fs]
    f[0] = re.sub(r"(?<=[A-Z])0(?=[A-Z])", " ", f[0].upper())     # Crane: "MOUNTAIN0VIEW0ADDN"
    if f[5] or f[7]:
        rows = _rural(f)
        lots_ = _lots(f[1], f[2].upper(), f[0]) if f[0] and f[1] else []
        if f[12]:
            rows += _packed(f[12])
        return rows, lots_
    name, lot, blk, twp, sec, rem = f[0].upper(), f[1], f[2].upper(), _twp(f[8]), f[9], f[12]
    rows, lots_ = [], []
    code = re.sub(r"\s+", "", name)
    survey = _SURVEY_CODES.get(code)
    if survey and survey.endswith("CSL"):
        # county school land leagues: 'PCSL:315-317' or 'PCSL::...:LGE 315'; the grid stores the league as the section
        lg = _expand(lot) or _expand((re.search(r"LGE\s*([\d\-&]+)", rem.upper()) or [None, ""])[1]) or _expand(sec)
        rows = [dict(aliquot=None, section=x, block=None, township=None, survey=survey, abstract=None, acres=None) for x in lg]
    elif survey or sec or twp:
        rows = [dict(aliquot=None, section=x, block=blk or None, township=twp, survey=survey or (name or None),
                     abstract=None, acres=None) for x in (_expand(sec) or [None]) if x or blk]
        rows = [r for r in rows if r["section"]]
    elif name and (lot or blk):
        lots_ = _lots(lot, blk, name)
    if rem:
        rows += _packed(rem)
        lots_ += _remark_lots(rem)
    return rows, lots_


_PLAB = re.compile(r"\b(Lot|Blck|Blk|Sec|Twp|Acrs|Trct|Abst\s*#)\s*:\s*(\S*)", re.I)
_PECOS = re.compile(r"\b(Blck|Acrs|Twp|Sec)\s*:", re.I)        # labels Winkler's "Block:/Section:" style never uses


def _pecos(part):
    """'Blck: 127 Abst #: 3464 T&STL Sec: 1 Acrs: 640 NW/4', 'OLD FORT Lot: 21 Blck: 14 E/86'' -> (legals, lots)."""
    f = {}
    for m in _PLAB.finditer(part):
        f.setdefault(re.sub(r"\s", "", m.group(1)).lower().replace("blk", "blck"), m.group(2).strip(" ,"))
    rest = _PLAB.sub(" ", part).upper()
    if "lot" in f and not f.get("sec"):          # town lot; "Lot: 6-11 Blck: 9 H&GN Sec: 50" is a section's lots
        name = part[:part.lower().find("lot:")].strip(" ,").upper()
        return [], _lots(f["lot"], f.get("blck", "").upper(), name)
    aliq = [re.sub(r"\s", "", a) for a in _ALIQ_RX.findall(rest)]
    rest = _ALIQ_RX.sub(" ", rest)
    words = [w for w in rest.split() if not re.fullmatch(r"[NSEW]{1,2}\d?|[NSEW]{1,2}/?\d+'?|\d+(\.\d+)?'?", w)]
    survey_raw = " ".join(words).strip(" ,") or None
    survey = _SURVEY_CODES.get(re.sub(r"\s+", "", survey_raw or "")) or survey_raw
    secs = _expand(f.get("sec", ""))
    ab = re.sub(r"\D", "", f.get("abst#", "")) or None
    am = re.fullmatch(r"\d{1,6}(?:\.\d+)?", f.get("acrs", ""))
    ac = float(am.group(0)) if am and float(am.group(0)) < 100000 else None
    blk = re.sub(r"[^A-Z0-9]", "", f.get("blck", "").upper()) or None
    if not secs and ab:
        secs = [None]
    one = len(secs) <= 1
    return [dict(aliquot=" ".join(aliq) or None, section=x, block=blk, township=_twp(f.get("twp")), survey=survey,
                 abstract=ab if one else None, acres=ac if one else None) for x in secs], []


_SUR_REM = re.compile(r"^:{12}\s*(.*\S)\s+SUR(?:VEY)?\.?\s*\d*\s*$", re.I)
_NUM_REM = re.compile(r"^:{12}\s*(\d{1,4}[A-Z]?)(?:\s+([A-Z]?\d{1,3}[A-Z]?))?(?:\s+(\d{1,5}(?:\.\d+)?|\.\d+))?\s*$", re.I)


def _remark_pair(prev, part):
    """Scurry: 'H&TC RY CO SUR' followed by '255 97 120' -> section 255, block 97, 120 acres."""
    s, n = _SUR_REM.match(prev or ""), _NUM_REM.match(part)
    if not (s and n):
        return None
    sec, b, ac = n.group(1), n.group(2), n.group(3)
    if b and not ac and "." in b:
        b, ac = None, b
    try:
        acres = float(ac) if ac else None
    except ValueError:
        acres = None
    survey = s.group(1).upper()
    survey = _SURVEY_CODES.get(re.sub(r"\s+", "", survey), survey)
    return dict(aliquot=None, section=sec.lstrip("0") or sec, block=(b or "").upper() or None, township=None,
                survey=survey, abstract=None, acres=acres if acres is None or acres < 100000 else None)


def legals(text):
    """All survey tracts a Legal cell names (list of dicts in the shared stage_legal shape)."""
    out = []
    prev = None
    for part in re.split(r"\s*,\s*(?=\S)", (text or "").replace("\\,", "&")):
        p = part.strip()
        pair = _remark_pair(prev, p)
        prev = p
        if pair:
            out.append(pair)
            continue
        if _SUR_REM.match(p):              # a survey name alone; its numbers come in the next part
            continue
        if not p or p.upper().startswith(("MULTIPLE", "SEE INSTR")):
            continue
        if p.count(":") == 12 and "#:" not in p:
            out += _positional(p.split(":"))[0]
            continue
        if _PECOS.search(p):
            out += _pecos(p)[0]
            continue
        if p.startswith("&"):              # Pecos pre-1990: "   &TC RY CO,   SEC 17 2 H&TC RY CO"
            continue
        p = re.sub(r"^\s*SUR\s+(?=\d)", "SEC ", p, flags=re.I)
        if ":" in p:
            rows, _ = _structured(p)
            out += rows
            continue
        u = re.sub(r"\b(SECS?|BLK|BLOCK)-", r"\1 ", p.upper())
        u = re.sub(r"\bSEC-(\d)", r"SEC \1", u)
        rows = parse_legal(u)
        if not rows:
            # block first: "BLK 27 PSL SUR SEC 28 & 39" / "BLK 27 PSL SUR SEC 19 29-31"
            m = re.search(r"\bBL(?:K|OCK)\s+([A-Z]?\d{1,3}[A-Z]?)\b(.*?)\bSECS?\s+([\d\s&,-]+)", u)
            if m:
                secs = []
                for a, b in re.findall(r"(\d{1,3})(?:\s*-\s*(\d{1,3}))?", m.group(3)):
                    secs += [str(n) for n in range(int(a), int(b) + 1)] if b and 0 < int(b) - int(a) < 20 else [a]
                rows = [dict(aliquot=None, section=s, block=m.group(1), township=None, survey=None,
                             abstract=None, acres=None) for s in secs]
        if not rows:
            rows = _packed(u)
        if not rows:
            for m in _PACKED.finditer(u):
                rows.append(dict(aliquot=None, section=m.group(1).lstrip("0"), block=(m.group(2) + m.group(3)).upper(),
                                 township=None, survey=None, abstract=None, acres=None))
        out += rows
    seen, uniq = set(), []
    for r in out:
        k = (r.get("abstract"), r.get("block"), r.get("township"), r.get("section"), r.get("aliquot"))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


def lots(text):
    out = []
    for part in re.split(r"\s*,\s*(?=\S)", (text or "").replace("\\,", "&")):
        if part.count(":") == 12 and "#:" not in part:
            out += _positional(part.split(":"))[1]
            continue
        if _PECOS.search(part):
            out += _pecos(part)[1]
            continue
        m = re.search(r"Subdivision\s+(.*?)\s+Lot\s+(\S+)\s+Block\s+(\S+)", part, re.I)
        if m:
            out += parse_lots("LOT %s BLK %s %s" % (m.group(2), m.group(3), m.group(1)))
            continue
        m = re.search(r"Subdivision\s+(.*?)\s+(Lot|Block)\s+(\S+)\s*(?:Survey Name:|Abst|$)", part, re.I)
        if m:
            out += _lots(m.group(3), None, m.group(1)) if m.group(2).upper() == "LOT" else _lots(None, m.group(3), m.group(1))
            continue
        m = _LOTROW.match(part)
        if m and not re.search(r"\bSEC\b|\bBLK\b", part.upper()):
            lot = "-".join(x.lstrip("0") or "0" for x in m.group(2).split("-"))
            out += parse_lots("LOTS %s BLK %s %s" % (lot, m.group(3).lstrip("0") or m.group(3), m.group(1)))
    return out


_ALIAS = {"bvp": ("Book/Vol/Page", "Book Volume Page - B: V: P:", "Book and Page"),
          "legal": ("Legal", "Legal - Subdivision:Lot:Block:Tract:Unit:Survey:Abstract:Block:Township:Section:Tract:Acres:LegalRemarks"),
          "related_doc": ("Related Document Number", "Related Doc Number"),
          "related_bvp": ("Related Book Vol Page",)}


def _col(r, k):
    for name in _ALIAS[k]:
        if name in r:
            return r.get(name) or ""
    for name in r:                      # any other spelling that starts the same way ("Legal - ...")
        if name and name.split(" -")[0].strip() == _ALIAS[k][0]:
            return r.get(name) or ""
    return ""


_IMG_EXT = (".tif", ".tiff", ".pdf", ".jpg", ".jpeg", ".png")
_IMG_INDEX = {}


def _image_index(root):
    """basename (lower case) -> [paths relative to root]; built once per county root."""
    if root not in _IMG_INDEX:
        idx = {}
        for dp, _, files in os.walk(root):
            rd = os.path.relpath(dp, root).replace("\\", "/")
            rd = "" if rd == "." else rd + "/"
            for fn in files:
                if fn.lower().endswith(_IMG_EXT) and not fn.startswith("._"):
                    idx.setdefault(fn.lower(), []).append(rd + fn)
        _IMG_INDEX[root] = idx
    return _IMG_INDEX[root]


def _find_image(idx, csv_dir, stem, part):
    """The delivered file for one CSV image path ("<export>[~N]/<date>/<file>")."""
    part = part.strip().replace("\\", "/")
    if "/" not in part:
        return None
    export, tail = part.split("/", 1)
    cands = idx.get(tail.rsplit("/", 1)[-1].lower())
    if not cands:
        return None
    if len(cands) == 1:
        return cands[0]
    m = re.search(r"~(\d+)$", export)
    pre = (csv_dir + "/") if csv_dir else ""
    guesses = [pre + export + "/" + tail, pre + tail] + ([pre + stem + "-" + m.group(1) + "/" + tail] if m else []) \
        + [pre + stem + "/" + tail]
    low = {c.lower(): c for c in cands}
    for g in guesses:
        if g.lower() in low:
            return low[g.lower()]

    def score(c):
        return ((c.lower().endswith("/" + tail.lower())) * 4 + c.startswith(pre) * 2 + (stem.lower() in c.lower()),
                -len(c))
    return max(cands, key=score)


def _find_by_doc(idx, doc, date):
    """Scurry: <doc>-0.tif (and -1, -2 ...) somewhere under the county; prefer the folder for the recording date."""
    out = []
    for n in range(0, 50):
        cands = idx.get(("%s-%d.tif" % (doc, n)).lower())
        if not cands:
            break
        if date:
            # the same number can belong to another document filed on another day; only the day's folder counts
            cands = [c for c in cands if ("/%s/" % date) in ("/" + c)]
            if not cands:
                break
        out.append(min(cands, key=len))
    return out


def extract(path, ctx, emit):
    folder = os.path.dirname(ctx["rel_path"])
    cfg = ctx.get("cfg") or {}
    if cfg.get("image_layout") == "csv_stem":
        stem = os.path.splitext(os.path.basename(ctx["rel_path"]))[0]
        folder = (folder + "/" + stem) if folder else stem
    find = cfg.get("image_layout") == "find"
    idx = _image_index(cfg["root"]) if find else None
    csv_dir = os.path.dirname(ctx["rel_path"])
    stem = os.path.splitext(os.path.basename(ctx["rel_path"]))[0]
    skip_types = {t.upper() for t in cfg.get("skip_types") or []}
    skip_pre = tuple(cfg.get("skip_doc_prefix") or ())
    stats = dict(rows=0, unparsed=0, skipped=0, examples=[], img_missing=0)
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for n, r in enumerate(csv.DictReader(fh), 2):
            stats["rows"] += 1
            doc = (r.get("Document Number") or "").strip()
            if not doc:
                stats["unparsed"] += 1
                continue
            if (skip_pre and doc.startswith(skip_pre)) or (r.get("Document Type") or "").strip().upper() in skip_types:
                stats["skipped"] += 1
                continue
            m = _BVP.search(_col(r, "bvp"))
            series, vol, pg = (m.group(1).upper(), m.group(2), m.group(3)) if m and m.group(2) else ("OPR", None, None)
            if not m and (r.get("Volume") or "").strip():     # Pecos: Book / Volume / page columns
                series = (r.get("Book") or "").strip().upper() or "OPR"
                vol, pg = r["Volume"].strip(), (r.get("page") or r.get("Page") or "").strip() or None
            key = doc if series == "OPR" else "%s|%s-%s" % (doc, vol, pg)
            img = (r.get("Image Path") or "").replace("\\", "/")
            # a document can span several image files: "EXTRACT/../X-0.tif,EXTRACT/../X-1.tif" -> "<folder>/..|<folder>/.."
            if find and not img.strip() and cfg.get("image_by_doc"):
                hits = _find_by_doc(idx, doc, _iso(r.get("Recording Date"))) or [None]
                if not all(hits):
                    stats["img_missing"] += 1
                img_rel = "|".join(h for h in hits if h) or None
            elif find:
                hits = [_find_image(idx, csv_dir, stem, part) for part in img.split(",") if "/" in part]
                if hits and not all(hits):
                    stats["img_missing"] += 1
                img_rel = "|".join(dict.fromkeys(h for h in hits if h)) or None
            else:
                img_rel = "|".join(("%s/%s" % (folder, part.strip().split("/", 1)[1])).lstrip("/")
                                   for part in img.split(",") if "/" in part.strip()) or None
            legal = (_col(r, "legal") or "").replace("\\,", ",")
            parties = [["grantor", x] for x in _split_parties(r.get("Grantor"))]
            parties += [["grantee", x] for x in _split_parties(r.get("Grantee"))]
            typ = (r.get("Document Type") or "").strip().upper()
            flags = []
            if typ == "UFN" or "DO NOT INDEX" in (r.get("Grantor") or ""): flags.append("void")
            if not any(p[0] == "grantor" for p in parties): flags.append("no_grantor")
            if not any(p[0] == "grantee" for p in parties): flags.append("no_grantee")
            rel_bvp = _col(r, "related_bvp")
            refs = [(rm.group(1).upper(), rm.group(2), rm.group(3)) for rm in _BVP.finditer(rel_bvp) if rm.group(2) and rm.group(3)]
            emit(dict(kind="instrument", series=series, inst_key=key, inst_number=doc,
                      volume=(vol or "").lstrip("0") or vol, page=(pg or "").lstrip("0") or pg,
                      inst_type_raw=typ, recorded_date=_iso(r.get("Recording Date")),
                      instrument_date=_iso(r.get("Document Date")),
                      description=re.sub(r"\s{2,}", " ", legal).strip(" ,")[:2000],
                      source_page=n, confidence=1.0, flags=";".join(flags), parties=parties,
                      legals=legals(legal), refs=refs + parse_refs(legal), lots=lots(legal),
                      image_rel=img_rel, pages=int(pg_n) if (pg_n := (r.get("Pages") or r.get("# Pages") or "").strip()).isdigit() else None,
                      related_doc=_col(r, "related_doc").strip() or None))
    return stats
