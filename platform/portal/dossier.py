"""
dossier — one property's research register, built from the county's indexes and the delivered archive.

A dossier is defined by data/records/<county>/dossiers/<id>/scope.json: the property's identity (survey,
abstract, section, block, the appraisal accounts on it), the collections searched and where the research
started. The register lists every index entry whose legal description names the property, grouped into the
instruments they point to, and keeps apart how far each instrument has got:

    indexed       an index entry names it (which index, which line)
    located       its pages were found in a delivered volume (the file, the PDF page positions), or why not
    read          its pages were read and its contents extracted (machine reading)
    checked       its important values were compared with the scan (checks.json in the dossier: by whom, when,
                  what; an assistant's visual check is labelled as such and is never called human review)
    tied          what places it on the property: its own legal description, the county's index, or nothing yet
    follow-ups    the instruments it cites and that cite it, located or not

Findings (findings.json in the dossier) are the passages the research rests on, each with the page and the
lines on it. The gaps are computed: entries whose volume was not delivered or not read yet, pages not found,
citations not resolved, instruments whose boundary is uncertain.

Not a title opinion: what an instrument states is not a finding of present ownership, lease status or balance.
"""
from __future__ import annotations
import collections, csv, gzip, io, json, os, re

import docarchive as A
import instruments as I

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STAGES = ["indexed", "located", "read", "checked", "tied", "follow_ups"]
LANE_OF_CHIP = {"Deeds": "Surface conveyances", "Leases": "Oil and gas leases", "Pooling": "Oil and gas leases", "Releases": "Releases",
                "Easements": "Easements and rights of way", "Liens": "Liens and financing", "Probate": "Probate", "Plats": "Plats and surveys"}
_LOC_RANK = {"confirmed": 0, "page_located": 1, "page_not_found": 2, "not_delivered": 3, "no_reference": 4, "pending": 5}


def dossier_dir(county: str, did: str) -> str:
    return os.path.join(ROOT, "data", "records", county.lower(), "dossiers", did)


def scopes(county: str) -> list[dict]:
    base = os.path.join(ROOT, "data", "records", county.lower(), "dossiers")
    out = []
    if os.path.isdir(base):
        for d in sorted(os.listdir(base)):
            p = os.path.join(base, d, "scope.json")
            if os.path.exists(p):
                out.append(json.load(open(p)))
    return out


def for_apn(county: str, apn: str) -> dict | None:
    return next((s for s in scopes(county) if any(a["apn"] == str(apn) for a in s.get("apns", []))), None)


def for_doc(county: str, doc_id: str) -> list[dict]:
    """The research packages an instrument is checked or cited in: what was checked on its scan, by whom, and the
    findings that rest on its pages."""
    out = []
    for sc in scopes(county):
        d = dossier_dir(county, sc["id"])
        ck = _json(os.path.join(d, "checks.json"), {}).get(doc_id)
        fs = [f for f in _json(os.path.join(d, "findings.json"), []) if f.get("doc_id") == doc_id]
        if ck or fs:
            out.append({"id": sc["id"], "title": sc["title"], "apn": sc["apns"][0]["apn"] if sc.get("apns") else None, "check": ck, "findings": fs})
    return out


def _json(path: str, default):
    return json.load(open(path)) if os.path.exists(path) else default


_PROSE_NO = re.compile(r"\b(Section|Sec\.?|Block|Blk\.?)\s+(?:No\.?\s*)?(?:[A-Za-z]+(?:[-\s][A-Za-z]+){0,2})\s*\((\d{1,4})\)", re.I)


def names_property(scope: dict, legal: str) -> bool:
    """The entry's legal description names the property's section and block, with its survey or abstract."""
    m = scope["match"]; t = _PROSE_NO.sub(r"\1 \2", legal or "").upper()
    if not re.search(rf"\bSEC(?:TION)?\.?\s*{m['section']}\b|\b{m['section']}\s*[-,]\s*(?:BLK\.?\s*)?{m['block']}\b", t):
        return False
    blk = re.search(rf"\bB(?:LK|LOCK)?\.?\s*-?\s*\"?{m['block']}\"?(?![A-Z0-9])|\bB-{m['block']}\b|\bB-8\b|\b{m['section']}\s*-\s*{m['block']}\b", t)
    sur = any(w in t for w in m["survey_words"]) or re.search(rf"\bA(?:BST)?\.?\s*-?\s*{m['abstract']}\b", t)
    return bool(blk and sur) or bool(re.search(rf"\bA(?:BST)?\.?\s*-?\s*{m['abstract']}\b", t))


