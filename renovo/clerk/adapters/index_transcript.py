"""Claude transcriptions of the handwritten General Index to Deeds pages (pipeline/idx_transcribe.py output).

One JSON per page (<book><view>-<page>.json or <book><view>_<page>.json) with rows: grantor, grantee, description,
acres, kind, inst_date, file_date, book, page, struck, legible. Each row becomes an instrument in the deed-record
series (DR <book>/<page>), keyed 'v<book>p<page>' so the direct and reverse views of one instrument meet, and so it
lines up with the scanned DR volume for its page images and legal description.
"""
import glob, json, os, re

from ..normalize import classify_type, parse_legal, parse_lots, sub_key
from .idx_legal import idx_legal, idx_lots

NAME = "index_transcript"

# handwritten abbreviations -> raw type the shared rules (or the county overrides) understand
KIND_RULES = [
    (r"M\s*&\s*M\s*L|\bMML\b|\bM\s*/\s*M\b|\bMM\b", "LIEN"),
    (r"ASS(?:IGN|GN)\w*.*\bO\s*/?\s*R\b|ASS(?:IGN|GN)\w*.*OVERRID", "ASSIGN ORRI"),
    (r"ASS(?:IGN|GN|N)\w*.*O\s*&?\s*G|ASS(?:IGN|GN)\w*.*(?:LEASE|LEAS|M\s*&?\s*L|MZ|D\s*&\s*GL)", "ASSIGN OGL"),
    (r"ASS(?:IGN|GN)|\bB\s*O\s*S\b|BILL OF SALE", "ASSIGN"),
    (r"STR?I?P\w*\s*(?:OF\s*)?INT", "MIN DEED"),
    (r"\bORDER\b|R\s*/\s*ORDER", "ORDER"),
    (r"REL\w*.*(?:O\s*&?\s*G|LEASE|M\s*&?\s*L)", "REL OGL"),
    (r"EXT\w*.*(?:O\s*&?\s*G|LEASE)|AMEND\w*.*(?:O\s*&?\s*G|LEASE)", "EXT OGL"),
    (r"RAT(?:IF)?\w*", "RATIF"),
    (r"MEMO\w*.*(?:O\s*&?\s*G|LEASE)", "MEMO OGL"),
    (r"^O\s*&?\s*G|^OG\s*&|^OIL\s*(?:&|AND)\s*GAS|M\s*&\s*L\b|\bOGML\b|\bMZ\b", "OGL"),
    (r"POOL|UNIT\s*DES|DESIG", "POOL"),
    (r"(?:MIN(?:ERAL)?|M)\.?\s*(?:&\s*ROY\w*\.?\s*)?D(?:EED)?\b|ROY\w*\s*D(?:EED)?|\bROY\b", "MIN DEED"),
    (r"Q\.?\s*C\.?\s*D|QUIT", "QCD"),
    (r"SPEC\w*\s*W\.?\s*D|W\.?\s*D\b|WARR", "WD"),
    (r"D\s*/\s*T|DEED\s*OF\s*TR|\bDT\b|MTG|MORT", "DT"),
    (r"REL\w*\s*(?:OF\s*)?(?:LIEN|D\s*/?\s*T|V\.?L|MTG)|REL\w*\s*OF\s*LIEN", "REL LIEN"),
    (r"^REL", "RELEASE"),
    (r"R\s*/\s*W|\bRWE?\b|RIGHT\s*OF\s*WAY|EASE|CATHODIC|PIPE\s*LINE", "ROW"),
    (r"AFF", "AFF"),
    (r"D\s*/\s*O|\bDO\b|DIV\w*\s*ORD", "DIV ORDER"),
    (r"PROB|WILL|LETTERS|MUNIMENT", "PROBATE"),
    (r"PATENT", "PATENT"),
    (r"PLAT", "PLAT"),
    (r"P\s*/\s*A|POWER\s*OF\s*ATT|\bPOA\b", "POA"),
    (r"CERT\w*\s*OF\s*(?:MERGER|NAME|OWNERSHIP)", "NAME CHANGE"),
    (r"LIEN|M\.?M\.?L|ABST\w*\s*(?:OF\s*)?JUDG|JUDG", "LIEN"),
    (r"AGR|AGMT|CONTRACT|OPTION|SUBORD|MODIF", "AGREEMENT"),
    (r"\bDEED\b|^D\b|CONV", "DEED"),
]
_KR = [(re.compile(p, re.I), raw) for p, raw in KIND_RULES]
EXTRA = {"ASSIGN OGL": ("ASSIGNMENT", "ASSIGNMENT"), "REL OGL": ("LEASE_RELEASE", "LEASE"), "EXT OGL": ("LEASE_AMENDMENT", "LEASE"),
         "RATIF": ("RATIFICATION", "LEASE"), "MEMO OGL": ("MEMO_OIL_GAS_LEASE", "LEASE"), "OGL": ("OIL_GAS_LEASE", "LEASE"),
         "POOL": ("POOLING_DESIGNATION", "POOLING"), "MIN DEED": ("MINERAL_ROYALTY_DEED", "CONVEYANCE"), "QCD": ("QUITCLAIM", "CONVEYANCE"),
         "WD": ("WARRANTY_DEED", "CONVEYANCE"), "DT": ("DEED_OF_TRUST", "LIEN"), "REL LIEN": ("LIEN_RELEASE", "RELEASE"),
         "RELEASE": ("RELEASE", "RELEASE"), "ROW": ("EASEMENT_SURFACE", "SURFACE"), "AFF": ("AFFIDAVIT", "AFFIDAVIT"),
         "DIV ORDER": ("DIVISION_ORDER", "OTHER"), "PROBATE": ("PROBATE_RECORD", "PROBATE"), "PATENT": ("PATENT", "CONVEYANCE"),
         "PLAT": ("PLAT", "OTHER"), "POA": ("POWER_OF_ATTORNEY", "OTHER"), "LIEN": ("LIEN_OR_JUDGMENT", "LIEN"),
         "AGREEMENT": ("AGREEMENT", "OTHER"), "DEED": ("DEED", "CONVEYANCE"), "ASSIGN": ("ASSIGNMENT", "ASSIGNMENT"),
         "ASSIGN ORRI": ("ORRI_ASSIGNMENT", "ASSIGNMENT"), "ORDER": ("COURT_ORDER", "OTHER"), "NAME CHANGE": ("NAME_CHANGE", "OTHER")}


