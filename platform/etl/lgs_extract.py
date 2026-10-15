#!/usr/bin/env python3
"""
lgs_extract — the instruments in a scanned volume, assembled from its page readings (lgs_ocr.py), with
the facts each one states pulled out by rule and every value tied to the page lines it came from.
    python3 platform/etl/lgs_extract.py --county Martin                  # every volume read so far, not yet extracted
    python3 platform/etl/lgs_extract.py --county Martin --source S206b2ce8a987
Writes data/records/<county>/docs/<series>/<source_id>.jsonl.gz: one line per instrument (or per run of
pages that could not be divided), with its pages, its boundary evidence, its text, its fields and its
clauses.

Boundaries: an instrument starts at a title line (WARRANTY DEED, OIL, GAS AND MINERAL LEASE, RELEASE ...)
or at "KNOW ALL MEN BY THESE PRESENTS" once the one before has reached its filing or recording stamp;
the stamp ("FILED FOR RECORD", "RECORDED", "Filed ... County Clerk") ends it. A start without a stamp
before it, or a stamp with no start after, makes the boundary uncertain: it is kept and marked for
review, never guessed. Pages the reader could not read (cursive, drawings, failures) are not divided:
they are kept as a run with their status, so nothing drops out.

Fields: dates kept apart by kind (executed, acknowledged, filed, recorded, effective), consideration as
written (never a sale price), money amounts with what they are said to be, stated acreage, the land
(section, block, survey, abstract, labor, league, lot) through the same parser the index uses, volume
and page references to other records, instrument numbers. Clauses: the sentences that reserve, except,
grant a royalty, set a term, pool, limit depth, govern the surface or water, release, assign or secure,
each with its exact text. Every field and clause carries the page and lines it came from, the OCR
confidence of those lines, the rule that found it and review status "machine, not reviewed": what a
document states, not what is so today.
"""
from __future__ import annotations
import argparse, gzip, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lgs_returnlog import parse_legal  # noqa: E402

EXTRACT = "extract-1"
READABLE = {"transcribed", "partial"}

TITLE_WORDS = (r"DEED|LEASE|ASSIGNMENT|RELEASE|AFFIDAVIT|TRUST|LIEN|AGREEMENT|RATIFICATION|EASEMENT|RIGHT[- ]OF[- ]WAY|POWER OF ATTORNEY|"
               r"JUDG(?:E)?MENT|ORDER|NOTICE|DESIGNATION|MEMORANDUM|CERTIFICATE|PATENT|WILL|PARTITION|CORRECTION|AMENDMENT|EXTENSION|"
               r"SUBORDINATION|TRANSFER|BILL OF SALE|QUIT ?CLAIM|ROYALTY|MINERAL|CONVEYANCE|CONTRACT|DECREE|PETITION|PLAT|MORTGAGE|"
               r"DECLARATION|RESTRICTIONS|DIVISION|STIPULATION|SURVEY|FIELD NOTES|DESIGNATION OF HOMESTEAD|ABSTRACT OF")
TITLE = re.compile(rf"^[^a-z]{{0,6}}(?:[A-Z][A-Z,.&'/-]*\s+){{0,7}}(?:{TITLE_WORDS})\b[^a-z]{{0,40}}$")
KNOW_ALL = re.compile(r"KNOW\s+ALL\s+(?:MEN|PERSONS)\s+BY\s+THESE\s+PRESENTS", re.I)
END = re.compile(r"FILED\s+FOR\s+RECORD|^\s*FILED\s*[:;]|^\s*RECORDED\s*[:;]|DULY\s+RECORDED|Filed\s+for\s+record|"
                 r"County\s+Clerk,?\s+Martin\s+County|OFFICIAL\s+PUBLIC\s+RECORDS?\s+OF|Recorded\s+(?:on|in)\s+(?:Volume|the)", re.I)

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec"
DATE = re.compile(rf"(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+day\s+of\s+({MONTHS})\.?,?\s*(?:A\.?\s*D\.?,?\s*)?(\d{{4}})|({MONTHS})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})|\b(\d{{1,2}})/(\d{{1,2}})/(\d{{2,4}})\b)", re.I)
DATE_KIND = [("acknowledged", re.compile(r"acknowledg|before\s+me|notary|personally\s+appeared", re.I)),
             ("filed", re.compile(r"\bfiled\b", re.I)), ("recorded", re.compile(r"\brecorded\b", re.I)),
             ("effective", re.compile(r"effective", re.I)),
             ("executed", re.compile(r"executed|witness\s+(?:my|our)\s+hand|dated|signed|this\s+instrument|made\s+(?:and\s+entered\s+)?(?:into\s+)?(?:on|this)", re.I))]
