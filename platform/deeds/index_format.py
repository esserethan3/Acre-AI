"""One deed-index format for every county, and the readers that fill it from each clerk's export.

    python3 platform/deeds/index_format.py build --profile platform/deeds/profiles/cass.json \\
            --root $ACRE_DEEDS/cass/backfile --out $ACRE_DEEDS/cass/backfile/normalized
    python3 platform/deeds/index_format.py check --profile ... --root ...      # report only

Every county ships its recording index differently: Cass sends five pipe-delimited files
(documents, grantors, grantees, legals, cross-references) with no header row, others a dBASE
table with a party-role code, a fixed-width text dump, or an Excel workbook. A *profile*
(platform/deeds/profiles/<county>.json) says where each file is and which column is which; the
readers here turn any of them into the same four tables:

    documents  one row per recorded instrument: county, instrument, book_type, volume, page,
               recorded, instrument_date, doc_type (the county's code), doc_class (ours),
               water (the water facet: which kind of water instrument it is, or blank),
               water_terms (the words that said so), consideration, pages, image_paths, source
    parties    county, instrument, role (grantor | grantee), seq, name, name_norm
    legals     county, instrument, seq, kind, subdivision, lot, block, section, township,
               survey, abstract, acres, text  (parsed out of free text when the county gives
               only a description, e.g. "SEC 12 BLK 37 T-1-N T&P RR CO")
    xrefs      county, instrument, ref_instrument, ref_volume, ref_page, ref_doc_type

written as CSV and, where pyarrow is installed, Parquet, beside a check report: documents with
no parties, parties or legals pointing at an instrument that is not in the documents file,
dates that would not parse, the date range, counts by doc_class, and how many documents found
their image files. Nothing here reads names into anything public; the tables stay in the deed
store with the images they index.
"""
import argparse
import csv
import datetime as dt
import fnmatch
import io
import json
import os
import re
import struct
import sys
import zipfile
from xml.etree import ElementTree

DOC_FIELDS = ["county", "instrument", "book_type", "volume", "page", "recorded", "instrument_date", "doc_type",
              "doc_class", "water", "water_terms", "consideration", "pages", "image_paths", "source"]
PARTY_FIELDS = ["county", "instrument", "role", "seq", "name", "name_norm"]
LEGAL_FIELDS = ["county", "instrument", "seq", "kind", "subdivision", "lot", "block", "section", "township",
                "survey", "abstract", "acres", "text"]
XREF_FIELDS = ["county", "instrument", "ref_instrument", "ref_volume", "ref_page", "ref_doc_type"]
TABLES = {"documents": DOC_FIELDS, "parties": PARTY_FIELDS, "legals": LEGAL_FIELDS, "xrefs": XREF_FIELDS}

# ---------------------------------------------------------------- values

DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d", "%Y%m%d", "%m-%d-%Y", "%m/%d/%y", "%d-%b-%Y", "%d-%b-%y", "%b %d %Y", "%B %d %Y")


def parse_date(s):
    """'09/14/2026 08:14:38', '20260914', '2026-09-14T00:00', '9/14/26' ... -> '2026-09-14'; anything else -> None.

    A two-digit year is read as 19xx when it would otherwise land in the future: an index runs
    back a century, so '3/1/47' is 1947."""
    if s is None:
        return None
    s = str(s).strip()
    if not s or set(s) <= {"0", "/", "-", " ", ":"}:
        return None
    s = re.split(r"[ T]\d{1,2}:\d{2}", s)[0].strip()
    for f in DATE_FORMATS:
        try:
            d = dt.datetime.strptime(s, f).date()
        except ValueError:
            continue
        if "%y" in f and d > dt.date.today():
            d = d.replace(year=d.year - 100)
        if 1700 <= d.year <= dt.date.today().year + 1:
            return d.isoformat()
    return None


def parse_money(s):
    s = re.sub(r"[$,\s]", "", str(s or ""))
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v else None


def parse_int(s):
    try:
        return int(float(str(s).strip()))
    except (TypeError, ValueError):
        return None