def kind_raw(k):
    k = re.sub(r"\s+", " ", re.sub(r"[.,]", "", (k or "").upper())).strip()
    for rx, raw in _KR:
        if rx.search(k):
            return raw
    return k[:30] or None


def _date(s):
    import datetime
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s or "")
    if not m:
        return None
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:            # misread day ("02-29" in 1981, "06-00")
        return None


def _num(s):
    """First number in the cell: '286-7' (a page range) -> '286', '0412' -> '412', '12A' -> '12A'."""
    m = re.search(r"\d+[A-Z]?", (s or "").upper())
    return (m.group(0).lstrip("0") or m.group(0)) if m else None


def _old_num(s):          # the pre-29 Oct reading, kept to map old keys to new ones
    s = re.sub(r"[^0-9A-Z]", "", (s or "").upper())
    return s.lstrip("0") or None


def _names(r):
    return {w for w in re.sub(r"[^A-Z ]", " ", ((r.get("grantor") or "") + " " + (r.get("grantee") or "")).upper()).split()
            if len(w) >= 4 and w not in ("ESTATE", "COMPANY", "CORP", "TRUST", "BANK", "TEXAS", "COUNTY", "STATE", "NATIONAL")}


_KEYS = {}   # (folder) -> {(file, row index): inst_key}


def _row_series(book_label, r, vol, raw):
    return _series(book_label, _date(r.get("file_date")), vol, raw, r.get("kind"))[0]


def keymap(folder):
    """Index rows that cite the same series/volume/page are one instrument only when their parties overlap (the
    direct and reverse views of one recording); otherwise they are separate instruments on one page (two short
    releases) or a misread page, and get keys v<vol>p<page>.2, .3 ... The largest group keeps the plain key.
    Returns {(file, i): key} and writes keymap.tsv (series, old key, new key) beside the JSONs."""
    if folder in _KEYS:
        return _KEYS[folder]
    groups = {}
    for f in sorted(glob.glob(os.path.join(folder, "*.json"))):
        name = os.path.splitext(os.path.basename(f))[0]
        m = re.match(r"^(\w+?)([DR]?)[-_](\d+)$", name)
        book_label = m.group(1) if m else name
        try:
            rows = json.load(open(f, encoding="utf-8")).get("rows", [])
        except Exception:
            continue
        for i, r in enumerate(rows):
            vol, pg = _num(r.get("book")), _num(r.get("page"))
            if r.get("struck") or not vol or not pg:
                continue
            ser = _row_series(book_label, r, vol, kind_raw(r.get("kind")))
            groups.setdefault((ser, vol, pg), []).append((os.path.basename(f), i, _names(r), _old_num(r.get("page"))))
    out, mp = {}, []
    for (ser, vol, pg), rows in groups.items():
        clusters = []                       # union of name sets
        for fn, i, names, oldpg in rows:
            hit = [c for c in clusters if c["names"] & names] if names else (clusters[:1])
            if hit:
                c = hit[0]
                for other in hit[1:]:
                    c["names"] |= other["names"]; c["rows"] += other["rows"]; clusters.remove(other)
                c["names"] |= names; c["rows"].append((fn, i, oldpg))
            else:
                clusters.append({"names": set(names), "rows": [(fn, i, oldpg)]})
        clusters.sort(key=lambda c: -len(c["rows"]))
        for n, c in enumerate(clusters, 1):
            key = "v%sp%s" % (vol, pg) + ("" if n == 1 else ".%d" % n)
            for fn, i, oldpg in c["rows"]:
                out[(fn, i)] = key
                mp.append((ser, "v%sp%s" % (vol, oldpg), key))
    try:
        with open(os.path.join(folder, "keymap.tsv"), "w") as fh:
            for t in sorted(set(mp)):
                fh.write("48317\t%s\t%s\t%s\n" % t)
    except OSError:
        pass
    _KEYS[folder] = out
    return out