MONEY = re.compile(r"\$\s?([\d,]+(?:\.\d{2})?)")
CONSIDERATION = re.compile(r"(?:consideration\s+of|sum\s+of|for\s+and\s+in\s+consideration\s+of)\s+(.{0,90}?\$\s?[\d,]+(?:\.\d{2})?[^,.;]{0,40})", re.I | re.S)
ACRES = re.compile(r"([\d,]+(?:\.\d+)?)\s*(?:acres?|ac\.?)\b(?:\s+of\s+land)?(?:,?\s+more\s+or\s+less)?", re.I)
REF = re.compile(r"(?:Volume|Vol\.?|Book|Bk\.?)\s*(\d{1,4})\s*,?\s*(?:at\s+)?(?:Page|Pg\.?|P\.)\s*(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?(?:[^.;]{0,60}?((?:Official\s+Public|Deed(?:\s+of\s+Trust)?|Oil\s+and\s+Gas(?:\s+Lease)?|Mechanic'?s?\s+Lien|Probate|Plat|Minutes?)\s+Records?))?", re.I)
INSTNO = re.compile(r"(?:Instrument|Inst\.?|Document|Doc\.?|File)\s*(?:No\.?|Number|#)\s*:?\s*([0-9][0-9-]{2,12})", re.I)
CASENO = re.compile(r"(?:Cause|Case|Probate|Docket)\s*(?:No\.?|Number|#)\s*:?\s*([0-9A-Z][0-9A-Z-]{1,12})", re.I)
FRACTION = re.compile(r"\b(?:\d+/\d+|one[- ](?:half|third|fourth|eighth|sixteenth)|(?:two|three|five|seven)[- ](?:eighths|sixteenths|fourths|thirds)|one[- ]sixth|one[- ]fifth)\b", re.I)
CLAUSES = [
    ("royalty", re.compile(r"royalt", re.I)),
    ("reservation", re.compile(r"\breserv(?:e|es|ed|ing|ation)\b", re.I)),
    ("exception", re.compile(r"save\s+and\s+except|excepting|less\s+and\s+except|SAVE\s*&\s*EXCEPT", re.I)),
    ("term", re.compile(r"primary\s+term|term\s+of\s+[a-z\-]+\s*\(?\d*\)?\s*(?:years?|months?)|as\s+long\s+thereafter", re.I)),
    ("pooling", re.compile(r"\bpool(?:ed|ing|s)?\b|\bunit(?:ize|ization)?\b", re.I)),
    ("depth", re.compile(r"\bdepth|feet\s+below|formation|stratigraphic", re.I)),
    ("surface_use", re.compile(r"surface\s+(?:use|damage|owner)|ingress\s+and\s+egress|use\s+of\s+the\s+surface", re.I)),
    ("water", re.compile(r"\bwater\b", re.I)),
    ("access", re.compile(r"\baccess\b|\broad(?:way)?s?\b|right[- ]of[- ]way", re.I)),
    ("restriction", re.compile(r"restrict(?:ion|ed|ive)|covenant", re.I)),
    ("warranty", re.compile(r"warrant\s+and\s+forever\s+defend|special(?:ly)?\s+warrant|without\s+warranty", re.I)),
    ("security", re.compile(r"\bpromissory\s+note|\bsecure[sd]?\b|vendor'?s\s+lien|deed\s+of\s+trust|\btrustee\b", re.I)),
    ("maturity", re.compile(r"due\s+and\s+payable|maturity|matures?|on\s+or\s+before", re.I)),
    ("release", re.compile(r"\brelease[sd]?\b|\bdischarge", re.I)),
    ("assignment", re.compile(r"\bassign(?:s|ed|ment)?\b", re.I)),
    ("pipeline", re.compile(r"pipe\s*line|pipeline", re.I)),
    ("dedication", re.compile(r"\bdedicat", re.I)),
    ("judgment", re.compile(r"\bjudg(?:e)?ment\b|\bdecree\b|ordered,\s+adjudged", re.I)),
]


