#!/usr/bin/env python3
"""TCEQ water-system plan reviews for the pilot providers' public water
systems → data/water/plan_reviews.json.

What. TCEQ's Water District Database (www14.tceq.texas.gov/iwud) lists every
public-water-system plan submitted to TCEQ's Plan and Technical Review
section as a "WATER SYSTEM PLAN REVIEW" document. Each row names a site and
its PWS ID; each document page carries the log number, the project's
description as TCEQ entered it ("PLANT 11 EXPANSION", "1 MG ELEV TANK",
"DISTR SYS-DOVE SONG UNIT 1"), the log numbers it refers back to, a review
type code, a status code, the dates the plan was received, assigned, and
answered (the letterhead date) and the final action date. The "PTR Plan
Review Report" lists the plans received and not yet reviewed, by PWS ID.

What it is not. A plan review is TCEQ checking a design against 30 TAC
290.38–290.47 before it is built. It is not a capacity figure for the
system, not a statement of what is built or in service, not a statement of
available connections, and not an approval to serve any tract. Where a
description itself states a size ("1 MG", "0.5 MGD", "500 GPM") the size is
kept verbatim with that basis — the size of a submitted design as TCEQ
wrote it down — and nothing is added across documents, because the same
project recurs as a submission, a resubmission, a change and a completion
report (the "reference log numbers" link them; they are grouped into chains
here and counted once per chain). The status and type codes are TCEQ's and
their legend is not published with the record; they are carried raw.

Coverage. The database lists documents by site name, not by PWS ID, so each
system is reached by jumping the alphabetical list to its name (from the
TWDB service-area layer, or an override below) and keeping only rows whose
PWS ID is the system's own. A document filed under a different site name
for the same PWS is missed, and the meta says which names were used.
Scope: the PWS IDs of the providers in data/water/provider_costs.yaml plus
the extra pilot systems named below — not statewide.

Incremental (round 6, step 53). A refresh reads every listing page and the
pending report, the only places a new or changed document shows, and fetches
a document page only when the document is new, its listing row (site,
received date, final action) differs from the store's, it is still open (no
final action, or its review not completed), or it falls in this month's
twelfth of a yearly re-read by document id. Every other document is carried
from the store on disk, with the day its page was read ("read"). Between the
2026-09-30 and 2026-10-30 builds, which read every document, the only
documents that changed were four still open. --full reads every document.

Usage:
  python3 platform/bulk/build_plan_reviews.py [--no-download] [--full]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html as _html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

VERSION = "plan-reviews-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "plan_reviews.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "plan_reviews")
COSTS = os.path.join(ROOT, "data", "water", "provider_costs.yaml")
AREAS = os.path.join(ROOT, "data", "overlays", "pws_areas.geojson")
WDD = "https://www14.tceq.texas.gov/iwud"
UA = "Mozilla/5.0 (ACRE AI; public water system plan reviews)"
DOC_TYPE = "WTR SYS PLAN"
EXTRA_PWS = {"TX1300001": "CITY OF BOERNE"}          # pilot utilities without curated charges
NAME_OVERRIDES: dict[str, str] = {}
MAX_LIST_PAGES = 12
CAPACITY = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*[- ]?\s*(MILLION GALLONS? PER DAY|MILLION GALLONS?|MGD|MG|GPD|GPM|KGAL|GALLONS?|GAL)\b", re.I)
WORDS = (("elevated storage", r"\bELEV(?:ATED)?\b"), ("ground storage", r"\bGST\b|\bGROUND STORAGE\b"), ("standpipe", r"\bSTANDPIPE\b"),
         ("well", r"\bWELL\b"), ("pump station", r"\bPUMP STATION\b|\bBOOSTER\b|\bBPS\b"), ("plant", r"\bPLANT\b|\bWTP\b"),
         ("transmission line", r"\bTRANSMISSION\b"), ("distribution system", r"\bDISTR?\b|\bDISTRIBUTION\b|\bWATERLINE\b|\bWATER LINE\b|\bMAIN\b"),
         ("subdivision unit or phase", r"\bUNIT\b|\bPHASE\b|\bPH\.?\s*\d"), ("interconnect", r"\bINTERCONNECT"))


REUSE_DAYS = 3   # a listing page fetched within three days is reused, so a stopped run resumes; an older one is fetched again
ROTATION = 12    # a settled document is read again once a year: the twelfth of them whose id falls on this month


def _get(url: str, data: bytes | None = None, tries: int = 3) -> str:
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read().decode("utf-8", "replace")
        except OSError as e:                     # document 368958 dropped its connection once on 2026-10-30; a re-run read it
            if getattr(e, "code", None) in (403, 407):               # a refusal is never retried (round 6's network rule)
                raise RuntimeError(f"{url}: refused ({getattr(e, 'code', None)}), not retried") from e
            last = e
            time.sleep(5 * (i + 1))
    raise OSError(f"{url}: {last}")


def _cached(name: str, url: str, download: bool, data: bytes | None = None, force: bool = False) -> str | None:
    """A page from the cache or the site. A document page, fixed by its id, is reused; a listing or report page changes,
    so downloading, one older than REUSE_DAYS is fetched again (round 5, step 42). `force` fetches a document page an
    incremental build has to read again, whatever the cache holds."""
    path = os.path.join(RAW, name)
    stale = download and os.path.exists(path) and (force or (not name.startswith("doc_") and time.time() - os.path.getmtime(path) >= REUSE_DAYS * 86400))
    if os.path.exists(path) and not stale:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    if not download:
        return None
    s = _get(url, data)
    os.makedirs(RAW, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(s)
    time.sleep(0.3)
    return s


def _cells(s: str) -> list[str]:
    return [" ".join(_html.unescape(re.sub(r"<[^>]+>", " ", x)).split()) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", s, flags=re.S)]


def list_rows(s: str) -> tuple[list[dict], str | None]:
    """The rows of one listing page and the link to the next page."""
    out = []
    for r in re.findall(r"<tr.*?</tr>", s, flags=re.S):
        c = [" ".join(_html.unescape(re.sub(r"<[^>]+>", " ", x)).split()) for x in re.findall(r"<t[dh].*?</t[dh]>", r, flags=re.S)]
        if len(c) == 7 and c[2].startswith("PWS ID"):
            out.append({"site": c[1], "pwsid": "TX" + c[2].split()[-1], "doc_id": c[4], "received": c[5], "final_action": c[6]})
    nxt = re.findall(r'href="(index.cfm\?fuseaction=ListDocumentsByType[^"]*Command=NEXT[^"]*)"', s)
    return out, (_html.unescape(nxt[0]) if nxt else None)


def detail_fields(s: str) -> dict:
    """The labelled values of one document page."""
    c = _cells(s)
    kv = {}
    for i, x in enumerate(c[:-1]):
        if x.endswith(":") and x[:-1] and x[:-1] not in kv:
            kv[x[:-1]] = c[i + 1]
        elif x and x.upper() == x and len(x) < 45 and re.search(r"[A-Z]", x) and x not in kv:
            kv[x] = c[i + 1]
    return kv


def _iso(d: str | None) -> str | None:
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})$", (d or "").strip())
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


def stated_sizes(desc: str) -> list[dict]:
    """Sizes the description itself states, verbatim, with their basis."""
    out = []
    for m in CAPACITY.finditer(desc or ""):
        out.append({"text": m.group(0).strip(), "value": m.group(1), "unit": m.group(2).upper(),
                    "basis": "stated in TCEQ's description of a submitted plan — the size of a design under review, not an as-built, operating or available capacity"})
    return out


def words(desc: str) -> list[str]:
    d = (desc or "").upper()
    return [w for w, rx in WORDS if re.search(rx, d)]


def document(row: dict, s: str) -> dict:
    kv = detail_fields(s)
    refs = [x for x in re.split(r"[\s,;]+", kv.get("REFERENCE LOG NUMBERS") or "") if re.match(r"^[A-Z]?-?\d", x)]
    desc = kv.get("DESCRIPTION") or ""
    return {"doc_id": row["doc_id"], "pwsid": row["pwsid"], "site": row["site"], "log": kv.get("LOG-NUM") or None, "description": desc,
            "reference_logs": refs, "review_type_code": kv.get("REVIEW PLANS TYPE CODE") or None,
            "status_code": kv.get("STATUS (APPROVED\\DISAPPROVED)") or None, "document_status": kv.get("Document Status") or None,
            "received": _iso(row["received"]), "final_action": _iso(row["final_action"]),
            "pe_cover_letter": _iso(kv.get("PE COVER LETTER")), "reviewer_assigned": _iso(kv.get("PLAN REVIEWER ASSIGNED DATE")),
            "letterhead": _iso(kv.get("LETTERHEAD DATE")), "construction_started": _iso(kv.get("CONSTRUCTION STARTED")),
            "construction_finished": _iso(kv.get("CONSTRUCTION FINISHED")),
            "proposed_tanks_pumps": kv.get("QTY OF PROPOSED TANKS\\PUMPS") or None,
            "wastewater_review_needed": kv.get("WASTEWATER REVIEW NEEDED") or None,
            "stated_sizes": stated_sizes(desc), "description_words": words(desc)}


def chains(docs: list[dict]) -> list[list[str]]:
    """Log numbers joined by their reference logs — one project's submission,
    resubmissions, changes and completion report counted once."""
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for d in docs:
        a = d.get("log") or f"doc:{d['doc_id']}"
        find(a)
        for r in d.get("reference_logs") or []:
            parent[find(r)] = find(a)
    groups: dict[str, list[str]] = {}
    for d in docs:
        a = d.get("log") or f"doc:{d['doc_id']}"
        groups.setdefault(find(a), []).append(d["doc_id"])
    return sorted(groups.values(), key=lambda g: -len(g))


def pending_report(s: str) -> list[dict]:
    """The PTR Plan Review Report: plans received and not yet reviewed."""
    out = []
    for r in re.findall(r"<tr.*?</tr>", s, flags=re.S):
        c = [" ".join(_html.unescape(re.sub(r"<[^>]+>", " ", x)).split()) for x in re.findall(r"<td.*?</td>", r, flags=re.S)]
        if len(c) >= 6 and re.match(r"^P-\d{8}-\d+$", c[2] or ""):
            out.append({"system": c[0] or None, "pwsid": ("TX" + c[1]) if re.match(r"^\d{7}$", c[1] or "") else None, "log": c[2],
                        "reviewer": c[3] or None, "received": _iso(c[5]) if len(c) > 5 else None, "estimated_review": c[6] if len(c) > 6 else None})
    return out


def previous(out_path: str = OUT) -> tuple[dict[str, dict], str | None]:
    """The documents the store on disk holds, by id, and the day its pages were read: what an incremental build carries.
    Nothing from a store of another version."""
    try:
        with open(out_path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}, None
    m = d.get("meta") or {}
    if m.get("version") != VERSION:
        return {}, None
    return {x["doc_id"]: x for v in (d.get("by_pws") or {}).values() for x in v.get("documents") or []}, m.get("retrieved")


def settled(old: dict, row: dict, today: _dt.date) -> bool:
    """A document the listing shows as it was when read, closed (a final action, its review completed) and outside this
    month's twelfth of the yearly re-read: carried from the store rather than fetched again."""
    return (old.get("site") == row["site"] and old.get("pwsid") == row["pwsid"] and old.get("received") == _iso(row["received"])
            and old.get("final_action") == _iso(row["final_action"]) and bool(old.get("final_action"))
            and old.get("document_status") == "Review Completed"
            and int(re.sub(r"\D", "", str(row["doc_id"])) or 0) % ROTATION != today.month % ROTATION)