def name_norm(name):
    """'DUCK, CHRISTOPHER, MANAGING MEMBER' -> 'DUCK CHRISTOPHER MANAGING MEMBER'; '&' kept as AND."""
    n = str(name or "").upper().replace("&", " AND ")
    n = re.sub(r"[^A-Z0-9 ]+", " ", n)
    return re.sub(r"\s+", " ", n).strip()


# The county's own document-type code (or its description) -> the classes the platform asks about.
DOC_CODES = {
    "deed": "WD WDVL SWD SPWD GWD QCD QC DEED D WDV SWDVL EXD EXECD TRD TRDEED SHD SHERD GD CD CORD DEEDGIFT GIFTD PD",
    "mineral_deed": "MD MINDEED RD ROYD ROYDEED MRD",
    "deed_of_trust": "DT DOT DTR DOTR DTVL MDT DTOT",
    "release": "REL RL RDT RELDT PREL PR RELL RLIEN RELEASE",
    "lien": "LIEN FTL STL MML ML MLIEN AJ ABJ JUDG ABSJ TXL HL UCC FS",
    "lis_pendens": "LP LISP LISPEN",
    "easement": "EASE ESMT EAS ROW ROWE PE PLE UE",
    "lease": "OGL OGML LEASE LSE MOL MEMOL MLEASE WIND SOLAR",
    "assignment": "ASGN ASSN ASG ASN AOL ASSG ASSIGN AOR ASMT ADT",
    "plat": "PLAT PL RPLAT REPLAT",
    "affidavit": "AFF AFFH AH AFFT AFFHR AFFHS",
    "probate": "PROB WILL LT LTRS LETT",
}
CODE_CLASS = {c: k for k, codes in DOC_CODES.items() for c in codes.split()}
DOC_WORDS = [  # checked in order on a description: the more specific first
    ("mineral_deed", r"MINERAL DEED|ROYALTY DEED"), ("deed_of_trust", r"DEED OF TRUST|\bD/T\b"),
    ("release", r"RELEASE"), ("lis_pendens", r"LIS PENDENS"),
    ("deed", r"\bDEED\b|CONVEYANCE"),             # before lien: a warranty deed with vendor's lien is a deed
    ("lien", r"\bLIEN\b|JUDGMENT"), ("easement", r"EASEMENT|RIGHT[- ]OF[- ]WAY"),
    ("assignment", r"ASSIGNMENT"), ("lease", r"\bLEASE\b"), ("plat", r"\bPLAT\b"), ("affidavit", r"AFFIDAVIT"),
    ("probate", r"PROBATE|\bWILL\b|LETTERS TESTAMENTARY"),
]


def doc_class(code):
    c = re.sub(r"[^A-Z0-9/ ]", "", str(code or "").upper()).strip()
    if not c:
        return "unknown"
    if c.replace(" ", "") in CODE_CLASS:
        return CODE_CLASS[c.replace(" ", "")]
    for cls, pat in DOC_WORDS:
        if re.search(pat, c):
            return cls
    return "other"