_MON = {m[:3].lower(): i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}


def _iso(m: re.Match) -> str | None:
    """The date as YYYY-MM-DD where the text gives all three parts; the raw text stays the value."""
    try:
        if m.group(1):
            d, mo, y = int(m.group(1)), _MON[m.group(2)[:3].lower()], int(m.group(3))
        elif m.group(4):
            mo, d, y = _MON[m.group(4)[:3].lower()], int(m.group(5)), int(m.group(6))
        else:
            mo, d, y = int(m.group(7)), int(m.group(8)), int(m.group(9))
            if y < 100: return None                                  # a two-digit year: the century is not stated
        return f"{y:04d}-{mo:02d}-{d:02d}" if 1 <= mo <= 12 and 1 <= d <= 31 and 1800 <= y <= 2100 else None
    except (KeyError, ValueError, TypeError):
        return None


_ROLE_WORDS = re.compile(r"\b(?:Grantors?|Grantees?|Lessors?|Lessees?|Assignors?|Assignees?|Mortgagors?|Mortgagees?|Trustees?|hereinafter|said|the\s+same)\b", re.I)


def _looks_like_name(s: str) -> bool:
    """A party name as written, not the clause around it: two or more capitalised words, no role words."""
    words = re.findall(r"[A-Z][A-Za-z.'&-]+", s)
    return 3 <= len(s) <= 90 and len(words) >= 2 and not _ROLE_WORDS.search(s)


def title_of(line: str) -> bool:
    t = line.strip()
    if len(t) < 4 or len(t) > 90:
        return False
    letters = [c for c in t if c.isalpha()]
    return len(letters) >= 4 and sum(c.isupper() for c in letters) / len(letters) >= 0.85 and bool(TITLE.match(t))


def load_pages(path: str) -> list[dict]:
    with gzip.open(path, "rt") as fh:
        return [json.loads(l) for l in fh]


def segment(pages: list[dict]) -> list[dict]:
    """Instruments and unreadable runs, in page order, each with the lines it spans."""
    segs: list[dict] = []
    cur = None
    def close():
        nonlocal cur
        if cur:
            segs.append(cur); cur = None
    for pg in pages:
        st = pg.get("status")
        if st not in READABLE:
            if st == "duplicate":
                continue                                                   # the reading lives with the page it repeats
            if cur and cur.get("kind") == "instrument" and not cur.get("ended"):
                # a page the reader could not read inside an instrument not yet closed by its stamp (a signature page,
                # a drawn exhibit) stays with it, marked unread, rather than cutting it in two
                cur["pages"].append(pg["page_id"]); cur.setdefault("unread_pages", []).append({"page_id": pg["page_id"], "status": st})
                continue
            if cur and cur.get("kind") == "unread" and cur["status"] == st:
                cur["pages"].append(pg["page_id"]); continue
            close()
            cur = {"kind": "unread", "status": st, "pages": [pg["page_id"]], "start": [pg["page_id"], 0]}
            continue
        if cur and cur.get("kind") == "unread":
            close()
        for i, ln in enumerate(pg.get("lines") or []):
            text = ln[5]
            starts = title_of(text) or bool(KNOW_ALL.search(text))
            if starts and (cur is None or cur.get("ended") or cur.get("n_lines", 0) < 3):
                if cur and not cur.get("ended") and cur.get("n_lines", 0) >= 3:
                    cur["boundary_end"] = "no filing stamp before the next title"
                if cur and cur.get("n_lines", 0) >= 3:
                    close()
                if cur is None:
                    cur = {"kind": "instrument", "pages": [], "start": [pg["page_id"], i], "lines": [], "n_lines": 0,
                           "boundary_start": "title line" if title_of(text) else "KNOW ALL MEN BY THESE PRESENTS"}
                    if title_of(text): cur["title"] = text.strip()
            if cur is None:
                cur = {"kind": "instrument", "pages": [], "start": [pg["page_id"], i], "lines": [], "n_lines": 0,
                       "boundary_start": "continues from before the first page read (or no title found)"}
            if pg["page_id"] not in cur["pages"]:
                cur["pages"].append(pg["page_id"])
            cur["lines"].append((pg["page_id"], i, ln[4], text)); cur["n_lines"] += 1
            if "title" not in cur and title_of(text) and cur["n_lines"] <= 25:
                cur["title"] = text.strip()
            if END.search(text):
                cur["ended"] = True; cur["end"] = [pg["page_id"], i]
    close()
    for s in segs:
        if s["kind"] == "instrument":
            s["boundary_confidence"] = "stamp-closed" if s.get("ended") and s["boundary_start"] in ("title line", "KNOW ALL MEN BY THESE PRESENTS") else "uncertain"
    return segs