def _portion(legal: str, scope: dict) -> str:
    """The part of the section the entry names, as written: a quarter, a half, the whole, or several."""
    t = (legal or "").upper(); s = scope["match"]["section"]
    m = re.search(rf"((?:[NSEW]{{1,2}}\s*1?/[24]|ALL)(?:\s*(?:&|\+|AND|,|OF)\s*[NSEW]{{1,2}}\s*1?/[24])*)\s*,?\s*(?:OF\s*)?(?:SEC(?:TION)?\.?\s*{s}\b)", t)
    if m:
        return re.sub(r"\s+", " ", m.group(1).replace("1/", "/").replace("+", "&")).strip()
    m = re.search(r"([\d,.]+)\s*AC", t)
    return f"{m.group(1)} acres" if m else "section (no part named)"


LANE_RX = [("Minerals and royalty", r"TERM\s*R\.?\s*D|MIN(?:ERAL)?\b|\bMIN\.|\bM\.\s*D\.|ROY|\bORR|\bMRC\b|\bMD\b|MDASG|QC[ _]MIN"),
           ("Releases", r"\bREL\b|\bREL\.|RELEASE"),
           ("Oil and gas leases", r"O\s*[&+,]\s*G|G\s*\+\s*M\s*L|\bOGL\b|_OGL|\bOG\s*[+&]?\s*M?\s*L\b|OGML|LEASE|\bLSE\b|\bO\.?\s*L\.?\b|POOL|UNIT|RATIF|"
                                  r"CH?G\.? OF DEP|DEPOSITORY|PD[ _]UP|MEMO[ _]?OGL|PROD\s*SHAR|AFFT PROD|ABOSCON"),
           ("Easements and rights of way", r"EASE|\bROW\b|R/W|RIGHT OF WAY|PIPE ?LINE|\bPL\b|SURF(?:ACE)?[ _]?(?:USE|DAM|EASE)|PERM"),
           ("Liens and financing", r"LIEN|\bD/?T\b|DEED OF TRUST|MTG|MORTGAGE|SECURITY"),
           ("Deeds and conveyances", r"\bW\.?\s*D\b|WD|WARR|DEED|\bCONV|PATENT|QUIT|\bQ\s*C\b|QCD|GIFT"),
           ("Assignments", r"ASG|ASSIGN|\bASSN\b|BOS")]


def lane_of(types: str) -> str:
    """The kind of interest an instrument deals in, from the index's type text (the ledgers' abbreviations too)."""
    t = (types or "").upper()
    for name, rx in LANE_RX:
        if re.search(rx, t):
            if name == "Assignments":
                return "Oil and gas leases" if re.search(r"O\s*[&+]\s*G|OGL|LEASE|BOS|\bORR", t) else "Minerals and royalty" if re.search(r"MIN|ROY", t) else "Assignments"
            return name
    return "Other"


def _run_on(text: str, value: str, more: int = 160) -> str:
    """A land description with the words that follow it in the instrument's text: a stray mark read on the scan can end
    the sentence the description was taken from before its block or survey."""
    text = re.sub(r"\s+", " ", text); value = re.sub(r"\s+", " ", value)
    i = text.find(value[:60]) if value else -1
    return text[i:i + len(value) + more] if i >= 0 else value


def _reconcile(county: str) -> dict:
    """index_id -> the reconciliation record (where its pages were looked for and what was found)."""
    p = os.path.join(ROOT, "cad_local", "reconcile", f"{county}.index_links_all.jsonl.gz")
    if not os.path.exists(p):
        p = os.path.join(ROOT, "data", "records", county.lower(), "reconcile", "index_links.jsonl.gz")
    stamp = (p, os.path.getmtime(p)) if os.path.exists(p) else None
    hit = _REC_CACHE.get(county)
    if hit and hit[0] == stamp:
        return hit[1]
    out = {}
    if stamp:
        with gzip.open(p, "rt") as fh:
            for line in fh:
                r = json.loads(line); out[str(r["index_id"])] = r
    _REC_CACHE[county] = (stamp, out)
    return out


_REC_CACHE: dict = {}


_PP_CACHE: dict = {}


def page_parties(county: str, page_ids: list) -> list[str]:
    """The parties of every county index entry whose instrument was found to begin on one of these pages: a page often
    carries the end of one instrument and the start of the next, and a viewer that hides individuals' names has to
    know the names of both."""
    rec = _reconcile(county)
    hit = _PP_CACHE.get(county)
    if not hit or hit[0] is not rec:
        rows = {(r["id"][1:] if r["id"][:1] == "C" else r["id"]): r for r in I.clerk_rows(county)}
        by_page: dict = collections.defaultdict(set)
        for iid, x in rec.items():
            r = rows.get(iid)
            if r and x.get("page_id"):
                by_page[x["page_id"]].update((r.get("grantors") or []) + (r.get("grantees") or []))
        hit = _PP_CACHE[county] = (rec, by_page)
    return sorted({n for p in page_ids for n in hit[1].get(p, ())})


