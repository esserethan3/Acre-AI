"""
instruments — the recorded documents that run with a tract: found by the legal
description they carry, labelled by how they were matched, read by software
(OCR, then rules), put in order as a chain of title and a runsheet.

WHERE THE INSTRUMENTS COME FROM
  clerk    the county clerk's index rows, as deeds_clerk.py stores them
           (cad_local/<County>.instruments.json): type, file date, volume and
           page or instrument number, grantors, grantees, the legal fields.
           A clerk row is public record; the names on it are served by these
           routes to the signed-in workspace only (as offers.py serves its
           contacts) and never enter the index, the engine or the memo.
  sample   records_sample.py: a fictitious set, watermarked, flagged on every
           row, shown only when someone asks for it on a tract whose county
           has no clerk rows loaded. It exists to show the desk, not a title.

HOW A ROW IS MATCHED TO A TRACT — the label says which, and why
  EXACT     the legal description names the tract's survey unit: its abstract
            or survey AND its section and block (or survey number)
  ABSTRACT  the legal description names the abstract or survey only — the
            instrument may cover any part of a larger survey
  NAME ONLY no legal description on the row names the tract; a party on it is
            a party in the tract's EXACT chain. A blanket lien ("all lands of
            grantor in the county") reads this way and needs a person.

READING. A page image is read by tesseract (word boxes and confidences), then
by rules per instrument type for the terms a landman pulls first: parties,
date, primary term, royalty, the land, reservations, the instrument it
refers to. Every value carries the confidence of the words it came from;
anything under the bar, and any reference to an instrument not in hand, is
listed as needing a human look. Read by software, not a person: not legal
advice and not a title opinion.
"""
from __future__ import annotations
import csv, io, json, math, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (HERE, os.path.join(ROOT, "platform", "bulk")):
    if p not in sys.path:
        sys.path.insert(0, p)
import landrecords                                                   # noqa: E402
import texasday                                                      # noqa: E402

PAGES = os.path.join(landrecords.CACHE, "pages")
READS = os.path.join(landrecords.CACHE, "reads")
LOW_CONF = 80.0                       # a word read under this is a word a person should look at
COPY_FEE_PER_PAGE = 1.00              # Tex. Loc. Gov't Code §§118.011, 118.0145: a non-certified copy, up to $1 a page
READ_VERSION = "rd-2"

KIND = {  # type text -> (class, chip)
    "deed": ("conveyance", "Deeds"), "warranty deed": ("conveyance", "Deeds"), "special warranty deed": ("conveyance", "Deeds"),
    "probate": ("conveyance", "Probate"), "oil and gas lease": ("lease", "Leases"), "assignment": ("assignment", "Leases"),
    "release of lien": ("release", "Releases"), "release": ("release", "Releases"), "partial release": ("release", "Releases"),
    "pooling": ("pooling", "Pooling"), "easement": ("easement", "Easements"), "right-of-way": ("easement", "Easements"),
    "deed of trust": ("lien", "Liens"), "lien": ("lien", "Liens"), "plat": ("plat", "Plats"),
}


# the clerks' own abbreviations on the index, as Martin County's vendor prints them: pattern -> KIND key
ABBREV = [(r"\b(?:PART(?:IAL)? )?REL(?:EASE)?\b|\bRELS?\b", "release"), (r"\bDT\b|DEED OF TRUST|\bD/T\b|DT ASG", "deed of trust"),
          (r"\bOGL\b|OIL,? ?GAS|\bOGML\b|\bLEASE\b|\bLSE\b", "oil and gas lease"), (r"\bASG|ASSIGN|\bASGMT|\bASGN", "assignment"),
          (r"\bPROB|PROBATE|MUNIMENT|\bWILL\b|HEIRSHIP|\bEST(?:ATE)? ", "probate"), (r"POOL|DESIGN_POO|UNITIZ|\bUNIT ", "pooling"),
          (r"\bROW\b|R/W|RIGHT[- ]OF[- ]WAY|EASEM?E?N?T|PIPELINE", "easement"), (r"\bPLAT\b", "plat"),
          (r"\bLIEN\b|\bMML\b|\bFTL\b|\bSTL\b|ABSTRACT (?:OF )?JUDG|\bAJ\b|JUDGM|MECHANIC|TAX LIEN|\bUCC\b|FINANC", "lien"),
          (r"\bWDVL\b|WARRANTY DEED|\bW/?D\b|\bW[. ]{1,2}D\b|\bGEN WD\b|SPEC(?:IAL)?_? ?WD|\bSWD\b|MINERAL DEED|\bMD\b|\bMIN(?:ERAL)? ?(?:&|AND) ?ROY|ROYALTY DEED|\bMRC\b|\bMROR|\bDEED\b|CONVE|^CONV\b|GIFT DEED|QUIT ?CLAIM|\bQCD\b|PARTITION", "deed"),
          (r"C/C.?PROB|HRSHP|HEIRSHIP|\bPROB\b", "probate"), (r"MEMO.?OGL|MEMO.*LEASE|\bPEA\b", "oil and gas lease"), (r"\bEASE\b|PL EASE|\bPLE\b", "easement"),
          (r"ABOSCON|\bABOS\b|\bA ?B ?/?S\b", "assignment")]


def kind_of(type_text: str | None) -> tuple[str, str]:
    # the vendor's codes join words with underscores ("REL_LIEN"): read them as words, and a release before the lien it
    # names, so a release of lien is a release and never a lien
    t = (type_text or "").lower().replace("_", " ")
    if re.search(ABBREV[0][0], t.upper()):
        return KIND["release"]
    for k in ("release of lien", "partial release", "release", "deed of trust", "probate", "assignment", "oil and gas lease", "pooling",
              "right-of-way", "easement", "special warranty deed", "warranty deed", "plat", "lien", "deed"):
        if k in t:
            return KIND[k]
    up = (type_text or "").upper()
    for pat, k in ABBREV:
        if re.search(pat, up) or re.search(pat, up.replace("_", " ")):
            return KIND[k]
    return ("other", "Other")


# ---------------------------------------------------------------- loading --
def _norm(s: str | None) -> str:
    return re.sub(r"[^A-Z0-9 ]", "", re.sub(r"\s+", " ", (s or "").upper())).strip()


# what a party's name carries besides the name: "et al", the capacity it signed in, a note in brackets
# ("Foster, et al, Hugh M., III", "Fay Holt, Deceased, Co-Indep. Exec. of the Est. of", "SMITH JOHN TRUSTEE")
_ROLE = re.compile(r"\b(?:ET ?AL|ET ?UX|ET ?VIR|DECEASED|DECD|DEC D|TRUSTEES?|A I F|AIF|AGENT|ATTY IN FACT|ATTORNEY IN FACT|"
                   r"CO ?IND\w* EXEC\w*|IND\w* EXEC\w*|EXEC\w*|ADMR\w*|ADMINISTRAT\w*|GUARDIAN\w*|SUCCESSORS?(?: IN INT\w*)?|INDIV\w*|"
                   r"IN RE|EST OF|ESTATE OF|OF THE EST(?:ATE)? OF)\b")


def _party(s: str) -> str:
    n = _norm(re.sub(r"\([^)]*\)", " ", s or ""))
    n = re.sub(r"^(THE )?ESTATE OF ", "", n)
    n = _ROLE.sub(" ", n)
    return re.sub(r"\s+", " ", n).strip()


_CLERK_CACHE: dict = {}


def clerk_rows(county: str) -> list[dict]:
    """The county's loaded instruments, read once per file version: a county's file runs to
    tens of megabytes and every records call needs it."""
    path = os.path.join(ROOT, "cad_local", f"{county}.instruments.json")
    if not os.path.exists(path):
        return []
    stamp = (os.path.getmtime(path), os.path.getsize(path))
    hit = _CLERK_CACHE.get(county)
    if hit and hit[0] == stamp:
        return hit[1]
    out = _read_clerk_rows(county, path)
    _CLERK_CACHE[county] = (stamp, out)
    return out