# ---------------------------------------------------------------- the water facet
# A county clerk records no hydrology, but the instruments that decide WHO CONTROLS a tract's water are here and
# nowhere else: groundwater severed or reserved in a deed, a water lease or purchase agreement (the frac-water
# market), a water-line easement, a well-site agreement, a saltwater-disposal agreement, a utility district.
# The first rule whose pattern matches names the class; the words every rule matched are kept as the terms.
# Fields are joined with " | " and a pattern never reaches across one, so a reservation in the remarks is not
# read against the legal description. Checked in order: the specific instrument before the bare word.
WATER_RULES = [
    ("swd", r"SALT[- ]?WATER DISPOSAL|\bSWD\b|PRODUCED WATER|DISPOSAL WELL"),
    ("groundwater_deed", r"GROUND[- ]?WATER (?:DEED|CONVEYANCE|ESTATE)|WATER RIGHTS? DEED|DEED (?:OF|TO) (?:ALL )?(?:GROUND[- ]?)?WATER"
                         r"|CONVEY\w*(?: OF)?(?: ALL)? (?:GROUND[- ]?)?WATER RIGHTS?"),
    ("water_reservation", r"RESERV\w*[^|]{0,40}?(?:GROUND[- ]?)?WATER|(?:GROUND[- ]?)?WATER[^|]{0,40}?RESERV\w*"),
    ("water_district", r"MUNICIPAL UTILITY DISTRICT|WATER CONTROL (?:AND|&) IMPROVEMENT|FRESH ?WATER SUPPLY DISTRICT|WATER SUPPLY CORP|\bWSC\b"),
    ("water_lease", r"(?:GROUND[- ]?)?WATER (?:LEASE|PURCHASE|SUPPLY|SALES?|SOURCE|USE|SERVICES?)(?: (?:AGREEMENT|CONTRACT|LEASE))?"
                    r"|FRAC(?:K|KING)? WATER|WATER FOR (?:OIL|GAS|DRILLING)"),
    ("water_easement", r"WATER ?(?:LINE|PIPE ?LINE|MAIN|TRANSMISSION)|(?:EASEMENT|RIGHT[- ]OF[- ]WAY)[^|]{0,40}?WATER|WATER[^|]{0,40}?(?:EASEMENT|RIGHT[- ]OF[- ]WAY)"),
    ("water_well", r"WATER WELL|WELL[- ]?SITE|WATER FACILIT"),
    ("water_other", r"GROUND[- ]?WATER|\bWATER\b|AQUIFER|\bH2O\b|IRRIGATION"),
]
# In a legal description "WATER" is as often a street or a subdivision name (CLEARWATER never matches: no word
# boundary inside it; WATER STREET does). So a legal description only speaks when it names the instrument's subject.
WATER_IN_LEGAL = r"GROUND[- ]?WATER|WATER RIGHTS?|WATER WELL|WATER LEASE|WATER ?(?:LINE|PIPE ?LINE)|AQUIFER|SALT[- ]?WATER|\bSWD\b"


def water_class(*texts, legal=False):
    """(class, terms) for the water facet of one instrument, from its type code, description and remarks;
    with legal=True the text is a legal description and must name a water subject before any rule is tried."""
    t = " | ".join(str(x or "") for x in texts).upper()
    if not t.strip(" |"):
        return "", ""
    if legal and not re.search(WATER_IN_LEGAL, t):
        return "", ""
    cls, terms = "", []
    for name, pat in WATER_RULES:
        for m in re.finditer(pat, t):
            w = re.sub(r"\s+", " ", m.group(0)).strip()
            if w and w not in terms:
                terms.append(w)
        if terms and not cls:
            cls = name
    return cls, "; ".join(terms)[:200]


# ---------------------------------------------------------------- legal descriptions

RR = r"(?:RR|RY|R\s?R)(?:\s?CO\.?)?"
LEGAL_PATTERNS = {   # in this order: each match is blanked out before the next field is looked for,
    "section": r"\bSEC(?:TION|T)?\.?\s*#?\s*(\d+[A-Z]?)\b(?!\.\d)",          # so "BLOCK A-36" is not
    "township": r"\bT(?:WP|OWNSHIP)?\.?\s*-?\s*(\d+)\s*-?\s*([NS])\b",       # also read as abstract 36
    "block": r"\b(?:BLK|BLOCK|BK)\.?\s*#?\s*([A-Z]?-?\d+[A-Z]?|[A-Z]{1,2})\b",
    "lot": r"\bLOTS?\.?\s*#?\s*(\d+[A-Z]?(?:\s*(?:-|&|,|AND|THRU|TO)\s*\d+[A-Z]?)*)",
    "acres": r"(\d+(?:\.\d+)?)\s*(?:AC|ACS|ACRES?)\b",
    "abstract": r"\b(?:A|ABS|ABST|ABSTRACT)\s*[-.#:]?\s*(\d{1,5})\b",
    "survey": (r"\b((?:[A-Z]{1,5}\s?&\s?[A-Z]{1,5}\s?" + RR + r")|(?:[A-Z][A-Z'.]*(?:\s+[A-Z][A-Z'.]*){0,3})\s+(?:SURVEY|SVY|SUR)\b)"),
    "subdivision": r"\b((?:[A-Z0-9'.&-]+\s+){0,5}(?:ADDITION|ADDN|SUBDIVISION|SUBD|ESTATES|HEIGHTS))\b",
}


