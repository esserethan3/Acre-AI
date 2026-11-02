#!/usr/bin/env python3
"""
lgs_extract — the instruments in a scanned volume, assembled from its page readings (lgs_ocr.py), with
the facts each one states pulled out by rule and every value tied to the page lines it came from.
    python3 platform/etl/lgs_extract.py --county Martin                  # every volume read so far, not yet extracted
    python3 platform/etl/lgs_extract.py --county Martin --source S206b2ce8a987
Writes data/records/<county>/docs/<series>/<source_id>.jsonl.gz (a folder of per-page TIFFs, one volume,
is one unit: V<hash of the folder>.jsonl.gz): one line per instrument (or per run of pages that could
not be divided), with its pages, its boundary evidence, its index entries, its text, its fields and its
clauses.

Boundaries, where the county's index has been located in the volume (lgs_reconcile.py writes the
anchors): an instrument begins at the page its index entry gives and runs to the next one's; since 1993
from the top of that page, before then under the filing stamp of the one before when they share a page.
Entries listing one instrument under each of its parties are one instrument. A title after a filing
stamp inside a range is listed as a possible instrument without an index entry, for review, not split.
Where no index entry has been located (pages before the first, volumes not indexed), the text decides:
an instrument starts at a title line (WARRANTY DEED, OIL, GAS AND MINERAL LEASE, RELEASE ...)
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
import argparse, collections, gzip, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lgs_returnlog import ledger_legal  # noqa: E402  (reads prose too: "Section 21, Block 35, Township 3 North" as the index's SEC 21 BLK 35 T3N)

EXTRACT = "extract-7"
READABLE = {"transcribed", "partial"}

TITLE_WORDS = (r"DEED|LEASE|ASSIGNMENT|RELEASE|AFFIDAVIT|TRUST|LIEN|AGREEMENT|RATIFICATION|EASEMENT|RIGHT[- ]OF[- ]WAY|POWER OF ATTORNEY|"
               r"JUDG(?:E)?MENT|ORDER|NOTICE|DESIGNATION|MEMORANDUM|CERTIFICATE|PATENT|WILL|PARTITION|CORRECTION|AMENDMENT|EXTENSION|"
               r"SUBORDINATION|TRANSFER|BILL OF SALE|QUIT ?CLAIM|ROYALTY|MINERAL|CONVEYANCE|CONTRACT|DECREE|PETITION|PLAT|MORTGAGE|"
               r"DECLARATION|RESTRICTIONS|DIVISION|STIPULATION|SURVEY|FIELD NOTES|DESIGNATION OF HOMESTEAD|ABSTRACT OF")
TITLE = re.compile(rf"^[^a-z]{{0,6}}(?:[A-Z][A-Z,.&'/-]*\s+){{0,7}}(?:{TITLE_WORDS})\b[^a-z]{{0,40}}$")
KNOW_ALL = re.compile(r"KNOW\s+ALL\s+(?:MEN|PERSONS)\s+BY\s+THESE\s+PRESENTS", re.I)
# the clerk's filing or recording stamp. Not "recorded in Volume 982, Page 99" or "Official Public Records of":
# those are how one instrument cites another, and they turn up mid-text
END = re.compile(r"FILED\s+FOR\s+RECORD|^\W{0,3}[FP]ILED\s*[:;&]|^\s*RECORDED\s*[:;]|DULY\s+RECORDED|instrument\s+was\s+FILED|"
                 r"County\s+Clerk,?\s+Martin\s+County|"
                 r"INSTRUMENT\s+[NW][O0]\b.{0,60}COUNTY\s+CLERK|\bA\.?\s?D\W{0,3}\s*19\s?\d\d\W{0,4}\s*AT\b.{0,20}CL[O0]C?K\b", re.I)   # the stamp's own lines, as misread

NOTICE = re.compile(r"NOTICE\s+OF\.?\s+CONFIDENTIALITY|CONFIDENTIALITY\s+RIGHTS", re.I)
NOTICE_WORDS = re.compile(r"PUBLIC\s+RECORDS?|SOCIAL\s+SECURITY|BEFORE\s+IT\s+IS|DRIVER", re.I)


def stamp_lines(lines: list | None) -> set:
    """The lines of a page that carry a filing or recording stamp. The confidentiality notice printed at the
    head of an instrument since 1990s ("... before it is filed for record in the public records ...") says
    the same words and is not a stamp: a match in its words, within six lines after its heading, is left out."""
    out, notice_until = set(), -1
    for i, ln in enumerate(lines or []):
        t = ln[5]
        if NOTICE.search(t):
            notice_until = i + 6
        if END.search(t) and not (i <= notice_until and NOTICE_WORDS.search(t)):
            out.add(i)
    return out


MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec"
DATE = re.compile(rf"(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+day\s+of\s+({MONTHS})\.?,?\s*(?:A\.?\s*D\.?,?\s*)?(\d{{4}})|({MONTHS})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})|\b(\d{{1,2}})/(\d{{1,2}})/(\d{{2,4}})\b)", re.I)
DATE_KIND = [("acknowledged", re.compile(r"acknowledg|before\s+me|notary|personally\s+appeared|given\s+under\s+my\s+hand\s+and\s+seal", re.I)),
             ("filed", re.compile(r"\bfiled\b|\bPILED\b", re.I)), ("recorded", re.compile(r"\brecorded\b", re.I)),
             ("effective", re.compile(r"effective", re.I)),
             ("executed", re.compile(r"executed|witness\s+(?:my|our)\s+hand|dated|signed|this\s+instrument|made\s+(?:and\s+entered\s+)?(?:into\s+)?(?:on|this)", re.I))]
MONEY = re.compile(r"\$\s?([\d,]+(?:\.\d{2})?)")
CONSIDERATION = re.compile(r"(?:consideration\s+of|sum\s+of|for\s+and\s+in\s+consideration\s+of)\s+(.{0,90}?\$\s?[\d,]+(?:\.\d{2})?[^,.;]{0,40})", re.I | re.S)
ACRES = re.compile(r"([\d,]+(?:\.\d+)?)\s*(?:(?:net|gross|surface)\s+)?(?:(?:mineral|royalty)\s+)?(?:acres?|ac\.?)\b(?:\s+of\s+land)?(?:,?\s+more\s+or\s+less)?", re.I)
REF = re.compile(r"(?:Volume|Vol\.?|Book|Bk\.?)\s*(\d{1,4})\s*,?\s*(?:at\s+)?(?:Page|Pg\.?|P\.)\s*(\d{1,4})(?:\s*[-–]\s*(\d{1,4}))?(?:[^.;]{0,60}?((?:Official\s+Public|Deed(?:\s+of\s+Trust)?|Oil\s+and\s+Gas(?:\s+Lease)?|Mechanic'?s?\s+Lien|Probate|Plat|Minutes?)\s+Records?))?"
                 r"(?:[^.;]{0,40}?\bof\s+([A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+)?)\s+County)?", re.I)   # whose records: another county's, often
INSTNO = re.compile(r"(?:Instrument|Inst\.?|Document|Doc\.?|File)\s*(?:No\.?|Number|#)\s*:?\s*([0-9][0-9-]{2,12})", re.I)
CASENO = re.compile(r"(?:Cause|Case|Probate|Docket)\s*(?:No\.?|Number|#)\s*:?\s*([0-9A-Z][0-9A-Z-]{1,12})", re.I)
FRACTION = re.compile(r"\b(?:\d+/\d+|one[- ](?:half|third|fourth|eighth|sixteenth)|(?:two|three|five|seven)[- ](?:eighths|sixteenths|fourths|thirds)|one[- ]sixth|one[- ]fifth)\b", re.I)
CLAUSES = [
    ("royalty", re.compile(r"royalt", re.I)),
    ("reservation", re.compile(r"\breserv(?:e|es|ed|ing|ation)\b", re.I)),
    ("exception", re.compile(r"save\s+and\s+except|excepting|less\s+and\s+except|SAVE\s*&\s*EXCEPT", re.I)),
    ("term", re.compile(r"primary\s+term|term\s+of\s+[a-z\-]+\s*\(?\d*\)?\s*(?:years?|months?)|as\s+long\s+thereafter", re.I)),
    ("pooling", re.compile(r"\bpool(?:ed|ing|s)?\b|\bunit(?:ize|ization)?\b", re.I)),
    ("depth", re.compile(r"\bdepths?\b|feet\s+below|\bformations?\b|stratigraphic|\bbelow\s+the\s+(?:base|top)\s+of", re.I)),
    ("surface_use", re.compile(r"surface\s+(?:use|damage|owner)|ingress\s+and\s+egress|use\s+of\s+the\s+surface", re.I)),
    ("water", re.compile(r"\bwater\b", re.I)),
    ("access", re.compile(r"\baccess\b|ingress|egress|right[- ]of[- ]way|\broads?\s+(?:across|over|on|upon|within|through)\b", re.I)),
    ("restriction", re.compile(r"restrictive\s+covenant|deed\s+restriction|restrictions?\s+(?:of\s+record|applicable|on\s+the\s+use)|restricted\s+to\b|"
                                r"covenants?\s+running\s+with\s+the\s+land|shall\s+(?:not\s+)?be\s+used\s+(?:only\s+)?for", re.I)),
    ("warranty", re.compile(r"warrant\s+and\s+forever\s+defend|special(?:ly)?\s+warrant|without\s+warranty", re.I)),
    ("security", re.compile(r"\bpromissory\s+note|vendor'?s\s+lien|\bto\s+secure\b|secur(?:es|ed|ing)\s+(?:the\s+)?(?:payment|indebtedness|note)|"
                             r"superior\s+title|deed\s+of\s+trust\s+lien|in\s+trust\s+to\s+secure", re.I)),
    ("maturity", re.compile(r"due\s+and\s+payable|\bmaturity\s+date|\bmatures?\s+on|final\s+(?:installment|payment)\s+(?:is\s+)?due", re.I)),
    ("release", re.compile(r"(?:does\s+)?hereby\s+releases?|release[sd]?\s+(?:and\s+discharge|of\s+record|from\s+the\s+lien)|"
                            r"\b(?:full|partial)\s+release|release\s+of\s+(?:lien|oil|the\s+lien|deed\s+of\s+trust)|\bdischarged?\s+(?:of|from)\b", re.I)),
    # not "successors and assigns", which closes nearly every conveyance
    ("assignment", re.compile(r"(?<!and\s)(?<!or\s)\bassign(?:ed|ment|or|ee)s?\b|hereby\s+(?:sells?,?\s+|transfers?,?\s+|grants?,?\s+)*assigns?\b", re.I)),
    ("pipeline", re.compile(r"pipe\s*line|pipeline", re.I)),
    ("dedication", re.compile(r"\bdedicat", re.I)),
    ("judgment", re.compile(r"\bjudg(?:e)?ment\b|\bdecree\b|ordered,\s+adjudged", re.I)),
]


# a call: "N. 13° W. 3395 feet", "S 77 W 2640 ft", "Thence N 1 3/4 W 1900 vrs"
CALL = re.compile(r"\b([NS])\.?\s*(\d{1,2})(?:\s*[°o]\s*|\s+)(?:(\d{1,2})\s*['’]\s*)?(?:(\d{1,2})\s*[\"”]\s*)?([EW])\.?,?\s*(?:a\s+distance\s+of\s+)?([\d,]+(?:\.\d+)?)\s*(feet|ft\.?|varas|vrs\.?|rods|chains)\b", re.I)
TRACT = re.compile(r"\bBEGINNING\b.{0,8000}?\b(?:PLACE|POINT)\s+OF\s+BEGINNING\b", re.I | re.S)
UNIT_FT = {"feet": 1.0, "ft": 1.0, "ft.": 1.0, "varas": 2.7778, "vrs": 2.7778, "vrs.": 2.7778, "rods": 16.5, "chains": 66.0}


def closure(calls: list) -> dict:
    """Walk the calls; how far the last point falls from the first, against the length walked."""
    import math
    x = y = per = 0.0; out = []
    for m in calls:
        ns, deg, mi, se, ew, dist, unit = m.groups()
        ang = math.radians(int(deg) + int(mi or 0) / 60 + int(se or 0) / 3600)
        d = float(dist.replace(",", "")) * UNIT_FT.get(unit.lower(), 1.0)
        dx, dy = math.sin(ang) * d * (1 if ew.upper() == "E" else -1), math.cos(ang) * d * (1 if ns.upper() == "N" else -1)
        x += dx; y += dy; per += d
        out.append(re.sub(r"\s+", " ", m.group(0)))
    mis = math.hypot(x, y); ratio = per / mis if mis > 0.01 else None
    return {"calls": out, "perimeter_ft": round(per, 1), "misclosure_ft": round(mis, 1),
            "closure": f"1:{int(ratio)}" if ratio else "closes as read",
            "closes_as_read": ratio is None or ratio >= 1000,
            "reading": ("the calls as read close" if ratio is None or ratio >= 1000 else
                        "the calls as read do not close: a call is missing or misread (a curve, a smudged figure); see the page"),
            "units_converted": "varas at 33 1/3 inches, rods 16.5 ft, chains 66 ft"}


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
        stamps = stamp_lines(pg.get("lines"))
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
            if i in stamps:
                cur["ended"] = True; cur["end"] = [pg["page_id"], i]
    close()
    for s in segs:
        if s["kind"] == "instrument":
            s["boundary_confidence"] = "stamp-closed" if s.get("ended") and s["boundary_start"] in ("title line", "KNOW ALL MEN BY THESE PRESENTS") else "uncertain"
    return segs


NOT_A_START = re.compile(r"CERTIFICAT|^\W*\d+\s*[.)]\s|VOLUME\s+\d+,?\s+PAGE|\bDATED\b|SUBJECT\s+TO\s+THIS|REFERRED\s+TO|PLEASE\s+RETURN", re.I)


def _cuts(pg: dict) -> list[int]:
    """Lines of a page where an instrument could begin after another ended above it on the same page: a title
    line or KNOW ALL MEN after a filing stamp."""
    if pg.get("status") not in READABLE:
        return []
    out, ended, st = [], False, stamp_lines(pg.get("lines"))
    for i, ln in enumerate(pg.get("lines") or []):
        if ended and (title_of(ln[5]) or KNOW_ALL.search(ln[5])):
            out.append(i); ended = False
        if i in st:
            ended = True
    return out


def starts_of(anchors: list[dict]) -> list[dict]:
    """The index entries located in a volume, grouped into instrument starts. Entries with one instrument
    number are one instrument. The index books list an instrument once under each party, so book entries at
    one page that share a party surname, or are of one kind, are taken as one instrument listed several times."""
    from lgs_reconcile import surnames
    groups: list[dict] = []
    for a in sorted(anchors, key=lambda a: (a["pos"], a["index_id"])):
        kind = re.sub(r"[^a-z]", "", (a.get("type") or "").lower())
        names = surnames((a.get("grantors") or []) + (a.get("grantees") or []))
        for g in groups:
            if g["pos"] != a["pos"]:
                continue
            if a.get("inst_no") or g["inst_no"]:
                same = a.get("inst_no") == g["inst_no"]
            else:
                same = kind == g["kind"] or bool(names & g["names"])
            if same:
                g["entries"].append(a); g["names"] |= names; break
        else:
            groups.append({"pos": a["pos"], "inst_no": a.get("inst_no"), "kind": kind, "names": set(names), "entries": [a]})
    return groups


def segment_anchored(pages: list[dict], anchors: list[dict]) -> list[dict]:
    """Instruments divided at the pages where the index says they begin (lgs_reconcile.py's anchors), each to
    the next one; the text decides only where on a shared page one ends, and marks places inside a range
    where an instrument without a located index entry may begin (a title after a filing stamp). Pages before
    the first anchor are divided by the text alone."""
    starts = starts_of(anchors)
    if not starts:
        return segment(pages)
    pages = sorted(pages, key=lambda p: p["pos"]); by_pos = {p["pos"]: p for p in pages}
    first = starts[0]["pos"]
    segs = segment([p for p in pages if p["pos"] < first])
    for sg in segs:
        sg["index_basis"] = "before the first index entry located in this volume: divided by the text"
    at: dict = collections.defaultdict(list)
    for k, st in enumerate(starts):
        at[st["pos"]].append(k)
    cut: dict = {}
    for pos, ks in at.items():
        # since 1993 each instrument is recorded from the top of a fresh page (the return logs' entries carry an
        # instrument number); before, one could begin under the stamp of the one before
        c = [] if all(starts[k]["inst_no"] for k in ks) else _cuts(by_pos.get(pos, {}))
        slots = c if (pos > pages[0]["pos"] and c) else [0] + c       # an instrument open from the page before may end on this one
        for j, k in enumerate(ks):
            if j < len(slots):
                cut[k] = (pos, slots[j], "after the filing stamp of the instrument before it on this page" if slots[j] else "top of the page")
            else:
                cut[k] = (pos, cut[ks[j - 1]][1], "several index entries begin on this page and the division within it was not found: shares its text with the entry before")
    order = sorted(range(len(starts)), key=lambda k: (cut[k][0], cut[k][1], k))
    for n, k in enumerate(order):
        a_pos, a_line, a_how = cut[k]
        nxt = next(((cut[j][0], cut[j][1]) for j in order[n + 1:] if (cut[j][0], cut[j][1]) > (a_pos, a_line)), None)
        entries = starts[k]["entries"]
        seg = {"kind": "instrument", "pages": [], "lines": [], "n_lines": 0, "start": [by_pos[a_pos]["page_id"] if a_pos in by_pos else None, a_line],
               "index_ids": [e["index_id"] for e in entries],
               "index": [{x: e.get(x) for x in ("index_id", "inst_no", "cause", "index_source", "type", "filed", "grantors", "grantees", "series", "volume", "page",
                                                "status", "how", "names_on_page")} for e in entries],
               "boundary_start": f"index entry located: {entries[0]['how']} ({a_how})",
               "boundary_end": "the next index entry" if nxt else "end of the volume",
               "boundary_confidence": ("index-anchored; a party named in the index is on the page" if any(e["status"] == "confirmed" for e in entries)
                                       else "index-anchored; page found by its number only"),
               "possible_unindexed_starts": []}
        if any(e.get("sensitive") for e in entries):
            seg["sensitive"] = "a family or personal matter in the court's index: kept and viewable, left out of search, never tied to land"
        prior = [starts[j]["entries"][0]["index_id"] for j in order[:n] if (cut[j][0], cut[j][1]) == (a_pos, a_line)]
        if prior:
            seg["shares_text_with"] = prior                                 # the same lines: its range ends where theirs does
        ended = False
        for p in pages:
            pos = p["pos"]
            if pos < a_pos or (nxt and (pos > nxt[0] or (pos == nxt[0] and nxt[1] == 0))):
                continue
            if p.get("status") == "duplicate":
                seg["pages"].append(p["page_id"]); seg.setdefault("duplicate_pages", []).append({"page_id": p["page_id"], "duplicate_of": p.get("duplicate_of")}); continue
            if p.get("status") not in READABLE:
                seg["pages"].append(p["page_id"]); seg.setdefault("unread_pages", []).append({"page_id": p["page_id"], "status": p.get("status")}); continue
            lines = p.get("lines") or []
            lo = a_line if pos == a_pos else 0
            hi = nxt[1] if nxt and pos == nxt[0] else len(lines)
            if hi <= lo:
                continue
            seg["pages"].append(p["page_id"]); st = stamp_lines(lines)
            for i in range(lo, hi):
                t = lines[i][5]
                if ended and seg["n_lines"] >= 3 and (title_of(t) or KNOW_ALL.search(t)):
                    seg["possible_unindexed_starts"].append({"page_id": p["page_id"], "line": i, "text": t.strip()[:120]}); ended = False
                seg["lines"].append((p["page_id"], i, lines[i][4], t)); seg["n_lines"] += 1
                if "title" not in seg and seg["n_lines"] <= 25 and title_of(t):
                    seg["title"] = t.strip()
                if i in st:
                    ended = True; seg["end"] = [p["page_id"], i]
        # a running title (printed at the foot or head of every page) is not a new instrument, nor a clerk's certificate,
        # nor a numbered list of the records an instrument cites ("1. LAST WILL AND TESTAMENT VOLUME 212, PAGE 794")
        seen = collections.Counter(re.sub(r"[^A-Z]", "", t.upper()) for _, _, _, t in seg["lines"] if title_of(t))
        seg["possible_unindexed_starts"] = [x for x in seg["possible_unindexed_starts"] if seen[re.sub(r"[^A-Z]", "", x["text"].upper())] < 2
                                            and not NOT_A_START.search(x["text"])]
        if not seg["possible_unindexed_starts"]:
            del seg["possible_unindexed_starts"]
        if not seg["lines"] and seg.get("duplicate_pages") and len(seg["duplicate_pages"]) == len(seg["pages"]):
            seg["kind"] = "duplicate"
        segs.append(seg)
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


# a number written out and then in figures, as the older instruments give a section or block: "Section Sixty-Nine (69)"
PROSE_NO = re.compile(r"\b(Section|Sec\.?|Block|Blk\.?|Survey|Labor|League|Lot)\s+(?:No\.?\s*)?(?:[A-Za-z]+(?:[-\s][A-Za-z]+){0,2})\s*\((\d{1,4})\)", re.I)
LAND_WORD = re.compile(r"\b(?:Labor|League|Section|Sec\.|Survey|Abstract|Abst|Block|Blk|Lot)\b", re.I)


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
        cues = [(max(x.end() for x in rx.finditer(ctx)), k) for k, rx in DATE_KIND if rx.search(ctx)]
        kind = max(cues)[1] if cues else "date (kind not stated near it)"           # the cue nearest the date says what it is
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
        after = text[m.end():m.end() + 60]; before = text[max(0, m.start() - 40):m.start()]
        kind = ("net mineral acres" if re.search(r"net\s+mineral|\bNMA\b|mineral\s+acres", before + m.group(0) + after, re.I) else
                "gross acres" if re.search(r"\bgross\b", before + after, re.I) else
                "surface acres" if re.search(r"\bsurface\b", after, re.I) else
                "acres excepted" if re.search(r"save\s+and\s+except|less\s+and\s+except|excepting", before, re.I) else
                "acres, more or less" if re.search(r"more\s+or\s+less", m.group(0) + after[:20], re.I) else "acres")
        add("acres_stated", m.group(0).strip(), m.start(), m.end(), "acres", basis="stated in the instrument", acreage_kind=kind)
    used = set()
    for tr in TRACT.finditer(text):                                        # a tract walked from its beginning back to it: its closure, as read
        calls = [c for c in CALL.finditer(text, tr.start(), tr.end())]
        if len(calls) >= 3:
            used |= {c.start() for c in calls}
            add("metes_and_bounds", f"{len(calls)} calls, returning to the beginning", calls[0].start(), calls[-1].end(), "metes and bounds",
                **closure(calls), shape="closed tract",
                note="a shape reconstructed from the calls as read: historical, not a survey, and only as good as the reading")
    rest = [c for c in CALL.finditer(text) if c.start() not in used]
    if len(rest) >= 3:                                                     # calls that never return: a centerline or calls of several tracts
        add("metes_and_bounds", f"{len(rest)} calls, no return to a beginning stated", rest[0].start(), rest[-1].end(), "metes and bounds",
            calls=[re.sub(r"\s+", " ", c.group(0)) for c in rest], shape="open line (a centerline, or calls not closed by the text)",
            note="no closure is computed for calls that do not return to a stated beginning")
    for m in REF.finditer(text):
        add("reference", m.group(0).strip(), m.start(), m.end(), "volume-page reference", volume=m.group(1), page=m.group(2),
            page_to=m.group(3), record_series=(m.group(4) or "").strip() or None, county=(m.group(5) or "").strip().title() or None)
    for m in INSTNO.finditer(text):
        add("instrument_number", m.group(1), m.start(), m.end(), "instrument number")
    for m in CASENO.finditer(text):
        add("case_number", m.group(1), m.start(), m.end(), "case number")
    for a, b, s in _sentences(text):
        if re.search(r"\b(?:Section|Sec\.|Survey|Block|Blk|Abstract|Abst|Labor|League|Lot)\b", s, re.I):
            lg = ledger_legal(PROSE_NO.sub(r"\1 \2", s))[0]                # "Section Seventy (70)" as "Section 70"
            if any(k in lg for k in ("Sec", "Survey", "Abst", "Labor", "League", "Lot")):
                raw = text[a:b]                                             # the description itself, not the long sentence around it
                km = LAND_WORD.search(raw); k = km.start() if km else 0
                lo = a + max(0, k - 80); hi = min(b, a + k + 520)                # a long prose description runs on to its block and survey
                add("land", text[lo:hi], lo, hi, "land description", parsed=lg)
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
    spans: list = []                                                     # where the text is: page, first and last line, in order
    for pid, i, _, _ in lines:
        if spans and spans[-1][0] == pid and spans[-1][2] == i - 1:
            spans[-1][2] = i
        else:
            spans.append([pid, i, i])
    out.update({"text": text, "spans": spans, "chars": len(text), "ocr_conf": round(sum(confs) / len(confs)) if confs else None,
                "fields": fields, "clauses": clauses, "extract": EXTRACT, "extracted": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "statement": "What the instrument's machine-read text states; not reviewed, and not a finding of present title, status or balance."})
    return out


def doc_path(county: str, pages_path: str) -> str:
    rel = os.path.relpath(pages_path, os.path.join(ROOT, "data", "records", county.lower(), "pages"))
    return os.path.join(ROOT, "data", "records", county.lower(), "docs", rel)


def units(county: str) -> list[dict]:
    """What is divided as one: a volume file, or a folder of per-page TIFFs (one volume, a file a page),
    whose pages take their position from their file names."""
    from lgs_reconcile import manifest, vol_of
    import hashlib
    base = os.path.join(ROOT, "data", "records", county.lower(), "pages")
    man = manifest(county); out: dict = {}
    for root, _, files in os.walk(base):
        for f in sorted(files):
            if not f.endswith(".jsonl.gz"):
                continue
            src = os.path.join(root, f); sid = f.split(".")[0]; rec = man.get(sid, {"path": ""})
            _, _, tpos = vol_of(rec["path"])
            if tpos is None:
                out[sid] = {"id": sid, "files": [(src, sid, None)], "dest": doc_path(county, src)}
            else:
                folder = os.path.dirname(rec["path"]); uid = "V" + hashlib.sha1(folder.encode()).hexdigest()[:12]
                u = out.setdefault(uid, {"id": uid, "files": [], "folder": folder,
                                         "dest": os.path.join(ROOT, "data", "records", county.lower(), "docs", os.path.relpath(root, base), uid + ".jsonl.gz")})
                u["files"].append((src, sid, tpos))
    return list(out.values())


def anchors_for(county: str, sids: list[str]) -> tuple[list[dict], float]:
    adir = os.path.join(ROOT, "data", "records", county.lower(), "reconcile", "anchors"); out, newest = [], 0.0
    for sid in sids:
        p = os.path.join(adir, sid + ".json.gz")
        if os.path.exists(p):
            with gzip.open(p, "rt") as fh:
                out += json.load(fh)["anchors"]
            newest = max(newest, os.path.getmtime(p))
    return out, newest


def run(county: str, only: str | None = None, force: bool = False) -> int:
    n = 0
    for u in units(county):
        if only and not (u["id"].startswith(only) or any(sid.startswith(only) for _, sid, _ in u["files"])):
            continue
        anchors, a_time = anchors_for(county, [sid for _, sid, _ in u["files"]])
        dest = u["dest"]; newest = max([os.path.getmtime(src) for src, _, _ in u["files"]] + [a_time])
        if not force and os.path.exists(dest) and os.path.getmtime(dest) >= newest:
            continue
        pages = []
        for src, sid, tpos in u["files"]:
            for pg in load_pages(src):
                if tpos is not None:
                    pg["pos"] = tpos
                pages.append(pg)
        pages.sort(key=lambda p: p["pos"])
        segs = segment_anchored(pages, anchors) if anchors else segment(pages)
        out = []
        for k, sg in enumerate(segs, 1):
            d = extract(sg) if sg["kind"] == "instrument" and sg.get("lines") is not None else {**{x: v for x, v in sg.items() if x not in ("lines", "n_lines")}, "extract": EXTRACT}
            d["doc_id"] = f"{u['id']}:d{k:04d}"; d["source_id"] = u["id"] if "folder" in u else u["files"][0][1]
            if "folder" in u: d["tiff_folder"] = u["folder"]
            out.append(d)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with gzip.open(dest + ".tmp", "wt") as fh:
            for d in out:                                                   # the text is the page readings' lines: kept once, with the pages
                fh.write(json.dumps({k: v for k, v in d.items() if not (k == "text" and d.get("spans"))}, separators=(",", ":")) + "\n")
        os.replace(dest + ".tmp", dest); n += 1
        c = collections.Counter(d["kind"] for d in out)
        print(f"{os.path.relpath(dest, ROOT)}: {c.get('instrument', 0)} instruments ({sum(1 for d in out if d.get('index_ids'))} index-anchored), "
              f"{c.get('unread', 0)} unread runs, {c.get('duplicate', 0)} duplicate runs", flush=True)
    return n


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--source"); ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    print(f"{run(a.county, a.source, a.force)} volumes extracted")


if __name__ == "__main__":
    main()