def privacy_boxes(county: str, page_ids: list) -> dict:
    """Covers placed by hand over names the transcription holds no line for (a handwritten signature), from the
    research packages' checks: page id -> [[x, y, w, h]] in the page's reading coordinates."""
    out: dict = {}
    for sc in scopes(county):
        pb = _json(os.path.join(dossier_dir(county, sc["id"]), "checks.json"), {}).get("privacy_boxes") or {}
        for p in page_ids:
            out.setdefault(p, []).extend(pb.get(p) or [])
    return {k: v for k, v in out.items() if v}


_TITLE_END = re.compile(r"\b(?:DEED|LEASE|ASSIGNMENT|RELEASE|AFFIDAVIT|TRUST|LIENS?|AGREEMENT|RATIFICATION|EASEMENT|RIGHT[- ]OF[- ]WAY|ATTORNEY|AMENDMENT|"
                        r"SUBORDINATION OF LIEN\(S\))\b", re.I)


def clean_title(t) -> str:
    """A machine-read title cut at its last instrument word, without the scan's noise around it."""
    t = re.sub(r"^[^A-Za-z]+", "", str(t or ""))
    ends = [m.end() for m in _TITLE_END.finditer(t)]
    return re.sub(r"[\s\-–—:;,.|]+$", "", t[:ends[-1]] if ends else t)


def pages_around(page_ids: list, before: int = 6) -> list[str]:
    """An instrument's pages and the few before it in the same volume: the instrument that ends on its first page
    began on one of those."""
    nums = [int(p.split("#p")[1]) for p in page_ids if "#p" in p and p.split("#p")[1].isdigit()]
    if not nums:
        return list(page_ids)
    src = page_ids[0].split("#p")[0]
    return [f"{src}#p{n}" for n in range(max(1, min(nums) - before), max(nums) + 1)]


def _index_book_files(county: str) -> dict:
    """index book name as the index ids spell it ('7_DIRECT_(1948-1951)') -> the delivered PDF's source id."""
    out = {}
    p = os.path.join(ROOT, "data", "records", county.lower(), "manifest", "files.jsonl")
    for line in open(p):
        r = json.loads(line)
        if r["path"].startswith("Index Books/") and r["path"].lower().endswith(".pdf") and r["path"].count("/") == 1:
            out[r["name"][:-4].replace(" ", "_")] = r["source_id"]
    return out


def _index_page(index_id: str, books: dict) -> dict | None:
    """Where an index-book entry is in the delivered book: the PDF page (the book's printed page) and the line on it."""
    m = re.match(r"IB-(.+)-(\d{4})-(\d{2})$", index_id)
    if not m or m.group(1) not in books:
        return None
    pg = int(m.group(2)); ln = int(m.group(3))
    return {"book": m.group(1).replace("_", " "), "page": pg, "line": ln, "page_id": f"{books[m.group(1)]}#p{pg}"}


_IB_PAGES: dict = {}


def index_page_entries(county: str, page_id: str) -> list[dict]:
    """The county index entries read from one page of a delivered index book, in line order: what the reading of the
    handwriting gives for each line (parties, kind, dates, book and page, the land as written), and, where a line was
    compared with the scan for a research package, that check. The reading is the index reading, not a transcription
    checked line by line."""
    src, _, n = page_id.partition("#p")
    if county not in _IB_PAGES:
        books = {sid: name for name, sid in _index_book_files(county).items()}
        by: dict = collections.defaultdict(list)
        for r in I.clerk_rows(county):
            m = re.match(r"C?IB-(.+)-(\d{4})-(\d{2})$", r["id"])
            if m:
                by[(m.group(1), int(m.group(2)))].append((int(m.group(3)), r))
        _IB_PAGES[county] = (books, by)
    books, by = _IB_PAGES[county]
    if src not in books or not n.isdigit():
        return []
    checks: dict = {}
    for sc in scopes(county):
        for k, v in _json(os.path.join(dossier_dir(county, sc["id"]), "checks.json"), {}).items():
            if k.startswith("index:"):
                checks[k[6:]] = v
    out = []
    for ln, r in sorted(by.get((books[src], int(n)), []), key=lambda x: x[0]):
        iid = r["id"][1:] if r["id"].startswith("C") else r["id"]
        out.append({"line": ln, "index_id": iid, "type": r.get("type"), "filed": r.get("filed"), "dated": r.get("dated"),
                    "book": r.get("book"), "volume": r.get("volume"), "page": r.get("page"), "legal_raw": r.get("legal_raw"),
                    "grantors": r.get("grantors") or [], "grantees": r.get("grantees") or [], "check": checks.get(iid)})
    return out


def _key(r: dict) -> tuple:
    return (str(r.get("book") or "").upper(), str(r.get("volume") or "").lstrip("0"), str(r.get("page") or "").lstrip("0"), str(r.get("inst") or "") if not r.get("volume") else "")