def parse_legal_text(text):
    """Pull the parts a parcel can be matched on out of a free-text legal description."""
    t = re.sub(r"\s+", " ", str(text or "").upper())
    out = {}
    for field, pat in LEGAL_PATTERNS.items():
        m = re.search(pat, t)
        if not m:
            continue
        t = t[:m.start()] + " " * (m.end() - m.start()) + t[m.end():]
        if field == "township":
            v = f"{m.group(1)}-{m.group(2)}"
        elif field == "survey":
            v = re.sub(r"\s+(?:SURVEY|SVY|SUR)$", "", m.group(1)).strip()
            v = re.sub(r"\s*&\s*", "&", re.sub(r"\s+", " ", v))
            v = re.sub(r"^(?:(?:OF|THE|IN|AND)\s+)+", "", v)
        elif field == "subdivision":
            v = re.sub(r"^(?:(?:IN|OF|THE)\s+)+", "", re.sub(r"\s+", " ", m.group(1)).strip())
        else:
            v = m.group(1).replace(" ", "")
        if v:
            out[field] = v
    return out


# ---------------------------------------------------------------- readers

def decode(b, enc=None):
    for e in ([enc] if enc else []) + ["utf-8-sig", "cp1252", "latin-1"]:
        try:
            return b.decode(e)
        except (UnicodeDecodeError, LookupError):
            continue
    return b.decode("latin-1", "replace")


def read_delimited(path, spec):
    with open(path, "rb") as fh:
        text = decode(fh.read(), spec.get("encoding"))
    delim = {"TAB": "\t", "tab": "\t"}.get(spec.get("delimiter", ","), spec.get("delimiter", ","))
    rows = csv.reader(io.StringIO(text), delimiter=delim, quotechar=spec.get("quote", '"'))
    yield from rows


def read_fixed(path, spec):
    """spec['widths']: [[name, start, end], ...] with 1-based inclusive columns, as county layouts print them."""
    with open(path, "rb") as fh:
        text = decode(fh.read(), spec.get("encoding"))
    for line in text.splitlines():
        if line.strip():
            yield [line[s - 1:e].strip() for _, s, e in spec["widths"]]


def read_dbf(path, spec):
    with open(path, "rb") as fh:
        h = fh.read(32)
        nrec, hlen, rlen = struct.unpack("<IHH", h[4:12])
        fields = []
        while True:
            d = fh.read(32)
            if not d or d[0] == 0x0D:
                break
            fields.append((d[:11].split(b"\x00")[0].decode("latin-1"), d[16]))
        fh.seek(hlen)
        yield [f[0] for f in fields]
        for _ in range(nrec):
            r = fh.read(rlen)
            if len(r) < rlen:
                break
            if r[:1] == b"*":            # deleted record
                continue
            pos, vals = 1, []
            for _, ln in fields:
                vals.append(decode(r[pos:pos + ln], spec.get("encoding")).strip())
                pos += ln
            yield vals


def read_xlsx(path, spec):
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).iter(ns + "si"):
                shared.append("".join(t.text or "" for t in si.iter(ns + "t")))
        sheet = spec.get("sheet", 1)
        root = ElementTree.fromstring(z.read(f"xl/worksheets/sheet{sheet}.xml"))
        for row in root.iter(ns + "row"):
            vals = {}
            for c in row.iter(ns + "c"):
                ref = re.match(r"([A-Z]+)", c.get("r", "")) if c.get("r") else None
                col = (sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(ref.group(1)))) - 1) if ref else len(vals)
                v = c.find(ns + "v")
                t = c.find(f"{ns}is/{ns}t")
                val = v.text if v is not None else (t.text if t is not None else "")
                if c.get("t") == "s" and val:
                    val = shared[int(val)]
                vals[col] = val or ""
            yield [vals.get(i, "") for i in range(max(vals) + 1)] if vals else []


READERS = {"delimited": read_delimited, "fixed": read_fixed, "dbf": read_dbf, "xlsx": read_xlsx}