def _read_clerk_rows(county: str, path: str) -> list[dict]:
    import cadio
    out = []
    for k, r in cadio.iter_records(path):
        if k.startswith("_") or not isinstance(r, dict) or not r.get("found", True):
            continue
        lg = r.get("_legal") or {}
        out.append({"id": f"C{k}", "source": "clerk", "sample": False, "county": county, "book": r.get("book") or "OPR", "type": r.get("type_code") or "Instrument",
                    "dated": None, "filed": _iso(r.get("file_date_raw")), "volume": r.get("volume"), "page": r.get("page"),
                    "inst": r.get("file_no"), "pages": int(re.sub(r"[^0-9]", "", str(r.get("pages") or "")) or 0) or None,
                    "film_code": r.get("film_code"), "grantors": r.get("_grantors") or [], "grantees": r.get("_grantees") or [],
                    "legal": {kk: (v if isinstance(v, str) else " ".join(v)) for kk, v in lg.items()}, "legal_raw": r.get("legal_raw") or "", "index_only": True,
                    "retrieved": r.get("retrieved")})
    return out


_MONTHS = {"JAN": 1, "FEB": 2, "MAR": 3, "MCH": 3, "APR": 4, "APL": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}


def _iso(s) -> str | None:
    """A clerk's date as ISO: the vendor's M/D/YYYY, ISO itself, or an index book's hand-written
    'M D YY' and 'Mch 11 85' (a two-digit year in the ledgers is the 1800s or 1900s; the books end in 1992)."""
    t = str(s or "").strip()
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return m.group(0)
    m = re.match(r"(?:RE-?\s*)?(\d{1,2}|[A-Za-z]{3,5})\.?\s+(\d{1,2})\s+(\d{2}|\d{4})\s*$", t, re.I)
    if not m:
        return None
    mo = int(m.group(1)) if m.group(1).isdigit() else _MONTHS.get(m.group(1)[:3].upper(), 0)
    d, y = int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    if y < 100:
        y += 1900                                            # the loader writes the ledgers' dates with the century; this is the fallback
    return f"{y:04d}-{mo:02d}-{d:02d}"


def sample_rows(county: str, apn: str) -> list[dict]:
    import records_sample as rs
    if county.lower() != rs.COUNTY.lower() or str(apn) != rs.APN:
        return []
    out = []
    for d in rs.SET:
        out.append({**{k: v for k, v in d.items() if k != "body"}, "source": "sample", "sample": True, "index_only": bool(d.get("index_only"))})
    return out


def sample_tract() -> tuple[str, str]:
    import records_sample as rs
    return rs.COUNTY, rs.APN


def sample_available(county: str, apn: str) -> bool:
    import records_sample as rs
    return county.lower() == rs.COUNTY.lower() and str(apn) == rs.APN


# --------------------------------------------------------------- matching --
def _unit(legal: dict) -> dict:
    """The survey unit a row's legal fields name: abstract, survey, section, block."""
    L = {k.lower(): str(v) for k, v in (legal or {}).items() if v}
    get = lambda *ks: next((L[k] for k in ks if L.get(k)), "")
    sec = lambda v: re.sub(r"[^0-9A-Z]", "", v.upper()).lstrip("0")
    section = sec(get("sec", "section"))
    return {"abstract": re.sub(r"[^0-9]", "", get("abst", "abstract", "abs")).lstrip("0"),
            "survey": _norm(get("survey", "sur")), "section": section,
            "sections": {sec(x) for x in get("secs").split()} | ({section} if section else set()),   # a ledger row can name several sections
            "block": landrecords._blk(get("block", "blk")), "lot": get("lot")}


def _blk_ok(unit_block: str, survey_block: str) -> bool:
    """A row's block agrees with a survey's: the same block, and the same township where both name one
    ("35 T1N" is not "35 T2N"; a ledger's "34 T3", written without N or S, agrees with "34 T3N")."""
    if not survey_block:
        return True
    a, b = unit_block.split(), survey_block.split()
    if not a or a[0] != b[0]:
        return False
    ta, tb = next((x for x in a[1:] if x.startswith("T")), ""), next((x for x in b[1:] if x.startswith("T")), "")
    return not ta or not tb or tb.startswith(ta)


def _same_survey(a: str, b: str) -> bool:
    """Two survey names as an index and the survey layer spell them: spacing and punctuation aside
    ('LASALLE CSL' and 'LA SALLE CSL'), and one letter's slip ('BRISCO' for 'BRISCOE')."""
    x, y = a.replace(" ", ""), b.replace(" ", "")
    if not x or not y:
        return False
    if x in y or y in x:
        return True
    if len(x) < 6 or len(y) < 6 or x[0] != y[0] or abs(len(x) - len(y)) > 2:
        return False
    import difflib
    return difflib.SequenceMatcher(None, x, y).ratio() >= 0.9


# an index entry that names no land: blank, "see record", "see instrument", "multiple properties", a reference to another instrument
_UNNAMED = re.compile(r"^(?:|SEE (?:RECORD|INSTRUMENT|EXHIBIT.*|ATTACHED.*)|MULTIPLE PROPERTIES.*|NO EXHIBIT.*|REF .*|BLANKET.*|VARIOUS.*|ALL (?:PROPERTY|LAND).*)$")


def _survey_keys(surveys: list[dict]) -> list[tuple]:
    """Each survey's comparable parts, normalised once per call rather than once per row."""
    return [((s.get("abstract_no") or "").lstrip("0"), _norm(s.get("survey")), (s.get("section") or "").lstrip("0"), landrecords._blk(s["block"]) if s.get("block") else "", s) for s in surveys]


_FIRM = re.compile(r"\b(INC|CO|CORP|CORPORATION|COMPANY|LTD|LP|LLC|BANK|TRUST|PARTNERS|PARTNERSHIP|ASSN|ASSOCIATION|CHURCH|DISTRICT|COUNTY|CITY|STATE|OF)\b")


def _name_forms(p: str) -> set:
    """A party as the clerk wrote it, and for a person the other name order too: the vendor's index
    writes 'YATER WILLA JO', the hand-written index books write the grantee 'Willa Jo Yater'."""
    n = _party(p)
    out = {n}
    w = n.split()
    if 2 <= len(w) <= 4 and not _FIRM.search(n):
        out.add(" ".join([w[-1]] + w[:-1]))                 # Willa Jo Yater -> YATER WILLA JO
        out.add(" ".join(w[1:] + [w[0]]))                   # YATER WILLA JO -> WILLA JO YATER
    return out


def _names_of(inst: dict) -> frozenset:
    n = inst.get("_names")
    if n is None:
        n = inst["_names"] = frozenset().union(*(_name_forms(p) for p in (inst.get("grantors") or []) + (inst.get("grantees") or [])))
    return n


def match(inst: dict, surveys: list[dict], chain_parties: set, keys: list[tuple] | None = None) -> dict:
    u = inst.get("_unit")
    if u is None:
        u = inst["_unit"] = _unit(inst.get("legal") or {})           # kept on the cached row: a county's file is read once, matched on every call
    keys = keys if keys is not None else _survey_keys(surveys)
    if not (u["survey"] or u["abstract"] or u["section"]):
        keys = []                                                     # nothing to match a survey against
    for ab, sv, sec, blk, s in keys:
        abs_hit = bool(u["abstract"]) and u["abstract"] == ab
        sur_hit = bool(u["survey"]) and bool(sv) and _same_survey(u["survey"], sv)
        sec_hit = bool(sec) and sec in u["sections"]
        if (abs_hit or sur_hit) and sec_hit and _blk_ok(u["block"], blk):
            return {"label": "EXACT", "why": f"its legal description names {landrecords.survey_label(s)}"}
    for ab, sv, sec, blk, s in keys:
        survey_only = u["survey"] and sv and _same_survey(u["survey"], sv) and not u["section"]
        if survey_only and blk and not (u["block"] and _blk_ok(u["block"], blk)):
            survey_only = False      # a survey laid out in blocks (the T&P grid): a row naming no block, or another, does not place land here
        if (u["abstract"] and u["abstract"] == ab) or survey_only:
            return {"label": "ABSTRACT", "why": f"its legal description names {s.get('abstract') or s.get('survey')} but no section — it may cover another part of the survey"}
    unnamed = not (inst.get("legal") or {}) and _UNNAMED.match((inst.get("legal_raw") or "").strip().upper()) is not None
    if not unnamed and u["sections"] and not (u["survey"] or u["abstract"]) and chain_parties and _names_of(inst) & chain_parties:
        for ab, sv, sec, blk, s in keys or _survey_keys(surveys):
            if sec and sec in u["sections"] and (not u["block"] or _blk_ok(u["block"], blk)):
                return {"label": "NAME ONLY", "why": f"its description names section {sec} with no survey, as the tract's {landrecords.survey_label(s)}; a party on it is in the tract's chain"}
    if unnamed and chain_parties and _names_of(inst) & chain_parties:       # a row whose index entry names any other land is not this tract's

        return {"label": "NAME ONLY", "why": "no legal description on the row names this tract; a party on it is in the tract's chain"}
    return {"label": None, "why": "no legal description or party ties it to this tract"}