def register(county: str, did: str) -> dict:
    d = dossier_dir(county, did)
    scope = json.load(open(os.path.join(d, "scope.json")))
    checks = _json(os.path.join(d, "checks.json"), {})
    findings = _json(os.path.join(d, "findings.json"), [])
    rows = [r for r in I.clerk_rows(county) if names_property(scope, r.get("legal_raw") or "")]
    rec = _reconcile(county)
    A.build(county)
    by_doc = A.by_index(county, [r["id"][1:] for r in rows])
    groups: dict = collections.OrderedDict()
    for r in sorted(rows, key=lambda r: (r.get("filed") or "9999", r["id"])):
        groups.setdefault(_key(r), []).append(r)
    apns = {a["apn"] for a in scope["apns"]}
    books = _index_book_files(county)
    out = []
    for key, entries in groups.items():
        ids = [e["id"][1:] for e in entries]
        recs = [rec.get(i) or {} for i in ids]
        best = min(recs, key=lambda x: _LOC_RANK.get(x.get("status") or "pending", 9)) if recs else {}
        doc_id = next((by_doc[i] for i in ids if i in by_doc), None)
        types = [e.get("type") for e in entries if e.get("type")]
        cls, chip = I.kind_of(" ".join(types))
        row = {"key": "|".join(key), "type": max(types, key=len) if types else "", "class": cls,
               "lane": lane_of(" ".join(types)),
               "filed": next((e["filed"] for e in entries if e.get("filed")), None), "book": key[0], "volume": key[1], "page": key[2], "inst_no": next((e.get("inst") for e in entries if e.get("inst") and not str(e.get("inst")).startswith("IB-")), None),
               "grantors": sorted({g for e in entries for g in e.get("grantors") or []}), "grantees": sorted({g for e in entries for g in e.get("grantees") or []}),
               "legal_as_indexed": entries[0].get("legal_raw"), "portion": _portion(entries[0].get("legal_raw") or "", scope),
               "indexed": [{"index_id": i, "source": (rec.get(i) or {}).get("index_source") or ("index books" if i.startswith("IB-") else "return logs")} for i in ids]}
        row["index_pages"] = [ip for ip in (_index_page(i, books) for i in ids) if ip]
        ixc = next((checks["index:" + i] for i in ids if "index:" + i in checks), None)
        if ixc:                                                        # the index line was compared with the scan: its land as the clerk wrote it
            row["index_check"] = ixc
            land = next((x for x in ixc.get("items") or [] if x.get("what") == "Land as written"), None)
            if land and land.get("status") != "matches":
                row["legal_machine_read"] = row["legal_as_indexed"]
                row["legal_as_indexed"] = land["as_on_scan"]; row["portion"] = _portion(land["as_on_scan"], scope)
        st = best.get("status") or "pending"
        row["located"] = {"status": st, "series": best.get("series"), "page_id": best.get("page_id"), "candidates_unread": best.get("candidates_unread"),
                          "doc_id": doc_id}
        if doc_id:
            dv = A.doc(county, doc_id) or {}
            pinfo = dv.get("page_info") or []
            states = collections.Counter(p.get("status") for p in pinfo if p)
            row["source"] = {"path": dv.get("path"), "series": dv.get("series"), "pdf_pages": [int(p.split("#p")[1]) for p in dv.get("pages") or []],
                             "page_ids": dv.get("pages") or [], "printed_pages": [str(p["label"]) for p in pinfo if p and str(p.get("label") or "").isdigit() and len(str(p["label"])) >= 2]}   # a lone digit is a fragment of the text
            row["title"] = clean_title(dv.get("title")) or None
            row["read"] = {"pages": len(pinfo), "states": dict(states), "boundary": dv.get("boundary_confidence"),
                           "fields": len(dv.get("fields") or []), "clauses": len(dv.get("clauses") or [])}
            ties = [t for t in dv.get("tracts") or [] if t["apn"] in apns]
            own = [f for f in dv.get("fields") or [] if f["key"] == "land" and names_property(scope, _run_on(dv.get("text") or "", f.get("value") or ""))]
            row["tied"] = {"status": "its own legal description names the property" if own else
                           ("placed by the county's index" if ties else "the index names the property; the instrument's own description not yet matched"),
                           "evidence": [{"value": f["value"][:300], "page_id": f.get("page_id"), "lines": f.get("lines")} for f in own][:3],
                           "tract_links": [{"apn": t["apn"], "status": t["status"]} for t in ties]}
            row["follow_ups"] = {"cites": [{"as_written": x.get("as_written"), "status": x.get("status"), "to_doc": x.get("to_doc"), "to_title": x.get("to_title")}
                                           for x in dv.get("cites") or []],
                                 "cited_by": [{"from_doc": x["from_doc"], "title": x.get("from_title"), "as_written": x.get("as_written")} for x in dv.get("cited_by") or []]}
        else:
            row["read"] = None
            row["tied"] = {"status": "the index names the property; the instrument is not read yet", "evidence": [], "tract_links": []}
            row["follow_ups"] = None
        ck = checks.get(doc_id or row["key"])
        row["checked"] = ck
        if ck and not row.get("title"):                                 # no title read by machine: the type as checked on the scan
            row["title"] = next((x["as_on_scan"] for x in ck.get("items") or [] if x.get("what") == "Instrument"), None)
        row["stage"] = ("checked" if ck else "read" if row.get("read") else "located" if st in ("confirmed", "page_located") else "indexed")
        out.append(row)
    summary = collections.Counter(r["stage"] for r in out)
    gaps = [{"kind": "search limit", "row": x["years"], "detail": x["years"] + ": " + x["detail"]} for x in scope.get("search_limits") or []]
    for r in out:
        st = r["located"]["status"]
        if st == "not_delivered":
            gaps.append({"kind": "volume not delivered", "row": r["key"], "detail": f"{r['book']} {r['volume']} p.{r['page']}"})
        elif st == "page_not_found":
            gaps.append({"kind": "page not found in the volume read", "row": r["key"], "detail": f"{r['book']} {r['volume']} p.{r['page']}"})
        elif st == "pending":
            gaps.append({"kind": "volume not read yet", "row": r["key"], "detail": f"{r['book']} {r['volume']} p.{r['page']} ({'/'.join(r['located'].get('candidates_unread') or [])})"})
        if r.get("read") and r["read"].get("boundary") == "uncertain":
            gaps.append({"kind": "instrument boundary uncertain", "row": r["key"], "detail": r.get("title")})
        for x in (r.get("follow_ups") or {}).get("cites") or []:
            if x["status"] not in ("resolved", "other_county"):
                gaps.append({"kind": f"citation {x['status'].replace('_', ' ')}", "row": r["key"], "detail": x["as_written"]})
    return {"id": did, "scope": scope, "rows": out, "findings": findings, "gaps": gaps, "rrc": _json(os.path.join(d, "rrc.json"), None),
            "summary": {"instruments": len(out), "index_entries": len(rows), "by_stage": dict(summary),
                        "by_lane": dict(collections.Counter(r["lane"] for r in out))},
            "stages": STAGES, "note": scope.get("not_a_title_opinion")}