def find_files(root, pattern):
    """Files under root whose path (or name) matches the profile's glob, case-insensitively."""
    pat = pattern.replace("\\", "/").lower()
    hits = []
    for dirpath, _, files in os.walk(root):
        for f in files:
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/")
            if fnmatch.fnmatch(rel.lower(), pat) or fnmatch.fnmatch(f.lower(), pat):
                hits.append(os.path.join(dirpath, f))
    return sorted(hits)


def records(root, spec):
    """Rows of one profile section as dicts keyed by the profile's column names ('_' = unused)."""
    fmt = spec.get("format", "delimited")
    paths = find_files(root, spec["file"])
    if not paths:
        raise FileNotFoundError(f"no file matching {spec['file']!r} under {root}")
    for path in paths:
        rows = READERS[fmt](path, spec)
        cols = [w[0] for w in spec["widths"]] if fmt == "fixed" else spec.get("columns")
        if spec.get("header", fmt in ("dbf", "xlsx")):
            head = next(rows, [])
            if not cols:
                cols = [h.strip() for h in head]
            if spec.get("rename"):
                cols = [spec["rename"].get(c, c) for c in cols]
        for _ in range(spec.get("skip_rows", 0)):
            next(rows, None)
        kind_col, by_kind = spec.get("kind_column"), spec.get("by_kind", {})
        for n, row in enumerate(rows, 1):
            if not any(str(v).strip() for v in row):
                continue
            use = cols
            if kind_col is not None and by_kind:
                kind = str(row[cols.index(kind_col)] if kind_col in cols else "").strip().upper()
                use = by_kind.get(kind, cols)
            rec = {c: (str(row[i]).strip() if i < len(row) else "") for i, c in enumerate(use) if c and c != "_"}
            rec["_source"] = f"{os.path.relpath(path, root)}:{n}"
            yield rec


# ---------------------------------------------------------------- building the tables

def instrument_key(v):
    return re.sub(r"\s+", "", str(v or "")).upper()


def party_name(rec):
    if rec.get("name"):
        return rec["name"]
    last, first = rec.get("last", ""), rec.get("first", "")
    return f"{last}, {first}" if last and first else (last or first)


