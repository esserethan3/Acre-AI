#!/usr/bin/env python3
"""One quote-first Public Information Act letter per groundwater authority
whose permit register and reported production this project could not read
from a published record — filled from the stores, tracked for readiness, and
NEVER sent → records_requests/water/districts/<slug>.txt and
data/water/district_request_queue.json

    python3 platform/bulk/prepare_district_requests.py

WHO IS ASKED. The 58 authorities the locator (district_permit_registers.json)
found without a published permit list or production report — REACHED_NO_
PERMIT_RECORD, SITE_REFUSED, SITE_UNREACHABLE, NO_WEBSITE — and the six
DATABASE_APP_ONLY districts, each reconciled against what has been acquired
since: HGSD's and FBSD's well registers (subsidence_wells.json), High Plains'
and South Plains' water-level networks (district_water_levels.json), the
production-report datasets (district_production.json). A district whose
record is now held is not asked for it; the letter says what is held and
narrows the ask to what is not.

READINESS. Each request carries one of:
  READY_TO_SEND          the district's own site was reached (HTTP 200 on the
                         read date) and showed no such record; the contact
                         route is the site plus TCEQ's GCD contact list
  NEEDS_HUMAN_LOOK_FIRST the site refused or did not answer this crawler; a
                         person opens it once before anything is sent, because
                         a refusal is a fact about the crawler
  NEEDS_CONTACT_ROUTE    no website on record; the contact is TCEQ's list only
  NARROWED               part of the ask is already held from a public service
                         and the letter asks only for the remainder
Nothing here sends, accepts a fee or enters an agreement. Requester name and
address are placeholders. No officer's name or address is stored.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
W = os.path.join(ROOT, "data", "water")
LOCATOR = os.path.join(W, "district_permit_registers.json")
DIRECTORY = os.path.join(W, "gcd_directory.json")
PRODUCTION = os.path.join(W, "district_production.json")
LEVELS = os.path.join(W, "district_water_levels.json")
SUBS_WELLS = os.path.join(W, "subsidence_wells.json")
TEMPLATE = os.path.join(ROOT, "records_requests", "water", "district_permit_register_request_TEMPLATE.txt")
OUT_DIR = os.path.join(ROOT, "records_requests", "water", "districts")
OUT = os.path.join(W, "district_request_queue.json")
TCEQ_CONTACTS = "https://www.tceq.texas.gov/downloads/groundwater/gcd/gcd-contact-list.pdf"
ASK_FINDINGS = ("REACHED_NO_PERMIT_RECORD", "SITE_REFUSED", "SITE_UNREACHABLE", "NO_WEBSITE", "DATABASE_APP_ONLY")

# What was found behind the six database applications (platform/docs/groundwater-permits.md, "probed 2026-09-22").
PROBED = {
    "High Plains Underground Water Conservation District No. 1": {
        "held": "the District's well register as its public map draws it (102,677 rows: permit type and status, use, aquifer, depths; no volume), its observation-well water levels with the 1976-to-date history table behind its map, and its 2026 aquifer atlas, all from its own ArcGIS server",
        "not_asked": "the well register (locations, permit type and status, use, construction), water-level readings, the atlas contours",
        "ask": "the permit register with permitted annual volume where the District keeps one, and reported production if any is collected"},
    "South Plains Underground Water Conservation District": {
        "held": "the District's 139-well water-level series 2014–2025 from its published item",
        "not_asked": "water-level readings",
        "ask": "the permit register with permitted annual volume where the District keeps one, and reported production if any is collected"},
    "Comal Trinity Groundwater Conservation District": {
        "held": "well locations (TCEQ's Submitted Drillers Report layers, which the District's map shows)",
        "not_asked": "well locations",
        "ask": "the permit register and reported production, which the map does not carry"},
    "Hickory Underground Water Conservation District No. 1": {
        "held": "rainfall at the District's gauges (its published layers), its well register as its own 'Public' web map draws it (6,135 wells: use, formation, depth, static level and yield as filed; no volume) and its water-level layers 2016–2026, all from its own ArcGIS Online account",
        "not_asked": "rainfall, the well register (locations, uses, construction), water-level readings",
        "ask": "the permit register and reported production, which the published layers do not carry"},
    "Blanco-Pedernales Groundwater Conservation District": {
        "held": "nothing: the well database's data route redirects to a login and was not entered",
        "not_asked": "",
        "ask": "an export of the well and permit database the public viewer draws from (the fields the viewer shows), the permit register and reported production"},
    "Middle Trinity Groundwater Conservation District": {
        "held": "the District's well register (31,226 wells, 7 confidential rows counted) from the public well layer its own map page loads on its dashboard vendor's server, and aquifer reference layers",
        "not_asked": "the well register, aquifer boundaries",
        "ask": "the permit register with permitted annual volume where the District keeps one, and reported production if any is collected"},
}
REGISTERS = os.path.join(W, "district_well_registers.json.gz")


def registers_held() -> dict:
    """Districts whose own well register is held from a public layer (district_well_registers.json.gz): the letter
    stops asking for the register and asks for the permitted volumes and production the layer does not carry."""
    d = _load(REGISTERS)
    out = {}
    for key, src in ((d.get("meta") or {}).get("sources") or {}).items():
        if key in ("prairielands", "kinney") or "SUBSET" in (src.get("meaning") or "") or "not a well register" in (src.get("meaning") or ""):
            continue  # a consultant's subset or a monitoring inventory is not the District's register
        n = src.get("wells_carried")
        conf = src.get("confidential_rows_counted_not_carried")
        if "ACTIVE PERMITTED WELLS" in (src.get("meaning") or ""):
            # a district's file of the wells holding a current permit: which wells and of what class, never the volume
            out[src["district"]] = {
                "held": f"the District's own file of active permitted wells ({n:,} wells holding a current permit, with class, use, aquifer and construction) from its own publication ({src.get('public_evidence') or src.get('publisher')})",
                "not_asked": "which wells hold a current permit and of what class (locations, uses, aquifers, construction)",
                "ask": "the permitted annual volume per permit and reported production if any is collected — neither is on the public file"}
            continue
        out[src["district"]] = {
            "held": f"the District's well register ({n:,} wells{', ' + str(conf) + ' confidential rows counted and not carried' if isinstance(conf, int) and conf else ''}) "
                    + (f"from its own publication ({src.get('public_evidence') or src.get('publisher')})" if str(src.get("publisher") or "").startswith("the District itself")
                       else f"from the public well layer it publishes through its dashboard vendor ({src.get('public_evidence') or src.get('publisher')})"),
            "not_asked": "the well register (locations, uses, statuses, construction)",
            "ask": "the permit register with permitted annual volume where the District keeps one, and reported production if any is collected — neither is on the public layer"}
    return out
SUBSIDENCE = {
    "Harris-Galveston Subsidence District": "hgsubsidence.org",
    "Fort Bend Subsidence District": "fbsubsidence.org",
}


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:70]


def _load(p: str) -> dict:
    if not os.path.exists(p):
        return {}
    if p.endswith(".gz"):
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


REGISTERS_HELD = registers_held()


def readiness(name: str, rec: dict) -> tuple[str, str]:
    f = rec["finding"]
    if name in SUBSIDENCE or name in PROBED or name in REGISTERS_HELD:
        return "NARROWED", "part of the ask is already held from a public service; the letter asks only for the remainder"
    if f == "REACHED_NO_PERMIT_RECORD":
        return "READY_TO_SEND", f"the District's site answered HTTP {rec.get('status')} on {rec.get('read_on')} and showed no permit list or production report within {rec.get('pages_followed', 0)} pages"
    if f in ("SITE_REFUSED", "SITE_UNREACHABLE"):
        return "NEEDS_HUMAN_LOOK_FIRST", f"the site {'refused this crawler' if f == 'SITE_REFUSED' else 'did not answer this crawler'} ({rec.get('reason') or 'HTTP ' + str(rec.get('status'))}); a person opens it once before sending, since a refusal is a fact about the crawler and the District may publish the record"
    if f == "NO_WEBSITE":
        return "NEEDS_CONTACT_ROUTE", "no website on record at TWDB; the contact is TCEQ's GCD contact list"
    return "NEEDS_HUMAN_LOOK_FIRST", f"finding {f}"


def letter(name: str, rec: dict, d: dict, held: dict, ready: tuple[str, str], template: str) -> str:
    ov = d.get("overlay") or {}
    counties = ov.get("counties") or rec.get("counties") or []
    site = rec.get("website") or d.get("website") or "(none on record)"
    pages = [p["url"] for p in rec.get("pages") or [] if p.get("status") == 200][:4]
    contact = (f"the District's website ({site}), its TWDB directory entry ({d.get('twdb_page')}) and TCEQ's GCD contact list\n"
               f"          ({d.get('contact_list') or TCEQ_CONTACTS}) — a person confirms the officer and address from those before sending;\n"
               f"          this project stores no officer's name or address")
    body = template.replace("{DISTRICT NAME}", name)
    body = body.replace("{from the district's own website — the locator store records the site read;\n          this project stores no officer's name or address}", contact)
    kind = d.get("kind") or "groundwater conservation district"
    if name in SUBSIDENCE:
        body = body.replace("(a groundwater conservation district under Chapter 36, Water Code)",
                            "(a subsidence district under its enabling act, Chapter 8801 (HGSD) or 8834 (FBSD), Special District Local Laws Code)")
        body = body.replace("the course of administering Chapter 36 of the Water Code", "the course of administering its enabling act")
    elif "groundwater conservation district" not in kind:
        body = body.replace("(a groundwater conservation district under Chapter 36, Water Code)", f"(a {kind})")
    # District-specific block, before the letter body.
    lines = ["", "--- PREPARED FOR THIS DISTRICT (not part of the letter) ---",
             f"Readiness: {ready[0]} — {ready[1]}",
             f"Counties the District's mapped boundary touches (TWDB boundary, not the District's own statement): {', '.join(counties) or '(none mapped)'}",
             f"Website on record: {site}",
             f"Locator finding: {rec['finding']} (read {rec.get('read_on')}); pages read: {', '.join(pages) if pages else 'none'}"]
    if held.get("held"):
        lines.append(f"Already held, NOT asked for: {held['held']}")
    if held.get("ask"):
        lines.append(f"The ask, narrowed: {held['ask']}")
    lines += ["Fields asked: use class, county, aquifer or formation, permitted annual volume and unit, status, term or expiration; reported production by year with unit",
              "Periods asked: the current register; the most recent five reporting years of production",
              "Formats accepted: the District's existing export (database export, CSV, XLSX, delimited text); a scan if paper; a link if published",
              "Reason stated in the letter: to state, for land in the District, how much is already permitted and how much was produced, kept apart; holders are not the object",
              "Retention on receipt: platform/bulk/import_district_permit_register.py keeps counts, sums and a size distribution by use, county and aquifer; holder name, permit number and per-permit volume are dropped at the row",
              "Charges: an itemised estimate is asked for first (§ 552.2615); nothing is owed on sending; nothing has been sent",
              "-----------------------------------------------------------", ""]
    body = body.replace("\n---\n", "\n" + "\n".join(lines) + "\n---\n", 1)
    if held.get("held") or held.get("ask"):
        # Narrow the numbered asks inside the letter itself.
        note = ("\nWHAT THIS REQUEST DOES NOT COVER. The following is already published by the District and has been read; no copy is needed: "
                f"{held.get('held')}. This request is for the remainder: {held.get('ask')}.\n")
        body = body.replace("\nI am requesting EXISTING RECORDS.", note + "\nI am requesting EXISTING RECORDS.", 1)
    return body


def build() -> dict:
    loc = _load(LOCATOR)["districts"]
    dirm = {x["name"]: x for x in _load(DIRECTORY).get("districts", [])}
    prod = set((_load(PRODUCTION).get("districts") or {}).keys())
    with open(TEMPLATE, encoding="utf-8") as fh:
        template = fh.read()
    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    for name in sorted(loc):
        rec = loc[name]
        if rec["finding"] not in ASK_FINDINGS:
            continue
        held: dict = {}
        if name in SUBSIDENCE:
            sw = (_load(SUBS_WELLS).get("meta") or {}).get("sources", {}).get(name) or {}
            held = {"held": (f"the District's well register — {sw.get('wells', 0):,} wells with intended use, status, year drilled, depth and screen — "
                             f"from the public feature service behind its Well Radius Report (data last edited {sw.get('data_last_edited')}), and the "
                             "regulatory-area groundwater totals its Annual Groundwater Report states, from the District's public service"),
                    "not_asked": "the well register, the area totals",
                    "ask": ("permitted groundwater volume by regulatory area and calendar year for the most recent five years, at whatever level the "
                            "District already summarises it, and the Annual Groundwater Report as a document (the District's website answers HTTP 406 "
                            "to this project's fetcher)")}
        elif name in PROBED:
            held = PROBED[name]
        elif name in REGISTERS_HELD:
            held = REGISTERS_HELD[name]
        if name in prod:
            held.setdefault("held", "")
            held["held"] = (held["held"] + "; " if held["held"] else "") + "the District's own annual reports' production figures (read from the published PDFs)"
        ready = readiness(name, rec)
        d = dirm.get(name) or {}
        text = letter(name, rec, d, held, ready, template)
        slug = _slug(name)
        path = os.path.join(OUT_DIR, f"{slug}_permit_register_request.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        rows.append({"district": name, "finding": rec["finding"], "readiness": ready[0], "why": ready[1],
                     "website": rec.get("website") or d.get("website"), "read_on": rec.get("read_on"),
                     "counties_by_boundary": (d.get("overlay") or {}).get("counties") or rec.get("counties") or [],
                     "already_held": held.get("held") or "", "ask": held.get("ask") or "the permit register and five years of reported production (the template's two records)",
                     "letter": os.path.relpath(path, ROOT), "contact_route": [rec.get("website") or d.get("website"), d.get("twdb_page"), d.get("contact_list") or TCEQ_CONTACTS],
                     "sent": False, "fee_quoted": None, "response": None})
    from collections import Counter
    by = Counter(r["readiness"] for r in rows)
    meta = {"version": "district-request-queue-1", "built": _dt.date.today().isoformat(), "requests": len(rows),
            "by_readiness": dict(sorted(by.items())), "sent": 0,
            "template": os.path.relpath(TEMPLATE, ROOT), "letters": os.path.relpath(OUT_DIR, ROOT),
            "who": "the locator's REACHED_NO_PERMIT_RECORD, SITE_REFUSED, SITE_UNREACHABLE and NO_WEBSITE authorities, plus the six DATABASE_APP_ONLY "
                   "districts, each reconciled against what public services have since supplied",
            "nothing_sent": "sending, accepting a fee or entering an agreement is a person's decision; every letter asks for the charge estimate first "
                            "and accepts a link as a complete answer; requester name and address are placeholders",
            "retention": "no officer's name or address is stored; on receipt the aggregate-only importer keeps counts, sums and a size distribution and "
                         "drops holder name, permit number and per-permit volume at the row"}
    return {"meta": meta, "requests": rows}


def main() -> int:
    d = build()
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
    m = d["meta"]
    print(f"{m['requests']} requests prepared, none sent: {m['by_readiness']}; letters under {m['letters']}; wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