def register_csv(reg: dict) -> str:
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["filed", "type", "lane", "grantors", "grantees", "volume/page or instrument", "part of the section (as indexed)", "index entries",
                "located", "source file", "PDF pages", "read", "checked", "tied to the property", "cites", "cited by", "portal link"])
    for r in reg["rows"]:
        src = r.get("source") or {}
        w.writerow([r.get("filed") or "", r["type"], r["lane"], "; ".join(r["grantors"]), "; ".join(r["grantees"]),
                    f"{r['book']} {r['volume']} p.{r['page']}" if r["volume"] else f"instrument {r.get('inst_no') or ''}", r["portion"],
                    "; ".join(f"{e['index_id']} ({e['source']})" for e in r["indexed"]),
                    r["located"]["status"], src.get("path") or "", _ranges(src.get("pdf_pages") or []),
                    "" if not r.get("read") else f"{r['read']['pages']} pages, {r['read']['fields']} values, boundary {r['read'].get('boundary')}",
                    "" if not r.get("checked") else f"{r['checked'].get('by')} {r['checked'].get('at')}: {r['checked'].get('summary', '')}",
                    r["tied"]["status"], "; ".join(f"{x['as_written']} ({x['status']})" for x in (r.get("follow_ups") or {}).get("cites") or []),
                    "; ".join(x.get("title") or x["from_doc"] for x in (r.get("follow_ups") or {}).get("cited_by") or []),
                    f"#/records/archive/{reg['scope']['county']}/doc/{r['located']['doc_id']}" if r["located"].get("doc_id") else ""])
    return buf.getvalue()


def _ranges(ns: list[int]) -> str:
    if not ns:
        return ""
    ns = sorted(ns); out = []; a = b = ns[0]
    for n in ns[1:]:
        if n == b + 1:
            b = n
        else:
            out.append(f"{a}-{b}" if b > a else str(a)); a = b = n
    out.append(f"{a}-{b}" if b > a else str(a))
    return ", ".join(out)


