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


def _json(path: str, default):
    return json.load(open(path)) if os.path.exists(path) else default


def names_property(scope: dict, legal: str) -> bool:
    """The entry's legal description names the property's section and block, with its survey or abstract."""
    m = scope["match"]; t = (legal or "").upper()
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
        st = best.get("status") or "pending"
        row["located"] = {"status": st, "series": best.get("series"), "page_id": best.get("page_id"), "candidates_unread": best.get("candidates_unread"),
                          "doc_id": doc_id}
        if doc_id:
            dv = A.doc(county, doc_id) or {}
            pinfo = dv.get("page_info") or []
            states = collections.Counter(p.get("status") for p in pinfo if p)
            row["source"] = {"path": dv.get("path"), "series": dv.get("series"), "pdf_pages": [int(p.split("#p")[1]) for p in dv.get("pages") or []],
                             "page_ids": dv.get("pages") or [], "printed_pages": [p.get("label") for p in pinfo if p and p.get("label")]}
            row["title"] = dv.get("title")
            row["read"] = {"pages": len(pinfo), "states": dict(states), "boundary": dv.get("boundary_confidence"),
                           "fields": len(dv.get("fields") or []), "clauses": len(dv.get("clauses") or [])}
            ties = [t for t in dv.get("tracts") or [] if t["apn"] in apns]
            own = [f for f in dv.get("fields") or [] if f["key"] == "land" and names_property(scope, f.get("value") or "")]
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
        row["stage"] = ("checked" if ck else "read" if row.get("read") else "located" if st in ("confirmed", "page_located") else "indexed")
        out.append(row)
    summary = collections.Counter(r["stage"] for r in out)
    gaps = []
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
    return {"id": did, "scope": scope, "rows": out, "findings": findings, "gaps": gaps,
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