def targets() -> dict[str, str]:
    import yaml
    with open(COSTS, encoding="utf-8") as fh:
        costs = yaml.safe_load(fh)
    names = {}
    if os.path.exists(AREAS):
        with open(AREAS, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                names[f["properties"]["PWSID"]] = f["properties"]["NAME"]
    out = {}
    for p in (costs.get("providers") or {}).values():
        for pid in (p.get("identifiers") or {}).get("pwsids") or []:
            out[pid] = NAME_OVERRIDES.get(pid) or names.get(pid) or pid
    for pid, n in EXTRA_PWS.items():
        out.setdefault(pid, NAME_OVERRIDES.get(pid) or names.get(pid) or n)
    return dict(sorted(out.items()))


def build(download: bool = True, out_path: str = OUT, full: bool = False) -> dict:
    tg = targets()
    by_pws, coverage, problems = {}, {}, []
    today = _dt.date.today()
    prev, prev_read = ({}, None) if full or not download else previous(out_path)
    read_now = carried = 0
    for pid, name in tg.items():
        slug = re.sub(r"[^A-Z0-9]+", "_", name.upper())
        url = f"{WDD}/document/index.cfm?" + urllib.parse.urlencode({
            "fuseaction": "ListDocumentsByType", "doctype": DOC_TYPE, "valuetype": "", "Command": "NEXT", "StartDocID": "0", "StartDocRecDate": "",
            "StartDocRecTime": "", "StartSitename": name[:-1], "SortByDate": "desc", "InitialDocId": "", "Valuation": ""})
        rows, pages, n = [], 0, 0
        while url and n < MAX_LIST_PAGES:
            try:
                s = _cached(f"list_{pid}_{slug}_{n}.html", url, download)
            except Exception as exc:                        # noqa: BLE001
                problems.append(f"{pid}: listing page {n} failed: {exc}")
                break
            if s is None:
                break
            n += 1
            r, nxt = list_rows(s)
            rows += [x for x in r if x["pwsid"] == pid]
            if not r or r[-1]["site"] > name:
                break
            url = f"{WDD}/document/{nxt}" if nxt else None
        pages = n
        docs = []
        for row in rows:
            old = prev.get(row["doc_id"])
            if old and settled(old, row, today):
                docs.append({**old, "read": old.get("read") or prev_read})
                carried += 1
                continue
            durl = f"{WDD}/document/index.cfm?" + urllib.parse.urlencode({"fuseaction": "DetailDocuments", "ID": row["doc_id"], "command": "LIST",
                                                                        "name": row["site"], "code": DOC_TYPE, "utilDistPwsNumber": ""})
            try:
                s = _cached(f"doc_{row['doc_id']}.html", durl, download, force=bool(prev))
            except Exception as exc:                        # noqa: BLE001
                problems.append(f"{pid}: document {row['doc_id']} failed: {exc}")
                continue
            if s is None or "WDD Runtime Error" in s:
                problems.append(f"{pid}: document {row['doc_id']} not read")
                continue
            page = os.path.join(RAW, f"doc_{row['doc_id']}.html")
            docs.append({**document(row, s), "read": (_dt.date.fromtimestamp(os.path.getmtime(page)) if os.path.exists(page) else today).isoformat()})
            read_now += 1
        docs.sort(key=lambda d: (d.get("received") or "", d["doc_id"]), reverse=True)
        ch = chains(docs)
        by_pws[pid] = {"name_used": name, "sites": sorted({d["site"] for d in docs}), "documents": docs, "chains": len(ch),
                       "chain_members": [g for g in ch if len(g) > 1], "first_received": min((d["received"] for d in docs if d.get("received")), default=None),
                       "last_received": max((d["received"] for d in docs if d.get("received")), default=None), "pending": []}
        coverage[pid] = {"jumped_to": name, "listing_pages": pages, "documents": len(docs), "rows_listed": len(rows)}
    try:
        s = _cached("ptr_pending_report.html", f"{WDD}/reports/index.cfm?fuseaction=pwsplanreviewreport", download, data=b"submit=Yes")
        pend = pending_report(s) if s else []
    except Exception as exc:                                # noqa: BLE001
        pend, s = [], None
        problems.append(f"pending report failed: {exc}")
    for p in pend:
        if p["pwsid"] in by_pws:
            by_pws[p["pwsid"]]["pending"].append(p)
    report_date = None
    if s:
        m = re.search(r"Water System Plan Review[\s|]*(\d{2}/\d{2}/\d{4})", " ".join(_html.unescape(re.sub(r"<[^>]+>", " | ", s)).split()))
        report_date = _iso(m.group(1)) if m else None
    # The day the pages were fetched, kept beside them so a rebuild from the
    # cache says when the evidence was read, not when the builder last ran.
    if problems:
        # Never a store that leaves out what failed and says it was read whole (round 5, step 42).
        raise SystemExit(f"{len(problems)} page(s) not read: {'; '.join(problems[:5])}. The store on disk is kept; "
                         "the pages read are cached, so a re-run fetches only the rest.")
    # A downloading build reads the listing pages again (none older than REUSE_DAYS), so its stamp is today; it used
    # to keep the first build's date for good (round 5, step 42).
    stamp = os.path.join(RAW, "_retrieved.json")
    if download:
        os.makedirs(RAW, exist_ok=True)
        with open(stamp, "w", encoding="utf-8") as fh:
            json.dump({"retrieved": _dt.date.today().isoformat()}, fh)
    retrieved = None
    if os.path.exists(stamp):
        with open(stamp, encoding="utf-8") as fh:
            retrieved = json.load(fh).get("retrieved")
    raw_files = sorted(f for f in os.listdir(RAW) if not f.startswith("_")) if os.path.isdir(RAW) else []
    digest = hashlib.sha256()
    for f in raw_files:
        with open(os.path.join(RAW, f), "rb") as fh:
            digest.update(f.encode() + fh.read())
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "retrieved": retrieved,
            "source": "TCEQ Water District Database — List Documents by Type: WATER SYSTEM PLAN REVIEW, and the PTR Plan Review Report",
            "source_url": f"{WDD}/document/index.cfm?fuseaction=listdocumentsbytype&Command=LIST", "pending_report_date": report_date,
            "systems": len(by_pws), "documents": sum(len(v["documents"]) for v in by_pws.values()),
            "chains": sum(v["chains"] for v in by_pws.values()), "pending_for_these_systems": sum(len(v["pending"]) for v in by_pws.values()),
            "pending_statewide": len(pend), "coverage": coverage, "problems": problems,
            "documents_read": read_now, "documents_carried": carried,
            "incremental": ("every listing page and the pending report are read; a document page is fetched only when the document is new, its "
                            "listing row differs from the store's, it is still open, or its id falls in this month's twelfth of a yearly re-read; "
                            "every other document is carried from the previous store with the day its page was read"),
            "raw_files": len(raw_files), "raw_sha256": digest.hexdigest(),
            "scope": "the PWS IDs of the providers with curated charges in provider_costs.yaml plus the extra pilot systems named in the builder — not statewide",
            "codes": "review type and status codes are TCEQ's; their legend is not published with the record, so they are carried raw",
            "not": ("a plan review is TCEQ checking a design before it is built: not a capacity figure, not what is built or in service, not available connections, "
                    "and not an approval to serve any tract; sizes are kept only where a description states one, as the size of a submitted design")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "by_pws": by_pws}, fh, indent=1, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--full", action="store_true", help="read every document page again, carrying nothing from the store")
    a = ap.parse_args(argv)
    m = build(download=not a.no_download, full=a.full)
    print(f"plan reviews: {m['systems']} systems, {m['documents']} documents in {m['chains']} chains ({m['documents_read']} read, "
          f"{m['documents_carried']} carried), {m['pending_for_these_systems']} pending → {OUT}")
    for p in m["problems"][:20]:
        print("  " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