# ------------------------------------------------------------------------------------------- the package ---
def page_pdf(county: str, page_id: str) -> bytes:
    """One delivered page as a one-page PDF holding the scan exactly as the volume stores it (its page object and
    image, taken out of the volume by byte range, not re-rendered). Cached under cad_local/page_cache."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import lgs_pageimg as G
    sid, n = page_id.split("#p")
    dest = os.path.join(G.CACHE, sid, f"{int(n)}.pdf")
    if os.path.exists(dest):
        return open(dest, "rb").read()
    rec = G.manifest_row(county, sid)
    if not str(rec.get("path", "")).lower().endswith(".pdf"):
        raise ValueError("not a PDF page")
    local = os.path.join(ROOT, "cad_local", "raw", county.lower(), rec["path"])
    if os.path.exists(local) and os.path.getsize(local) == rec["bytes"]:
        from pypdf import PdfReader, PdfWriter
        w = PdfWriter(); w.add_page(PdfReader(local).pages[int(n) - 1])
        buf = io.BytesIO(); w.write(buf); data = buf.getvalue()
    else:
        from lgs_drive import Drive, API
        from lgs_manifest import RemoteFile
        d = Drive(os.environ.get("ACRE_LGS_LINK") or "", county)
        drive_id = d.root()["parentReference"]["driveId"]
        f = RemoteFile(lambda: d._get(f"{API}/drives/{drive_id}/items/{rec['drive_id']}")["@content.downloadUrl"], rec["bytes"])
        data = G.PagePDF(f).one_page_pdf(int(n))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest + ".tmp", "wb") as fh:
        fh.write(data)
    os.replace(dest + ".tmp", dest)
    return data


def instrument_pdf(county: str, page_ids: list[str]) -> bytes:
    """An instrument's pages, in order, as one PDF of the original scans."""
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    for pid in page_ids:
        for p in PdfReader(io.BytesIO(page_pdf(county, pid))).pages:
            w.add_page(p)
    buf = io.BytesIO(); w.write(buf)
    return buf.getvalue()


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s or "").strip("-")[:60]