def _span(lines: list, a: int, b: int) -> dict:
    """The page and line numbers of characters a..b of the joined text."""
    pos, out = 0, []
    for pid, i, conf, t in lines:
        e = pos + len(t) + 1
        if e > a and pos < b:
            out.append((pid, i, conf))
        pos = e
    if not out:
        return {}
    confs = [c for _, _, c in out]
    return {"page_id": out[0][0], "lines": [[pid, i] for pid, i, _ in out], "ocr_conf": round(sum(confs) / len(confs))}


def _sentences(text: str):
    for m in re.finditer(r"[^.;]{12,900}?(?:[.;]|$)", text, re.S):
        yield m.start(), m.end(), re.sub(r"\s+", " ", m.group(0)).strip()


def extract(seg: dict) -> dict:
    lines = seg["lines"]
    text = "\n".join(t for _, _, _, t in lines)
    flat = re.sub(r"\s+", " ", text)
    fields, clauses = [], []
    def add(key, raw, a, b, rule, **extra):
        f = {"key": key, "value": re.sub(r"\s+", " ", raw).strip(), **extra, **_span(lines, a, b), "rule": rule, "review": "machine, not reviewed"}
        fields.append(f)
    for m in DATE.finditer(text):
        ctx = text[max(0, m.start() - 160):m.start()]
        kind = next((k for k, rx in DATE_KIND if rx.search(ctx)), "date (kind not stated near it)")
        add("date", m.group(0), m.start(), m.end(), "date", kind=kind, value_iso=_iso(m))
    for m in CONSIDERATION.finditer(text):
        add("consideration_stated", re.sub(r"\s+", " ", m.group(1)).strip(), m.start(), m.end(), "consideration",
            note="the consideration as written; not a sale price")
    for m in MONEY.finditer(text):
        ctx = text[max(0, m.start() - 120):m.end() + 60].lower()
        what = ("note or secured amount as stated" if re.search(r"note|principal|indebted|secur|loan", ctx) else
                "consideration as stated" if "consideration" in ctx else "amount (purpose not stated near it)")
        add("money", m.group(0), m.start(), m.end(), "money", what=what)
    for m in ACRES.finditer(text):
        add("acres_stated", m.group(0).strip(), m.start(), m.end(), "acres", basis="stated in the instrument")
    for m in REF.finditer(text):
        add("reference", m.group(0).strip(), m.start(), m.end(), "volume-page reference", volume=m.group(1), page=m.group(2),
            page_to=m.group(3), record_series=(m.group(4) or "").strip() or None)
    for m in INSTNO.finditer(text):
        add("instrument_number", m.group(1), m.start(), m.end(), "instrument number")
    for m in CASENO.finditer(text):
        add("case_number", m.group(1), m.start(), m.end(), "case number")
    for a, b, s in _sentences(text):
        if re.search(r"\b(?:Section|Sec\.|Survey|Block|Blk|Abstract|Abst|Labor|League|Lot)\b", s, re.I):
            lg = parse_legal(s)
            if any(k in lg for k in ("Sec", "Survey", "Abst", "Labor", "League", "Lot")):
                add("land", s[:400], a, b, "land description", parsed=lg)
        for kind, rx in CLAUSES:
            km = rx.search(s)
            if km:
                c = {"type": kind, "text": s[:900], **_span(lines, a, b), "rule": kind, "review": "machine, not reviewed"}
                raw_at = text.find(km.group(0), a)                       # the page the clause's own words are on: that is what a citation opens
                if raw_at >= 0:
                    c["page_id"] = _span(lines, raw_at, raw_at + len(km.group(0))).get("page_id", c.get("page_id"))
                if kind in ("royalty", "reservation", "exception"):
                    fr = FRACTION.findall(s)
                    if fr:
                        c["fractions_as_written"] = fr
                clauses.append(c)
    for key, rx in (("lessor", re.compile(r"between\s+(.{3,90}?),?\s+(?:a\s+[^,]{3,40},\s+)?(?:as\s+|hereinafter\s+called\s+)[\"“]?Lessor", re.I | re.S)),
                    ("lessee", re.compile(r"Lessor[\"”]?,?\s+and\s+(.{3,90}?),?\s+(?:a\s+[^,]{3,40},\s+)?(?:as\s+|hereinafter\s+called\s+)[\"“]?Lessee", re.I | re.S)),
                    ("grantor", re.compile(r"(?:THAT|That)\s+(?:I|We|WE|I,|We,)?,?\s*([A-Z][A-Za-z .,&'-]{2,90}?),?\s+(?:hereinafter\s+called\s+)?[\"“(]?(?:Grantor|Mortgagor|Assignor|Releasor)", re.S)),
                    ("grantee", re.compile(r"(?:unto|to)\s+(?:the\s+said\s+)?([A-Z][A-Za-z .,&'-]{2,90}?),?\s+(?:hereinafter\s+called\s+)?[\"“(]?(?:Grantee|Assignee|Beneficiary|Mortgagee|Releasee)", re.S)),
                    ("trustee", re.compile(r"unto\s+(?:the\s+said\s+)?([A-Z][A-Za-z .,'-]{2,60}?),?\s+Trustee", re.S))):
        m = rx.search(text)
        if m:
            name = re.sub(r"\s+", " ", m.group(1)).strip(" ,")
            if _looks_like_name(name):
                add("party_" + key, name, m.start(1), m.end(1), "party by role words", role=key)
    out = {k: v for k, v in seg.items() if k not in ("lines", "n_lines", "ended")}
    confs = [c for _, _, c, _ in lines]
    out.update({"text": text, "chars": len(text), "ocr_conf": round(sum(confs) / len(confs)) if confs else None,
                "fields": fields, "clauses": clauses, "extract": EXTRACT, "extracted": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "statement": "What the instrument's machine-read text states; not reviewed, and not a finding of present title, status or balance."})
    return out