_SURVEY_CACHE: dict = {}


def surveys_cached(county: str, apn: str) -> dict:
    """The tract's surveys from the survey layer, kept ten minutes: the desk asks for them on every tab."""
    k = (county, apn); hit = _SURVEY_CACHE.get(k)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    sv = landrecords.surveys_on(county, apn)
    _SURVEY_CACHE[k] = (time.time(), sv)
    return sv


def for_tract(county: str, apn: str, use_sample: bool = False) -> dict:
    """Everything recorded that runs with the tract. Served from the tract's property file when one was
    built from the county's current files (property_files.py), else matched now."""
    if not use_sample:
        pf = property_file(county, apn)
        if pf is not None:
            return pf
    return for_tract_live(county, apn, use_sample)


def for_tract_live(county: str, apn: str, use_sample: bool = False) -> dict:
    rows = clerk_rows(county)
    source = "clerk"
    if not rows and use_sample and sample_available(county, apn):
        rows, source = sample_rows(county, apn), "sample"
    try:
        surveys = surveys_cached(county, apn).get("surveys") or []
    except landrecords.NoAnswer:
        if rows:                                 # they are matched to the tract by its surveys: none would seem its own
            raise
        surveys = None
    silent, surveys = surveys is None, surveys or []
    keys = _survey_keys(surveys)
    first = [(r, match(r, surveys, set(), keys)) for r in rows]
    # the tract's chain: the parties on the conveyances and probate matched EXACT (the owners), not the
    # operators on every lease and assignment, whose names run through the whole county's index; and the
    # owner the appraisal district has on the roll today
    owners = [r for r, m in first if m["label"] == "EXACT" and kind_of(r.get("type"))[0] == "conveyance"]
    chain = set().union(*(_names_of(r) for r in owners)) if owners else set()
    own = owner_forms(county, apn) if source == "clerk" else set()
    chain = {n for n in chain | own if _chain_name(n)}
    out = []
    for r, m in first:
        if m["label"] is None:
            m = match(r, surveys, chain, keys)
        if m["label"] is None:
            continue
        k, chip = kind_of(r.get("type"))
        out.append({**r, "match": m["label"], "match_why": m["why"], "class": k, "chip": chip, "ref": ref_of(r)})
    out.sort(key=lambda r: (r.get("filed") or r.get("dated") or "", r["id"]))
    for i, r in enumerate(out, 1):
        r["no"] = i
    probate, court = court_records_for(county, chain) if source == "clerk" else ([], [])
    return {"instruments": out, "source": source if rows else None, "surveys": surveys, "surveys_silent": silent,
            "sample_available": sample_available(county, apn) and not clerk_rows(county),
            "clerk_loaded": bool(clerk_rows(county)), "probate": probate, "court": court, "owner_names": sorted(own)}


# ------------------------------------------------- owner, probate, court --
# a name too common or too official to tie a record to one tract
_GENERIC = re.compile(r"^(?:(?:THE )?STATE OF TEXAS|STATE|TEXAS|.*\bCOUNTY\b.*|UNKNOWN.*|(?:THE )?PUBLIC|CITY OF .*|UNITED STATES.*|USA|"
                      r"RECORD OWNERS?|OWNERS?|HEIRS?|VARIOUS|NONE)$")


def _chain_name(n: str) -> bool:
    """A name that can stand for the tract's chain: two words at least, not an official or generic one."""
    return len(n.split()) >= 2 and len(n) >= 6 and not _GENERIC.match(n)


def owner_forms(county: str, apn: str) -> set:
    """The roll's owner of the tract, in the forms an index writes it (the first owner of an '&' pair too)."""
    o = ((landrecords.tract(county, apn) or {}).get("_owner") or "").strip()
    if not o:
        return set()
    out = _name_forms(o)
    if "&" in o:
        out |= _name_forms(o.split("&")[0])
    return {n for n in out if _chain_name(n)}


_COURT_TAGS = re.compile(r"\b(?:IMOM|IMO|ITIO|ITO|NCP|IN RE|AS REP\w*|A CHILD|ET ?AL|ET ?UX)\b")
_SIDE_CACHE: dict = {}


def _side_files(county: str) -> list[str]:
    return [os.path.join(ROOT, "cad_local", f"{county}.{k}.json") for k in ("probate", "court")]


def court_index(county: str) -> dict:
    """The county's probate causes and land suits (lgs_courtindex.py), with every party name in the forms
    an index writes it, read once per file version."""
    paths = _side_files(county)
    stamp = tuple((os.path.getmtime(p), os.path.getsize(p)) if os.path.exists(p) else None for p in paths)
    hit = _SIDE_CACHE.get(county)
    if hit and hit[0] == stamp:
        return hit[1]
    probate = json.load(open(paths[0])) if os.path.exists(paths[0]) else []
    court = json.load(open(paths[1])) if os.path.exists(paths[1]) else []
    by: dict = {}
    for i, p in enumerate(probate):
        for f in _name_forms(p.get("name") or ""):
            if not _FIRM.search(f):
                by.setdefault(f, []).append(("probate", i))
    for i, c in enumerate(court):
        for side in ("plaintiff", "defendant"):
            for f in _name_forms(_COURT_TAGS.sub(" ", (c.get(side) or "").upper())):
                by.setdefault(f, []).append(("court", i))
    out = {"probate": probate, "court": court, "by_name": by}
    _SIDE_CACHE[county] = (stamp, out)
    return out


COURT_NAME_CAP = 25    # a name on more land suits than this is an operator or a lender, not a sign of one tract


def court_records_for(county: str, chain: set) -> tuple[list[dict], list[dict]]:
    """Probate causes whose decedent, and land suits a party to which, is a name in the tract's chain. A name
    that is a party to more than COURT_NAME_CAP of the county's land suits ties none of them to a tract."""
    ix = court_index(county)
    hits: dict = {"probate": {}, "court": {}}
    for n in chain:
        found = ix["by_name"].get(n, [])
        if sum(1 for kind, _ in found if kind == "court") > COURT_NAME_CAP:
            found = [(kind, i) for kind, i in found if kind != "court"]
        for kind, i in found:
            hits[kind].setdefault(i, set()).add(n)
    probate = [{**ix["probate"][i], "match": "NAME ONLY", "match_why": f"the decedent is a party in the tract's chain ({', '.join(sorted(ns))})"}
               for i, ns in sorted(hits["probate"].items())]
    court = [{**ix["court"][i], "match": "NAME ONLY", "match_why": f"a party to the suit is in the tract's chain ({', '.join(sorted(ns))})"}
             for i, ns in sorted(hits["court"].items())]
    probate.sort(key=lambda r: r.get("filed") or ""); court.sort(key=lambda r: r.get("filed") or "")
    return probate, court