def package(county: str, reg: dict, portal_base: str = "") -> bytes:
    """The research package as a ZIP: index.html (the property, the scope, the stages, findings with their pages,
    gaps, and every instrument with its source file, PDF pages and printed pages), register.csv, findings.csv,
    gaps.csv, scope.json, and instruments/<...>.pdf holding each located instrument's original page scans."""
    import html, zipfile, datetime
    esc = html.escape
    sc = reg["scope"]; rows = reg["rows"]
    z = io.BytesIO()
    made = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        pdfs = {}
        for r in rows:
            src = r.get("source") or {}
            if src.get("page_ids"):
                name = f"instruments/{r.get('filed') or 'undated'}_{_slug(r.get('title') or r['type'])}_{_slug((src.get('series') or r['book']) + '-' + r['volume'] + '-' + r['page'])}.pdf"
                try:
                    zf.writestr(name, instrument_pdf(county, src["page_ids"]))
                    pdfs[r["key"]] = name
                except Exception as e:                                             # noqa: BLE001 - listed as not bundled, with the reason
                    pdfs[r["key"]] = f"not bundled: {type(e).__name__}"
        zf.writestr("register.csv", register_csv(reg))
        fb = io.StringIO(); fw = csv.writer(fb)
        fw.writerow(["finding", "passage as checked on the scan", "why it matters", "instrument", "page", "lines", "check"])
        for f in reg["findings"]:
            fw.writerow([f.get("title"), f.get("quote"), f.get("why"), f.get("doc_id"), f.get("page_id"), " ".join(map(str, f.get("lines") or [])), f.get("check")])
        zf.writestr("findings.csv", fb.getvalue())
        gb = io.StringIO(); gw = csv.writer(gb); gw.writerow(["gap", "instrument (as indexed)", "detail"])
        for g in reg["gaps"]:
            gw.writerow([g["kind"], g["row"], g.get("detail") or ""])
        zf.writestr("gaps.csv", gb.getvalue())
        zf.writestr("scope.json", json.dumps(sc, indent=1))
        if reg.get("rrc"):
            zf.writestr("railroad_commission.json", json.dumps(reg["rrc"], indent=1))
        stage_n = {k: sum(1 for r in rows if (k == "indexed") or (k == "located" and r["located"]["status"] in ("confirmed", "page_located"))
                          or (k == "read" and r.get("read")) or (k == "checked" and r.get("checked"))
                          or (k == "tied" and "own legal description" in (r["tied"] or {}).get("status", ""))) for k in ("indexed", "located", "read", "checked", "tied")}
        def pdf_link(p: str) -> str:
            return f'<a href="{esc(p)}">scans (PDF)</a>' if p.startswith("instruments/") else esc(p)

        def link(r):
            d = r["located"].get("doc_id")
            return f'<a href="{esc(portal_base)}#/records/archive/{esc(county)}/doc/{esc(d)}">portal</a>' if d else ""
        trs = []
        for r in rows:
            src = r.get("source") or {}; p = pdfs.get(r["key"], "")
            trs.append(f"<tr><td>{esc(r.get('filed') or '')}</td><td>{esc(r.get('title') or r['type'])}<br><small>{esc(r['lane'])}</small></td>"
                       f"<td class=\"pt\">{esc('; '.join(r['grantors'][:3]))} &rarr; {esc('; '.join(r['grantees'][:3]))}</td>"
                       f"<td>{esc((r['located'].get('series') or r['book']) + ' ' + r['volume'] + ' p.' + r['page'] if r['volume'] else 'inst. ' + str(r.get('inst_no') or ''))}</td>"
                       f"<td>{esc(r['portion'])}</td><td>{esc(r['stage'])}<br><small>{esc(r['tied']['status'])}</small></td>"
                       f"<td>{esc(src.get('path') or r['located']['status'].replace('_', ' '))}<br><small>PDF pages {esc(_ranges(src.get('pdf_pages') or []))}"
                       f"{(' &middot; printed ' + esc(', '.join(src.get('printed_pages') or []))) if src.get('printed_pages') else ''}</small></td>"
                       f"<td>{pdf_link(p)} {link(r)}</td></tr>")
        paths = {r["located"].get("doc_id"): (r.get("source") or {}).get("path") for r in rows if r["located"].get("doc_id")}

        def where(f):
            n = str(f.get("page_id") or "").partition("#p")[2]
            return f"{paths.get(f.get('doc_id')) or 'the delivered volume'}, PDF page {n}, transcription line{'s' if len(f.get('lines') or []) > 1 else ''} {', '.join(str(x + 1) for x in f.get('lines') or [])}"
        fs = "".join(f"<li><b>{esc(f.get('title') or '')}</b><blockquote>{esc(f.get('quote') or '')}</blockquote><small>{esc(f.get('why') or '')}<br>"
                     f"{esc(f.get('check') or '')} &middot; {esc(where(f))}</small></li>" for f in reg["findings"])
        gaps = collections.Counter(g["kind"] for g in reg["gaps"])
        PERSON_LEASE = re.compile(r"^[A-Z'-]+, [A-Z]")                  # a lease named "Last, First": marked, so a film can blur it
        page = f"""<!doctype html><html><head><meta charset="utf-8"><title>{esc(sc['title'])} &middot; research package</title>
<style>body{{font:14px/1.5 system-ui,sans-serif;margin:32px;color:#18222b}}h1{{font-size:22px;margin:0 0 4px}}table{{border-collapse:collapse;width:100%;font-size:12.5px}}
td,th{{border-bottom:1px solid #dde3e8;padding:5px 6px;text-align:left;vertical-align:top}}th{{background:#f2f5f7}}small{{color:#5b6874}}blockquote{{margin:4px 0;padding:4px 10px;border-left:3px solid #b5402d;background:#faf6f4}}
.k{{display:inline-block;margin-right:14px}}.k b{{font-size:20px;display:block}}</style></head><body>
<h1>{esc(sc['title'])}</h1><p><small>Martin County, Texas &middot; research package made {made} &middot; {esc(reg.get('note') or '')}</small></p>
<h2>The property</h2><table><tr><th>Appraisal account</th><th>Legal acres</th><th>Market value</th></tr>
{''.join(f"<tr><td>{esc(a['apn'])}{('<br><small>' + esc(a['note']) + '</small>') if a.get('note') else ''}</td><td>{a['legal_acres']}</td><td>${a['market_value']:,.0f}</td></tr>" for a in sc['apns'])}</table>
<p><small>{esc(sc.get('appraisal_source') or '')}</small></p>
<h2>Scope and coverage</h2><p>{esc(sc['research_start'])}</p><ul>{''.join(f"<li>{esc(c['name'])} &middot; {esc(c['coverage'])}</li>" for c in sc['collections'])}</ul>
<p>{''.join(f'<span class="k"><b>{n}</b>{esc(k)}</span>' for k, n in stage_n.items())}</p>
<p><small>Stages are kept apart: an instrument can be indexed without its pages located, located without being read, read without its values
checked against the scan, and named by the index without its own description being matched yet.</small></p>
<h2>Oil and gas context (Railroad Commission of Texas, retrieved {esc((reg.get('rrc') or {}).get('retrieved') or 'not retrieved')})</h2>
<table><tr><th>API</th><th>Where</th><th>Operator</th><th>Lease / well</th><th>Profile</th><th>Completed</th><th>Acreage designation (P-16): wells whose acreage it carries</th></tr>
{''.join(f"<tr><td>{esc(w['api10'])}</td><td>{'on the section' if w['on_tract'] else 'lateral under the section'}{(' (mapped on it; the permit gives the surface location as Sec ' + esc(str((w.get('surface_survey') or {}).get('section'))) + ')') if w['on_tract'] and (w.get('surface_survey') or {}).get('section') not in (None, '', sc['survey']['section']) else ''}</td><td>{esc(w.get('operator') or '')}</td><td{' class=pt' if PERSON_LEASE.match(w.get('lease') or '') else ''}>{esc((w.get('lease') or '') + ' ' + (w.get('well_no') or ''))}</td><td>{esc(w.get('profile') or '')} {esc(w.get('horizontal') or '')}</td><td>{esc(w.get('completed') or '')}</td><td>{esc('; '.join(c['lease'] + ' #' + c['well_no'] + ' (' + c['api'] + ')' for c in ((w.get('p16') or {}).get('wells_carried') or [])))}</td></tr>" for w in ((reg.get('rrc') or {}).get('wells') or []))}</table>
<p><small>{esc((reg.get('rrc') or {}).get('note') or '')}</small></p>
<h2>Findings</h2><ol>{fs or '<li>none recorded</li>'}</ol>
<h2>Gaps</h2><ul>{''.join(f'<li>{esc(k)}: {n}</li>' for k, n in gaps.items()) or '<li>none</li>'}</ul><p><small>Listed one by one in gaps.csv. Resolving every identified reference does not prove that no unindexed, undelivered or later record exists.</small></p>
<h2>Register ({len(rows)} instruments from {reg['summary']['index_entries']} index entries)</h2>
<table><tr><th>Filed</th><th>Instrument</th><th>Parties (as indexed)</th><th>Recorded at</th><th>Part</th><th>Stage</th><th>Source in the delivery</th><th>Open</th></tr>{''.join(trs)}</table>
</body></html>"""
        zf.writestr("index.html", page)
    return z.getvalue()