def doc_path(county: str, pages_path: str) -> str:
    rel = os.path.relpath(pages_path, os.path.join(ROOT, "data", "records", county.lower(), "pages"))
    return os.path.join(ROOT, "data", "records", county.lower(), "docs", rel)


def run(county: str, only: str | None = None, force: bool = False) -> int:
    base = os.path.join(ROOT, "data", "records", county.lower(), "pages"); n = 0
    for root, _, files in os.walk(base):
        for f in sorted(files):
            if not f.endswith(".jsonl.gz") or (only and not f.startswith(only)):
                continue
            src = os.path.join(root, f); dest = doc_path(county, src)
            if not force and os.path.exists(dest) and os.path.getmtime(dest) >= os.path.getmtime(src):
                continue
            pages = load_pages(src); sid = f.split(".")[0]
            segs = segment(pages); out = []
            for k, s in enumerate(segs, 1):
                d = extract(s) if s["kind"] == "instrument" else {**s, "extract": EXTRACT}
                d["doc_id"] = f"{sid}:d{k:04d}"; d["source_id"] = sid
                out.append(d)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with gzip.open(dest + ".tmp", "wt") as fh:
                for d in out:
                    fh.write(json.dumps(d, separators=(",", ":")) + "\n")
            os.replace(dest + ".tmp", dest); n += 1
            print(f"{os.path.relpath(src, base)}: {sum(1 for d in out if d['kind'] == 'instrument')} instruments, "
                  f"{sum(1 for d in out if d['kind'] == 'unread')} unread runs", flush=True)
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--source"); ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    print(f"{run(a.county, a.source, a.force)} volumes extracted")


if __name__ == "__main__":
    main()