def build(profile, root):
    county = profile["county"]
    out = {t: [] for t in TABLES}
    stats = {"date_failures": [], "skipped_parties": 0}
    docs = {}
    dspec = profile["documents"]
    for r in records(root, dspec):
        key = instrument_key(r.get("instrument"))
        if not key:
            continue
        recorded = parse_date(r.get("recorded"))
        if r.get("recorded") and not recorded:
            stats["date_failures"].append(f"{r['_source']}: {r['recorded']!r}")
        code = r.get("doc_type") or ""
        desc = r.get("doc_desc") or ""
        cls = doc_class(code)
        if cls in ("other", "unknown") and desc:
            cls = doc_class(desc)
        water, water_terms = water_class(code, desc, r.get("remarks"))
        d = {"county": county, "instrument": key, "book_type": r.get("book_type") or dspec.get("book_type", ""),
             "volume": r.get("volume", ""), "page": r.get("page", ""), "recorded": recorded,
             "instrument_date": parse_date(r.get("instrument_date")), "doc_type": code or desc,
             "doc_class": cls, "water": water, "water_terms": water_terms, "consideration": parse_money(r.get("consideration")),
             "pages": parse_int(r.get("pages")), "image_paths": "", "source": r["_source"]}
        if key in docs:                       # same instrument listed twice: keep the first, fill gaps
            for k, v in d.items():
                if not docs[key].get(k) and v:
                    docs[key][k] = v
            continue
        docs[key] = d
    out["documents"] = list(docs.values())

    party_specs = []
    for role in ("grantor", "grantee"):
        if profile.get(role + "s"):
            party_specs.append((profile[role + "s"], role))
    if profile.get("parties"):
        party_specs.append((profile["parties"], None))
    seqs = {}
    for spec, role in party_specs:
        rmap = {k.upper(): v for k, v in spec.get("role_map", {}).items()}
        for r in records(root, spec):
            this = role or rmap.get(str(r.get("role", "")).strip().upper())
            if this not in ("grantor", "grantee"):
                stats["skipped_parties"] += 1
                continue
            key = instrument_key(r.get("instrument"))
            name = party_name(r)
            if not key or not name:
                continue
            seq = parse_int(r.get("seq"))
            if seq is None:
                seqs[(key, this)] = seq = seqs.get((key, this), 0) + 1
            out["parties"].append({"county": county, "instrument": key, "role": this, "seq": seq,
                                   "name": name, "name_norm": name_norm(name)})

    if profile.get("legals"):
        for r in records(root, profile["legals"]):
            key = instrument_key(r.get("instrument"))
            if not key:
                continue
            text = r.get("text", "")
            parsed = parse_legal_text(text)          # the county's own columns win; the text fills the gaps
            row = {"county": county, "instrument": key, "seq": parse_int(r.get("seq")) or 1, "kind": (r.get("kind") or "").upper()}
            for f in LEGAL_FIELDS[4:-1]:
                row[f] = r.get(f) or parsed.get(f, "")
            row["acres"] = parse_money(row["acres"]) if row["acres"] else None
            row["text"] = text
            out["legals"].append(row)
            if key in docs and not docs[key]["water"] and text:     # a legal description naming the water subject
                docs[key]["water"], docs[key]["water_terms"] = water_class(text, legal=True)

    if profile.get("xrefs"):
        for r in records(root, profile["xrefs"]):
            key = instrument_key(r.get("instrument"))
            ref = instrument_key(r.get("ref_instrument"))
            if key and (ref or r.get("ref_volume")):
                out["xrefs"].append({"county": county, "instrument": key, "ref_instrument": ref,
                                     "ref_volume": r.get("ref_volume", ""), "ref_page": r.get("ref_page", ""),
                                     "ref_doc_type": r.get("ref_doc_type", "")})

    link_images(profile, root, docs, stats)
    return out, stats


def link_images(profile, root, docs, stats):
    """Point each document at its image files. Default: the file name (minus extension and any
    page suffix like _0001 or -1) is the instrument number."""
    spec = profile.get("images")
    if not spec:
        stats["images"] = None
        return
    rx = re.compile(spec.get("instrument_regex", r"^(?P<instrument>[A-Za-z0-9-]+?)(?:[_-]\d{1,4})?$"))
    exts = {e.lower() for e in spec.get("extensions", [".tif", ".tiff", ".pdf", ".jpg"])}
    found, orphans = {}, 0
    base = os.path.join(root, spec.get("folder", ""))
    for dirpath, _, files in os.walk(base):
        for f in files:
            stem, ext = os.path.splitext(f)
            if ext.lower() not in exts:
                continue
            m = rx.match(stem if not spec.get("match_path") else os.path.relpath(os.path.join(dirpath, stem), base).replace("\\", "/"))
            key = instrument_key(m.group("instrument")) if m else ""
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/")
            if key in docs:
                found.setdefault(key, []).append(rel)
            else:
                orphans += 1
    for key, paths in found.items():
        docs[key]["image_paths"] = ";".join(sorted(paths))
    stats["images"] = {"documents_with_images": len(found), "documents_without": len(docs) - len(found),
                       "image_files_not_in_index": orphans}