# ---------------------------------------------------------------------------------- oil and gas context ---
def rrc_context(county: str, did: str) -> dict:
    """The Railroad Commission's records for the property, as served on the day retrieved: the wells located on it,
    the horizontal laterals under it, each well's drilling permit (operator, lease name, field, profile, dates),
    and, for allocation wells, the tract table of the acreage designation (Form P-16), which lists the leases and
    wells whose acreage the well carries. Written to rrc.json in the dossier; nothing here is a finding of what
    any lease covers or who owns the minerals."""
    import datetime, subprocess, tempfile, urllib.request
    import landrecords as L
    sc = json.load(open(os.path.join(dossier_dir(county, did), "scope.json")))
    apn = sc["apns"][0]["apn"]
    w = L.wells_around(county, apn, radius_mi=0.0)
    on = [x for x in w["wells"] if x["on_tract"]]
    lats = w.get("laterals") or []
    apis = sorted({x["api"] for x in on if x.get("api")} | {x["api"] for x in lats if x.get("api")})
    wells = []
    for a in apis:
        p = L.permit(a) or {}
        s = L.well_summary(p)
        rec = {"api10": L.api10(a), "on_tract": any(x.get("api") == a for x in on), "lateral_under": any(x.get("api") == a for x in lats),
               "rrc_symbol": next((x["status"] for x in on if x.get("api") == a), None), **{k: s.get(k) for k in ("operator", "lease", "well_no", "profile", "spud", "completed", "issued", "total_depth_ft")},
               "fields": [f.get("field") for pm in p.get("permits") or [] for f in pm.get("fields") or []][:3],
               "surface_survey": ((p.get("permits") or [{}])[0].get("survey") or {}), "horizontal": (p.get("permits") or [{}])[0].get("horizontal"),
               "p16": None}
        p16 = next((at for pm in p.get("permits") or [] for at in pm.get("attachments") or [] if at.get("type") == "P-16"), None)
        if p16 and rec.get("horizontal") == "Allocation":
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    f = os.path.join(tmp, "p16.pdf")
                    req = urllib.request.Request(p16["url"], headers={"User-Agent": "Mozilla/5.0 (records research)"})
                    open(f, "wb").write(urllib.request.urlopen(req, timeout=90).read())
                    txt = subprocess.run(["pdftotext", "-layout", f, "-"], capture_output=True, text=True, timeout=60).stdout
                tracts = [{"tract": m.group(1), "id": m.group(2), "beginning_acres": float(m.group(3)), "allocated_acres": float(m.group(4))}
                          for m in re.finditer(r"^\s*([A-H])\s+(\S+)\s+\S+\s+([\d.]+)\s+([\d.]+)\s+[\d.]+", txt, re.M)]
                carried = [{"rrc_lease": m.group(1), "lease": m.group(2).strip(), "api": m.group(3), "well_no": m.group(4), "acres": float(m.group(5))}
                           for m in re.finditer(r"^\s*(\d{4,6})\s+(.+?)\s+(317-\d{5})\s+(\S+)\s+(?:Vert\.|Horiz\.|Dir\.)\s+([\d.]+)", txt, re.M)]
                rec["p16"] = {"url": p16["url"], "file": p16.get("file"), "tracts": tracts, "wells_carried": carried}
            except Exception as e:                                                  # noqa: BLE001 - recorded as not read
                rec["p16"] = {"url": p16["url"], "error": f"{type(e).__name__}: {e}"[:200]}
        wells.append(rec)
    out = {"retrieved": datetime.date.today().isoformat(), "apn": apn, "wells": wells,
           "laterals_under": len(lats), "wells_on_tract": len(on),
           "sources": ["RRC public map service (well locations, horizontal lateral lines)", "RRC drilling permit query (W-1) and its attachments, webapps2.rrc.texas.gov / webapps.rrc.texas.gov"],
           "note": "Regulatory records: operator, lease name, field and acreage as the Commission holds them on the date retrieved. A well on or "
                   "under the section does not show that any instrument in the register covers it, and a lease's or unit's production is not one tract's."}
    json.dump(out, open(os.path.join(dossier_dir(county, did), "rrc.json"), "w"), indent=1)
    return out