# Deed Record volume in use each year (median of deed entries in the General Index). From about 1936 to 1967 Martin
# recorded leases, assignments, releases and some liens/agreements in their own books whose numbers run far below the
# deed volumes; an entry well under the year's deed volume is put in a series named for its family so it can never
# merge with an unrelated Deed Record page of the same number.
_DR_MED = {1934: 37, 1935: 38, 1936: 40, 1937: 41, 1938: 43, 1939: 44, 1940: 46, 1941: 46, 1942: 47, 1943: 48, 1944: 49,
           1945: 51, 1946: 51, 1947: 53, 1948: 54, 1949: 56, 1950: 59, 1951: 62, 1952: 66, 1953: 68, 1954: 71, 1955: 72,
           1956: 74, 1957: 75, 1958: 77, 1959: 80, 1960: 82, 1961: 85, 1962: 89, 1963: 92, 1964: 96, 1965: 98, 1966: 102,
           1967: 107}


def _family(raw, kind):
    k = (raw or "") + " " + (kind or "").upper()
    if re.search(r"ASS(?:IG)?N|RATIF", k):
        return "ASGN"
    if re.search(r"\bOGL\b|\bOL\b|OIL\s*LSE|LEASE|M\s*\+?\s*&?\s*M\s*L|\bOGML\b", k):
        return "OGL"
    if re.search(r"REL", k):
        return "REL"
    if re.search(r"LIEN|\bDT\b|TRUST", k):
        return "LIEN"
    return "MISC"


def _series(book_label, fdate, vol, raw, kind):
    if book_label.upper().startswith("1A") or (fdate or "") >= "1991-01-01":
        return "OPR", False
    y = int(fdate[:4]) if fdate else None
    v = int(re.sub(r"\D", "", vol) or 0)
    if y in _DR_MED and v < 0.7 * _DR_MED[y]:
        return _family(raw, kind), True
    return "DR", False


def _legals(desc):
    """The general parser first, but the index parser when it also reads the township (the general one drops it
    for the clerk's shorthand: 'Blk 35-2-N N1/2 Sec 35', 'Sec 4 Blk 35 Tsp 2 N')."""
    a, b = parse_legal(desc), idx_legal(desc)
    if b and (not a or (not any(x.get("township") for x in a) and any(x.get("township") for x in b))):
        return b
    return a or b


def _lots(desc):
    lots = parse_lots(desc)
    if lots:
        return lots
    out = []
    for l in idx_lots(desc):
        key, town = sub_key(l["subdivision"])
        out.append(dict(l, sub_key=key, town=l["town"] or town))
    return out


def extract(path, ctx, emit):
    """path is one page JSON."""
    d = json.load(open(path, encoding="utf-8"))
    stats = dict(rows=0, unparsed=0, examples=[])
    name = os.path.splitext(os.path.basename(path))[0]
    m = re.match(r"^(\w+?)([DR]?)[-_](\d+)$", name)       # 12D-001 (direct), 12R-001 (reverse), B01-001 (combined)
    book_label, view, pdf_page = (m.group(1), m.group(2) or "A", int(m.group(3))) if m else (name, "D", None)
    keys = keymap(os.path.dirname(path))
    for ri, r in enumerate(d.get("rows", [])):
        stats["rows"] += 1
        vol, pg = _num(r.get("book")), _num(r.get("page"))
        if r.get("struck") or not vol or not pg or not re.match(r"^\d+[A-Z]?$", vol) or not re.match(r"^\d+$", pg):
            stats["unparsed"] += 1
            if len(stats["examples"]) < 3:
                stats["examples"].append("%s/%s %s" % (r.get("book"), r.get("page"), r.get("grantor")))
            continue
        raw = kind_raw(r.get("kind"))
        parties = [["grantor", x.strip()] for x in re.split(r"\s*;\s*", r.get("grantor") or "") if x.strip()]
        parties += [["grantee", x.strip()] for x in re.split(r"\s*;\s*", r.get("grantee") or "") if x.strip()]
        desc = (r.get("description") or "").strip()
        desc_l = "" if re.match(r"^SEE\s+REC", desc.upper()) else desc
        # Martin moved to Official (Public) Records volumes in Jan 1991: book 1A (1991-92) cites OPR volumes
        series, inferred = _series(book_label, _date(r.get("file_date")), vol, raw, r.get("kind"))
        emit(dict(kind="instrument", series=series, inst_key=keys.get((os.path.basename(path), ri), "v%sp%s" % (vol, pg)), inst_number=None, volume=vol, page=pg,
                  inst_type_raw=raw, recorded_date=_date(r.get("file_date")), instrument_date=_date(r.get("inst_date")),
                  description=(desc + (" | " + r["kind"] if r.get("kind") else ""))[:500],
                  source_page=pdf_page, confidence=round(float(r.get("legible") or 0.7), 2),
                  flags="handwritten_index;view_" + view + (";series_by_volume" if inferred else ""), parties=parties,
                  legals=_legals(desc_l) if desc_l else [], refs=[], lots=_lots(desc_l) if desc_l else []))
    return stats