def check(out, stats):
    docs = {d["instrument"] for d in out["documents"]}
    with_party = {p["instrument"] for p in out["parties"]}
    dates = sorted(d["recorded"] for d in out["documents"] if d["recorded"])
    by_class = {}
    for d in out["documents"]:
        by_class[d["doc_class"]] = by_class.get(d["doc_class"], 0) + 1
    unknown_codes = {}
    for d in out["documents"]:
        if d["doc_class"] in ("other", "unknown"):
            unknown_codes[d["doc_type"]] = unknown_codes.get(d["doc_type"], 0) + 1
    by_water, water_codes = {}, {}
    for d in out["documents"]:
        if d.get("water"):
            by_water[d["water"]] = by_water.get(d["water"], 0) + 1
            water_codes[d["doc_type"]] = water_codes.get(d["doc_type"], 0) + 1
    rep = {
        "documents": len(out["documents"]), "parties": len(out["parties"]), "legals": len(out["legals"]), "xrefs": len(out["xrefs"]),
        "recorded_range": [dates[0], dates[-1]] if dates else None,
        "documents_without_parties": len(docs - with_party),
        "documents_without_grantee": len(docs - {p["instrument"] for p in out["parties"] if p["role"] == "grantee"}),
        "parties_not_in_documents": sum(p["instrument"] not in docs for p in out["parties"]),
        "legals_not_in_documents": sum(l["instrument"] not in docs for l in out["legals"]),
        "documents_without_legal": len(docs - {l["instrument"] for l in out["legals"]}) if out["legals"] else None,
        "date_failures": len(stats["date_failures"]), "date_failure_examples": stats["date_failures"][:10],
        "parties_with_unknown_role": stats["skipped_parties"],
        "by_class": dict(sorted(by_class.items(), key=lambda kv: -kv[1])),
        "codes_not_classified": dict(sorted(unknown_codes.items(), key=lambda kv: -kv[1])[:40]),
        "by_water": dict(sorted(by_water.items(), key=lambda kv: -kv[1])),
        "water_codes": dict(sorted(water_codes.items(), key=lambda kv: -kv[1])[:40]),
        "images": stats.get("images"),
    }
    return rep


def write(out, rep, dest):
    os.makedirs(dest, exist_ok=True)
    for name, fields in TABLES.items():
        with open(os.path.join(dest, f"{name}.csv"), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(out[name])
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        rep["parquet"] = False
    else:
        for name, fields in TABLES.items():
            cols = {f: [r.get(f) for r in out[name]] for f in fields}
            pq.write_table(pa.table(cols) if out[name] else pa.table({f: pa.array([], pa.string()) for f in fields}),
                           os.path.join(dest, f"{name}.parquet"))
        rep["parquet"] = True
    with open(os.path.join(dest, "check.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    return dest


def load_profile(path):
    with open(path, encoding="utf-8") as fh:
        p = json.load(fh)
    for need in ("county", "documents"):
        if need not in p:
            raise SystemExit(f"{path}: profile needs {need!r}")
    return p


def check_text(rep):
    L = [f"{rep['documents']:,} documents, {rep['parties']:,} parties, {rep['legals']:,} legals, {rep['xrefs']:,} cross-references"]
    if rep["recorded_range"]:
        L.append(f"recorded {rep['recorded_range'][0]} to {rep['recorded_range'][1]}")
    L.append("by class: " + ", ".join(f"{k} {v:,}" for k, v in rep["by_class"].items()))
    for label, k in (("documents with no parties", "documents_without_parties"), ("documents with no grantee", "documents_without_grantee"),
                     ("parties for an instrument not in the documents file", "parties_not_in_documents"),
                     ("legals for an instrument not in the documents file", "legals_not_in_documents"),
                     ("dates that would not parse", "date_failures"), ("parties with an unknown role code", "parties_with_unknown_role")):
        if rep.get(k):
            L.append(f"  {rep[k]:,} {label}")
    if rep["codes_not_classified"]:
        L.append("document codes to classify: " + ", ".join(f"{k or '(blank)'} {v}" for k, v in list(rep["codes_not_classified"].items())[:15]))
    if rep.get("images"):
        im = rep["images"]
        L.append(f"images: {im['documents_with_images']:,} documents linked, {im['documents_without']:,} without, "
                 f"{im['image_files_not_in_index']:,} image files not in the index")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("action", choices=["build", "check"])
    ap.add_argument("--profile", required=True)
    ap.add_argument("--root", required=True, help="the county's delivery (the import's <county>/<label> folder)")
    ap.add_argument("--out", help="where the tables go (default: <root>/normalized)")
    a = ap.parse_args(argv)
    profile = load_profile(a.profile)
    out, stats = build(profile, a.root)
    rep = check(out, stats)
    print(check_text(rep))
    if a.action == "build":
        dest = write(out, rep, a.out or os.path.join(a.root, "normalized"))
        print(f"written to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
