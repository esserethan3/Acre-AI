"""Acre's county clerk research for a tract, read from the repository's own records.

What it reads, for a dossier (data/records/<county>/dossiers/<id>/):
    scope.json      the tract: survey unit, appraisal accounts and their acres, collections searched, limits
    checks.json     instruments compared with their scans by an assistant's visual check (not human review)
    findings.json   findings made on those checks
    rrc.json        the Railroad Commission's wells on and under the tract, as retrieved for the dossier
and, beside it:
    the register export of the same research (docs/video/acre-ai-martin/exports for Section 70): every instrument
    the indexes name for the tract, as of the export's date;
    reconcile/index_links.jsonl.gz    where each index entry stands now: located, page located, or pending;
    links/xrefs.jsonl.gz              the citations each read instrument makes, and where each resolves;
    data/inventory/statewide_large_tracts.csv.gz    the accounts' polygon acres and centroids;
    data/oil/wells/<county code>.json.gz            the wells' surface and bottom-hole positions.

What it never returns: a party's name. The register's grantor and grantee columns, the citations' text as written,
the findings' quoted passages and the Railroad Commission's operator, lease and well names stay where they are.
An instrument carries its recording reference, dates, kind, the part of the section the index gives, and its
status; its parties are withheld (see flags.party_names and the title.parties entitlement).

A record is never edited here, and nothing is fetched: what is not on the machine is unavailable, and says so.
"""
from __future__ import annotations

import csv
import gzip
import json
import os
import re

from .. import provenance as P

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RECORDS = os.path.join(ROOT, "data", "records")
INVENTORY = os.path.join(ROOT, "data", "inventory", "statewide_large_tracts.csv.gz")
WELLS = os.path.join(ROOT, "data", "oil", "wells")
# A dossier's register export, where one was made: the research as it stood the day it was exported.
EXPORTS = {("martin", "sec70-blk-b"): os.path.join(ROOT, "docs", "video", "acre-ai-martin", "exports")}
COUNTY_FIPS = {"martin": "48317"}
SOURCE = "acre.records"
ENTRY_SUFFIX = re.compile(r"\s*\((?:index books|return logs)\)$")
PARTY_COLUMNS = ("grantors", "grantees")


def _county(county: str) -> str:
    return str(county).strip().lower()


def dossier_dir(county: str, did: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9\-]*", did or ""):
        raise ValueError("a dossier id is lower-case letters, digits and hyphens")
    return os.path.join(RECORDS, _county(county), "dossiers", did)


def _json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def dossiers(county: str) -> list[str]:
    base = os.path.join(RECORDS, _county(county), "dossiers")
    try:
        return sorted(d for d in os.listdir(base) if os.path.isfile(os.path.join(base, d, "scope.json")))
    except OSError:
        return []


def availability(county: str, did: str) -> P.Availability:
    d = dossier_dir(county, did)
    if not os.path.isfile(os.path.join(d, "scope.json")):
        return P.Availability("unavailable", SOURCE, f"no dossier {did} for {county} on this machine")
    missing = [f for f in ("checks.json", "findings.json", "rrc.json") if not os.path.isfile(os.path.join(d, f))]
    exp = EXPORTS.get((_county(county), did))
    if not exp or not os.path.isfile(os.path.join(exp, "register.csv")):
        missing.append("register export")
    status = "incomplete" if missing else "available"
    return P.Availability(status, SOURCE, ("missing: " + ", ".join(missing)) if missing else "",
                          as_of=register_as_of(county, did))


def scope(county: str, did: str) -> dict:
    """The tract's survey unit, accounts and research scope, as the dossier states them."""
    s = _json(os.path.join(dossier_dir(county, did), "scope.json"))
    if not s:
        raise FileNotFoundError(f"no dossier {did} for {county}")
    return {"id": s.get("id"), "county": s.get("county"), "county_fips": COUNTY_FIPS.get(_county(county)),
            "title": s.get("title"), "survey": dict(s.get("survey") or {}), "match": {k: v for k, v in
            (s.get("match") or {}).items() if k in ("section", "block", "abstract")},
            "accounts": [{k: a.get(k) for k in ("apn", "legal_acres", "market_value", "land_value", "drawn_acres",
                                                "legal_on_roll", "note")} for a in s.get("apns") or []],
            "appraisal_source": s.get("appraisal_source"), "research_start": s.get("research_start"),
            "collections": s.get("collections") or [], "search_limits": s.get("search_limits") or [],
            "not_a_title_opinion": s.get("not_a_title_opinion")}