# --------------------------------------------------------- property files --
# A tract's property file holds everything for_tract_live finds, built ahead (property_files.py) so the
# tract's page opens on it at once. It is served only while it was built from the county's current
# instrument, probate and court files and the current matcher; otherwise the tract is matched live.
PROPERTY_FILES = os.path.join(ROOT, "cad_local", "property_files")
MATCH_VERSION = "pf-4"                 # pf-4: a release of lien coded REL_LIEN is a release, W.D. a deed
_PF_CACHE: dict = {}


def property_stamp(county: str) -> list:
    paths = [os.path.join(ROOT, "cad_local", f"{county}.instruments.json")] + _side_files(county)
    return [MATCH_VERSION] + [[os.path.getmtime(p), os.path.getsize(p)] if os.path.exists(p) else None for p in paths]


def property_file_path(county: str, apn: str) -> str:
    return os.path.join(PROPERTY_FILES, county, re.sub(r"[^A-Za-z0-9._-]", "_", str(apn)) + ".json")


def property_file(county: str, apn: str) -> dict | None:
    p = property_file_path(county, apn)
    if not os.path.exists(p):
        return None
    st = os.path.getmtime(p)
    hit = _PF_CACHE.get(p)
    if hit and hit[0] == st:
        d = hit[1]
    else:
        d = json.load(open(p)); _PF_CACHE[p] = (st, d)
    return d if d.get("stamp") == property_stamp(county) else None


def write_property_file(county: str, apn: str, t: dict) -> str:
    p = property_file_path(county, apn); os.makedirs(os.path.dirname(p), exist_ok=True)
    clean = {**t, "instruments": [{k: v for k, v in r.items() if not k.startswith("_")} for r in t["instruments"]],
             "county": county, "apn": str(apn), "stamp": property_stamp(county), "built": texasday.minute()}
    with open(p + ".tmp", "w") as fh:
        json.dump(clean, fh, separators=(",", ":"), default=list)
    os.replace(p + ".tmp", p)
    return p


def ref_of(r: dict) -> str:
    if r.get("volume") and r.get("page"):
        return f"Vol {r['volume']} Pg {r['page']}"
    if r.get("inst"):
        return f"Inst. {r['inst']}"
    return r.get("film_code") or "—"


# ------------------------------------------------------------------ pages --
def _font(names, size):
    from PIL import ImageFont
    for n in names:
        for d in ("/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/freefont", "/usr/share/fonts/truetype/dejavu"):
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap(draw, text, font, width):
    out = []
    for para in text.split("\n"):
        words, line = para.split(" "), ""
        for w in words:
            t = (line + " " + w).strip()
            if draw.textlength(t, font=font) <= width:
                line = t
            else:
                out.append(line); line = w
        out.append(line)
    return out


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _month(iso: str) -> str:
    return ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][int(iso[5:7]) - 1]