def inventory_rows(county: str, apns: list[str]) -> dict:
    """The inventory's polygon acres and centroid of each account it holds; an account it does not hold is absent."""
    want = set(apns)
    out = {}
    try:
        with gzip.open(INVENTORY, "rt", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["apn"] in want and r["county"].strip().lower() == _county(county):
                    out[r["apn"]] = {"polygon_acres": float(r["polygon_acres"]) if r["polygon_acres"] else None,
                                     "lat": float(r["lat"]) if r["lat"] else None,
                                     "lon": float(r["lon"]) if r["lon"] else None, "tax_year": r.get("tax_year")}
    except OSError:
        pass
    return out


def accounts_for_acreage(county: str, did: str) -> list[dict]:
    """The dossier's accounts in the shape acreage.reconcile takes: legal acres from the roll, drawn acres and a
    centroid from the parcel layer as the dossier and the inventory hold them."""
    sc = scope(county, did)
    inv = inventory_rows(county, [a["apn"] for a in sc["accounts"]])
    out = []
    for a in sc["accounts"]:
        row = inv.get(a["apn"]) or {}
        cen = (row["lat"], row["lon"]) if row.get("lat") is not None and row.get("lon") is not None else None
        out.append({"account": a["apn"], "legal_acres": a.get("legal_acres"), "drawn_acres": a.get("drawn_acres"),
                    "polygon_acres_inventory": row.get("polygon_acres"), "centroid": cen,
                    "in_parcel_inventory": bool(row)})
    return out


def register_as_of(county: str, did: str) -> str | None:
    """The day the register export was made, from its own markdown."""
    exp = EXPORTS.get((_county(county), did))
    if not exp:
        return None
    try:
        with open(os.path.join(exp, "index.html"), encoding="utf-8") as fh:
            m = re.search(r"\bmade (20\d\d-\d\d-\d\d)\b", fh.read())
        return m.group(1) if m else None
    except OSError:
        return None


def _entries(cell: str) -> list[str]:
    return [ENTRY_SUFFIX.sub("", x.strip()) for x in (cell or "").split(";") if x.strip()]


def _doc_of(link: str) -> str | None:
    m = re.search(r"/doc/([^/#?]+)$", link or "")
    return m.group(1) if m else None


def register(county: str, did: str) -> dict:
    """Every instrument the register export names for the tract, as of the export, with its parties withheld."""
    exp = EXPORTS.get((_county(county), did))
    path = os.path.join(exp, "register.csv") if exp else None
    if not path or not os.path.isfile(path):
        return {"available": False, "instruments": [], "index_entries": 0}
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        entries = _entries(r.get("index entries", ""))
        ref = r.get("volume/page or instrument", "").strip()
        out.append({
            "ref": ref, "filed": r.get("filed") or None, "type": r.get("type") or None, "lane": r.get("lane") or None,
            "part_of_section": r.get("part of the section (as indexed)") or None,
            "index_entries": entries,
            "index_sources": sorted({"index books" if "index books" in x else "return logs"
                                     for x in (r.get("index entries") or "").split(";") if x.strip()}),
            "located": r.get("located") or None, "doc_id": _doc_of(r.get("portal link", "")),
            "pdf_pages": r.get("PDF pages") or None, "read": bool((r.get("read") or "").strip()),
            "machine_checked": bool((r.get("checked") or "").strip()),
            "tied": r.get("tied to the property") or None,
            "cites": [c.strip() for c in re.split(r";", r.get("cites") or "") if c.strip()],
            "cited_by": [c.strip() for c in re.split(r";", r.get("cited by") or "") if c.strip()],
            "parties": "withheld"})
    ids = {e for i in out for e in i["index_entries"]}
    return {"available": True, "as_of": register_as_of(county, did), "instruments": out, "index_entries": len(ids),
            "index_entries_by_source": {
                "index books": sum(1 for e in ids if not e.isdigit() and e.startswith("IB-")),
                "return logs": sum(1 for e in ids if not e.startswith("IB-"))},
            "located": sum(1 for i in out if i["located"] == "confirmed"),
            "read": sum(1 for i in out if i["read"]), "machine_checked": sum(1 for i in out if i["machine_checked"])}


def reconcile_as_of(county: str) -> str | None:
    s = _json(os.path.join(RECORDS, _county(county), "reconcile", "summary.json"), {}) or {}
    b = s.get("built")
    return str(b)[:10] if b else None


def located_now(county: str, entries: set[str]) -> dict:
    """Where each index entry stands in the latest reconcile: its status and document, without the page's names."""
    path = os.path.join(RECORDS, _county(county), "reconcile", "index_links.jsonl.gz")
    out = {}
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                o = json.loads(line)
                if o.get("index_id") in entries:
                    out[o["index_id"]] = {"status": o.get("status"), "doc_id": o.get("doc_id"),
                                          "series": o.get("series"), "volume": o.get("volume"),
                                          "page": o.get("page"), "filed": o.get("filed"), "type": o.get("type")}
    except OSError:
        return {"available": False, "entries": {}}
    return {"available": True, "as_of": reconcile_as_of(county), "entries": out}


def citations(county: str, doc_ids: set[str]) -> dict:
    """The citations the tract's read instruments make, and those other read instruments make to them: the citing
    and cited documents, the reference as volume and page or instrument number, and whether it resolves. The
    citation's words as written are not returned."""
    path = os.path.join(RECORDS, _county(county), "links", "xrefs.jsonl.gz")
    made, received = [], []
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            for line in fh:
                o = json.loads(line)
                frm, to = o.get("from_doc"), o.get("to_doc")
                if frm not in doc_ids and to not in doc_ids:
                    continue
                cited = o.get("cited") or {}
                edge = {"from_doc": frm, "to_doc": to, "status": o.get("status"), "kind": o.get("kind"),
                        "series": o.get("series") or cited.get("series"), "volume": cited.get("volume"),
                        "page": cited.get("page"), "instrument": cited.get("instrument"),
                        "series_inferred": "inferred" in str(o.get("how") or ""),
                        "page_id": o.get("page_id"), "lines": [ln[1] for ln in (o.get("lines") or [])
                                                               if isinstance(ln, list) and len(ln) == 2]}
                (made if frm in doc_ids else received).append(edge)
    except OSError:
        return {"available": False, "made": [], "received": []}
    return {"available": True, "made": made, "received": received}


def machine_checks(county: str, did: str) -> dict:
    """The instruments an assistant compared with their scans: what was compared and how it came out. Basis:
    unverified, since no person has reviewed them."""
    c = _json(os.path.join(dossier_dir(county, did), "checks.json"), {}) or {}
    docs, lines = {}, {}
    for key, v in c.items():
        if not isinstance(v, dict) or key == "privacy_boxes":
            continue
        items = v.get("items") or []
        summary = {"at": v.get("at"), "items": len(items),
                   "outcomes": {s: sum(1 for i in items if i.get("status") == s)
                                for s in sorted({i.get("status") for i in items})},
                   "basis": "unverified", "reviewed_by_a_person": False}
        (lines if key.startswith("index:") else docs)[key.removeprefix("index:")] = summary
    return {"instruments": docs, "index_lines": lines}


def findings(county: str, did: str) -> list[dict]:
    """The findings made on the checked instruments, without the passages quoted from the scans."""
    f = _json(os.path.join(dossier_dir(county, did), "findings.json"), []) or []
    return [{"title": x.get("title"), "why": x.get("why"), "doc_id": x.get("doc_id"), "page_id": x.get("page_id"),
             "lines": x.get("lines"), "check": x.get("check"), "basis": "unverified"} for x in f]


def gaps(county: str, did: str) -> list[dict]:
    """The register export's gaps: volumes not read yet, citations not located, and the indexes' search limits."""
    exp = EXPORTS.get((_county(county), did))
    path = os.path.join(exp, "gaps.csv") if exp else None
    if not path or not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [{"gap": r.get("gap"), "instrument": r.get("instrument (as indexed)")} for r in csv.DictReader(fh)]


def _wells_positions(fips: str, apis: set[str]) -> dict:
    code = fips[-3:]
    try:
        with gzip.open(os.path.join(WELLS, f"{code}.json.gz"), "rt", encoding="utf-8") as fh:
            rows = json.load(fh).get("wells") or []
    except (OSError, ValueError):
        return {}
    out = {}
    for w in rows:
        key = re.sub(r"\D", "", str(w.get("api") or ""))[-8:]
        if key in apis:
            out[key] = {k: w.get(k) for k in ("lat", "lon", "blat", "blon", "td", "compl", "plugged", "horizontal",
                                              "play")}
    return out


def wells(county: str, did: str) -> dict:
    """The Railroad Commission's wells the dossier records on and under the tract, by API number, with their
    positions from the county's well store. Operator, lease and well names are not returned."""
    r = _json(os.path.join(dossier_dir(county, did), "rrc.json"), None)
    if not r:
        return {"available": False, "wells": []}
    fips = COUNTY_FIPS.get(_county(county)) or ""
    keys = {re.sub(r"\D", "", str(w.get("api10") or ""))[-8:] for w in r.get("wells") or []}
    pos = _wells_positions(fips, keys) if fips else {}
    out = []
    for w in r.get("wells") or []:
        api10 = str(w.get("api10") or "")
        out.append({"api10": api10, "on_tract": bool(w.get("on_tract")), "lateral_under": bool(w.get("lateral_under")),
                    "horizontal": bool(w.get("horizontal")), "profile": w.get("profile"), "spud": w.get("spud"),
                    "completed": w.get("completed"), "permit_issued": w.get("issued"),
                    "total_depth_ft": w.get("total_depth_ft"), "has_p16": bool(w.get("p16")),
                    "position": pos.get(re.sub(r"\D", "", api10)[-8:])})
    return {"available": True, "retrieved": r.get("retrieved"), "wells": out,
            "wells_on_tract": sum(1 for w in out if w["on_tract"]), "laterals_under": r.get("laterals_under")}