def render_sample(inst_id: str) -> list[str]:
    """Draw a sample instrument's pages (letter, 150 dpi), watermarked; cached."""
    import records_sample as rs
    from PIL import Image, ImageDraw
    d = next((x for x in rs.SET if x["id"] == inst_id), None)
    if not d or d.get("index_only") or not d.get("body"):
        return []
    folder = os.path.join(PAGES, "sample")
    os.makedirs(folder, exist_ok=True)
    paths = [os.path.join(folder, f"{inst_id}-p{i + 1}.png") for i in range(d["pages"])]
    if all(os.path.exists(p) for p in paths):
        return paths
    W, H, M = 1275, 1650, 120
    body_f = _font(["LiberationMono-Regular.ttf", "FreeMono.ttf", "DejaVuSansMono.ttf"], 22)
    head_f = _font(["LiberationMono-Bold.ttf", "FreeMonoBold.ttf", "DejaVuSansMono-Bold.ttf"], 27)
    small = _font(["LiberationSans-Regular.ttf", "FreeSans.ttf", "DejaVuSans.ttf"], 17)
    hand = _font(["FreeSerifItalic.ttf", "LiberationSerif-Italic.ttf", "DejaVuSerif-Italic.ttf"], 30)
    pages = [Image.new("RGB", (W, H), (252, 251, 247)) for _ in paths]
    # watermark first, faint enough to binarise away
    for im in pages:
        wm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        wd = ImageDraw.Draw(wm)
        big = _font(["LiberationSans-Bold.ttf", "FreeSansBold.ttf", "DejaVuSans-Bold.ttf"], 120)
        wd.text((W / 2, H / 2), "SAMPLE", font=big, fill=(200, 40, 40, 34), anchor="mm")
        wm = wm.rotate(35, resample=Image.Resampling.BICUBIC, center=(W / 2, H / 2))
        im.paste(wm, (0, 0), wm)
    # recording stamp on page 1: says SAMPLE, names no clerk
    dr = ImageDraw.Draw(pages[0])
    ref = (f"Vol {d['volume']} Pg {d['page']}" if d.get("volume") else "") + (("  " if d.get("volume") else "") + f"Inst. {d['inst']}" if d.get("inst") else "")
    sx, sy = W - M - 330, 70
    dr.rectangle([sx, sy, sx + 330, sy + 92], outline=(120, 60, 60), width=2)
    for i, t in enumerate(["SAMPLE RECORDING STAMP", f"Filed {d['filed']}", ref]):
        dr.text((sx + 12, sy + 10 + i * 26), t, font=small, fill=(120, 60, 60))
    y, page = 200, 0
    lines = []
    ack = ["THE STATE OF TEXAS  §\nCOUNTY OF MIDLAND    §",
           f"This instrument was acknowledged before me on the {_ordinal(int(d['dated'][8:10]))} day of {_month(d['dated'])}, {d['dated'][:4]}, by the person or persons named above.",
           "______________________\nNotary Public, State of Texas (SAMPLE)"]
    for i, para in enumerate(d["body"] + ack):
        f = head_f if i == 0 else body_f
        for ln in _wrap(dr, para, f, W - 2 * M):
            lines.append((ln, f, i == 0))
        lines.append(("", body_f, False))
    per_page = max(1, math.ceil(len(lines) / len(pages)))
    for n, (ln, f, centre) in enumerate(lines):
        page = min(len(pages) - 1, n // per_page)
        if n % per_page == 0:
            y = 200 if page == 0 else 140
        dr = ImageDraw.Draw(pages[page])
        if centre:
            dr.text((W / 2, y), ln, font=f, fill=(25, 25, 30), anchor="mt")
        else:
            dr.text((M, y), ln, font=f, fill=(25, 25, 30))
        y += 36 if f is body_f else 46
    for i, im in enumerate(pages):
        dr = ImageDraw.Draw(im)
        dr.text((W / 2, H - 70), rs.NOTICE, font=small, fill=(150, 40, 40), anchor="mm")
        dr.text((W - M, H - 40), f"Page {i + 1} of {len(pages)}", font=small, fill=(90, 90, 90), anchor="rm")
    if d.get("margin_note"):
        # a hand-written correction in ink: each letter drawn on its own, a little off the line and off the
        # upright, then softened — what a pen does and a typeface does not, and what OCR reads less surely
        import random
        from PIL import ImageFilter
        rnd = random.Random(inst_id)
        note = Image.new("RGBA", (720, 110), (0, 0, 0, 0))
        x = 6
        for ch in d["margin_note"]:
            if ch == " ":
                x += 13 + rnd.randint(0, 5); continue
            gl = Image.new("RGBA", (48, 60), (0, 0, 0, 0))
            ImageDraw.Draw(gl).text((8, 6), ch, font=hand, fill=(28, 46, 138, 240))
            gl = gl.rotate(rnd.uniform(-14, 14), resample=Image.Resampling.BICUBIC)
            note.alpha_composite(gl, (x, 22 + rnd.randint(-6, 6)))
            x += int(hand.getlength(ch)) + rnd.randint(-2, 2)
        note = note.filter(ImageFilter.GaussianBlur(0.9)).rotate(-3, resample=Image.Resampling.BICUBIC, expand=True)
        pages[0].paste(note, (M - 10, 92), note)
    for im, p in zip(pages, paths):
        im.save(p, optimize=True)
    return paths


# ------------------------------------------------------------------- OCR --
class Unread(list):
    """A page tesseract could not read in its time, or that no tesseract is there to read: no words, and a reason the
    reading carries."""
    def __init__(self, why: str = "not read: the page took longer than the reader allows (a drawing or a dense scan)"):
        super().__init__(); self.why = why


def ocr(path: str) -> list[dict]:
    """tesseract's words with their boxes and confidences. A page that runs past the time limit (a survey drawing's line
    work can) comes back Unread, so one page cannot sink the reading of the rest; and so does every page on a host
    without tesseract (the container of deploy/ holds none)."""
    try:
        out = subprocess.run(["tesseract", path, "stdout", "--psm", "3", "-l", "eng", "tsv"], capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return Unread()
    except FileNotFoundError:
        return Unread("not read: this host has no page reader (tesseract)")
    words = []
    rd = csv.reader(io.StringIO(out.stdout), delimiter="\t", quoting=csv.QUOTE_NONE)
    head = next(rd, None)
    for r in rd:
        if len(r) < 12 or r[0] != "5":
            continue
        t = r[11].strip()
        if not t:
            continue
        words.append({"t": t, "conf": float(r[10]), "x": int(r[6]), "y": int(r[7]), "w": int(r[8]), "h": int(r[9]),
                      "block": int(r[2]), "par": int(r[3]), "line": int(r[4])})
    return words


# ------------------------------------------------------------------ rules --
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10}
P = {
    "dated": r"(?:made|executed|signed|dated)\s+(?:on\s+)?(?:this|the)\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+day\s+of\s+([A-Z][a-z]+),?\s+(\d{4})",
    "lessor": r"between\s+(.{3,80}?),\s+(?:a\s+[^,]{3,40},\s+)?as\s+Lessor",
    "lessee": r"Lessor,?\s+and\s+(.{3,80}?),\s+(?:a\s+[^,]{3,40},\s+)?as\s+Lessee",
    "term": r"term\s+of\s+([a-z\-]+)\s*\((\d+)\)\s*(years?|months?)",
    "royalty": r"royalt\w*[^.]{0,120}?\b(one-[a-z]+|three-sixteenths|[a-z]+-[a-z]+)\s*\((\d+/\d+)\)",
    "land": r"((?:All of|The\s+(?:North|South|East|West)\s+one-half\s+\([NSEW]/2\)\s+of)\s+Section\s+\d+.{0,160}?containing\s+[\d,.]+\s+acres)",
    "grantor": r"(?:That\s+)?([A-Z][A-Z0-9 .,&'-]{2,70}?),\s+(?:a\s+[^,]{3,40},\s+)?as\s+(?:Grantor|Releasor|Assignor|Operator)",
    "grantee": r"(?:unto|to|by)\s+(?:the\s+said\s+)?([A-Z][A-Z0-9 .,&'-]{2,70}?),\s+(?:a\s+[^,]{3,40},\s+)?(?:as\s+)?(?:Grantee|Releasee|Assignee|Beneficiary)",
    "reservation": r"(reserved\s+unto\s+Grantor.{0,80}?undivided\s+([a-z\-]+)\s*\((\d+/\d+)\)\s+interest\s+in\s+and\s+to\s+all\s+of\s+the\s+oil,?\s+gas\s+and\s+other\s+minerals)",
    "refers_to": r"(?:recorded\s+in\s+Volume\s+(\d+),\s*Page\s+(\d+)|recorded\s+as\s+Instrument\s+No\.?\s*([0-9]{4}-[0-9]{5,8})|Vol\.?\s*(\d+)\s*P[gG]\.?\s*(\d+))",
    "unit": r"(SAMPLE\s+\d+\s+UNIT|[A-Z][A-Z0-9 ]{2,40}\s+UNIT),\s+containing\s+([\d,.]+)\s+acres",
    "unit_tract": r"Tract\s+1:\s+(.{0,140}?Section\s+(\d+).{0,120}?containing\s+([\d,.]+)\s+acres)",
    "width": r"easement\s+([a-z\-]+)\s*\((\d+)\)\s*feet\s+in\s+width\s+for\s+(?:an?\s+)?([a-z ]{3,40}?)[,.]",
    "decedent": r"ESTATE\s+OF\s+([A-Z][A-Z .'-]{2,40}?),\s+DECEASED",
    "devisee": r"to\s+([A-Z][A-Z0-9 .,&'-]{2,60}?),\s+the\s+sole\s+devisee",
}
HL = {"lessor": "party", "lessee": "party", "grantor": "party", "grantee": "party", "decedent": "party", "devisee": "party",
      "dated": "term", "term": "term", "royalty": "term", "reservation": "term", "width": "term", "unit": "term",
      "land": "legal", "unit_tract": "legal", "refers_to": "ref"}
LABEL = {"lessor": "Lessor", "lessee": "Lessee", "grantor": "Grantor", "grantee": "Grantee", "dated": "Dated", "term": "Primary term",
         "royalty": "Royalty", "land": "Land", "reservation": "Mineral reservation", "refers_to": "Refers to", "unit": "Unit",
         "unit_tract": "This tract in the unit", "width": "Easement", "decedent": "Decedent", "devisee": "Devisee"}
WANT = {"lease": ["lessor", "lessee", "dated", "term", "royalty", "land"],
        "conveyance": ["grantor", "grantee", "dated", "land", "reservation", "decedent", "devisee"],
        "release": ["grantor", "grantee", "dated", "refers_to", "land"], "assignment": ["grantor", "grantee", "dated", "refers_to", "land"],
        "pooling": ["grantor", "unit", "unit_tract", "refers_to"], "easement": ["grantor", "grantee", "dated", "width", "land"],
        "lien": ["grantor", "grantee", "dated"], "other": ["grantor", "grantee", "dated", "land"]}


def _text_index(pages_words: list[list[dict]]):
    """One string for the document, and for every character the word it came from."""
    text, owner = [], []
    for pi, words in enumerate(pages_words):
        last = None
        for wi, w in enumerate(words):
            key = (w["block"], w["par"], w["line"])
            sep = " " if last is None or key == last else "\n"
            if text:
                text.append(sep); owner.append(None)
            text.append(w["t"]); owner.extend([(pi, wi)] * len(w["t"]))
            last = key
        text.append("\n\f"); owner.extend([None, None])
    return "".join(text), owner


def _value(key: str, m: re.Match) -> str:
    g = m.groups()
    if key == "dated":
        return f"{g[1]} {int(g[0])}, {g[2]}"
    if key == "term":
        return f"{g[1]} {g[2]}"
    if key == "royalty":
        return g[1]
    if key == "reservation":
        return f"{g[2]} of the oil, gas and other minerals"
    if key == "refers_to":
        if g[0]:
            return f"Vol {g[0]} Pg {g[1]}"
        if g[2]:
            return f"Inst. {g[2]}"
        return f"Vol {g[3]} Pg {g[4]}"
    if key == "unit":
        return f"{g[0].title()}, {g[1]} acres"
    if key == "unit_tract":
        desc = re.sub(r"\s+", " ", g[0])[:90]
        return f"{g[2]} acres — {desc}"
    if key == "width":
        return f"{g[1]} ft {g[2].strip()}"
    return re.sub(r"\s+", " ", g[0]).strip(" ,.")


def read(inst: dict, pages: list[str]) -> dict:
    """OCR the pages and pull the terms; cached per instrument and reader version."""
    os.makedirs(READS, exist_ok=True)
    cache = os.path.join(READS, f"{inst.get('source')}-{inst['id']}-{READ_VERSION}.json")
    if os.path.exists(cache) and all(os.path.getmtime(cache) >= os.path.getmtime(p) for p in pages):
        with open(cache) as fh:
            return json.load(fh)
    pw = [ocr(p) for p in pages]
    text, owner = _text_index(pw)
    flat = re.sub(r"[ \t]+", " ", text)
    k = inst.get("class") or kind_of(inst.get("type"))[0]
    fields, hl = [], [[] for _ in pages]
    seen_refs = []
    for key in WANT.get(k, WANT["other"]) + (["refers_to"] if "refers_to" not in WANT.get(k, []) else []):
        rx = re.compile(P[key], re.S | (re.I if key not in ("grantor", "grantee", "decedent", "devisee", "unit") else 0))
        ms = list(rx.finditer(text)) if key == "refers_to" else [m for m in [rx.search(text)] if m]
        for m in ms:
            idx = {owner[i] for i in range(m.start(), m.end()) if i < len(owner) and owner[i] is not None}
            words = [pw[pi][wi] for pi, wi in sorted(idx)]
            conf = round(sum(w["conf"] for w in words) / len(words), 1) if words else None
            v = _value(key, m)
            if key == "refers_to":
                if v in seen_refs or v in (ref_of(inst), f"Inst. {inst.get('inst')}"):
                    continue
                seen_refs.append(v)
            fields.append({"key": key, "label": LABEL[key], "value": v, "confidence": conf,
                           "low": conf is not None and conf < LOW_CONF, "kind": HL[key]})
            for pi, wi in sorted(idx):
                w = pw[pi][wi]
                hl[pi].append({"x": w["x"], "y": w["y"], "w": w["w"], "h": w["h"], "kind": HL[key], "key": key})
    # handwriting and anything else read poorly: words outside the typed body, or under the bar, grouped by line
    looks = []
    for pi, words in enumerate(pw):
        lines: dict = {}
        for w in words:
            lines.setdefault((w["block"], w["par"], w["line"]), []).append(w)
        groups = []
        for ws in lines.values():                     # a line can run across a gap into a different hand: split it there
            ws = sorted(ws, key=lambda w: w["x"])
            cur = [ws[0]]
            for w in ws[1:]:
                if w["x"] - (cur[-1]["x"] + cur[-1]["w"]) > 150:
                    groups.append(cur); cur = [w]
                else:
                    cur.append(w)
            groups.append(cur)
        for ws in groups:
            c = sum(w["conf"] for w in ws) / len(ws)
            if (c < 85 or min(w["conf"] for w in ws) < 60) and len("".join(w["t"] for w in ws)) >= 6:
                x0 = min(w["x"] for w in ws); y0 = min(w["y"] for w in ws)
                x1 = max(w["x"] + w["w"] for w in ws); y1 = max(w["y"] + w["h"] for w in ws)
                hand = max(w["h"] for w in ws) > 1.6 * sorted(x["h"] for x in words)[len(words) // 2]
                looks.append({"page": pi + 1, "what": "handwriting — a note in the margin, read with low confidence" if hand else "a line read with low confidence",
                              "text": " ".join(w["t"] for w in ws), "confidence": round(c), "box": [x0, y0, x1 - x0, y1 - y0]})
                hl[pi].append({"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "kind": "look", "key": "look"})
    unread = [(pi + 1, ws.why) for pi, ws in enumerate(pw) if isinstance(ws, Unread)]
    looks += [{"page": n, "what": why, "text": "", "confidence": None} for n, why in unread]
    allw = [w for ws in pw for w in ws]
    q = round(sum(w["conf"] for w in allw) / len(allw), 1) if allw else None
    out = {"id": inst["id"], "pages": len(pages), "words": len(allw), "quality": q, "fields": fields, "needs_look": looks,
           "highlights": hl, "text": flat.replace("\f", "").strip(), "engine": "tesseract " + _tess_version(), "version": READ_VERSION,
           "read_at": time.strftime("%Y-%m-%d %H:%M"),
           "disclaimer": "Read by software, not a person. Values carry the OCR confidence of the words they came from. Not legal advice and not a title opinion."}
    if unread:                                             # such a page is tried again on the next look
        return {**out, "unread": unread[0][1]}
    with open(cache, "w") as fh:
        json.dump(out, fh)
    return out


_TV = []


def _tess_version() -> str:
    if not _TV:
        try:
            _TV.append(subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.split("\n")[0].split()[-1])
        except Exception:                                               # noqa: BLE001
            _TV.append("")
    return _TV[0]


VOL_DIR = os.path.join(ROOT, "cad_local", "raw")                     # <county>/volumes/<BOOK>/<vol>.pdf, as lgs_drive.py fetches them
PAGE_DIR = os.path.join(ROOT, "cad_local", "pages")                   # rendered pages, <county>/<BOOK>/<vol>/<page>.png


def volume_path(county: str, book: str, vol: str) -> str | None:
    p = os.path.join(VOL_DIR, county.lower(), "volumes", (book or "OPR").upper(), f"{str(vol).lstrip('0') or vol}.pdf")
    return p if os.path.exists(p) else None


def volume_offset(county: str, book: str, vol: str) -> int:
    """PDF page index of book page 1, minus one: 0 when the scan starts at page 1, else the
    value calibrated into cad_local/raw/<county>/volumes/offsets.json ({"OPR/60": 2})."""
    p = os.path.join(VOL_DIR, county.lower(), "volumes", "offsets.json")
    if not os.path.exists(p):
        return 0
    try:
        return int(json.load(open(p)).get(f"{(book or 'OPR').upper()}/{str(vol).lstrip('0')}", 0))
    except (ValueError, OSError):
        return 0


def render_volume_pages(county: str, book: str, vol: str, page: int, n: int) -> list[str]:
    """Book pages page..page+n-1 of a held volume as PNG files (150 dpi), rendered once."""
    src = volume_path(county, book, vol)
    if not src:
        return []
    import fitz                                                       # PyMuPDF
    out = []; off = volume_offset(county, book, vol)
    d = os.path.join(PAGE_DIR, county.lower(), (book or "OPR").upper(), str(vol).lstrip("0")); os.makedirs(d, exist_ok=True)
    doc = None
    for k in range(max(1, n)):
        fn = os.path.join(d, f"{page + k}.png")
        if not os.path.exists(fn):
            doc = doc or fitz.open(src)
            idx = page + k - 1 + off
            if idx < 0 or idx >= len(doc):
                break
            doc[idx].get_pixmap(dpi=150).save(fn)
        out.append(fn)
    if doc: doc.close()
    return out


def pages_of(inst: dict) -> list[str]:
    if inst.get("source") == "sample":
        return render_sample(inst["id"])
    if inst.get("source") == "clerk" and inst.get("volume") and inst.get("page") and inst.get("county"):
        try:
            return render_volume_pages(inst["county"], inst.get("book") or "OPR", inst["volume"], int(inst["page"]), int(inst.get("pages") or 1))
        except (ValueError, TypeError):
            return []
    return []


def read_all(county: str, apn: str, use_sample: bool) -> dict:
    t = for_tract(county, apn, use_sample)
    reads = {}
    for r in t["instruments"]:
        pg = pages_of(r)
        if pg:
            reads[r["id"]] = read(r, pg)
    return {**t, "reads": reads}


# --------------------------------------------------------------- analysis --
def _f(rd: dict | None, key: str) -> str | None:
    for f in (rd or {}).get("fields") or []:
        if f["key"] == key:
            return f["value"]
    return None


def _refs(rd: dict | None) -> list[str]:
    return [f["value"] for f in (rd or {}).get("fields") or [] if f["key"] == "refers_to"]


_KEEP_UP = {"LLC", "LP", "LTD", "LTD.", "CO.", "CO", "CORP.", "CORP", "INC", "INC.", "II", "III", "RR", "T&P", "USA"}


def name_case(s: str | None) -> str:
    """EXAMPLE FAMILY PARTNERS, LTD. -> Example Family Partners, Ltd.; keeps LLC, LP and the like as written."""
    out = []
    for w in (s or "").split(" "):
        bare = w.strip(",.")
        out.append(w if bare.upper() in {k.strip(".") for k in _KEEP_UP} and bare.upper() not in ("LTD", "CO", "CORP", "INC") else w.capitalize() if w.isupper() else w)
    return " ".join(out)


def _part(land: str) -> str:
    m = re.search(r"\(([NSEW]{1,2}/\d)\)", land or "")
    return f"the {m.group(1)} of the section" if m else (land or "").split(" of Section")[0]


def effect(r: dict, rd: dict | None) -> str:
    k = r.get("class")
    gtor = ", ".join(name_case(x) for x in r.get("grantors") or []) or "—"
    gtee = ", ".join(name_case(x) for x in r.get("grantees") or []) or "—"
    if r.get("index_only") or not rd:
        base = {"easement": f"Easement to {gtee} — copy not in hand; width and route unread", "plat": "Plat of record — copy not in hand",
                "conveyance": f"Conveyance to {gtee} — copy not in hand", "lease": f"Lease to {gtee} — copy not in hand"}.get(k or "")
        return base or f"{r.get('type')} — index row only; copy not in hand"
    if k == "conveyance":
        if "probate" in (r.get("type") or "").lower():
            return f"Passes the estate of {name_case(_f(rd, 'decedent') or gtor)} to {name_case(_f(rd, 'devisee') or gtee)} (will as muniment of title)"
        res = _f(rd, "reservation")
        return f"Conveys the tract to {gtee}" + (f"; reserves {res} to the grantor" if res else "")
    if k == "lease":
        bits = [x for x in (_f(rd, "term") and f"{_f(rd, 'term')} primary term", _f(rd, "royalty") and f"{_f(rd, 'royalty')} royalty") if x]
        land = _f(rd, "land") or ""
        part = f" — {_part(land)} only" if land and not land.lower().startswith("all of") else ""
        return f"Leases the minerals to {gtee}" + (": " + ", ".join(bits) if bits else "") + part
    if k == "release":
        refs = _refs(rd)
        land = _f(rd, "land") or ""
        part = f" as to {_part(land)}" if land and not land.lower().startswith("all of") else ""
        what = "the lien at" if "lien" in (r.get("type") or "").lower() else "the lease at"
        return f"Releases {what} {refs[0] if refs else 'an earlier instrument'}{part}"
    if k == "assignment":
        refs = _refs(rd)
        return f"Assigns the lease at {refs[0] if refs else '—'} to {gtee}"
    if k == "pooling":
        return f"Pools part of the tract into the {_f(rd, 'unit') or 'unit'}" + (f"; this tract contributes {(_f(rd, 'unit_tract') or '').split(' — ')[0]}" if _f(rd, "unit_tract") else "")
    if k == "easement":
        w = _f(rd, "width")
        return f"Grants {gtee} an easement" + (f": {w}" if w else "")
    if k == "lien":
        return f"Liens the grantor's land for a loan from {gtee}" + (" — blanket description, names no tract" if r.get("match") == "NAME ONLY" else "")
    return r.get("type") or "—"


def analysis(county: str, apn: str, use_sample: bool, wells: dict | None = None) -> dict:
    a = read_all(county, apn, use_sample)
    rows, reads = a["instruments"], a["reads"]
    for r in rows:
        r["effect"] = effect(r, reads.get(r["id"]))
    # chain of title: the conveyances in order, each grantor checked against the last grantee
    chain, last = [], None
    for r in rows:
        if r["class"] != "conveyance":
            continue
        g = {_party(x) for x in r.get("grantors") or []}
        link = None if last is None else bool(g & last)
        chain.append({"no": r["no"], "id": r["id"], "date": r.get("filed") or r.get("dated"), "from": r.get("grantors"), "to": r.get("grantees"),
                      "type": r["type"], "connects": link, "match": r["match"]})
        last = {_party(x) for x in r.get("grantees") or []}
    # leases and what became of each
    leases = []
    for r in rows:
        if r["class"] != "lease":
            continue
        rd = reads.get(r["id"])
        me = {ref_of(r), r.get("inst") and f"Inst. {r['inst']}"}
        rel = [x for x in rows if x["class"] == "release" and set(_refs(reads.get(x["id"]))) & me]
        asg = [x for x in rows if x["class"] == "assignment" and set(_refs(reads.get(x["id"]))) & me]
        pol = [x for x in rows if x["class"] == "pooling" and set(_refs(reads.get(x["id"]))) & me]
        term = _f(rd, "term")
        tm = re.match(r"\d+", term or "")
        yrs = int(tm.group(0)) if tm else None
        dated = r.get("dated") or r.get("filed")
        ends = f"{int(dated[:4]) + yrs}{dated[4:]}" if dated and yrs else None
        partial = [x for x in rel if "partial" in (x.get("type") or "").lower()]
        full = [x for x in rel if x not in partial]
        status = ("released" if full else "partly released" if partial else "no release found")
        leases.append({"no": r["no"], "id": r["id"], "lessor": r.get("grantors"), "lessee": r.get("grantees"), "dated": dated,
                       "term": term, "royalty": _f(rd, "royalty"), "land": _f(rd, "land"), "primary_term_ends": ends,
                       "status": status, "released_by": [x["no"] for x in rel], "assigned_by": [x["no"] for x in asg],
                       "pooled_by": [x["no"] for x in pol]})
    flags = []
    on = (wells or {}).get("counts") or {}
    today = texasday.day()
    for L in leases:
        if L["status"] == "no release found" and L["primary_term_ends"] and L["primary_term_ends"] < today:
            flags.append({"severity": "material", "title": f"Possible unreleased {L['dated'][:4]} lease (#{L['no']})",
                          "detail": (f"Its primary term ended {L['primary_term_ends']}; no release was found among the instruments read. "
                                     + (f"The RRC shows {on.get('on_tract_active')} active wells on the tract, so a lease past its term may be held by production — "
                                        if on.get("on_tract_active") else "")
                                     + "confirm with the lessee and a title examiner before relying on the minerals being open."), "rows": [L["no"]]})
    for r in rows:
        if r["class"] == "pooling":
            ut = _f(reads.get(r["id"]), "unit_tract")
            if ut:
                ac = float(re.sub(r"[^0-9.]", "", ut.split(" acres")[0]) or 0)
                tr = landrecords.tract(county, apn) or {}
                if tr.get("acres") and ac and ac < 0.95 * float(tr["acres"]):
                    flags.append({"severity": "material", "title": f"Pooling covers part of the tract (#{r['no']})",
                                  "detail": f"{_f(reads.get(r['id']), 'unit')}: {ac:,.0f} of the tract's {float(tr['acres']):,.0f} acres are in the unit. "
                                            "Production on the unit holds the lease only as to the pooled part unless the lease says otherwise.", "rows": [r["no"]]})
        if r["class"] == "conveyance":
            res = _f(reads.get(r["id"]), "reservation")
            if res:
                flags.append({"severity": "material", "title": f"Minerals reserved in the {(r.get('dated') or '')[:4]} deed (#{r['no']})",
                              "detail": f"The deed reserves {res}. The surface and the minerals may be held by different people; a lease from the surface owner alone may cover only part.",
                              "rows": [r["no"]]})
        if r["class"] == "lien" and r["match"] == "NAME ONLY":
            rel = [x for x in rows if x["class"] == "release" and ref_of(r) in _refs(reads.get(x["id"]))]
            flags.append({"severity": "minor" if rel else "material",
                          "title": f"Blanket lien on all of the grantor's land (#{r['no']})" + (" — released" if rel else ""),
                          "detail": "Its description names no tract, so it was matched by name only." + (f" Released by #{rel[0]['no']}." if rel else " No release found."), "rows": [r["no"]] + [x["no"] for x in rel]})
    for c in chain:
        if c["connects"] is False:
            flags.append({"severity": "material", "title": f"Gap in the chain at #{c['no']}", "detail": "The grantor is not the grantee of the conveyance before it.", "rows": [c["no"]]})
    for r in rows:
        rd = reads.get(r["id"])
        for ref in _refs(rd):
            if not any(ref in (ref_of(x), f"Inst. {x.get('inst')}") for x in rows):
                flags.append({"severity": "minor", "title": f"#{r['no']} refers to an instrument not in this set",
                              "detail": f"{ref} — pull it before relying on #{r['no']}.", "rows": [r["no"]]})
    flags.sort(key=lambda f: {"blocking": 0, "material": 1, "minor": 2}.get(f["severity"], 3))   # what matters first; a stable sort keeps their order
    unread = [r["no"] for r in rows if r["id"] not in reads]
    quality = [reads[k]["quality"] for k in reads if reads[k].get("quality") is not None]
    looks = sum(len(reads[k]["needs_look"]) for k in reads)
    return {"instruments": rows, "reads": {k: {kk: v for kk, v in rd.items() if kk not in ("text", "highlights", "read_at")} for k, rd in reads.items()},
            "chain": chain, "leases": leases, "flags": flags, "source": a["source"], "surveys": a["surveys"],
            "surveys_silent": a.get("surveys_silent"),
            "sample_available": a["sample_available"], "clerk_loaded": a["clerk_loaded"],
            "counts": {"documents": len(rows), "read": len(reads), "unread": unread, "leases": len(leases),
                       "wells_on_tract": on.get("on_tract"), "wells_on_tract_active": on.get("on_tract_active"),
                       "quality": round(sum(quality) / len(quality), 1) if quality else None, "needs_look": looks,
                       "first_year": min((r.get("filed") or "9999")[:4] for r in rows) if rows else None,
                       "last_year": max((r.get("filed") or "0000")[:4] for r in rows) if rows else None},
            "note": "A working analysis of the instruments read, for a landman or an attorney. Not a title opinion."}


# --------------------------------------------------------------- runsheet --
COLUMNS = ["No.", "Instrument", "Dated", "Filed", "Vol/Pg or Inst.", "Grantor", "Grantee", "Effect on title", "Match", "Your notes"]


_NOT_IN_A_CELL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")     # (Word pastes a line break as \x0b)


def _cell(v):
    """What every table that leaves the portal holds in a cell (memo.py's exports take it from here). It never starts
    a formula: = + - @ and the tab and return variants are quoted, so that a county's name or a note cannot execute in
    Excel. Nor does it hold a control character, which no Excel file can: one pasted into a note stopped the whole
    export."""
    if not isinstance(v, str):
        return v
    v = _NOT_IN_A_CELL.sub(" ", v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def runsheet_rows(an: dict, notes: dict) -> list[list]:
    out = []
    for r in an["instruments"]:
        out.append([r["no"], r["type"], r.get("dated") or "", r.get("filed") or "", ref_of(r), "; ".join(r.get("grantors") or []),
                    "; ".join(r.get("grantees") or []), r.get("effect") or "", r["match"], notes.get(r["id"], "")])
    return [[_cell(v) for v in row] for row in out]


def runsheet_head(county: str, apn: str, an: dict) -> list[str]:
    s = (an.get("surveys") or [{}])[0]
    years = ", {first_year}–{last_year}".format(**an["counts"]) if an["counts"]["first_year"] else ""
    unread = "The map of the original surveys did not answer, so none is named here" if an.get("surveys_silent") else ""
    head = [f"Runsheet — {county} County, account {apn}", landrecords.survey_label(s) if s else unread,
            f"{an['counts']['documents']} instruments{years}; prepared {texasday.day()} by Acre AI",
            "A working list for a landman or attorney, not a title opinion."]
    if an.get("source") == "sample":
        head.insert(1, "SAMPLE INSTRUMENTS — fictitious parties, shown to demonstrate the desk; not this tract's record")
    if an.get("not_whole"):                  # a presentation that leaves instruments out (present.runsheet)
        head.append(an["not_whole"])
    return head


def runsheet_csv(county: str, apn: str, an: dict, notes: dict) -> str:
    b = io.StringIO()
    w = csv.writer(b)
    for h in runsheet_head(county, apn, an):
        w.writerow([h])
    w.writerow([])
    w.writerow(COLUMNS)
    w.writerows(runsheet_rows(an, notes))
    return b.getvalue()


def runsheet_xlsx(county: str, apn: str, an: dict, notes: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook(); ws = wb.create_sheet("Runsheet", 0)
    for extra in [w for w in wb.worksheets if w is not ws]:
        wb.remove(extra)
    head = runsheet_head(county, apn, an)
    for i, h in enumerate(head, 1):
        ws.cell(row=i, column=1, value=h).font = Font(bold=(i == 1), color="B3261E" if h.startswith("SAMPLE") else "16232E", size=13 if i == 1 else 10)
    r0 = len(head) + 2
    for j, c in enumerate(COLUMNS, 1):
        cell = ws.cell(row=r0, column=j, value=c)
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor="16232E")
    for i, row in enumerate(runsheet_rows(an, notes), r0 + 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(row=i, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for j, wdt in enumerate([5, 26, 11, 11, 18, 26, 26, 52, 11, 30], 1):
        ws.column_dimensions[chr(64 + j)].width = wdt
    ws.freeze_panes = f"A{r0 + 1}"
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


def runsheet_pdf(county: str, apn: str, an: dict, notes: dict) -> bytes:
    import pymupdf as fitz
    doc = fitz.open()
    W, H = 792, 612                                       # letter, landscape
    widths = [24, 80, 52, 52, 66, 76, 76, 170, 46, 0]
    widths[-1] = W - 60 - sum(widths[:-1])
    # the base-14 Helvetica carries Latin-1 only: a dash or an arrow it lacks prints as "?"
    plain = lambda v: str(v).replace("\u2014", "-").replace("\u2013", "-").replace("\u2192", "->").replace("\u00a7", "Sec. ")
    rows = [[plain(v) for v in r] for r in runsheet_rows(an, notes)]
    head = [plain(h) for h in runsheet_head(county, apn, an)]

    def new_page():
        pg = doc.new_page(width=W, height=H)
        y = 32
        for i, h in enumerate(head):
            pg.insert_text((30, y), h, fontsize=12 if i == 0 else 8, fontname="helv", color=(0.7, 0.15, 0.12) if h.startswith("SAMPLE") else (0.09, 0.14, 0.18))
            y += 15 if i == 0 else 11
        y += 6
        x = 30
        pg.draw_rect(fitz.Rect(30, y, W - 30, y + 14), color=None, fill=(0.09, 0.14, 0.18))
        for c, wdt in zip(COLUMNS, widths):
            pg.insert_text((x + 2, y + 10), c, fontsize=7, fontname="hebo", color=(1, 1, 1))
            x += wdt
        return pg, y + 16
    pg, y = new_page()
    for row in rows:
        cells = [str(v) for v in row]
        hts = []
        for v, wdt in zip(cells, widths):
            # word wrap loses part of every line to the word that would not fit: a quarter is ample
            n = max(1, math.ceil(1.25 * fitz.get_text_length(v, fontname="helv", fontsize=6.5) / max(wdt - 4, 10)))
            hts.append(n * 9 + 5)
        h = max(hts)
        if y + h > H - 30:
            pg, y = new_page()
        x = 30
        for v, wdt in zip(cells, widths):
            pg.insert_textbox(fitz.Rect(x + 2, y, x + wdt - 2, y + h), v, fontsize=6.5, fontname="helv", color=(0.09, 0.14, 0.18))
            x += wdt
        pg.draw_line((30, y + h), (W - 30, y + h), color=(0.85, 0.87, 0.89), width=0.5)
        y += h + 2
    return doc.tobytes()


def copy_request(rows: list[dict], ids: list[str]) -> dict:
    pick = [r for r in rows if r["id"] in ids]
    pages = sum(int(r.get("pages") or 1) for r in pick)
    return {"instruments": [{"no": r["no"], "id": r["id"], "type": r["type"], "ref": ref_of(r), "pages": r.get("pages") or 1} for r in pick],
            "pages": pages, "fee_estimate": round(pages * COPY_FEE_PER_PAGE, 2),
            "fee_basis": "Texas county clerks charge up to $1.00 a page for a non-certified copy (Local Government Code §§118.011, 118.0145); a certified copy adds the clerk's certificate. Online vendors set their own prices.",
            "status": "draft — nothing is ordered, paid or sent from here; the list is for you to review"}
